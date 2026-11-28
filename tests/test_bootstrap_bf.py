"""自举里程碑（v1.54）：汉界写的 Brainfuck 解释器。"""
import unittest
from pathlib import Path

import support  # noqa: F401

from hj import api

ROOT = Path(__file__).resolve().parent.parent
INTERP = (ROOT / "examples" / "boot-bf.hj").read_text(encoding="utf-8")


def run_bf(prog: bytes) -> str:
    """汉界 Brainfuck 解释器：输入 = [长度字节] + 程序 + 程序自己的输入。"""
    data = bytes([len(prog)]) + prog + prog_input if False else None
    data = bytes([len(prog)]) + prog + b"\x00"  # ',' 读 EOF → -1
    return api.run_text(INTERP, input_bytes=data)


def run_bf_full(prog: bytes, prog_input: bytes = b"") -> str:
    data = bytes([len(prog)]) + prog + prog_input
    return api.run_text(INTERP, input_bytes=data)


class TestBootstrapBF(unittest.TestCase):
    def test_plus_and_print(self):
        out = run_bf_full(b"+" * 48 + b".")
        self.assertEqual(out, "0")

    def test_loop_and_move(self):
        # ++++[>++++<-]>.. → 16 输出两次
        out = run_bf_full(b"++++[>++++<-]>..")
        self.assertEqual(out, "\x10\x10")

    def test_echo(self):
        # ,. 读一个字节原样输出
        out = run_bf_full(b",.", b"A")
        self.assertEqual(out, "A")

    def test_hello_like(self):
        # 8 个 + 输出 8
        out = run_bf_full(b"++++++++.")
        self.assertEqual(out, "\x08")


if __name__ == "__main__":
    unittest.main()
