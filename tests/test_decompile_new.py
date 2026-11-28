"""反编译器新形状（v1.52：浮点/立即数算术/位反）的验收。"""
import io
import unittest

import support  # noqa: F401

from hj import api
from hj.codegen_hj import to_hj
from hj.decompiler import decompile


def decompile_text(src: str) -> str:
    image, _ = api.compile_text(src)
    prog = decompile(image)
    return to_hj(prog)


def run(src: str) -> str:
    return api.run_text(src).strip()


class TestDecompileFloat(unittest.TestCase):
    def test_float_arith_roundtrip(self):
        src = "定义 主():\n    甲 = 1.5 + 2.0\n    乙 = 甲 * 2.0\n    丙 = 化整(乙)\n    印(丙)\n"
        text = decompile_text(src)
        self.assertIn("1.5", text)
        self.assertIn("化整", text)
        # 反编译出的源码重新编译运行，结果一致
        self.assertEqual(run(text).split(), run(src).split())

    def test_float_compare(self):
        src = "定义 主():\n    甲 = 2.5\n    若 甲 > 2.0:\n        印(1)\n    否:\n        印(0)\n"
        text = decompile_text(src)
        self.assertIn("2.5", text)
        self.assertEqual(run(text).split(), run(src).split())

    def test_immediate_arith(self):
        src = "定义 主():\n    甲 = 1\n    甲 = 甲 + 5\n    印(甲)\n"
        # 甲+5 被编译为加即，反编译应还原成加法
        text = decompile_text(src)
        self.assertIn("+5", text.replace(" ", ""))
        self.assertEqual(run(text).split(), run(src).split())

    def test_bitnot(self):
        src = "定义 主():\n    甲 = ~12\n    印(甲)\n"
        text = decompile_text(src)
        self.assertIn("~", text)
        self.assertEqual(run(text).split(), run(src).split())


class TestDecompileGetByte(unittest.TestCase):
    def test_getbyte_roundtrip(self):
        src = "定义 主():\n    甲 = 串读(2)\n    乙 = 取字(甲, 1)\n    印(乙)\n"
        image, _ = api.compile_text(src)
        from hj.codegen_hj import to_hj
        text = to_hj(decompile(image))
        self.assertIn("取字(甲, 1)", text)
        from hj import api as api2
        self.assertEqual(api2.run_text(text, input_bytes=b"AB").strip(),
                         api2.run_text(src, input_bytes=b"AB").strip())


if __name__ == "__main__":
    unittest.main()
