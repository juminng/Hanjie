"""生成 v10：模块汉化名 + == 定稿 + 语法构造标点优先 + 数理化符号页。"""
from __future__ import annotations

import glob
import json
import re
import sys
from copy import copy
from pathlib import Path

import openpyxl
from openpyxl.styles import Alignment, PatternFill

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "build" / "reports" / "Python汉化词法总表-v9.xlsx"
DST = ROOT / "build" / "reports" / "Python汉化词法总表-v10.xlsx"
D = ROOT / "build" / "reports" / "_v10"

HDRS = ["母集", "子分类", "名称", "中文翻译", "种类", "说明", "关联",
        "命令词", "提示词", "限定词", "状态", "严重度", "红字评审", "建议", "备注问题", "来源"]
COL = {h: i + 1 for i, h in enumerate(HDRS)}

# 语法构造：标点优先（中文作为等价语法，仍可写）
PUNCT = {
    "冒号": ":", "逗号": ",", "分号": ";", "点": ".",
    "括号": "( )", "圆括号": "( )", "方括号": "[ ]", "花括号": "{ }",
    "左圆括号": "(", "右圆括号": ")", "左方括号": "[", "右方括号": "]",
    "左花括号": "{", "右花括号": "}", "箭头": "->",
}


def load(patt):
    out = []
    for f in sorted(glob.glob(str(D / patt))):
        out += json.load(open(f, encoding="utf-8"))
    return out


