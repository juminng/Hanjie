"""HVM 指令集：寄存器表、操作码表、32 位定长编码与解码。

本模块是 spec/isa.md 的代码镜像；两者不一致时以规范为准。
"""

from __future__ import annotations

from dataclasses import dataclass

from .errors import HJDecodeError, HJError

# ---------------------------------------------------------------- 寄存器

REGS: list[str] = [
    "甲", "乙", "丙", "丁", "戊", "己", "庚", "辛", "壬", "癸",
    "子", "丑", "寅", "卯", "辰", "巳",
    "午", "未", "申", "酉", "戌", "亥",
    "乾", "坤", "震", "巽", "坎", "离", "艮", "兑", "太极", "无极",
]
REG_INDEX: dict[str, int] = {name: i for i, name in enumerate(REGS)}

VAR_FIRST, VAR_LAST = 0, 15      # 甲–巳：P2a 起不再用于变量（保留）
TEMP_FIRST, TEMP_LAST = 16, 21   # 午–亥：临时池
RESERVED_FIRST = 22              # 乾坤…兑：保留
STACK_PTR = 30                   # 太极：SP（P2a）
FRAME_PTR = 31                   # 无极：FP（P2a）
RETURN_REG = 0                   # 甲：返回值寄存器
PARAM_REGS = (0, 1, 2, 3)        # 甲乙丙丁：参数

WIDE_FLAG = 0x80
IMM9_MAX = 0x1FF

# ---------------------------------------------------------------- 指令表

# 表单 -> 有意义的字段（编码时按此校验与打包）
FORMS: dict[str, tuple[str, ...]] = {
    "none": (),
    "rd": ("rd",),
    "rr": ("rd", "rs1"),
    "rrr": ("rd", "rs1", "rs2"),
    "cmp": ("rs1", "rs2"),
    "imm": ("rd", "imm"),
    "mem": ("rd", "rs1", "imm"),
    "imr": ("rd", "rs1", "imm"),
    "target": ("imm",),
    "r1": ("rs1",),
}

# 助记符 -> (基本操作码, 表单)
OPS: dict[str, tuple[int, str]] = {
    "空": (0x00, "none"),
    "停": (0x01, "none"),
    "载": (0x02, "imm"),
    "存": (0x03, "mem"),
    "取": (0x04, "mem"),
    "移": (0x08, "rr"),
    "加": (0x09, "rrr"),
    "减": (0x0A, "rrr"),
    "乘": (0x0B, "rrr"),
    "幂": (0x52, "rrr"),   # Rd = Rs1 ** Rs2（整数快速幂；数学 ^ 记号）
    "载无": (0x53, "rd"),   # Rd = 无值（tagged: 位型 2；bare: 报错）
    "除": (0x0C, "rrr"),
    "余": (0x0D, "rrr"),
    "比": (0x10, "cmp"),
    "等": (0x11, "target"),
    "不等": (0x12, "target"),
    "大": (0x13, "target"),
    "小": (0x14, "target"),
    "大等": (0x15, "target"),
    "小等": (0x16, "target"),
    "跳": (0x17, "target"),
    "压": (0x18, "r1"),
    "弹": (0x19, "rd"),
    "返": (0x1A, "none"),
    "跳寄": (0x1B, "r1"),
    "压址": (0x1C, "target"),
    "印": (0x20, "r1"),
    "印串": (0x21, "imm"),
    "印符": (0x22, "r1"),
    # 立即数算术（v1.42 专家复盘 C-B1/B2）：Rd = Rs1 <op> #imm9（有符号 -256..255）
    "加即": (0x2D, "imr"),
    "减即": (0x2E, "imr"),
    "乘即": (0x2F, "imr"),
    # 位运算（P0 补全 1/2，v1.47）
    "位与": (0x23, "rrr"),
    "位或": (0x24, "rrr"),
    "位异": (0x25, "rrr"),
    "位反": (0x26, "rr"),
    "左移": (0x27, "rrr"),
    "右移": (0x28, "rrr"),
    # 字节/半字访问（P0 补全 2/2，v1.47）：载字/载半 零扩展
    "载字": (0x29, "mem"),
    "存字": (0x2A, "mem"),
    "载半": (0x2B, "mem"),
    "存半": (0x2C, "mem"),
    # 浮点（P1 1/2，v1.49）：寄存器里放 IEEE 754 位型
    "载浮": (0x30, "imm"),
    "加浮": (0x31, "rrr"),
    "减浮": (0x32, "rrr"),
    "乘浮": (0x33, "rrr"),
    "除浮": (0x34, "rrr"),
    "比浮": (0x35, "cmp"),
    "化整": (0x36, "rr"),
    "化浮": (0x37, "rr"),
    # 堆（P1 2/2，v1.49）：堆顶从内存上端向下分配；尺寸在 Rs1（动态）
    "分配": (0x40, "rr"),
    "释放": (0x41, "r1"),
    # 64 位整数（v1.50）：寄存器对约定（偶对齐，低半在前），32 位回绕
    "加长": (0x42, "rrr"),
    "减长": (0x43, "rrr"),
    "乘长": (0x44, "rrr"),
    "比长": (0x45, "cmp"),
    # I/O（v1.50）：单字节流。读 到 EOF 返回 -1；写 输出低 8 位
    "读": (0x50, "rd"),
    "写": (0x51, "r1"),
    # 动态字符串（v1.52）：0xA1 是 0x21|0x80 槽位，作为独立新操作码（只增不改）
    "印址": (0xA1, "r1"),
    # 裸值模式（A 阶段 1，v2.10）：处理 32 位满载数据（指令字等）时关闭 tagged
    "裸开": (0xF0, "none"),
    "裸关": (0xF1, "none"),
}

