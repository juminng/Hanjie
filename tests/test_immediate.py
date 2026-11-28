"""立即数算术指令（加即/减即/乘即）与字节码 v2 的回归验收。"""
import io
import unittest

import support  # noqa: F401

from hj import isa
from hj.assembler import assemble
from hj.disassembler import disassemble
from hj.vm import VM


def run(asm: str) -> str:
    a = assemble(asm, source="<t>")
    buf = io.StringIO()
    VM(a).run(buf)
    return buf.getvalue().strip()


class TestImmediateArith(unittest.TestCase):
    def test_basic_add_sub_mul(self):
        self.assertEqual(run("载 甲,#10\n加即 甲,甲,#1\n印 甲\n停\n"), "11")
        self.assertEqual(run("载 甲,#10\n减即 甲,甲,#5\n印 甲\n停\n"), "5")
        self.assertEqual(run("载 甲,#6\n乘即 甲,甲,#2\n印 甲\n停\n"), "12")

    def test_negative_imm(self):
        self.assertEqual(run("载 甲,#10\n加即 甲,甲,#-3\n印 甲\n停\n"), "7")

    def test_wide_form(self):
        a = assemble("载 甲,#1\n加即 甲,甲,#1000\n印 甲\n停\n", source="<t>")
        self.assertEqual(len(a.words), 5)  # 载 1 + 加即宽 2 + 印 1 + 停 1
        self.assertTrue(isa.decode(a.words, 1).wide)
        self.assertEqual(run("载 甲,#1\n加即 甲,甲,#1000\n印 甲\n停\n"), "1001")

    def test_roundtrip(self):
        text = "载 甲,#10\n加即 甲,甲,#-3\n减即 甲,甲,#5\n乘即 甲,甲,#2\n印 甲\n停\n"
        a = assemble(text, source="<t>")
        b = assemble(disassemble(a), source="<t>")
        self.assertEqual(a.words, b.words)

    def test_boundary_9bit(self):
        # -256 与 255 都在单字范围内
        self.assertEqual(run("载 甲,#0\n加即 甲,甲,#-256\n印 甲\n停\n"), "-256")
        self.assertEqual(run("载 甲,#0\n加即 甲,甲,#255\n印 甲\n停\n"), "255")

    def test_out_of_range_is_wide(self):
        a = assemble("载 甲,#0\n加即 甲,甲,#256\n印 甲\n停\n", source="<t>")
        self.assertTrue(isa.decode(a.words, 1).wide)


if __name__ == "__main__":
    unittest.main()
