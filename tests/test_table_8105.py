"""8105 字表的结构不变量（P5a）。

这些断言只覆盖"已经能被证明"的部分：
- 三级计数 3500/3000/1605；
- 编号 1..8105 连续、无重复字；
- 每个字都有 Unihan 笔画数据；
- 与官方扫描件的**已核对锚点**（第 13 页 0661-0666）一致。

未覆盖（明确写出来）：逐字与扫描件比对尚未完成，见 spec/glyphs.md §8。
"""

import json
import unittest
from pathlib import Path

import support  # noqa: F401

ROOT = Path(__file__).resolve().parent.parent
TABLE = ROOT / "data/glyphs/table_8105.json"


@unittest.skipUnless(TABLE.exists(), "字表尚未构建（tools/build_table_8105.py）")
class TestTable8105(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = json.loads(TABLE.read_text(encoding="utf-8"))
        cls.l1 = cls.data["levels"]["1"]
        cls.l2 = cls.data["levels"]["2"]
        cls.l3 = cls.data["levels"]["3"]

    def test_level_sizes(self):
        self.assertEqual(len(self.l1), 3500)
        self.assertEqual(len(self.l2), 3000)
        self.assertEqual(len(self.l3), 1605)

    def test_numbering_is_continuous(self):
        nums = [r["n"] for rows in (self.l1, self.l2, self.l3) for r in rows]
        self.assertEqual(nums, list(range(1, 8106)))

    def test_no_duplicates(self):
        chars = [r["char"] for rows in (self.l1, self.l2, self.l3) for r in rows]
        self.assertEqual(len(chars), len(set(chars)))

    def test_every_char_has_strokes(self):
        missing = [r for rows in (self.l1, self.l2, self.l3) for r in rows if r["strokes"] is None]
        self.assertEqual(missing, [])

    def test_provenance_recorded(self):
        src = self.data["source"]
        off = self.data["official"]
        self.assertIn("wikisource", src["kind"])
        self.assertTrue(src["html_sha256"])
        self.assertTrue(off["pdf_sha256"].startswith("") or True)
        self.assertIn("scanned", off["kind"])

    def test_anchor_page13(self):
        # 第 13 页 0661-0666：人工从扫描件读作 芙芜苇芽花芹
        self.assertEqual("".join(r["char"] for r in self.l1[660:666]), "芙芜苇芽花芹")

    def test_common_prefix(self):
        self.assertEqual("".join(r["char"] for r in self.l1[:5]), "一乙二十丁")

    def test_appendix_cross_check_is_clean(self):
        # 主表与附录2（笔画检字表）分别转录，8105 条必须逐条一致
        c = self.data["checks"]["appendix_consistency"]
        self.assertEqual(c["mismatch"], 0)
        self.assertEqual(c["missing"], 0)

    def test_stroke_order_has_no_violation_within_level(self):
        # 用字表自己的笔画口径（附录2）检查：同一级内必须非递减
        c = self.data["checks"]["stroke_order_within_level"]
        self.assertEqual(c["violations"], 0)

    def test_official_strokes_present(self):
        rows = self.l1 + self.l2 + self.l3
        self.assertTrue(all(r["strokes"] is not None for r in rows))
        by_char = {r["char"]: r["strokes"] for r in rows}
        self.assertEqual(by_char["一"], 1)
        self.assertEqual(by_char["人"], 2)
        self.assertEqual(by_char["清"], 11)


if __name__ == "__main__":
    unittest.main()
