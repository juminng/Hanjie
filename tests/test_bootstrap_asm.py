"""自举第三步（v1.62）：汉界写的 HVM 汇编器子集（定长记录版）。

验证方式：汉界汇编器吃「定长记录」吐出字节流；再用 hj 的 isa 独立编码出期望字节，
两者比对；最后把吐出的字喂给 HVM 真跑一遍，确认汇编结果可执行。
"""
import io
import unittest
from pathlib import Path

import support  # noqa: F401

from hj import api, isa
from hj.vm import VM

ROOT = Path(__file__).resolve().parent.parent
ASM = (ROOT / "examples" / "boot-asm.hj").read_text(encoding="utf-8")

# (code, rd, rs1, rs2, imm) —— 与 examples/boot-asm.hj 的约定一致
PROGRAM = [
    (1, 0, 0, 0, 5),   # 载 甲, #5
    (1, 1, 0, 0, 3),   # 载 乙, #3
    (2, 2, 0, 1, 0),   # 加 丙, 甲, 乙
    (9, 0, 2, 0, 0),   # 印 丙
    (0, 0, 0, 0, 0),   # 停
]

OPCODE = {0: 0x01, 1: 0x02, 2: 0x09, 3: 0x0A, 4: 0x0B, 9: 0x20}


def records(program) -> bytes:
    out = bytearray([len(program)])
    for code, rd, rs1, rs2, imm in program:
        out += bytes([48 + code, 48 + rd, 48 + rs1, 48 + rs2, 48 + imm, 10])
    return bytes(out)


def expected_words(program) -> list[int]:
    words = []
    for code, rd, rs1, rs2, imm in program:
        op = OPCODE[code]
        if code == 9:            # 印：rs 在 rs1 字段（记录里放第 3 个数字）
            words.append((op << 24) | (rs1 << 14))
        elif code in (2, 3, 4):  # 三寄存器
            words.append((op << 24) | (rd << 19) | (rs1 << 14) | (rs2 << 9))
        else:                    # 停 / 载 rd,#imm
            words.append((op << 24) | (rd << 19) | imm)
    return words


class TestBootstrapAsm(unittest.TestCase):
    def test_assembles_expected_bytes(self):
        out = api.run_text(ASM, input_bytes=records(PROGRAM))
        raw = out.encode("latin-1")
        words = expected_words(PROGRAM)
        want = b"".join(w.to_bytes(4, "little") for w in words)
        self.assertEqual(raw, want)

    def test_assembled_program_runs(self):
        out = api.run_text(ASM, input_bytes=records(PROGRAM))
        raw = out.encode("latin-1")
        words = [int.from_bytes(raw[i:i + 4], "little") for i in range(0, len(raw), 4)]
        image = api.Assembly(words=words, pool=[], labels={}, entry=None)
        buf = io.StringIO()
        VM(image).run(buf)
        self.assertEqual(buf.getvalue().strip(), "8")  # 5 + 3

    def test_instruction_encoding_matches_isa(self):
        """汉界汇编器吐的字，与 hj 自己的编码器逐字一致。"""
        out = api.run_text(ASM, input_bytes=records(PROGRAM))
        raw = out.encode("latin-1")
        got = [int.from_bytes(raw[i:i + 4], "little") for i in range(0, len(raw), 4)]
        want = [
            isa.encode("载", rd=0, imm=5)[0],
            isa.encode("载", rd=1, imm=3)[0],
            isa.encode("加", rd=2, rs1=0, rs2=1)[0],
            isa.encode("印", rs1=2)[0],
            isa.encode("停")[0],
        ]
        self.assertEqual(got, want)


if __name__ == "__main__":
    unittest.main()
