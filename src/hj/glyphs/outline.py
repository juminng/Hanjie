"""字形提取：字体 → 规范化轮廓命令（P4a）。

**术语先说清**：本模块导出的是**轮廓（contour）**，不是**笔画（stroke）**。
两者不等价：汉字字形是填充区域，相接触的笔画会合并成一个轮廓。实测楷体里
「人」2 笔只有 1 个轮廓，「龘」48 笔只有 12 个轮廓。所以：

- **笔画数**来自 Unihan 的 `kTotalStrokes`（权威、可核对）；
- **轮廓**来自字体（几何精确、可往返校验）；
- 不宣称"从字体还原了笔画切分"——那需要笔顺/笔画数据集，字体轮廓里没有这个信息。

提取是**确定性**的：同一字体 + 同一字符 → 逐字节相同的命令序列与哈希。
"""

from __future__ import annotations

import hashlib
from dataclasses import dataclass, field
from pathlib import Path

from ..errors import HJError
from . import deps

Point = tuple[float, float]


@dataclass
class Outline:
    char: str
    glyph_name: str
    commands: list[tuple[str, tuple[Point, ...]]] = field(default_factory=list)
    upem: int = 1000

    # ------------------------------------------------------------ 统计

    @property
    def contour_count(self) -> int:
        return sum(1 for op, _ in self.commands if op == "closePath")

    @property
    def point_count(self) -> int:
        return sum(len(args) for op, args in self.commands if args)

    @property
    def is_empty(self) -> bool:
        return not any(op == "closePath" for op, _ in self.commands)

    @property
    def bbox(self) -> tuple[float, float, float, float]:
        xs = [p[0] for _op, args in self.commands for p in args]
        ys = [p[1] for _op, args in self.commands for p in args]
        if not xs:
            return (0.0, 0.0, 0.0, 0.0)
        return (min(xs), min(ys), max(xs), max(ys))

    def digest(self) -> str:
        """命令序列的稳定指纹：用于"同一字体同一字必须逐字节一致"。"""
        h = hashlib.sha256()
        h.update(f"{self.char}\t{self.glyph_name}\t{self.upem}\n".encode())
        for op, args in self.commands:
            h.update(op.encode())
            h.update(b"|")
            h.update(",".join(f"{x:.6f}:{y:.6f}" for x, y in args).encode())
            h.update(b"\n")
        return "sha256:" + h.hexdigest()

    def to_segments(self) -> list[tuple[str, tuple[Point, ...]]]:
        """把命令展开成"一段一条"的规范形式，供 SVG 写出与往返比对。

        TrueType 的 qCurveTo 会有多个控制点（中间点是隐含的 on-curve 点），
        这里按中点规则展开成多条 Q，保证写出/读回两侧口径一致。
        """
        return commands_to_segments(self.commands)

    def to_svg_path(self) -> str:
        """转成 SVG path 的 d 属性（Y 轴翻转：字体坐标向上，SVG 向下）。"""
        parts: list[str] = []
        for op, args in self.to_segments():
            if op == "M":
                x, y = args[0]
                parts.append(f"M {x:.17g} {-y:.17g}")
            elif op == "L":
                x, y = args[0]
                parts.append(f"L {x:.17g} {-y:.17g}")
            elif op == "Q":
                (cx, cy), (x, y) = args
                parts.append(f"Q {cx:.17g} {-cy:.17g} {x:.17g} {-y:.17g}")
            elif op == "C":
                (c1x, c1y), (c2x, c2y), (x, y) = args
                parts.append(
                    f"C {c1x:.17g} {-c1y:.17g} {c2x:.17g} {-c2y:.17g} {x:.17g} {-y:.17g}"
                )
            elif op == "Z":
                parts.append("Z")
        return " ".join(parts)


