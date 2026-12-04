"""Python 子集 → 汉界 AST（P2b）。

用标准库 `ast` 解析，再逐节点映射；**任何不在子集里的构造都报"子集外"并带行号**。
映射表见 `spec/py-c-subset.md`。

三个约定：
1. `_hj_div` / `_hj_mod` 调用还原成 `/`、`%` 二元运算（生成器的正向映射的逆）；
2. 以 `_hj_` 开头的函数定义是运行时辅助函数，解析时丢弃；
3. 末尾的 `主()` 是入口标记，解析时丢弃。
"""

from __future__ import annotations

import ast

from . import ast_nodes as A
from .errors import HJError

CMP = {
    ast.Eq: "?=",
    ast.NotEq: "!=",
    ast.Gt: ">",
    ast.Lt: "<",
    ast.GtE: ">=",
    ast.LtE: "<=",
}
HELPER_PREFIX = "_hj_"
ARG_LIMIT = 4


def _err(node, why: str) -> None:
    # 行号交给 HJError 统一前缀，这里只负责判定"子集外"
    line = getattr(node, "lineno", 0) or 0
    raise HJError(f"子集外：{why}", line)


def parse_py(source: str) -> A.Program:
    try:
        tree = ast.parse(source)
    except SyntaxError as exc:
        raise HJError(f"Python 语法错误（第 {exc.lineno} 行）：{exc.msg}") from None
    return Converter().program(tree)


