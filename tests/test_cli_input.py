"""CLI 的 读 输入（v1.56）：hj run/vt 的 --input 与 stdin 重定向。"""
import subprocess
import sys
import unittest
from pathlib import Path

import support  # noqa: F401

PY = sys.executable
ROOT = Path(__file__).resolve().parent.parent
HJ = ROOT / "tools" / "hj.py"


def write_case(td: str, src: str) -> Path:
    p = Path(td) / "t.hj"
    p.write_text(src, encoding="utf-8")
    return p


class TestCliInput(unittest.TestCase):
    @staticmethod
    def norm(b: bytes) -> str:
        # Windows 管道下 CLI 输出是 \r\n，统一成 \n 再比
        return b.decode("utf-8").replace("\r\n", "\n")

    def run_hj(self, *args: str, stdin: bytes = b"", cwd=None):
        r = subprocess.run(
            [PY, str(HJ), *args],
            input=stdin, capture_output=True,
            cwd=str(cwd or ROOT),
        )
        return r

    def test_input_file_option(self):
        import tempfile
        with tempfile.TemporaryDirectory() as td:
            p = write_case(td, "定义 主():\n    甲 = 串读(3)\n    印(甲)\n")
            (Path(td) / "in.bin").write_bytes(b"Hi!")
            r = self.run_hj("run", str(p), "--input", str(Path(td) / "in.bin"))
            self.assertEqual(r.returncode, 0, r.stderr.decode("utf-8", "replace"))
            self.assertEqual(self.norm(r.stdout).strip(), "Hi!")

    def test_stdin_redirect(self):
        import tempfile
        with tempfile.TemporaryDirectory() as td:
            p = write_case(td, "定义 主():\n    甲 = 读()\n    写(甲)\n")
            r = self.run_hj("run", str(p), stdin=b"Z")
            self.assertEqual(r.returncode, 0, r.stderr.decode("utf-8", "replace"))
            self.assertEqual(r.stdout, b"Z")

    def test_vt_input(self):
        import tempfile
        with tempfile.TemporaryDirectory() as td:
            p = write_case(td, "定义 主():\n    甲 = 串读(2)\n    印(甲)\n")
            (Path(td) / "in.bin").write_bytes(b"OK")
            r = self.run_hj("vt", str(p), "--input", str(Path(td) / "in.bin"))
            self.assertEqual(r.returncode, 0, r.stderr.decode("utf-8", "replace"))
            self.assertIn("OK", self.norm(r.stdout))

    def test_no_input_not_blocking(self):
        import tempfile
        with tempfile.TemporaryDirectory() as td:
            p = write_case(td, "定义 主():\n    印(1)\n")
            r = self.run_hj("run", str(p))
            self.assertEqual(r.returncode, 0, r.stderr.decode("utf-8", "replace"))
            self.assertEqual(self.norm(r.stdout), "1\n")


if __name__ == "__main__":
    unittest.main()
