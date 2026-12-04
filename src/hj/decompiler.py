"""HVM 字节码 → 汉界 AST（P3）。

反编译不靠"猜"：本编译器生成的字节码有固定骨架（见 `spec/frames.md` 与 `spec/decompile.md`），
反编译器按骨架识别——帧序言、表达式折叠、调用序列、if / while 形状、断/续 跳转。
**认不出的序列直接报错**，不输出"差不多"的源码。

三条不变量（对应白皮书 5.2）：
1. 每个函数都必须以识别出的帧序言开始（否则报错，绝不把垃圾当函数）；
2. 调用点的 压/弹 必须逐一对上，否则报"孤立 压/弹"；
3. 控制流只接受 if 菱形与 while 回边两种形状，其余形状报错。
"""

from __future__ import annotations

from . import ast_nodes as A
from . import isa
from .assembler import Assembly, decode_all
from .errors import HJError

FP = isa.FRAME_PTR       # 31 无极
SP = isa.STACK_PTR       # 30 太极
RET = isa.RETURN_REG     # 0 甲
PARAMS = isa.PARAM_REGS  # 0..3

BIN_OF = {"加": "+", "减": "-", "乘": "*", "除": "/", "余": "%",
          "位与": "&", "位或": "|", "位异": "^", "左移": "<<", "右移": ">>"}
FBIN_OF = {"加浮": "+", "减浮": "-", "乘浮": "*", "除浮": "/"}
IMR_OF = {"加即": "+", "减即": "-", "乘即": "*"}
# 代码生成用 INVERT[op] 跳到假分支，这里反推：跳转助记符 → 真实条件算符
COND_OF = {"不等": "?=", "等": "!=", "小等": ">", "大等": "<", "小": ">=", "大": "<="}


def _f32(bits: int) -> float:
    import struct
    return struct.unpack("<f", struct.pack("<I", bits & 0xFFFFFFFF))[0]


