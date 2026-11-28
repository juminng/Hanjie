"""汇总《C 汉化词法总表》：去重、消歧、生成工作簿。"""
from __future__ import annotations

import glob
import json
import collections
import re
from pathlib import Path

import openpyxl
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

ROOT = Path(__file__).resolve().parents[1]
D = ROOT / "build" / "reports" / "_c"
DST = ROOT / "build" / "reports" / "C汉化词法总表-v1.xlsx"
HEAD = "1F4E78"

PRIORITY = ["C 关键字：声明与类型", "C 运算符与分隔符", "C 字面量与预处理",
            "C 标准库：stdio/string/stdlib", "C 标准库：math/ctype/errno/limits",
            "C 语句与语法构造"]

HDRS = ["母集", "子分类", "名称", "中文翻译", "种类", "说明", "关联",
        "命令词", "提示词", "限定词", "状态", "严重度", "红字评审", "建议", "备注问题", "来源"]

# 同概念的另一种写法 → 归一
ALIAS = {
    "do … while": "do", "do...while": "do", "else if": "else",
    "&": "&", "&&": "&&",
    "auto &": "auto",
    "int32_t / uint64_t": "int32_t",
    "a.b": ".", "a->b": "->", "&x": "&", "*p": "*",
    "+（一元）": "+（一元正号）", "-（一元）": "-（一元取负）",
    "*（乘）": "*", "/（除）": "/",
    "#（宏体）": "#（宏体内）",
    "1L": "l / L", "1LL": "ll / LL", "1u / 1U": "u / U",
    "_Bool / bool": "_Bool",
    "_Static_assert / static_assert": "_Static_assert",
}


def load_reuse():
    out = {}
    p = D / "reuse_cmds.tsv"
    if p.exists():
        for line in p.read_text(encoding="utf-8").splitlines():
            if "\t" not in line:
                continue
            name, cmds = line.split("\t", 1)
            out[name] = [c for c in cmds.split("、") if c]
    return out


def normalize(name: str) -> str:
    s = str(name).strip()
    s = ALIAS.get(s, s)
    for l, r_ in (("<", ">"), ("(", ")"), ("{", "}")):
        while l in s and r_ in s:
            i, j = s.index(l), s.rindex(r_)
            if j > i:
                s = s[:i] + s[j + 1:]
            else:
                break
    s = s.rstrip(";….")
    return " ".join(s.split())


