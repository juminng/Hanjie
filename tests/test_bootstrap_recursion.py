"""自举第十步（v1.69）：递归函数——斐波那契，全链自举闭环。

链：boot-lex2 → boot-parse2 → boot-codegen2 → boot-asm2 → HVM。
语法：`def F(a) { ... }`、`ret 式`、`F(x)`。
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


FIB = """def F(a) { if a < 2 { ret 1 } ret F(a - 1) + F(a - 2) } F(10)"""

CASES = [
    ("7", "7"),
    ("def D(a) { a + a } D(21)", "42"),
    ("def D(a) { a = a + 1 } D(41)", "42"),
    ("def G(a) { ret a * 3 } G(7)", "21"),
    ("def D(a) { a * 2 } D(3) + 1", "7"),
    ("def C() { 5 } C()", "5"),
    ("def F(a) { if a < 2 { ret 1 } ret a } F(5)", "5"),
    (FIB, "89"),
]


class TestBootstrapRecursion(unittest.TestCase):
    def test_chain(self):
        for src, want in CASES:
            with self.subTest(src=src[:40]):
                self.assertEqual(run_src(src), want, f"{src!r} 全链结果不对")

    def test_fibonacci_values(self):
        for n, want in [(0, "1"), (1, "1"), (2, "2"), (3, "3"), (5, "8"), (8, "34")]:
            src = f"def F(a) {{ if a < 2 {{ ret 1 }} ret F(a - 1) + F(a - 2) }} F({n})"
            with self.subTest(n=n):
                self.assertEqual(run_src(src), want, f"fib({n}) 不对")

    def test_ast_has_ret(self):
        tree = ast("def G(a) { ret a }")
        ops = {tree[i] for i in range(1, len(tree), 3)}
        self.assertIn(92, ops)


if __name__ == "__main__":
    unittest.main()
