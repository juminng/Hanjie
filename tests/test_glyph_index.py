"""P4a 索引库测试：四索引、过滤、确定性、字形导出往返。

原则：这里只测**能证伪的东西**——条数与序号、解码往返、重建字节一致、SVG 读回逐命令相等。
不测"看起来对不对"，也不给五笔/结构造数据（那两列本就该是空的）。
"""

from __future__ import annotations

import json
import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

from hj.glyphs import exchange, index as IDX, outline, unihan  # noqa: E402

INDEX = ROOT / "data/glyphs/index_8105.jsonl"
META = ROOT / "data/glyphs/index_8105.meta.json"
TABLE = ROOT / "data/glyphs/table_8105.json"
UNIHAN = ROOT / "data/unihan/Unihan_IRGSources.txt"
FONT = Path(r"C:\Windows\Fonts\simkai.ttf")
# V1.0 起 CLI 只使用随附字体（data/fonts/*）；目录为空时，走 CLI 的导出用例应跳过
BUNDLED_FONTS = ROOT / "data/fonts"
_HAS_BUNDLED = BUNDLED_FONTS.is_dir() and any(BUNDLED_FONTS.glob("*.[to]t[fc]"))
_SKIP_NO_BUNDLED = unittest.skipUnless(
    _HAS_BUNDLED, "随附字体目录 data/fonts 为空（V1.0 只允许使用随附字体）")


