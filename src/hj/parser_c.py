"""C 子集 → 汉界 AST（P2b-C）。

只认 `hj to --to c` 生成的那一类 C：`int32_t` 整数、函数定义与原型、if/while、break/continue、
return、printf、赋值与调用。标识符是 ASCII 化的，靠文件头 `/* hj-map ... */` 块还原成汉字名。

不做的事：不处理指针、数组、结构体、预处理宏、多文件、类型转换、逗号表达式——遇到就报错。
"""

from __future__ import annotations

import re

from . import ast_nodes as A
from .errors import HJError

TOKEN_RE = re.compile(
    r"""
    (?P<ws>[ \t\r\n]+)
  | (?P<pp>\#[^\n]*)
  | (?P<comment>/\*.*?\*/|//[^\n]*)
  | (?P<str>"(?:\\.|[^"\\])*")
  | (?P<float>\d+\.\d+(?:[eE][+-]?\d+)?[fF]?|\d+[eE][+-]?\d+[fF]?)
  | (?P<int>\d+)
  | (?P<ident>[A-Za-z_][A-Za-z0-9_]*)
  | (?P<punct><=|>=|==|!=|<<|>>|[(){}\[\],;=+\-*/%<>&|^~!])
""",
    re.S | re.X,
)

MAP_RE = re.compile(r"/\*\s*hj-map(?P<body>.*?)\*/", re.S)
TYPE_WORDS = {"int32_t", "int", "float", "char"}
CMP_OPS = {"==": "==", "!=": "!=", ">": ">", "<": "<", ">=": ">=", "<=": "<="}
ADD_OPS = {"+", "-"}
MUL_OPS = {"*", "/", "%"}


class Tok:
    __slots__ = ("kind", "value", "line")

    def __init__(self, kind: str, value: str, line: int):
        self.kind = kind
        self.value = value
        self.line = line

    def __repr__(self) -> str:  # pragma: no cover
        return f"Tok({self.kind},{self.value!r},{self.line})"


def _unescape(text: str) -> str:
    out: list[str] = []
    i = 0
    while i < len(text):
        ch = text[i]
        if ch != "\\":
            out.append(ch)
            i += 1
            continue
        i += 1
        esc = text[i] if i < len(text) else ""
        out.append({"n": "\n", "t": "\t", "0": "\0", '"': '"', "\\": "\\"}.get(esc, esc))
        i += 1
    return "".join(out)


def tokenize(source: str) -> list[Tok]:
    tokens: list[Tok] = []
    line = 1
    pos = 0
    while pos < len(source):
        m = TOKEN_RE.match(source, pos)
        if not m:
            raise HJError(f"C 语法错误：无法识别的字符 {source[pos]!r}", line)
        text = m.group(0)
        kind = m.lastgroup
        if kind == "str":
            tokens.append(Tok("str", _unescape(text[1:-1]), line))
        elif kind in ("int", "float", "ident", "punct"):
            tokens.append(Tok(kind, text, line))
        line += text.count("\n")
        pos = m.end()
    tokens.append(Tok("eof", "", line))
    return tokens


def read_map(source: str) -> dict[str, str]:
    m = MAP_RE.search(source)
    if not m:
        raise HJError("C 源码缺少 hj-map 映射块，无法还原汉字标识符")
    names: dict[str, str] = {}
    for raw in m.group("body").splitlines():
        parts = raw.split()
        if len(parts) == 2:
            names[parts[0]] = parts[1]
    if not names:
        raise HJError("hj-map 映射块为空")
    return names


