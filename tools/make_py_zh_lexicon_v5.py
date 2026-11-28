"""生成 Python 汉化词法总表 v5。

v5 = v4 + 三件事：
1. 「标准库API」页补「中文说明」「常用度」两列（474 条，由 8 个分片子代理翻译）；
2. 新增「审计」页：机械检查 113 条 + 子代理语义审计 99 条，红/橙/黄=高/中/低；
3. 总表按审计结论修正 10 处「中文翻译」（只改译名，不动命令词/提示词），
   重复行 __rdivmod__ 只标注不删除。
"""
from __future__ import annotations

import glob
import json
import re
from copy import copy
from pathlib import Path

import openpyxl
from openpyxl.styles import Alignment, PatternFill

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "build" / "reports" / "Python汉化词法总表-v4.xlsx"
DST = ROOT / "build" / "reports" / "Python汉化词法总表-v5.xlsx"
DATA = ROOT / "build" / "reports" / "_v5"

HEAD_FILL = "1F4E78"
SEV_FILL = {"高": "FFC7CE", "中": "FFCC99", "低": "FFFF99"}

# 只改「中文翻译」列（列 4）：(行号, 旧值, 新值, 理由)
FIXES = [
    (111, "哨兵", "未实现哨兵", "NotImplemented 是「未实现」哨兵，单写「哨兵」过于泛化"),
    (112, "布尔值", "调试标志", "__debug__ 是调试开关，不是布尔类型本身"),
    (133, "父类", "父类代理", "super 提供父类代理，不是父类本身"),
    (139, "字符串", "转义表示", "ascii() 返回转义表示，与 str 的「字符串」撞名"),
    (176, "模块", "动态导入", "__import__ 是动态导入函数，不是模块"),
    (178, "对象", "断点", "breakpoint() 是断点，与 object 的「对象」撞名"),
    (182, "迭代器", "异步迭代器", "aiter 与 iter 的「迭代器」撞名"),
    (183, "迭代器", "异步下一项", "anext 与 iter 的「迭代器」撞名"),
    (239, "编码错误", "编码解码错误", "与 UnicodeEncodeError 的「编码错误」撞名"),
    (255, "异常组", "基异常组", "与 ExceptionGroup 的「异常组」撞名"),
]


def load_api_translations():
    got = {}
    for f in sorted(glob.glob(str(DATA / "out_api_*.json"))):
        for it in json.load(open(f, encoding="utf-8")):
            got[it["key"]] = it
    return got


def load_audit_findings():
    out = []
    for f in sorted(glob.glob(str(DATA / "out_lex_*.json"))):
        for it in json.load(open(f, encoding="utf-8")):
            out.append({
                "来源": "语义审计", "类型": it["问题类型"], "严重度": it["严重度"],
                "行号": int(it["行号"]), "问题": it["问题"], "建议": it["建议"],
                "位置": "",
            })
    mech = json.load(open(DATA / "mech_findings.json", encoding="utf-8"))
    for it in mech:
        out.append({
            "来源": it["来源"], "类型": it["类型"], "严重度": it["严重度"],
            "行号": int(it["行号"]), "问题": it["问题"], "建议": it["建议"],
            "位置": it["位置"],
        })
    return out