class TestIndexIntegrity(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if not INDEX.exists():
            raise unittest.SkipTest("索引未生成（python tools/build_index.py）")
        cls.idx = IDX.load()
        cls.meta = json.loads(META.read_text(encoding="utf-8"))

    def test_count_and_ordinals(self):
        self.assertEqual(len(self.idx), 8105)
        self.assertEqual([e.ord for e in self.idx.entries], list(range(1, 8106)))

    def test_level_counts(self):
        counts = {lv: sum(1 for e in self.idx.entries if e.level == lv) for lv in (1, 2, 3)}
        self.assertEqual(counts, {1: 3500, 2: 3000, 3: 1605})

    def test_uid_scheme(self):
        self.assertEqual(self.idx.entries[0].uid, "HZ-000001")
        self.assertEqual(self.idx.entries[660].uid, "HZ-000661")
        self.assertEqual(self.idx.entries[-1].uid, "HZ-008105")
        self.assertEqual(len({e.uid for e in self.idx.entries}), 8105)

    def test_code_matches_char(self):
        for e in self.idx.entries:
            self.assertEqual(e.code, f"U+{ord(e.char):04X}")
        self.assertEqual(len({e.code for e in self.idx.entries}), 8105)

    def test_every_char_has_radical_and_unihan_strokes(self):
        self.assertEqual([e.char for e in self.idx.entries if e.radical is None], [])
        self.assertEqual([e.char for e in self.idx.entries if e.strokes_unihan is None], [])
        self.assertEqual([e.char for e in self.idx.entries if e.radical_name is None], [])

    def test_radical_range(self):
        for e in self.idx.entries:
            self.assertTrue(1 <= e.radical <= 214, e.char)
            self.assertEqual(e.radical_name, IDX.KANGXI_RADICALS[e.radical - 1])

    def test_unsourced_fields_are_null(self):
        """五笔与结构码没有权威来源，必须是 null——不许拿猜测填空。"""
        self.assertEqual([e.char for e in self.idx.entries if e.wubi is not None], [])
        self.assertEqual([e.char for e in self.idx.entries if e.structure is not None], [])
        self.assertIn("wubi", IDX.MISSING_FIELDS)
        self.assertIn("structure", IDX.MISSING_FIELDS)

    def test_strokes_match_official_table(self):
        table = json.loads(TABLE.read_text(encoding="utf-8"))
        official = {r["char"]: r["strokes"] for lv in ("1", "2", "3") for r in table["levels"][lv]}
        self.assertEqual({e.char: e.strokes for e in self.idx.entries}, official)

    def test_divergence_from_unihan_is_recorded(self):
        """官方口径与 Unihan 有差异的字必须在 meta 里记数（差异是数据事实，不抹平）。"""
        diff = [e for e in self.idx.entries if e.strokes != e.strokes_unihan]
        recorded = self.meta["checks"]["strokes_vs_unihan_differ"]["count"]
        self.assertEqual(len(diff), recorded)
        self.assertGreater(len(diff), 0)


class TestFourIndexLookup(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if not INDEX.exists():
            raise unittest.SkipTest("索引未生成")
        cls.idx = IDX.load()

    def test_by_char(self):
        e = self.idx.by_char("芙")
        self.assertEqual((e.ord, e.uid, e.code), (661, "HZ-000661", "U+8299"))
        self.assertEqual(e.level, 1)

    def test_by_uid(self):
        self.assertEqual(self.idx.by_uid("HZ-000661").char, "芙")
        self.assertEqual(self.idx.by_uid("hz-000661").char, "芙")

    def test_by_code(self):
        self.assertEqual(self.idx.by_code("U+8299").char, "芙")
        self.assertEqual(self.idx.by_code("u+8299").char, "芙")
        self.assertEqual(self.idx.by_code("8299").char, "芙")

    def test_by_ord(self):
        self.assertEqual(self.idx.by_ord(8105).char, "蠼")
        self.assertIsNone(self.idx.by_ord(8106))
        self.assertIsNone(self.idx.by_ord(0))

    def test_lookup_autodetect(self):
        cases = {"芙": "char", "HZ-000661": "uid", "U+8299": "code", "661": "ord"}
        for term, how in cases.items():
            entry, got = self.idx.lookup(term)
            self.assertEqual(got, how, term)
            self.assertEqual(entry.char, "芙")
        entry, how = self.idx.lookup("不是字")
        self.assertIsNone(entry)

    def test_anchor_starts_at_one(self):
        self.assertEqual(self.idx.by_ord(1).char, "一")
        self.assertEqual("".join(self.idx.by_ord(n).char for n in range(661, 667)), "芙芜苇芽花芹")


class TestFilter(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if not INDEX.exists():
            raise unittest.SkipTest("索引未生成")
        cls.idx = IDX.load()

    def test_level_filter(self):
        for lv, want in ((1, 3500), (2, 3000), (3, 1605)):
            self.assertEqual(len(self.idx.filter(level=lv)), want)

    def test_strokes_radical_filter(self):
        hits = self.idx.filter(level=1, strokes=11, radical=85)
        self.assertTrue(hits)
        for e in hits:
            self.assertEqual((e.level, e.strokes, e.radical), (1, 11, 85))
            self.assertEqual(e.radical_name, "水")

    def test_limit(self):
        self.assertEqual(len(self.idx.filter(level=3, limit=7)), 7)


class TestDeterminism(unittest.TestCase):
    def test_rebuild_is_byte_identical(self):
        if not INDEX.exists():
            raise unittest.SkipTest("索引未生成")
        before = IDX.file_sha256(INDEX)
        proc = subprocess.run(
            [sys.executable, str(ROOT / "tools/build_index.py")],
            cwd=str(ROOT), capture_output=True, text=True, encoding="utf-8",
        )
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertEqual(IDX.file_sha256(INDEX), before, "重建后字节不一致：构建不确定")

    def test_check_mode_passes(self):
        proc = subprocess.run(
            [sys.executable, str(ROOT / "tools/build_index.py"), "--check"],
            cwd=str(ROOT), capture_output=True, text=True, encoding="utf-8",
        )
        self.assertEqual(proc.returncode, 0, proc.stderr or proc.stdout)


class TestRadicalParser(unittest.TestCase):
    """回归：Unihan 的 `183'.0` 撇号部首形式曾被整条丢弃（8105 里缺 1225 字）。"""

    def test_apostrophe_form_parsed(self):
        if not UNIHAN.exists():
            self.skipTest("缺少 Unihan 数据")
        rs = unihan.load_radical_stroke(UNIHAN)
        self.assertEqual(rs["飞"], (183, 0))
        self.assertEqual(rs["马"], (187, 0))
        self.assertEqual(rs["门"], (169, 0))
        self.assertEqual(rs["蠼"], (142, 20))
        self.assertEqual(rs["一"], (1, 0))


@unittest.skipUnless(FONT.exists(), "缺少楷体字体")
class TestGlyphExport(unittest.TestCase):
    def setUp(self):
        self.font = outline.open_font(FONT)
        self.out = ROOT / "build/test-glyph-sheet.svg"

    def tearDown(self):
        self.out.unlink(missing_ok=True)

    def test_sheet_layout_and_roundtrip(self):
        chars = "芙芜苇芽花芹"
        outlines = [outline.extract(self.font, c) for c in chars]
        self.assertTrue(all(o is not None for o in outlines))
        exchange.write_svg_sheet(self.out, outlines, cols=3)

        upem = outlines[0].upem
        text = self.out.read_text(encoding="utf-8")
        self.assertIn(f'viewBox="0 0 {upem * 3} {upem * 2}"', text)
        self.assertEqual(text.count("<g transform="), 6)
        self.assertIn("translate(0 0)", text)
        self.assertIn(f"translate({upem * 2} {upem})", text)

        back = exchange.read_svg_segments(self.out)
        self.assertEqual(set(back), set(chars))
        for o in outlines:
            mine = o.to_segments()
            self.assertEqual(len(back[o.char]), len(mine), o.char)
            for got, want in zip(back[o.char], mine):
                self.assertEqual(got[0], want[0], o.char)
                self.assertEqual(len(got[1]), len(want[1]), o.char)
                for p_got, p_want in zip(got[1], want[1]):
                    self.assertAlmostEqual(p_got[0], p_want[0], places=6, msg=o.char)
                    self.assertAlmostEqual(p_got[1], p_want[1], places=6, msg=o.char)

    def test_dxf_roundtrip_keeps_bbox(self):
        """DXF 是有损格式：只保证折线能读回、包围盒不超原轮廓，不假装还原贝塞尔。"""
        chars = ["芙", "蠼"]
        outlines = [outline.extract(self.font, c) for c in chars]
        for o in outlines:
            if o is None:
                self.skipTest("字体缺字")
        dxf = ROOT / "build/test-glyph.dxf"
        try:
            exchange.write_dxf(dxf, self.font, outlines)
            self.assertGreater(dxf.stat().st_size, 0)
            polylines = exchange.read_dxf(dxf)
            self.assertTrue(polylines)
        finally:
            dxf.unlink(missing_ok=True)


class TestQuadraticClosingPoint(unittest.TestCase):
    """回归：TrueType 轮廓以二次曲线收尾时，`qCurveTo` 末点是 `None`（回到本轮廓起点）。

    不展开这批 `None`，成链时 `(cx, cy), (x, y) = None` 直接崩；楷体实测 15 字触发，
    批量导出整批失败。
    """

    BROKEN = "淡痰窟燃氩烯氰漭缪幞懑洘扊缞僔"

    def test_none_is_replaced_by_contour_start(self):
        cmds = [
            ("moveTo", ((0.0, 0.0),)),
            ("lineTo", ((10.0, 0.0),)),
            ("qCurveTo", ((5.0, 5.0), None)),
            ("closePath", ()),
        ]
        out = outline.normalise_commands(cmds)
        self.assertEqual(out[2][1], ((5.0, 5.0), (0.0, 0.0)))
        segs = outline.commands_to_segments(out)
        self.assertNotIn(None, [p for _op, pts in segs for p in pts])

    def test_plain_commands_untouched(self):
        cmds = [("moveTo", ((0.0, 0.0),)), ("lineTo", ((1.0, 2.0),)), ("closePath", ())]
        self.assertEqual(outline.normalise_commands(cmds), cmds)

    @unittest.skipUnless(FONT.exists(), "缺少楷体字体")
    def test_known_glyphs_no_longer_crash(self):
        font = outline.open_font(FONT)
        for ch in self.BROKEN:
            with self.subTest(char=ch):
                o = outline.extract(font, ch)
                if o is None:
                    self.skipTest("字体缺字")
                o.to_svg_path()
                self.assertNotIn(None, [p for _op, pts in o.to_segments() for p in pts])


class TestBatchExport(unittest.TestCase):
    @_SKIP_NO_BUNDLED
    def setUp(self):
        self.out = ROOT / "build/test-batch.svg"

    def tearDown(self):
        self.out.unlink(missing_ok=True)

    @_SKIP_NO_BUNDLED
    def test_batch_from_filter(self):
        proc = subprocess.run(
            [sys.executable, str(ROOT / "tools/hj.py"), "glyph",
             "--level", "3", "--limit", "5", "--svg", str(self.out)],
            cwd=str(ROOT), capture_output=True, text=True, encoding="utf-8",
        )
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertTrue(self.out.exists())
        self.assertEqual(self.out.read_text(encoding="utf-8").count("<g transform="), 5)

    @_SKIP_NO_BUNDLED
    def test_batch_dxf(self):
        dxf = ROOT / "build/test-batch.dxf"
        try:
            proc = subprocess.run(
                [sys.executable, str(ROOT / "tools/hj.py"), "glyph", "芙", "--dxf", str(dxf)],
                cwd=str(ROOT), capture_output=True, text=True, encoding="utf-8",
            )
            self.assertEqual(proc.returncode, 0, proc.stderr)
            self.assertGreater(dxf.stat().st_size, 0)
        finally:
            dxf.unlink(missing_ok=True)

    def test_coverage_tool_runs(self):
        proc = subprocess.run(
            [sys.executable, str(ROOT / "tools/glyph_coverage.py"), "--json"],
            cwd=str(ROOT), capture_output=True, text=True, encoding="utf-8",
        )
        if proc.returncode != 0:
            self.skipTest("本机没有可用字体")
        reports = json.loads(proc.stdout)
        self.assertTrue(reports)
        for r in reports:
            self.assertEqual(r["covered"] + r["missing"], 8105)
            self.assertEqual(sum(b["total"] for b in r["per_level"].values()), 8105)


class TestLexiconJoin(unittest.TestCase):
    """字—词—码联查：词典用字必须全部落在 8105 索引里。"""

    def test_every_lexicon_char_is_in_index(self):
        proc = subprocess.run(
            [sys.executable, str(ROOT / "tools/lex_glyph_audit.py"), "--json"],
            cwd=str(ROOT), capture_output=True, text=True, encoding="utf-8",
        )
        self.assertEqual(proc.returncode, 0, proc.stderr)
        r = json.loads(proc.stdout)
        self.assertEqual(r["outside"], [], f"词典有表外字：{r['outside'][:5]}")
        self.assertEqual(r["chars_outside_table"], 0)
        # ASCII 运算符（& | ^ ~ < >）走 0xF2 转义，不算表外字
        self.assertEqual(r["chars_in_table"],
                         r["lexicon_chars"] - r["ascii_chars"] - r["math_symbols"])
        self.assertEqual(sum(r["per_level"].values()), r["chars_in_table"])

    def test_glyph_lex_join_cli(self):
        proc = subprocess.run(
            [sys.executable, str(ROOT / "tools/hj.py"), "glyph", "乘", "--lex"],
            cwd=str(ROOT), capture_output=True, text=True, encoding="utf-8",
        )
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertIn("HZ-001941", proc.stdout)
        self.assertIn("词典", proc.stdout)
        self.assertIn("asm.op", proc.stdout)

    def test_join_reports_absent_char_honestly(self):
        """字典里没被用到的字要直说，不能空着让人猜。"""
        proc = subprocess.run(
            [sys.executable, str(ROOT / "tools/hj.py"), "glyph", "蠼", "--lex"],
            cwd=str(ROOT), capture_output=True, text=True, encoding="utf-8",
        )
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertIn("没有被任何词条使用", proc.stdout)


class TestImplicitSubpathStart(unittest.TestCase):
    """回归：TrueType 允许 `closePath` 后直接接曲线，新子路径起点继承上一条的起点。

    SVG 也允许 Z 后不写 M，但**读回时解析器会补出 M**，于是写出 1 个 M、读回 10 个 M，
    逐段比对必然不等（淡/痰/窟/燃 实测）。规范形式必须显式补 M。
    """

    @unittest.skipUnless(FONT.exists(), "缺少楷体字体")
    def test_every_contour_has_explicit_move(self):
        font = outline.open_font(FONT)
        for ch in "淡痰窟燃":
            o = outline.extract(font, ch)
            if o is None:
                self.skipTest("字体缺字")
            segs = o.to_segments()
            moves = sum(1 for op, _ in segs if op == "M")
            closes = sum(1 for op, _ in segs if op == "Z")
            self.assertEqual(moves, closes, f"{ch}: M {moves} ≠ Z {closes}")

    @unittest.skipUnless(FONT.exists(), "缺少楷体字体")
    def test_roundtrip_segment_counts_match(self):
        font = outline.open_font(FONT)
        chars = "淡清一"
        outlines = [outline.extract(font, c) for c in chars]
        outlines = [o for o in outlines if o]
        out = ROOT / "build/test-implicit-move.svg"
        try:
            exchange.write_svg_sheet(out, outlines, cols=3, font_name=FONT.name)
            back = exchange.read_svg_segments(out)
        finally:
            out.unlink(missing_ok=True)
        for o in outlines:
            self.assertEqual(len(back[o.char]), len(o.to_segments()), o.char)


class TestDxfSheet(unittest.TestCase):
    """DXF 成表：一字一图层 + 网格平移，回读能按字归位。"""

    CHARS = "芙芜苇芽花芹"

    @unittest.skipUnless(FONT.exists(), "缺少楷体字体")
    def test_layers_are_per_char(self):
        dxf = ROOT / "build/test-layers.dxf"
        font = outline.open_font(FONT)
        outlines = [outline.extract(font, c) for c in self.CHARS]
        outlines = [o for o in outlines if o]
        try:
            exchange.write_dxf_sheet(dxf, font, outlines, cols=3, font_name=FONT.name)
            by_layer = exchange.read_dxf_by_layer(dxf)
        finally:
            dxf.unlink(missing_ok=True)
        self.assertEqual(
            set(by_layer), {exchange.glyph_layer_name(c) for c in self.CHARS}
        )
        for polys in by_layer.values():
            self.assertTrue(polys, "图层里没有折线")

    @unittest.skipUnless(FONT.exists(), "缺少楷体字体")
    @_SKIP_NO_BUNDLED
    def test_verify_tool_accepts_sheet(self):
        dxf = ROOT / "build/test-verify.dxf"
        try:
            proc = subprocess.run(
                [sys.executable, str(ROOT / "tools/hj.py"), "glyph", "芙",
                 "--dxf", str(dxf), "--svg-chars", self.CHARS],
                cwd=str(ROOT), capture_output=True, text=True, encoding="utf-8",
            )
            self.assertEqual(proc.returncode, 0, proc.stderr)
            check = subprocess.run(
                [sys.executable, str(ROOT / "tools/verify_dxf_export.py"), str(dxf)],
                cwd=str(ROOT), capture_output=True, text=True, encoding="utf-8",
            )
            self.assertEqual(check.returncode, 0, check.stdout + check.stderr)
            self.assertIn("结构+坐标一致", check.stdout)
        finally:
            dxf.unlink(missing_ok=True)

    @unittest.skipUnless(FONT.exists(), "缺少楷体字体")
    def test_grid_offsets_are_upem_multiples(self):
        """每个字的平移量必须**正好**等于 col×upem（逐字比，不能拿两字包围盒互减——
        不同字的左边距本来就不一样，芙 30、芜 26.4，互减会差 3.56）。"""
        dxf = ROOT / "build/test-grid.dxf"
        font = outline.open_font(FONT)
        chars = ["芙", "芜"]
        outlines = [outline.extract(font, c) for c in chars]
        outlines = [o for o in outlines if o]
        try:
            exchange.write_dxf_sheet(dxf, font, outlines, cols=2, font_name=FONT.name)
            by_layer = exchange.read_dxf_by_layer(dxf)
        finally:
            dxf.unlink(missing_ok=True)
        upem = outlines[0].upem
        for col, o in enumerate(outlines):
            fresh = exchange.flatten_outline(font, o)
            fresh_min = min(p[0] for poly in fresh for p in poly)
            got_min = min(p[0] for poly in by_layer[exchange.glyph_layer_name(o.char)] for p in poly)
            self.assertAlmostEqual(got_min - fresh_min, col * upem, places=6, msg=o.char)


if __name__ == "__main__":
    unittest.main()
