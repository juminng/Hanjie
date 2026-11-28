"""三语总表 v3：落实「符号即命令词 + 全半角统一」。

在 v2 的基础上做两件事：
1. 数理化行：命令词改为符号本身（全角显示），中文名/读法/英文名进提示词；
2. 全半角合并：半角名与全角名归为一行（＋ 与 +、＝ 与 = …），显示用全角，
   新增「半角形式」列记录转译时输出的形式。
"""
from __future__ import annotations

import sys
from pathlib import Path

import openpyxl
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "build" / "reports" / "汉界三语词法总表-v2.xlsx"
DST = ROOT / "build" / "reports" / "汉界三语词法总表-v3.xlsx"
HEAD = "1F4E78"

sys.path.insert(0, str(ROOT / "tools"))
from hj_ime import narrow, widen  # noqa: E402

# 语言运算符优先于数理化符号（＋ 与 + 合并时，命令词取语言侧）
LANG_PARENTS = {"运算", "运算符", "分隔符", "值", "程序结构", "控制流", "类型", "文本",
                "输入输出", "系统", "容器", "元编程", "错误与诊断", "并发", "内存", "数学"}


def main():
    wb = openpyxl.load_workbook(SRC)
    ws = wb["总表"]
    hdr = [ws.cell(1, c).value for c in range(1, ws.max_column + 1)]
    idx = {h: i for i, h in enumerate(hdr)}
    rows = []
    parent = sub = ""
    for r in range(2, ws.max_row + 1):
        def g(k):
            i = idx.get(k)
            return ws.cell(r, i + 1).value if i is not None else None
        if g("母集"):
            parent = g("母集")
        if g("子分类"):
            sub = g("子分类")
        rows.append({h: g(h) for h in hdr} | {"母集": parent, "子分类": sub})

    # ---- 1) 数理化行：命令词 = 符号 ----
    changed = 0
    for r in rows:
        if "数理化" in str(r.get("出处母集") or ""):
            sym = widen(str(r["名称"]))
            old = r["汉界命令词"]
            if old != sym:
                r["汉界命令词"] = sym
                changed += 1
            extra = [str(r["中文翻译"]).strip()] + [x.strip() for x in str(r["汉界提示词"]).split("、") if x.strip()]
            r["汉界提示词"] = "、".join(dict.fromkeys(x for x in extra if x and x != sym))
    print("数理化命令词改符号", changed, "行")

    # ---- 2) 全半角合并 ----
    groups = {}
    for r in rows:
        key = narrow(str(r["名称"]))
        groups.setdefault(key, []).append(r)

    merged = []
    for key, items in groups.items():
        if len(items) == 1:
            merged.append(items[0])
            continue
        # 语言侧优先；其次数理化
        def rank(r):
            src = str(r.get("出处母集") or "")
            return (0 if "数理化" not in src else 1)
        items.sort(key=rank)
        base = items[0]
        hints = set(str(base["汉界提示词"]).split("、")) if base["汉界提示词"] else set()
        trs = {str(base["中文翻译"])} if base["中文翻译"] else set()
        langs = set(str(base["支持语言"]).split("/"))
        for o in items[1:]:
            hints |= {x for x in str(o["汉界提示词"]).split("、") if x}
            trs |= {str(o["中文翻译"])} if o["中文翻译"] else set()
            langs |= set(str(o["支持语言"]).split("/"))
        base["汉界提示词"] = "、".join(dict.fromkeys(x for x in hints if x))
        base["中文翻译"] = "、".join(dict.fromkeys(x for x in trs if x))
        base["支持语言"] = "/".join(sorted(langs))
        merged.append(base)

    # ---- 3) 全角显示 + 半角形式列 ----
    for r in merged:
        r["名称（全角）"] = widen(str(r["名称"]))
        r["汉界命令词（全角）"] = widen(str(r["汉界命令词"]))
        r["半角形式"] = narrow(str(r["汉界命令词"]))
    merged.sort(key=lambda r: (str(r["名称"]).lower()))

    out = openpyxl.Workbook()
    s0 = out.active
    s0.title = "说明"
    notes = [
        ("汉界三语词法总表 v3", f"在 v2 的基础上落实符号规范：数理化命令词改为符号本身（{changed} 行）；"
                             "半角/全角同名合并；显示统一全角，新增「半角形式」列给出转译输出。"),
        ("符号即命令词", "∑、∫、α 这些符号不再配汉字命令词——符号本身就是命令词；"
                    "打「求和」或「sum」都能候选出它（提示词承载中文名/英文名）。"),
        ("全半角规则", "同一个语义符号只有一行：显示用全角（＋），转译输出用半角（+）。"),
    ]
    for i, (k, v) in enumerate(notes, 1):
        a, b = s0.cell(i, 1), s0.cell(i, 2)
        a.value, b.value = k, v
        a.font = Font(bold=True)
        b.alignment = Alignment(wrap_text=True, vertical="top")
    s0.column_dimensions["A"].width = 16
    s0.column_dimensions["B"].width = 104

    ws2 = out.create_sheet("总表")
    heads = ["母集", "子分类", "名称（全角）", "汉界命令词（全角）", "半角形式", "汉界提示词",
             "汉界限定词", "中文翻译", "种类", "说明", "支持语言", "出处母集"]
    for i, h in enumerate(heads, 1):
        c = ws2.cell(1, i)
        c.value = h
        c.font = Font(bold=True, color="FFFFFF")
        c.fill = PatternFill("solid", fgColor=HEAD)
    for r, row in enumerate(merged, 2):
        for c, h in enumerate(heads, 1):
            cell = ws2.cell(r, c)
            cell.value = row.get(h, "")
            cell.alignment = Alignment(vertical="center", wrap_text=(c in (6, 7, 10, 12)))
    ws2.freeze_panes = "C2"
    widths = [12, 14, 18, 16, 10, 40, 30, 14, 9, 36, 14, 26]
    for i, w in enumerate(widths, 1):
        ws2.column_dimensions[get_column_letter(i)].width = w
    ws2.auto_filter.ref = f"A1:L{len(merged) + 1}"

    # 合并母集/子分类
    i = 2
    n = len(merged)
    while i <= n + 1:
        j = i
        while j + 1 <= n + 1 and ws2.cell(j + 1, 1).value == ws2.cell(i, 1).value:
            j += 1
        if j > i:
            ws2.merge_cells(start_row=i, start_column=1, end_row=j, end_column=1)
        k = i
        while k <= j:
            m = k
            while m + 1 <= j and ws2.cell(m + 1, 2).value == ws2.cell(k, 2).value:
                m += 1
            if m > k:
                ws2.merge_cells(start_row=k, start_column=2, end_row=m, end_column=2)
            k = m + 1
        i = j + 1

    # 分类树照搬
    if "分类树" in wb.sheetnames:
        tree = out.create_sheet("分类树")
        src = wb["分类树"]
        for r in range(1, src.max_row + 1):
            for c in range(1, src.max_column + 1):
                tree.cell(r, c).value = src.cell(r, c).value
        for i, w in enumerate([14, 16, 8, 80], 1):
            tree.column_dimensions[get_column_letter(i)].width = w

    out.save(DST)
    print("saved", DST, "| 词元", len(merged), "（合并前", len(rows), "）")


if __name__ == "__main__":
    main()
