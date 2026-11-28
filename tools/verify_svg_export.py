"""SVG 表导出自证：把写出的表读回来，与字体重新提取的轮廓逐段比对。

    python tools/verify_svg_export.py build/out/level1.svg
    python tools/verify_svg_export.py build/out/*.svg --tolerance 1e-6

只做一件事：**证明写出去的东西一笔没丢**。比对口径是"段"（M/L/Q/C/Z 各自带点），
不是字符串——坐标写成 17 位有效数字，读回后逐点比较，容差默认 1e-6。

`<svg>` 上的 `data-font` 记录了导出用的字体；换字体后重导再比会全体不等，
所以本工具**按元数据里的字体**重新提取，而不是按当前默认字体。
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path
from xml.etree import ElementTree as ET

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from hj.errors import HJError  # noqa: E402
from hj.glyphs import exchange, outline  # noqa: E402

SVG_NS = {"svg": "http://www.w3.org/2000/svg"}


def _font_by_name(name: str) -> Path | None:
    import os

    for base in (Path(os.environ.get("WINDIR", r"C:\Windows")) / "Fonts",
                 Path(os.environ.get("LOCALAPPDATA", "")) / "Microsoft/Windows/Fonts"):
        candidate = base / name
        if candidate.exists():
            return candidate
    return None


def verify(path: Path, tolerance: float) -> dict:
    if not path.exists():
        raise HJError(f"文件不存在: {path}")
    root = ET.parse(str(path)).getroot()
    font_name = root.get("data-font") or ""
    declared_count = root.get("data-count")
    chars = [n.get("data-char") for n in root.findall(".//svg:path", SVG_NS)]
    chars = [c for c in chars if c]

    font_path = _font_by_name(font_name) if font_name else None
    if font_path is None:
        raise HJError(
            f"{path.name} 的 data-font=「{font_name}」找不到对应字体；"
            "换机器后请用同一字体重导，或指定 HJ_FONT 目录"
        )

    back = exchange.read_svg_segments(path)
    font = outline.open_font(font_path)
    bad: list[dict] = []
    checked = 0
    for ch in chars:
        fresh = outline.extract(font, ch)
        if fresh is None:
            bad.append({"char": ch, "why": "字体里没有这个字"})
            continue
        mine = fresh.to_segments()
        theirs = back.get(ch)
        if theirs is None:
            bad.append({"char": ch, "why": "读回缺这条路径"})
            continue
        if len(theirs) != len(mine):
            bad.append({"char": ch, "why": f"段数 {len(theirs)} ≠ {len(mine)}"})
            continue
        diff = None
        for got, want in zip(theirs, mine):
            if got[0] != want[0] or len(got[1]) != len(want[1]):
                diff = f"命令/点数不同 {got[0]} vs {want[0]}"
                break
            for pg, pw in zip(got[1], want[1]):
                if abs(pg[0] - pw[0]) > tolerance or abs(pg[1] - pw[1]) > tolerance:
                    diff = f"坐标偏差 > {tolerance}"
                    break
            if diff:
                break
        if diff:
            bad.append({"char": ch, "why": diff})
        else:
            checked += 1
    font.close()

    return {
        "file": str(path),
        "font": font_name,
        "declared_count": int(declared_count) if declared_count else None,
        "paths": len(chars),
        "verified": checked,
        "bad": bad,
    }


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("paths", nargs="+", help="SVG 文件（可用通配符由 shell 展开）")
    ap.add_argument("--tolerance", type=float, default=1e-6, help="坐标容差，默认 1e-6")
    args = ap.parse_args()

    failed = 0
    for raw in args.paths:
        path = Path(raw)
        r = verify(path, args.tolerance)
        status = "OK" if not r["bad"] else f"FAIL({len(r['bad'])})"
        print(
            f"{path.name:20s} {status:10s} 路径 {r['paths']:5d}  逐段一致 {r['verified']:5d}"
            f"  字体 {r['font']}"
        )
        if r["declared_count"] is not None and r["declared_count"] != r["paths"]:
            print(f"  ！data-count={r['declared_count']} 与实际路径数 {r['paths']} 不符")
            failed += 1
        for b in r["bad"][:10]:
            print(f"  {b['char']}：{b['why']}")
        if r["bad"]:
            failed += 1
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
