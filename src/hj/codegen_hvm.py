"""汉界 → HVM 汇编代码生成（P2a：栈帧）。

寄存器约定：
- 太极（r30）栈指针 SP，无极（r31）帧指针 FP；
- 变量不再占寄存器，一律落在 `[FP+4i]` 帧槽，随帧隔离，递归不串值；
- 表达式临时值在 午–亥（r16–r21），调用点压栈保存、返回后弹栈恢复；
- 参数按位置在 甲/乙/丙/丁，函数入口立即落槽；返回值固定在 甲。

帧布局与调用序列见 `spec/frames.md`。
"""

from __future__ import annotations

from . import ast_nodes as A
from . import isa
from .errors import HJError
from .textutil import quote

R = isa.REGS
SP = R[isa.STACK_PTR]       # 太极
FP = R[isa.FRAME_PTR]       # 无极
MAX_SLOTS = 256             # 单帧上限：256 槽 = 1 KiB

BIN = {"+": "加", "-": "减", "*": "乘", "/": "除", "%": "余", "**": "幂",
       "&": "位与", "|": "位或", "^": "位异", "<<": "左移", ">>": "右移"}
FBIN = {"+": "加浮", "-": "减浮", "*": "乘浮", "/": "除浮"}
UNARY = {"-": "减", "~": "位反"}
INVERT = {"?=": "不等", "!=": "等", ">": "小等", "<": "大等", ">=": "小", "<=": "大"}
STRBUILTINS = {"接"}   # 编译期常量折叠的内置
FLOATBUILTINS = {"化整", "化浮"}


def returns_on_all_paths(stmts: list) -> bool:
    """最后一条语句是否在每条路径上都「返」。用于避免生成不可达的尾声。"""
    if not stmts:
        return False
    last = stmts[-1]
    if isinstance(last, A.Return):
        return True
    if isinstance(last, A.If) and last.orelse:
        return returns_on_all_paths(last.then) and returns_on_all_paths(last.orelse)
    return False


class RegAlloc:
    """P2a 起只管理临时寄存器；变量走帧槽。"""

    def __init__(self):
        self.temp_stack: list[int] = []
        # 临时池：r16–r21（午–亥）＋ r4–r15（保留区，v1.52 起作扩展临时池）。
        # 调用点会把「活跃临时」全部压栈保存，两条池子的寄存器同等安全。
        self.temp_free: list[int] = list(range(isa.TEMP_FIRST, isa.TEMP_LAST + 1)) + list(range(4, 16))

    def alloc(self, line: int = 0) -> int:
        if not self.temp_free:
            raise HJError("临时寄存器耗尽（表达式嵌套过深，上限 6 层）", line)
        reg = self.temp_free.pop(0)
        self.temp_stack.append(reg)
        return reg

    def free(self, reg: int) -> None:
        if reg in self.temp_stack:
            self.temp_stack.remove(reg)
            self.temp_free.append(reg)
            self.temp_free.sort()

    def live_temps(self) -> list[int]:
        return sorted(self.temp_stack)


class Frame:
    """把函数内的名字映射成帧内槽位；参数先占 0..n-1，其余按首次出现顺序。"""

    def __init__(self, params: list[str]):
        self.slots: dict[str, int] = {}
        for name in params:
            self.declare(name)

    def declare(self, name: str, line: int = 0) -> None:
        if name in self.slots:
            return
        if len(self.slots) >= MAX_SLOTS:
            raise HJError(f"函数局部变量超过 {MAX_SLOTS} 个（单帧 1 KiB 上限）", line)
        self.slots[name] = len(self.slots)

    def offset(self, name: str, line: int = 0) -> int:
        if name not in self.slots:
            raise HJError(f"内部错误：变量 {name} 没有分配帧槽", line)
        return 4 * self.slots[name]

    @property
    def size(self) -> int:
        return 4 * len(self.slots)


