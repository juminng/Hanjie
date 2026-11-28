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


# ---------------------------------------------------------------- 自举链（v2）
_SELFHOST_CACHE = {}


def _selfhost_images():
    if _SELFHOST_CACHE:
        return _SELFHOST_CACHE
    from pathlib import Path
    from hj import api
    root = Path(__file__).resolve().parent.parent
    for name in ("boot-lex2.hj", "boot-parse2.hj", "boot-codegen2.hj", "boot-asm2.hj"):
        img, _ = api.compile_text((root / "examples" / name).read_text(encoding="utf-8"))
        _SELFHOST_CACHE[name] = img
    return _SELFHOST_CACHE


def split_pool(blob: bytes):
    if not blob:
        return [], b""
    n = blob[0] | blob[1] << 8
    p = 2
    pool = []
    for _ in range(n):
        ln = blob[p] | blob[p + 1] << 8
        p += 2
        pool.append(blob[p:p + ln].decode("latin-1"))
        p += ln
    return pool, blob[p:]


def selfhost(src: str) -> str:
    """用汉界写的工具链（lex2→parse2→codegen2→asm2）编译执行迷你语言源码。"""
    import io as _io
    from hj import api
    from hj.vm import VM
    imgs = _selfhost_images()
    lx = api.run_assembly(imgs["boot-lex2.hj"], input_bytes=bytes([len(src) & 255, len(src) >> 8]) + src.encode()).encode("latin-1")
    mid = api.run_assembly(imgs["boot-parse2.hj"], input_bytes=bytes([len(lx) & 255, len(lx) >> 8]) + lx).encode("latin-1")
    out = api.run_assembly(imgs["boot-codegen2.hj"], input_bytes=mid).encode("latin-1")
    pool, rest = split_pool(out)
    raw = api.run_assembly(imgs["boot-asm2.hj"], input_bytes=rest).encode("latin-1")
    words = [int.from_bytes(raw[i:i + 4], "little") for i in range(0, len(raw), 4)]
    image = api.Assembly(words=words, pool=pool, labels={}, entry=None)
    buf = _io.StringIO()
    VM(image).run(buf)
    return buf.getvalue()


def astof(src: str) -> bytes:
    """返回剥掉元数据段后的 AST 字节（供断言用）。"""
    from hj import api
    imgs = _selfhost_images()
    lx = api.run_assembly(imgs["boot-lex2.hj"], input_bytes=bytes([len(src) & 255, len(src) >> 8]) + src.encode()).encode("latin-1")
    mid = api.run_assembly(imgs["boot-parse2.hj"], input_bytes=bytes([len(lx) & 255, len(lx) >> 8]) + lx).encode("latin-1")
    _pool, rest = split_pool(mid)
    return rest
