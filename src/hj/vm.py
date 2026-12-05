"""HVM 模拟器：加载字节码并执行。

语义与 spec/isa.md 一一对应；所有异常路径都抛 HJVMError，由 CLI 映射到退出码 3。
"""

from __future__ import annotations

import io
import os
import struct
import sys
from dataclasses import dataclass

from . import isa
from .assembler import Assembly, decode_all
from .errors import HJVMError

MASK32 = 0xFFFFFFFF
STACK_LIMIT = 65536
DEFAULT_MEM = 1 << 16
DEFAULT_STEP_LIMIT = 10_000_000


def _fpack(f: float) -> int:
    return struct.unpack("<I", struct.pack("<f", f))[0]


def _funpack(bits: int) -> float:
    return struct.unpack("<f", struct.pack("<I", bits & MASK32))[0]


# ---------------------------------------------------------------- tagged value（A 阶段 1）
# 32 位字内用高 2 位做类型标签：整数 = 0、地址 = 1（浮点暂不 tag，留待 NaN-boxing 阶段）。
# 值域因此为 30 位（±5.3 亿），对自举链足够；内存 / 栈 / 寄存器宽度不变。
TAG_INT = 0
TAG_ADDR = 1
TAG_NONE = 2          # 无值（None）：位型 0b10
TAG_RSVD = 3          # 保留
MASK30 = 0x3FFFFFFF
NONE_VALUE = TAG_NONE  # (0 << 2) | TAG_NONE = 2


def tag_int(value: int) -> int:
    return ((int(value) & MASK30) << 2) | TAG_INT


def tag_addr(value: int) -> int:
    return ((int(value) & MASK30) << 2) | TAG_ADDR


def tag_none() -> int:
    """无值（None）的唯一表示。"""
    return NONE_VALUE


def is_none(value: int) -> bool:
    return (int(value) & 0x3) == TAG_NONE


def untag(value: int) -> int:
    v = int(value) & MASK32
    if (v & 0x3) == TAG_NONE:
        raise ValueError("无值（None）不能参与算术/内存运算")
    return v >> 2


def tag_of(value: int) -> int:
    return int(value) & 0x3


def s32(value: int) -> int:
    """把 32 位无符号数解释为有符号数。"""
    value &= MASK32
    return value - 0x100000000 if value & 0x80000000 else value


@dataclass
class VMResult:
    steps: int
    pc: int
    output: str


