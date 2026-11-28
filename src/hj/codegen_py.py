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

BIN = {"+": "+", "-": "-", "*": "*"}
CMP = {"==": "==", "!=": "!=", ">": ">", "<": "<", ">=": ">=", "<=": "<="}
RESERVED_NAMES = {"print", "abs"}
HELPER_PREFIX = "_hj_"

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
        if isinstance(stmt, A.Print):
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
        return (
            f"({self.expr(node.left)} {CMP[node.op]} {self.expr(node.right)})"
        )

    def expr(self, node) -> str:
        if isinstance(node, A.Literal):
            if isinstance(node.value, str):
                return json.dumps(node.value, ensure_ascii=False)
            if not isinstance(node.value, int) or isinstance(node.value, bool):
                raise HJError(f"子集外：字面量 {node.value!r}", node.line)
            return str(node.value)
        if isinstance(node, A.Name):
            return node.id
        if isinstance(node, A.BinOp):
            if node.op == "/":
                return f"_hj_div({self.expr(node.left)}, {self.expr(node.right)})"
            if node.op == "%":
                return f"_hj_mod({self.expr(node.left)}, {self.expr(node.right)})"
            if node.op not in BIN:
                raise HJError(f"子集外：运算符 {node.op}", node.line)
            return f"({self.expr(node.left)} {BIN[node.op]} {self.expr(node.right)})"
        if isinstance(node, A.UnaryOp) and node.op == "-":
            return f"(-{self.expr(node.operand)})"
        if isinstance(node, A.Call):
            args = ", ".join(self.expr(a) for a in node.args)
            return f"{node.name}({args})"
        if isinstance(node, A.Compare):
            raise HJError("比较表达式只能出现在条件里", node.line)
        raise HJError(f"子集外：表达式 {type(node).__name__}", getattr(node, "line", 0))


def to_python(program: A.Program) -> str:
    return CodeGenPy(program).gen()
