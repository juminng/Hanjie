"""HVM 汇编器：`.hvm` 文本 → 机器字 + 常量池 + 符号表。

两遍扫描 + 单调放宽定点：先假定所有指令 1 字，反复按标签地址把超范围的
指令放宽到 2 字，直到不再变化。放宽只会让地址变大，所以一定收敛。
"""

from __future__ import annotations

import hashlib
import json
import re
import struct
import zlib
from dataclasses import dataclass, field
from pathlib import Path

from . import isa
from .errors import HJError
from .textutil import quote, unquote

MAGIC = b"HJVM"
VERSION = 2
_HEADER = struct.Struct("<4sBBHI")  # 魔数 4 + 版本 1 + 标志 1 + 保留 2 + 条数 4
_V2_EXTRA = struct.Struct("<II8s")  # v2：CRC32 4 + 池长 4 + 池哈希 8

LABEL_RE = re.compile(r"^([^\s:]+)\s*:$")
_NUM_RE = re.compile(r"[+-]?(?:0[xX][0-9a-fA-F]+|\d+)")
_MEM_RE = re.compile(r"^\s*([^\s+\-\[\]]+)\s*(?:([+-])\s*(0[xX][0-9a-fA-F]+|\d+))?\s*$")


def _check_imm32(val: int, line: int) -> None:
    """立即数必须落在 [-2^31, 2^32-1] 内。"""
    if not (-0x80000000 <= val <= 0xFFFFFFFF):
        raise HJError(
            f"立即数超出 32 位范围: {val}（允许 -2^31 到 2^32-1）", line
        )


# ---------------------------------------------------------------- 数据结构


@dataclass
class Pending:
    """尚未定宽的指令。value 存立即数/偏移/池索引，target 存标签名。"""

    mnem: str
    line: int
    rd: int = 0
    rs1: int = 0
    rs2: int = 0
    value: int = 0
    target: str | None = None
    size: int = 1


@dataclass
class Assembly:
    words: list[int] = field(default_factory=list)
    pool: list[str] = field(default_factory=list)
    labels: dict[str, int] = field(default_factory=dict)
    entry: str | None = None
    source: str = "<asm>"
    insn_count: int = 0
    flags: int = 0
    # 落子无悔：记录"这一版字节码是在哪套词典与哪份 AST 下生成的"
    dict_fingerprint: str = ""
    dict_patches: list[str] = field(default_factory=list)
    ast_hash: str = ""
    # 反编译用：函数名 → 帧槽变量名（按槽位顺序），由代码生成阶段写入
    vars: dict[str, list[str]] = field(default_factory=dict)

    # ---- 序列化

    def to_bytes(self) -> bytes:
        body = b"".join(struct.pack("<I", w & 0xFFFFFFFF) for w in self.words)
        header = _HEADER.pack(MAGIC, VERSION, self.flags, 0, self.insn_count)
        if VERSION >= 2:
            # v2 完整性头（专家复盘 D2）：指令区 CRC32 + 常量池长度与哈希（前 8 字节）
            pool_json = json.dumps(self.pool, ensure_ascii=False).encode("utf-8")
            header += struct.pack(
                "<II8s", zlib.crc32(body) & 0xFFFFFFFF, len(self.pool),
                hashlib.sha256(pool_json).digest()[:8],
            )
        return header + body

    @property
    def str_text(self) -> str:
        """常量池文本（人类可读）：首行是条目数，其后每行一条、逐条转义。

        漏洞修复（C-D1）：旧版把池内容原样按行写盘，含 \\n 的字符串会被拆行、
        重载后池索引静默错位。现在 .str 只作展示与旧格式兼容，
        权威恢复以 .sym 的 strings 数组为准（JSON 转义，无损）。
        """
        def esc(s: str) -> str:
            return s.replace("\\", "\\\\").replace("\n", "\\n").replace("\r", "\\r")
        return f"{len(self.pool)}\n" + "\n".join(esc(s) for s in self.pool)

    def sym_json(self) -> str:
        return json.dumps(
            {
                "format": "HJVM-sym",
                "version": 1,
                "entry": self.entry,
                "source": self.source,
                "labels": self.labels,
                "strings": self.pool,
                "pool_sha256": hashlib.sha256(
                    json.dumps(self.pool, ensure_ascii=False).encode("utf-8")
                ).hexdigest(),
                "dict": {
                    "fingerprint": self.dict_fingerprint,
                    "patches": list(self.dict_patches),
                },
                "ast": {"canonical_sha256": self.ast_hash},
                "vars": self.vars,
            },
            ensure_ascii=False,
            indent=2,
            sort_keys=True,
        )

    def instructions(self) -> list[isa.Instr]:
        return decode_all(self.words)