def main():
    mods = {int(x["行号"]): x for x in load("out_mod_*.json")}
    syms = []
    for f in sorted(glob.glob(str(D / "out_sym_*.json"))):
        syms += json.load(open(f, encoding="utf-8"))

    wb = openpyxl.load_workbook(SRC)
    t = wb["总表"]
    changes = []

    def rec(r, name, col, old, new, why):
        changes.append((r, t.cell(r, 1).value, name, col, old, new, why))

    # ---- 1. 97 个模块：中文翻译 / 说明 / 命令词 ----
    # 与已有译名撞车的，加限定词区分（cProfile 与 profile 都叫「性能分析」）
    OVERRIDE = {"cProfile": "C 性能分析"}
    for r, m in sorted(mods.items()):
        name = t.cell(r, 3).value
        assert name is not None, r
        if name in OVERRIDE:
            m["中文翻译"] = OVERRIDE[name]
        old_tr = t.cell(r, COL["中文翻译"]).value
        if m.get("中文翻译") and m["中文翻译"] != old_tr:
            t.cell(r, COL["中文翻译"]).value = m["中文翻译"]
            rec(r, name, "中文翻译", old_tr, m["中文翻译"], m.get("依据", "")[:80])
        old_desc = t.cell(r, COL["说明"]).value
        if m.get("说明") and m["说明"] != old_desc:
            t.cell(r, COL["说明"]).value = m["说明"]
            rec(r, name, "说明", old_desc, m["说明"], "查文档补写")
        if not str(t.cell(r, COL["命令词"]).value or "").strip() and m.get("命令词"):
            t.cell(r, COL["命令词"]).value = m["命令词"]
            rec(r, name, "命令词", "", m["命令词"], "补齐缺失命令词")

    # ---- 2. == 定稿（用户指定），解掉与 = 的撞名 ----
    for r in range(2, t.max_row + 1):
        if t.cell(r, 3).value == "==":
            old_cmd, old_hint = t.cell(r, COL["命令词"]).value, t.cell(r, COL["提示词"]).value
            t.cell(r, COL["命令词"]).value = "="
            t.cell(r, COL["提示词"]).value = "等、赋、等于、同价于、赋予"
            rec(r, "==", "命令词", old_cmd, "=", "您定：== 的命令词是 =")
            rec(r, "==", "提示词", old_hint, "等、赋、等于、同价于、赋予", "您定")
        if t.cell(r, 3).value == "=":
            old_cmd, old_hint = t.cell(r, COL["命令词"]).value, t.cell(r, COL["提示词"]).value
            t.cell(r, COL["命令词"]).value = "赋"
            t.cell(r, COL["提示词"]).value = "赋予"
            rec(r, "=", "命令词", old_cmd, "赋", "== 占用「=」后，赋值号改用它的旧提示词「赋」")
            rec(r, "=", "提示词", old_hint, "赋予", "同上，与「赋」配套")

    # ---- 3. 语法构造：标点优先 ----
    n_punct = 0
    for r in range(2, t.max_row + 1):
        if t.cell(r, 1).value not in (None, "语法构造"):
            continue
        v = t.cell(r, COL["提示词"]).value
        if not isinstance(v, str):
            continue
        toks = v.split(" ")
        new_toks = [PUNCT.get(tok, tok) for tok in toks]
        nv = " ".join(new_toks)
        if nv != v:
            t.cell(r, COL["提示词"]).value = nv
            rec(r, t.cell(r, 3).value, "提示词", v, nv, "语法构造标点优先（中文仍可作等价写法）")
            n_punct += 1

    # ---- 3b. 两处既有译名撞车，改中文翻译分开 ----
    TR_FIX = {"selectors": ("多路复用", "选择器")}
    for r in range(2, t.max_row + 1):
        nm = t.cell(r, 3).value
        if nm in TR_FIX:
            old, new = TR_FIX[nm]
            if str(t.cell(r, COL["中文翻译"]).value or "").strip() == old:
                t.cell(r, COL["中文翻译"]).value = new
                rec(r, nm, "中文翻译", old, new, "与 select 的译名撞车，按语义分开")

    # ---- 4. 数理化符号页 ----
    if "数理化符号" in wb.sheetnames:
        del wb["数理化符号"]
    sy = wb.create_sheet("数理化符号")
    heads = ["学科", "类别", "记法", "中文名", "读法", "用途", "Unicode 展示"]
    for i, h in enumerate(heads, 1):
        c = sy.cell(1, i)
        c.value = h
        c._style = copy(t.cell(1, 1)._style)
    for i, x in enumerate(syms, 2):
        for j, h in enumerate(heads, 1):
            cell = sy.cell(i, j)
            cell.value = x.get(h if h != "Unicode 展示" else "Unicode展示", "")
            cell.alignment = Alignment(vertical="center", wrap_text=(j == 6))
    sy.freeze_panes = "A2"
    for col, w in (("A", 8), ("B", 8), ("C", 18), ("D", 18), ("E", 18), ("F", 42), ("G", 22)):
        sy.column_dimensions[col].width = w
    sy.auto_filter.ref = f"A1:G{len(syms) + 1}"

    # ---- 5. 变更记录 ----
    cs = wb["变更记录"]
    r0 = cs.max_row + 1
    for i, (r, pm, name, col, old, new, why) in enumerate(changes):
        for j, v in enumerate(["v10", r, pm, name, col,
                               old if old not in (None, "") else "（空）",
                               new if new not in (None, "") else "（空）", why], 1):
            cell = cs.cell(r0 + i, j)
            cell.value = v
            cell.alignment = Alignment(vertical="center", wrap_text=(j in (7, 8)))

    # ---- 6. 说明 ----
    s = wb["说明"]
    s.cell(1, 1).value = "Python 汉化词法总表 v10"
    notes = [
        ("v10 模块汉化名", "97 个「中文翻译仍是英文」的标准库模块，由 4 个研究子代理查 Python 官方文档定名"
                          "（94 条有官方出处，3 条按源码/常识推断），同时把「（未整理）」的说明补齐。"),
        ("v10 == 定稿", "按您的指定：`==` 命令词 = `=`，提示词 = 等、赋、等于、同价于、赋予。"
                       "为守住命令词唯一，「赋值号」那一行的命令词改用它的旧提示词「赋」，提示词改为「赋予」。"),
        ("v10 标点优先", f"语法构造的形态里，能写成标点的就写标点（冒号→:、括号→( )、逗号→,、点→.、箭头→->），"
                        f"共改 {n_punct} 行；中文写法仍作等价语法保留。"),
        ("v10 数理化", f"新增「数理化符号」页 {len(syms)} 条：数学/物理 214 条（符号、常量、公式），"
                      "化学 124 条（元素、化学式、反应式、常量），每条含中文名、读法与用途。"),
        ("v10 查重", "命令行查重工具保留为 tools/check_lexicon.py，用法：python tools/check_lexicon.py <xlsx>，"
                    "有高严重度问题返回码 1，便于接进 CI。"),
    ]
    start = s.max_row + 1
    for i, (k, v) in enumerate(notes):
        a = s.cell(start + i, 1)
        b = s.cell(start + i, 2)
        a.value, b.value = k, v
        b.alignment = Alignment(vertical="top", wrap_text=True)
    s.column_dimensions["A"].width = max(s.column_dimensions["A"].width or 0, 14)
    s.column_dimensions["B"].width = 96

    # ---- 7. 异常记录追加 ----
    ex = wb["异常记录"]
    r0 = ex.max_row + 1
    extra = [
        ("命名取舍", "= 的撞名", "== 按您的指定占用命令词「=」，赋值号改用「赋」", "记在变更记录；若您想让赋值号仍用「=」，须给 == 换命令词"),
        ("研究边界", "3 个模块无官方出处", "antigravity（彩蛋）、以及两个按源码推断的模块", "依据列写「按常识推断」，可在审计页复核"),
        ("新域", "数理化符号", "338 条为外部知识整理，不是 Python 词法", "单列一页，不进总表，不参与命令词唯一性检查"),
    ]
    for i, (a, b, c_, d) in enumerate(extra):
        for j, v in enumerate([a, b, c_, d], 1):
            cell = ex.cell(r0 + i, j)
            cell.value = v
            cell.alignment = Alignment(vertical="top", wrap_text=(j in (3, 4)))

    wb.save(DST)
    print("saved", DST)
    print("改动", len(changes), "| 标点行", n_punct, "| 模块", len(mods), "| 符号", len(syms))


if __name__ == "__main__":
    main()
