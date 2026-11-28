"""Unihan 数据：笔画数（kTotalStrokes）与部首笔画（kRSUnicode）。

**这是笔画数的独立外部信号，但不是《通用规范汉字表》的口径**。实测 8105 字中两者有
312 字不同（多为 Unihan 比规范字表多 1 画，如 及/之/巨/瓦）。项目内以字表自带笔画为准
（它同时决定同一级内的笔画序），Unihan 只作第二信号与差异记录，不覆盖官方值。

**本模块算不出笔画切分**：字体轮廓把相连的笔画并成一个闭合区域，所以"这个字几笔"只能来自
字典数据；Unihan 是机器可读、带版本、可校验的那一份。
"""

from __future__ import annotations

import hashlib
from pathlib import Path

from ..errors import HJError

DEFAULT_DIR = Path("data/unihan")


def _path(name: str, root: Path | None = None) -> Path:
    root = root or DEFAULT_DIR
    return root / name


def file_digest(path: str | Path) -> str:
    h = hashlib.sha256()
    with Path(path).open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return "sha256:" + h.hexdigest()


def load_total_strokes(path: str | Path | None = None) -> dict[str, int]:
    """U+XXXX kTotalStrokes N → {字: N}。多值取第一个（G 源优先，Unicode 的惯例）。"""
    path = Path(path) if path else _path("Unihan_IRGSources.txt")
    if not path.exists():
        raise HJError(f"Unihan 数据不存在: {path}（应从 unicode.org 下载 Unihan.zip 解压）")
    out: dict[str, int] = {}
    with path.open(encoding="utf-8") as fh:
        for line in fh:
            if line.startswith("#") or "\tkTotalStrokes\t" not in line:
                continue
            code, _, value = line.rstrip("\n").split("\t")
            try:
                out[chr(int(code[2:], 16))] = int(value.split()[0])
            except ValueError:
                continue
    if not out:
        raise HJError(f"{path} 里没有 kTotalStrokes 记录")
    return out


def load_radical_stroke(path: str | Path | None = None) -> dict[str, tuple[int, int]]:
    """kRSUnicode "85.8" → {字: (部首号, 剩余笔画)}。

    Unicode 18 起 kRSUnicode 在 Unihan_IRGSources.txt（RadicalStrokeCounts 只剩日文 Adobe 字段）。

    **撇号形式**：Unihan 把「部首为简化形/繁体形变体」的字写成 `183'.0`（如 飞、马、门）。
    撇号属于部首号的一部分，去掉撇号后照常取号；早先的实现先 `split("'")` 再去 `split(".")`，
    会把这类记录整条丢掉（8105 里曾因此缺 1225 个部首）。实测全库带撇号记录 3835 条。
    """
    path = Path(path) if path else _path("Unihan_IRGSources.txt")
    if not path.exists():
        raise HJError(f"Unihan 部首数据不存在: {path}")
    out: dict[str, tuple[int, int]] = {}
    with path.open(encoding="utf-8") as fh:
        for line in fh:
            if line.startswith("#") or "\tkRSUnicode\t" not in line:
                continue
            parts = line.rstrip("\n").split("\t")
            if len(parts) != 3:
                continue
            code, _, value = parts
            head = value.split()[0]
            radical_part, sep, extra_part = head.partition(".")
            if not sep:
                continue
            try:
                radical = int(radical_part.rstrip("'"))
                extra = int(extra_part)
            except ValueError:
                continue
            out[chr(int(code[2:], 16))] = (radical, extra)
    return out
