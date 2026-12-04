"""C 侧 float32 对齐验证（v1.61）：字面量加 f 后缀，运算按 float32 舍入。"""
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
    "chain": """定义 主():
    甲 = 1.5 * 2.0 + 0.1
    印(化整(甲 * 100000.0))
""",
    "compare": """定义 主():
    甲 = 0.1 + 0.2
    若 甲 ?= 0.3:
        印(1)
    否:
        印(0)
""",
}


def _cc():
    for cand in (Path.home() / "AppData" / "Local" / "hj-toolchain" / "tcc" / "tcc.exe",):
        if cand.exists():
            return cand
    return None


CC = _cc()


class TestCFloat32(unittest.TestCase):
    def test_literals_have_f_suffix(self):
        src = "定义 主():\n    甲 = 1.5\n    印(化整(甲))\n"
        program = api.parse_source(src)
        analyze(program)
        c_src = to_c(program)
        self.assertIn("1.5f", c_src)

    def test_roundtrip(self):
        for name, src in CASES.items():
            with self.subTest(case=name):
                program = api.parse_source(src)
                analyze(program)
                back = parse_c(to_c(program))
                self.assertEqual(canonical(back), canonical(program))

    @unittest.skipUnless(CC, "本机没有 C 编译器（TCC）")
    def test_c_matches_hvm_bitwise(self):
        for name, src in CASES.items():
            with self.subTest(case=name):
                program = api.parse_source(src)
                analyze(program)
                c_src = to_c(program)
                hvm_out = api.run_text(src)
                with tempfile.TemporaryDirectory() as td:
                    c_path = Path(td) / "gen.c"
                    exe = Path(td) / "gen.exe"
                    c_path.write_text(c_src, encoding="utf-8")
                    r = subprocess.run([str(CC), str(c_path), "-o", str(exe)],
                                       capture_output=True, text=True, encoding="utf-8")
                    self.assertEqual(r.returncode, 0, r.stderr)
                    out = subprocess.run([str(exe)], capture_output=True)
                    got = out.stdout.decode("latin-1").replace("\r\n", "\n")
                    self.assertEqual(got, hvm_out, f"{name}: C 与 HVM 输出不一致")


if __name__ == "__main__":
    unittest.main()