# ---------------------------------------------------------------- 文本预处理


def strip_comment(line: str) -> str:
    """去掉行尾注释，引号内的 `;` 与 `//` 保留。"""
    out: list[str] = []
    in_str = False
    esc = False
    i = 0
    while i < len(line):
        ch = line[i]
        if esc:
            out.append(ch)
            esc = False
        elif in_str and ch == "\\":
            out.append(ch)
            esc = True
        elif ch == '"':
            in_str = not in_str
            out.append(ch)
        elif not in_str and (ch == ";" or line.startswith("//", i)):
            break
        else:
            out.append(ch)
        i += 1
    return "".join(out)


def split_operands(text: str) -> list[str]:
    """按顶层逗号切分操作数，`[...]` 与引号内不切。"""
    if not text.strip():
        return []
    parts: list[str] = []
    cur: list[str] = []
    depth = 0
    in_str = False
    esc = False
    for ch in text:
        if esc:
            cur.append(ch)
            esc = False
            continue
        if in_str and ch == "\\":
            cur.append(ch)
            esc = True
            continue
        if ch == '"':
            in_str = not in_str
            cur.append(ch)
            continue
        if not in_str:
            if ch == "[":
                depth += 1
            elif ch == "]":
                depth -= 1
                if depth < 0:
                    raise HJError("方括号不配对")
            elif ch == "," and depth == 0:
                parts.append("".join(cur).strip())
                cur = []
                continue
        cur.append(ch)
    if depth != 0:
        raise HJError("方括号不配对")
    parts.append("".join(cur).strip())
    return [p for p in parts if p != ""]


# ---------------------------------------------------------------- 操作数解析


def _parse_operand(text: str, line: int) -> tuple:
    s = text.strip()
    if not s:
        raise HJError("缺少操作数", line)
    if s.startswith("["):
        if not s.endswith("]"):
            raise HJError(f"内存操作数缺少右方括号: {s}", line)
        m = _MEM_RE.match(s[1:-1])
        if not m:
            raise HJError(f"无法解析内存操作数: {s}", line)
        base, _sign, off = m.group(1), m.group(2), m.group(3)
        if base not in isa.REG_INDEX:
            raise HJError(f"内存基址必须是寄存器: {base}", line)
        offset = 0
        if off is not None:
            offset = int(off, 0)
            if m.group(2) == "-":
                offset = -offset
            _check_imm32(offset, line)
        return ("mem", isa.REG_INDEX[base], offset)
    if s.startswith('"'):
        try:
            return ("str", unquote(s))
        except ValueError as exc:
            raise HJError(str(exc), line) from None
    if s.startswith("#"):
        body = s[1:].strip()
        if body.startswith('"'):
            # 池索引立即数：#“文本” —— 按文本查常量池，取索引
            try:
                return ("poolidx", unquote(body))
            except ValueError as exc:
                raise HJError(str(exc), line) from None
        if re.fullmatch(r"[+-]?\d+\.\d+([eE][+-]?\d+)?", body):
            return ("float", _fbits(float(body)))
        if not _NUM_RE.fullmatch(body):
            raise HJError(f"立即数格式错误: {s}", line)
        val = int(body, 0)
        _check_imm32(val, line)
        return ("imm", val)
    if s in isa.REG_INDEX:
        return ("reg", isa.REG_INDEX[s])
    if _NUM_RE.fullmatch(s):
        val = int(s, 0)
        _check_imm32(val, line)
        return ("imm", val)
    if re.fullmatch(r"[^\s,:\[\]\"#]+", s):
        return ("label", s)
    raise HJError(f"无法解析操作数: {s}", line)


