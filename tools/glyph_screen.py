"""字形筛查（自动校对的可用部分）。

对每个格子计算「扫描字形 vs 字表期望字（宋体渲染）」的灰度归一化相关（含尺度/位移搜索），
输出 JSONL：{n, char, score}。低分格子需要人工复核。

实测性能（4616 个已人工核对格为标定集）：
- 随机错字：阈值 0.40 时误判 1.7%，正确字保留 92%
- 形近错字（己/已/巳、未/末、戍/戌/戊…）：阈值 0.40 时 88% 会被放过
⇒ 本工具能筛「整字写错」，不能替代人眼识别形近字。

用法：python tools/glyph_screen.py 29 [阈值]
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont, ImageOps

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
sys.path.insert(0, str(ROOT / "src"))

FONT_PATH = r"C:\Windows\Fonts\simsun.ttc"
S = 64
_tpl: dict[str, np.ndarray] = {}


def gray_cell(img: Image.Image, box) -> np.ndarray:
    x, y, w, h = box
    win = img.crop((x + w + 2, y - 14, x + w + 88, y + h + 16)).convert("L")
    bb = ImageOps.invert(win).getbbox()
    if not bb:
        return np.zeros((S, S), np.float32)
    g = win.crop(bb).resize((S - 6, S - 6), Image.LANCZOS)
    cv = Image.new("L", (S, S), 255)
    cv.paste(g, (3, 3))
    return 1.0 - np.asarray(cv, np.float32) / 255.0


def gray_tpl(ch: str) -> np.ndarray:
    if ch in _tpl:
        return _tpl[ch]
    font = ImageFont.truetype(FONT_PATH, S)
    im = Image.new("L", (S * 2, S * 2), 255)
    ImageDraw.Draw(im).text((S // 2, S // 2), ch, font=font, fill=0, anchor="mm")
    ink = 255 - np.asarray(im, np.float32)
    ys, xs = np.where(ink > 100)
    if len(ys) == 0:
        arr = np.zeros((S, S), np.float32)
    else:
        sub = Image.fromarray((255 - ink).astype(np.uint8)).crop(
            (xs.min(), ys.min(), xs.max() + 1, ys.max() + 1)).resize((S - 6, S - 6), Image.LANCZOS)
        cv = Image.new("L", (S, S), 255)
        cv.paste(sub, (3, 3))
        arr = 1.0 - np.asarray(cv, np.float32) / 255.0
    _tpl[ch] = arr
    return arr


def ncc(a: np.ndarray, b: np.ndarray, shift: int = 5, scales=(0.92, 1.0, 1.08)) -> float:
    best = -1.0
    for sc in scales:
        bb = np.asarray(Image.fromarray((b * 255).astype(np.uint8)).resize(
            (max(1, int(S * sc)), max(1, int(S * sc))), Image.LANCZOS), np.float32) / 255.0
        for dy in range(-shift, shift + 1, 2):
            for dx in range(-shift, shift + 1, 2):
                canvas = np.zeros((S, S), np.float32)
                y0, x0 = (S - bb.shape[0]) // 2 + dy, (S - bb.shape[1]) // 2 + dx
                ys, ye = max(0, y0), min(S, y0 + bb.shape[0])
                xs, xe = max(0, x0), min(S, x0 + bb.shape[1])
                if ys >= ye or xs >= xe:
                    continue
                canvas[ys:ye, xs:xe] = bb[ys - y0:ye - y0, xs - x0:xe - x0]
                va, vb = a - a.mean(), canvas - canvas.mean()
                den = np.sqrt((va * va).sum() * (vb * vb).sum())
                if den:
                    best = max(best, float((va * vb).sum() / den))
    return best


def main() -> int:
    from glyph_check import ocr_boxes, page_range, table_rows

    page = int(sys.argv[1])
    th = float(sys.argv[2]) if len(sys.argv) > 2 else 0.40
    img = Image.open(ROOT / f"build/verify/p{page:03d}.png")
    boxes = ocr_boxes(page)
    rows = table_rows()
    start, end = page_range(page)
    out = []
    low = []
    for n in range(start, end + 1):
        if n not in boxes:
            continue
        ch = rows[n - 1]["char"]
        score = round(ncc(gray_cell(img, boxes[n]), gray_tpl(ch)), 4)
        out.append({"n": n, "char": ch, "score": score})
        if score < th:
            low.append((n, ch, score))
    path = ROOT / f"build/verify/screen_p{page:03d}.jsonl"
    path.write_text("\n".join(json.dumps(r, ensure_ascii=False) for r in out) + "\n", encoding="utf-8")
    print(f"第 {page} 页：{len(out)} 格，低于阈值 {th} 的 {len(low)} 格")
    for n, ch, s in low[:20]:
        print(f"   {n} {ch} {s}")
    print(f"写出 {path.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())