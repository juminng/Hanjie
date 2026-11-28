"""自举第七步（v1.66）：扩子集——多位数、变量、赋值。

链：源文本 →(boot-lex)→ token 流 →(boot-parse2)→ AST →(boot-codegen2)→ 记录
    →(boot-asm2)→ 32 位字 → HVM 执行。
"""
import io
import unittest
from pathlib import Path

import support  # noqa: F401

from hj import api
from hj.vm import VM

ROOT = Path(__file__).resolve().parent.parent
LEX = (ROOT / "examples" / "boot-lex.hj").read_text(encoding="utf-8")
PARSE2 = (ROOT / "examples" / "boot-parse2.hj").read_text(encoding="utf-8")
CODEGEN2 = (ROOT / "examples" / "boot-codegen2.hj").read_text(encoding="utf-8")
ASM2 = (ROOT / "examples" / "boot-asm2.hj").read_text(encoding="utf-8")


def lex(src: str) -> bytes:
    return api.run_text(LEX, input_bytes=bytes([len(src)]) + src.encode("ascii")).encode("latin-1")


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
    ("12+34", "46"),               # 多位数
    ("100*3", "300"),
    ("a = 3; b = a + 4", "7"),     # 变量 + 赋值
    ("a = 2; b = a * 3; c = b + 1", "7"),
    ("d = 45; d + 2", "47"),
]


class TestBootstrapExtended(unittest.TestCase):
    def test_chain(self):
        for src, want in CASES:
            with self.subTest(src=src):
                self.assertEqual(run_src(src), want, f"{src!r} 全链结果不对")

    def test_multidigit_tokens(self):
        # 词法器把 123 编成 1 lo hi
        self.assertEqual(lex("123"), bytes([1, 123, 0, 0]))

    def test_variable_slot(self):
        # a = 3 的 AST 根是链节点(60)，其 lhs 指向赋值节点(20)，槽 = 0
        tree = ast("a = 3")
        nodes = {}
        for i in range(1, len(tree), 3):
            nodes[i // 3 + 1] = (tree[i], tree[i + 1], tree[i + 2])
        root = nodes[tree[0]]
        self.assertEqual(root[0], 60)
        stmt = nodes[root[1]]
        self.assertEqual(stmt[0], 20)
        self.assertEqual(stmt[1], 0)


if __name__ == "__main__":
    unittest.main()
