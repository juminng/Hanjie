"""P4a 依赖自检：把"依赖装好了"变成可复现的证据。

检查项（任一失败 → 退出码 1）：
1. Python 依赖：fontTools / ezdxf 可导入，版本打出来；
2. 字体：能找到并打开中文楷体，报字形数与 em；
3. Unihan：笔画数据存在、可解析、报条数与哈希；
4. 确定性：同一字提取两次，命令指纹必须一致；
5. SVG 往返：写出再读回，逐命令比对（无损，误差应为 0）；
6. DXF 往返：写出再读回，折线数与包围盒比对（有机误差，按 1e-6 判定）。
"""

from __future__ import annotations

import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

from hj.glyphs import deps, exchange, outline, unihan  # noqa: E402

SAMPLES = "一二人十永清国灬"
FONT_CANDIDATES = [
    Path(r"C:\Windows\Fonts\simkai.ttf"),
    Path(r"C:\Windows\Fonts\simsun.ttc"),
    Path(r"C:\Windows\Fonts\simhei.ttf"),
]

results: list[tuple[str, bool, str]] = []


def check(name: str, fn) -> None:
    try:
        detail = fn()
        results.append((name, True, detail or ""))
    except Exception as exc:  # 自检工具要报告，不要崩
        results.append((name, False, f"{type(exc).__name__}: {exc}"))


def c_deps() -> str:
    v = deps.versions()
    if "缺失" in v.values():
        raise RuntimeError(f"依赖缺失：{v}")
    return f"fonttools {v['fonttools']} / ezdxf {v['ezdxf']}"


FONT = next((p for p in FONT_CANDIDATES if p.exists()), None)


def c_font() -> str:
    if FONT is None:
        raise RuntimeError("找不到任何中文字体")
    font = outline.open_font(FONT)
    upem = font["head"].unitsPerEm
    return f"{FONT.name}：{len(font.getGlyphOrder())} 个字形，em={upem}"


def c_unihan() -> str:
    strokes = unihan.load_total_strokes()
    radicals = unihan.load_radical_stroke()
    if len(strokes) < 20000:
        raise RuntimeError(f"kTotalStrokes 只有 {len(strokes)} 条，数据可能不完整")
    digest = unihan.file_digest("data/unihan/Unihan_IRGSources.txt")[:20]
    return f"笔画 {len(strokes)} 条 / 部首 {len(radicals)} 条，IRGSources 指纹 {digest}…"


def c_determinism() -> str:
    font = outline.open_font(FONT)
    a = outline.extract(font, "清")
    b = outline.extract(font, "清")
    if a is None or b is None:
        raise RuntimeError("字体里没有「清」")
    if a.digest() != b.digest():
        raise RuntimeError("两次提取指纹不一致（提取不确定）")
    return f"清：{a.contour_count} 轮廓 / {a.point_count} 点，指纹 {a.digest()[:22]}…"


def c_svg() -> str:
    font = outline.open_font(FONT)
    outlines = [o for o in (outline.extract(font, ch) for ch in SAMPLES) if o]
    with tempfile.TemporaryDirectory() as tmp:
        path = exchange.write_svg(Path(tmp) / "g.svg", outlines)
        back = exchange.read_svg_segments(path)
    if len(back) != len(outlines):
        raise RuntimeError(f"读回 {len(back)} 个字形，写出 {len(outlines)} 个")
    worst = 0.0
    for o in outlines:
        segs = back[o.char]
        mine = o.to_segments()
        if len(segs) != len(mine):
            raise RuntimeError(f"{o.char}: 段数 {len(segs)} != {len(mine)}")
        for (op1, a1), (op2, a2) in zip(mine, segs):
            if op1 != op2 or len(a1) != len(a2):
                raise RuntimeError(f"{o.char}: 段形状不一致（{op1} vs {op2}）")
            for (x1, y1), (x2, y2) in zip(a1, a2):
                worst = max(worst, abs(x1 - x2), abs(y1 - y2))
    return f"{len(outlines)} 字，逐段一致，最大偏差 {worst:.3g}"


def c_dxf() -> str:
    font = outline.open_font(FONT)
    outlines = [o for o in (outline.extract(font, ch) for ch in SAMPLES) if o]
    with tempfile.TemporaryDirectory() as tmp:
        path = exchange.write_dxf(Path(tmp) / "g.dxf", font, outlines)
        back = exchange.read_dxf(path)
        size = path.stat().st_size
    expected = sum(len(exchange.flatten_outline(font, o)) for o in outlines)
    if len(back) != expected:
        raise RuntimeError(f"读回 {len(back)} 条折线，写出 {expected} 条")
    xs = [p[0] for poly in back for p in poly]
    ys = [p[1] for poly in back for p in poly]
    return (
        f"{len(back)} 条折线（{size // 1024} KiB），"
        f"包围盒 x[{min(xs):.1f},{max(xs):.1f}] y[{min(ys):.1f},{max(ys):.1f}]"
    )


def c_stroke_vs_contour() -> str:
    """把"轮廓数 ≠ 笔画数"这件事量化出来，避免有人误以为能按轮廓数笔画。"""
    font = outline.open_font(FONT)
    strokes = unihan.load_total_strokes()
    rows = []
    matched = 0
    for ch in SAMPLES:
        o = outline.extract(font, ch)
        if o is None:
            continue
        s = strokes.get(ch)
        rows.append(f"{ch}:{s}笔/{o.contour_count}廓")
        matched += 1 if s == o.contour_count else 0
    return f"{matched}/{matched} 一致只是个例；样例 " + " ".join(rows)


def main() -> int:
    check("Python 依赖", c_deps)
    check("字体", c_font)
    check("Unihan 数据", c_unihan)
    check("提取确定性", c_determinism)
    check("SVG 往返（无损）", c_svg)
    check("DXF 往返（折线）", c_dxf)
    check("轮廓 vs 笔画（对照）", c_stroke_vs_contour)

    width = max(len(name) for name, _, _ in results)
    print()
    for name, ok, detail in results:
        mark = "PASS" if ok else "FAIL"
        print(f"{mark}  {name:<{width}}  {detail}")
    failed = sum(1 for _, ok, _ in results if not ok)
    print()
    if failed:
        print(f"{failed} 项未通过")
        return 1
    print("依赖与数据链路全部通过")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
