"""语义分析：函数表、变量作用域、入口约束、P1 未实现构造的边界。

作用域是函数级的（同函数内所有块共享一套变量），这与“变量落在固定寄存器”
的 P1 实现一致；块级作用域留到 P2 的栈帧方案里再谈。
"""

from __future__ import annotations

from . import ast_nodes as A
from . import lexicon
from .errors import HJError

MAX_PARAMS = 4
ENTRY = "主"


class Analyzer:
    def __init__(self, program: A.Program, *, require_entry: bool = True):
        self.program = program
        self.require_entry = require_entry

    def run(self) -> dict[str, A.FuncDef]:
        funcs: dict[str, A.FuncDef] = {}
        for node in self.program.body:
            if not isinstance(node, A.FuncDef):
                raise HJError("顶层只能出现函数定义", getattr(node, "line", 0))
            if node.name in funcs:
                raise HJError(f"函数重复定义: {node.name}", node.line)
            if len(node.params) > MAX_PARAMS:
                raise HJError(
                    f"函数 {node.name} 的参数超过 {MAX_PARAMS} 个（P1 参数走 甲–丁）",
                    node.line,
                )
            if len(set(node.params)) != len(node.params):
                raise HJError(f"函数 {node.name} 的参数名重复", node.line)
            funcs[node.name] = node

        if self.require_entry:
            if ENTRY not in funcs:
                raise HJError(f"缺少入口函数 {ENTRY}")
            if funcs[ENTRY].params:
                raise HJError(f"入口函数 {ENTRY} 不能有参数", funcs[ENTRY].line)

        for fd in funcs.values():
            self._check_func(fd, funcs)
        return funcs

    # ------------------------------------------------------------ 函数体

    def _check_func(self, fd: A.FuncDef, funcs: dict[str, A.FuncDef]) -> None:
        scope = set(fd.params)
        in_entry = fd.name == ENTRY
        self.loop_depth = 0
        self._check_block(fd.body, scope, funcs, in_entry)

    def _check_block(self, stmts, scope: set[str], funcs, in_entry: bool) -> None:
        for stmt in stmts:
            self._check_stmt(stmt, scope, funcs, in_entry)

    def _check_stmt(self, stmt, scope, funcs, in_entry: bool) -> None:
        if isinstance(stmt, A.Assign):
            if stmt.name in funcs:
                raise HJError(f"不能用函数名做变量名: {stmt.name}", stmt.line)
            self._check_expr(stmt.value, scope, funcs)
            scope.add(stmt.name)
            return
        if isinstance(stmt, A.VarDecl):
            self._check_expr(stmt.value, scope, funcs)
            scope.add(stmt.name)
            return
        if isinstance(stmt, A.ArrayDecl):
            if stmt.name in funcs:
                raise HJError(f"不能用函数名做数组名: {stmt.name}", stmt.line)
            self._check_expr(stmt.size, scope, funcs)
            scope.add(stmt.name)
            return
        if isinstance(stmt, A.IndexAssign):
            if stmt.name not in scope:
                raise HJError(f"数组未声明: {stmt.name}", stmt.line)
            self._check_expr(stmt.index, scope, funcs)
            self._check_expr(stmt.value, scope, funcs)
            return
        if isinstance(stmt, A.If):
            self._check_expr(stmt.cond, scope, funcs)
            self._check_block(stmt.then, scope, funcs, in_entry)
            if stmt.orelse:
                self._check_block(stmt.orelse, scope, funcs, in_entry)
            return
        if isinstance(stmt, A.While):
            self._check_expr(stmt.cond, scope, funcs)
            self.loop_depth += 1
            self._check_block(stmt.body, scope, funcs, in_entry)
            self.loop_depth -= 1
            return
        if isinstance(stmt, A.Return):
            if in_entry:
                raise HJError(
                    f"入口函数 {ENTRY} 不能使用「返」（它没有返回地址），请用「停」以外的自然结束",
                    stmt.line,
                )
            if stmt.value is not None:
                self._check_expr(stmt.value, scope, funcs)
            return
        if isinstance(stmt, A.Break):
            if self.loop_depth == 0:
                raise HJError("「断」只能出现在 当 循环内", stmt.line)
            return
        if isinstance(stmt, A.Continue):
            if self.loop_depth == 0:
                raise HJError("「续」只能出现在 当 循环内", stmt.line)
            return
        if isinstance(stmt, A.Print):
            self._check_print(stmt, scope, funcs)
            return
        if isinstance(stmt, A.ExprStmt):
            self._check_expr(stmt.expr, scope, funcs)
            return
        raise HJError(f"未处理的语句类型: {type(stmt).__name__}", getattr(stmt, "line", 0))

    def _check_print(self, stmt: A.Print, scope, funcs) -> None:
        arg = stmt.arg
        if isinstance(arg, A.Literal) and isinstance(arg.value, str):
            return  # 字符串直接进常量池
        if isinstance(arg, A.Literal) and isinstance(arg.value, float):
            raise HJError("浮点不能直接「印」，请先 化整(值) 转成整数", arg.line)
        self._check_expr(arg, scope, funcs)

    # ------------------------------------------------------------ 表达式

    def _check_expr(self, node, scope, funcs) -> None:
        if isinstance(node, A.Literal):
            return  # 整数、浮点、字符串字面量都合法（字符串=池索引值）
        if isinstance(node, A.Name):
            if node.id in scope:
                return
            hits = lexicon.default().registered(node.id)
            if hits:
                states = "、".join(f"{e.id}（{e.status}）" for e in hits)
                raise HJError(
                    f"「{node.id}」是词典登记字（{states}），不能当变量名；"
                    f"reserved = 语法尚未启用，retired = 已退役",
                    node.line,
                )
            raise HJError(f"未定义的变量: {node.id}", node.line)
        if isinstance(node, A.Call):
            if node.name in ("释放",):
                if len(node.args) != 1 or not isinstance(node.args[0], A.Name):
                    raise HJError("释放(名)：需要一个数组名做参数", node.line)
                if node.args[0].id not in scope:
                    raise HJError(f"数组未声明: {node.args[0].id}", node.line)
                return
            if node.name in ("化整", "化浮"):
                if len(node.args) != 1:
                    raise HJError(f"{node.name}(值)：需要一个参数", node.line)
                self._check_expr(node.args[0], scope, funcs)
                return
            if node.name == "串读":
                if len(node.args) != 1:
                    raise HJError("串读(长度)：需要一个参数", node.line)
                self._check_expr(node.args[0], scope, funcs)
                return
            if node.name in ("取字", "写"):
                if len(node.args) != (2 if node.name == "取字" else 1):
                    raise HJError(f"{node.name}：参数个数不对", node.line)
                for arg in node.args:
                    self._check_expr(arg, scope, funcs)
                return
            if node.name == "读":
                if node.args:
                    raise HJError("读()：不接受参数", node.line)
                return
            if node.name == "接":
                if len(node.args) != 2:
                    raise HJError("接(甲, 乙)：需要两个字符串参数", node.line)
                for arg in node.args:
                    self._check_expr(arg, scope, funcs)
                return
            if node.name not in funcs:
                raise HJError(f"未定义的函数: {node.name}", node.line)
            want = len(funcs[node.name].params)
            if len(node.args) != want:
                raise HJError(
                    f"函数 {node.name} 需要 {want} 个参数，实际给了 {len(node.args)} 个",
                    node.line,
                )
            for arg in node.args:
                self._check_expr(arg, scope, funcs)
            return
        if isinstance(node, A.BinOp):
            self._check_expr(node.left, scope, funcs)
            self._check_expr(node.right, scope, funcs)
            return
        if isinstance(node, A.Index):
            self._check_expr(node.value, scope, funcs)
            self._check_expr(node.index, scope, funcs)
            return
        if isinstance(node, A.UnaryOp):
            self._check_expr(node.operand, scope, funcs)
            return
        if isinstance(node, A.Compare):
            self._check_expr(node.left, scope, funcs)
            self._check_expr(node.right, scope, funcs)
            return
        raise HJError(f"未处理的表达式类型: {type(node).__name__}", getattr(node, "line", 0))


def analyze(program: A.Program, *, require_entry: bool = True) -> dict[str, A.FuncDef]:
    return Analyzer(program, require_entry=require_entry).run()
