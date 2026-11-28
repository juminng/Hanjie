"""64 位整数（寄存器对）与 I/O（读/写）的验收。"""
import io
import unittest

import support  # noqa: F401

from hj import isa
from hj.assembler import assemble
from hj.errors import HJVMError
from hj.vm import VM


def run(asm: str, instream=None) -> str:
    a = assemble(asm, source="<t>")
    buf = io.StringIO()
    VM(a, instream=instream).run(buf)
    return buf.getvalue().strip()


class TestLong(unittest.TestCase):
    def test_add_wraps_32(self):
        # 0xFFFFFFFF + 1 = 0x1_00000000 → 低半 0、高半 1
        out = run("载 甲, #4294967295\n载 丙, #1\n加长 戊, 甲, 丙\n印 戊\n印 己\n停\n")
        self.assertEqual(out.split(), ["0", "1"])  # 戊=低半 0, 己=高半 1

    def test_mul(self):
        # 0x10000 * 0x10000 = 0x1_0000_0000 → 低半 0、高半 1
        out = run("载 甲, #65536\n载 丙, #65536\n乘长 戊, 甲, 丙\n印 戊\n印 己\n停\n")
        self.assertEqual(out.split(), ["0", "1"])

    def test_sub(self):
        out = run("载 丙, #1\n减长 戊, 甲, 丙\n印 戊\n印 己\n停\n")
        self.assertEqual(out.split(), ["-1", "-1"])  # 0-1 → 全 1（64 位回绕）

    def test_compare(self):
        out = run(
            "载 甲, #4294967295\n载 丙, #1\n加长 戊, 甲, 丙\n"
            "比长 戊, 甲\n大 是\n载 庚, #0\n跳 完\n是:\n载 庚, #1\n完:\n印 庚\n停\n"
        )
        self.assertEqual(out, "1")  # 2^32 > 0（有符号）

    def test_odd_reg_rejected(self):
        with self.assertRaises(HJVMError):
            run("载 甲, #1\n加长 乙, 甲, 丙\n")


class TestIO(unittest.TestCase):
    def test_read_then_write(self):
        src = "读 甲\n写 甲\n读 甲\n写 甲\n停\n"
        out = run(src, instream=io.BytesIO(b"Hi"))
        self.assertEqual(out, "Hi")

    def test_read_eof_gives_minus_one(self):
        out = run("读 甲\n印 甲\n停\n")
        self.assertEqual(out, "-1")

    def test_write_low_byte(self):
        out = run("载 甲, #258\n写 甲\n停\n")
        self.assertEqual(out, "\x02")

    def test_opcodes(self):
        for m, want in (("加长", 0x42), ("减长", 0x43), ("乘长", 0x44), ("比长", 0x45),
                        ("读", 0x50), ("写", 0x51)):
            self.assertEqual(isa.OPS[m][0], want, m)


if __name__ == "__main__":
    unittest.main()
