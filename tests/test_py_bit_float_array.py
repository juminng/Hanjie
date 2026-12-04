"""Python 桥接的位运算/浮点/数组（v1.59）——三条后端最后一条差距。"""
import unittest

import support  # noqa: F401

from hj import api
from hj.ast_nodes import canonical
from hj.codegen_py import to_python
from hj.parser_py import parse_py
from hj.sema import analyze

BIT = """定义 主():
    甲 = 12
    乙 = 10
    印(甲 & 乙)
    印(甲 | 乙)
    印(甲 ⊕ 乙)
    印(~甲)
    印(甲 << 2)
    印(甲 >> 1)
"""

FLOAT = """定义 主():
    甲 = 1.5
    乙 = 甲 * 2.0
    丙 = 化整(乙)
    印(丙)
    若 乙 > 2.5:
        印(1)
    否:
        印(0)
"""

ARR = """定义 主():
    数组 甲, 5
    甲[0] = 10
    甲[1] = 甲[0] + 32
    序 = 0
    当 序 < 3:
        甲[序] = 甲[序] + 1
        序 = 序 + 1
    印(甲[1])
    释放(甲)
"""


class TestPyBit(unittest.TestCase):
    def test_roundtrip(self):
        program = api.parse_source(BIT)
        analyze(program)
        back = parse_py(to_python(program))
        self.assertEqual(canonical(back), canonical(program))

    def test_run(self):
        from test_py_io import run_python_source
        program = api.parse_source(BIT)
        analyze(program)
        py_src = to_python(program)
        self.assertEqual(api.run_text(BIT), run_python_source(py_src, b""))


class TestPyFloat(unittest.TestCase):
    def test_roundtrip(self):
        program = api.parse_source(FLOAT)
        analyze(program)
        py_src = to_python(program)
        self.assertIn("1.5", py_src)
        self.assertIn("int(", py_src)
        back = parse_py(py_src)
        self.assertEqual(canonical(back), canonical(program))

    def test_run(self):
        from test_py_io import run_python_source
        program = api.parse_source(FLOAT)
        analyze(program)
        py_src = to_python(program)
        self.assertEqual(api.run_text(FLOAT), run_python_source(py_src, b""))


class TestPyArray(unittest.TestCase):
    def test_roundtrip(self):
        program = api.parse_source(ARR)
        analyze(program)
        py_src = to_python(program)
        self.assertIn("_hj_alloc(5)", py_src)
        self.assertIn("_hj_free", py_src)
        back = parse_py(py_src)
        self.assertEqual(canonical(back), canonical(program))

    def test_run(self):
        from test_py_io import run_python_source
        program = api.parse_source(ARR)
        analyze(program)
        py_src = to_python(program)
        self.assertEqual(api.run_text(ARR), run_python_source(py_src, b""))


if __name__ == "__main__":
    unittest.main()
