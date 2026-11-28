"""自举第八步（v1.67）：条件与循环语句（if/while），全链自举闭环。

链：boot-lex2 → boot-parse2 → boot-codegen2 → boot-asm2 → HVM。
"""
import io
import unittest
from pathlib import Path

import support  # noqa: F401

from hj import api
from hj.vm import VM

ROOT = Path(__file__).resolve().parent.parent
LEX2 = (ROOT / "examples" / "boot-lex2.hj").read_text(encoding="utf-8")
PARSE2 = (ROOT / "examples" / "boot-parse2.hj").read_text(encoding="utf-8")
CODEGEN2 = (ROOT / "examples" / "boot-codegen2.hj").read_text(encoding="utf-8")
ASM2 = (ROOT / "examples" / "boot-asm2.hj").read_text(encoding="utf-8")


def lex(src: str) -> bytes:
    return api.run_text(LEX2, input_bytes=bytes([len(src)]) + src.encode("ascii")).encode("latin-1")


def ast(src: str) -> bytes:
    stream = lex(src)
    return api.run_text(PARSE2, input_bytes=bytes([len(stream)]) + stream).encode("latin-1")


def records(src: str) -> bytes:
    return api.run_text(CODEGEN2, input_bytes=ast(src)).encode("latin-1")


def run_src(src: str) -> str:
    body = records(src)[1:]
    raw = api.run_text(ASM2, input_bytes=bytes([len(body) & 255, len(body) >> 8]) + body).encode("latin-1")
    words = [int.from_bytes(raw[i:i + 4], "little") for i in range(0, len(raw), 4)]
    image = api.Assembly(words=words, pool=[], labels={}, entry=None)
    buf = io.StringIO()
    VM(image).run(buf)
    return buf.getvalue().strip()


CASES = [
    ("7", "7"),
    ("12+34", "46"),
    ("a = 3; b = a + 4", "7"),
    ("a = 3; if a > 2 { a = 7 }", "7"),            # 条件成立
    ("a = 1; if a > 2 { a = 7 }", "1"),            # 条件不成立
    ("a = 5; while a > 3 { a = a - 1 }", "3"),     # 循环
    ("a = 0; while a < 4 { a = a + 2 }", "4"),     # 循环
    ("a = 1; if a > 0 { a = a * 5 }", "5"),
]


class TestBootstrapControl(unittest.TestCase):
    def test_chain(self):
        for src, want in CASES:
            with self.subTest(src=src):
                self.assertEqual(run_src(src), want, f"{src!r} 全链结果不对")

    def test_ast_has_block(self):
        tree = ast("a = 1; if a > 2 { a = 7 }")
        nodes = {i // 3 + 1: (tree[i], tree[i + 1], tree[i + 2])
                 for i in range(1, len(tree), 3)}
        ops = {op for op, _, _ in nodes.values()}
        self.assertIn(40, ops)       # 若节点
        self.assertIn(60, ops)       # 链节点
        self.assertIn(52, ops)       # 比较节点（'>' → 大）


if __name__ == "__main__":
    unittest.main()
