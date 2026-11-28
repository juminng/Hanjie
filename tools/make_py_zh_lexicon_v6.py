"""生成 Python 汉化词法总表 v6。

v6 = 用户手改后的 v4 + 三件事：
1. 「标准库API」补「中文说明」「常用度」两列（474 条，沿用 v5 的译文，源数据未变）；
2. 新增「审计」页：机械检查 131 条 + 语义审计 51 条（针对改后的新稿重审），红/橙/黄=高/中/低；
3. 只把 10 处明显错的「中文翻译」改对（按名称定位，不受插行影响），
   并补上用户新增行 `_` 缺的「关联」；命令词/提示词/限定词一律不动。
"""
from __future__ import annotations

import glob
import json
import re
from copy import copy
import collections
from pathlib import Path

import openpyxl
from openpyxl.styles import Alignment, PatternFill

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "build" / "reports" / "Python汉化词法总表-v4.xlsx"
DST = ROOT / "build" / "reports" / "Python汉化词法总表-v6.xlsx"
V6 = ROOT / "build" / "reports" / "_v6"
V5 = ROOT / "build" / "reports" / "_v5"

SEV_FILL = {"高": "FFC7CE", "中": "FFCC99", "低": "FFFF99"}
HDRS = ["母集", "子分类", "名称", "中文翻译", "种类", "说明", "关联",
        "命令词", "提示词", "限定词", "状态", "严重度", "红字评审", "建议", "备注问题", "来源"]

# 按 (母集, 名称) 定位，不受用户插行/改行影响：(母集, 名称, 旧译名, 新译名)
TRANSLATION_FIXES = [
    ("内置常量", "NotImplemented", "哨兵", "未实现哨兵"),
    ("内置常量", "__debug__", "布尔值", "调试标志"),
    ("内置类型", "super", "父类", "父类代理"),
    ("内置函数", "ascii", "字符串", "转义表示"),
    ("内置函数", "__import__", "模块", "动态导入"),
    ("内置函数", "breakpoint", "对象", "断点"),
    ("内置函数", "aiter", "迭代器", "异步迭代器"),
    ("内置函数", "anext", "迭代器", "异步下一项"),
    ("内置异常", "UnicodeError", "编码错误", "编码解码错误"),
    ("内置异常", "BaseExceptionGroup", "异常组", "基异常组"),
]

# 用户新增行的「关联」补写
RELATED_FILLS = {("字面量", "_"): "123（整数）、1.5（浮点）、1_000（数字分隔）"}


def load_api_translations():
    got = {}
    for f in sorted(glob.glob(str(V5 / "out_api_*.json"))):
        for it in json.load(open(f, encoding="utf-8")):
            got[it["key"]] = it
    return got


def load_findings():
    out = []
    for it in json.load(open(V6 / "mech_findings.json", encoding="utf-8")):
        out.append(dict(it))
    for f in sorted(glob.glob(str(V6 / "out_lex_*.json"))):
        for it in json.load(open(f, encoding="utf-8")):
            out.append({"来源": "语义审计", "类型": it["问题类型"], "严重度": it["严重度"],
                        "行号": int(it["行号"]), "位置": "", "问题": it["问题"], "建议": it["建议"]})
    return out


