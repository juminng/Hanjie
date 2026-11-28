"""位运算与字节/半字访问（P0 补全）的验收。"""
import io
import unittest

import support  # noqa: F401

from hj import isa
from hj.assembler import assemble
from hj.disassembler import disassemble
from hj.errors import HJVMError
from hj.vm import VM


def run(asm: str) -> str:
    a = assemble(asm, source="<t>")
    buf = io.StringIO()
    VM(a).run(buf)
    return buf.getvalue().strip()


class TestBitwise(unittest.TestCase):
    def test_and_or_xor(self):
        self.assertEqual(run("载 甲,#12\n载 乙,#10\n位与 丙,甲,乙\n印 丙\n停\n"), "8")
        self.assertEqual(run("载 甲,#12\n载 乙,#10\n位或 丙,甲,乙\n印 丙\n停\n"), "14")
        self.assertEqual(run("载 甲,#12\n载 乙,#10\n位异 丙,甲,乙\n印 丙\n停\n"), "6")

    def test_not(self):
        self.assertEqual(run("载 甲,#12\n位反 乙,甲\n印 乙\n停\n"), "-13")

    def test_shifts(self):
        self.assertEqual(run("载 甲,#12\n载 乙,#10\n左移 丙,甲,乙\n印 丙\n停\n"), "12288")
        self.assertEqual(run("载 甲,#12\n载 乙,#10\n右移 丙,甲,乙\n印 丙\n停\n"), "0")
        # 算术右移：负数符号扩展
        self.assertEqual(run("载 甲,#4294967284\n载 乙,#1\n右移 丙,甲,乙\n印 丙\n停\n"), "-6")

    def test_roundtrip(self):
        text = "载 甲,#12\n载 乙,#10\n位与 丙,甲,乙\n位反 己,甲\n左移 庚,甲,乙\n右移 辛,甲,乙\n印 丙\n停\n"
        a = assemble(text, source="<t>")
        b = assemble(disassemble(a), source="<t>")
        self.assertEqual(a.words, b.words)


class TestByteHalf(unittest.TestCase):
    def test_byte_roundtrip(self):
        out = run("载 甲,#1000\n载 乙,#258\n存字 [甲+0],乙\n载字 丙,[甲+0]\n印 丙\n停\n")
        self.assertEqual(out, "2")  # 258 & 0xFF

    def test_half_roundtrip(self):
        out = run("载 甲,#1000\n载 乙,#258\n存半 [甲+2],乙\n载半 丙,[甲+2]\n印 丙\n停\n")
        self.assertEqual(out, "258")

    def test_wide_offset(self):
        out = run("载 甲,#100\n存半 [甲+600],甲\n载半 乙,[甲+600]\n印 乙\n停\n")
        self.assertEqual(out, "100")

    def test_bounds_error(self):
        with self.assertRaises(HJVMError):
            run("载 甲,#65500\n载字 乙,[甲+40]\n")

    def test_roundtrip(self):
        text = "载 甲,#1000\n载 乙,#258\n存字 [甲+0],乙\n存半 [甲+2],乙\n载字 丙,[甲+0]\n载半 丁,[甲+2]\n印 丙\n停\n"
        a = assemble(text, source="<t>")
        b = assemble(disassemble(a), source="<t>")
        self.assertEqual(a.words, b.words)


class TestOpcodes(unittest.TestCase):
    def test_opcodes_registered(self):
        for m, want in (("位与", 0x23), ("位或", 0x24), ("位异", 0x25), ("位反", 0x26),
                        ("左移", 0x27), ("右移", 0x28), ("载字", 0x29), ("存字", 0x2A),
                        ("载半", 0x2B), ("存半", 0x2C)):
            self.assertEqual(isa.OPS[m][0], want, m)


if __name__ == "__main__":
    unittest.main()