class Parser:
    def __init__(self, tokens: list[Tok], names: dict[str, str]):
        self.toks = tokens
        self.n = names
        self.i = 0

    # ------------------------------------------------------------ 基础

    def peek(self, k: int = 0) -> Tok:
        return self.toks[min(self.i + k, len(self.toks) - 1)]

    def at(self, value: str) -> bool:
        tok = self.peek()
        return tok.kind in ("punct", "ident") and tok.value == value

    def eat(self, value: str) -> bool:
        if self.at(value):
            self.i += 1
            return True
        return False

    def expect(self, value: str) -> Tok:
        if not self.at(value):
            tok = self.peek()
            raise HJError(
                f"C 语法错误：期望 {value!r}，实际是 {tok.value!r}",
                tok.line,
            )
        self.i += 1
        return self.toks[self.i - 1]

    def expect_ident(self) -> Tok:
        tok = self.peek()
        if tok.kind != "ident":
            raise HJError(
                f"C 语法错误：期望标识符，实际是 {tok.value!r}", tok.line
            )
        self.i += 1
        return tok

    def ident(self) -> str:
        return self.expect_ident().value

    def hj_name(self, cname: str, line: int) -> str:
        if cname not in self.n:
            raise HJError(f"映射表缺少标识符 {cname!r}", line)
        return self.n[cname]

    # ------------------------------------------------------------ 顶层

    def program(self) -> A.Program:
        body = []
        while self.peek().kind != "eof":
            # 运行时辅助函数（static char *hj_read…）整体跳过，它们不是汉界源码
            if self.peek().kind == "ident" and self.peek().value == "static":
                self.skip_static()
                continue
            node = self.external()
            if node is not None:
                body.append(node)
        return A.Program(body=body)

    def skip_static(self):
        self.i += 1  # static
        depth = 0
        started = False
        while self.peek().kind != "eof":
            tok = self.peek()
            if tok.kind == "punct" and tok.value == "{":
                depth += 1
                started = True
            elif tok.kind == "punct" and tok.value == "}":
                depth -= 1
                if started and depth == 0:
                    self.i += 1
                    return
            elif tok.kind == "punct" and tok.value == ";" and not started:
                self.i += 1
                return
            self.i += 1

    def external(self):
        tok = self.peek()
        if tok.kind != "ident" or tok.value not in TYPE_WORDS:
            raise HJError(
                f"C 语法错误：顶层只能是函数（实际 {tok.value!r}）", tok.line
            )
        self.i += 1
        name_tok = self.expect_ident()
        self.expect("(")
        params: list[str] = []
        if not self.eat(")"):
            if self.at("void"):
                self.i += 1
                self.expect(")")
            else:
                while True:
                    if self.peek().kind in ("ident",) and self.peek().value in TYPE_WORDS:
                        self.i += 1
                    params.append(self.ident())
                    if not self.eat(","):
                        break
                self.expect(")")
        if self.eat(";"):
            return None  # 原型
        self.expect("{")
        body = self.block_body()
        fd = A.FuncDef(
            name=self.hj_name(name_tok.value, name_tok.line),
            params=[self.hj_name(p, name_tok.line) for p in params],
            body=body,
            line=name_tok.line,
        )
        # 入口的 `return 0;` 是生成器的收尾，不属于源码
        if fd.name == "主" and fd.body and isinstance(fd.body[-1], A.Return):
            last = fd.body[-1]
            if isinstance(last.value, A.Literal) and last.value.value == 0:
                fd.body.pop()
        return fd

    def block_body(self) -> list:
        stmts = []
        while not self.at("}"):
            if self.peek().kind == "eof":
                raise HJError("C 语法错误：函数体缺少右花括号", self.peek().line)
            stmt = self.stmt()
            if stmt is not None:  # 声明语句只用于校验映射，不进 AST
                stmts.append(stmt)
        self.expect("}")
        return stmts

    # ------------------------------------------------------------ 语句

    def stmt(self):
        tok = self.peek()
        if tok.kind == "ident" and tok.value in TYPE_WORDS:
            return self.declaration()
        if tok.kind == "ident":
            if tok.value == "if":
                return self.if_stmt()
            if tok.value == "while":
                return self.while_stmt()
            if tok.value == "return":
                self.i += 1
                if self.eat(";"):
                    return A.Return(value=None, line=tok.line)
                value = self.expr()
                self.expect(";")
                return A.Return(value=value, line=tok.line)
            if tok.value == "break":
                self.i += 1
                self.expect(";")
                return A.Break(line=tok.line)
            if tok.value == "continue":
                self.i += 1
                self.expect(";")
                return A.Continue(line=tok.line)
            if tok.value == "printf":
                return self.printf()
            if tok.value == "free":
                self.i += 1
                self.expect("(")
                arg_tok = self.expect_ident()
                name = self.hj_name(arg_tok.value, arg_tok.line)
                self.expect(")")
                self.expect(";")
                return A.ExprStmt(expr=A.Call(name="释放", args=[A.Name(id=name, line=tok.line)],
                                              line=tok.line), line=tok.line)
            if tok.value == "putchar":
                self.i += 1
                self.expect("(")
                arg = self.expr()
                self.expect(")")
                self.expect(";")
                return A.ExprStmt(expr=A.Call(name="写", args=[arg], line=tok.line), line=tok.line)
            return self.assign_or_call()
        if self.at("{"):
            self.i += 1
            return self.block_body()
        raise HJError(
            f"C 语法错误：不支持的语句 {tok.value!r}", tok.line
        )

    def declaration(self):
        self.i += 1  # 类型
        while True:
            if self.eat("*"):
                # 指针声明：int32_t *v = 0;（普通声明）或 = malloc((size) * 4);（数组）
                name_tok = self.expect_ident()
                name = self.hj_name(name_tok.value, name_tok.line)
                self.expect("=")
                if self.at("malloc"):
                    self.i += 1
                    self.expect("(")
                    if self.eat("("):
                        size = self.expr()
                        self.expect(")")
                    else:
                        size = self.expr()
                    self.expect("*")
                    self.expect_int(4)
                    self.expect(")")
                    self.expect(";")
                    return A.ArrayDecl(name=name, size=size, line=name_tok.line)
                self.expr()
                self.expect(";")
                return None
            name_tok = self.expect_ident()
            self.hj_name(name_tok.value, name_tok.line)  # 校验映射存在
            if self.eat("="):
                self.expr()
            if not self.eat(","):
                break
        self.expect(";")
        return None

    def if_stmt(self):
        tok = self.expect("if")
        self.expect("(")
        cond = self.expr()
        self.expect(")")
        then = self.branch()
        orelse = None
        if self.eat("else"):
            orelse = self.branch()
        return A.If(cond=cond, then=then, orelse=orelse, line=tok.line)

    def branch(self) -> list:
        if self.eat("{"):
            return self.block_body()
        stmt = self.stmt()
        return [stmt] if stmt is not None else []

    def while_stmt(self):
        tok = self.expect("while")
        self.expect("(")
        cond = self.expr()
        self.expect(")")
        body = self.branch()
        return A.While(cond=cond, body=body, line=tok.line)

    def printf(self):
        tok = self.expect("printf")
        self.expect("(")
        fmt_tok = self.peek()
        if fmt_tok.kind != "str":
            raise HJError(f"C 语法错误：printf 需要字符串字面量", tok.line)
        self.i += 1
        fmt = fmt_tok.value
        self.expect(",")
        arg = self.expr()
        self.expect(")")
        self.expect(";")
        if fmt == "%d\n":
            return A.Print(arg=arg, line=tok.line)
        if fmt == "%s\n":
            return A.Print(arg=arg, line=tok.line)
        if fmt == "%s":
            return A.Print(arg=arg, line=tok.line)
        raise HJError(f"子集外：printf 格式串 {fmt!r}（只支持 %d\\n、%s\\n 与 %s）", tok.line)

    def eat_int(self, value: int) -> bool:
        if self.peek().kind == "int" and int(self.peek().value) == value:
            self.i += 1
            return True
        return False

    def expect_int(self, value: int) -> Tok:
        if not self.eat_int(value):
            tok = self.peek()
            raise HJError(f"C 语法错误：期望整数 {value}，实际是 {tok.value!r}", tok.line)
        return self.toks[self.i - 1]

    def assign_or_call(self):
        tok = self.expect_ident()
        name = self.hj_name(tok.value, tok.line)
        if self.at("=") and self.peek(1).kind == "ident" and self.peek(1).value == "malloc":
            # v = malloc((size) * 4); → ArrayDecl
            self.i += 1  # '='
            self.i += 1  # 'malloc'
            self.expect("(")
            if self.eat("("):
                size = self.expr()
                self.expect(")")
            else:
                size = self.expr()
            self.expect("*")
            self.expect_int(4)
            self.expect(")")
            self.expect(";")
            return A.ArrayDecl(name=name, size=size, line=tok.line)
        if self.eat("("):
            args = self.args()
            self.expect(";")
            return A.ExprStmt(expr=A.Call(name=name, args=args, line=tok.line), line=tok.line)
        if self.eat("["):
            # name[idx] = val
            index = self.expr()
            self.expect("]")
            self.expect("=")
            value = self.expr()
            self.expect(";")
            return A.IndexAssign(name=name, index=index, value=value, line=tok.line)
        self.expect("=")
        value = self.expr()
        self.expect(";")
        return A.Assign(name=name, value=value, line=tok.line)

    def args(self) -> list:
        out = []
        if self.eat(")"):
            return out
        while True:
            out.append(self.expr())
            if not self.eat(","):
                break
        self.expect(")")
        return out

    # ------------------------------------------------------------ 表达式

    def expr(self):
        return self.equality()

    def equality(self):
        node = self.relational()
        while self.peek().value in ("==", "!=") and self.peek().kind == "punct":
            tok = self.peek()
            self.i += 1
            right = self.relational()
            node = A.Compare(op=CMP_OPS[tok.value], left=node, right=right, line=tok.line)
        return node

    def relational(self):
        node = self.bitor()
        while self.peek().value in ("<", ">", "<=", ">=") and self.peek().kind == "punct":
            tok = self.peek()
            self.i += 1
            right = self.bitor()
            node = A.Compare(op=CMP_OPS[tok.value], left=node, right=right, line=tok.line)
        return node

    def bitor(self):
        node = self.bitxor()
        while self.peek().kind == "punct" and self.peek().value == "|":
            self.i += 1
            right = self.bitxor()
            node = A.BinOp(op="|", left=node, right=right, line=self.peek().line)
        return node

    def bitxor(self):
        node = self.bitand()
        while self.peek().kind == "punct" and self.peek().value == "^":
            self.i += 1
            right = self.bitand()
            node = A.BinOp(op="^", left=node, right=right, line=self.peek().line)
        return node

    def bitand(self):
        node = self.shift()
        while self.peek().kind == "punct" and self.peek().value == "&":
            self.i += 1
            right = self.shift()
            node = A.BinOp(op="&", left=node, right=right, line=self.peek().line)
        return node

    def shift(self):
        node = self.additive()
        while self.peek().kind == "punct" and self.peek().value in ("<<", ">>"):
            tok = self.peek()
            self.i += 1
            right = self.additive()
            node = A.BinOp(op=tok.value, left=node, right=right, line=tok.line)
        return node

    def additive(self):
        node = self.term()
        while self.peek().kind == "punct" and self.peek().value in ADD_OPS:
            tok = self.peek()
            self.i += 1
            right = self.term()
            node = A.BinOp(op=tok.value, left=node, right=right, line=tok.line)
        return node

    def term(self):
        node = self.unary()
        while self.peek().kind == "punct" and self.peek().value in MUL_OPS:
            tok = self.peek()
            self.i += 1
            right = self.unary()
            node = A.BinOp(op=tok.value, left=node, right=right, line=tok.line)
        return node

    def unary(self):
        if self.eat("-"):
            return A.UnaryOp(op="-", operand=self.unary(), line=self.peek().line)
        if self.eat("~"):
            return A.UnaryOp(op="~", operand=self.unary(), line=self.peek().line)
        return self.primary()

    def primary(self):
        tok = self.peek()
        if tok.kind == "int":
            self.i += 1
            return A.Literal(value=int(tok.value), line=tok.line)
        if tok.kind == "float":
            self.i += 1
            text = tok.value
            if text and text[-1] in "fF":
                text = text[:-1]
            return A.Literal(value=float(text), line=tok.line)
        if tok.kind == "str":
            self.i += 1
            return A.Literal(value=tok.value, line=tok.line)
        if self.eat("("):
            # 类型转换（双括号形）：((int32_t)x) / ((float)x) —— 还原为 化整/化浮
            if (self.peek().value == "(" and self.peek(1).kind == "ident"
                    and self.peek(1).value in TYPE_WORDS):
                self.i += 1  # 内层 "("
                tname = self.peek().value
                self.i += 1  # 类型名
                self.expect(")")
                operand = self.expr()
                self.expect(")")
                if tname == "float":
                    return A.Call(name="化浮", args=[operand], line=tok.line)
                return A.Call(name="化整", args=[operand], line=tok.line)
            node = self.expr()
            self.expect(")")
            return node
        if tok.kind == "ident":
            self.i += 1
            if tok.value == "getchar":
                self.expect("(")
                self.expect(")")
                return A.Call(name="读", args=[], line=tok.line)
            for cfn, hjfn in (("hj_read", "串读"), ("hj_concat", "接"), ("hj_byte", "取字")):
                if tok.value == cfn:
                    self.expect("(")
                    args = self.args()
                    return A.Call(name=hjfn, args=args, line=tok.line)
            name = self.hj_name(tok.value, tok.line)
            if self.eat("("):
                return A.Call(name=name, args=self.args(), line=tok.line)
            if self.eat("["):
                index = self.expr()
                self.expect("]")
                return A.Index(value=A.Name(id=name, line=tok.line), index=index, line=tok.line)
            return A.Name(id=name, line=tok.line)
        if self.eat("("):
            node = self.expr()
            self.expect(")")
            return node
        raise HJError(
            f"C 语法错误：这里应该是表达式，实际是 {tok.value!r}", tok.line
        )


def parse_c(source: str) -> A.Program:
    names = read_map(source)
    return Parser(tokenize(source), names).program()
