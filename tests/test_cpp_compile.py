"""汉界 → C++ 编译验证（v1.52）：生成的 C 交给 C++ 编译器编成原生可执行。"""
import subprocess
import tempfile
import unittest
from pathlib import Path

import support  # noqa: F401

from hj import api
from hj.codegen_c import to_c
from hj.sema import analyze
from hj.toolchain import compile_args_cxx, find_cxx

CXX = find_cxx()

SRC = """定义 主():
    数组 甲, 5
    甲[0] = 10
    序 = 0
    当 序 < 5:
        甲[序] = 甲[序] + 序
        序 = 序 + 1
    浮 = 1.5 * 2.0
    印(甲[3])
    印(化整(浮))
    释放(甲)
"""


@unittest.skipUnless(CXX, "本机没有 C++ 编译器（g++/clang++/cl）")
class TestCppCompile(unittest.TestCase):
    def test_generated_c_compiles_as_cpp(self):
        program = api.parse_source(SRC)
        analyze(program)
        c_src = to_c(program)
        hvm_out = api.run_text(SRC)
        with tempfile.TemporaryDirectory() as td:
            c_path = Path(td) / "gen.c"
            exe = Path(td) / ("gen.exe" if CXX.stem.lower() == "cl" else "gen")
            c_path.write_text(c_src, encoding="utf-8")
            r = subprocess.run(compile_args_cxx(CXX, c_path, exe),
                               capture_output=True, text=True, encoding="utf-8")
            self.assertEqual(r.returncode, 0, r.stderr)
            out = subprocess.run([str(exe)], capture_output=True, text=True, encoding="utf-8")
            self.assertEqual(out.stdout, hvm_out, "C++ 产物输出与 HVM 不一致")


class TestCxxFinder(unittest.TestCase):
    def test_finder_runs(self):
        # 无论找不找得到，都不该抛异常
        cxx = find_cxx()
        if cxx is not None:
            self.assertTrue(Path(cxx).exists())


if __name__ == "__main__":
    unittest.main()
