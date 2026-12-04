"""汉界 AST → 汉界源码（P3 反编译的输出端）。

只做渲染，不做优化：一行一条语句，缩进 4 空格，条件用 ASCII 算符（与词法归一化后的 AST 一致）。
"""

from __future__ import annotations

import json

from . import ast_nodes as A
from .errors import HJError

BIN = {"+": "+", "-": "-", "*": "*", "/": "/", "%": "%"}
CMP = {"?=": "?=", "!=": "!=", ">": ">", "<": "<", ">=": ">=", "<=": "<="}
INDENT = "    "


class CodeGenHJ:
    def __init__(self, program: A.Program):
        self.program = program
        self.lines: list[str] = []

    def gen(self) -> str:
        for node in self.program.body:
            if isinstance(node, A.FuncDef):
                self.func(node)
        return "\n".join(self.lines).rstrip("\n") + "\n"

    def func(self, fd: A.FuncDef) -> None:
        params = ", ".join(fd.params)
        self.lines.append(f"定义 {fd.name}({params}):")
        if not fd.body:
            self.lines.append(f"{INDENT}停")
            return
        for stmt in fd.body:
            self.stmt(stmt, 1)
        self.lines.append("")

    def stmt(self, node, depth: int) -> None:
        pad = INDENT * depth
        if isinstance(node, A.Assign):
            self.lines.append(f"{pad}{node.name} = {self.expr(node.value)}")
            return
        if isinstance(node, A.Print):
            self.lines.append(f"{pad}印({self.expr(node.arg)})")
            return
        if isinstance(node, A.Return):
            if node.value is None:
                self.lines.append(f"{pad}返")
            else:
                self.lines.append(f"{pad}返 {self.expr(node.value)}")
            return
        if isinstance(node, A.Break):
            self.lines.append(f"{pad}断")
            return
        if isinstance(node, A.Continue):
            self.lines.append(f"{pad}续")
            return
        if isinstance(node, A.ExprStmt):
            self.lines.append(f"{pad}{self.expr(node.expr)}")
            return
        if isinstance(node, A.ArrayDecl):
            self.lines.append(f"{pad}数组 {node.name}, {self.expr(node.size)}")
            return
        if isinstance(node, A.IndexAssign):
            self.lines.append(
                f"{pad}{node.name}[{self.expr(node.index)}] = {self.expr(node.value)}"
            )
            return
        if isinstance(node, A.If):
            self.lines.append(f"{pad}若 {self.cond(node.cond)}:")
            self.block(node.then, depth + 1)
            if node.orelse:
                self.lines.append(f"{pad}否:")
                self.block(node.orelse, depth + 1)
            return
        if isinstance(node, A.While):
            self.lines.append(f"{pad}当 {self.cond(node.cond)}:")
            self.block(node.body, depth + 1)
            return
        raise HJError(f"无法渲染的语句：{type(node).__name__}", getattr(node, "line", 0))

    def block(self, body: list, depth: int) -> None:
        if not body:
            self.lines.append(INDENT * depth + "停")
            return
        for stmt in body:
            self.stmt(stmt, depth)

    def cond(self, node) -> str:
        if not isinstance(node, A.Compare):
            raise HJError("条件必须是比较表达式", getattr(node, "line", 0))
        return f"{self.expr(node.left)} {CMP[node.op]} {self.expr(node.right)}"

    def expr(self, node) -> str:
        if isinstance(node, A.Literal):
            if isinstance(node.value, str):
                return json.dumps(node.value, ensure_ascii=False)
            return str(node.value)
        if isinstance(node, A.Name):
            return node.id
        if isinstance(node, A.BinOp):
            return f"{self.expr(node.left)} {BIN[node.op]} {self.expr(node.right)}"
        if isinstance(node, A.UnaryOp) and node.op in ("-", "~"):
            return f"{node.op}{self.expr(node.operand)}"
        if isinstance(node, A.Call):
            args = ", ".join(self.expr(a) for a in node.args)
            return f"{node.name}({args})"
        if isinstance(node, A.Index):
            return f"{self.expr(node.value)}[{self.expr(node.index)}]"
        raise HJError(f"无法渲染的表达式：{type(node).__name__}", getattr(node, "line", 0))


def to_hj(program: A.Program) -> str:
    return CodeGenHJ(program).gen()
