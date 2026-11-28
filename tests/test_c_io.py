"""C 桥接的 I/O 与动态字符串（v1.57）：读/串读/取字/写/接/印址。"""
import subprocess
import tempfile
import unittest
from pathlib import Path

import support  # noqa: F401

from hj import api
from hj.ast_nodes import canonical
from hj.codegen_c import to_c
from hj.parser_c import parse_c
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


def _cc():
    for cand in (Path.home() / "AppData" / "Local" / "hj-toolchain" / "tcc" / "tcc.exe",):
        if cand.exists():
            return cand
    return None


class TestCIO(unittest.TestCase):
    def test_roundtrip(self):
        program = api.parse_source(SRC)
        analyze(program)
        c_src = to_c(program)
        self.assertIn("hj_read", c_src)
        self.assertIn("hj_byte", c_src)
        self.assertIn("hj_concat", c_src)
        self.assertIn("getchar()", c_src)
        self.assertIn("putchar", c_src)
        back = parse_c(c_src)
        self.assertEqual(canonical(back), canonical(program))

    def test_hvm_output(self):
        out = api.run_text(SRC, input_bytes=INPUT)
        self.assertEqual(out, "HiAB72\nA90\n")

    def test_compiled_runs_same(self):
        cc = _cc()
        if cc is None:
            self.skipTest("本机没有 C 编译器（TCC）")
        program = api.parse_source(SRC)
        analyze(program)
        c_src = to_c(program)
        hvm_out = api.run_text(SRC, input_bytes=INPUT)
        with tempfile.TemporaryDirectory() as td:
            c_path = Path(td) / "gen.c"
            exe = Path(td) / "gen.exe"
            c_path.write_text(c_src, encoding="utf-8")
            r = subprocess.run([str(cc), str(c_path), "-o", str(exe)],
                               capture_output=True, text=True, encoding="utf-8")
            self.assertEqual(r.returncode, 0, r.stderr)
            out = subprocess.run([str(exe)], input=INPUT, capture_output=True)
            self.assertEqual(out.stdout.decode("utf-8", "replace").replace("\r\n", "\n"),
                             hvm_out)


if __name__ == "__main__":
    unittest.main()
