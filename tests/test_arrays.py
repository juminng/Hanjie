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

class TestArrayCBridge(unittest.TestCase):
    """v1.50：数组走通 汉界 → C → 汉界，并实际编译运行（TCC）。"""

    SRC = """定义 主():
    数组 甲, 5
    甲[0] = 10
    甲[1] = 甲[0] + 32
    序 = 0
    当 序 < 5:
        甲[序] = 甲[序] + 1
        序 = 序 + 1
    印(甲[0])
    印(甲[1])
    释放(甲)
"""

    def test_roundtrip_via_c(self):
        from hj.ast_nodes import canonical
        from hj.codegen_c import to_c
        from hj.parser_c import parse_c
        from hj.sema import analyze

        program = api.parse_source(self.SRC)
        analyze(program)
        c_src = to_c(program)
        self.assertIn("malloc", c_src)
        self.assertIn("free(", c_src.replace(" ", ""))
        back = parse_c(c_src)
        self.assertEqual(canonical(back), canonical(program))

    def test_compiled_c_runs_same_output(self):
        """有 TCC 时：编译生成的 C 并跑，输出与 HVM 一致。"""
        import subprocess
        import tempfile
        from pathlib import Path

        from hj.codegen_c import to_c
        from hj.sema import analyze

        program = api.parse_source(self.SRC)
        analyze(program)
        c_src = to_c(program)
        hvm_out = api.run_text(self.SRC)

        cc = None
        for cand in (Path.home() / "AppData" / "Local" / "hj-toolchain" / "tcc" / "tcc.exe",):
            if cand.exists():
                cc = cand
        if cc is None:
            self.skipTest("本机没有 C 编译器（TCC）")
        with tempfile.TemporaryDirectory() as td:
            c_path = Path(td) / "gen.c"
            exe = Path(td) / "gen.exe"
            c_path.write_text(c_src, encoding="utf-8")
            r = subprocess.run([str(cc), str(c_path), "-o", str(exe)],
                               capture_output=True, text=True, encoding="utf-8")
            self.assertEqual(r.returncode, 0, r.stderr)
            out = subprocess.run([str(exe)], capture_output=True, text=True, encoding="utf-8")
            self.assertEqual(out.stdout, hvm_out)


if __name__ == "__main__":
    unittest.main()