def _fbits(f: float) -> int:
    """float → IEEE 754 位型（32 位）。"""
    import struct
    return struct.unpack("<I", struct.pack("<f", f))[0]


def _reg(op: tuple, line: int, what: str) -> int:
    if op[0] != "reg":
        raise HJError(f"{what} 需要寄存器操作数", line)
    return op[1]


# ---------------------------------------------------------------- 指令解析


def _parse_instruction(
    mnem: str, operand_texts: list[str], line: int, pool: list[str]
) -> Pending:
    if mnem not in isa.OPS:
        raise HJError(f"未知助记符: {mnem}", line)
    ops = [_parse_operand(t, line) for t in operand_texts]
    form = isa.FORM_OF[mnem]
    p = Pending(mnem=mnem, line=line)

    if form == "none":
        if ops:
            raise HJError(f"「{mnem}」不接受操作数", line)
        return p

    if mnem == "载":
        if len(ops) != 2 or ops[0][0] != "reg" or ops[1][0] not in ("imm", "poolidx"):
            raise HJError("用法：载 寄存器, #立即数 或 #“池文本”", line)
        p.rd = ops[0][1]
        p.value = _pool_index(pool, ops[1][1]) if ops[1][0] == "poolidx" else ops[1][1]
        return p

    if mnem == "载浮":
        # 载浮 寄存器, #浮点字面量（存 IEEE 754 位型）或 #位型整数
        if len(ops) != 2 or ops[0][0] != "reg" or ops[1][0] not in ("imm", "float"):
            raise HJError("用法：载浮 寄存器, #浮点字面量", line)
        p.rd = ops[0][1]
        p.value = ops[1][1]
        return p

    # 表单 rr / rrr / cmp / rd / r1 逐个处理
    if form in ("rr", "rrr", "cmp"):
        want = {"rr": 2, "rrr": 3, "cmp": 2}[form]
        if len(ops) != want:
            raise HJError(f"「{mnem}」需要 {want} 个操作数", line)
        regs = [_reg(o, line, mnem) for o in ops]
        if form == "rr":
            p.rd, p.rs1 = regs
        elif form == "rrr":
            p.rd, p.rs1, p.rs2 = regs
        else:
            p.rs1, p.rs2 = regs
        return p

    if form == "rd":
        if len(ops) != 1:
            raise HJError(f"「{mnem}」需要 1 个寄存器操作数", line)
        p.rd = _reg(ops[0], line, mnem)
        return p

    if form == "r1":
        if len(ops) != 1:
            raise HJError(f"「{mnem}」需要 1 个操作数", line)
        kind, val = ops[0]
        if kind == "reg":
            p.rs1 = val
            return p
        if mnem == "压" and kind == "label":
            # 压 标签 = 压址 标签
            p.mnem = "压址"
            p.target = val
            return p
        raise HJError(f"「{mnem}」需要寄存器操作数", line)

    if form in ("imm", "target", "mem"):
        return _parse_data_op(mnem, form, ops, operand_texts, line, pool, p)

    if form == "imr":
        # 加即 目标寄存器, 源寄存器, #立即数
        if len(ops) != 3 or ops[0][0] != "reg" or ops[1][0] != "reg" or ops[2][0] != "imm":
            raise HJError("用法：{mnem} 目标寄存器, 源寄存器, #立即数".format(mnem=mnem), line)
        p.rd, p.rs1 = ops[0][1], ops[1][1]
        p.value = ops[2][1]
        return p

    raise HJError(f"内部错误：未处理的表单 {form}", line)


