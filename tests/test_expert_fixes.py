"""专家复盘（S1–S6/D1–D6）修复的回归验收。"""
import io
import json
import tempfile
import unittest
import zipfile
from pathlib import Path

import support  # noqa: F401

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "tools"))

from hj import api
from hj import isa
from hj.assembler import assemble, load, save
from hj.errors import HJError, HJVMError
from hj.vm import VM

try:
    import hjcode  # tools/hjcode.py
except ImportError:
    hjcode = None


def run_prog(asm_text: str) -> str:
    asm = assemble(asm_text, source="<test>")
    buf = io.StringIO()
    VM(asm).run(buf)
    return buf.getvalue()


class TestZipSlip(unittest.TestCase):
    def test_traversal_member_rejected(self):
        with tempfile.TemporaryDirectory() as td:
            bad = Path(td) / "evil.hjz"
            with zipfile.ZipFile(bad, "w") as z:
                z.writestr("hj-app.json", '{"format": 1, "entry": "../x.hj"}')
            with self.assertRaises(HJError):
                api.run_zipapp(bad)

    def test_absolute_entry_rejected(self):
        with tempfile.TemporaryDirectory() as td:
            bad = Path(td) / "evil.hjz"
            with zipfile.ZipFile(bad, "w") as z:
                z.writestr("hj-app.json", '{"format": 1, "entry": "C:/x.hj"}')
            with self.assertRaises(HJError):
                api.run_zipapp(bad)

    def test_default_entry_is_main(self):
        with tempfile.TemporaryDirectory() as td:
            p = Path(td) / "a.hjz"
            api.pack_zipapp(support.case("a_square.hj"), p)
            self.assertEqual(api.run_zipapp(p).strip(), "25")


class TestStrNewlineRoundtrip(unittest.TestCase):
    def test_pool_with_newline_survives(self):
        asm = assemble('印串 "A"\n停\n', source="<t>")
        asm.pool = ["第一行\n第二行", "含\r回车", "\\n字面"]
        with tempfile.TemporaryDirectory() as td:
            base = Path(td) / "demo"
            save(asm, base)
            back = load(base)
            self.assertEqual(back.pool, asm.pool)
            buf = io.StringIO()
            VM(back).run(buf)
            self.assertIn("第一行\n第二行", buf.getvalue())

    def test_tampered_sym_rejected(self):
        asm = assemble('印串 "A"\n停\n', source="<t>")
        asm.pool = ["你好"]
        with tempfile.TemporaryDirectory() as td:
            base = Path(td) / "demo"
            save(asm, base)
            p = base.with_suffix(".sym")
            d = json.loads(p.read_text(encoding="utf-8"))
            d["pool_sha256"] = "0" * 64
            p.write_text(json.dumps(d, ensure_ascii=False), encoding="utf-8")
            with self.assertRaises(HJError):
                load(base)


class TestVMBoundaries(unittest.TestCase):
    def test_jumpr_out_of_range_rejected(self):
        with self.assertRaises(HJVMError) as ctx:
            run_prog("载 午,#100\n跳寄 午\n")
        self.assertIn("跳寄", str(ctx.exception))

    def test_int_min_div_neg_one_rejected(self):
        with self.assertRaises(HJVMError) as ctx:
            run_prog("载 甲,#2147483648\n载 乙,#4294967295\n除 丙,甲,乙\n")
        self.assertIn("溢出", str(ctx.exception))

    def test_printchar_surrogate_rejected(self):
        with self.assertRaises(HJVMError) as ctx:
            run_prog("载 甲,#55296\n印符 甲\n")
        self.assertIn("代理区", str(ctx.exception))


@unittest.skipUnless(hjcode, "tools/hjcode.py 不可导入")
class TestHjcodeTruncation(unittest.TestCase):
    def test_truncated_markers_raise_valueerror(self):
        for data in (bytes([0xF1]), bytes([0xF2]), bytes([0xF3]),
                     bytes([0xF1, 3, 0x02, 0x61]), bytes([0xF3, 0x41])):
            with self.assertRaises(ValueError, msg=data.hex()):
                hjcode.decode(data)

    def test_dunder_zero_len_rejected(self):
        with self.assertRaises(ValueError):
            hjcode.decode(bytes([0xF1, 0x00, 0xFF]))

    def test_dunder_body_too_long_rejected(self):
        with self.assertRaises(ValueError):
            hjcode.encode("__" + "好" * 300 + "__")


class TestIsaUnusedField(unittest.TestCase):
    def test_garbage_imm_rejected(self):
        # 空（none 表单）的 imm9 字段必须为 0
        word = (0x00 << 24) | 5
        with self.assertRaises(Exception):
            isa.decode([word], 0)


if __name__ == "__main__":
    unittest.main()
