"""指针/数组语言层（v1.49）的验收。"""
import io
import unittest

import support  # noqa: F401

from hj import api
from hj.errors import HJError


def run(src: str) -> str:
    return api.run_text(src).strip()


class TestArrays(unittest.TestCase):
    SRC = """定义 主():
    数组 甲, 5
    甲[0] = 10
    甲[1] = 甲[0] + 32
    甲[2] = 甲[1] & 255
    甲[3] = 甲[2] << 1
    甲[4] = 甲[3] | 1
    印(甲[0])
    印(甲[1])
    印(甲[2])
    印(甲[3])
    印(甲[4])
    释放(甲)
"""

    def test_read_write(self):
        self.assertEqual(run(self.SRC).split(), ["10", "42", "42", "84", "85"])

    def test_dynamic_size(self):
        out = run("""定义 主():
    数 = 3
    数组 乙, 数
    乙[0] = 7
    乙[2] = 9
    印(乙[0])
    印(乙[2])
    释放(乙)
""")
        self.assertEqual(out.split(), ["7", "9"])

    def test_index_in_loop(self):
        out = run("""定义 主():
    数组 丙, 4
    序 = 0
    当 序 < 4:
        丙[序] = 序 * 序
        序 = 序 + 1
    印(丙[0])
    印(丙[3])
""")
        self.assertEqual(out.split(), ["0", "9"])

    def test_undeclared_rejected(self):
        with self.assertRaises(HJError):
            api.run_text("定义 主():\n    甲[0] = 1\n")

    def test_undeclared_read_rejected(self):
        with self.assertRaises(HJError):
            api.run_text("定义 主():\n    印(甲[0])\n")

    def test_release_requires_name(self):
        with self.assertRaises(HJError):
            api.run_text("定义 主():\n    释放(1)\n")

    def test_c_bridge_rejects_arrays(self):
        from hj.ast_nodes import canonical
        from hj.codegen_c import to_c
        from hj.sema import analyze

        program = api.parse_source(self.SRC)
        analyze(program)
        with self.assertRaises(HJError):
            to_c(program)


if __name__ == "__main__":
    unittest.main()