def _parse_data_op(
    mnem: str,
    form: str,
    ops: list[tuple],
    operand_texts: list[str],
    line: int,
    pool: list[str],
    p: Pending,
) -> Pending:
    if form == "imm":
        if len(ops) != 1:
            raise HJError(f"「{mnem}」需要 1 个操作数", line)
        kind, val = ops[0]
        if kind == "str":
            if mnem != "印串":
                raise HJError(f"「{mnem}」不接受字符串", line)
            p.value = _pool_index(pool, val)
            return p
        if kind == "float":
            if mnem != "载浮":
                raise HJError(f"「{mnem}」不接受浮点字面量（只有载浮可以）", line)
            p.value = val
            return p
        if kind != "imm":
            raise HJError(f"「{mnem}」需要立即数或字符串", line)
        p.value = val
        return p

    if form == "target":
        if len(ops) != 1:
            raise HJError(f"「{mnem}」需要 1 个跳转目标", line)
        kind, val = ops[0]
        if kind == "label":
            p.target = val
        elif kind == "imm":
            p.value = val
        else:
            raise HJError(f"「{mnem}」需要标签或指令索引", line)
        return p

    # mem：存/存字/存半 的目标在前，取/载字/载半 的目标在后
    if len(ops) != 2:
        raise HJError(f"「{mnem}」需要 2 个操作数", line)
    first, second = ops
    if mnem in ("存", "存字", "存半"):
        if first[0] != "mem" or second[0] != "reg":
            raise HJError(f"用法：{mnem} [基址+偏移], 源寄存器", line)
        p.rd = second[1]
        p.rs1 = first[1]
        p.value = first[2]
    else:  # 取 / 载字 / 载半
        if first[0] != "reg" or second[0] != "mem":
            raise HJError(f"用法：{mnem} 目标寄存器, [基址+偏移]", line)
        p.rd = first[1]
        p.rs1 = second[1]
        p.value = second[2]
    return p


def _pool_index(pool: list[str], text: str) -> int:
    if text in pool:
        return pool.index(text)
    if len(pool) >= 512:
        raise HJError("字符串常量池已满（上限 512 条）")
    pool.append(text)
    return len(pool) - 1


# ---------------------------------------------------------------- 布局与放宽


def _layout(items: list[tuple], pending: list[Pending]) -> dict[str, int]:
    labels: dict[str, int] = {}
    addr = 0
    for kind, payload, line in items:
        if kind == "label":
            if payload in labels:
                raise HJError(f"标签重复定义: {payload}", line)
            labels[payload] = addr
        elif kind == "ins":
            addr += pending[payload].size
    return labels


def _wanted_size(p: Pending, labels: dict[str, int]) -> int:
    if p.target is not None:
        if p.target not in labels:
            return 1  # 末轮统一报未定义
        return 1 if 0 <= labels[p.target] <= isa.IMM9_MAX else 2
    if p.mnem == "印串":
        return 1
    if p.mnem in ("载", "载浮", "分配") or p.mnem in isa.MEM_OPS:
        if -0x80000000 <= p.value <= 0xFFFFFFFF and not 0 <= p.value <= isa.IMM9_MAX:
            return 2
    if p.mnem in isa.SIGNED_IMM9:
        if not isa.SIGNED_IMM9_MIN <= p.value <= isa.SIGNED_IMM9_MAX:
            return 2
    return 1


