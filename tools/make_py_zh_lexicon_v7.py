"""生成 Python 汉化词法总表 v7。

依据用户 2026-11-22 的决定，在 v6 上只改命名词相关单元格：
  · None=无值、iter=同步项、aiter=异步项（async=排步、else=若则、elif=否则、import=领域、from=导入 本来就对，不动）
  · 语法构造里 async 的形态词「排名」统一成「排步」
  · 数字分隔符按万进制（12_3045_6789）写进说明
  · 「命令词与限定词同形」12 处：能给出更具体标签的改掉，给不出的直接删（用户授权）
其余单元格一律不动。每次改动都记进「变更记录」页。
"""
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
SRC = ROOT / "build" / "reports" / "Python汉化词法总表-v6.xlsx"
DST = ROOT / "build" / "reports" / "Python汉化词法总表-v7.xlsx"
V6 = ROOT / "build" / "reports" / "_v6"

sys.path.insert(0, str(ROOT / "tools"))
from v6_export import mech  # noqa: E402

HDRS = ["母集", "子分类", "名称", "中文翻译", "种类", "说明", "关联",
        "命令词", "提示词", "限定词", "状态", "严重度", "红字评审", "建议", "备注问题", "来源"]
COL = {h: i + 1 for i, h in enumerate(HDRS)}
SEV_FILL = {"高": "FFC7CE", "中": "FFCC99", "低": "FFFF99"}

EMPTY = None

# (母集, 名称, 列, 旧值, 新值, 依据)
EDITS = [
    ("字面量", "None", "命令词", "查值", "无值", "您定：None=无值"),
    ("字面量", "None", "中文翻译", "空值", "无值", "与命令词一致，同时解掉与 pass「空值」的撞名"),
    ("内置函数", "iter", "命令词", "迭代器", "同步项", "您定：iter=同步项"),
    ("内置函数", "aiter", "命令词", "迭代器", "异步项", "您定：aiter=异步项"),
    ("字面量", "_", "说明", "下划线仅可夹在数值之间",
     "下划线仅可夹在数值之间；中文习惯按万进制每 4 位一组，如 12_3045_6789", "您定：分隔符按万位进制"),
    # 命令词与限定词同形：能改则改
    ("内置类型", "float", "限定词", "浮点", "浮点值", "与命令词「浮点」同形，按您授权改限定词"),
    ("字面量", "1.5", "限定词", "浮点", "浮点值", "与命令词「浮点」同形，按您授权改限定词"),
    ("内置函数", "round", "限定词", "浮点", "浮点值", "与命令词「浮点」同形，按您授权改限定词"),
    ("运算符", "/", "限定词", "浮点", "浮点值", "与命令词「浮点」同形，按您授权改限定词"),
    ("内置类型", "complex", "限定词", "复数", "复数值", "与命令词「复数」同形，按您授权改限定词"),
    ("字面量", "1j", "限定词", "复数", "复数值", "与命令词「复数」同形，按您授权改限定词"),
    ("内置类型", "slice", "限定词", "切片", "切片对象", "与命令词「切片」同形，按您授权改限定词"),
    ("标准库模块", "reprlib", "限定词", "表示", "受限表示", "与命令词「表示」同形；说明里本就是「受限表示」"),
    ("特殊方法", "__round__", "限定词", "舍入", "舍入运算", "与命令词「舍入」同形，按您授权改限定词"),
    ("标准库模块", "enum", "限定词", "枚举", "枚举库", "与命令词「枚举」同形，按您授权改限定词"),
    ("标准库模块", "py_compile", "限定词", "编译", "预编译", "与命令词「编译」同形，按您授权改限定词"),
    # 命令词与限定词同形：给不出更具体标签的直接删
    ("字面量", "True", "限定词", "正确", EMPTY, "与命令词「正确」同形，按您授权删除限定词"),
    ("字面量", "False", "限定词", "错误", EMPTY, "与命令词「错误」同形，按您授权删除限定词"),
    ("内置类型", "object", "限定词", "对象", EMPTY, "与 Ellipsis 的命令词「对象」同形，按您授权删除限定词"),
    ("内置函数", "getattr", "限定词", "对象", EMPTY, "与 Ellipsis 的命令词「对象」同形，按您授权删除限定词"),
    ("内置函数", "setattr", "限定词", "对象", EMPTY, "与 Ellipsis 的命令词「对象」同形，按您授权删除限定词"),
    ("内置函数", "delattr", "限定词", "对象", EMPTY, "与 Ellipsis 的命令词「对象」同形，按您授权删除限定词"),
    ("内置函数", "eval", "限定词", "对象", EMPTY, "与 Ellipsis 的命令词「对象」同形，按您授权删除限定词"),
    ("内置函数", "exec", "限定词", "对象", EMPTY, "与 Ellipsis 的命令词「对象」同形，按您授权删除限定词"),
    ("内置函数", "breakpoint", "限定词", "对象", EMPTY, "与 Ellipsis 的命令词「对象」同形，按您授权删除限定词"),
]