def main():
    trans = load_api_translations()
    findings = load_audit_findings()
    applied = {r for r, *_ in FIXES}

    wb = openpyxl.load_workbook(SRC)
    t = wb["总表"]
    api = wb["标准库API"]

    # ---------- 1. 总表：修正 10 处译名 ----------
    for row, old, new, why in FIXES:
        cur = t.cell(row, 4).value
        assert (cur or "").strip() == old, f"行{row} 期望 {old!r}，实际 {cur!r}"
        t.cell(row, 4).value = new

    # 重复行只标注
    dup_row = 428
    note = (t.cell(dup_row, 15).value or "").strip()
    flag = "与行 373 重复（__rdivmod__），建议删除本行"
    if flag not in note:
        t.cell(dup_row, 15).value = (note + "；" + flag) if note else flag

    # ---------- 2. 标准库API：补两列 ----------
    hdr_style = api.cell(1, 4)
    body_style = api.cell(2, 4)
    for col, title in ((5, "中文说明"), (6, "常用度")):
        c = api.cell(1, col)
        c.value = title
        c._style = copy(hdr_style._style)
    filled = 0
    for r in range(2, api.max_row + 1):
        if not api.cell(r, 2).value:
            continue
        key = f"{api.cell(r, 1).value}::{api.cell(r, 2).value}"
        it = trans.get(key)
        if not it:
            continue
        zh = it["中文说明"].strip()
        while zh.endswith("。"):
            zh = zh[:-1]
        for col, val in ((5, zh), (6, it["常用度"])):
            c = api.cell(r, col)
            c.value = val
            c._style = copy(body_style._style)
        bool_cell = api.cell(r, 5)
        bool_cell.alignment = Alignment(vertical="center", wrap_text=True)
        filled += 1
    api.freeze_panes = "A2"
    for col, w in (("A", 16), ("B", 30), ("C", 9), ("D", 62), ("E", 52), ("F", 9)):
        api.column_dimensions[col].width = w

    # ---------- 3. 审计页 ----------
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
    lex_rows = json.loads((DATA / "lex_rows.json").read_text(encoding="utf-8"))
    for r, f in enumerate(findings, 2):
        row_no = f["行号"]
        if f["位置"]:
            位置 = f["位置"]
        elif 1 <= row_no <= len(lex_rows) + 1:
            obj = lex_rows[row_no - 2]
            位置 = f"{obj['母集']}/{obj['名称']}"
        else:
            位置 = ""
        fixed = row_no in applied and f["类型"] in ("翻译错误", "译名撞车")
        处理 = "已修正" if fixed else ("仅提示" if f["严重度"] == "低" else "待决定")
        vals = [f["严重度"], f["来源"], f["类型"], row_no, 位置, f["问题"], f["建议"], 处理]
        for i, v in enumerate(vals, 1):
            c = ws.cell(r, i)
            c.value = v
            c.fill = PatternFill("solid", fgColor=SEV_FILL[f["严重度"]])
            c.alignment = Alignment(vertical="center", wrap_text=(i in (5, 6, 7)))
    ws.freeze_panes = "A2"
    for col, w in (("A", 7), ("B", 10), ("C", 10), ("D", 7), ("E", 26), ("F", 46), ("G", 46), ("H", 9)):
        ws.column_dimensions[col].width = w

    # ---------- 4. 说明页 ----------
    s = wb["说明"]
    s.cell(1, 1).value = "Python 汉化词法总表 v5"
    empty_src = sum(1 for r in range(2, api.max_row + 1) if not (api.cell(r, 4).value or "").strip())
    ctor_src = sum(1 for r in range(2, api.max_row + 1)
                   if re.match(r"^(int|str|float|bool|bytes|list|tuple|dict|set|frozenset|object)\(",
                               (api.cell(r, 4).value or "")))
    notes = [
        ("v5 新增",
         "「标准库API」页补「中文说明」「常用度」两列：474 条全译（高频 28 / 常用 182 / 少用 264），"
         "由 8 个分片子代理并行翻译。原始 docstring 有 133 条抽成了内置类型构造器文档、"
         f"{empty_src} 条为空，这些条目按 Python 官方语义重写；原英文列保持原样，便于核对。"),
        ("v5 审计",
         "新增「审计」页：机械检查 113 条 + 语义审计 99 条，红=高 橙=中 低=黄；「处理」列标 已修正/待决定/仅提示。"),
        ("v5 修正",
         "按审计结论改了 10 处「中文翻译」（ascii→转义表示、breakpoint→断点、aiter→异步迭代器、anext→异步下一项、"
         "super→父类代理、__import__→动态导入、NotImplemented→未实现哨兵、__debug__→调试标志、"
         "UnicodeError→编码解码错误、BaseExceptionGroup→基异常组），命令词与提示词一律未动。"),
        ("v5 未动",
         "涉及命令词/提示词方案的建议（elif、async、classmethod、% 等）只列进「审计」页，没有改值；"
         "__rdivmod__ 重复行（373/428）已标注、未删除。"),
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
    print("API 填充", filled, "审计条数", len(findings), "已修正", len(applied))


if __name__ == "__main__":
    main()
