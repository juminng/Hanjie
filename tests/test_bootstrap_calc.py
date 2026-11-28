"""自举第二步（v1.55）：汉界写的四则运算解释器（逆波兰式）。"""
import unittest
from pathlib import Path

import support  # noqa: F401

from hj import api

ROOT = Path(__file__).resolve().parent.parent
CALC = (ROOT / "examples" / "boot-calc.hj").read_text(encoding="utf-8")


def calc(prog: bytes) -> str:
    data = bytes([len(prog)]) + prog
    return api.run_text(CALC, input_bytes=data).strip()


class TestBootstrapCalc(unittest.TestCase):
    def test_add(self):
        self.assertEqual(calc(b"34+"), "7")

    def test_mul(self):
        self.assertEqual(calc(b"34+2*"), "14")

    def test_div(self):
        self.assertEqual(calc(b"52-3/"), "1")

    def test_mixed(self):
        self.assertEqual(calc(b"12+3*4+"), "13")  # (1+2)*3+4

    def test_zero(self):
        self.assertEqual(calc(b"77-"), "0")


if __name__ == "__main__":
    unittest.main()
