"""字符串字面量的转义与还原。

`.str` 每行一个字符串，所以内嵌换行必须转义；汇编器写入、反汇编器读出
都走这里，保证 .hvm 文本 → .str → 文本 的往返稳定。
"""

from __future__ import annotations

_ESCAPES = {"\\": "\\\\", "\n": "\\n", "\r": "\\r", "\t": "\\t", '"': '\\"'}
_UNESCAPES = {"\\": "\\", "n": "\n", "r": "\r", "t": "\t", '"': '"'}


def quote(text: str) -> str:
    """把字符串写成带引号的规范字面量。"""
    out = ['"']
    for ch in text:
        out.append(_ESCAPES.get(ch, ch))
    out.append('"')
    return "".join(out)


def unquote(token: str) -> str:
    """解析带引号的字面量；token 必须首尾都是双引号。"""
    if len(token) < 2 or token[0] != '"' or token[-1] != '"':
        raise ValueError(f"不是合法的字符串字面量: {token!r}")
    body = token[1:-1]
    out = []
    i = 0
    while i < len(body):
        ch = body[i]
        if ch != "\\":
            out.append(ch)
            i += 1
            continue
        i += 1
        if i >= len(body):
            raise ValueError("字符串以孤立的反斜杠结尾")
        esc = body[i]
        if esc not in _UNESCAPES:
            # 未知转义按原样保留，避免把路径里的 \d 这类吃掉
            out.append("\\" + esc)
        else:
            out.append(_UNESCAPES[esc])
        i += 1
    return "".join(out)
