"""DXF 自证：读回折线，按图层归到字，与字体重新离散的折线比结构、量误差。

    python tools/verify_dxf_export.py build/out/level3.dxf
    python tools/verify_dxf_export.py build/out/level3.dxf --tolerance 0.01

**DXF 是有损格式**（LWPOLYLINE 只有折线，曲线按 16 段离散），所以这里不假装"逐点无损"，
而是分开量三件事：

1. 结构：每个字的折线条数、每条折线的点数，与字体重新离散的结果**必须完全一致**；
2. 坐标：折线端点坐标必须完全一致（同一条离散代码路径，理论上应逐点相同）；
3. 误差：离散折线的包围盒 vs 真实曲线包围盒（`BoundsPen`）的最大偏差——这就是"有损"的量化。
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from hj.errors import HJError  # noqa: E402
from hj.glyphs import deps, exchange, outline  # noqa: E402


def _font_by_name(name: str) -> Path | None:
    import os

    # V1.0 起字体只随附在 data/fonts/；系统字体目录保留给升级前导出的旧 DXF 做核对
    bundled = ROOT / "data" / "fonts" / name
    if bundled.exists():
        return bundled
    for base in (
        Path(os.environ.get("WINDIR", r"C:\Windows")) / "Fonts",
        Path(os.environ.get("LOCALAPPDATA", "")) / "Microsoft/Windows/Fonts",
    ):
        candidate = base / name
        if candidate.exists():
            return candidate
    return None


def _bbox(points) -> tuple[float, float, float, float] | None:
    xs = [p[0] for p in points]
    ys = [p[1] for p in points]
    if not xs:
        return None
    return (min(xs), min(ys), max(xs), max(ys))


def verify(path: Path, tolerance: float, font_override: str | None) -> dict:
    if not path.exists():
        raise HJError(f"文件不存在: {path}")
    deps.ensure_path()
    ezdxf = deps.ezdxf_mod()
    doc = ezdxf.readfile(str(path))
    meta = {name: value for name, value in doc.header.custom_vars}
    font_name = font_override or meta.get("HJ_FONT", "")
    font_path = _font_by_name(Path(font_name).name) if font_name else None
    if font_path is None:
        raise HJError(f"找不到字体「{font_name}」；用 --font 指定")

    back = exchange.read_dxf_by_layer(path)
    font = outline.open_font(font_path)
    gs = font.getGlyphSet()
    from fontTools.pens.boundsPen import BoundsPen

    upem = float(meta.get("HJ_UPEM", 0) or 0)
    try:
        layout = json.loads(meta.get("HJ_LAYOUT", "{}"))
    except json.JSONDecodeError:
        layout = {}

    bad: list[dict] = []
    covered = 0
    worst_loss = 0.0
    worst_char = ""
    for layer, polylines in sorted(back.items()):
        char = chr(int(layer.split("+")[1], 16))
        fresh = outline.extract(font, char)
        if fresh is None:
            bad.append({"char": char, "why": "字体里没有这个字"})
            continue
        want = exchange.flatten_outline(font, fresh)
        if len(want) != len(polylines):
            bad.append({"char": char, "why": f"折线数 {len(polylines)} ≠ {len(want)}"})
            continue
        if [len(p) for p in want] != [len(p) for p in polylines]:
            bad.append({"char": char, "why": "折线点数不同"})
            continue

        # 平移量：优先用 DXF 里记录的布局表算**精确值**；没有才退回包围盒对齐
        if layer in layout and upem:
            col, row = layout[layer]
            shift = (col * upem, -row * upem)
        else:
            bw = _bbox([p for poly in want for p in poly])
            bp = _bbox([p for poly in polylines for p in poly])
            shift = (bp[0] - bw[0], bp[1] - bw[1]) if (bw and bp) else None
            if shift is not None and upem:
                for value in shift:
                    if abs(value / upem - round(value / upem)) > 1e-6:
                        bad.append({"char": char, "why": f"平移量 {value:.3f} 不是 upem 的整数倍"})
                        break
                else:
                    shift = shift
                if bad and bad[-1]["char"] == char:
                    continue

        if shift is not None:
            out_of_tol = False
            for poly_w, poly_b in zip(want, polylines):
                for (xw, yw), (xb, yb) in zip(poly_w, poly_b):
                    if abs((xw + shift[0]) - xb) > tolerance or abs((yw + shift[1]) - yb) > tolerance:
                        out_of_tol = True
                        break
                if out_of_tol:
                    break
            if out_of_tol:
                bad.append({"char": char, "why": f"折线坐标偏差 > {tolerance}"})
                continue
        # 有损量：离散折线包围盒 vs 真实曲线包围盒（不含网格平移）
        pen = BoundsPen(gs)
        gs[fresh.glyph_name].draw(pen)
        if pen.bounds and _bbox([p for poly in want for p in poly]):
            bb = _bbox([p for poly in want for p in poly])
            loss = max(abs(a - b) for a, b in zip(bb, pen.bounds))
            if loss > worst_loss:
                worst_loss, worst_char = loss, char
        covered += 1
    font.close()
    return {
        "file": str(path),
        "font": Path(font_name).name,
        "upem": meta.get("HJ_UPEM"),
        "declared_count": int(meta["HJ_COUNT"]) if "HJ_COUNT" in meta else None,
        "layers": len(back),
        "verified": covered,
        "bad": bad,
        "worst_loss": worst_loss,
        "worst_char": worst_char,
    }


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("paths", nargs="+")
    ap.add_argument("--tolerance", type=float, default=1e-9, help="折线坐标容差，默认 1e-9（同一离散路径应完全一致）")
    ap.add_argument("--font", help="覆盖 DXF 里记录的字名")
    args = ap.parse_args()

    failed = 0
    for raw in args.paths:
        r = verify(Path(raw), args.tolerance, args.font)
        status = "OK" if not r["bad"] else f"FAIL({len(r['bad'])})"
        print(
            f"{Path(r['file']).name:20s} {status:10s} 图层 {r['layers']:5d}  "
            f"结构+坐标一致 {r['verified']:5d}  字体 {r['font']}"
        )
        print(
            f"  曲线离散最大误差 {r['worst_loss']:.4f} 单位"
            f"（字「{r['worst_char']}」，upem={r['upem']}；DXF 本来就有损）"
        )
        if r["declared_count"] is not None and r["declared_count"] != r["layers"]:
            print(f"  ！HJ_COUNT={r['declared_count']} 与实际图层数 {r['layers']} 不符")
            failed += 1
        for b in r["bad"][:10]:
            print(f"  {b['char']}：{b['why']}")
        if r["bad"]:
            failed += 1
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