class VM:
    def __init__(
        self,
        asm: Assembly,
        *,
        entry: int | None = None,
        mem_size: int = DEFAULT_MEM,
        step_limit: int = DEFAULT_STEP_LIMIT,
        trace: bool = False,
        instream=None,
        bare: bool = False,
    ):
        self.asm = asm
        self.words = asm.words
        self.pool = asm.pool
        self.insns = {ins.addr: ins for ins in decode_all(asm.words)}
        isa.validate_flow(self.insns.values(), len(asm.pool))
        # 指令分派表：助记符 → 处理方法（性能：每步 O(1) 字典命中，不再线性比串）
        self._handlers = {m_: getattr(self, f"_op_{m_}") for m_ in isa.OPS}
        # 把「地址 → 指令」与「助记符 → 方法」合成一张表；地址是指令索引（稠密），用列表 O(1)
        self._steps = [None] * (max((i.addr for i in self.insns.values()), default=-1) + 1)
        for a, i in self.insns.items():
            self._steps[a] = (self._handlers[i.mnem], i)
        if entry is None:
            entry = asm.labels.get(asm.entry) if asm.entry else 0
        if entry is None or entry not in self.insns:
            raise HJVMError(f"入口地址无效: {entry}")
        self.entry = entry
        self.mem = bytearray(mem_size)
        self.heap_top = mem_size  # 堆顶从内存上端向下分配
        self.step_limit = step_limit
        self.trace = trace
        self.regs = [0] * len(isa.REGS)
        self.stack: list[int] = []
        self.z = self.l = self.g = False
        self.instream = instream or io.BytesIO()  # 读 的字节源（默认空 = EOF）
        self.tagged = os.environ.get("HJ_TAGGED") == "1"  # A 阶段 1 开关
        if bare:
            self.tagged = False

    # ------------------------------------------------------------ 内存

    def load_word(self, addr: int) -> int:
        size = len(self.mem)
        if not (0 <= addr and addr + 4 <= size):
            raise HJVMError(f"内存访问越界: 地址 {addr}，内存大小 {size}")
        return int.from_bytes(self.mem[addr : addr + 4], "little")

    def store_word(self, addr: int, value: int) -> None:
        size = len(self.mem)
        if not (0 <= addr and addr + 4 <= size):
            raise HJVMError(f"内存写入越界: 地址 {addr}，内存大小 {size}")
        self.mem[addr : addr + 4] = (value & MASK32).to_bytes(4, "little")

    def load_bytes(self, addr: int, n: int, what: str) -> int:
        size = len(self.mem)
        if not (0 <= addr and addr + n <= size):
            raise HJVMError(f"内存访问越界: {what} 地址 {addr}（{n} 字节），内存大小 {size}")
        return int.from_bytes(self.mem[addr : addr + n], "little")

    def store_bytes(self, addr: int, n: int, value: int, what: str) -> None:
        size = len(self.mem)
        if not (0 <= addr and addr + n <= size):
            raise HJVMError(f"内存写入越界: {what} 地址 {addr}（{n} 字节），内存大小 {size}")
        self.mem[addr : addr + n] = (value & ((1 << (8 * n)) - 1)).to_bytes(n, "little")

    # ------------------------------------------------------------ 执行

    def run(self, out: io.TextIOBase | None = None) -> VMResult:
        out = out or sys.stdout
        pc = self.entry
        steps = 0
        buf: list[str] = []
        while True:
            if pc >= len(self._steps) or pc < 0:
                break
            if steps >= self.step_limit:
                raise HJVMError(f"步数超限（{self.step_limit} 步），疑似死循环")
            hit = self._steps[pc]
            if hit is None:
                raise HJVMError(f"指令指针落在指令中间: {pc}")
            steps += 1
            if self.trace:
                print(f"[{pc:04d}] {hit[1].mnem}", file=sys.stderr)
            nxt = pc + hit[1].size
            pc = hit[0](hit[1], pc, nxt, out, buf)
            if pc is None:
                break
        return VMResult(steps=steps, pc=pc, output="".join(buf))

    def _push(self, value: int) -> None:
        if len(self.stack) >= STACK_LIMIT:
            raise HJVMError("值栈溢出")
        self.stack.append(value & MASK32)

    def _pop(self) -> int:
        if not self.stack:
            raise HJVMError("值栈下溢（弹/返 无数据）")
        return self.stack.pop()

    def _op_空(self, ins, pc, nxt, out, buf):
        r = self.regs
        return nxt

    def _op_停(self, ins, pc, nxt, out, buf):
        r = self.regs
        return None

    def _op_裸开(self, ins, pc, nxt, out, buf):
        self.tagged = False
        return nxt

    def _op_裸关(self, ins, pc, nxt, out, buf):
        self.tagged = True
        return nxt

    def _op_载无(self, ins, pc, nxt, out, buf):
        """Rd = 无值（原始位型 2，不贴标签）。"""
        self.regs[ins.rd] = NONE_VALUE
        return nxt

    def _op_载(self, ins, pc, nxt, out, buf):
        r = self.regs
        if self.tagged:
            r[ins.rd] = tag_int(ins.imm)
        else:
            r[ins.rd] = ins.imm & MASK32
        return nxt

    def _op_存(self, ins, pc, nxt, out, buf):
        r = self.regs
        base = untag(r[ins.rs1]) if self.tagged else r[ins.rs1]
        self.store_word(base + ins.imm, r[ins.rd])
        return nxt

    def _op_取(self, ins, pc, nxt, out, buf):
        r = self.regs
        base = untag(r[ins.rs1]) if self.tagged else r[ins.rs1]
        r[ins.rd] = self.load_word(base + ins.imm)
        return nxt

    def _op_移(self, ins, pc, nxt, out, buf):
        r = self.regs
        r[ins.rd] = r[ins.rs1]
        return nxt

    def _op_加(self, ins, pc, nxt, out, buf):
        r = self.regs
        if self.tagged:
            a, b = untag(r[ins.rs1]), untag(r[ins.rs2])
            r[ins.rd] = tag_int((a + b))
        else:
            r[ins.rd] = (r[ins.rs1] + r[ins.rs2]) & MASK32
        return nxt

    def _op_减(self, ins, pc, nxt, out, buf):
        r = self.regs
        if self.tagged:
            a, b = untag(r[ins.rs1]), untag(r[ins.rs2])
            r[ins.rd] = tag_int((a - b))
        else:
            r[ins.rd] = (r[ins.rs1] - r[ins.rs2]) & MASK32
        return nxt

    def _op_乘(self, ins, pc, nxt, out, buf):
        r = self.regs
        if self.tagged:
            a, b = untag(r[ins.rs1]), untag(r[ins.rs2])
            r[ins.rd] = tag_int((a * b))
        else:
            r[ins.rd] = (r[ins.rs1] * r[ins.rs2]) & MASK32
        return nxt

    def _op_幂(self, ins, pc, nxt, out, buf):
        r = self.regs
        if self.tagged:
            base, exp = untag(r[ins.rs1]), untag(r[ins.rs2])
        else:
            base, exp = r[ins.rs1], r[ins.rs2]
        if exp < 0:
            raise HJError("乘方指数不能为负")
        result, b, e = 1, base & MASK32, exp
        while e > 0:
            if e & 1:
                result = (result * b) & MASK32
            b = (b * b) & MASK32
            e >>= 1
        r[ins.rd] = tag_int(result) if self.tagged else result
        return nxt

    def _op_加即(self, ins, pc, nxt, out, buf):
        r = self.regs
        if self.tagged:
            r[ins.rd] = tag_int(untag(r[ins.rs1]) + s32(ins.imm))
        else:
            r[ins.rd] = (r[ins.rs1] + s32(ins.imm)) & MASK32
        return nxt

    def _op_减即(self, ins, pc, nxt, out, buf):
        r = self.regs
        if self.tagged:
            r[ins.rd] = tag_int(untag(r[ins.rs1]) - s32(ins.imm))
        else:
            r[ins.rd] = (r[ins.rs1] - s32(ins.imm)) & MASK32
        return nxt

    def _op_乘即(self, ins, pc, nxt, out, buf):
        r = self.regs
        if self.tagged:
            r[ins.rd] = tag_int(untag(r[ins.rs1]) * s32(ins.imm))
        else:
            r[ins.rd] = (r[ins.rs1] * s32(ins.imm)) & MASK32
        return nxt

    def _op_位与(self, ins, pc, nxt, out, buf):
        r = self.regs
        if self.tagged:
            r[ins.rd] = tag_int(untag(r[ins.rs1]) & untag(r[ins.rs2]))
        else:
            r[ins.rd] = r[ins.rs1] & r[ins.rs2]
        return nxt

    def _op_位或(self, ins, pc, nxt, out, buf):
        r = self.regs
        if self.tagged:
            r[ins.rd] = tag_int(untag(r[ins.rs1]) | untag(r[ins.rs2]))
        else:
            r[ins.rd] = r[ins.rs1] | r[ins.rs2]
        return nxt

    def _op_位异(self, ins, pc, nxt, out, buf):
        r = self.regs
        if self.tagged:
            r[ins.rd] = tag_int(untag(r[ins.rs1]) ^ untag(r[ins.rs2]))
        else:
            r[ins.rd] = r[ins.rs1] ^ r[ins.rs2]
        return nxt

    def _op_位反(self, ins, pc, nxt, out, buf):
        r = self.regs
        if self.tagged:
            r[ins.rd] = tag_int(~untag(r[ins.rs1]))
        else:
            r[ins.rd] = (~r[ins.rs1]) & MASK32
        return nxt

    def _op_左移(self, ins, pc, nxt, out, buf):
        r = self.regs
        if self.tagged:
            r[ins.rd] = tag_int(untag(r[ins.rs1]) << (untag(r[ins.rs2]) & 31))
        else:
            r[ins.rd] = (r[ins.rs1] << (r[ins.rs2] & 31)) & MASK32
        return nxt

    def _op_右移(self, ins, pc, nxt, out, buf):
        r = self.regs
        if self.tagged:
            r[ins.rd] = tag_int(s32(untag(r[ins.rs1])) >> (untag(r[ins.rs2]) & 31))
        else:
            # 算术右移：符号扩展
            r[ins.rd] = (s32(r[ins.rs1]) >> (r[ins.rs2] & 31)) & MASK32
        return nxt

    def _op_载字(self, ins, pc, nxt, out, buf):
        r = self.regs
        base = untag(r[ins.rs1]) if self.tagged else r[ins.rs1]
        r[ins.rd] = tag_int(self.load_bytes(base + ins.imm, 1, "载字")) if self.tagged else self.load_bytes(base + ins.imm, 1, "载字")
        return nxt

    def _op_存字(self, ins, pc, nxt, out, buf):
        r = self.regs
        base = untag(r[ins.rs1]) if self.tagged else r[ins.rs1]
        val = untag(r[ins.rd]) if self.tagged else r[ins.rd]
        self.store_bytes(base + ins.imm, 1, val, "存字")
        return nxt

    def _op_载半(self, ins, pc, nxt, out, buf):
        r = self.regs
        base = untag(r[ins.rs1]) if self.tagged else r[ins.rs1]
        r[ins.rd] = tag_int(self.load_bytes(base + ins.imm, 2, "载半")) if self.tagged else self.load_bytes(base + ins.imm, 2, "载半")
        return nxt

    def _op_存半(self, ins, pc, nxt, out, buf):
        r = self.regs
        base = untag(r[ins.rs1]) if self.tagged else r[ins.rs1]
        val = untag(r[ins.rd]) if self.tagged else r[ins.rd]
        self.store_bytes(base + ins.imm, 2, val, "存半")
        return nxt

    def _op_载浮(self, ins, pc, nxt, out, buf):
        r = self.regs
        r[ins.rd] = ins.imm & MASK32  # 位型
        return nxt

    def _op_加浮(self, ins, pc, nxt, out, buf):
        r = self.regs
        r[ins.rd] = _fpack(_funpack(r[ins.rs1]) + _funpack(r[ins.rs2]))
        return nxt

    def _op_减浮(self, ins, pc, nxt, out, buf):
        r = self.regs
        r[ins.rd] = _fpack(_funpack(r[ins.rs1]) - _funpack(r[ins.rs2]))
        return nxt

    def _op_乘浮(self, ins, pc, nxt, out, buf):
        r = self.regs
        r[ins.rd] = _fpack(_funpack(r[ins.rs1]) * _funpack(r[ins.rs2]))
        return nxt

    def _op_除浮(self, ins, pc, nxt, out, buf):
        r = self.regs
        a, b = _funpack(r[ins.rs1]), _funpack(r[ins.rs2])
        try:
            v = a / b
        except ZeroDivisionError:
            v = float("nan") if a == 0 else float("inf") if (a > 0) == (b >= 0) else float("-inf")
        except OverflowError:
            v = float("inf") if (a > 0) == (b > 0) else float("-inf")
        r[ins.rd] = _fpack(v)
        return nxt

    def _op_比浮(self, ins, pc, nxt, out, buf):
        r = self.regs
        a, b = _funpack(r[ins.rs1]), _funpack(r[ins.rs2])
        self.z = a == b
        self.l = a < b
        self.g = a > b  # NaN 参与时三者全为 False（IEEE 语义）
        return nxt

    def _op_化整(self, ins, pc, nxt, out, buf):
        r = self.regs
        f = _funpack(r[ins.rs1])
        if f != f or f in (float("inf"), float("-inf")) or not (-2 ** 31 <= f < 2 ** 31):
            raise HJVMError(f"化整 数值不可表示: {f}")
        r[ins.rd] = tag_int(int(f)) if self.tagged else (int(f) & MASK32)  # 向零截断
        return nxt

    def _op_化浮(self, ins, pc, nxt, out, buf):
        r = self.regs
        if self.tagged:
            r[ins.rd] = _fpack(float(s32(untag(r[ins.rs1]))))
        else:
            r[ins.rd] = _fpack(float(s32(r[ins.rs1])))
        return nxt

    def _op_分配(self, ins, pc, nxt, out, buf):
        r = self.regs
        n = (untag(r[ins.rs1]) if self.tagged else r[ins.rs1]) & 0x7FFFFFFF  # 尺寸按非负解释
        self.heap_top -= n
        if self.heap_top < 0:
            raise HJVMError("堆空间耗尽（分配越界）")
        # 堆与栈对撞检测：栈顶（太极）超过堆顶即视为冲突
        if self.heap_top < self.regs[isa.STACK_PTR]:
            raise HJVMError("堆与栈对撞（内存不足）")
        r[ins.rd] = tag_addr(self.heap_top) if self.tagged else self.heap_top
        return nxt

    def _op_释放(self, ins, pc, nxt, out, buf):
        r = self.regs
        # v1 占位：无空闲链表，标记语义留 P2；地址合法性只做软校验
        addr = untag(r[ins.rs1]) if self.tagged else r[ins.rs1]
        if not 0 <= addr < len(self.mem):
            raise HJVMError(f"释放 的地址无效: {addr}")
        return nxt
    def _op_加长(self, ins, pc, nxt, out, buf):
        r = self.regs
        for x, name in ((ins.rd, "Rd"), (ins.rs1, "Rs1"), (ins.rs2, "Rs2")):
            if x % 2 or x >= 31:
                raise HJVMError(f"加长 的 {name} 必须是偶寄存器且 ≤ 30（寄存器对约定）")
        a = r[ins.rs1] | (r[ins.rs1 + 1] << 32)
        b = r[ins.rs2] | (r[ins.rs2 + 1] << 32)
        v = (a + b) & 0xFFFFFFFFFFFFFFFF
        r[ins.rd] = v & 0xFFFFFFFF
        r[ins.rd + 1] = (v >> 32) & 0xFFFFFFFF
        return nxt

    def _op_减长(self, ins, pc, nxt, out, buf):
        r = self.regs
        for x, name in ((ins.rd, "Rd"), (ins.rs1, "Rs1"), (ins.rs2, "Rs2")):
            if x % 2 or x >= 31:
                raise HJVMError(f"减长 的 {name} 必须是偶寄存器且 ≤ 30（寄存器对约定）")
        a = r[ins.rs1] | (r[ins.rs1 + 1] << 32)
        b = r[ins.rs2] | (r[ins.rs2 + 1] << 32)
        v = (a - b) & 0xFFFFFFFFFFFFFFFF
        r[ins.rd] = v & 0xFFFFFFFF
        r[ins.rd + 1] = (v >> 32) & 0xFFFFFFFF
        return nxt

    def _op_乘长(self, ins, pc, nxt, out, buf):
        r = self.regs
        for x, name in ((ins.rd, "Rd"), (ins.rs1, "Rs1"), (ins.rs2, "Rs2")):
            if x % 2 or x >= 31:
                raise HJVMError(f"乘长 的 {name} 必须是偶寄存器且 ≤ 30（寄存器对约定）")
        a = r[ins.rs1] | (r[ins.rs1 + 1] << 32)
        b = r[ins.rs2] | (r[ins.rs2 + 1] << 32)
        v = (a * b) & 0xFFFFFFFFFFFFFFFF
        r[ins.rd] = v & 0xFFFFFFFF
        r[ins.rd + 1] = (v >> 32) & 0xFFFFFFFF
        return nxt

    def _op_比长(self, ins, pc, nxt, out, buf):
        r = self.regs
        for x, name in ((ins.rs1, "Rs1"), (ins.rs2, "Rs2")):
            if x % 2 or x >= 31:
                raise HJVMError(f"比长 的 {name} 必须是偶寄存器且 ≤ 30（寄存器对约定）")
        a = r[ins.rs1] | (r[ins.rs1 + 1] << 32)
        b = r[ins.rs2] | (r[ins.rs2 + 1] << 32)
        a = a - 0x10000000000000000 if a & 0x8000000000000000 else a
        b = b - 0x10000000000000000 if b & 0x8000000000000000 else b
        self.z = a == b
        self.l = a < b
        self.g = a > b
        return nxt

    def _op_读(self, ins, pc, nxt, out, buf):
        r = self.regs
        b = self.instream.read(1)
        val = b[0] if b else 0xFFFFFFFF  # EOF → -1
        r[ins.rd] = tag_int(val) if self.tagged else val
        return nxt

    def _op_写(self, ins, pc, nxt, out, buf):
        r = self.regs
        val = untag(r[ins.rs1]) if self.tagged else r[ins.rs1]
        ch = chr(val & 0xFF)  # latin-1 直通输出
        out.write(ch)
        buf.append(ch)
        return nxt

    def _op_印址(self, ins, pc, nxt, out, buf):
        r = self.regs
        # 打印内存中的 NUL 结尾字符串（latin-1 直通）
        addr = untag(r[ins.rs1]) if self.tagged else r[ins.rs1]
        if not 0 <= addr < len(self.mem):
            raise HJVMError(f"印址 的地址无效: {addr}")
        chars = []
        while addr < len(self.mem):
            b = self.mem[addr]
            if b == 0:
                break
            chars.append(chr(b))
            addr += 1
        text = "".join(chars)
        out.write(text)
        buf.append(text)
        return nxt

    def _op_除(self, ins, pc, nxt, out, buf):
        r = self.regs
        if self.tagged:
            a, b = s32(untag(r[ins.rs1])), s32(untag(r[ins.rs2]))
        else:
            a, b = s32(r[ins.rs1]), s32(r[ins.rs2])
        if b == 0:
            raise HJVMError("除零")
        # 修复（S6/B3）：|被除数|=2^31 且除数为 -1 时商超出 32 位有符号范围，必须拒绝
        if a == -0x80000000 and b == -1:
            raise HJVMError("除溢出（-2^31 ÷ -1 超出 32 位有符号范围）")
        q = abs(a) // abs(b)
        if (a < 0) != (b < 0):
            q = -q
        r[ins.rd] = tag_int(q) if self.tagged else (q & MASK32)
        return nxt

    def _op_余(self, ins, pc, nxt, out, buf):
        r = self.regs
        if self.tagged:
            a, b = s32(untag(r[ins.rs1])), s32(untag(r[ins.rs2]))
        else:
            a, b = s32(r[ins.rs1]), s32(r[ins.rs2])
        if b == 0:
            raise HJVMError("除零")
        if a == -0x80000000 and b == -1:
            raise HJVMError("余溢出（-2^31 ÷ -1 超出 32 位有符号范围）")
        q = abs(a) // abs(b)
        if (a < 0) != (b < 0):
            q = -q
        r[ins.rd] = tag_int(a - q * b) if self.tagged else ((a - q * b) & MASK32)
        return nxt

    def _op_比(self, ins, pc, nxt, out, buf):
        r = self.regs
        if self.tagged:
            a, b = s32(untag(r[ins.rs1])), s32(untag(r[ins.rs2]))
        else:
            a, b = s32(r[ins.rs1]), s32(r[ins.rs2])
        self.z = a == b
        self.l = a < b
        self.g = a > b
        return nxt

    def _op_等(self, ins, pc, nxt, out, buf):
        r = self.regs
        return ins.imm if self.z else nxt

    def _op_不等(self, ins, pc, nxt, out, buf):
        r = self.regs
        return nxt if self.z else ins.imm

    def _op_大(self, ins, pc, nxt, out, buf):
        r = self.regs
        return ins.imm if self.g else nxt

    def _op_小(self, ins, pc, nxt, out, buf):
        r = self.regs
        return ins.imm if self.l else nxt

    def _op_大等(self, ins, pc, nxt, out, buf):
        r = self.regs
        return ins.imm if (self.g or self.z) else nxt

    def _op_小等(self, ins, pc, nxt, out, buf):
        r = self.regs
        return ins.imm if (self.l or self.z) else nxt

    def _op_跳(self, ins, pc, nxt, out, buf):
        r = self.regs
        return ins.imm

    def _op_跳寄(self, ins, pc, nxt, out, buf):
        r = self.regs
        # 修复（S2）：寄存器间接跳也要校验目标落在指令区内，不允许静默越界停机
        target = r[ins.rs1]
        if self.tagged and tag_of(target) != 0:
            target = untag(target)
        if target not in self.insns:
            raise HJVMError(f"跳寄 的目标地址无效: {target}（指令数 {len(self.insns)}）")
        return target

    def _op_压(self, ins, pc, nxt, out, buf):
        r = self.regs
        self._push(r[ins.rs1])
        return nxt

    def _op_压址(self, ins, pc, nxt, out, buf):
        r = self.regs
        self._push(ins.imm)
        return nxt

    def _op_弹(self, ins, pc, nxt, out, buf):
        r = self.regs
        r[ins.rd] = self._pop()
        return nxt

    def _op_返(self, ins, pc, nxt, out, buf):
        r = self.regs
        target = self._pop()
        if target not in self.insns:
            raise HJVMError(
                f"返 的目标地址无效: {target}（不在任何指令边界上）"
            )
        return target

    def _op_印(self, ins, pc, nxt, out, buf):
        r = self.regs
        text = str(s32(untag(r[ins.rs1]))) if self.tagged else str(s32(r[ins.rs1]))
        out.write(text + "\n")
        buf.append(text + "\n")
        return nxt

    def _op_印串(self, ins, pc, nxt, out, buf):
        r = self.regs
        if not 0 <= ins.imm < len(self.pool):
            raise HJVMError(f"常量池索引越界: {ins.imm}（池长 {len(self.pool)}）")
        out.write(self.pool[ins.imm] + "\n")
        buf.append(self.pool[ins.imm] + "\n")
        return nxt

    def _op_印符(self, ins, pc, nxt, out, buf):
        r = self.regs
        code = (untag(r[ins.rs1]) if self.tagged else r[ins.rs1]) & 0x10FFFF
        # 修复（S3/D6）：拒绝 Unicode 代理区，避免输出层裸崩溃（UnicodeEncodeError）
        if 0xD800 <= code <= 0xDFFF:
            raise HJVMError(f"印符 非法码位 U+{code:04X}（代理区）")
        ch = chr(code)
        out.write(ch)
        buf.append(ch)
        return nxt

    def _exec(self, ins, pc, nxt, out, buf):
        handler = self._handlers.get(ins.mnem)
        if handler is None:
            raise HJVMError(f"未实现的指令: {ins.mnem}")
        return handler(ins, pc, nxt, out, buf)