# 语法构造里 async 的形态词：把「排名」替换成「排步」
WORD_FIX = {"语法构造": [("排名", "排步", "async 已定「排步」，形态里仍写「排名」")]}

# 用户已确认、无需改动、只在审计页标「已确认」的词元
CONFIRMED = {"else": "您定：若则（承接判断）", "elif": "您定：否则（否则判别）",
             "import": "您定：领域", "from": "您定：导入", "async": "您定：排步"}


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
    wb = openpyxl.load_workbook(SRC)
    t = wb["总表"]

    rows, idx = [], {}
    parent = sub = ""
    for r in range(2, t.max_row + 1):
        vals = [t.cell(r, c).value for c in range(1, 17)]
        if vals[0]:
            parent = vals[0]
        if vals[1]:
            sub = vals[1]
        if not any(v not in (None, "") for v in vals[2:]):
            continue
        d = {"row": r, "母集": parent, "子分类": sub, **dict(zip(HDRS[2:], vals[2:]))}
        rows.append(d)
        idx[(parent, d["名称"])] = d

    changed = []
    for pm, name, col, old, new, why in EDITS:
        x = idx.get((pm, name))
        assert x is not None, f"找不到 {pm}/{name}"
        cur = t.cell(x["row"], COL[col]).value
        assert (cur if cur is not None else None) == old, f"{name}.{col} 期望 {old!r}，实际 {cur!r}"
        t.cell(x["row"], COL[col]).value = new
        changed.append((x["row"], x["母集"], name, col, old, new, why))
        x[col] = new

    for pm, pairs in WORD_FIX.items():
        for x in rows:
            if x["母集"] != pm:
                continue
            for old, new, why in pairs:
                v = x.get("提示词")
                if isinstance(v, str) and old in v:
                    t.cell(x["row"], COL["提示词"]).value = v.replace(old, new)
                    changed.append((x["row"], pm, x["名称"], "提示词", v,
                                    v.replace(old, new), why))
                    x["提示词"] = v.replace(old, new)

    changed.sort(key=lambda c: c[0])
    edited_rows = {c[0] for c in changed}

    # ---------- 审计页（按 v7 实际状态重算机械项 + 沿用语义项） ----------
    fresh = mech(rows)
    def find_semantic():
        return load_findings_semantic()

    findings = []
    for it in fresh:
        findings.append({"来源": "机械检查", "类型": it["类型"], "严重度": it["严重度"],
                         "行号": it["行号"], "位置": it["位置"], "问题": it["问题"], "建议": it["建议"]})
    for f in sorted(glob.glob(str(V6 / "out_lex_*.json"))):
        for it in json.load(open(f, encoding="utf-8")):
            findings.append({"来源": "语义审计(改前)","类型": it["问题类型"], "严重度": it["严重度"],
                             "行号": int(it["行号"]), "位置": "", "问题": it["问题"], "建议": it["建议"]})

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
    confirmed_rows = {x["row"] for x in rows if x["名称"] in CONFIRMED}
    # 因本次改动而间接消除的旧问题：(行号) -> 追加说明
    OVERRIDES = {103: "（已因 None 改成「无值」而消除）"}
    for i, f in enumerate(findings, 2):
        row_no = f["行号"]
        位置 = f["位置"] or (f"{by_row[row_no]['母集']}/{by_row[row_no]['名称']}" if row_no in by_row else "")
        advice = f["建议"]
        if row_no in OVERRIDES:
            处理 = "已按决定处理"
            advice = (advice + OVERRIDES[row_no]).strip()
        elif row_no in edited_rows:
            处理 = "已按决定处理"
        elif row_no in confirmed_rows:
            处理 = "已确认"
        else:
            处理 = "仅提示" if f["严重度"] == "低" else "待决定"
        for j, v in enumerate([f["严重度"], f["来源"], f["类型"], row_no or None,
                               位置, f["问题"], advice, 处理], 1):
            c = ws.cell(i, j)
            c.value = v
            c.fill = PatternFill("solid", fgColor=SEV_FILL[f["严重度"]])
            c.alignment = Alignment(vertical="center", wrap_text=(j in (5, 6, 7)))
    ws.freeze_panes = "A2"
    for col, w in (("A", 7), ("B", 14), ("C", 10), ("D", 7), ("E", 26), ("F", 46), ("G", 46), ("H", 12)):
        ws.column_dimensions[col].width = w

    # ---------- 变更记录页 ----------
    if "变更记录" in wb.sheetnames:
        del wb["变更记录"]
    cs = wb.create_sheet("变更记录")
    ch = ["行号", "母集", "名称", "列", "旧值", "新值", "依据"]
    for i, h in enumerate(ch, 1):
        c = cs.cell(1, i)
        c.value = h
        c._style = copy(t.cell(1, 1)._style)
    for i, (r, pm, name, col, old, new, why) in enumerate(changed, 2):
        for j, v in enumerate([r, pm, name, col, old if old is not None else "（空）",
                               new if new is not None else "（空）", why], 1):
            c = cs.cell(i, j)
            c.value = v
            c.alignment = Alignment(vertical="center", wrap_text=(j in (5, 6, 7)))
    cs.freeze_panes = "A2"
    for col, w in (("A", 7), ("B", 12), ("C", 20), ("D", 8), ("E", 18), ("F", 22), ("G", 52)):
        cs.column_dimensions[col].width = w

    # ---------- 说明页 ----------
    s = wb["说明"]
    s.cell(1, 1).value = "Python 汉化词法总表 v7"
    notes = [
        ("v7 依据", "按您 11-22 的决定只动命名词：None=无值、iter=同步项、aiter=异步项；"
                    "async=排步、else=若则、elif=否则、import=领域、from=导入 本来就一致，未动。"),
        ("v7 数字分隔", "「_」按万进制每 4 位一组（12_3045_6789 = 十二亿三千零四十五万六千七百八十九）；"
                        "英文千位写法 1_230_456_789 保留在「名称」列作对照。"),
        ("v7 同形处理", "12 处「命令词与限定词同形」已清：能给更具体标签的改名（浮点→浮点值、复数→复数值、"
                        "切片→切片对象、表示→受限表示、舍入→舍入运算、枚举→枚举库、编译→预编译），"
                        "给不出的按您授权直接删（True/False 与 object/getattr/setattr/delattr/eval/exec/breakpoint）。"),
        ("v7 形态词", "语法构造里 async 的形态词「排名」统一改成「排步」（3 行）。"),
        ("v7 逐格可查", "所有改动都列在「变更记录」页（行号/列/旧值/新值/依据），共 " + str(len(changed)) + " 处。"),
        ("v7 仍未定", "审计页「待决定」还剩这些属于命名取舍的：pass 命令词「空值」是否改、"
                      "Ellipsis 命令词「对象」是否改「省略号」、__and__/__or__ 是否改「__按位与__/__按位或__」、"
                      "字母表两行名称 m/n 颠倒、__rdivmod__ 重复行是否删。"),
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
    print("改动", len(changed), "处；审计", len(findings), "条；机械(新)", len(fresh))


def load_findings_semantic():
    return []


if __name__ == "__main__":
    main()
