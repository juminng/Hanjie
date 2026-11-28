"""反编译器数组/动态字符串形状（v1.53）的验收。"""
import unittest

import support  # noqa: F401

from hj import api
from hj.codegen_hj import to_hj
from hj.decompiler import decompile


def decompile_text(src: str) -> str:
    image, _ = api.compile_text(src)
    return to_hj(decompile(image))


def run(src: str, **kw) -> str:
    return api.run_text(src, **kw).strip()


class TestDecompileArrays(unittest.TestCase):
    def test_array_decl_and_index(self):
        src = """定义 主():
    数组 甲, 5
    甲[0] = 10
    甲[1] = 甲[0] + 32
    印(甲[1])
"""
        text = decompile_text(src)
        self.assertIn("数组 甲, 5", text)
        self.assertIn("甲[0] = 10", text)
        self.assertEqual(run(text).split(), run(src).split())

    def test_index_in_loop(self):
        src = """定义 主():
    数组 乙, 4
    序 = 0
    当 序 < 4:
        乙[序] = 序 * 序
        序 = 序 + 1
    印(乙[3])
"""
        text = decompile_text(src)
        self.assertIn("乙[序]", text)
        self.assertEqual(run(text).split(), run(src).split())

    def test_dynamic_size(self):
        src = """定义 主():
    数 = 3
    数组 丙, 数
    丙[0] = 7
    印(丙[0])
"""
        text = decompile_text(src)
        self.assertIn("数组 丙, 数", text)
        self.assertEqual(run(text).split(), run(src).split())


class TestDecompileDynStrings(unittest.TestCase):
    def test_str_read(self):
        src = "定义 主():\n    甲 = 串读(2)\n    印(甲)\n"
        text = decompile_text(src)
        self.assertIn("串读(2)", text)
        self.assertEqual(run(text, input_bytes=b"Hi").split(), run(src, input_bytes=b"Hi").split())


if __name__ == "__main__":
    unittest.main()
