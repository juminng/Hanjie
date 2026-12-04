"""汉界 AST → Python 子集源码（P2b）。

映射表见 `spec/py-c-subset.md`。两条硬约束：

1. 除法/取余不直接发 `/` 或 `//`——HVM 是向零截断，Python 的 `//` 是向下取整，
   负数上不一致；改发 `_hj_div` / `_hj_mod` 辅助函数（用到才发）。
2. 末尾固定追加 `主()`，让产物可直接运行；`parser_py` 会把它当入口标记丢弃。
"""

from __future__ import annotations

import json
import keyword

from . import ast_nodes as A
from .errors import HJError

BIN = {"+": "+", "-": "-", "*": "*", "&": "&", "|": "|", "^": "^", ">>": ">>"}
CMP = {"?=": "==", "!=": "!=", ">": ">", "<": "<", ">=": ">=", "<=": "<="}
RESERVED_NAMES = {"print", "abs", "int", "float", "len", "str", "range"} | {"sys"}
HELPER_PREFIX = "_hj_"

HELPER_F32 = '''\
def _hj_f32(x):
    return struct.unpack("<f", struct.pack("<f", x))[0]
'''

HELPER_SHIFT = '''\
def _hj_shl(a, b):
    return ((a << (b & 31)) & 0xFFFFFFFF) - 0x100000000 if (a << (b & 31)) & 0x80000000 else (a << (b & 31)) & 0xFFFFFFFF
'''

HELPER_ALLOC = '''\
def _hj_alloc(n):
    return [0] * n
'''

HELPER_FREE = '''\
def _hj_free(a):
    return None
'''

HELPER_DIV = '''\
def _hj_div(a, b):
    if b == 0:
        raise ZeroDivisionError("除零")
    q = abs(a) // abs(b)
    return -q if (a < 0) != (b < 0) else q
'''

HELPER_MOD = '''\
def _hj_mod(a, b):
    return a - _hj_div(a, b) * b
'''

# v1.58：I/O 与动态字符串辅助（与 C 桥接的 hj_read/hj_byte/… 对称）
HELPER_READ = '''\
def _hj_read():
    b = sys.stdin.buffer.read(1)
    return b[0] if b else -1
'''

HELPER_READN = '''\
def _hj_readn(n):
    return sys.stdin.buffer.read(n).decode("latin-1")
'''

HELPER_BYTE = '''\
def _hj_byte(s, i):
    return ord(s[i]) if 0 <= i < len(s) else 0
'''

HELPER_WRITE = '''\
def _hj_write(x):
    sys.stdout.write(chr(x & 255))
'''

HELPER_CONCAT = '''\
def _hj_concat(a, b):
    return a + b
'''

HELPER_PUTS = '''\
def _hj_puts(s):
    sys.stdout.write(s)
'''


def _check_name(name: str, line: int = 0) -> None:
    if name in RESERVED_NAMES or name.startswith(HELPER_PREFIX):
        raise HJError(f"子集外：名字 {name!r} 与 Python 运行时冲突", line)
    if keyword.iskeyword(name):
        raise HJError(f"子集外：名字 {name!r} 是 Python 关键字", line)


