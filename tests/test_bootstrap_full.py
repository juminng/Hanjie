"""全面自举验收（v1.71）：自举链 vs 官方编译器的输出必须一致。

自举链：boot-lex2 → boot-parse2 → boot-codegen2 → boot-asm2 → HVM
覆盖：多位数、变量、赋值、全部整数运算符（+ - * / % & | ^ ~）、比较、if/while、
函数（0/1 参）、递归、数组（声明/下标读写）。
"""
import io
import unittest
from pathlib import Path

import support  # noqa: F401

from hj import api
from hj.vm import VM

ROOT = Path(__file__).resolve().parent.parent
LEX2 = (ROOT / "examples" / "boot-lex2.hj").read_text(encoding="utf-8")
PARSE2 = (ROOT / "examples" / "boot-parse2.hj").read_text(encoding="utf-8")
CODEGEN2 = (ROOT / "examples" / "boot-codegen2.hj").read_text(encoding="utf-8")
ASM2 = (ROOT / "examples" / "boot-asm2.hj").read_text(encoding="utf-8")


def selfhost(src: str) -> str:
    """用汉界写的工具链编译并执行迷你语言源码。"""
    lx = api.run_text(LEX2, input_bytes=bytes([len(src)]) + src.encode("ascii")).encode("latin-1")
    ast = api.run_text(PARSE2, input_bytes=bytes([len(lx)]) + lx).encode("latin-1")
    rec = api.run_text(CODEGEN2, input_bytes=ast).encode("latin-1")
    rec2 = rec[1:]
    raw = api.run_text(ASM2, input_bytes=bytes([len(rec2) & 255, len(rec2) >> 8]) + rec2).encode("latin-1")
    words = [int.from_bytes(raw[i:i + 4], "little") for i in range(0, len(raw), 4)]
    image = api.Assembly(words=words, pool=[], labels={}, entry=None)
    buf = io.StringIO()
    VM(image).run(buf)
    return buf.getvalue().strip()


def official(src: str) -> str:
    return api.run_text(src).strip()


CASES = [
    # (迷你语言（自举链）, 官方汉界, 期望)
    ("7", "定义 主():\n    印(7)\n", "7"),
    ("12+34", "定义 主():\n    印(12 + 34)\n", "46"),
    ("a = 3; b = a + 4", "定义 主():\n    甲 = 3\n    乙 = 甲 + 4\n    印(乙)\n", "7"),
    ("7 / 2", "定义 主():\n    印(7 / 2)\n", "3"),
    ("7 % 2", "定义 主():\n    印(7 % 2)\n", "1"),
    ("12 & 10", "定义 主():\n    印(12 & 10)\n", "8"),
    ("12 | 10", "定义 主():\n    印(12 | 10)\n", "14"),
    ("12 ^ 10", "定义 主():\n    印(12 ^ 10)\n", "6"),
    ("~12", "定义 主():\n    印(~12)\n", "-13"),
    ("3 * 4 + 5 * 2", "定义 主():\n    印(3 * 4 + 5 * 2)\n", "22"),
    ("a = 12; a & 10 | 1", "定义 主():\n    甲 = 12\n    印(甲 & 10 | 1)\n", "9"),
    ("a = 3; if a > 2 { a = 7 }", "定义 主():\n    甲 = 3\n    若 甲 > 2:\n        甲 = 7\n    印(甲)\n", "7"),
    ("a = 5; while a > 3 { a = a - 1 } a", "定义 主():\n    甲 = 5\n    当 甲 > 3:\n        甲 = 甲 - 1\n    印(甲)\n", "3"),
    ("def D(a) { a + a } D(21)", "定义 双(甲):\n    返 甲 + 甲\n\n定义 主():\n    印(双(21))\n", "42"),
    ("def F(a) { if a < 2 { ret 1 } ret F(a - 1) + F(a - 2) } F(10)",
     "定义 斐(甲):\n    若 甲 < 2:\n        返 1\n    返 斐(甲 - 1) + 斐(甲 - 2)\n\n定义 主():\n    印(斐(10))\n", "89"),
    ("arr a, 5; a[0] = 10; a[1] = a[0] + 32; a[1]",
     "定义 主():\n    数组 甲, 5\n    甲[0] = 10\n    甲[1] = 甲[0] + 32\n    印(甲[1])\n", "42"),
    ("arr a, 10; i = 0; while i < 10 { a[i] = i * i; i = i + 1 } a[9]",
     "定义 主():\n    数组 甲, 10\n    序 = 0\n    当 序 < 10:\n        甲[序] = 序 * 序\n        序 = 序 + 1\n    印(甲[9])\n", "81"),
]


class TestFullSelfhost(unittest.TestCase):
    def test_cases_match_official(self):
        for mini, official_src, want in CASES:
            with self.subTest(mini=mini[:48]):
                got = selfhost(mini)
                self.assertEqual(got, want, f"自举链输出 {got!r} ≠ 期望 {want!r}")
                self.assertEqual(official(official_src), want, "官方编译器输出与期望不一致")


if __name__ == "__main__":
    unittest.main()
