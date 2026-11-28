"""P0 验收：每个操作码 编 → 解 → 编 逐字节一致。"""

import unittest

import support  # noqa: F401  确保 src 在 sys.path

from hj import isa
from hj.errors import HJDecodeError, HJError

# 每个表单取一组“合法且非零”的字段，避免未使用字段污染编码
SAMPLE_FIELDS = {
    "none": {},
    "rd": {"rd": 1},
    "rr": {"rd": 1, "rs1": 2},
    "rrr": {"rd": 1, "rs1": 2, "rs2": 3},
    "cmp": {"rs1": 2, "rs2": 3},
    "imm": {"rd": 1, "imm": 7},
    "mem": {"rd": 1, "rs1": 2, "imm": 7},
    "imr": {"rd": 1, "rs1": 2, "imm": -3},
    "target": {"imm": 7},
    "r1": {"rs1": 2},
}


def fields_of(ins: isa.Instr) -> dict:
    """从译码结果里取出该表单真正使用的字段。"""
    form = isa.FORM_OF[ins.mnem]
    out = {}
    if "rd" in isa.FORMS[form]:
        out["rd"] = ins.rd
    if "rs1" in isa.FORMS[form]:
        out["rs1"] = ins.rs1
    if "rs2" in isa.FORMS[form]:
        out["rs2"] = ins.rs2
    if "imm" in isa.FORMS[form]:
        out["imm"] = ins.imm
    return out


class TestOpcodeRoundtrip(unittest.TestCase):
    def test_every_opcode_roundtrips(self):
        for mnem in isa.OPS:
            with self.subTest(mnem=mnem):
                form = isa.FORM_OF[mnem]
                words = isa.encode(mnem, **SAMPLE_FIELDS[form])
                self.assertEqual(len(words), 1, "基本形式必须是 1 个字")
                ins = isa.decode(words, 0)
                self.assertEqual(ins.mnem, mnem)
                self.assertFalse(ins.wide)
                self.assertEqual(
                    isa.encode(ins.mnem, **fields_of(ins)), words
                )

    def test_wide_roundtrips(self):
        for mnem in sorted(isa.WIDE_OPS):
            with self.subTest(mnem=mnem):
                form = isa.FORM_OF[mnem]
                fields = dict(SAMPLE_FIELDS[form])
                fields["imm"] = 700
                words = isa.encode(mnem, wide=True, **fields)
                self.assertEqual(len(words), 2)
                ins = isa.decode(words, 0)
                self.assertTrue(ins.wide)
                self.assertEqual(ins.imm, 700)
                self.assertEqual(
                    isa.encode(ins.mnem, wide=True, **fields_of(ins)), words
                )

    def test_wide_boundary_values(self):
        for value in (0, 511, 512, 0xFFFFFFFF):
            with self.subTest(value=value):
                words = isa.encode("载", rd=0, imm=value, wide=value > 511)
                ins = isa.decode(words, 0)
                self.assertEqual(ins.imm, value)

    def test_rejects_out_of_range_imm9(self):
        with self.assertRaises(HJError):
            isa.encode("载", rd=0, imm=600)

    def test_rejects_fake_wide(self):
        # 加（0x0A）没有宽形式，0x8A 必须是非法操作码
        with self.assertRaises(HJDecodeError):
            isa.decode([0x8A << 24], 0)

    def test_rejects_reserved_opcode(self):
        with self.assertRaises(HJDecodeError):
            isa.decode([0x7F << 24], 0)

    def test_rejects_truncated_wide(self):
        word = 0x82 << 24  # 宽载，后面没有载荷字
        with self.assertRaises(HJDecodeError):
            isa.decode([word], 0)

    def test_rejects_dirty_wide(self):
        word = (0x82 << 24) | 5  # 宽指令立即数字段必须为 0
        with self.assertRaises(HJDecodeError):
            isa.decode([word, 100], 0)

    def test_decode_past_end(self):
        with self.assertRaises(HJDecodeError):
            isa.decode([], 0)


if __name__ == "__main__":
    unittest.main()
