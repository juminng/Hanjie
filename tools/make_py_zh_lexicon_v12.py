"""v12：落实 ?= 的四列定义，并把「==」从所有汉语列里清出去。"""
from __future__ import annotations

import sys
from copy import copy
from pathlib import Path

import openpyxl
from openpyxl.styles import Alignment

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "build" / "reports" / "Python汉化词法总表-v11.xlsx"
DST = ROOT / "build" / "reports" / "Python汉化词法总表-v12.xlsx"

HDRS = ["母集", "子分类", "名称", "中文翻译", "种类", "说明", "关联",
        "命令词", "提示词", "限定词", "状态", "严重度", "红字评审", "建议", "备注问题", "来源"]
COL = {h: i + 1 for i, h in enumerate(HDRS)}


def main():
    wb = openpyxl.load_workbook(SRC)
    t = wb["总表"]
    changes = []

    # ---- 1. == 行的四列 ----
    for r in range(2, t.max_row + 1):
        if t.cell(r, 3).value != "==":
            continue
        plan = [("中文翻译", "等于号", "求等号"), ("命令词", "?=", "?="),
                ("提示词", "等、等于、同价于", "求等"), ("限定词", "比较", "查价判别式")]
        for col, old, new in plan:
            cur = t.cell(r, COL[col]).value
            if cur == new:
                continue
            t.cell(r, COL[col]).value = new
            changes.append((r, "运算符", "==", col, cur, new, "您 11-23 定稿：?= 的译名/提示词/限定词"))
        break

    # ---- 2. 汉语列里清掉 == ----
    purge_cols = ["中文翻译", "说明", "关联", "命令词", "提示词", "限定词", "建议", "备注问题"]
    purged = 0
    for r in range(2, t.max_row + 1):
        for col in purge_cols:
            v = t.cell(r, COL[col]).value
            if isinstance(v, str) and "==" in v:
                new = v.replace("==", "?=")
                t.cell(r, COL[col]).value = new
                changes.append((r, t.cell(r, 1).value, t.cell(r, 3).value, col, v, new,
                                "汉语语境不允许出现 ==，统一写成 ?="))
                purged += 1
    print("清理 ==", purged, "格")

    # ---- 3. 说明 ----
    s = wb["说明"]
    s.cell(1, 1).value = "Python 汉化词法总表 v12"
    notes = [
        ("v12 ?= 定稿", "`?=` 四列按您的指定：中文翻译「求等号」、命令词 `?=`、提示词「求等」、限定词「查价判别式」。"
                      "Python 的 `==` 在汉界写作 `?=`，名称列保留 Python 记法供对照。"),
        ("v12 清 == ", f"汉语列（中文翻译/说明/关联/命令词/提示词/限定词/建议/备注）里出现的 `==` 全部改成 `?=`，共 {purged} 格；"
                     "名称列不动——那一列是 Python 原文，作用是与原文对照。"),
        ("v12 符号", "数理化里的符号不与运算符重复登记（您说的「符号不用重复」），重复项已在上版剔除。"),
    ]
    st = s.max_row + 1
    for i, (k, v) in enumerate(notes):
        a, b = s.cell(st + i, 1), s.cell(st + i, 2)
        a.value, b.value = k, v
        b.alignment = Alignment(vertical="top", wrap_text=True)

    cs = wb["变更记录"]
    r0 = cs.max_row + 1
    for i, (rr, pm, name, col, old, new, why) in enumerate(changes):
        for j, v in enumerate(["v12", rr, pm, name, col,
                               old if old not in (None, "") else "（空）",
                               new if new not in (None, "") else "（空）", why], 1):
            cell = cs.cell(r0 + i, j)
            cell.value = v
            cell.alignment = Alignment(vertical="center", wrap_text=(j in (7, 8)))

    wb.save(DST)
    print("saved", DST, "| 改动", len(changes))


if __name__ == "__main__":
    main()
