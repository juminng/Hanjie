"""字体覆盖率报告：8105 字在某个字体里到底能画出多少。

    python tools/glyph_coverage.py                      # 默认探 Windows 自带几种字体
    python tools/glyph_coverage.py --font D:/fonts/src.ttf
    python tools/glyph_coverage.py --json

判定用 `cmap`（字有没有映射），不是"画出来好不好看"。缺字按级别列出前 30 个，便于判断
是哪一段缺（基本区 / 扩展 B–E）。
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

from hj.errors import HJError  # noqa: E402
from hj.glyphs import deps, index as IDX  # noqa: E402

DEFAULT_FONTS = ("simkai.ttf", "simsun.ttc", "simsunb.ttf", "msyh.ttc", "simhei.ttf")


def _font_paths() -> list[Path]:
    import os

    windir = Path(os.environ.get("WINDIR", r"C:\Windows"))
    return [windir / "Fonts" / name for name in DEFAULT_FONTS]


def coverage(font_path: str | Path, entries: list[IDX.Entry]) -> dict:
    deps.ensure_path()
    from fontTools.ttLib import TTFont

    path = Path(font_path)
    if not path.exists():
        raise HJError(f"字体不存在: {path}")
    try:
        font = TTFont(str(path), fontNumber=0)
    except Exception as exc:
        raise HJError(f"打不开字体 {path.name}: {exc}") from None
    try:
        cmap: set[int] = set()
        for table in font["cmap"].tables:
            cmap |= set(table.cmap.keys())
    finally:
        font.close()

    per_level: dict[int, dict] = {}
    missing: list[IDX.Entry] = []
    for e in entries:
        bucket = per_level.setdefault(e.level, {"total": 0, "covered": 0})
        bucket["total"] += 1
        if ord(e.char) in cmap:
            bucket["covered"] += 1
        else:
            missing.append(e)

    return {
        "font": str(path),
        "name": path.name,
        "total": len(entries),
        "covered": len(entries) - len(missing),
        "missing": len(missing),
        "per_level": per_level,
        "missing_sample": [
            {"ord": e.ord, "char": e.char, "code": e.code, "level": e.level} for e in missing[:30]
        ],
    }


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--font", action="append", help="字体路径，可重复")
    ap.add_argument("--json", action="store_true", help="以 JSON 输出")
    args = ap.parse_args()

    idx = IDX.load()
    fonts = [Path(p) for p in args.font] if args.font else _font_paths()
    reports = []
    for font in fonts:
        if not font.exists():
            if args.font:
                raise HJError(f"字体不存在: {font}")
            continue
        reports.append(coverage(font, idx.entries))
    if not reports:
        raise HJError("没有可检查的字体；用 --font 指定")

    if args.json:
        print(json.dumps(reports, ensure_ascii=False, indent=2))
        return 0

    for r in reports:
        print(f"{r['name']:14s} 覆盖 {r['covered']:5d}/{r['total']}  缺 {r['missing']:4d}")
        for lv in sorted(r["per_level"]):
            b = r["per_level"][lv]
            print(f"  {'一二三'[lv - 1]}级 {b['covered']:5d}/{b['total']:5d}")
        if r["missing_sample"]:
            sample = "".join(m["char"] for m in r["missing_sample"][:20])
            print(f"  缺字样例：{sample}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