def commands_to_segments(commands) -> list[tuple[str, tuple[Point, ...]]]:
    """展开成"一段一条"。闭合时若末点不在起点，先补一条 L——SVG 的 Z 隐含这条线，
    显式写出来才能与读回侧逐段对齐（否则每条轮廓都会差一段）。

    **隐式子路径起点**：TrueType 里 `closePath` 之后可以直接接曲线（新子路径起点就是上一条
    子路径的起点），SVG 语法也允许 Z 后面不写 M。但字体解析器把这种写法**读回时会补出 M**，
    于是写出去 1 个 M、读回来 10 个 M，逐段比对必然不等（实测 淡/痰/窟/燃 四字）。
    规范形式里一律显式补 M，让写出侧与读回侧同一口径。
    """
    segs: list[tuple[str, tuple[Point, ...]]] = []
    cur: Point | None = None
    start: Point | None = None
    need_move = True
    for op, args in commands:
        if op == "moveTo":
            cur = args[0]
            start = cur
            need_move = False
            segs.append(("M", (cur,)))
            continue
        if op in ("lineTo", "qCurveTo", "curveTo") and need_move:
            if cur is None:  # 没有任何起点可继承，畸形轮廓，跳过
                continue
            start = cur
            segs.append(("M", (cur,)))
            need_move = False
        if op == "lineTo":
            for p in args:
                segs.append(("L", (p,)))
                cur = p
        elif op == "qCurveTo":
            pts = list(args)
            if len(pts) == 1:
                segs.append(("L", (pts[0],)))
                cur = pts[0]
                continue
            offs, final = pts[:-1], pts[-1]
            for i, ctrl in enumerate(offs):
                if i == len(offs) - 1:
                    end = final
                else:
                    nxt = offs[i + 1]
                    end = ((ctrl[0] + nxt[0]) / 2, (ctrl[1] + nxt[1]) / 2)
                segs.append(("Q", (ctrl, end)))
                cur = end
        elif op == "curveTo":
            pts = list(args)
            for i in range(0, len(pts) - 2, 3):
                segs.append(("C", (pts[i], pts[i + 1], pts[i + 2])))
                cur = pts[i + 2]
        elif op == "closePath":
            if start is not None and cur != start:
                segs.append(("L", (start,)))
                cur = start
            segs.append(("Z", ()))
            need_move = True
    return segs


def open_font(path: str | Path, font_number: int = 0):
    TTFont, _pen = deps.font_tools()
    path = Path(path)
    if not path.exists():
        raise HJError(f"字体不存在: {path}")
    try:
        return TTFont(str(path), fontNumber=font_number)
    except Exception as exc:  # 字体损坏/格式不支持
        raise HJError(f"打不开字体 {path.name}: {exc}") from None


def normalise_commands(commands) -> list[tuple[str, tuple]]:
    """把 RecordingPen 的 TrueType 约定展开成显式点。

    TrueType 的字形轮廓若以二次曲线收尾，`qCurveTo` 会把末点写成 `None`，表示
    「回到本轮廓的起点」。原样往下传会在成链时炸：`(cx, cy), (x, y) = None`。
    实测楷体 8105 字里有 15 个字触发（淡、痰、窟、燃、氩、烯、氰、漭、缪、幞…），
    批量导出因此整批失败。这里把 `None` 换成该轮廓的起点，其余命令原样保留。
    """
    out: list[tuple[str, tuple]] = []
    start: Point | None = None
    for op, args in commands:
        if op == "moveTo":
            start = args[0]
        elif op == "qCurveTo":
            pts = list(args)
            if pts and pts[-1] is None:
                if start is None:  # 畸形轮廓：没有起点可回退，只能丢弃这条曲线
                    continue
                pts[-1] = start
            args = tuple(pts)
        out.append((op, args))
    return out


def extract(font, ch: str) -> Outline | None:
    """提取一个字的轮廓；字体里没有这个字时返回 None。"""
    _TTFont, RecordingPen = deps.font_tools()
    cmap = font.getBestCmap()
    name = cmap.get(ord(ch))
    if name is None:
        return None
    glyf = font.getGlyphSet()
    pen = RecordingPen()
    glyf[name].draw(pen)
    upem = font["head"].unitsPerEm
    commands = [(op, tuple(args)) for op, args in pen.value]
    return Outline(char=ch, glyph_name=name, commands=normalise_commands(commands), upem=upem)


def font_digest(path: str | Path) -> str:
    h = hashlib.sha256()
    path = Path(path)
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return "sha256:" + h.hexdigest()
