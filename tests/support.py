"""测试公共入口：把 src/ 放进 sys.path，并提供用例读写。"""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

from hj import api  # noqa: E402
from hj.assembler import assemble  # noqa: E402
from hj.disassembler import disassemble  # noqa: E402

CASES = Path(__file__).resolve().parent / "cases"


def case(name: str) -> Path:
    return CASES / name


def run_case(name: str) -> str:
    image, _ = api.compile_file(CASES / name)
    return api.run_assembly(image)


def expected(name: str) -> str:
    return (CASES / name).read_text(encoding="utf-8")


def roundtrip(text: str):
    """汇编 → 反汇编 → 汇编，返回（第一次, 第二次）。"""
    first = assemble(text)
    second = assemble(disassemble(first))
    return first, second
