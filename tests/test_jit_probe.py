"""JIT 立项探针的验收（v1.70）：模板 JIT 与解释器输出必须一致。"""
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

import support  # noqa: F401

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))

import jit_probe as J  # noqa: E402

from hj import api  # noqa: E402

CASES = {
    "循环 10 万次": """定义 主():
    和 = 0
    序 = 0
    当 序 < 100000:
        和 = 和 + 序
        序 = 序 + 1
    印(和)
""",
    "斐波那契(递归 15)": """定义 斐(甲):
    若 甲 < 2:
        返 甲
    返 斐(甲 - 1) + 斐(甲 - 2)

定义 主():
    印(斐(15))
""",
    "数组": """定义 主():
    数组 甲, 100
    序 = 0
    当 序 < 100:
        甲[序] = 序 * 2
        序 = 序 + 1
    和 = 0
    序 = 0
    当 序 < 100:
        和 = 和 + 甲[序]
        序 = 序 + 1
    印(和)
""",
}


class TestJitProbe(unittest.TestCase):
    def test_outputs_match_interpreter(self):
        for name, src in CASES.items():
            with self.subTest(case=name):
                image, _ = api.compile_text(src)
                asm = J._asm_with_insns(image)
                try:
                    jit_out, _ = J.jit_run(asm)
                except SystemExit as exc:
                    self.skipTest(f"无 C 编译器：{exc}")
                vm_out = api.run_text(src)
                self.assertEqual(jit_out.replace("\r\n", "\n"), vm_out,
                                 f"{name}: JIT 与解释器输出不一致")

    def test_translated_c_compiles(self):
        if J.find_cc() is None:
            self.skipTest("本机没有 C 编译器")
        image, _ = api.compile_text(CASES["数组"])
        asm = J._asm_with_insns(image)
        c_src = J.compile_asm(asm)
        self.assertIn("goto *L[", c_src)
        with tempfile.TemporaryDirectory() as td:
            p = Path(td) / "jit.c"
            e = Path(td) / "jit.exe"
            p.write_text(c_src, encoding="utf-8")
            r = subprocess.run([str(J.find_cc()), str(p), "-o", str(e)],
                               capture_output=True)
            self.assertEqual(r.returncode, 0, r.stderr.decode("utf-8", "replace"))


if __name__ == "__main__":
    unittest.main()