def assemble(text: str, source: str = "<asm>") -> Assembly:
    pool: list[str] = []
    pending: list[Pending] = []
    items: list[tuple] = []
    entry: str | None = None

    for lineno, raw in enumerate(text.splitlines(), 1):
        line = strip_comment(raw)
        if not line.strip():
            continue
        s = line.strip()
        if s.startswith("."):
            parts = s.split(None, 1)
            name = parts[0][1:]
            arg = parts[1].strip() if len(parts) > 1 else ""
            if name in ("入口", "entry"):
                entry = arg
            elif name in ("源文件", "source"):
                source = arg
            else:
                raise HJError(f"未知伪指令: .{name}", lineno)
            continue
        m = LABEL_RE.match(s)
        if m:
            items.append(("label", m.group(1), lineno))
            continue
        parts = s.split(None, 1)
        mnem = parts[0]
        rest = parts[1] if len(parts) > 1 else ""
        operands = split_operands(rest)
        p = _parse_instruction(mnem, operands, lineno, pool)
        items.append(("ins", len(pending), lineno))
        pending.append(p)

    if not pending:
        raise HJError("汇编源为空：没有任何指令")

    for _ in range(64):
        labels = _layout(items, pending)
        changed = False
        for p in pending:
            want = _wanted_size(p, labels)
            if want > p.size:
                p.size = want
                changed = True
        if not changed:
            break
    else:
        raise HJError("标签布局未收敛（放宽超过 64 轮）")

    labels = _layout(items, pending)
    for p in pending:
        if p.target is not None and p.target not in labels:
            raise HJError(f"未定义的标签: {p.target}", p.line)

    words: list[int] = []
    flags = 0
    for p in pending:
        imm = labels[p.target] if p.target is not None else p.value
        if p.size == 2 and imm < 0:
            imm &= 0xFFFFFFFF
        if p.mnem == "印串" and not 0 <= imm < len(pool):
            raise HJError(f"常量池索引越界: {imm}", p.line)
        encoded = isa.encode(
            p.mnem, rd=p.rd, rs1=p.rs1, rs2=p.rs2, imm=imm, wide=p.size == 2
        )
        if p.size == 2:
            flags |= 1
        words.extend(encoded)

    return Assembly(
        words=words,
        pool=pool,
        labels=labels,
        entry=entry,
        source=source,
        insn_count=len(pending),
        flags=flags,
    )


# ---------------------------------------------------------------- 字节码读写


def decode_all(words: list[int]) -> list[isa.Instr]:
    out: list[isa.Instr] = []
    addr = 0
    while addr < len(words):
        ins = isa.decode(words, addr)
        out.append(ins)
        addr += ins.size
    return out


def image_from_bytes(data: bytes) -> Assembly:
    import zlib

    if len(data) < _HEADER.size:
        raise HJError("字节码文件过短，缺少文件头")
    magic, version, flags, _reserved, count = _HEADER.unpack_from(data, 0)
    if magic != MAGIC:
        raise HJError(f"魔数不匹配：期望 HJVM，实际 {magic!r}")
    if version not in (1, VERSION):
        raise HJError(f"不支持的字节码版本: {version}（支持 1、2）")
    body = data[_HEADER.size:]
    pool_sha8 = None
    if version >= 2:
        if len(body) < _V2_EXTRA.size:
            raise HJError("v2 字节码缺少完整性头（CRC/池哈希）")
        crc, pool_len, pool_sha8 = _V2_EXTRA.unpack_from(body, 0)
        body = body[_V2_EXTRA.size:]
        actual = zlib.crc32(body) & 0xFFFFFFFF
        if actual != crc:
            raise HJError(f"字节码指令区损坏：CRC32 期望 {crc:08X}，实际 {actual:08X}")
    if len(body) % 4 != 0:
        raise HJError("指令区长度不是 4 的倍数")
    words = list(struct.unpack(f"<{len(body) // 4}I", body))
    insns = decode_all(words)
    if len(insns) != count:
        raise HJError(
            f"指令条数不符：文件头写 {count}，实际译码 {len(insns)} 条"
        )
    asm = Assembly(
        words=words, pool=[], labels={}, entry=None, insn_count=count, flags=flags
    )
    if pool_sha8 is not None:
        asm._pool_sha8 = pool_sha8
    return asm


