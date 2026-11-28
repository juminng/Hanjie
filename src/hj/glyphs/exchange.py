"""SVG / DXF 交换：把轮廓写成文件，再读回来自证"一笔一划没丢"。

- **SVG 是无损的**：写 path 的 `d`，用 fontTools 的 `parse_path` 读回，逐命令比对；
- **DXF 是有损的**：LWPOLYLINE 只有折线，曲线按 16 段离散，只比对端点/包围盒/点数。
  这一点写进 `spec/glyphs.md`，不假装 DXF 能还原贝塞尔。
"""

from __future__ import annotations

import json
from pathlib import Path

from ..errors import HJError
from . import deps
from .outline import Outline, Point, commands_to_segments

DXF_STEPS = 16


def _num(value: float) -> str:
    """17 位有效数字：浮点在文本里无损往返。"""
    return format(value, ".17g")


def write_svg(path: str | Path, outlines: list[Outline], title: str = "HanJie glyphs") -> Path:
    path = Path(path)
    if not outlines:
        raise HJError("没有可写出的字形")
    upem = outlines[0].upem
    parts = [
        '<?xml version="1.0" encoding="UTF-8"?>',
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {upem} {upem}" width="{upem}" height="{upem}">',
        f"<title>{title}</title>",
    ]
    for outline in outlines:
        parts.append(
            f'<path id="u{ord(outline.char):04X}" data-char="{outline.char}" '
            f'data-glyph="{outline.glyph_name}" d="{outline.to_svg_path()}" '
            f'fill="black" fill-rule="nonzero"/>'
        )
    parts.append("</svg>")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(parts) + "\n", encoding="utf-8")
    return path


def write_svg_sheet(
    path: str | Path,
    outlines: list[Outline],
    cols: int = 6,
    title: str = "HanJie glyph sheet",
    font_name: str | None = None,
) -> Path:
    """多字成表：每字占一格，格内平移，互不重叠。

    `write_svg` 把多个字画在同一个 1000×1000 视口里会**互相叠住**，只适合单字；
    成批复核（`hj glyph --svg`）要用本函数。每格用 `<g transform>` 平移，`d` 仍是
    字体原始坐标，所以单字路径与 `write_svg` 逐字节一致，读回比对不受影响。

    **溯源元数据**：`<svg>` 上写 `data-font` / `data-upem` / `data-count`，
    否则事后无法知道这张表是哪个字体、多少字导出的（换字体后读回比对会全体不等，
    却分不清是"导出坏了"还是"字体换了"）。
    """
    path = Path(path)
    if not outlines:
        raise HJError("没有可写出的字形")
    if cols < 1:
        raise HJError(f"列数必须 ≥ 1，收到 {cols}")
    upem = outlines[0].upem
    rows = (len(outlines) + cols - 1) // cols
    width, height = upem * cols, upem * rows
    parts = [
        '<?xml version="1.0" encoding="UTF-8"?>',
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {height}" '
        f'width="{width}" height="{height}" '
        f'data-font="{font_name or ""}" data-upem="{upem}" data-count="{len(outlines)}">',
        f"<title>{title}</title>",
    ]
    for i, outline in enumerate(outlines):
        col, row = i % cols, i // cols
        parts.append(f'<g transform="translate({col * upem} {row * upem})">')
        parts.append(
            f'<path id="u{ord(outline.char):04X}" data-char="{outline.char}" '
            f'data-glyph="{outline.glyph_name}" d="{outline.to_svg_path()}" '
            f'fill="black" fill-rule="nonzero"/>'
        )
        parts.append("</g>")
    parts.append("</svg>")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(parts) + "\n", encoding="utf-8")
    return path


def read_svg_commands(path: str | Path) -> dict[str, list[tuple[str, tuple[Point, ...]]]]:
    """把 SVG 读回成命令列表（沿 X 轴镜像回来，与字体坐标同向）。"""
    from xml.etree import ElementTree as ET

    deps.ensure_path()  # 必须在 import fontTools 之前：依赖装在隔离目录
    from fontTools.pens.recordingPen import RecordingPen
    from fontTools.svgLib.path import parse_path

    tree = ET.parse(str(path))
    ns = {"svg": "http://www.w3.org/2000/svg"}
    out: dict[str, list[tuple[str, tuple[Point, ...]]]] = {}
    for node in tree.getroot().findall(".//svg:path", ns):
        char = node.get("data-char")
        pen = RecordingPen()
        parse_path(node.get("d", ""), pen)
        # 写出时做了 Y 翻转，这里翻回来
        commands = [
            (op, tuple((x, -y) for x, y in args)) for op, args in pen.value
        ]
        out[char] = commands
    return out


