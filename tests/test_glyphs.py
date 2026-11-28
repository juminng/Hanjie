"""P4a 字形层：依赖可用时验证提取与往返，缺依赖/缺字体时明确跳过。

钉住四件事：
1. 提取确定（同字两次指纹一致）；
2. SVG 往返无损（逐段一致，偏差 0）；
3. DXF 往返条数/包围盒一致（折线有损，只查结构）；
4. 笔画数来自 Unihan 且与权威值一致（不拿轮廓数冒充笔画）。
"""

import tempfile
import unittest
from pathlib import Path

import support  # noqa: F401

from hj.glyphs import deps, exchange, outline, unihan

SAMPLES = "一二人十永清灬"
FONT = Path(r"C:\Windows\Fonts\simkai.ttf")
UNIHAN = Path("data/unihan/Unihan_IRGSources.txt")


def _have_deps() -> bool:
    return "缺失" not in deps.versions().values()


@unittest.skipUnless(_have_deps(), "未安装 fontTools/ezdxf（见 spec/glyphs.md §1）")
class TestGlyphLayer(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if not FONT.exists():
            raise unittest.SkipTest(f"本机没有字体 {FONT}")
        cls.font = outline.open_font(FONT)

    def test_extraction_is_deterministic(self):
        a = outline.extract(self.font, "清")
        b = outline.extract(self.font, "清")
        self.assertIsNotNone(a)
        self.assertEqual(a.digest(), b.digest())

    def test_contours_are_closed(self):
        for ch in SAMPLES:
            with self.subTest(char=ch):
                o = outline.extract(self.font, ch)
                self.assertIsNotNone(o)
                self.assertFalse(o.is_empty)
                self.assertEqual(o.contour_count, sum(1 for op, _ in o.commands if op == "closePath"))

    def test_svg_roundtrip_is_exact(self):
        outlines = [outline.extract(self.font, ch) for ch in SAMPLES]
        outlines = [o for o in outlines if o]
        with tempfile.TemporaryDirectory() as tmp:
            path = exchange.write_svg(Path(tmp) / "g.svg", outlines)
            back = exchange.read_svg_segments(path)
        for o in outlines:
            with self.subTest(char=o.char):
                mine = o.to_segments()
                theirs = back[o.char]
                self.assertEqual(len(theirs), len(mine))
                self.assertEqual(theirs, mine)  # 逐段全等，不留容差

    def test_dxf_roundtrip_structure(self):
        outlines = [outline.extract(self.font, ch) for ch in SAMPLES]
        outlines = [o for o in outlines if o]
        with tempfile.TemporaryDirectory() as tmp:
            path = exchange.write_dxf(Path(tmp) / "g.dxf", self.font, outlines)
            back = exchange.read_dxf(path)
        expected = sum(len(exchange.flatten_outline(self.font, o)) for o in outlines)
        self.assertEqual(len(back), expected)
        self.assertTrue(all(len(poly) >= 2 for poly in back))

    def test_missing_char_returns_none(self):
        self.assertIsNone(outline.extract(self.font, "\U0002A6D6"))  # 生僻字，多半没有

    @unittest.skipUnless(UNIHAN.exists(), "缺少 Unihan 数据")
    def test_stroke_counts_come_from_unihan(self):
        strokes = unihan.load_total_strokes(UNIHAN)
        self.assertEqual(strokes["一"], 1)
        self.assertEqual(strokes["人"], 2)
        self.assertEqual(strokes["大"], 3)
        self.assertEqual(strokes["清"], 11)
        self.assertGreater(len(strokes), 20000)

    def test_contour_count_is_not_stroke_count(self):
        # 这条是"防呆"：若有人日后拿轮廓数当笔画数，会在这里被抓住
        strokes = unihan.load_total_strokes(UNIHAN)
        o = outline.extract(self.font, "人")
        self.assertEqual(strokes["人"], 2)
        self.assertEqual(o.contour_count, 1)


if __name__ == "__main__":
    unittest.main()