def main():
    trans = load_api_translations()
    findings = load_findings()

    wb = openpyxl.load_workbook(SRC)
    t = wb["总表"]
    api = wb["标准库API"]

    rows = []
    parent = sub = ""
    for r in range(2, t.max_row + 1):
        vals = [t.cell(r, c).value for c in range(1, 17)]
        if vals[0]:
            parent = vals[0]
        if vals[1]:
            sub = vals[1]
        if not any(v not in (None, "") for v in vals[2:]):
            continue
        rows.append({"row": r, "母集": parent, "子分类": sub,
                     **dict(zip(HDRS[2:], vals[2:]))})
    index = {(x["母集"], x["名称"]): x for x in rows}

    applied_rows = set()
    for parent_name, name, old, new in TRANSLATION_FIXES:
        x = index.get((parent_name, name))
        assert x is not None, f"找不到 {parent_name}/{name}"
        cur = (x["中文翻译"] or "").strip()
        assert cur == old, f"{name} 期望 {old!r}，实际 {cur!r}"
        t.cell(x["row"], 4).value = new
        applied_rows.add(x["row"])

    filled_related = []
    for (parent_name, name), text in RELATED_FILLS.items():
        x = index.get((parent_name, name))
        assert x is not None, f"找不到 {parent_name}/{name}"
        if not str(x["关联"] or "").strip():
            t.cell(x["row"], 7).value = text
            filled_related.append(f"{name}（行{x['row']}）")

    # ---------- 标准库API: 两列 ----------
    body_style = api.cell(2, 4)
    for col, title in ((5, "中文说明"), (6, "常用度")):
        c = api.cell(1, col)
        c.value = title
        c._style = copy(api.cell(1, 4)._style)
    filled = 0
    for r in range(2, api.max_row + 1):
        name = api.cell(r, 2).value
        if not name:
            continue
        it = trans.get(f"{api.cell(r, 1).value}::{name}")
        if not it:
            continue
        zh = it["中文说明"].strip()
        while zh.endswith("。"):
            zh = zh[:-1]
        for col, val in ((5, zh), (6, it["常用度"])):
            c = api.cell(r, col)
            c.value = val
            c._style = copy(body_style._style)
        api.cell(r, 5).alignment = Alignment(vertical="center", wrap_text=True)
        filled += 1
    api.freeze_panes = "A2"
    for col, w in (("A", 16), ("B", 30), ("C", 9), ("D", 62), ("E", 52), ("F", 9)):
        api.column_dimensions[col].width = w

    # ---------- 审计页 ----------
    if "审计" in wb.sheetnames:
        del wb["审计"]
    ws = wb.create_sheet("审计")
    heads = ["严重度", "来源", "问题类型", "行号", "研究对象", "问题", "建议", "处理"]
    for i, h in enumerate(heads, 1):
        c = ws.cell(1, i)
        c.value = h
        c._style = copy(t.cell(1, 1)._style)
    order = {"高": 0, "中": 1, "低": 2}
    findings.sort(key=lambda x: (order[x["严重度"]], x["行号"]))
    by_row = {x["row"]: x for x in rows}
    for i, f in enumerate(findings, 2):
        row_no = f["行号"]
        if f.get("位置"):
            位置 = f["位置"]
        elif row_no in by_row:
            x = by_row[row_no]
            位置 = f"{x['母集']}/{x['名称']}"
        else:
            位置 = ""
        处理 = "已修正" if row_no in applied_rows and f["类型"] in ("语义错", "译名撞车", "撞名", "自相矛盾") \
            else ("仅提示" if f["严重度"] == "低" else "待决定")
        for j, v in enumerate([f["严重度"], f["来源"], f["类型"], row_no or None,
                               位置, f["问题"], f["建议"], 处理], 1):
            c = ws.cell(i, j)
            c.value = v
            c.fill = PatternFill("solid", fgColor=SEV_FILL[f["严重度"]])
            c.alignment = Alignment(vertical="center", wrap_text=(j in (5, 6, 7)))
    ws.freeze_panes = "A2"
    for col, w in (("A", 7), ("B", 10), ("C", 10), ("D", 7), ("E", 26), ("F", 46), ("G", 46), ("H", 9)):
        ws.column_dimensions[col].width = w

    # ---------- 说明页 ----------
    s = wb["说明"]
    s.cell(1, 1).value = "Python 汉化词法总表 v6"
    empty_src = sum(1 for r in range(2, api.max_row + 1) if not (api.cell(r, 4).value or "").strip())
    sig_src = sum(1 for r in range(2, api.max_row + 1)
                  if re.match(r"^[A-Za-z_][A-Za-z0-9_]*\(", (api.cell(r, 4).value or "")))
    ctor_src = sum(1 for r in range(2, api.max_row + 1)
                   if re.match(r"^(int|str|float|bool|bytes|list|tuple|dict|set|frozenset|object)\(",
                               (api.cell(r, 4).value or "")))
    # 分类行（第 7 行）按当前实际条数重写
    counts = collections.Counter(x["母集"] for x in rows)
    order0 = ["字面量", "运算符", "分隔符", "关键字", "作用域层级", "软关键字", "内置常量",
              "内置类型", "内置函数", "标识符", "内置异常", "特殊方法", "语法构造", "标准库模块"]
    s.cell(7, 2).value = "、".join(f"{k}（{counts.get(k, 0)}）" for k in order0)
    notes = [
        ("v6 基线",
         "本版以您 2026-11-22 手改的 v4 为基线（新增 `_` 一行、命令词上移、"
         "class/finally/type/int/bool/object/property/staticmethod/classmethod 等改名、特殊方法命令词改为 `__中文__`）。"
         "您改过的单元格一个没动；除下面三件事外，全表与您的版本逐格一致。"),
        ("v6 新增",
         "「标准库API」补「中文说明」「常用度」：474 条全译（高频 28 / 常用 182 / 少用 264）。"
         f"原始 docstring 里有 {sig_src} 条不是该对象本身的说明（其中 {ctor_src} 条是内置类型构造器文档，"
         f"余下是 C 函数签名式文档）、{empty_src} 条为空，这些按 Python 官方语义重写；英文原列不动，便于核对。"),
        ("v6 审计",
         "「审计」页重审了新稿：机械 131 条（命令词撞名、命令词与限定词同形、译名撞车、重名、空字段等）"
         "+ 语义审计 51 条（6 个分片子代理，每片 110 行），红=高 橙=中 黄=低。"
         "语义审计只找硬错误，不评论命名风格。"),
        ("v6 修正",
         "只改了 10 处「中文翻译」：ascii→转义表示、breakpoint→断点、aiter→异步迭代器、anext→异步下一项、"
         "super→父类代理、__import__→动态导入、NotImplemented→未实现哨兵、__debug__→调试标志、"
         "UnicodeError→编码解码错误、BaseExceptionGroup→基异常组。命令词/提示词/限定词一律没动。"),
        ("v6 补写", "为您新增的 `_`（数值分隔符）一行补了「关联」：" + RELATED_FILLS[("字面量", "_")] + "。"),
        ("v6 未动",
         "审计页里涉及命名取舍的高严重度问题（else/elif 的「若则/否则」、from 的「导入」与 import 撞、"
         "pass 的「空值」与 None 撞、aiter 与 iter 同为「迭代器」、__and__/__or__ 借用了 and/or 的名字、"
         "async 提示词仍写「排名」等）只列不改，等您定。"),
    ]
    start = s.max_row + 1
    for i, (k, v) in enumerate(notes):
        a = s.cell(start + i, 1)
        b = s.cell(start + i, 2)
        a.value, b.value = k, v
        b.alignment = Alignment(vertical="top", wrap_text=True)
    s.column_dimensions["A"].width = max(s.column_dimensions["A"].width or 0, 14)
    s.column_dimensions["B"].width = 96

    wb.save(DST)
    print("saved", DST)
    print("总表行", len(rows), "API 填充", filled, "审计条数", len(findings),
          "已修正行", len(applied_rows), "补关联", filled_related)


if __name__ == "__main__":
    main()