class Converter:
    # ------------------------------------------------------------ 模块

    def program(self, tree: ast.Module) -> A.Program:
        nodes = list(tree.body)
        nodes = self._drop_entry_marker(nodes)
        body = []
        for node in nodes:
            if isinstance(node, ast.FunctionDef) and node.name.startswith(HELPER_PREFIX):
                continue
            if isinstance(node, (ast.Import, ast.ImportFrom)):
                # 只允许辅助函数用的 import sys / struct
                if (isinstance(node, ast.Import)
                        and all(a.name in ("sys", "struct") for a in node.names)):
                    continue
                _err(node, "模块顶层只能是函数定义（只允许 import sys/struct 供辅助函数）")
            if isinstance(node, ast.FunctionDef):
                body.append(self.func(node))
                continue
            _err(node, "模块顶层只能是函数定义")
        return A.Program(body=body)

    @staticmethod
    def _drop_entry_marker(nodes: list) -> list:
        if not nodes:
            return nodes
        last = nodes[-1]
        if (
            isinstance(last, ast.Expr)
            and isinstance(last.value, ast.Call)
            and isinstance(last.value.func, ast.Name)
            and last.value.func.id == "主"
            and not last.value.args
            and not last.value.keywords
        ):
            return nodes[:-1]
        return nodes

    # ------------------------------------------------------------ 函数

    def func(self, node: ast.FunctionDef) -> A.FuncDef:
        args = node.args
        if args.vararg or args.kwarg or args.kwonlyargs:
            _err(node, "不支持 *args / **kwargs / 只关键字参数")
        if args.defaults or args.kw_defaults:
            _err(node, "不支持默认参数")
        if getattr(args, "posonlyargs", None):
            _err(node, "不支持只位置参数")
        if node.decorator_list:
            _err(node, "不支持装饰器")
        params = [a.arg for a in args.args]
        if len(params) > ARG_LIMIT:
            _err(node, f"参数超过 {ARG_LIMIT} 个（汉界上限）")
        body = [self.stmt(s) for s in node.body]
        return A.FuncDef(name=node.name, params=params, body=body, line=node.lineno)

    # ------------------------------------------------------------ 语句

    def stmt(self, node):
        if isinstance(node, ast.Assign):
            if len(node.targets) != 1:
                _err(node, "只支持单目标赋值 name = expr")
            target = node.targets[0]
            if isinstance(target, ast.Subscript):
                name = target.value
                if not isinstance(name, ast.Name):
                    _err(node, "只支持下标的基址是名字")
                return A.IndexAssign(
                    name=name.id,
                    index=self.expr(target.slice),
                    value=self.expr(node.value),
                    line=node.lineno,
                )
            if not isinstance(target, ast.Name):
                _err(node, "只支持单目标赋值 name = expr")
            # 数组声明：x = _hj_alloc(n)
            if (isinstance(node.value, ast.Call)
                    and isinstance(node.value.func, ast.Name)
                    and node.value.func.id == "_hj_alloc"
                    and len(node.value.args) == 1 and not node.value.keywords):
                return A.ArrayDecl(
                    name=target.id,
                    size=self.expr(node.value.args[0]),
                    line=node.lineno,
                )
            return A.Assign(
                name=target.id,
                value=self.expr(node.value),
                line=node.lineno,
            )
        if isinstance(node, ast.AugAssign):
            _err(node, "不支持增强赋值（+= 等）")
        if isinstance(node, ast.AnnAssign):
            _err(node, "不支持注解赋值")
        if isinstance(node, ast.Expr):
            return self.expr_stmt(node)
        if isinstance(node, ast.If):
            orelse = [self.stmt(s) for s in node.orelse] if node.orelse else None
            return A.If(
                cond=self.cond(node.test),
                then=[self.stmt(s) for s in node.body],
                orelse=orelse,
                line=node.lineno,
            )
        if isinstance(node, ast.While):
            return A.While(
                cond=self.cond(node.test),
                body=[self.stmt(s) for s in node.body],
                line=node.lineno,
            )
        if isinstance(node, ast.Return):
            return A.Return(
                value=self.expr(node.value) if node.value is not None else None,
                line=node.lineno,
            )
        if isinstance(node, ast.Break):
            return A.Break(line=node.lineno)
        if isinstance(node, ast.Continue):
            return A.Continue(line=node.lineno)
        _err(node, f"不支持的语句 {type(node).__name__}")

    def expr_stmt(self, node: ast.Expr):
        value = node.value
        if isinstance(value, ast.Call) and isinstance(value.func, ast.Name):
            if value.func.id == "print":
                if len(value.args) != 1 or value.keywords:
                    _err(node, "print 只接受 1 个位置参数")
                return A.Print(arg=self.expr(value.args[0]), line=node.lineno)
            if value.func.id == "_hj_puts":
                if len(value.args) != 1 or value.keywords:
                    _err(node, "_hj_puts 只接受 1 个参数")
                return A.Print(arg=self.expr(value.args[0]), line=node.lineno)
            return A.ExprStmt(expr=self.expr(value), line=node.lineno)
        _err(node, "表达式语句只能是函数调用或 print")

    # ------------------------------------------------------------ 条件

    def cond(self, node):
        if not isinstance(node, ast.Compare):
            _err(node, "条件必须是比较表达式（不接受真值判断）")
        if len(node.ops) != 1:
            _err(node, "不支持链式比较")
        op = CMP.get(type(node.ops[0]))
        if op is None:
            _err(node, f"不支持的比较运算符 {type(node.ops[0]).__name__}")
        return A.Compare(
            op=op,
            left=self.expr(node.left),
            right=self.expr(node.comparators[0]),
            line=node.lineno,
        )

    # ------------------------------------------------------------ 表达式

    def expr(self, node):
        if isinstance(node, ast.Constant):
            if isinstance(node.value, bool):
                _err(node, "不支持布尔字面量")
            if isinstance(node.value, int):
                return A.Literal(value=node.value, line=node.lineno)
            if isinstance(node.value, float):
                return A.Literal(value=node.value, line=node.lineno)
            if isinstance(node.value, str):
                return A.Literal(value=node.value, line=node.lineno)
            _err(node, f"不支持的字面量 {type(node.value).__name__}")
        if isinstance(node, ast.Name):
            return A.Name(id=node.id, line=node.lineno)
        if isinstance(node, ast.Subscript):
            if not isinstance(node.value, ast.Name):
                _err(node, "只支持下标的基址是名字")
            return A.Index(value=A.Name(id=node.value.id, line=node.lineno),
                           index=self.expr(node.slice), line=node.lineno)
        if isinstance(node, ast.BinOp):
            op = {ast.Add: "+", ast.Sub: "-", ast.Mult: "*", ast.Div: "/",
                  ast.BitAnd: "&", ast.BitOr: "|", ast.BitXor: "^",
                  ast.RShift: ">>"}.get(type(node.op))
            if op is None:
                _err(node, "不支持的运算符（除/余/左移须经 _hj_div/_hj_mod/_hj_shl）")
            return A.BinOp(
                op=op,
                left=self.expr(node.left),
                right=self.expr(node.right),
                line=node.lineno,
            )
        if isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.USub):
            return A.UnaryOp(op="-", operand=self.expr(node.operand), line=node.lineno)
        if isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.Invert):
            return A.UnaryOp(op="~", operand=self.expr(node.operand), line=node.lineno)
        if isinstance(node, ast.Call):
            return self.call(node)
        if isinstance(node, ast.Compare):
            _err(node, "比较表达式只能出现在条件里")
        _err(node, f"不支持的表达式 {type(node).__name__}")

    def call(self, node: ast.Call):
        if not isinstance(node.func, ast.Name):
            _err(node, "只支持直接函数调用")
        if node.keywords:
            _err(node, "不支持关键字实参")
        name = node.func.id
        if name == "print":
            _err(node, "print 只能作为语句")
        if name == "_hj_puts":
            _err(node, "_hj_puts 只能作为语句")
        args = [self.expr(a) for a in node.args]
        if name in ("_hj_div", "_hj_mod") and len(args) == 2:
            return A.BinOp(
                op="/" if name == "_hj_div" else "%",
                left=args[0],
                right=args[1],
                line=node.lineno,
            )
        if name == "_hj_shl" and len(args) == 2:
            return A.BinOp(op="<<", left=args[0], right=args[1], line=node.lineno)
        if name == "_hj_f32" and len(args) == 1:
            return args[0]  # float32 舍入包裹是转译细节，还原时透明剥掉
        if name == "_hj_free" and len(args) == 1:
            return A.Call(name="释放", args=args, line=node.lineno)
        if name in ("int", "float") and len(args) == 1:
            return A.Call(name="化整" if name == "int" else "化浮",
                          args=args, line=node.lineno)
        rename = {"_hj_read": "读", "_hj_readn": "串读", "_hj_byte": "取字",
                  "_hj_concat": "接", "_hj_write": "写"}
        if name in rename:
            if len(args) > ARG_LIMIT:
                _err(node, f"实参超过 {ARG_LIMIT} 个")
            return A.Call(name=rename[name], args=args, line=node.lineno)
        if len(args) > ARG_LIMIT:
            _err(node, f"实参超过 {ARG_LIMIT} 个")
        return A.Call(name=name, args=args, line=node.lineno)
