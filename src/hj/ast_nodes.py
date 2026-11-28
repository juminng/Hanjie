"""统一 AST 节点。

四条前端（汉界 / Python 子集 / C 子集 / HVM 反编译）共享本模块的节点类型；
`canonical()` 给出往返比对用的唯一序列化口径（见 spec/ast.md）。
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from typing import Any


@dataclass
class Node:
    line: int = 0


@dataclass
class Program(Node):
    body: list = field(default_factory=list)


@dataclass
class FuncDef(Node):
    name: str = ""
    params: list[str] = field(default_factory=list)
    body: list = field(default_factory=list)


@dataclass
class VarDecl(Node):
    name: str = ""
    value: Any = None


@dataclass
class ArrayDecl(Node):
    name: str = ""
    size: Any = None


@dataclass
class Index(Node):
    value: Any = None
    index: Any = None


@dataclass
class IndexAssign(Node):
    name: str = ""
    index: Any = None
    value: Any = None


@dataclass
class Assign(Node):
    name: str = ""
    value: Any = None


@dataclass
class If(Node):
    cond: Any = None
    then: list = field(default_factory=list)
    orelse: list | None = None


@dataclass
class While(Node):
    cond: Any = None
    body: list = field(default_factory=list)


@dataclass
class Return(Node):
    value: Any = None


@dataclass
class Break(Node):
    pass


@dataclass
class Continue(Node):
    pass


@dataclass
class Call(Node):
    name: str = ""
    args: list = field(default_factory=list)


@dataclass
class Print(Node):
    arg: Any = None


@dataclass
class BinOp(Node):
    op: str = ""
    left: Any = None
    right: Any = None


@dataclass
class UnaryOp(Node):
    op: str = ""
    operand: Any = None


@dataclass
class Compare(Node):
    op: str = ""
    left: Any = None
    right: Any = None


@dataclass
class Literal(Node):
    value: Any = None


@dataclass
class Name(Node):
    id: str = ""


@dataclass
class ExprStmt(Node):
    expr: Any = None


def to_obj(node: Any) -> Any:
    """节点 → 纯 JSON 结构；line 丢弃，空 orelse 归 None。"""
    if node is None:
        return None
    if isinstance(node, list):
        return [to_obj(item) for item in node]
    if isinstance(node, Program):
        return {"kind": "Program", "body": to_obj(node.body)}
    if isinstance(node, FuncDef):
        return {
            "kind": "FuncDef",
            "name": node.name,
            "params": list(node.params),
            "body": to_obj(node.body),
        }
    if isinstance(node, VarDecl):
        return {"kind": "VarDecl", "name": node.name, "value": to_obj(node.value)}
    if isinstance(node, ArrayDecl):
        return {"kind": "ArrayDecl", "name": node.name, "size": to_obj(node.size)}
    if isinstance(node, Index):
        return {"kind": "Index", "value": to_obj(node.value), "index": to_obj(node.index)}
    if isinstance(node, IndexAssign):
        return {"kind": "IndexAssign", "name": node.name,
                "index": to_obj(node.index), "value": to_obj(node.value)}
    if isinstance(node, Assign):
        return {"kind": "Assign", "name": node.name, "value": to_obj(node.value)}
    if isinstance(node, If):
        return {
            "kind": "If",
            "cond": to_obj(node.cond),
            "then": to_obj(node.then),
            "orelse": to_obj(node.orelse) if node.orelse else None,
        }
    if isinstance(node, While):
        return {"kind": "While", "cond": to_obj(node.cond), "body": to_obj(node.body)}
    if isinstance(node, Return):
        return {"kind": "Return", "value": to_obj(node.value)}
    if isinstance(node, Break):
        return {"kind": "Break"}
    if isinstance(node, Continue):
        return {"kind": "Continue"}
    if isinstance(node, Call):
        return {"kind": "Call", "name": node.name, "args": to_obj(node.args)}
    if isinstance(node, Print):
        return {"kind": "Print", "arg": to_obj(node.arg)}
    if isinstance(node, BinOp):
        return {
            "kind": "BinOp",
            "op": node.op,
            "left": to_obj(node.left),
            "right": to_obj(node.right),
        }
    if isinstance(node, UnaryOp):
        return {"kind": "UnaryOp", "op": node.op, "operand": to_obj(node.operand)}
    if isinstance(node, Compare):
        return {
            "kind": "Compare",
            "op": node.op,
            "left": to_obj(node.left),
            "right": to_obj(node.right),
        }
    if isinstance(node, Literal):
        return {"kind": "Literal", "value": node.value}
    if isinstance(node, Name):
        return {"kind": "Name", "id": node.id}
    if isinstance(node, ExprStmt):
        return {"kind": "ExprStmt", "expr": to_obj(node.expr)}
    raise TypeError(f"未登记为 AST 节点: {type(node).__name__}")


def canonical(node: Any) -> str:
    """规范化 JSON 文本，往返比较只认这个字符串。"""
    return json.dumps(to_obj(node), ensure_ascii=False, sort_keys=True)
