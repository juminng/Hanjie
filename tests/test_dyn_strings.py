"""动态字符串（v1.52：串读 / 运行时 接 / 印址）的验收。"""
import unittest

import support  # noqa: F401

from hj import api
from hj import isa
from hj.errors import HJError


class TestDynamicStrings(unittest.TestCase):
    def test_read_then_print(self):
        out = api.run_text("定义 主():\n    甲 = 串读(2)\n    印(甲)\n", input_bytes=b"Hi")
        self.assertEqual(out.strip(), "Hi")

    def test_runtime_concat(self):
        src = "定义 主():\n    甲 = 串读(2)\n    乙 = 串读(3)\n    丙 = 接(甲, 乙)\n    印(丙)\n"
        self.assertEqual(api.run_text(src, input_bytes=b"HiABC").strip(), "HiABC")

    def test_mixed_concat_rejected(self):
        with self.assertRaises(HJError):
            api.run_text('定义 主():\n    甲 = 串读(2)\n    乙 = 接("a", 甲)\n')

    def test_compile_time_concat_still_works(self):
        out = api.run_text("定义 主():\n    甲 = 接(\"汉\", \"界\")\n    印(甲)\n")
        self.assertEqual(out.strip(), "汉界")

    def test_stdprint_opcode(self):
        self.assertEqual(isa.OPS["印址"][0], 0xA1)


if __name__ == "__main__":
    unittest.main()