def save(asm: Assembly, base: str | Path, *, write_sym: bool = True) -> dict[str, Path]:
    """写字节码与配套文件。字节码扩展名为 .hjm（见 hj.fmts）。"""
    from . import fmts

    base = Path(base)
    base.parent.mkdir(parents=True, exist_ok=True)
    paths = {
        "bin": base.with_suffix(fmts.BYTECODE),
        "str": base.with_suffix(".str"),
        "sym": base.with_suffix(".sym"),
    }
    paths["bin"].write_bytes(asm.to_bytes())
    paths["str"].write_text(asm.str_text, encoding="utf-8")
    if write_sym:
        paths["sym"].write_text(asm.sym_json(), encoding="utf-8")
    return paths


def _bytecode_path(base: Path) -> Path:
    """优先 .hjm；兼容旧产物 .bin。"""
    from . import fmts

    new = base.with_suffix(fmts.BYTECODE)
    if new.exists():
        return new
    legacy = base.with_suffix(fmts.LEGACY_BYTECODE)
    if legacy.exists():
        return legacy
    return new


def load(base: str | Path) -> Assembly:
    base = Path(base)
    bin_path = _bytecode_path(base)
    if not bin_path.exists():
        from . import fmts

        raise HJError(
            f"找不到字节码：{base.with_suffix(fmts.BYTECODE)}（旧产物 {base.with_suffix(fmts.LEGACY_BYTECODE)} 也接受）"
        )
    str_path = base.with_suffix(".str")
    sym_path = base.with_suffix(".sym")
    asm = image_from_bytes(bin_path.read_bytes())
    sym = None
    if sym_path.exists():
        sym = json.loads(sym_path.read_text(encoding="utf-8"))
        asm.labels = dict(sym.get("labels") or {})
        asm.entry = sym.get("entry")
        asm.source = sym.get("source") or str(bin_path)
        meta = sym.get("dict") or {}
        asm.dict_fingerprint = meta.get("fingerprint") or ""
        asm.dict_patches = list(meta.get("patches") or [])
        asm.ast_hash = (sym.get("ast") or {}).get("canonical_sha256") or ""
        asm.vars = {k: list(v) for k, v in (sym.get("vars") or {}).items()}
        # 常量池权威来源是 .sym 的 strings（JSON 无损）；并校验完整性绑定
        if "strings" in sym:
            asm.pool = list(sym["strings"])
            if sym.get("pool_sha256"):
                actual = hashlib.sha256(
                    json.dumps(asm.pool, ensure_ascii=False).encode("utf-8")
                ).hexdigest()
                if actual != sym["pool_sha256"]:
                    raise HJError("常量池与语义环境凭证不一致（.sym 被篡改或损坏）")
            _check_pool_binding(asm)
            return asm
    if str_path.exists():
        text = str_path.read_text(encoding="utf-8")
        lines = text.splitlines()
        # 新格式：首行是条目数，其后逐条转义；旧格式：原样按行
        if lines and lines[0].isdigit() and int(lines[0]) <= len(lines) - 1:
            n = int(lines[0])
            def unesc(s: str) -> str:
                out, i = [], 0
                while i < len(s):
                    if s[i] == "\\" and i + 1 < len(s):
                        nxt = s[i + 1]
                        out.append({"n": "\n", "r": "\r", "\\": "\\"}.get(nxt, "\\" + nxt))
                        i += 2
                    else:
                        out.append(s[i])
                        i += 1
                return "".join(out)
            asm.pool = [unesc(l) for l in lines[1 : 1 + n]]
        else:
            asm.pool = lines if text else []
    _check_pool_binding(asm)
    return asm


def _check_pool_binding(asm: Assembly) -> None:
    """v2 字节码头部的池哈希与恢复出的常量池必须一致（篡改即拒）。"""
    sha8 = getattr(asm, "_pool_sha8", None)
    if sha8 is None:
        return  # v1 产物无绑定
    actual = hashlib.sha256(
        json.dumps(asm.pool, ensure_ascii=False).encode("utf-8")
    ).digest()[:8]
    if actual != sha8:
        raise HJError("常量池与字节码不匹配（.hjm 头部池哈希校验失败）")
