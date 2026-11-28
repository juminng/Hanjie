"""浮点字面量经 C 桥接的往返（v1.51）。"""
import unittest

import support  # noqa: F401

from hj import api
from hj.ast_nodes import canonical
from hj.codegen_c import to_c
from hj.parser_c import parse_c
from hj.sema import analyze


class TestFloatCBridge(unittest.TestCase):
    SRC = """定义 主():
    甲 = 1.5
    乙 = 甲 * 2.0
    丙 = 化整(乙)
    印(丙)
    若 乙 > 2.5:
        印(1)
    否:
        印(0)
"""

    def test_roundtrip(self):
        program = api.parse_source(self.SRC)
        analyze(program)
        c_src = to_c(program)
        self.assertIn("float", c_src)
        back = parse_c(c_src)
        self.assertEqual(canonical(back), canonical(program))

    def test_execute(self):
        self.assertEqual(api.run_text(self.SRC).strip().split(), ["3", "1"])


if __name__ == "__main__":
    unittest.main()