def flatten_outline(font, outline: Outline) -> list[list[Point]]:
    """把 Outline 离散成折线；用字形名从字体重新取路径。"""
    from fontTools.pens.basePen import BasePen

    steps = DXF_STEPS
    polylines: list[list[Point]] = []

    class Pen(BasePen):
        def __init__(self, glyphSet):
            super().__init__(glyphSet)
            self.cur: list[Point] = []

        def _moveTo(self, pt):
            self.cur = [pt]

        def _lineTo(self, pt):
            self.cur.append(pt)

        def _curveToOne(self, p1, p2, p3):
            p0 = self.cur[-1]
            for i in range(1, steps + 1):
                t = i / steps
                u = 1 - t
                self.cur.append(
                    (
                        u**3 * p0[0] + 3 * u * u * t * p1[0] + 3 * u * t * t * p2[0] + t**3 * p3[0],
                        u**3 * p0[1] + 3 * u * u * t * p1[1] + 3 * u * t * t * p2[1] + t**3 * p3[1],
                    )
                )

        def _qCurveToOne(self, p1, p2):
            p0 = self.cur[-1]
            for i in range(1, steps + 1):
                t = i / steps
                u = 1 - t
                self.cur.append(
                    (
                        u * u * p0[0] + 2 * u * t * p1[0] + t * t * p2[0],
                        u * u * p0[1] + 2 * u * t * p1[1] + t * t * p2[1],
                    )
                )

        def _closePath(self):
            if self.cur:
                self.cur.append(self.cur[0])
                polylines.append(list(self.cur))
                self.cur = []

        def _endPath(self):
            if self.cur:
                polylines.append(list(self.cur))
                self.cur = []

    pen = Pen(font.getGlyphSet())
    font.getGlyphSet()[outline.glyph_name].draw(pen)
    return polylines


def read_svg_segments(path: str | Path) -> dict[str, list[tuple[str, tuple[Point, ...]]]]:
    """读回 SVG 并展开成"一段一条"，与写出侧同一口径。"""
    out: dict[str, list[tuple[str, tuple[Point, ...]]]] = {}
    for char, commands in read_svg_commands(path).items():
        out[char] = commands_to_segments(commands)
    return out


def write_dxf(path: str | Path, font, outlines: list[Outline], layer: str = "HANJIE") -> Path:
    ezdxf = deps.ezdxf_mod()
    doc = ezdxf.new("R2010", setup=True)
    if layer not in doc.layers:
        doc.layers.add(layer)
    msp = doc.modelspace()
    for outline in outlines:
        for polyline in flatten_outline(font, outline):
            msp.add_lwpolyline(
                polyline,
                close=True,
                dxfattribs={"layer": layer, "color": 7},
            )
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    doc.saveas(str(path))
    return path


def glyph_layer_name(char: str) -> str:
    """每个字一个图层：`HJ-U+8299`。ASCII 安全，且回读时能认出折线属于哪个字。"""
    return f"HJ-U+{ord(char):04X}"


def write_dxf_sheet(
    path: str | Path,
    font,
    outlines: list[Outline],
    cols: int = 6,
    font_name: str | None = None,
) -> Path:
    """多字成表的 DXF：每字一格平移，并且**每字一个图层**。

    原来的 `write_dxf` 把多个字全画在原点——多字时叠成一团，而且回读时分不清折线属于哪个字
    （实测：2 字导出后 12 条折线无任何归属信息）。本函数按网格平移 + 一字一图层，
    代价是图层数等于字数（DXF 上限远高于 8105，够用）。
    """
    ezdxf = deps.ezdxf_mod()
    if not outlines:
        raise HJError("没有可写出的字形")
    if cols < 1:
        raise HJError(f"列数必须 ≥ 1，收到 {cols}")
    upem = outlines[0].upem
    doc = ezdxf.new("R2010", setup=True)
    doc.header["$INSUNITS"] = 0
    msp = doc.modelspace()
    layout: dict[str, list[int]] = {}
    for i, outline in enumerate(outlines):
        col, row = i % cols, i // cols
        dx, dy = col * upem, -row * upem  # DXF 的 Y 轴向上，行往下排要取负
        layer = glyph_layer_name(outline.char)
        layout[layer] = [col, row]
        if layer not in doc.layers:
            doc.layers.add(layer)
        for polyline in flatten_outline(font, outline):
            msp.add_lwpolyline(
                [(x + dx, y + dy) for x, y in polyline],
                close=True,
                dxfattribs={"layer": layer, "color": 7},
            )
    if font_name:
        doc.header.custom_vars.append("HJ_FONT", font_name)
    doc.header.custom_vars.append("HJ_UPEM", str(upem))
    doc.header.custom_vars.append("HJ_COUNT", str(len(outlines)))
    doc.header.custom_vars.append("HJ_COLS", str(cols))
    # 布局表：让自证工具能算出**精确**平移量，而不是用包围盒对齐去猜
    doc.header.custom_vars.append("HJ_LAYOUT", json.dumps(layout, ensure_ascii=False))
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    doc.saveas(str(path))
    return path


def read_dxf_by_layer(path: str | Path) -> dict[str, list[list[Point]]]:
    """读回 DXF，按图层分组：{'HJ-U+8299': [折线, ...]}。"""
    ezdxf = deps.ezdxf_mod()
    doc = ezdxf.readfile(str(path))
    out: dict[str, list[list[Point]]] = {}
    for entity in doc.modelspace().query("LWPOLYLINE"):
        char_layer = entity.dxf.layer
        if not char_layer.startswith("HJ-U+"):
            continue
        out.setdefault(char_layer, []).append(
            [(float(x), float(y)) for x, y in entity.get_points("xy")]
        )
    return out


def read_dxf(path: str | Path) -> list[list[Point]]:
    ezdxf = deps.ezdxf_mod()
    doc = ezdxf.readfile(str(path))
    msp = doc.modelspace()
    out: list[list[Point]] = []
    for entity in msp.query("LWPOLYLINE"):
        out.append([(float(x), float(y)) for x, y in entity.get_points("xy")])
    return out