# 可以放宽的助记符：宽码 = 基本码 | WIDE_FLAG
WIDE_OPS: frozenset[str] = frozenset(
    {"载", "存", "取", "等", "不等", "大", "小", "大等", "小等", "跳", "压址",
     "加即", "减即", "乘即", "载字", "存字", "载半", "存半", "载浮"}
)

# 浮点运算助记符（寄存器按 IEEE 754 位型解释）
FLOAT_OPS: frozenset[str] = frozenset({"载浮", "加浮", "减浮", "乘浮", "除浮", "比浮", "化整", "化浮"})
# 64 位寄存器对助记符（偶对齐对：RdL/RdL+1 为低/高 32 位）
LONG_OPS: frozenset[str] = frozenset({"加长", "减长", "乘长", "比长"})

BY_CODE: dict[int, tuple[str, str]] = {code: (m, form) for m, (code, form) in OPS.items()}

# 助记符 -> 表单（供汇编器与反汇编器查询）
FORM_OF: dict[str, str] = {m: form for m, (_c, form) in OPS.items()}

# 接受“标签”操作数的助记符
TARGET_OPS: frozenset[str] = frozenset(
    {"等", "不等", "大", "小", "大等", "小等", "跳", "压址"}
)

# 接受内存操作数 [基址+偏移] 的助记符
MEM_OPS: frozenset[str] = frozenset({"存", "取", "载字", "存字", "载半", "存半"})
# 字节访问助记符（1 字节）；其余 MEM_OPS 是 32 位字
BYTE_OPS: frozenset[str] = frozenset({"载字", "存字"})
# 半字访问助记符（2 字节，小端）
HALF_OPS: frozenset[str] = frozenset({"载半", "存半"})

# 立即数按「有符号 9 位」解释的助记符（-256..255）
SIGNED_IMM9: frozenset[str] = frozenset({"加即", "减即", "乘即"})
SIGNED_IMM9_MIN, SIGNED_IMM9_MAX = -256, 255


def reg_name(index: int) -> str:
    if not 0 <= index < len(REGS):
        raise HJError(f"寄存器编号越界: {index}")
    return REGS[index]


# ---------------------------------------------------------------- 指令对象


@dataclass(frozen=True, slots=True)
class Instr:
    """一条逻辑指令（宽形式占 2 个机器字，但仍是一条指令）。"""

    mnem: str
    rd: int = 0
    rs1: int = 0
    rs2: int = 0
    imm: int = 0
    wide: bool = False
    addr: int = 0  # 指令索引

    @property
    def size(self) -> int:
        return 2 if self.wide else 1

    @property
    def form(self) -> str:
        return FORM_OF[self.mnem]


# ---------------------------------------------------------------- 编码