class CodeGenPy:
    def __init__(self, program: A.Program):
        self.program = program
        self.lines: list[str] = []
        self.depth = 0

    # ------------------------------------------------------------ 输出

    def emit(self, text: str) -> None:
        self.lines.append("    " * self.depth + text)

    def gen(self) -> str:
        program = self.program
        uses_div, uses_mod = self._scan_ops(program)
        needs = self._scan_needs(program)
        self.floats = self._collect_floats(program)
        self.uses_float = bool(self.floats) or self._any_float_literal(program)
        if self.uses_float:
            needs["f32"] = True
        if any(needs.values()) or self.uses_float:
            self.lines.append("import sys")
            if self.uses_float:
                self.lines.append("import struct")
            self.lines.append("")
        for key, text in (
            ("f32", HELPER_F32),
            ("shift", HELPER_SHIFT),
            ("alloc", HELPER_ALLOC),
            ("free", HELPER_FREE),
            ("read", HELPER_READ),
            ("readn", HELPER_READN),
            ("byte", HELPER_BYTE),
            ("write", HELPER_WRITE),
            ("concat", HELPER_CONCAT),
            ("puts", HELPER_PUTS),
        ):
            if needs.get(key):
                for line in text.rstrip("\n").splitlines():
                    self.lines.append(line)
                self.lines.append("")
        if uses_div or uses_mod:
            for line in HELPER_DIV.rstrip("\n").splitlines():
                self.lines.append(line)
            self.lines.append("")
        if uses_mod:
            for line in HELPER_MOD.rstrip("\n").splitlines():
                self.lines.append(line)
            self.lines.append("")

        for node in program.body:
            if isinstance(node, A.FuncDef):
                self.gen_func(node)

        if any(isinstance(n, A.FuncDef) and n.name == "主" for n in program.body):
            self.lines.append("")
            self.lines.append("主()")
        return "\n".join(self.lines) + "\n"

    def _scan_needs(self, program: A.Program) -> dict[str, bool]:
        """扫描用到哪些 I/O / 字符串辅助函数。"""
        needs = {"read": False, "readn": False, "byte": False,
                 "write": False, "concat": False, "puts": False,
                 "shift": False, "alloc": False, "free": False, "f32": False}
        # 第一遍：收集堆串变量（与语句顺序无关）
        strheap: set[str] = set()
        stack: list = list(program.body)
        while stack:
            node = stack.pop()
            if isinstance(node, A.Assign):
                if isinstance(node.value, A.Call) and node.value.name in ("串读", "接"):
                    strheap.add(node.name)
                elif isinstance(node.value, A.Name) and node.value.id in strheap:
                    strheap.add(node.name)
                stack.append(node.value)
            elif isinstance(node, A.Call):
                stack.extend(node.args)
            elif isinstance(node, A.Print):
                stack.append(node.arg)
            elif isinstance(node, A.BinOp):
                stack.extend([node.left, node.right])
            elif isinstance(node, A.UnaryOp):
                stack.append(node.operand)
            elif isinstance(node, A.If):
                stack.extend([node.cond, *node.then, *(node.orelse or [])])
            elif isinstance(node, A.While):
                stack.extend([node.cond, *node.body])
            elif isinstance(node, A.Return) and node.value is not None:
                stack.append(node.value)
            elif isinstance(node, A.FuncDef):
                stack.extend(node.body)
        # 第二遍：统计辅助函数
        stack = list(program.body)
        while stack:
            node = stack.pop()
            if isinstance(node, A.Call):
                if node.name == "读":
                    needs["read"] = True
                elif node.name == "串读":
                    needs["readn"] = True
                elif node.name == "取字":
                    needs["byte"] = True
                elif node.name == "写":
                    needs["write"] = True
                elif node.name == "接":
                    needs["concat"] = True
                stack.extend(node.args)
            elif isinstance(node, A.Print):
                if isinstance(node.arg, A.Name) and node.arg.id in strheap:
                    needs["puts"] = True
                stack.append(node.arg)
            elif isinstance(node, A.Assign):
                stack.append(node.value)
            elif isinstance(node, A.BinOp):
                if node.op == "<<":
                    needs["shift"] = True
                stack.extend([node.left, node.right])
            elif isinstance(node, A.UnaryOp):
                stack.append(node.operand)
            elif isinstance(node, A.ArrayDecl):
                needs["alloc"] = True
                stack.append(node.size)
            elif isinstance(node, A.Index):
                stack.extend([node.index, node.value])
            elif isinstance(node, A.IndexAssign):
                stack.extend([node.index, node.value])
            elif isinstance(node, A.Call) and node.name == "释放":
                needs["free"] = True
                stack.extend(node.args)
            elif isinstance(node, A.If):
                stack.extend([node.cond, *node.then, *(node.orelse or [])])
            elif isinstance(node, A.While):
                stack.extend([node.cond, *node.body])
            elif isinstance(node, A.Return) and node.value is not None:
                stack.append(node.value)
            elif isinstance(node, A.ExprStmt):
                stack.append(node.expr)
            elif isinstance(node, A.FuncDef):
                stack.extend(node.body)
        self._strheap = strheap
        return needs

    def _is_float(self, node, floats: set[str]) -> bool:
        if isinstance(node, A.Literal):
            return isinstance(node.value, float)
        if isinstance(node, A.Name):
            return node.id in floats
        if isinstance(node, A.Call):
            return node.name == "化浮"
        if isinstance(node, A.BinOp):
            return self._is_float(node.left, floats) or self._is_float(node.right, floats)
        if isinstance(node, A.UnaryOp):
            return self._is_float(node.operand, floats)
        return False

    def _collect_floats(self, program: A.Program) -> set[str]:
        floats: set[str] = set()
        stack: list = list(program.body)
        while stack:
            node = stack.pop()
            if isinstance(node, A.Assign):
                if self._is_float(node.value, floats):
                    floats.add(node.name)
                else:
                    floats.discard(node.name)
                stack.append(node.value)
            elif isinstance(node, A.BinOp):
                stack.extend([node.left, node.right])
            elif isinstance(node, A.UnaryOp):
                stack.append(node.operand)
            elif isinstance(node, A.Call):
                stack.extend(node.args)
            elif isinstance(node, A.Print):
                stack.append(node.arg)
            elif isinstance(node, A.If):
                stack.extend([node.cond, *node.then, *(node.orelse or [])])
            elif isinstance(node, A.While):
                stack.extend([node.cond, *node.body])
            elif isinstance(node, A.Return) and node.value is not None:
                stack.append(node.value)
            elif isinstance(node, A.ExprStmt):
                stack.append(node.expr)
            elif isinstance(node, (A.Index, A.IndexAssign)):
                stack.extend([node.value, node.index])
            elif isinstance(node, A.ArrayDecl):
                stack.append(node.size)
            elif isinstance(node, A.FuncDef):
                stack.extend(node.body)
        return floats

    def _any_float_literal(self, program: A.Program) -> bool:
        stack: list = list(program.body)
        while stack:
            node = stack.pop()
            if isinstance(node, A.Literal) and isinstance(node.value, float):
                return True
            if isinstance(node, A.FuncDef):
                stack.extend(node.body)
            elif isinstance(node, A.Assign):
                stack.append(node.value)
            elif isinstance(node, A.BinOp):
                stack.extend([node.left, node.right])
            elif isinstance(node, A.UnaryOp):
                stack.append(node.operand)
            elif isinstance(node, A.Call):
                stack.extend(node.args)
            elif isinstance(node, A.Print):
                stack.append(node.arg)
            elif isinstance(node, A.Return) and node.value is not None:
                stack.append(node.value)
            elif isinstance(node, A.If):
                stack.extend([node.cond, *node.then, *(node.orelse or [])])
            elif isinstance(node, A.While):
                stack.extend([node.cond, *node.body])
            elif isinstance(node, A.ExprStmt):
                stack.append(node.expr)
        return False

    def _scan_ops(self, program: A.Program) -> tuple[bool, bool]:
        div = mod = False
        stack = list(program.body)
        while stack:
            node = stack.pop()
            if isinstance(node, A.BinOp):
                div = div or node.op == "/"
                mod = mod or node.op == "%"
                stack.extend([node.left, node.right])
            elif isinstance(node, (A.UnaryOp,)):
                stack.append(node.operand)
            elif isinstance(node, A.Call):
                stack.extend(node.args)
            elif isinstance(node, A.Print):
                stack.append(node.arg)
            elif isinstance(node, A.Assign):
                stack.append(node.value)
            elif isinstance(node, A.If):
                stack.extend([node.cond, *node.then, *(node.orelse or [])])
            elif isinstance(node, A.While):
                stack.extend([node.cond, *node.body])
            elif isinstance(node, A.Return) and node.value is not None:
                stack.append(node.value)
            elif isinstance(node, A.FuncDef):
                stack.extend(node.body)
        return div, mod

    # ------------------------------------------------------------ 函数

    def gen_func(self, fd: A.FuncDef) -> None:
        _check_name(fd.name, fd.line)
        for p in fd.params:
            _check_name(p, fd.line)
        params = ", ".join(fd.params)
        self.emit(f"def {fd.name}({params}):")
        self.depth += 1
        if not fd.body:
            self.emit("pass")
        else:
            for stmt in fd.body:
                self.gen_stmt(stmt)
        self.depth -= 1
        self.lines.append("")

    # ------------------------------------------------------------ 语句

    def gen_stmt(self, stmt) -> None:
        if isinstance(stmt, A.Assign):
            self.emit(f"{stmt.name} = {self.expr(stmt.value)}")
            return
        if isinstance(stmt, A.ArrayDecl):
            self.emit(f"{stmt.name} = _hj_alloc({self.expr(stmt.size)})")
            return
        if isinstance(stmt, A.IndexAssign):
            self.emit(f"{stmt.name}[{self.expr(stmt.index)}] = {self.expr(stmt.value)}")
            return
        if isinstance(stmt, A.Print):
            if isinstance(stmt.arg, A.Name) and stmt.arg.id in getattr(self, "_strheap", set()):
                self.emit(f"_hj_puts({self.expr(stmt.arg)})")
            else:
                self.emit(f"print({self.expr(stmt.arg)})")
            return
        if isinstance(stmt, A.Return):
            if stmt.value is None:
                self.emit("return")
            else:
                self.emit(f"return {self.expr(stmt.value)}")
            return
        if isinstance(stmt, A.Break):
            self.emit("break")
            return
        if isinstance(stmt, A.Continue):
            self.emit("continue")
            return
        if isinstance(stmt, A.If):
            self.gen_if(stmt)
            return
        if isinstance(stmt, A.While):
            self.emit(f"while {self.cond(stmt.cond)}:")
            self.depth += 1
            self.gen_block(stmt.body)
            self.depth -= 1
            return
        if isinstance(stmt, A.ExprStmt):
            if not isinstance(stmt.expr, A.Call):
                raise HJError("表达式语句只能是函数调用", stmt.line)
            self.emit(self.expr(stmt.expr))
            return
        raise HJError(f"子集外：语句 {type(stmt).__name__}", getattr(stmt, "line", 0))

    def gen_block(self, body: list) -> None:
        if not body:
            self.emit("pass")
            return
        for stmt in body:
            self.gen_stmt(stmt)

    def gen_if(self, node: A.If) -> None:
        self.emit(f"if {self.cond(node.cond)}:")
        self.depth += 1
        self.gen_block(node.then)
        self.depth -= 1
        if node.orelse:
            # elif 链在 AST 里就是 orelse=[If]，直接发 elif 更像人写的
            only = node.orelse
            if len(only) == 1 and isinstance(only[0], A.If):
                inner = only[0]
                self.emit(f"elif {self.cond(inner.cond)}:")
                self.depth += 1
                self.gen_block(inner.then)
                self.depth -= 1
                self._gen_else(inner.orelse)
                return
            self.emit("else:")
            self.depth += 1
            self.gen_block(node.orelse)
            self.depth -= 1

    def _gen_else(self, orelse) -> None:
        if not orelse:
            return
        if len(orelse) == 1 and isinstance(orelse[0], A.If):
            inner = orelse[0]
            self.emit(f"elif {self.cond(inner.cond)}:")
            self.depth += 1
            self.gen_block(inner.then)
            self.depth -= 1
            self._gen_else(inner.orelse)
            return
        self.emit("else:")
        self.depth += 1
        self.gen_block(orelse)
        self.depth -= 1

    # ------------------------------------------------------------ 表达式

    def cond(self, node) -> str:
        if not isinstance(node, A.Compare):
            raise HJError("条件必须是比较表达式（子集不产生布尔值）", node.line)
        if (self._is_float(node.left, self.floats)
                or self._is_float(node.right, self.floats)):
            left = f"_hj_f32({self.expr(node.left)})"
            right = f"_hj_f32({self.expr(node.right)})"
            return f"({left} {CMP[node.op]} {right})"
        return (
            f"({self.expr(node.left)} {CMP[node.op]} {self.expr(node.right)})"
        )

    def expr(self, node) -> str:
        if isinstance(node, A.Literal):
            if isinstance(node.value, str):
                return json.dumps(node.value, ensure_ascii=False)
            if isinstance(node.value, float):
                return f"_hj_f32({node.value!r})"
            if not isinstance(node.value, int) or isinstance(node.value, bool):
                raise HJError(f"子集外：字面量 {node.value!r}", node.line)
            return str(node.value)
        if isinstance(node, A.Name):
            return node.id
        if isinstance(node, A.BinOp):
            # 浮点：每个操作数与结果都按 float32 舍入（对齐 HVM 的位型语义）
            if self._is_float(node.left, self.floats) or self._is_float(node.right, self.floats):
                if node.op not in ("+", "-", "*", "/"):
                    raise HJError(f"子集外：浮点运算符 {node.op}", node.line)
                left = f"_hj_f32({self.expr(node.left)})"
                right = f"_hj_f32({self.expr(node.right)})"
                return f"_hj_f32({left} {node.op} {right})"
            if node.op == "/":
                return f"_hj_div({self.expr(node.left)}, {self.expr(node.right)})"
            if node.op == "%":
                return f"_hj_mod({self.expr(node.left)}, {self.expr(node.right)})"
            if node.op == "<<":
                return f"_hj_shl({self.expr(node.left)}, {self.expr(node.right)})"
            if node.op not in BIN:
                raise HJError(f"子集外：运算符 {node.op}", node.line)
            return f"({self.expr(node.left)} {BIN[node.op]} {self.expr(node.right)})"
        if isinstance(node, A.UnaryOp) and node.op in ("-", "~"):
            return f"({node.op}{self.expr(node.operand)})"
        if isinstance(node, A.Call):
            if node.name == "读":
                return "_hj_read()"
            if node.name == "串读":
                return f"_hj_readn({self.expr(node.args[0])})"
            if node.name == "取字":
                return (f"_hj_byte({self.expr(node.args[0])}, "
                        f"{self.expr(node.args[1])})")
            if node.name == "接":
                return (f"_hj_concat({self.expr(node.args[0])}, "
                        f"{self.expr(node.args[1])})")
            if node.name == "写":
                return f"_hj_write({self.expr(node.args[0])})"
            if node.name == "释放":
                return f"_hj_free({node.args[0].id})"
            if node.name == "化整":
                return f"int({self.expr(node.args[0])})"
            if node.name == "化浮":
                return f"_hj_f32(float({self.expr(node.args[0])}))"
            args = ", ".join(self.expr(a) for a in node.args)
            return f"{node.name}({args})"
        if isinstance(node, A.Index):
            if not isinstance(node.value, A.Name):
                raise HJError("子集外：下标基址只能是名字", node.line)
            return f"{node.value.id}[{self.expr(node.index)}]"
        if isinstance(node, (A.ArrayDecl, A.IndexAssign)):
            raise HJError(f"子集外：{type(node).__name__} 只出现在语句位置", getattr(node, "line", 0))
        if isinstance(node, A.Compare):
            raise HJError("比较表达式只能出现在条件里", node.line)
        raise HJError(f"子集外：表达式 {type(node).__name__}", getattr(node, "line", 0))


def to_python(program: A.Program) -> str:
    return CodeGenPy(program).gen()
