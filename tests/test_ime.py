"""输入法引擎与符号规范的验收。"""
import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
IME = ROOT / "tools" / "hj_ime.py"
SYMBOLS = ROOT / "build" / "reports" / "_hint" / "symbols.json"


def run_ime(*args):
    p = subprocess.run([sys.executable, str(IME), *args],
                       capture_output=True, text=True, encoding="utf-8")
    return p.returncode, p.stdout, p.stderr


class TestWideNarrow(unittest.TestCase):
    def test_widen_punct_only(self):
        rc, out, _ = run_ime("widen", "a+b=1,", "ok")
        self.assertEqual(rc, 0)
        self.assertEqual(out.strip(), "a＋b＝1， ok")

    def test_narrow_symbols(self):
        rc, out, _ = run_ime("narrow", "a＋b＝1，")
        self.assertEqual(rc, 0)
        self.assertEqual(out.strip(), "a+b=1,")

    def test_letters_untouched(self):
        rc, out, _ = run_ime("widen", "#define")
        self.assertEqual(rc, 0)
        self.assertNotIn("ｄ", out)
        self.assertIn("define", out)


class TestStateMachine(unittest.TestCase):
    def test_keys(self):
        rc, out, _ = run_ime("keys", "shift", "capslock", "tab", "shift")
        self.assertEqual(rc, 0)
        self.assertIn("英文输入", out)     # shift 切到英文
        self.assertIn("大小写切换", out)    # capslock
        self.assertIn("缩进", out)         # tab = 缩进
        self.assertIn("中文输入", out)      # 再按 shift 切回中文


@unittest.skipUnless(SYMBOLS.exists(), "符号表未生成（先跑 tools/build_symbols.py）")
class TestSymbolSuggest(unittest.TestCase):
    def test_chinese_name(self):
        rc, out, _ = run_ime("suggest", "求和")
        self.assertEqual(rc, 0)
        self.assertTrue(any("∑" in l or "Σ" in l for l in out.splitlines()), out)

    def test_english_name(self):
        rc, out, _ = run_ime("suggest", "sum")
        self.assertEqual(rc, 0)
        self.assertIn("求和", out)

    def test_memory(self):
        run_ime("commit", "∑", "--after", "积分")
        rc, out, _ = run_ime("suggest", "求和")
        self.assertEqual(rc, 0)

    def test_context_stats_boost(self):
        """真实语料共现：在「若」之后，「断」应被加权提前。"""
        import sys
        sys.path.insert(0, str(ROOT / "tools"))
        from hj_ime import suggest

        plain = [it["命令词"] for _, _, it in suggest("d", None, 30)]
        ctx = [it["命令词"] for _, _, it in suggest("d", "若", 30)]
        self.assertIn("断", plain)
        self.assertIn("断", ctx)
        self.assertLess(ctx.index("断"), plain.index("断"),
                        "语料共现应把「断」提前（若 之后常见）")


if __name__ == "__main__":
    unittest.main()
