"""三语总表 v4：加「语言」母级（Python / C / C++），语言块内按语义关联排布。

排布规则：
    语言（Python → C → C++）→ 语义母集 → 子分类 → 名称；
    同语言内按语义关联聚集（if/elif/else 挨着）；
    合并单元格只对**连续区段**做——排序导致母集被区隔时，宁可不合并也不牺牲排版与关联性。
命令词来自 v1 合并表（跨语言一致、Python 优先）；数理化命令词=符号。
"""
from __future__ import annotations

import sys
from pathlib import Path

import openpyxl
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))

from build_trilingual_v2 import classify, PARENT_ORDER  # noqa: E402
from build_trilingual import attr_tags  # noqa: E402
from hj_ime import narrow, widen  # noqa: E402

SRC_TABLES = [
    (ROOT / "build" / "reports" / "Python汉化词法总表-v12.xlsx", "Python"),
    (ROOT / "build" / "reports" / "C汉化词法总表-v1.xlsx", "C"),
    (ROOT / "build" / "reports" / "C++汉化词法总表-v1.xlsx", "C++"),
]
V1 = ROOT / "build" / "reports" / "汉界三语词法总表-v1.xlsx"
DST = ROOT / "build" / "reports" / "汉界三语词法总表-v4.xlsx"
HEAD = "1F4E78"
LANG_ORDER = {"Python": 0, "C": 1, "C++": 2}


def norm(name: str) -> str:
    s = str(name).strip()
    for l, r_ in (("<", ">"), ("(", ")"), ("{", "}")):
        while l in s and r_ in s:
            i, j = s.index(l), s.rindex(r_)
            if j > i:
                s = s[:i] + s[j + 1:]
            else:
                break
    return " ".join(s.rstrip(";….").split()).lower()


def load_merged():
    """v1 合并表 → norm(名称) → (命令词, 中文翻译, 半角形式)"""
    ws = openpyxl.load_workbook(V1)["总表"]
    hdr = [ws.cell(1, c).value for c in range(1, ws.max_column + 1)]
    idx = {h: i for i, h in enumerate(hdr)}
    out = {}
    for r in range(2, ws.max_row + 1):
        def g(k):
            i = idx.get(k)
            return ws.cell(r, i + 1).value if i is not None else None
        name = g("名称")
        if not name:
            continue
        out.setdefault(norm(name), (g("汉界命令词"), g("中文翻译")))
    return out


def main():
    merged = load_merged()
    rows = []
    for path, lang in SRC_TABLES:
        ws = openpyxl.load_workbook(path)["总表"]
        hdr = [ws.cell(1, c).value for c in range(1, ws.max_column + 1)]
        idx = {h: i for i, h in enumerate(hdr)}
        parent = sub = ""
        for r in range(2, ws.max_row + 1):
            def g(k):
                i = idx.get(k)
                return ws.cell(r, i + 1).value if i is not None else None
            if g("母集"):
                parent = g("母集")
            if g("子分类"):
                sub = g("子分类")
            name = g("名称")
            cmd = str(g("命令词") or "").strip()
            if not name or not cmd:
                continue
            name = str(name)
            # 命令词：合并表优先；数理化行 = 符号本身
            m = merged.get(norm(name), (None, None))
            cmd0 = m[0] or cmd
            if "数理化" in str(parent):
                cmd0 = widen(name)
            tags = attr_tags(name, g("种类"), parent, g("说明"))
            p, s = classify(name, tags, f"{lang}:{parent}")
            rows.append({
                "语言": lang, "母集": p, "子分类": s,
                "名称": name, "汉界命令词": cmd0,
                "半角形式": narrow(str(cmd0)),
                "汉界提示词": str(g("提示词") or ""),
                "汉界限定词": "·".join(tags) + ("｜" + str(g("限定词") or "") if g("限定词") else ""),
                "中文翻译": m[1] or str(g("中文翻译") or ""),
                "种类": str(g("种类") or ""), "说明": str(g("说明") or ""),
            })

    rows.sort(key=lambda r: (LANG_ORDER[r["语言"]], PARENT_ORDER.get(r["母集"], 99),
                             r["母集"], r["子分类"], r["名称"].lower()))

    out = openpyxl.Workbook()
    s0 = out.active
    s0.title = "说明"
    notes = [
        ("汉界三语词法总表 v4", f"顶层加「语言」母级：Python / C / C++ 三大块，块内仍按语义母集→子分类排布，共 {len(rows)} 行。"),
        ("排布", "语言块内按用法关联聚集；同一个概念在三种语言里各出现一次（如 if 在 Python/C/C++ 三块都有），命令词一致（if→条件）。"),
        ("合并规则", "只合并连续区段：语言列按块合并，母集/子分类只在连续时合并；排序把某个母集拆散时，宁可不合并，不牺牲排版与关联性。"),
        ("命令词来源", "v1 合并表（跨语言一致、Python 优先）；数理化命令词=符号本身，转译输出见「半角形式」列。"),
    ]
    for i, (k, v) in enumerate(notes, 1):
        a, b = s0.cell(i, 1), s0.cell(i, 2)
        a.value, b.value = k, v
        a.font = Font(bold=True)
        b.alignment = Alignment(wrap_text=True, vertical="top")
    s0.column_dimensions["A"].width = 14
    s0.column_dimensions["B"].width = 104

    ws = out.create_sheet("总表")
    heads = ["语言", "母集", "子分类", "名称", "汉界命令词", "半角形式", "汉界提示词",
             "汉界限定词", "中文翻译", "种类", "说明"]
    for i, h in enumerate(heads, 1):
        c = ws.cell(1, i)
        c.value = h
        c.font = Font(bold=True, color="FFFFFF")
        c.fill = PatternFill("solid", fgColor=HEAD)
        c.alignment = Alignment(horizontal="center", wrap_text=True)
    for r, row in enumerate(rows, 2):
        for c, h in enumerate(heads, 1):
            cell = ws.cell(r, c)
            cell.value = row.get(h, "")
            cell.alignment = Alignment(vertical="center", wrap_text=(c in (7, 8, 11)))
    ws.freeze_panes = "D2"

    # 条件合并：只合并连续区段
    n = len(rows)
    for col in (1, 2, 3):
        i = 2
        while i <= n + 1:
            j = i
            # 语言列：同语言合并；母集列：同语言+同母集；子分类列：同语言+同母集+同子分类
            while j + 1 <= n + 1 and all(
                ws.cell(j + 1, k).value == ws.cell(i, k).value for k in range(1, col + 1)):
                j += 1
            if j > i:
                ws.merge_cells(start_row=i, start_column=col, end_row=j, end_column=col)
            i = j + 1

    widths = [9, 12, 14, 20, 14, 9, 38, 30, 14, 9, 36]
    for i, w in enumerate(widths, 1):
        ws.column_dimensions[get_column_letter(i)].width = w
    ws.auto_filter.ref = f"A1:K{len(rows) + 1}"

    out.save(DST)
    print("saved", DST, "| 行", len(rows))
    from collections import Counter
    print("按语言：", dict(Counter(r["语言"] for r in rows)))
    print("按母集（前 10）：", dict(Counter(r["母集"] for r in rows).most_common(10)))


if __name__ == "__main__":
    main()
