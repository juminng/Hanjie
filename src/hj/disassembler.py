"""HVM 反汇编器：机器字 → 可重新汇编的 `.hvm` 文本。

输出遵守 spec/bytecode.md §7：只写助记符，宽度由操作数数值隐含决定，
因此“汇编 → 反汇编 → 汇编”必须得到逐字节相同的二进制。
"""

from __future__ import annotations

from . import isa
from .assembler import Assembly, decode_all
from .textutil import quote

HEADER = "; HJVM v{version} · {count} 条指令 · {strings} 个字符串"


def _mem(base: int, off: int) -> str:
    name = isa.REGS[base]
    if off < 0:
        return f"[{name}-{abs(off)}]"
    return f"[{name}+{off}]"


def format_instr(ins: isa.Instr, names: dict[int, str], pool: list[str]) -> str:
    m = ins.mnem
    form = ins.form
    r = lambda i: isa.REGS[i]  # noqa: E731

    if form == "none":
        return m
    if form == "rd":
        return f"{m} {r(ins.rd)}"
    if form == "rr":
        return f"{m} {r(ins.rd)}, {r(ins.rs1)}"
    if form == "rrr":
        return f"{m} {r(ins.rd)}, {r(ins.rs1)}, {r(ins.rs2)}"
    if form == "cmp":
        return f"{m} {r(ins.rs1)}, {r(ins.rs2)}"
    if form == "r1":
        return f"{m} {r(ins.rs1)}"
    if form == "target":
        return f"{m} {names.get(ins.imm, f'L{ins.imm}')}"
    if form == "imm":
        if m == "印串":
            if 0 <= ins.imm < len(pool):
                return f"{m} {quote(pool[ins.imm])}"
            return f"{m} #{ins.imm}"
        return f"{m} {r(ins.rd)}, #{ins.imm}"
    if form == "mem":
        mem = _mem(ins.rs1, ins.imm)
        if m in ("存", "存字", "存半"):
            return f"{m} {mem}, {r(ins.rd)}"
        return f"{m} {r(ins.rd)}, {mem}"
    if form == "imr":
        return f"{m} {r(ins.rd)}, {r(ins.rs1)}, #{ins.imm}"
    raise ValueError(f"未知表单: {form}")


def disassemble(asm: Assembly, *, use_sym: bool = True) -> str:
    insns = decode_all(asm.words)
    isa.validate_flow(insns, len(asm.pool))
    starts = {ins.addr for ins in insns}

    names: dict[int, str] = {}
    if use_sym:
        for name, addr in asm.labels.items():
            if addr in starts and addr not in names:
                names[addr] = name

    targets = {ins.imm for ins in insns if ins.mnem in isa.TARGET_OPS}
    for addr in sorted(targets):
        names.setdefault(addr, f"L{addr}")

    lines = [
        HEADER.format(version=2, count=len(insns), strings=len(asm.pool)),
    ]
    if asm.entry:
        lines.append(f".入口 {asm.entry}")
    for ins in insns:
        if ins.addr in names:
            lines.append(f"{names[ins.addr]}:")
        lines.append(f"    {format_instr(ins, names, asm.pool)}")
    return "\n".join(lines) + "\n"