def main():
    rows = []
    for f in sorted(glob.glob(str(D / "out_c_*.json"))):
        rows += json.load(open(f, encoding="utf-8"))
    reuse = load_reuse()
    print("原始", len(rows), "| 复用词表", len(reuse))

    # 1) 归一化去重
    best = {}
    for r in rows:
        key = normalize(r["名称"])
        rank = PRIORITY.index(r["母集"]) if r["母集"] in PRIORITY else 99
        if key not in best or rank < best[key][0]:
            best[key] = (rank, r)
    kept = [v[1] for v in best.values()]
    kept.sort(key=lambda r: (PRIORITY.index(r["母集"]) if r["母集"] in PRIORITY else 99,
                             r.get("子分类", ""), r["名称"]))

    # 2) 与既有词表撞形检查：语义相同 → 复用；不同 → 留待审计
    audit = []
    for r in kept:
        name = str(r["名称"]).strip()
        cmd = r.get("命令词", "")
        if name in reuse and reuse[name]:
            if cmd in reuse[name]:
                r["命令词"] = cmd  # 一致
            else:
                audit.append({"类型": "与既有表异名", "名称": name,
                              "本表命令词": cmd, "既有命令词": "、".join(reuse[name]),
                              "建议": f"复用「{reuse[name][0]}」"})
                r["命令词"] = reuse[name][0]
                r.setdefault("备注问题", "原建议「" + cmd + "」改为复用既有词")

    # 3) 命令词撞形检查（不同名称共用一词）
    words = collections.defaultdict(list)
    for r in kept:
        words[r["命令词"]].append(r["名称"])
    clash = {w: v for w, v in words.items() if len(v) > 1}
    for w, names in clash.items():
        audit.append({"类型": "命令词撞形", "名称": "、".join(names),
                      "本表命令词": w, "既有命令词": "", "建议": "保留一个，其余加限定"})

    wb = openpyxl.Workbook()
    s0 = wb.active
    s0.title = "说明"
    notes = [
        ("C 汉化词法总表 v1", f"以 C99/C11 为边界，覆盖关键字、运算符、字面量、预处理、标准库与语句。"
                            f"原始 {len(rows)} 条，归一化去重后 {len(kept)} 条。"),
        ("命名规则", "语义与 Python/C++ 表相同的**必须**复用同一个命令词（if→条件、while→环文…）；"
                  "本表与既有词表不一致的已自动改回复用，原建议留在「审计」页。"),
        ("提示词", "按词条关键信息写：功能要点短语，便于输入法式候选与速查。"),
        ("限定词", "按词条属性方向写：控制流/运算/类型/内存/文本/IO/程序结构 等，可并列。"),
        ("待人工定夺", f"「审计」页共 {len(audit)} 条（异名修正 + 撞形）。"),
    ]
    for i, (k, v) in enumerate(notes, 1):
        a, b = s0.cell(i, 1), s0.cell(i, 2)
        a.value, b.value = k, v
        a.font = Font(bold=True)
        b.alignment = Alignment(wrap_text=True, vertical="top")
    s0.column_dimensions["A"].width = 16
    s0.column_dimensions["B"].width = 100

    ws = wb.create_sheet("总表")
    for i, h in enumerate(HDRS, 1):
        c = ws.cell(1, i)
        c.value = h
        c.font = Font(bold=True, color="FFFFFF")
        c.fill = PatternFill("solid", fgColor=HEAD)
    ws.freeze_panes = "C2"
    for r, row in enumerate(kept, 2):
        vals = [row["母集"], row.get("子分类", ""), row["名称"], row.get("中文翻译", ""),
                row.get("种类", ""), row.get("说明", ""), row.get("关联", ""),
                row.get("命令词", ""), row.get("提示词", ""), row.get("限定词", ""),
                "建议", "", "", "", row.get("备注问题", ""), "C99/C11"]
        for c, v in enumerate(vals, 1):
            cell = ws.cell(r, c)
            cell.value = v
            cell.alignment = Alignment(vertical="center", wrap_text=(c in (6, 7, 9)))
    widths = [24, 12, 18, 14, 8, 34, 34, 12, 26, 16, 6, 6, 8, 10, 22, 10]
    for i, w in enumerate(widths, 1):
        ws.column_dimensions[get_column_letter(i)].width = w
    ws.auto_filter.ref = f"A1:P{len(kept) + 1}"

    au = wb.create_sheet("审计")
    for i, h in enumerate(["类型", "名称", "本表命令词", "既有命令词", "建议"], 1):
        c = au.cell(1, i)
        c.value = h
        c.font = Font(bold=True, color="FFFFFF")
        c.fill = PatternFill("solid", fgColor=HEAD)
    for i, a in enumerate(audit, 2):
        for j, h in enumerate(("类型", "名称", "本表命令词", "既有命令词", "建议"), 1):
            cell = au.cell(i, j)
            cell.value = a.get(h, "")
            cell.alignment = Alignment(wrap_text=True, vertical="top")
        au.cell(i, 1).fill = PatternFill("solid", fgColor="FFEB9C")
    for i, w in enumerate([14, 30, 16, 20, 30], 1):
        au.column_dimensions[get_column_letter(i)].width = w

    wb.save(DST)
    print("saved", DST, "| 原始", len(rows), "去重", len(kept), "审计", len(audit))
    print("按母集：", dict(collections.Counter(r["母集"] for r in kept)))
    for a in audit:
        print(" 审计:", a["类型"], "|", a["名称"], "|", a["建议"])


if __name__ == "__main__":
    main()
