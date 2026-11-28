"""自举第四步（v1.63）：汉界写的词法器（ASCII 文本 → token 流）。

token 流约定（与 examples/boot-lex.hj 一致）：
  1 lo hi      数字（16 位小端）
  2 len bytes  标识符
  3 ch         单字符符号
  0            EOF
"""
import unittest
from pathlib import Path

import support  # noqa: F401

from hj import api

ROOT = Path(__file__).resolve().parent.parent
LEX = (ROOT / "examples" / "boot-lex.hj").read_text(encoding="utf-8")

SYMBOLS = "+-*/()=;[]\n"


def lex(src: str) -> bytes:
    data = bytes([len(src)]) + src.encode("ascii")
    return api.run_text(LEX, input_bytes=data).encode("latin-1")


def reference(src: str) -> bytes:
    """与参考实现同规格的 Python 词法器。"""
    out = bytearray()
    i = 0
    n = len(src)
    while i < n:
        ch = src[i]
        if ch == " ":
            i += 1
            continue
        if ch.isdigit():
            value = 0
            while i < n and src[i].isdigit():
                value = value * 10 + int(src[i])
                i += 1
            out += bytes([1, value & 0xFF, (value >> 8) & 0xFF])
            continue
        if ch.isalpha():
            start = i
            while i < n and src[i].isalpha():
                i += 1
            out += bytes([2, i - start]) + src[start:i].encode("ascii")
            continue
        if ch in SYMBOLS:
            out += bytes([3, ord(ch)])
            i += 1
            continue
        raise AssertionError(f"参考实现不认识的字符 {ch!r}")
    out.append(0)
    return bytes(out)


CASES = [
    "",
    "12",
    "12 + 34",
    "abc = 7;",
    "if x12 + y",
    "A + B = (C * 3);",
    "x\n y",
]


class TestBootstrapLexer(unittest.TestCase):
    def test_matches_reference(self):
        for src in CASES:
            with self.subTest(src=src):
                self.assertEqual(lex(src), reference(src), f"源码 {src!r} 的 token 流不一致")

    def test_number_value(self):
        self.assertEqual(lex("123"), bytes([1, 123, 0, 0]))

    def test_big_number_low16(self):
        # 300 超出 1 字节：低位 44、高位 1
        self.assertEqual(lex("300"), bytes([1, 300 & 0xFF, 300 >> 8, 0]))

    def test_identifier_returns_bytes(self):
        self.assertEqual(lex("abc"), bytes([2, 3]) + b"abc" + b"\x00")

    def test_empty_is_just_eof(self):
        self.assertEqual(lex(""), b"\x00")


if __name__ == "__main__":
    unittest.main()
