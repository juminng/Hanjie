"""汉界语法分析：记号流 → 统一 AST（缩进块结构）。"""

from __future__ import annotations

from . import ast_nodes as A
from . import lexicon
from .errors import HJError
from .lexer import Token, tokenize

COMPARE_OPS = {"?=", "!=", ">", "<", ">=", "<=", "="}  # = 在表达式/条件位置作相等（用户裁决：既赋值又相等）
ADD_OPS = {"+", "-"}
MUL_OPS = {"*", "/", "%", "余"}  # 余：取余命令词（% 已归百分号）


class Parser:
    def __init__(self, tokens: list[Token]):
        self.toks = tokens
        self.i = 0

    # ------------------------------------------------------------ 基础

    def peek(self, k: int = 0) -> Token:
        idx = min(self.i + k, len(self.toks) - 1)
        return self.toks[idx]

    def at(self, kind: str, value: object = None) -> bool:
        tok = self.peek()
        if tok.kind != kind:
            return False
        return value is None or tok.value == value

    def advance(self) -> Token:
        tok = self.peek()
        if tok.kind != "EOF":
            self.i += 1
        return tok

    def expect(self, kind: str, value: object = None) -> Token:
        tok = self.peek()
        if tok.kind != kind or (value is not None and tok.value != value):
            want = value if value is not None else kind
            raise HJError(
                f"期望 {want!r}，实际是 {tok.value!r}{self._boundary_hint(tok)}",
                tok.line,
                tok.col,
            )
        return self.advance()

    @staticmethod
    def _boundary_hint(tok: Token) -> str:
        """词形运算符贴住操作数时，给出可执行的提示，而不是只说"期望 ')'"。"""
        text = str(tok.value or "")
        if tok.kind != "NAME" or len(text) < 2:
            return ""
        try:
            ops = lexicon.default().table("src.op")
        except Exception:  # 词典自身有问题时，让真正的错误先报出来
            return ""
        for form in ops:
            if text.startswith(form) and len(text) > len(form):
                return (
                    f"（「{text}」被整体识别为一个名字；"
                    f"若想用运算符，请写成「{form}」并在其两侧加空格）"
                )
        return ""

    # ------------------------------------------------------------ 程序

    def parse_program(self) -> A.Program:
        body = []
        while not self.at("EOF"):
            if not self.at("KW", "定义"):
                tok = self.peek()
                raise HJError("顶层只能是 定义 函数", tok.line, tok.col)
            body.append(self.parse_funcdef())
        return A.Program(body=body)

    def parse_funcdef(self) -> A.FuncDef:
        kw = self.expect("KW", "定义")
        name = self.expect("NAME").value
        self.expect("OP", "(")
        params: list[str] = []
        if not self.at("OP", ")"):
            params.append(self.expect("NAME").value)
            while self.at("OP", ","):
                self.advance()
                params.append(self.expect("NAME").value)
        self.expect("OP", ")")
        self.expect("OP", ":")
        body = self.parse_block()
        return A.FuncDef(name=name, params=params, body=body, line=kw.line)

    def parse_block(self) -> list:
        self.expect("NEWLINE")
        self.expect("INDENT")
        stmts = []
        while not self.at("DEDENT") and not self.at("EOF"):
            stmts.append(self.parse_statement())
        self.expect("DEDENT")
        return stmts

    # ------------------------------------------------------------ 语句

    def parse_statement(self):
        tok = self.peek()
        if tok.kind == "KW":
            word = tok.value
            if word == "返":
                return self.parse_return()
            if word == "若":
                return self.parse_if()
            if word == "当":
                return self.parse_while()
            if word == "断":
                self.advance()
                self.expect("NEWLINE")
                return A.Break(line=tok.line)
            if word == "续":
                self.advance()
                self.expect("NEWLINE")
                return A.Continue(line=tok.line)
            if word == "印":
                return self.parse_print()
            if word == "数组":
                return self.parse_array_decl()
            if word == "否":
                raise HJError("「否」必须紧跟在 若 的块之后", tok.line, tok.col)
            if word == "定义":
                raise HJError("「定义」不能出现在函数体内", tok.line, tok.col)

        if (
            tok.kind == "NAME"
            and self.peek(1).kind == "OP"
            and self.peek(1).value == "="
        ):
            name = self.advance().value
            self.advance()  # '='
            value = self.parse_expression()
            self.expect("NEWLINE")
            return A.Assign(name=name, value=value, line=tok.line)

        if (
            tok.kind == "NAME"
            and self.peek(1).kind == "OP"
            and self.peek(1).value == "["
        ):
            # 名[下标] = 值
            name = self.advance().value
            self.advance()  # '['
            index = self.parse_expression()
            self.expect("OP", "]")
            self.expect("OP", "=")
            value = self.parse_expression()
            self.expect("NEWLINE")
            return A.IndexAssign(name=name, index=index, value=value, line=tok.line)

        expr = self.parse_expression()
        self.expect("NEWLINE")
        return A.ExprStmt(expr=expr, line=tok.line)

    def parse_array_decl(self) -> A.ArrayDecl:
        tok = self.expect("KW", "数组")
        name = self.expect("NAME").value
        self.expect("OP", ",")
        size = self.parse_expression()
        self.expect("NEWLINE")
        return A.ArrayDecl(name=name, size=size, line=tok.line)

    def parse_return(self) -> A.Return:
        tok = self.expect("KW", "返")
        if self.at("NEWLINE"):
            self.advance()
            return A.Return(value=None, line=tok.line)
        value = self.parse_expression()
        self.expect("NEWLINE")
        return A.Return(value=value, line=tok.line)

    def parse_if(self) -> A.If:
        tok = self.expect("KW", "若")
        cond = self.parse_expression()
        self.expect("OP", ":")
        then = self.parse_block()
        orelse = None
        if self.at("KW", "否"):
            self.advance()
            self.expect("OP", ":")
            orelse = self.parse_block()
        return A.If(cond=cond, then=then, orelse=orelse, line=tok.line)

    def parse_while(self) -> A.While:
        tok = self.expect("KW", "当")
        cond = self.parse_expression()
        self.expect("OP", ":")
        body = self.parse_block()
        return A.While(cond=cond, body=body, line=tok.line)

    def parse_print(self) -> A.Print:
        tok = self.expect("KW", "印")
        self.expect("OP", "(")
        arg = self.parse_expression()
        self.expect("OP", ")")
        self.expect("NEWLINE")
        return A.Print(arg=arg, line=tok.line)

    # ------------------------------------------------------------ 表达式

    def parse_expression(self):
        return self.parse_comparison()

    def parse_comparison(self):
        left = self.parse_bitor()
        tok = self.peek()
        if tok.kind == "OP" and tok.value in COMPARE_OPS:
            self.advance()
            right = self.parse_bitor()
            # 归一化：赋值号 = 在表达式/条件位置作相等（用户裁决「既赋值又相等」）
            op = "?=" if tok.value == "=" else tok.value
            return A.Compare(op=op, left=left, right=right, line=tok.line)
        return left

    def parse_bitor(self):
        node = self.parse_bitxor()
        while self.peek().kind == "OP" and self.peek().value == "|":
            tok = self.advance()
            right = self.parse_bitxor()
            node = A.BinOp(op="|", left=node, right=right, line=tok.line)
        return node

    def parse_bitxor(self):
        node = self.parse_bitand()
        while self.peek().kind == "OP" and self.peek().value == "⊕":
            tok = self.advance()
            right = self.parse_bitand()
            node = A.BinOp(op="^", left=node, right=right, line=tok.line)
        return node

    def parse_pow(self):
        """乘方：`^`（数学记号）与命令词「幂」；右结合。"""
        node = self.parse_factor()
        if self.peek().kind == "OP" and self.peek().value in ("^", "幂"):
            tok = self.advance()
            right = self.parse_pow()
            node = A.BinOp(op="**", left=node, right=right, line=tok.line)
        return node

    def parse_bitand(self):
        node = self.parse_shift()
        while self.peek().kind == "OP" and self.peek().value == "&":
            tok = self.advance()
            right = self.parse_shift()
            node = A.BinOp(op="&", left=node, right=right, line=tok.line)
        return node

    def parse_shift(self):
        node = self.parse_additive()
        while self.peek().kind == "OP" and self.peek().value in ("<<", ">>"):
            tok = self.advance()
            right = self.parse_additive()
            node = A.BinOp(op=tok.value, left=node, right=right, line=tok.line)
        return node

    def parse_additive(self):
        node = self.parse_term()
        while self.peek().kind == "OP" and self.peek().value in ADD_OPS:
            tok = self.advance()
            right = self.parse_term()
            node = A.BinOp(op=tok.value, left=node, right=right, line=tok.line)
        return node

    def parse_term(self):
        node = self.parse_pow()
        while self.peek().kind == "OP" and self.peek().value in MUL_OPS:
            tok = self.advance()
            right = self.parse_pow()
            # 归一化：命令词「余」→ 内部记号 %（codegen 按 % 查表）
            op = "%" if tok.value == "余" else tok.value
            node = A.BinOp(op=op, left=node, right=right, line=tok.line)
        return node

    def parse_factor(self):
        tok = self.peek()
        if tok.kind == "OP" and tok.value in ("-", "~"):
            self.advance()
            operand = self.parse_factor()
            return A.UnaryOp(op=tok.value, operand=operand, line=tok.line)
        return self.parse_primary()

    # 布尔/无值字面量（词典 N 类：正确=1、错误=0、无值=None）
    LITERALS = {"正确": 1, "错误": 0, "无值": None}

    def parse_primary(self):
        tok = self.peek()
        if tok.kind == "NAME" and tok.value in self.LITERALS:
            self.advance()
            return A.Literal(value=self.LITERALS[tok.value], line=tok.line)
        if tok.kind == "INT":
            self.advance()
            return A.Literal(value=tok.value, line=tok.line)
        if tok.kind == "FLOAT":
            self.advance()
            return A.Literal(value=float(tok.value), line=tok.line)
        if tok.kind == "STR":
            self.advance()
            return A.Literal(value=tok.value, line=tok.line)
        if tok.kind == "NAME":
            name = self.advance().value
            if self.at("OP", "("):
                self.advance()
                args = []
                if not self.at("OP", ")"):
                    args.append(self.parse_expression())
                    while self.at("OP", ","):
                        self.advance()
                        args.append(self.parse_expression())
                self.expect("OP", ")")
                return A.Call(name=name, args=args, line=tok.line)
            if self.at("OP", "["):
                self.advance()
                index = self.parse_expression()
                self.expect("OP", "]")
                return A.Index(value=A.Name(id=name, line=tok.line), index=index, line=tok.line)
            return A.Name(id=name, line=tok.line)
        if tok.kind == "OP" and tok.value == "(":
            self.advance()
            inner = self.parse_expression()
            self.expect("OP", ")")
            return inner
        raise HJError(f"这里应该是表达式，实际是 {tok.value!r}", tok.line, tok.col)


def parse(source: str) -> A.Program:
    return Parser(tokenize(source)).parse_program()
