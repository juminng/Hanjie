"""源码层浮点字面量 + 字符串操作（v1.51）的验收。"""
import unittest

import support  # noqa: F401

from hj import api
from hj.errors import HJError


class TestFloatSource(unittest.TestCase):
    def test_arith(self):
        out = api.run_text("定义 主():\n    甲 = 1.5 + 2.0\n    印(化整(甲))\n").strip()
        self.assertEqual(out, "3")

    def test_vars_and_compare(self):
        out = api.run_text(
            "定义 主():\n"
            "    甲 = 1.5\n"
            "    乙 = 甲 * 2.0\n"
            "    若 乙 > 2.5:\n"
            "        印(1)\n"
            "    否:\n"
            "        印(0)\n"
        ).strip()
        self.assertEqual(out, "1")

    def test_negation(self):
        out = api.run_text("定义 主():\n    甲 = -1.5\n    印(化整(甲))\n").strip()
        self.assertEqual(out, "-1")

    def test_print_float_rejected(self):
        with self.assertRaises(HJError):
            api.run_text("定义 主():\n    印(1.5)\n")

    def test_float_bitwise_rejected(self):
        with self.assertRaises(HJError):
            api.run_text("定义 主():\n    甲 = 1.5 & 3\n")

    def test_roundtrip_float(self):
        out = api.run_text(
            "定义 主():\n    甲 = 6.0 / 4.0\n    印(化整(甲))\n"
        ).strip()
        self.assertEqual(out, "1")

    def test_scientific(self):
        out = api.run_text("定义 主():\n    甲 = 1e3 + 2.5\n    印(化整(甲))\n").strip()
        self.assertEqual(out, "1002")

    def test_mixed_int_float(self):
        # 整数操作数自动 化浮 后参与浮点运算
        out = api.run_text("定义 主():\n    甲 = 1.5 + 1\n    印(化整(甲))\n").strip()
        self.assertEqual(out, "2")
        out = api.run_text(
            "定义 主():\n    甲 = 2.5\n    若 甲 > 2:\n        印(1)\n    否:\n        印(0)\n"
        ).strip()
        self.assertEqual(out, "1")


class TestStringSource(unittest.TestCase):
    def test_string_var(self):
        out = api.run_text("定义 主():\n    文 = \"你好\"\n    印(文)\n").strip()
        self.assertEqual(out, "你好")

    def test_concat_constant_fold(self):
        out = api.run_text(
            "定义 主():\n    甲 = 接(\"汉\", \"界\")\n    乙 = 接(甲, \"！\")\n    印(乙)\n"
        ).strip()
        self.assertEqual(out, "汉界！")

    def test_concat_dynamic_rejected(self):
        with self.assertRaises(HJError):
            api.run_text("定义 主():\n    数 = 1\n    甲 = 接(\"a\", 数)\n")

    def test_string_no_arithmetic(self):
        with self.assertRaises(HJError):
            api.run_text("定义 主():\n    文 = \"a\"\n    乙 = 文 + 1\n")


if __name__ == "__main__":
    unittest.main()