class CodeGen:
    def __init__(self, program: A.Program):
        self.program = program
        self.lines: list[str] = []
        self.seq = 0
        self.ra = RegAlloc()
        self.frame = Frame([])
        self.loops: list[tuple[str, str]] = []   # (续 的目标, 断 的目标)
        self.vars: dict[str, list[str]] = {}     # 函数名 → 帧槽变量名（供反编译恢复名字）
        self.str_const: dict[str, str] = {}      # 名字 → 编译期字符串值（v1 常量折叠）
        self.strheap_vars: set[str] = set()      # 堆字符串（运行时地址）变量
        self.float_vars: set[str] = set()        # 浮点类型的变量名（语法收集）

    # ------------------------------------------------------------ 输出

    def emit(self, text: str) -> None:
        self.lines.append(f"    {text}")

    def label(self, name: str) -> None:
        self.lines.append(f"{name}:")

    def new_label(self, tag: str) -> str:
        self.seq += 1
        return f"_L{self.seq}"

    # ------------------------------------------------------------ 入口

    def gen(self) -> str:
        self.lines.append(".入口 主")
        for fd in self.program.body:
            if isinstance(fd, A.FuncDef):
                self.gen_func(fd)
        return "\n".join(self.lines) + "\n"

    def collect(self, stmt) -> None:
        """预扫描：先定槽位，才能在序言里写出帧大小。"""
        if isinstance(stmt, A.Assign):
            self.frame.declare(stmt.name, stmt.line)
            return
        if isinstance(stmt, A.ArrayDecl):
            self.frame.declare(stmt.name, stmt.line)
            return
        if isinstance(stmt, A.IndexAssign):
            self.frame.declare(stmt.name, stmt.line)
            return
        if isinstance(stmt, A.If):
            for s in stmt.then:
                self.collect(s)
            for s in stmt.orelse or []:
                self.collect(s)
            return
        if isinstance(stmt, A.While):
            for s in stmt.body:
                self.collect(s)

    # ------------------------------------------------------------ 类型收集（v1.51）

    def fold_str(self, node) -> str | None:
        """编译期字符串折叠：字面量 / 已折叠的变量 / 接(两段)。折叠不了返回 None。"""
        if isinstance(node, A.Literal) and isinstance(node.value, str):
            return node.value
        if isinstance(node, A.Name):
            return self.str_const.get(node.id)
        if isinstance(node, A.Call) and node.name == "接" and len(node.args) == 2:
            a, b = self.fold_str(node.args[0]), self.fold_str(node.args[1])
            return a + b if a is not None and b is not None else None
        return None

    def kind_of(self, node) -> str:
        """语法层类型判定：str / float / int。"""
        if isinstance(node, A.Literal):
            if isinstance(node.value, str):
                return "str"
            if isinstance(node.value, float):
                return "float"
            return "int"
        if isinstance(node, A.Name):
            if node.id in self.str_const:
                return "str"
            if node.id in self.strheap_vars:
                return "strheap"
            if node.id in self.float_vars:
                return "float"
            return "int"
        if isinstance(node, A.Call):
            if node.name == "接":
                return "strheap" if (self.fold_str(node) is None) else "str"
            if node.name == "串读":
                return "strheap"
            if node.name == "化整":
                return "int"
            if node.name == "化浮":
                return "float"
            return "int"
        if isinstance(node, A.BinOp):
            l, r = self.kind_of(node.left), self.kind_of(node.right)
            if l == "str" or r == "str":
                raise HJError("字符串不能参与算术/位运算（用 接 拼接）", node.line)
            if (l == "float" or r == "float") and node.op not in FBIN:
                raise HJError(f"浮点不支持运算符 {node.op}", node.line)
            return "float" if l == "float" or r == "float" else "int"
        if isinstance(node, A.UnaryOp):
            return self.kind_of(node.operand)
        if isinstance(node, A.Index):
            return "float" if node.value.id in self.float_vars else "int"
        return "int"

    def collect_types(self, stmts) -> None:
        """收集字符串常量与浮点变量（语法层，常量折叠优先）。"""
        stack = list(stmts)
        while stack:
            node = stack.pop(0)
            if isinstance(node, A.Assign):
                folded = self.fold_str(node.value)
                if folded is not None:
                    self.str_const[node.name] = folded
                    self.strheap_vars.discard(node.name)
                elif self.kind_of(node.value) == "float":
                    self.float_vars.add(node.name)
                elif self.kind_of(node.value) == "strheap":
                    self.strheap_vars.add(node.name)
                else:
                    self.str_const.pop(node.name, None)
                    self.strheap_vars.discard(node.name)
                    self.float_vars.discard(node.name)
            elif isinstance(node, A.IndexAssign):
                if self.kind_of(node.value) == "float":
                    self.float_vars.add(node.name)
            elif isinstance(node, A.If):
                stack.extend(node.then)
                stack.extend(node.orelse or [])
            elif isinstance(node, A.While):
                stack.extend(node.body)

    def gen_func(self, fd: A.FuncDef) -> None:
        self.ra = RegAlloc()
        self.frame = Frame(fd.params)
        self.loops = []
        self.str_const = {}
        self.strheap_vars = set()
        self.float_vars = set()
        for stmt in fd.body:
            self.collect(stmt)
        self.collect_types(fd.body)
        self.vars[fd.name] = list(self.frame.slots.keys())

        self.label(fd.name)
        # 序言：保存调用方 FP → 开新帧 → 参数落槽
        self.emit(f"压 {FP}")
        self.emit(f"移 {FP}, {SP}")
        if self.frame.size:
            self.emit(f"载 {R[isa.TEMP_FIRST]}, #{self.frame.size}")
            self.emit(f"加 {SP}, {SP}, {R[isa.TEMP_FIRST]}")
        for i in range(len(fd.params)):
            self.emit(f"存 [{FP}+{4 * i}], {R[isa.PARAM_REGS[i]]}")

        for stmt in fd.body:
            self.gen_stmt(stmt)
        if fd.body and isinstance(fd.body[-1], A.Return):
            return
        if returns_on_all_paths(fd.body):
            # 所有路径都返回了：再补尾声只会生成不可达代码，反编译时会多出一个「返」
            return
        self.epilogue()
        self.emit("停" if fd.name == "主" else "返")

    def epilogue(self) -> None:
        self.emit(f"移 {SP}, {FP}")
        self.emit(f"弹 {FP}")

    # ------------------------------------------------------------ 变量

    def load_var(self, name: str, line: int = 0) -> int:
        reg = self.ra.alloc(line)
        self.emit(f"取 {R[reg]}, [{FP}+{self.frame.offset(name, line)}]")
        return reg

    def store_var(self, name: str, reg: int, line: int = 0) -> None:
        self.emit(f"存 [{FP}+{self.frame.offset(name, line)}], {R[reg]}")

    # ------------------------------------------------------------ 语句

    def gen_stmt(self, stmt) -> None:
        if isinstance(stmt, A.Assign):
            reg = self.expr(stmt.value)
            self.frame.declare(stmt.name, stmt.line)
            self.store_var(stmt.name, reg, stmt.line)
            self.ra.free(reg)
            return
        if isinstance(stmt, A.ArrayDecl):
            # 槽位存基址：size × 4 字节 → 分配 → 存槽
            size = self.expr(stmt.size)
            self.frame.declare(stmt.name, stmt.line)
            base = self.ra.alloc(stmt.line)
            self.emit(f"乘即 {R[base]}, {R[size]}, #4")
            self.emit(f"分配 {R[base]}, {R[base]}")
            self.store_var(stmt.name, base, stmt.line)
            self.ra.free(size)
            self.ra.free(base)
            return
        if isinstance(stmt, A.IndexAssign):
            # 名[下标] = 值 → 地址 = 基址 + 下标×4；存 [地址+0], 值
            self.frame.declare(stmt.name, stmt.line)
            idx = self.expr(stmt.index)
            addr = self.ra.alloc(stmt.line)
            base = self.load_var(stmt.name, stmt.line)
            self.emit(f"乘即 {R[idx]}, {R[idx]}, #4")
            self.emit(f"加 {R[addr]}, {R[base]}, {R[idx]}")
            val = self.expr(stmt.value)
            self.emit(f"存 [{R[addr]}+0], {R[val]}")
            for r in (idx, addr, base, val):
                if r is not None:
                    self.ra.free(r)
            return
        if isinstance(stmt, A.Return):
            if stmt.value is None:
                self.epilogue()
                self.emit("返")
                return
            reg = self.expr(stmt.value)
            if reg != isa.RETURN_REG:
                self.emit(f"移 {R[isa.RETURN_REG]}, {R[reg]}")
            self.ra.free(reg)
            self.epilogue()
            self.emit("返")
            return
        if isinstance(stmt, A.Print):
            arg = stmt.arg
            folded = self.fold_str(arg)
            if folded is not None:
                self.emit(f"印串 {quote(folded)}")
                return
            if self.kind_of(arg) == "strheap":
                reg = self.expr(arg)
                self.emit(f"印址 {R[reg]}")
                self.ra.free(reg)
                return
            reg = self.expr(arg)
            self.emit(f"印 {R[reg]}")
            self.ra.free(reg)
            return
        if isinstance(stmt, A.ExprStmt):
            if not isinstance(stmt.expr, A.Call):
                raise HJError("表达式语句只能是函数调用", stmt.line)
            ret_reg = self.emit_call(stmt.expr)
            self.ra.free(ret_reg)
            return
        if isinstance(stmt, A.If):
            self.gen_if(stmt)
            return
        if isinstance(stmt, A.While):
            self.gen_while(stmt)
            return
        if isinstance(stmt, A.Break):
            if not self.loops:
                raise HJError("「断」不在任何循环内", stmt.line)
            self.emit(f"跳 {self.loops[-1][1]}")
            return
        if isinstance(stmt, A.Continue):
            if not self.loops:
                raise HJError("「续」不在任何循环内", stmt.line)
            self.emit(f"跳 {self.loops[-1][0]}")
            return
        raise HJError(f"未处理的语句类型: {type(stmt).__name__}", getattr(stmt, "line", 0))

    def gen_if(self, node: A.If) -> None:
        end = self.new_label("尾")
        if node.orelse:
            other = self.new_label("否")
            self.gen_cond(node.cond, other)
            for stmt in node.then:
                self.gen_stmt(stmt)
            self.emit(f"跳 {end}")
            self.label(other)
            for stmt in node.orelse:
                self.gen_stmt(stmt)
        else:
            self.gen_cond(node.cond, end)
            for stmt in node.then:
                self.gen_stmt(stmt)
        self.label(end)

    def gen_while(self, node: A.While) -> None:
        start = self.new_label("环")
        end = self.new_label("出")
        self.label(start)
        self.gen_cond(node.cond, end)
        self.loops.append((start, end))
        for stmt in node.body:
            self.gen_stmt(stmt)
        self.loops.pop()
        self.emit(f"跳 {start}")
        self.label(end)

    def gen_cond(self, node, false_label: str) -> None:
        if not isinstance(node, A.Compare):
            raise HJError("条件必须是比较表达式（不支持真值判断）", node.line)
        if self.kind_of(node.left) == "float" or self.kind_of(node.right) == "float":
            left = self.operand(node.left)
            right = self.operand(node.right)
            if self.kind_of(node.left) != "float":
                self.emit(f"化浮 {R[left]}, {R[left]}")
            if self.kind_of(node.right) != "float":
                self.emit(f"化浮 {R[right]}, {R[right]}")
            self.emit(f"比浮 {R[left]}, {R[right]}")
            self.emit(f"{INVERT[node.op]} {false_label}")
            self.free_if_temp(left)
            self.free_if_temp(right)
            return
        left = self.operand(node.left)
        right = self.operand(node.right)
        self.emit(f"比 {R[left]}, {R[right]}")
        self.emit(f"{INVERT[node.op]} {false_label}")
        self.free_if_temp(left)
        self.free_if_temp(right)

    # ------------------------------------------------------------ 表达式

    def expr(self, node) -> int:
        """求值到一个临时寄存器并返回其编号。"""
        if isinstance(node, A.Literal):
            reg = self.ra.alloc(node.line)
            if node.value is None:            # 无值（None）→ 载无
                self.emit(f"载无 {R[reg]}")
            elif isinstance(node.value, str):
                self.emit(f'载 {R[reg]}, #"{node.value}"')
            elif isinstance(node.value, float):
                self.emit(f"载浮 {R[reg]}, #{node.value}")
            else:
                self.emit(f"载 {R[reg]}, #{node.value}")
            return reg
        if isinstance(node, A.Name):
            return self.load_var(node.id, node.line)
        if isinstance(node, A.Call):
            return self.emit_call(node)
        if isinstance(node, A.BinOp):
            left = self.expr(node.left)
            right = self.operand(node.right)
            if self.kind_of(node) == "float":
                if self.kind_of(node.left) != "float":
                    self.emit(f"化浮 {R[left]}, {R[left]}")
                if self.kind_of(node.right) != "float":
                    self.emit(f"化浮 {R[right]}, {R[right]}")
                self.emit(f"{FBIN[node.op]} {R[left]}, {R[left]}, {R[right]}")
            else:
                self.emit(f"{BIN[node.op]} {R[left]}, {R[left]}, {R[right]}")
            if right != left:
                self.free_if_temp(right)
            return left
        if isinstance(node, A.Index):
            # 名[下标] → 地址 = 基址 + 下标×4；取 → 寄存器
            if not isinstance(node.value, A.Name):
                raise HJError("数组下标只支持名字基址", node.line)
            idx = self.expr(node.index)
            base = self.load_var(node.value.id, node.line)
            addr = self.ra.alloc(node.line)
            self.emit(f"乘即 {R[idx]}, {R[idx]}, #4")
            self.emit(f"加 {R[addr]}, {R[base]}, {R[idx]}")
            self.emit(f"取 {R[addr]}, [{R[addr]}+0]")
            self.ra.free(idx)
            self.ra.free(base)
            return addr
        if isinstance(node, A.UnaryOp) and node.op in UNARY:
            val = self.expr(node.operand)
            if node.op == "-" and self.kind_of(node.operand) == "float":
                zero = self.ra.alloc(node.line)
                self.emit(f"载浮 {R[zero]}, #0.0")
                self.emit(f"减浮 {R[val]}, {R[zero]}, {R[val]}")
                self.ra.free(zero)
            elif node.op == "-":
                zero = self.ra.alloc(node.line)
                self.emit(f"载 {R[zero]}, #0")
                self.emit(f"减 {R[val]}, {R[zero]}, {R[val]}")
                self.ra.free(zero)
            elif node.op == "~" and self.kind_of(node.operand) == "float":
                raise HJError("浮点不能按位取反", node.line)
            else:  # ~
                self.emit(f"位反 {R[val]}, {R[val]}")
            return val
        if isinstance(node, A.Compare):
            raise HJError("比较表达式只能出现在条件里（不产生布尔值）", node.line)
        raise HJError(f"未处理的表达式类型: {type(node).__name__}", getattr(node, "line", 0))

    def operand(self, node) -> int:
        if isinstance(node, A.Name):
            return self.load_var(node.id, node.line)
        return self.expr(node)

    def free_if_temp(self, reg: int) -> None:
        if reg in self.ra.temp_stack:
            self.ra.free(reg)

    # ------------------------------------------------------------ 堆字符串（v1.52）

    def gen_str_read(self, n_reg: int, line: int) -> int:
        """串读(n)：分配 n+1 字节，读 n 字节，补 NUL，返回堆地址寄存器。"""
        base = self.ra.alloc(line)
        sz = self.ra.alloc(line)
        i = self.ra.alloc(line)
        ch = self.ra.alloc(line)
        addr = self.ra.alloc(line)
        self.emit(f"移 {R[sz]}, {R[n_reg]}")
        self.emit(f"加即 {R[sz]}, {R[sz]}, #1")
        self.emit(f"分配 {R[base]}, {R[sz]}")
        self.emit(f"载 {R[i]}, #0")
        loop = self.new_label("串读")
        done = self.new_label("串读尾")
        self.label(loop)
        self.emit(f"比 {R[i]}, {R[n_reg]}")
        self.emit(f"大等 {done}")
        self.emit(f"读 {R[ch]}")
        self.emit(f"加 {R[addr]}, {R[base]}, {R[i]}")
        self.emit(f"存字 [{R[addr]}+0], {R[ch]}")
        self.emit(f"加即 {R[i]}, {R[i]}, #1")
        self.emit(f"跳 {loop}")
        self.label(done)
        self.emit(f"载 {R[ch]}, #0")
        self.emit(f"加 {R[addr]}, {R[base]}, {R[n_reg]}")
        self.emit(f"存字 [{R[addr]}+0], {R[ch]}")
        for r in (sz, i, ch, addr):
            self.ra.free(r)
        return base

    def _scan_len(self, src: int, dst: int, line: int, ch: int):
        """把 src 指向的 NUL 串长度计入 dst（dst 先清零）。"""
        zr = self.ra.alloc(line)
        self.emit(f"载 {R[dst]}, #0")
        self.emit(f"载 {R[zr]}, #0")
        loop = self.new_label("测长")
        done = self.new_label("测长尾")
        self.label(loop)
        self.emit(f"载字 {R[ch]}, [{R[src]}+0]")
        self.emit(f"比 {R[ch]}, {R[zr]}")
        self.emit(f"等 {done}")
        self.emit(f"加即 {R[dst]}, {R[dst]}, #1")
        self.emit(f"加即 {R[src]}, {R[src]}, #1")
        self.emit(f"跳 {loop}")
        self.label(done)
        self.ra.free(zr)

    def _copy(self, src: int, dst: int, count: int, line: int, i: int, ch: int):
        """把 src 的 count 字节拷到 dst（原地推进）。"""
        self.emit(f"载 {R[i]}, #0")
        loop = self.new_label("拷贝")
        done = self.new_label("拷贝尾")
        self.label(loop)
        self.emit(f"比 {R[i]}, {R[count]}")
        self.emit(f"大等 {done}")
        self.emit(f"载字 {R[ch]}, [{R[src]}+0]")
        self.emit(f"存字 [{R[dst]}+0], {R[ch]}")
        self.emit(f"加即 {R[src]}, {R[src]}, #1")
        self.emit(f"加即 {R[dst]}, {R[dst]}, #1")
        self.emit(f"加即 {R[i]}, {R[i]}, #1")
        self.emit(f"跳 {loop}")
        self.label(done)

    def gen_str_concat(self, a: int, b: int, line: int) -> int:
        """运行时拼接两个堆串，返回新堆地址寄存器。"""
        len1 = self.ra.alloc(line)
        len2 = self.ra.alloc(line)
        dst = self.ra.alloc(line)
        i = self.ra.alloc(line)
        ch = self.ra.alloc(line)
        self._scan_len(a, len1, line, ch)
        self._scan_len(b, len2, line, ch)
        self.emit(f"移 {R[dst]}, {R[len1]}")
        self.emit(f"加 {R[dst]}, {R[dst]}, {R[len2]}")
        self.emit(f"加即 {R[dst]}, {R[dst]}, #1")
        self.emit(f"分配 {R[dst]}, {R[dst]}")
        # a、b 都已被测长推进到各自 NUL，全部退回
        self.emit(f"减 {R[a]}, {R[a]}, {R[len1]}")
        self.emit(f"减 {R[b]}, {R[b]}, {R[len2]}")
        self._copy(a, dst, len1, line, i, ch)
        self._copy(b, dst, len2, line, i, ch)
        self.emit(f"载 {R[i]}, #0")
        self.emit(f"存字 [{R[dst]}+0], {R[i]}")
        # 归还副本后的基址：dst 走了 len1+len2，退回
        self.emit(f"减 {R[dst]}, {R[dst]}, {R[len1]}")
        self.emit(f"减 {R[dst]}, {R[dst]}, {R[len2]}")
        for r in (len1, len2, i, ch):
            self.ra.free(r)
        self.ra.free(a)
        self.ra.free(b)
        return dst

    # ------------------------------------------------------------ 函数调用

    def emit_call(self, node: A.Call) -> int:
        """生成调用，返回保存返回值的临时寄存器。

        变量已在内存帧里，调用不会覆盖它们；需要保存的只有活跃临时寄存器
        （被调方会复用 午–亥）。返回值先挪到新临时寄存器，再恢复被保存的临时值。
        """
        if node.name == "释放":
            # 内置：释放(数组名) → 载出基址，发 释放
            base = self.load_var(node.args[0].id, node.line)
            self.emit(f"释放 {R[base]}")
            self.ra.free(base)
            return self.ra.alloc(node.line)  # 无返回值；占位 0 寄存器

        if node.name == "接":
            # 编译期折叠优先；否则两个堆串运行时拼接
            folded = self.fold_str(node)
            if folded is not None:
                reg = self.ra.alloc(node.line)
                self.emit(f'载 {R[reg]}, #"{folded}"')
                return reg
            a = self.expr(node.args[0])
            b = self.expr(node.args[1])
            if self.kind_of(node.args[0]) != "strheap" or self.kind_of(node.args[1]) != "strheap":
                raise HJError("接 只能两端都是编译期字符串，或两端都是 串读 产生的堆串", node.line)
            return self.gen_str_concat(a, b, node.line)

        if node.name == "串读":
            n_reg = self.expr(node.args[0])
            return self.gen_str_read(n_reg, node.line)

        if node.name == "取字":
            # 取字(堆串基址, 下标) → 按字节读入（零扩展）
            base = self.expr(node.args[0])
            idx = self.expr(node.args[1])
            addr = self.ra.alloc(node.line)
            self.emit(f"加 {R[addr]}, {R[base]}, {R[idx]}")
            self.emit(f"载字 {R[addr]}, [{R[addr]}+0]")
            self.ra.free(base)
            self.ra.free(idx)
            return addr

        if node.name == "写":
            arg = self.expr(node.args[0])
            self.emit(f"写 {R[arg]}")
            self.ra.free(arg)
            return self.ra.alloc(node.line)  # 无返回值

        if node.name == "读":
            reg = self.ra.alloc(node.line)
            self.emit(f"读 {R[reg]}")
            return reg

        if node.name in FLOATBUILTINS:
            arg = self.expr(node.args[0])
            out = self.ra.alloc(node.line)
            self.emit(f"{node.name} {R[out]}, {R[arg]}")
            self.ra.free(arg)
            return out

        args = [self.expr(arg) for arg in node.args]

        live_temps = self.ra.live_temps()
        for reg in live_temps:
            self.emit(f"压 {R[reg]}")

        for i, reg in enumerate(args):
            param = isa.PARAM_REGS[i]
            if reg != param:
                self.emit(f"移 {R[param]}, {R[reg]}")

        back = self.new_label("回")
        self.emit(f"压址 {back}")
        self.emit(f"跳 {node.name}")
        self.label(back)

        ret_temp = self.ra.alloc(node.line)
        if ret_temp != isa.RETURN_REG:
            self.emit(f"移 {R[ret_temp]}, {R[isa.RETURN_REG]}")

        for reg in reversed(live_temps):
            self.emit(f"弹 {R[reg]}")

        for reg in args:
            self.ra.free(reg)

        return ret_temp
