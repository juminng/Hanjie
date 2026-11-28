"""文件扩展名方案（.hj/.hjm/.hjtw/.hjz/.hjw/.hjzw）的验收。"""
import json
import shutil
import tempfile
import unittest
import zipfile
from pathlib import Path

import support  # noqa: F401

from hj import api, fmts
from hj.assembler import save

SRC = "定义 主():\n    印(1 + 2)\n"


class TestExtensions(unittest.TestCase):
    def test_kind_mapping(self):
        cases = {".hj": fmts.SOURCE, ".hjm": fmts.BYTECODE, ".hjtw": fmts.EXTENSION,
                 ".hjz": fmts.ZIPAPP, ".hjw": fmts.WINDOWED, ".hjzw": fmts.ZIPAPP_WINDOWED}
        for ext, kind in cases.items():
            self.assertEqual(fmts.kind("x" + ext), kind)
        # 旧产物兼容
        self.assertEqual(fmts.kind("old.bin"), fmts.BYTECODE)
        self.assertEqual(fmts.kind("old.hanjie"), fmts.SOURCE)
        self.assertIsNone(fmts.kind("x.txt"))

    def test_descriptions_cover_all(self):
        for ext in fmts.ALL:
            self.assertIn(ext, fmts.DESCRIPTIONS)
            self.assertTrue(fmts.DESCRIPTIONS[ext])

    def test_windowed_counterpart(self):
        self.assertEqual(fmts.windowed_counterpart("a.hj"), "a.hjw")
        self.assertEqual(fmts.windowed_counterpart("a.hjz"), "a.hjzw")
        self.assertEqual(fmts.windowed_counterpart("a.hjm"), "a.hjm")

    def test_build_writes_hjm(self):
        with tempfile.TemporaryDirectory() as td:
            image, _ = api.compile_text(SRC)
            paths = save(image, Path(td) / "demo")
            self.assertEqual(paths["bin"].suffix, fmts.BYTECODE)
            self.assertTrue((Path(td) / "demo.hjm").exists())
            self.assertFalse((Path(td) / "demo.bin").exists())
            self.assertTrue((Path(td) / "demo.str").exists())

    def test_zipapp_pack_and_run(self):
        with tempfile.TemporaryDirectory() as td:
            src = Path(td) / "app.hj"
            src.write_text(SRC, encoding="utf-8")
            out = api.pack_zipapp(src, Path(td) / "app.hjz")
            self.assertTrue(out.exists())
            with zipfile.ZipFile(out) as z:
                names = set(z.namelist())
                self.assertIn("__main__.hj", names)
                self.assertIn("hj-app.json", names)
                meta = json.loads(z.read("hj-app.json"))
                self.assertEqual(meta["format"], 1)
                self.assertFalse(meta["windowed"])
            self.assertEqual(api.run_file(out), "3\n")

    def test_zipapp_windowed_flag(self):
        with tempfile.TemporaryDirectory() as td:
            src = Path(td) / "app.hjw"
            src.write_text(SRC, encoding="utf-8")
            out = api.pack_zipapp(src, Path(td) / "app.hjzw")
            with zipfile.ZipFile(out) as z:
                self.assertTrue(json.loads(z.read("hj-app.json"))["windowed"])
            self.assertEqual(api.run_file(out), "3\n")

    def test_pack_rejects_wrong_suffix(self):
        with tempfile.TemporaryDirectory() as td:
            src = Path(td) / "app.hj"
            src.write_text(SRC, encoding="utf-8")
            with self.assertRaises(Exception):
                api.pack_zipapp(src, Path(td) / "app.zip")

    def test_legacy_bin_still_loads(self):
        from hj.assembler import load

        with tempfile.TemporaryDirectory() as td:
            image, _ = api.compile_text(SRC)
            paths = save(image, Path(td) / "demo")
            shutil.copy(paths["bin"], Path(td) / "old.bin")
            shutil.copy(paths["str"], Path(td) / "old.str")
            shutil.copy(paths["sym"], Path(td) / "old.sym")
            asm = load(Path(td) / "old")
            self.assertTrue(len(asm.words) > 0)

    def test_unknown_suffix_message(self):
        with tempfile.TemporaryDirectory() as td:
            p = Path(td) / "x.txt"
            p.write_text("x", encoding="utf-8")
            with self.assertRaises(Exception) as ctx:
                api.run_file(p)
            self.assertIn("不认识的文件类型", str(ctx.exception))


if __name__ == "__main__":
    unittest.main()
