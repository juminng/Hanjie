"""提词器的验收：候选表可用、打分规则可复现。"""
import json
import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
HINTS = ROOT / "build" / "reports" / "_hint" / "hints.json"
SUGGEST = ROOT / "tools" / "hj_suggest.py"


@unittest.skipUnless(HINTS.exists(), "提示词库未生成（先跑 tools/build_hint_library.py）")
class TestHintLibrary(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.items = json.loads(HINTS.read_text(encoding="utf-8"))
        cls.by_cmd = {x["命令词"]: x for x in cls.items}

    def test_size_and_fields(self):
        self.assertGreater(len(self.items), 1500)
        for it in self.items[:50]:
            self.assertTrue(it["命令词"])
            self.assertTrue(it["全拼"])
            self.assertIsInstance(it["别名"], list)

    def test_pinyin_is_ascii(self):
        for it in self.items[:200]:
            self.assertTrue(it["全拼"].isascii(), it)

    def test_python_and_cpp_merged(self):
        srcs = {x["来源"] for x in self.items}
        self.assertIn("Python", srcs)
        self.assertTrue(any("C++" in s for s in srcs), srcs)

    def test_core_words_present(self):
        for w in ("条件", "若则", "环文", "标文", "返回"):
            self.assertIn(w, self.by_cmd)


@unittest.skipUnless(HINTS.exists(), "提示词库未生成")
class TestSuggestCli(unittest.TestCase):
    def run_suggest(self, *args):
        p = subprocess.run([sys.executable, str(SUGGEST), *args],
                           capture_output=True, text=True, encoding="utf-8")
        return p.returncode, p.stdout, p.stderr

    def test_english_reverse_lookup(self):
        rc, out, err = self.run_suggest("if", "--limit", "3")
        self.assertEqual(rc, 0, err)
        self.assertIn("条件", out.splitlines()[1])

    def test_pinyin_initials(self):
        rc, out, err = self.run_suggest("fanhui", "--limit", "3")
        self.assertEqual(rc, 0, err)
        self.assertIn("返回", out.splitlines()[1])

    def test_chinese_prefix(self):
        rc, out, err = self.run_suggest("返回", "--limit", "2")
        self.assertEqual(rc, 0, err)
        self.assertIn("返回", out.splitlines()[1])

    def test_json_output(self):
        rc, out, _ = self.run_suggest("tj", "--json", "--limit", "2")
        self.assertEqual(rc, 0)
        data = json.loads(out)
        self.assertEqual(len(data), 2)
        self.assertIn("命令词", data[0])

    def test_unknown_query(self):
        rc, out, _ = self.run_suggest("zzzzzz")
        self.assertEqual(rc, 1)


if __name__ == "__main__":
    unittest.main()
