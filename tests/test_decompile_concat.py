"""运行时 接 的反编译形状（v1.54，最后一个盲区）的验收。"""
import unittest

import support  # noqa: F401

from hj import api
from hj.codegen_hj import to_hj
from hj.decompiler import decompile


def run(src: str, **kw) -> str:
    return api.run_text(src, **kw).strip()


class TestDecompileConcat(unittest.TestCase):
    def test_runtime_concat_roundtrip(self):
        src = "定义 主():\n    甲 = 串读(2)\n    乙 = 串读(3)\n    丙 = 接(甲, 乙)\n    印(丙)\n"
        image, _ = api.compile_text(src)
        text = to_hj(decompile(image))
        self.assertIn("接(甲, 乙)", text)
        self.assertEqual(run(text, input_bytes=b"HiABC"), run(src, input_bytes=b"HiABC"))

    def test_concat_then_more(self):
        src = ("定义 主():\n    甲 = 串读(1)\n    乙 = 串读(1)\n    丙 = 接(甲, 乙)\n"
               "    丁 = 接(丙, 丙)\n    印(丁)\n")
        image, _ = api.compile_text(src)
        text = to_hj(decompile(image))
        self.assertEqual(run(text, input_bytes=b"ab"), run(src, input_bytes=b"ab"))


if __name__ == "__main__":
    unittest.main()
