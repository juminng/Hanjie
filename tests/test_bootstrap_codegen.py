"""自举第六步（v1.65）：AST → 汇编记录 → boot-asm → HVM，全链闭环。

链：boot-parse（token → AST）→ boot-codegen（AST → 记录）→
    boot-asm（记录 → 32 位字）→ HVM 执行 → 结果。
"""
import io
import unittest
from pathlib import Path

import support  # noqa: F401

from hj import api
from hj.vm import VM

ROOT = Path(__file__).resolve().parent.parent
PARSE = (ROOT / "examples" / "boot-parse.hj").read_text(encoding="utf-8")
CODEGEN = (ROOT / "examples" / "boot-codegen.hj").read_text(encoding="utf-8")
ASM = (ROOT / "examples" / "boot-asm.hj").read_text(encoding="utf-8")


def tokens_of(expr: str) -> bytes:
    toks = [c for c in expr if c != " "]
    return bytes([len(toks)]) + bytes(ord(c) for c in toks)


def ast_of(expr: str) -> bytes:
    return api.run_text(PARSE, input_bytes=tokens_of(expr)).encode("latin-1")


def records_of(ast: bytes) -> bytes:
    return api.run_text(CODEGEN, input_bytes=ast).encode("latin-1")


def words_of(records: bytes) -> list[int]:
    raw = api.run_text(ASM, input_bytes=records).encode("latin-1")
    return [int.from_bytes(raw[i:i + 4], "little") for i in range(0, len(raw), 4)]


def run_ast(ast: bytes) -> str:
    words = words_of(records_of(ast))
    image = api.Assembly(words=words, pool=[], labels={}, entry=None)
    buf = io.StringIO()
    VM(image).run(buf)
    return buf.getvalue().strip()


CASES = [("1", "1"), ("1+2", "3"), ("1+2*3", "7"), ("(1+2)*3", "9"),
         ("2*(3+4)-5", "9"), ("9-2-3", "4")]


class TestBootstrapCodegen(unittest.TestCase):
    def test_codesimple_literal(self):
        # 字面量 5 → 载 甲,#5 ; 印 甲 ; 停
        rec = records_of(ast_of("5"))
        self.assertEqual(rec[0], 3)                      # 指令条数
        self.assertEqual(rec[1:7], bytes([49, 48, 48, 48, 48 + 5, 10]))
        self.assertEqual(rec[7:13], bytes([57, 48, 48, 48, 48, 10]))
        self.assertEqual(rec[13:19], bytes([48, 48, 48, 48, 48, 10]))

    def test_chain_evaluates(self):
        for expr, want in CASES:
            with self.subTest(expr=expr):
                self.assertEqual(run_ast(ast_of(expr)), want,
                                 f"{expr} 经 解析→代码生成→汇编→VM 后结果不对")

    def test_words_are_valid_hvm(self):
        words = words_of(records_of(ast_of("1+2*3")))
        # 每条指令都要能过 hj 的译码器（非法操作码/字段会抛异常）
        from hj import isa
        for i, w in enumerate(words):
            isa.decode(words, i)


if __name__ == "__main__":
    unittest.main()
