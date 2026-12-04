"""汉界词法分析：缩进敏感的记号流。

两条规则，其它全是推论：

1. **汉字词优先**：从任一字母/汉字/下划线开始，先吃掉最长的"字母/汉字/数字/下划线"串，
   整串恰好是登记词（关键字或运算符）才成词，否则是名字。因此 `加一` 是名字，`加` 是运算符。
2. **汉字运算符必须分隔**：`1 加 2` 合法，`1加2` 会被读成 `1` 和名字 `加2`，报语法错误。
   这与 Python 的 `and`/`or` 同一条规则——词形运算符不是标点，不能贴着操作数。

汉字运算符与关键字**不在这里硬编码**：它们来自词典层（data/lexicon/base.hjlex
+ patches/*.hjlexp）。义项的唯一性由 `lexicon.Lexicon.table()` 在建词表时裁决——
同形同槽位出现两个候选即报歧义。
"""

from __future__ import annotations

from dataclasses import dataclass

from . import lexicon
from .errors import HJError

_ASCII2 = ("==", "!=", ">=", "<=", "<<", ">>")
_SINGLE = set("()[]:,=+-*/%<>&|^~")

# 数学符号 → 内部 ASCII 记号（归一化：严谨数学符号优先，Python/C 记号仅存档用）
# 依据 spec/math-commands.md：命令词 = 最简符号 = 等价别名，编译期归一化
_MATH_SYMBOLS = {
    "×": "*",    # 乘
    "÷": "/",    # 除
    "≤": "<=",   # 小等
    "≥": ">=",   # 大等
    "≠": "!=",   # 不等
    "∧": "&",    # 位与
    "∨": "|",    # 位或
    "¬": "~",    # 位反
    "≪": "<<",   # 左移
    "≫": ">>",   # 右移
    "⊕": "⊕",    # 异或（^ 已归幂；parser 认 ⊕）
}


@dataclass
class Token:
    kind: str  # NAME INT STR OP KW NEWLINE INDENT DEDENT EOF
    value: object
    line: int
    col: int

    def __repr__(self) -> str:  # pragma: no cover - 调试用
        return f"Token({self.kind}, {self.value!r}, {self.line}:{self.col})"


def keyword_table() -> frozenset[str]:
    """源语句头关键字（S 类 / src.stmt）。"""
    return frozenset(lexicon.default().table("src.stmt"))


def operator_table() -> dict[str, str]:
    """源运算符：字形 → 符号（Q 类 / src.op）。"""
    table = lexicon.default().table("src.op")
    return {form: e.code for form, e in table.items()}


class Lexer:
    def __init__(self, source: str):
        # Windows 记事本/部分编辑器会写 UTF-8 BOM；不剥掉就会在 1:1 报「无法识别的字符」
        if source.startswith("\ufeff"):
            source = source[1:]
        self.source = source
        self.tokens: list[Token] = []
        self.keywords = keyword_table()
        self.op_symbols = operator_table()

    def run(self) -> list[Token]:
        indents = [0]
        lines = self.source.splitlines()
        for lineno, raw in enumerate(lines, 1):
            line = raw.rstrip()
            if not line.strip() or line.lstrip().startswith("#"):
                continue
            body = line.lstrip(" ")
            indent = len(line) - len(body)
            if body.startswith("\t"):
                raise HJError("缩进不能使用制表符", lineno)

            if indent > indents[-1]:
                indents.append(indent)
                self.tokens.append(Token("INDENT", indent, lineno, 1))
            elif indent < indents[-1]:
                while indents and indent < indents[-1]:
                    indents.pop()
                    self.tokens.append(Token("DEDENT", indent, lineno, 1))
                if indent != indents[-1]:
                    raise HJError(
                        f"缩进不一致：{indent} 个空格对不上任何外层块", lineno
                    )

            self._scan_line(body, lineno)
            self.tokens.append(Token("NEWLINE", None, lineno, len(body) + 1))

        while len(indents) > 1:
            indents.pop()
            self.tokens.append(Token("DEDENT", 0, len(lines) + 1, 1))
        self.tokens.append(Token("EOF", None, len(lines) + 1, 1))
        return self.tokens

    # ------------------------------------------------------------ 行内扫描

    def _scan_line(self, s: str, lineno: int) -> None:
        i = 0
        n = len(s)
        while i < n:
            ch = s[i]
            if ch in " ":
                i += 1
                continue
            if ch == "#":
                return

            if ch == '"':
                i = self._scan_string(s, i, lineno)
                continue
            if ch.isdigit() or (ch == "." and i + 1 < n and s[i + 1].isdigit()):
                start = i
                seen_dot = False
                while i < n and (s[i].isdigit() or (s[i] == "." and not seen_dot)):
                    if s[i] == ".":
                        seen_dot = True
                    i += 1
                # 科学计数法尾（1e9 / 1.5e-3）
                if seen_dot or i < n and s[i] in "eE":
                    if i < n and s[i] in "eE":
                        j = i + 1
                        if j < n and s[j] in "+-":
                            j += 1
                        if j < n and s[j].isdigit():
                            k = j
                            while k < n and s[k].isdigit():
                                k += 1
                            i = k
                text = s[start:i]
                if seen_dot or "e" in text.lower():
                    try:
                        value = float(text)
                    except ValueError:
                        raise HJError(f"浮点字面量格式错误: {text}", lineno, start + 1)
                    self.tokens.append(Token("FLOAT", value, lineno, start + 1))
                else:
                    self.tokens.append(Token("INT", int(text, 0), lineno, start + 1))
                continue
            if ch.isalpha() or ch == "_":
                # 规则 1：先取最长连续串，再查词典。整串成词，否则当名字。
                start = i
                while i < n and (s[i].isalnum() or s[i] == "_"):
                    i += 1
                word = s[start:i]
                if word in self.keywords:
                    self.tokens.append(Token("KW", word, lineno, start + 1))
                elif word in self.op_symbols:
                    self.tokens.append(
                        Token("OP", self.op_symbols[word], lineno, start + 1)
                    )
                else:
                    self.tokens.append(Token("NAME", word, lineno, start + 1))
                continue

            two = s[i : i + 2]
            if two in _ASCII2:
                self.tokens.append(Token("OP", two, lineno, i + 1))
                i += 2
                continue

            if ch in _MATH_SYMBOLS:
                self.tokens.append(Token("OP", _MATH_SYMBOLS[ch], lineno, i + 1))
                i += 1
                continue

            if ch in _SINGLE:
                self.tokens.append(Token("OP", ch, lineno, i + 1))
                i += 1
                continue
            raise HJError(f"无法识别的字符: {ch!r}", lineno, i + 1)

    def _scan_string(self, s: str, i: int, lineno: int) -> int:
        start = i
        i += 1
        out: list[str] = []
        escapes = {"n": "\n", "t": "\t", "r": "\r", '"': '"', "\\": "\\"}
        while i < len(s):
            ch = s[i]
            if ch == "\\":
                i += 1
                if i >= len(s):
                    raise HJError("字符串未闭合", lineno, start + 1)
                esc = s[i]
                out.append(escapes.get(esc, "\\" + esc))
                i += 1
                continue
            if ch == '"':
                self.tokens.append(Token("STR", "".join(out), lineno, start + 1))
                return i + 1
            out.append(ch)
            i += 1
        raise HJError("字符串未闭合", lineno, start + 1)


def tokenize(source: str) -> list[Token]:
    return Lexer(source).run()
