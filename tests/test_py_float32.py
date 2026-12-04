"""浮点精度的严格对齐（v1.60）：Python 侧用 struct 模拟 float32 舍入。"""
import unittest

import support  # noqa: F401

from hj import api
from hj.ast_nodes import canonical
from hj.codegen_py import to_python
from hj.parser_py import parse_py
from hj.sema import analyze

CASES = {
    "0.1+0.2": """定义 主():
    甲 = 0.1 + 0.2
    印(化整(甲 * 100000.0))
""",
    "1e9+1": """定义 主():
    甲 = 1000000000.0 + 1.0
    乙 = 甲 - 1000000000.0
    印(化整(乙))
""",
    "1/3": """定义 主():
    甲 = 1.0 / 3.0
    印(化整(甲 * 1000000.0))
""",
    "1.5*3": """定义 主():
    甲 = 1.5 * 3.0
    印(化整(甲))
""",
    "compare": """定义 主():
    甲 = 0.1 + 0.2
    若 甲 ?= 0.3:
        印(1)
    否:
        印(0)
""",
}


class TestFloat32Alignment(unittest.TestCase):
    def test_python_matches_hvm_bitwise(self):
        from test_py_io import run_python_source

        for name, src in CASES.items():
            with self.subTest(case=name):
                program = api.parse_source(src)
                analyze(program)
                py_src = to_python(program)
                self.assertIn("_hj_f32", py_src)
                hvm_out = api.run_text(src)
                self.assertEqual(run_python_source(py_src, b""), hvm_out,
                                 f"{name}: Python 与 HVM 输出不一致")

    def test_roundtrip(self):
        for name, src in CASES.items():
            with self.subTest(case=name):
                program = api.parse_source(src)
                analyze(program)
                back = parse_py(to_python(program))
                self.assertEqual(canonical(back), canonical(program))


if __name__ == "__main__":
    unittest.main()
