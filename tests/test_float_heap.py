"""浮点与堆指令的验收（P1：载浮/加减乘除浮/比浮/化整/化浮/分配/释放）。"""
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


class TestFloat(unittest.TestCase):
    def test_arith(self):
        # 1.5 + 2.0 = 3.5 → 化整 = 3
        out = run('载浮 甲, #1.5\n载浮 乙, #2.0\n加浮 丙, 甲, 乙\n化整 丁, 丙\n印 丁\n停\n')
        self.assertEqual(out, "3")
        out = run('载浮 甲, #6.0\n载浮 乙, #4.0\n除浮 丙, 甲, 乙\n化整 丁, 丙\n印 丁\n停\n')
        self.assertEqual(out, "1")  # 1.5 向零截断
        out = run('载浮 甲, #1.5\n载浮 乙, #2.0\n减浮 丙, 甲, 乙\n化整 丁, 丙\n印 丁\n停\n')
        self.assertEqual(out, "0")  # -0.5 → 0
        out = run('载浮 甲, #1.5\n载浮 乙, #2.0\n乘浮 丙, 甲, 乙\n化整 丁, 丙\n印 丁\n停\n')
        self.assertEqual(out, "3")

    def test_compare(self):
        # 1.5 < 2.0 → 小 分支
        out = run(
            "载浮 甲, #1.5\n载浮 乙, #2.0\n比浮 甲, 乙\n小 小_了\n载 丙, #0\n跳 完\n"
            "小_了:\n载 丙, #1\n完:\n印 丙\n停\n"
        )
        self.assertEqual(out, "1")

    def test_int_float_roundtrip(self):
        out = run("载 甲, #7\n化浮 乙, 甲\n化整 丙, 乙\n印 丙\n停\n")
        self.assertEqual(out, "7")
        out = run("载 甲, #4294967291\n化浮 乙, 甲\n化整 丙, 乙\n印 丙\n停\n")
        self.assertEqual(out, "-5")  # -5 往返

    def test_float_divided_by_zero_is_inf(self):
        out = run("载浮 甲, #1.0\n载浮 乙, #0.0\n除浮 丙, 甲, 乙\n比浮 丙, 乙\n大 是\n载 丁, #0\n跳 完\n是:\n载 丁, #1\n完:\n印 丁\n停\n")
        self.assertEqual(out, "1")  # +inf > 0

    def test_nan_compare_all_false(self):
        # 0.0/0.0 = NaN → 比浮 三者全 False → 不等 成立
        out = run(
            "载浮 甲, #0.0\n载浮 乙, #0.0\n除浮 丙, 甲, 乙\n比浮 丙, 乙\n等 是\n载 丁, #0\n跳 完\n"
            "是:\n载 丁, #1\n完:\n印 丁\n停\n"
        )
        self.assertEqual(out, "0")

    def test_roundtrip(self):
        text = "载浮 甲, #1.5\n载浮 乙, #2.0\n加浮 丙, 甲, 乙\n比浮 丙, 乙\n化整 丁, 丙\n化浮 戊, 丁\n印 丁\n停\n"
        a = assemble(text, source="<t>")
        b = assemble(disassemble(a), source="<t>")
        self.assertEqual(a.words, b.words)


class TestHeap(unittest.TestCase):
    def test_alloc_and_store(self):
        # 分配 16 字节 → 存字/载字 往返
        out = run(
            "载 乙, #16\n分配 甲, 乙\n载 乙, #258\n存字 [甲+0], 乙\n载字 丙, [甲+0]\n印 丙\n停\n"
        )
        self.assertEqual(out, "2")

    def test_alloc_exhaustion(self):
        with self.assertRaises(HJVMError):
            run("载 乙, #65537\n分配 甲, 乙\n")

    def test_release_invalid_addr(self):
        with self.assertRaises(HJVMError):
            run("载 甲, #65536\n释放 甲\n")

    def test_opcodes(self):
        for m, want in (("载浮", 0x30), ("加浮", 0x31), ("减浮", 0x32), ("乘浮", 0x33),
                        ("除浮", 0x34), ("比浮", 0x35), ("化整", 0x36), ("化浮", 0x37),
                        ("分配", 0x40), ("释放", 0x41)):
            self.assertEqual(isa.OPS[m][0], want, m)


if __name__ == "__main__":
    unittest.main()