class Decompiler:
    def __init__(self, asm: Assembly):
        self.asm = asm
        self.insns = decode_all(asm.words)
        if not self.insns:
            raise HJError("字节码为空，无法反编译")
        self.by_addr = {ins.addr: ins for ins in self.insns}
        self.end = self.insns[-1].addr + self.insns[-1].size
        self.var_table = dict(asm.vars or {})
        self.exprs: dict[int, object] = {}
        self.pending_addr: dict[int, tuple] = {}   # 下标地址计算 → (基址名表达式, 下标表达式)
        self.ret_set = False
        self.loops: list[tuple[int, int]] = []
        self.slots: list[str] = []
        self.func_end = self.end
        self.func_names: dict[int, str] = {}

    # ------------------------------------------------------------ 工具

    def next_addr(self, addr: int) -> int:
        return addr + self.by_addr[addr].size

    def at(self, addr: int):
        return self.by_addr.get(addr)

    def label_at(self, addr: int) -> str | None:
        for name, target in (self.asm.labels or {}).items():
            if target == addr:
                return name
        # 没有 .sym 时，用"帧序言扫描"得到的函数名兜底
        return self.func_names.get(addr)

    def slot_name(self, slot: int) -> str:
        if 0 <= slot < len(self.slots):
            return self.slots[slot]
        return f"变量_{slot + 1}"

    def fail(self, addr: int, why: str) -> None:
        raise HJError(f"反编译失败（指令 {addr}）：{why}")

    # ------------------------------------------------------------ 入口

    def decompile(self) -> A.Program:
        funcs = self.functions()
        body = []
        for idx, (name, start) in enumerate(funcs):
            end = funcs[idx + 1][1] if idx + 1 < len(funcs) else self.end
            body.append(self.parse_function(name, start, end))
        return A.Program(body=body)

    def functions(self) -> list[tuple[str, int]]:
        labels = self.asm.labels or {}
        found = [(n, a) for n, a in labels.items() if not n.startswith("_L")]
        if found:
            found = sorted(found, key=lambda pair: pair[1])
            self.func_names = {addr: name for name, addr in found}
            return found
        # 没有 .sym：按帧序言扫描，名字退化为 函数_N
        out: list[tuple[str, int]] = []
        for ins in self.insns:
            if ins.mnem != "压" or ins.rs1 != FP:
                continue
            nxt = self.at(self.next_addr(ins.addr))
            if nxt and nxt.mnem == "移" and nxt.rd == FP and nxt.rs1 == SP:
                out.append((f"函数_{len(out) + 1}", ins.addr))
        if not out:
            raise HJError("找不到任何帧序言，无法反编译（不是本编译器生成的字节码？）")
        self.func_names = {addr: name for name, addr in out}
        return out

    # ------------------------------------------------------------ 函数

    def parse_function(self, name: str, start: int, end: int) -> A.FuncDef:
        self.exprs = {}
        self.pending_addr = {}
        self.ret_set = False
        self.loops = []
        self.func_end = end
        self.slots = list(self.var_table.get(name) or [])

        ins = self.at(start)
        if not (ins and ins.mnem == "压" and ins.rs1 == FP):
            self.fail(start, "函数入口缺少「压 无极」序言")
        pc = self.next_addr(start)

        ins = self.at(pc)
        if not (ins and ins.mnem == "移" and ins.rd == FP and ins.rs1 == SP):
            self.fail(pc, "序言里缺少「移 无极, 太极」")

        pc = self.next_addr(pc)
        # 可选：载 Rx,#F ; 加 太极,太极,Rx
        ins = self.at(pc)
        if ins and ins.mnem == "载":
            nxt = self.at(self.next_addr(pc))
            if nxt and nxt.mnem == "加" and nxt.rd == SP and nxt.rs1 == SP:
                pc = self.next_addr(self.next_addr(pc))

        params: list[str] = []
        while True:
            ins = self.at(pc)
            if not (ins and ins.mnem == "存" and ins.rs1 == FP and ins.rd in PARAMS):
                break
            slot = ins.imm // 4
            if slot != len(params):
                self.fail(pc, "参数落槽顺序不连续")
            params.append(self.slot_name(slot))
            pc = self.next_addr(pc)

        body, pc, how = self.parse_block(pc, {end})
        if how is None and pc != end:
            self.fail(pc, "函数体没有以「返」或「停」结尾")
        return A.FuncDef(name=name, params=params, body=body, line=0)

    # ------------------------------------------------------------ 语句块

    def parse_block(self, pc: int, stops: set) -> tuple[list, int, str | None]:
        stmts: list = []
        while True:
            if pc in stops:
                return stmts, pc, None
            ins = self.at(pc)
            if ins is None:
                return stmts, pc, None

            # 尾声：移 太极,无极 ; 弹 无极 ; 返 / 停
            if ins.mnem == "移" and ins.rd == SP and ins.rs1 == FP:
                nxt = self.at(self.next_addr(pc))
                if not (nxt and nxt.mnem == "弹" and nxt.rd == FP):
                    self.fail(pc, "帧收尾缺少「弹 无极」")
                after = self.at(self.next_addr(nxt.addr))
                if after is None:
                    self.fail(nxt.addr, "帧收尾后缺少 返/停")
                if after.mnem == "返":
                    value = self.exprs.get(RET) if self.ret_set else None
                    self.ret_set = False
                    stmts.append(A.Return(value=value, line=0))
                    return stmts, self.next_addr(after.addr), "return"
                if after.mnem == "停":
                    return stmts, self.next_addr(after.addr), "end"
                self.fail(after.addr, "帧收尾后既不是 返 也不是 停")

            prefix = self._call_prefix(pc)
            if prefix is not None:
                call, ret_reg, pc2 = self.parse_call(pc)
                if ret_reg is None or not self._used_later(ret_reg, pc2):
                    stmts.append(A.ExprStmt(expr=call, line=0))
                pc = pc2
                continue

            # 数组/动态字符串形状（v1.53）：必须在通用折叠之前尝试
            shape = self._try_shape(pc)
            if shape is not None:
                kind, node, pc2 = shape
                if kind == "stmt":
                    stmts.append(node)
                    pc = pc2
                    continue
                pc = pc2  # addr / expr 形状：状态已记录，继续折叠
                continue

            if ins.mnem == "取":
                if ins.rs1 in self.pending_addr:
                    base, idx = self.pending_addr.pop(ins.rs1)
                    self.exprs[ins.rd] = A.Index(value=base, index=idx, line=0)
                    pc = self.next_addr(pc)
                    continue
                if ins.rs1 != FP:
                    self.fail(pc, "只认识以帧指针为基址的「取」")
                self.exprs[ins.rd] = A.Name(id=self.slot_name(ins.imm // 4), line=0)
                pc = self.next_addr(pc)
                continue
            if ins.mnem == "载":
                self.exprs[ins.rd] = A.Literal(value=_s32(ins.imm), line=0)
                pc = self.next_addr(pc)
                continue
            if ins.mnem == "载浮":
                self.exprs[ins.rd] = A.Literal(value=_f32(ins.imm), line=0)
                pc = self.next_addr(pc)
                continue
            if ins.mnem in FBIN_OF:
                left = self.exprs.get(ins.rs1)
                right = self.exprs.get(ins.rs2)
                self.exprs[ins.rd] = A.BinOp(op=FBIN_OF[ins.mnem], left=left, right=right, line=0)
                pc = self.next_addr(pc)
                continue
            if ins.mnem in IMR_OF:
                left = self.exprs.get(ins.rs1)
                right = A.Literal(value=_s32(ins.imm), line=0)
                self.exprs[ins.rd] = A.BinOp(op=IMR_OF[ins.mnem], left=left, right=right, line=0)
                pc = self.next_addr(pc)
                continue
            if ins.mnem in ("化整", "化浮"):
                arg = self.exprs.get(ins.rs1)
                self.exprs[ins.rd] = A.Call(name=ins.mnem, args=[arg], line=0)
                pc = self.next_addr(pc)
                continue
            if ins.mnem == "位反":
                self.exprs[ins.rd] = A.UnaryOp(op="~", operand=self.exprs.get(ins.rs1), line=0)
                pc = self.next_addr(pc)
                continue
            if ins.mnem == "移":
                if ins.rd == RET:
                    self.ret_set = True
                self.exprs[ins.rd] = self.exprs.get(ins.rs1)
                pc = self.next_addr(pc)
                continue
            if ins.mnem in BIN_OF:
                left = self.exprs.get(ins.rs1)
                right = self.exprs.get(ins.rs2)
                if ins.mnem == "减" and isinstance(left, A.Literal) and left.value == 0:
                    # 代码生成没有「取负」指令，用「0 - x」表示；这里还原成 -x
                    node = A.UnaryOp(op="-", operand=right, line=0)
                else:
                    node = A.BinOp(op=BIN_OF[ins.mnem], left=left, right=right, line=0)
                self.exprs[ins.rd] = node
                pc = self.next_addr(pc)
                continue
            if ins.mnem == "存":
                if ins.rs1 in self.pending_addr:
                    base, idx = self.pending_addr.pop(ins.rs1)
                    stmts.append(A.IndexAssign(name=base.id if isinstance(base, A.Name) else "",
                                               index=idx, value=self.exprs.get(ins.rd), line=0))
                    pc = self.next_addr(pc)
                    continue
                if ins.rs1 != FP:
                    self.fail(pc, "只认识以帧指针为基址的「存」")
                stmts.append(
                    A.Assign(
                        name=self.slot_name(ins.imm // 4),
                        value=self.exprs.get(ins.rd),
                        line=0,
                    )
                )
                pc = self.next_addr(pc)
                continue
            if ins.mnem == "印":
                stmts.append(A.Print(arg=self.exprs.get(ins.rs1), line=0))
                pc = self.next_addr(pc)
                continue
            if ins.mnem == "印串":
                if not 0 <= ins.imm < len(self.asm.pool):
                    self.fail(pc, f"常量池索引越界：{ins.imm}")
                stmts.append(A.Print(arg=A.Literal(value=self.asm.pool[ins.imm], line=0), line=0))
                pc = self.next_addr(pc)
                continue
            if ins.mnem in ("比", "比浮"):
                node, pc = self.parse_branch(pc)
                stmts.append(node)
                continue
            if ins.mnem == "印址":
                stmts.append(A.Print(arg=self.exprs.get(ins.rs1), line=0))
                pc = self.next_addr(pc)
                continue
            if ins.mnem == "跳":
                target = ins.imm
                if self.loops:
                    head, end = self.loops[-1]
                    if target == end:
                        stmts.append(A.Break(line=0))
                        pc = self.next_addr(pc)
                        continue
                    if target == head:
                        stmts.append(A.Continue(line=0))
                        pc = self.next_addr(pc)
                        continue
                return stmts, pc, "jump"
            if ins.mnem in ("压", "弹"):
                self.fail(pc, "孤立的「压/弹」：调用约定没能对齐")
            self.fail(pc, f"不认识的指令「{ins.mnem}」")

    def _try_shape(self, pc: int):
        """识别数组声明/下标地址计算/串读/运行时接 的指令形状。

        返回 ("stmt", node, next_pc) 或 ("addr", None, next_pc)（记录 pending_addr 后继续）
        或 ("expr", node, next_pc) 或 None。
        """
        ins = self.at(pc)
        if ins is None:
            return None

        # 取字(串, 下标)：加 addr,base,idx ; 载字 addr,[addr+0]
        if ins.mnem == "加":
            i2 = self.at(self.next_addr(pc))
            if (i2 and i2.mnem == "载字" and i2.rs1 == ins.rd and i2.rd == ins.rd
                    and i2.imm == 0):
                node = A.Call(name="取字",
                              args=[self.exprs.get(ins.rs1), self.exprs.get(ins.rs2)],
                              line=0)
                self.exprs[ins.rd] = node
                return ("expr", node, self.next_addr(i2.addr))

        # 运行时 接：载 len1,#0 起头的「测长×2 + 分配 + 拷贝×2 + 补 NUL」模板
        if ins.mnem == "载" and ins.imm == 0:
            hit = self._try_concat(pc)
            if hit is not None:
                return hit

        # 数组声明：乘即 base,size,#4 ; 分配 base,base ; 存 [FP+slot], base
        if ins.mnem == "乘即" and ins.imm == 4:
            i2 = self.at(self.next_addr(pc))
            if i2 and i2.mnem == "分配" and i2.rd == ins.rd and i2.rs1 == ins.rd:
                i3 = self.at(self.next_addr(i2.addr))
                if i3 and i3.mnem == "存" and i3.rs1 == FP and i3.rd == ins.rd:
                    size = self.exprs.get(ins.rs1)
                    return ("stmt", A.ArrayDecl(name=self.slot_name(i3.imm // 4), size=size, line=0),
                            self.next_addr(i3.addr))
            # 下标地址计算：乘即 idx,idx,#4 ; 加 addr,base,idx —— 后面由 取/存 消费
            if ins.rd == ins.rs1:
                i2 = self.at(self.next_addr(pc))
                if i2 and i2.mnem == "加" and i2.rs2 == ins.rd:
                    self.pending_addr[i2.rd] = (self.exprs.get(i2.rs1), self.exprs.get(ins.rd))
                    return ("addr", None, self.next_addr(i2.addr))
            return None

        # 串读(长度)：移 sz,n ; 加即 sz,sz,#1 ; 分配 base,sz ; 载 i,#0 ;
        #   比 i,n ; 大等 D ; 读 ch ; 加 addr,base,i ; 存字 [addr+0],ch ; 加即 i,i,#1 ; 跳 L ;
        #   D: 载 ch,#0 ; 加 addr,base,n ; 存字 [addr+0],ch
        if ins.mnem == "移":
            sz = ins.rd
            n_reg = ins.rs1
            p = self.next_addr(pc)
            i2 = self.at(p)
            if not (i2 and i2.mnem == "加即" and i2.rd == sz and i2.rs1 == sz and i2.imm == 1):
                return None
            p = self.next_addr(p)
            i3 = self.at(p)
            if not (i3 and i3.mnem == "分配" and i3.rs1 == sz):
                return None
            base = i3.rd
            p = self.next_addr(p)
            i4 = self.at(p)
            if not (i4 and i4.mnem == "载" and i4.imm == 0):
                return None
            i_idx = i4.rd
            p = self.next_addr(p)
            i5 = self.at(p)
            if not (i5 and i5.mnem == "比" and i5.rs1 == i_idx and i5.rs2 == n_reg):
                return None
            p = self.next_addr(p)
            i6 = self.at(p)
            if not (i6 and i6.mnem == "大等"):
                return None
            done = i6.imm
            p = self.next_addr(p)
            i7 = self.at(p)
            if not (i7 and i7.mnem == "读"):
                return None
            ch = i7.rd
            p = self.next_addr(p)
            i8 = self.at(p)
            if not (i8 and i8.mnem == "加" and i8.rs1 == base and i8.rs2 == i_idx):
                return None
            p = self.next_addr(p)
            i9 = self.at(p)
            if not (i9 and i9.mnem == "存字" and i9.rs1 == i8.rd and i9.rd == ch):
                return None
            p = self.next_addr(p)
            i10 = self.at(p)
            if not (i10 and i10.mnem == "加即" and i10.rd == i_idx and i10.imm == 1):
                return None
            p = self.next_addr(p)
            i11 = self.at(p)
            if not (i11 and i11.mnem == "跳" and i11.imm == i5.addr):
                return None
            if done != self.next_addr(p):
                return None
            j1 = self.at(done)
            if not (j1 and j1.mnem == "载" and j1.rd == ch and j1.imm == 0):
                return None
            p2 = self.next_addr(done)
            j2 = self.at(p2)
            if not (j2 and j2.mnem == "加" and j2.rs1 == base and j2.rs2 == n_reg):
                return None
            p3 = self.next_addr(p2)
            j3 = self.at(p3)
            if not (j3 and j3.mnem == "存字" and j3.rs1 == j2.rd and j3.rd == ch):
                return None
            node = A.Call(name="串读", args=[self.exprs.get(n_reg)], line=0)
            self.exprs[base] = node
            return ("expr", node, self.next_addr(p3))

        return None

    def _try_concat(self, pc: int):
        """运行时 接 的指令模板（gen_str_concat 的形状）。命中返回 ("expr", Call(接), next_pc)。"""
        def at(addr):
            return self.at(addr)

        p = pc
        # 测长 a：载 len1,#0 ; 载 zr,#0 ; 载字 ch,[a+0] ; 比 ch,zr ; 等 D1 ; 加即 len1,#1 ; 加即 a,#1 ; 跳 L
        i1 = at(p)
        if not (i1 and i1.mnem == "载" and i1.imm == 0):
            return None
        len1 = i1.rd
        p = self.next_addr(p)
        i2 = at(p)
        if not (i2 and i2.mnem == "载" and i2.imm == 0):
            return None
        zr1 = i2.rd
        p = self.next_addr(p)
        loop1 = p
        i3 = at(p)
        if not (i3 and i3.mnem == "载字" and i3.imm == 0):
            return None
        ch, a = i3.rd, i3.rs1
        p = self.next_addr(p)
        i4 = at(p)
        if not (i4 and i4.mnem == "比" and i4.rs1 == ch and i4.rs2 == zr1):
            return None
        p = self.next_addr(p)
        i5 = at(p)
        if not (i5 and i5.mnem == "等"):
            return None
        done1 = i5.imm
        p = self.next_addr(p)
        i6 = at(p)
        if not (i6 and i6.mnem == "加即" and i6.rd == len1 and i6.rs1 == len1 and i6.imm == 1):
            return None
        p = self.next_addr(p)
        i7 = at(p)
        if not (i7 and i7.mnem == "加即" and i7.rd == a and i7.rs1 == a and i7.imm == 1):
            return None
        p = self.next_addr(p)
        i8 = at(p)
        if not (i8 and i8.mnem == "跳" and i8.imm == loop1):
            return None
        if done1 != self.next_addr(p):
            return None
        # 测长 b
        p = done1
        i9 = at(p)
        if not (i9 and i9.mnem == "载" and i9.imm == 0):
            return None
        len2 = i9.rd
        p = self.next_addr(p)
        i10 = at(p)
        if not (i10 and i10.mnem == "载" and i10.imm == 0):
            return None
        zr2 = i10.rd
        p = self.next_addr(p)
        loop2 = p
        i11 = at(p)
        if not (i11 and i11.mnem == "载字" and i11.imm == 0 and i11.rd == ch):
            return None
        b = i11.rs1
        p = self.next_addr(p)
        i12 = at(p)
        if not (i12 and i12.mnem == "比" and i12.rs1 == ch and i12.rs2 == zr2):
            return None
        p = self.next_addr(p)
        i13 = at(p)
        if not (i13 and i13.mnem == "等"):
            return None
        done2 = i13.imm
        p = self.next_addr(p)
        i14 = at(p)
        if not (i14 and i14.mnem == "加即" and i14.rd == len2 and i14.rs1 == len2 and i14.imm == 1):
            return None
        p = self.next_addr(p)
        i15 = at(p)
        if not (i15 and i15.mnem == "加即" and i15.rd == b and i15.rs1 == b and i15.imm == 1):
            return None
        p = self.next_addr(p)
        i16 = at(p)
        if not (i16 and i16.mnem == "跳" and i16.imm == loop2):
            return None
        if done2 != self.next_addr(p):
            return None
        # 分配：移 dst,len1 ; 加 dst,dst,len2 ; 加即 dst,#1 ; 分配 dst,dst
        p = done2
        i17 = at(p)
        if not (i17 and i17.mnem == "移" and i17.rs1 == len1):
            return None
        dst = i17.rd
        p = self.next_addr(p)
        i18 = at(p)
        if not (i18 and i18.mnem == "加" and i18.rd == dst and i18.rs1 == dst and i18.rs2 == len2):
            return None
        p = self.next_addr(p)
        i19 = at(p)
        if not (i19 and i19.mnem == "加即" and i19.rd == dst and i19.imm == 1):
            return None
        p = self.next_addr(p)
        i20 = at(p)
        if not (i20 and i20.mnem == "分配" and i20.rd == dst and i20.rs1 == dst):
            return None
        p = self.next_addr(p)
        # 回退源：减 a,a,len1 ; 减 b,b,len2
        i21 = at(p)
        if not (i21 and i21.mnem == "减" and i21.rd == a and i21.rs1 == a and i21.rs2 == len1):
            return None
        p = self.next_addr(p)
        i22 = at(p)
        if not (i22 and i22.mnem == "减" and i22.rd == b and i22.rs1 == b and i22.rs2 == len2):
            return None
        p = self.next_addr(p)
        # 拷贝 a：载 i,#0 ; 比 i,len1 ; 大等 D3 ; 载字 ch,[a+0] ; 存字 [dst+0],ch ;
        #       加即 a,#1 ; 加即 dst,#1 ; 加即 i,#1 ; 跳 L3
        i23 = at(p)
        if not (i23 and i23.mnem == "载" and i23.imm == 0):
            return None
        i_reg = i23.rd
        p = self.next_addr(p)
        loop3 = p
        i24 = at(p)
        if not (i24 and i24.mnem == "比" and i24.rs1 == i_reg and i24.rs2 == len1):
            return None
        p = self.next_addr(p)
        i25 = at(p)
        if not (i25 and i25.mnem == "大等"):
            return None
        done3 = i25.imm
        p = self.next_addr(p)
        i26 = at(p)
        if not (i26 and i26.mnem == "载字" and i26.rs1 == a and i26.rd == ch):
            return None
        p = self.next_addr(p)
        i27 = at(p)
        if not (i27 and i27.mnem == "存字" and i27.rs1 == dst and i27.rd == ch):
            return None
        p = self.next_addr(p)
        i28 = at(p)
        if not (i28 and i28.mnem == "加即" and i28.rd == a and i28.imm == 1):
            return None
        p = self.next_addr(p)
        i29 = at(p)
        if not (i29 and i29.mnem == "加即" and i29.rd == dst and i29.imm == 1):
            return None
        p = self.next_addr(p)
        i30 = at(p)
        if not (i30 and i30.mnem == "加即" and i30.rd == i_reg and i30.imm == 1):
            return None
        p = self.next_addr(p)
        i31 = at(p)
        if not (i31 and i31.mnem == "跳" and i31.imm == loop3):
            return None
        if done3 != self.next_addr(p):
            return None
        # 拷贝 b：载 i,#0 ; 比 i,len2 ; 大等 D4 ; 载字 ch,[b+0] ; 存字 [dst+0],ch ;
        #       加即 b,#1 ; 加即 dst,#1 ; 加即 i,#1 ; 跳 L4
        p = done3
        i32 = at(p)
        if not (i32 and i32.mnem == "载" and i32.imm == 0 and i32.rd == i_reg):
            return None
        p = self.next_addr(p)
        loop4 = p
        i33 = at(p)
        if not (i33 and i33.mnem == "比" and i33.rs1 == i_reg and i33.rs2 == len2):
            return None
        p = self.next_addr(p)
        i34 = at(p)
        if not (i34 and i34.mnem == "大等"):
            return None
        done4 = i34.imm
        p = self.next_addr(p)
        i35 = at(p)
        if not (i35 and i35.mnem == "载字" and i35.rs1 == b and i35.rd == ch):
            return None
        p = self.next_addr(p)
        i36 = at(p)
        if not (i36 and i36.mnem == "存字" and i36.rs1 == dst and i36.rd == ch):
            return None
        p = self.next_addr(p)
        i37 = at(p)
        if not (i37 and i37.mnem == "加即" and i37.rd == b and i37.imm == 1):
            return None
        p = self.next_addr(p)
        i38 = at(p)
        if not (i38 and i38.mnem == "加即" and i38.rd == dst and i38.imm == 1):
            return None
        p = self.next_addr(p)
        i39 = at(p)
        if not (i39 and i39.mnem == "加即" and i39.rd == i_reg and i39.imm == 1):
            return None
        p = self.next_addr(p)
        i40 = at(p)
        if not (i40 and i40.mnem == "跳" and i40.imm == loop4):
            return None
        if done4 != self.next_addr(p):
            return None
        # 补 NUL 与回退：载 i,#0 ; 存字 [dst+0],i ; 减 dst,dst,len1 ; 减 dst,dst,len2
        p = done4
        i41 = at(p)
        if not (i41 and i41.mnem == "载" and i41.imm == 0 and i41.rd == i_reg):
            return None
        p = self.next_addr(p)
        i42 = at(p)
        if not (i42 and i42.mnem == "存字" and i42.rs1 == dst and i42.rd == i_reg):
            return None
        p = self.next_addr(p)
        i43 = at(p)
        if not (i43 and i43.mnem == "减" and i43.rd == dst and i43.rs1 == dst and i43.rs2 == len1):
            return None
        p = self.next_addr(p)
        i44 = at(p)
        if not (i44 and i44.mnem == "减" and i44.rd == dst and i44.rs1 == dst and i44.rs2 == len2):
            return None
        node = A.Call(name="接", args=[self.exprs.get(a), self.exprs.get(b)], line=0)
        self.exprs[dst] = node
        return ("expr", node, self.next_addr(p))

    def _used_later(self, reg: int, pc: int) -> bool:
        """向后扫：返回值在被覆盖前有没有被读走。读走=表达式，没读=调用语句。"""
        addr = pc
        while addr < self.func_end:
            ins = self.at(addr)
            if ins is None:
                return False
            if ins.mnem == "存" and ins.rd == reg:
                return True
            if ins.mnem == "印" and ins.rs1 == reg:
                return True
            if ins.mnem == "压" and ins.rs1 == reg:
                return True
            if ins.mnem == "移" and ins.rs1 == reg:
                return True
            if ins.mnem in BIN_OF and reg in (ins.rs1, ins.rs2):
                return True
            if ins.mnem == "比" and reg in (ins.rs1, ins.rs2):
                return True
            if ins.mnem in ("载", "取") and ins.rd == reg:
                return False
            if ins.mnem in BIN_OF and ins.rd == reg:
                return False
            if ins.mnem == "移" and ins.rd == reg:
                return False
            if ins.mnem == "弹" and ins.rd == reg:
                return False
            addr = self.next_addr(addr)
        return False

    # ------------------------------------------------------------ 调用

    def _call_prefix(self, pc: int):
        """识别 [压]* [移 参数]* 压址 这一前缀；不是调用则返回 None。"""
        i = pc
        pushes: list[int] = []
        while True:
            ins = self.at(i)
            if ins is None:
                return None
            if ins.mnem == "压":
                pushes.append(ins.rs1)
                i = self.next_addr(i)
                continue
            break
        moves: list[tuple[int, int]] = []
        while True:
            ins = self.at(i)
            if ins is None:
                return None
            if ins.mnem == "移" and ins.rd in PARAMS:
                moves.append((ins.rd, ins.rs1))
                i = self.next_addr(i)
                continue
            break
        ins = self.at(i)
        if ins is None or ins.mnem != "压址":
            return None
        return pushes, moves, i

    def parse_call(self, pc: int):
        pushes, moves, i = self._call_prefix(pc)
        ret_addr = self.at(i).imm          # 「压址」记下的返回地址
        i = self.next_addr(i)              # 跳过 压址
        ins = self.at(i)
        if ins is None or ins.mnem != "跳":
            self.fail(i, "「压址」后没有跟「跳」")
        target_fn = self.label_at(ins.imm)
        if target_fn is None:
            self.fail(i, f"调用目标 {ins.imm} 没有符号名")
        i = self.next_addr(i)
        if i != ret_addr:
            self.fail(i, "调用返回点与「压址」记录不一致")
        ret_reg = None
        ins = self.at(i)
        if ins is not None and ins.mnem == "移" and ins.rs1 == RET:
            ret_reg = ins.rd
            i = self.next_addr(i)
        pops: list[int] = []
        while True:
            ins = self.at(i)
            if ins is None or ins.mnem != "弹":
                break
            pops.append(ins.rd)
            i = self.next_addr(i)
        if pops != list(reversed(pushes)):
            self.fail(pc, f"调用点的压/弹不配对：压 {pushes}，弹 {pops}")
        args = [self.exprs.get(reg) for _idx, reg in moves]
        for arg in args:
            if arg is None:
                self.fail(pc, "实参表达式无法还原")
        call = A.Call(name=target_fn, args=args, line=0)
        if ret_reg is not None:
            self.exprs[ret_reg] = call
        return call, ret_reg, i

    # ------------------------------------------------------------ 控制流

    def find_loop_back(self, after: int, end: int) -> int | None:
        """区间内最后一个向后跳 = 循环自身的回边。

        循环头是「条件求值之前」的标签（_L1 在 比 之前两条），所以判据是
        `跳` 的目标 <= 当前地址，而不是等于 `比` 的地址；取最后一个是为了跳过
        循环体内的 `续`（它同样向后跳，但后面还有循环自己的回边）。
        """
        last = None
        for ins in self.insns:
            if ins.addr <= after or ins.addr >= end:
                continue
            if ins.mnem == "跳" and ins.imm <= after:
                last = ins
        return last.addr if last is not None else None

    def parse_branch(self, pc: int):
        ins = self.at(pc)
        cond_addr = pc
        nxt = self.at(self.next_addr(pc))
        if nxt is None or nxt.mnem not in COND_OF:
            self.fail(pc, "「比」后面没有跟条件跳转")
        target = nxt.imm
        body_pc = self.next_addr(nxt.addr)
        cond = A.Compare(
            op=COND_OF[nxt.mnem],
            left=self.exprs.get(ins.rs1),
            right=self.exprs.get(ins.rs2),
            line=0,
        )

        back = self.find_loop_back(cond_addr, target)
        if back is not None:
            back_ins = self.at(back)
            head = back_ins.imm
            # 若这个"回边"其实是外层循环的「续」，它不是新循环
            if self.loops and head == self.loops[-1][0]:
                back = None
        if back is not None:
            back_ins = self.at(back)
            head = back_ins.imm
            self.loops.append((head, target))
            body, stop_pc, how = self.parse_block(body_pc, {back})
            self.loops.pop()
            if stop_pc != back:
                self.fail(stop_pc, "循环体没有在回边处结束")
            return A.While(cond=cond, body=body, line=0), target

        then, stop_pc, how = self.parse_block(body_pc, {target})
        if how is None:
            return A.If(cond=cond, then=then, orelse=None, line=0), target

        # then 分支以「返」收尾时，后面可能紧跟 else 跳（有否分支），也可能直接是后续语句
        at_stop = self.at(stop_pc)
        if how == "return":
            if at_stop is None or at_stop.mnem != "跳":
                return A.If(cond=cond, then=then, orelse=None, line=0), target
            else_end = at_stop.imm
        else:
            if at_stop is None or at_stop.mnem != "跳":
                self.fail(stop_pc, "if 的 then 分支没有以「跳」收束")
            else_end = at_stop.imm

        orelse, stop2, how2 = self.parse_block(target, {else_end})
        if stop2 != else_end or how2 == "jump":
            self.fail(stop2, f"if 的 else 分支没有正常收束（stop2={stop2} else_end={else_end} how2={how2}）")
        return A.If(cond=cond, then=then, orelse=orelse, line=0), else_end


def _s32(value: int) -> int:
    value &= 0xFFFFFFFF
    return value - 0x100000000 if value & 0x80000000 else value


def decompile(asm: Assembly) -> A.Program:
    return Decompiler(asm).decompile()
