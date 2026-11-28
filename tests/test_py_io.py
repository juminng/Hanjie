"""Python 桥接的 I/O 与动态字符串（v1.58）：读/串读/取字/写/接/印址。"""
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

import support  # noqa: F401

from hj import api
from hj.ast_nodes import canonical
from hj.codegen_py import to_python
from hj.parser_py import parse_py
from hj.sema import analyze

SRC = """定义 主():
    甲 = 串读(2)
    乙 = 串读(2)
    丙 = 接(甲, 乙)
    印(丙)
    丁 = 取字(甲, 0)
    印(丁)
    写(65)
    戊 = 读()
    印(戊)
"""

INPUT = b"HiABZ"


def run_python_source(source: str, input_bytes: bytes) -> str:
    """跑生成的 Python（子进程，latin-1 解码 stdout）。"""
    with tempfile.TemporaryDirectory() as td:
        p = Path(td) / "gen.py"
        p.write_text(source, encoding="utf-8")
        r = subprocess.run([sys.executable, str(p)], input=input_bytes,
                           capture_output=True)
        return r.stdout.decode("latin-1").replace("\r\n", "\n")


class TestPyIO(unittest.TestCase):
    def test_roundtrip(self):
        program = api.parse_source(SRC)
        analyze(program)
        py_src = to_python(program)
        self.assertIn("_hj_read", py_src)
        self.assertIn("_hj_readn", py_src)
        self.assertIn("_hj_byte", py_src)
        self.assertIn("_hj_concat", py_src)
        self.assertIn("_hj_write", py_src)
        self.assertIn("_hj_puts", py_src)
        back = parse_py(py_src)
        self.assertEqual(canonical(back), canonical(program))

    def test_python_runs_same_as_hvm(self):
        program = api.parse_source(SRC)
        analyze(program)
        py_src = to_python(program)
        hvm_out = api.run_text(SRC, input_bytes=INPUT)
        self.assertEqual(run_python_source(py_src, INPUT), hvm_out)

    def test_folded_string_still_text(self):
        src = '定义 主():\n    甲 = 接("汉", "界")\n    印(甲)\n'
        program = api.parse_source(src)
        analyze(program)
        py_src = to_python(program)
        back = parse_py(py_src)
        self.assertEqual(canonical(back), canonical(program))


if __name__ == "__main__":
    unittest.main()
