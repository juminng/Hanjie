"""字形自动核对（标定 + 判别）。

思路：
- 用编号的 OCR bbox 定位格子，在编号右侧开窗，取墨迹包围盒作为字形；
- 与字表期望字的宋体渲染模板做「带位移搜索的 IoU」；
- 同时与若干干扰字（同页其它字）比较，取最大干扰分；
- 余量 = 期望分 - 最大干扰分，用已人工核对的页面标定阈值。

用法：
  python tools/glyph_check.py calibrate 8 9 10 11 12
  python tools/glyph_check.py check 29
"""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont, ImageOps

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

FONT = r"C:\Windows\Fonts\simsun.ttc"
SIZE = 64
PAD = 8
SHIFT = 3
VERIFY = ROOT / "data/glyphs/verify_pages.jsonl"

sys.path.insert(0, str(ROOT / "tools"))
from verify_page import page_range  # noqa: E402


def table_rows() -> list[dict]:
    data = json.loads((ROOT / "data/glyphs/table_8105.json").read_text(encoding="utf-8"))
    return [r for k in ("1", "2", "3") for r in data["levels"][k]]


def ocr_boxes(page: int) -> dict[int, tuple[int, int, int, int]]:
    cache = ROOT / f"build/verify/boxes_p{page:03d}.json"
    if cache.exists():
        raw = json.loads(cache.read_text(encoding="utf-8"))
        return {int(k): tuple(v) for k, v in raw.items()}
    png = ROOT / f"build/verify/p{page:03d}.png"
    if not png.exists():
        raise SystemExit(f"缺少页面图 {png}")
    res = subprocess.run(
        ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File",
         str(ROOT / "tools" / "windows_ocr.ps1"), "-ImagePath", str(png.resolve())],
        capture_output=True, text=True, encoding="utf-8",
    )
    boxes: dict[int, tuple[int, int, int, int]] = {}
    for line in res.stdout.splitlines():
        p = line.split("\t")
        if len(p) == 5 and p[0].isdigit() and len(p[0]) == 4:
            boxes[int(p[0])] = tuple(int(v) for v in p[1:])
    cache.write_text(json.dumps({str(k): list(v) for k, v in boxes.items()}), encoding="utf-8")
    return boxes


def norm_cell(img: Image.Image, box: tuple[int, int, int, int]) -> np.ndarray:
    """取编号右侧的字形，归一到 SIZE×SIZE 的二值图。"""
    x, y, w, h = box
    window = img.crop((x + w + 2, y - 14, x + w + 88, y + h + 16)).convert("L")
    ink = ImageOps.invert(window)
    bb = ink.getbbox()
    if not bb:
        return np.zeros((SIZE, SIZE), dtype=bool)
    glyph = window.crop(bb)
    s = (SIZE - PAD) / max(glyph.size)
    glyph = glyph.resize((max(1, int(glyph.size[0] * s)), max(1, int(glyph.size[1] * s))), Image.LANCZOS)
    canvas = Image.new("L", (SIZE, SIZE), 255)
    canvas.paste(glyph, ((SIZE - glyph.size[0]) // 2, (SIZE - glyph.size[1]) // 2))
    return np.asarray(canvas) < 128


_templates: dict[str, np.ndarray] = {}


def template(ch: str) -> np.ndarray:
    """宋体渲染的单字掩膜（ink=True），裁到墨迹后居中缩放到 SIZE。"""
    if ch in _templates:
        return _templates[ch]
    font = ImageFont.truetype(FONT, SIZE)
    im = Image.new("L", (SIZE * 2, SIZE * 2), 255)
    ImageDraw.Draw(im).text((SIZE // 2, SIZE // 2), ch, font=font, fill=0, anchor="mm")
    ink = np.asarray(im) < 128
    ys, xs = np.where(ink)
    if len(ys) == 0:
        arr = np.zeros((SIZE, SIZE), dtype=bool)
    else:
        sub = ink[ys.min():ys.max() + 1, xs.min():xs.max() + 1]
        h, w = sub.shape
        s = (SIZE - PAD) / max(h, w)
        small = Image.fromarray(sub.astype(np.uint8) * 255).resize(
            (max(1, int(w * s)), max(1, int(h * s))), Image.LANCZOS)
        m = np.asarray(small) > 128
        arr = np.zeros((SIZE, SIZE), dtype=bool)
        y0, x0 = (SIZE - m.shape[0]) // 2, (SIZE - m.shape[1]) // 2
        arr[y0:y0 + m.shape[0], x0:x0 + m.shape[1]] = m
    _templates[ch] = arr
    return arr

def iou_shift(a: np.ndarray, b: np.ndarray) -> float:
    best = 0.0
    for dy in range(-SHIFT, SHIFT + 1):
        for dx in range(-SHIFT, SHIFT + 1):
            bs = np.roll(np.roll(b, dy, axis=0), dx, axis=1)
            inter = np.logical_and(a, bs).sum()
            union = np.logical_or(a, bs).sum()
            if union:
                best = max(best, inter / union)
    return best


def collect(pages: list[int]) -> list[tuple[int, np.ndarray, str]]:
    rows = table_rows()
    out = []
    for page in pages:
        png = ROOT / f"build/verify/p{page:03d}.png"
        img = Image.open(png)
        boxes = ocr_boxes(page)
        start, end = page_range(page)
        for n in range(start, end + 1):
            if n not in boxes:
                continue
            out.append((n, norm_cell(img, boxes[n]), rows[n - 1]["char"]))
    return out


def calibrate(pages: list[int]) -> None:
    data = collect(pages)
    print(f"样本 {len(data)} 格（第 {pages[0]}–{pages[-1]} 页）")
    rng = np.random.default_rng(0)
    all_chars = list({c for _, _, c in data})
    margins, exp_scores = [], []
    for n, cell, ch in data:
        exp = iou_shift(cell, template(ch))
        dist = 0.0
        for _ in range(6):
            other = all_chars[rng.integers(len(all_chars))]
            if other != ch:
                dist = max(dist, iou_shift(cell, template(other)))
        margins.append(exp - dist)
        exp_scores.append(exp)
    margins = np.array(margins)
    exp_scores = np.array(exp_scores)
    print(f"期望字 IoU：min {exp_scores.min():.3f} mean {exp_scores.mean():.3f} p05 {np.percentile(exp_scores,5):.3f}")
    print(f"余量：min {margins.min():.3f} mean {margins.mean():.3f} p05 {np.percentile(margins,5):.3f} p01 {np.percentile(margins,1):.3f}")
    print(f"余量 < 0 的格子数：{(margins < 0).sum()} / {len(margins)}")
    for th in (0.05, 0.10, 0.15, 0.20):
        print(f"  余量 < {th:.2f} 的比例：{(margins < th).mean():.3%}")


if __name__ == "__main__":
    cmd = sys.argv[1]
    pages = [int(x) for x in sys.argv[2:]]
    if cmd == "calibrate":
        calibrate(pages)
    else:
        raise SystemExit("用法: calibrate <页...>")