def encode(
    mnem: str,
    *,
    rd: int = 0,
    rs1: int = 0,
    rs2: int = 0,
    imm: int = 0,
    wide: bool = False,
) -> list[int]:
    """把一条逻辑指令编成 1 或 2 个 32 位字。"""
    if mnem not in OPS:
        raise HJError(f"未知助记符: {mnem}")
    code, form = OPS[mnem]
    if wide and mnem not in WIDE_OPS:
        raise HJError(f"「{mnem}」没有宽形式")
    for field, value in (("rd", rd), ("rs1", rs1), ("rs2", rs2)):
        if field in FORMS[form] and not 0 <= value < len(REGS):
            raise HJError(f"{mnem} 的 {field} 越界: {value}")

    if not wide:
        lo, hi = (SIGNED_IMM9_MIN, SIGNED_IMM9_MAX) if mnem in SIGNED_IMM9 else (0, IMM9_MAX)
        if not lo <= imm <= hi:
            raise HJError(f"{mnem} 的立即数 {imm} 超出 9 位范围（{lo}–{hi}）")
        word = (
            (code << 24)
            | ((rd & 0x1F) << 19)
            | ((rs1 & 0x1F) << 14)
            | ((rs2 & 0x1F) << 9)
            | (imm & IMM9_MAX)
        )
        return [word]

    # 宽载荷接受 [-2^31, 2^32-1]，负数按 32 位掩码归一（与汇编器口径一致）
    if not -(1 << 31) <= imm <= 0xFFFFFFFF:
        raise HJError(f"{mnem} 的宽载荷越界: {imm}")
    word = (
        ((code | WIDE_FLAG) << 24)
        | ((rd & 0x1F) << 19)
        | ((rs1 & 0x1F) << 14)
        | ((rs2 & 0x1F) << 9)
    )
    return [word, imm & 0xFFFFFFFF]


# ---------------------------------------------------------------- 解码


def decode(words: list[int], addr: int) -> Instr:
    """译码 addr 处的指令，做 spec/isa.md §7 的全部校验。"""
    if not 0 <= addr < len(words):
        raise HJDecodeError(f"指令指针越界: {addr}（共 {len(words)} 字）")
    word = words[addr] & 0xFFFFFFFF
    code = word >> 24
    wide = bool(code & WIDE_FLAG)
    base = code & 0x7F if wide else code
    direct = BY_CODE.get(code)          # 完整 8 位直接命中（如 0xA1 印址）＝独立操作码
    entry = direct
    if entry is None:
        entry = BY_CODE.get(base)
    if entry is None:
        raise HJDecodeError(f"非法操作码 0x{code:02X}（指令 {addr}）")
    mnem, form = entry
    if direct:
        wide = False                    # 全码操作码不走宽形式逻辑
    elif wide and mnem not in WIDE_OPS:
        raise HJDecodeError(f"「{mnem}」没有宽形式，却出现宽位（指令 {addr}）")

    rd = (word >> 19) & 0x1F
    rs1 = (word >> 14) & 0x1F
    rs2 = (word >> 9) & 0x1F
    imm9 = word & IMM9_MAX

    if wide:
        if addr + 1 >= len(words):
            raise HJDecodeError(f"宽指令缺载荷字（指令 {addr}）")
        if imm9 != 0:
            raise HJDecodeError(f"宽指令的立即数字段必须为 0（指令 {addr}）")
        imm = words[addr + 1] & 0xFFFFFFFF
    elif mnem in SIGNED_IMM9:
        imm = imm9 - 0x200 if imm9 & 0x100 else imm9
    else:
        imm = imm9

    # 未被表单使用的字段强制归零（B6：imm 与 rd/rs1/rs2 同等待遇），保证 encode(decode(x)) == x
    used = FORMS[form]
    if "rd" not in used:
        rd = 0
    if "rs1" not in used:
        rs1 = 0
    if "rs2" not in used:
        rs2 = 0
    if "imm" not in used:
        if not wide and imm9 != 0:
            raise HJDecodeError(f"「{mnem}」的立即数字段必须为 0（指令 {addr}）")
        imm = 0

    return Instr(mnem=mnem, rd=rd, rs1=rs1, rs2=rs2, imm=imm, wide=wide, addr=addr)


def validate_flow(insns, pool_len: int) -> None:
    """静态校验控制流与常量池引用（spec/isa.md §7 第 4、5 条）。

    调用方：虚拟机加载字节码时、反汇编器译码后。跳转目标必须是**指令边界**，
    常量池索引必须落在池内——这两条以前只在执行到那一条时才查，损坏的字节码
    会被反汇编器/加载器当成合法输入（漏洞审查 A1、A2）。
    """
    starts = {ins.addr for ins in insns}
    for ins in insns:
        if ins.mnem in TARGET_OPS and ins.imm not in starts:
            raise HJDecodeError(
                f"{ins.mnem} 的目标 {ins.imm} 不在指令边界上（指令 {ins.addr}）"
            )
        if ins.mnem == "印串" and not (0 <= ins.imm < pool_len):
            raise HJDecodeError(
                f"常量池索引越界: {ins.imm}（池长 {pool_len}，指令 {ins.addr}）"
            )
