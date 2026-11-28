"""生成 v11：把标准库 API 与数理化符号并入总表，并落实 = / ?= 的定义。"""
from __future__ import annotations

import collections
import glob
import json
from copy import copy
from pathlib import Path

import openpyxl
from openpyxl.styles import Alignment, PatternFill

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "build" / "reports" / "Python汉化词法总表-v10.xlsx"
DST = ROOT / "build" / "reports" / "Python汉化词法总表-v11.xlsx"
D11 = ROOT / "build" / "reports" / "_v11"

HDRS = ["母集", "子分类", "名称", "中文翻译", "种类", "说明", "关联",
        "命令词", "提示词", "限定词", "状态", "严重度", "红字评审", "建议", "备注问题", "来源"]
COL = {h: i + 1 for i, h in enumerate(HDRS)}
SEV_FILL = {"高": "FFC7CE", "中": "FFCC99", "低": "FFFF99"}


def load_api_proposals():
    out = {}
    for f in sorted(glob.glob(str(D11 / "out_api_*.json"))):
        for it in json.load(open(f, encoding="utf-8")):
            out[int(it["行号"])] = it
    return out


def main():
    wb = openpyxl.load_workbook(SRC)
    t = wb["总表"]
    api_ws = wb["标准库API"]
    sym_ws = wb["数理化符号"]
    props = load_api_proposals()
    print("API 提案", len(props))

    changes = []

    def rec(r, pm, name, col, old, new, why):
        changes.append((r, pm, name, col, old, new, why))

    # ---------- 1. = 与 ?= 的定义 ----------
    for r in range(2, t.max_row + 1):
        nm = t.cell(r, 3).value
        if nm == "=":
            old = [t.cell(r, c).value for c in (4, 6, 8, 9)]
            t.cell(r, 4).value = "等号"
            t.cell(r, 6).value = "对称判等与赋值：x=1 与 1=x 等价，判对错时两式同值"
            t.cell(r, 8).value = "="
            t.cell(r, 9).value = "等、等于、赋、赋予"
            for c, new in ((4, "等号"), (6, "对称判等与赋值：x=1 与 1=x 等价，判对错时两式同值"),
                           (8, "="), (9, "等、等于、赋、赋予")):
                rec(r, "运算符", "=", HDRS[c - 1], old[[4, 6, 8, 9].index(c)], new,
                    "您 11-23 定的 = 语义：对称判等 + 赋值，命令词 =，提示词 等/等于/赋/赋予")
        if nm == "==":
            old_cmd, old_hint = t.cell(r, 8).value, t.cell(r, 9).value
            t.cell(r, 8).value = "?="
            t.cell(r, 9).value = "等、等于、同价于"
            rec(r, "运算符", "==", "命令词", old_cmd, "?=", "您 11-23：Python 的 == 在汉界写作 ?=")
            rec(r, "运算符", "==", "提示词", old_hint, "等、等于、同价于", "同上")

    # ---------- 2. 追加标准库 API ----------
    start = t.max_row + 1
    used_cmd = set()
    for r in range(2, start):
        for w in str(t.cell(r, 8).value or "").split("、"):
            if w.strip():
                used_cmd.add(w.strip())

    api_rows = []
    r = start
    for i in range(2, api_ws.max_row + 1):
        mod, name = api_ws.cell(i, 1).value, api_ws.cell(i, 2).value
        if not name:
            continue
        p = props.get(i, {})
        中文名 = str(p.get("中文名") or "").strip()
        命令词 = str(p.get("命令词") or "").strip()
        语句 = str(p.get("语句形式") or "").strip()
        base = 命令词 or 中文名 or name
        cand, k = base, 2
        while cand in used_cmd:
            cand = base + {2: "值", 3: "式", 4: "法", 5: "法二"}.get(k, str(k))
            k += 1
        used_cmd.add(cand)
        row_vals = ["标准库API", mod, f"{mod}.{name}", 中文名 or name,
                    api_ws.cell(i, 3).value, api_ws.cell(i, 5).value or "",
                    f"常用度：{api_ws.cell(i, 6).value or ''}", cand, 语句,
                    None, None, None, None, None, None, "标准库API"]
        for c in range(1, 17):
            cell = t.cell(r, c)
            cell.value = row_vals[c - 1]
            cell.alignment = Alignment(vertical="center", wrap_text=(c in (6, 7, 9)))
        api_rows.append(r)
        r += 1

    # ---------- 3. 追加数理化 ----------
    # 先收集已存在的符号名（运算符/分隔符/字面量），数理化里重复的不再重复登记
    sym_existing = set()
    pm_cur = ""
    for rr in range(2, start):
        if t.cell(rr, 1).value:
            pm_cur = t.cell(rr, 1).value
        if pm_cur in ("运算符", "分隔符", "字面量"):
            v = t.cell(rr, 3).value
            if v:
                sym_existing.add(str(v))
    sym_rows = []
    seen_sym, seen_tr = set(), set()

    def uniq(v, seen, subject):
        if v not in seen:
            return v
        k = 2
        while True:
            cand = f"{v}（{subject}{'' if k == 2 else k}）"
            if cand not in seen:
                return cand
            k += 1

    for i in range(2, sym_ws.max_row + 1):
        nota = str(sym_ws.cell(i, 3).value or "").strip()
        if not nota:
            continue
        cn = str(sym_ws.cell(i, 4).value or "").strip()
        subject = sym_ws.cell(i, 1).value
        if nota in sym_existing and len(nota) <= 3:
            continue  # 与运算符/分隔符/字面量重名，不重复登记
        name = uniq(nota, seen_sym, subject)
        seen_sym.add(name)
        tr = uniq(cn or nota, seen_tr, subject)
        seen_tr.add(tr)
        base = tr
        cand, k = base, 2
        while cand in used_cmd:
            cand = base + {2: "符", 3: "式", 4: "二", 5: "三"}.get(k, str(k))
            k += 1
        used_cmd.add(cand)
        row_vals = ["数理化", subject, name, tr, sym_ws.cell(i, 2).value,
                    sym_ws.cell(i, 6).value, f"读法：{sym_ws.cell(i, 5).value or ''}",
                    cand, sym_ws.cell(i, 5).value, None, None, None, None, None, None, "数理化符号"]
        for c in range(1, 17):
            cell = t.cell(r, c)
            cell.value = row_vals[c - 1]
            cell.alignment = Alignment(vertical="center", wrap_text=(c in (6, 7, 9)))
        sym_rows.append(r)
        r += 1

    print("追加后总行", t.max_row, "| API", len(api_rows), "| 数理化", len(sym_rows))

    # ---------- 3b. API 的同模块译名撞车：get/set 等成对项分开 ----------
    def tr_dup_fix():
        groups = collections.defaultdict(list)
        for rr in api_rows:
            groups[(t.cell(rr, 1).value, t.cell(rr, 2).value, t.cell(rr, 4).value)].append(rr)
        fixed = 0
        for (pm, sub, tr), rrs in groups.items():
            if len(rrs) < 2:
                continue
            for rr in rrs:
                name = str(t.cell(rr, 3).value).split(".")[-1]
                new = None
                if name.startswith("get_") and not tr.startswith("取"):
                    new = "取" + tr
                elif name.startswith("set_") and not tr.startswith("设"):
                    new = "设" + tr
                elif name.startswith("add_") and not tr.startswith("加"):
                    new = "加" + tr
                else:
                    new = f"{tr}（{t.cell(rr, 8).value}）"
                t.cell(rr, 4).value = new
                fixed += 1
        return fixed

    print("API 译名消歧", tr_dup_fix())

    # ---------- 4. 重建母集/子分类合并 ----------
    for m in list(t.merged_cells.ranges):
        t.unmerge_cells(str(m))
    # 拆开后先把母集/子分类向下填充，否则合并会丢值
    pm = sub = ""
    for rr in range(2, t.max_row + 1):
        if t.cell(rr, 1).value:
            pm = t.cell(rr, 1).value
        else:
            t.cell(rr, 1).value = pm
        if t.cell(rr, 2).value:
            sub = t.cell(rr, 2).value
        else:
            t.cell(rr, 2).value = sub

    def merge_block(col, keyfn):
        i = 2
        while i <= t.max_row:
            v = keyfn(i)
            j = i
            while j + 1 <= t.max_row and keyfn(j + 1) == v and v:
                j += 1
            if j > i:
                t.merge_cells(start_row=i, start_column=col, end_row=j, end_column=col)
            i = j + 1

    merge_block(1, lambda rr: t.cell(rr, 1).value)
    merge_block(2, lambda rr: (t.cell(rr, 1).value, t.cell(rr, 2).value))
    print("合并数", len(t.merged_cells.ranges))

    # ---------- 5. 说明 / 变更记录 ----------
    s = wb["说明"]
    s.cell(1, 1).value = "Python 汉化词法总表 v11"
    notes = [
        ("v11 合并", f"标准库 API {len(api_rows)} 行与数理化 {len(sym_rows)} 行并入总表，总行数 {t.max_row - 1}。"
                    "母集新增「标准库API」「数理化」，子分类分别是模块名与学科。"),
        ("v11 = 定义", "`=` 是关键字兼运算符，保持唯一：x=1 与 1=x 等价，判对错时两式同值；命令词 `=`，提示词 等/等于/赋/赋予。"
                      "Python 的 `==` 在汉界写作 `?=`。"),
        ("v11 API 命令", "标准库 API 的「中文说明」保留为说明，另加「命令词」——可直接写进代码的中文命令，"
                       "「提示词」放中文语句示例（如「列出 目录 的 文件」）。"),
        ("v11 符号", "数理化 338 条的记法进「名称」，中文名进「中文翻译」，读法进「提示词」，用途进「说明」。"),
    ]
    st = s.max_row + 1
    for i, (k, v) in enumerate(notes):
        a, b = s.cell(st + i, 1), s.cell(st + i, 2)
        a.value, b.value = k, v
        b.alignment = Alignment(vertical="top", wrap_text=True)

    cs = wb["变更记录"]
    r0 = cs.max_row + 1
    for i, (rr, pm, name, col, old, new, why) in enumerate(changes):
        for j, v in enumerate(["v11", rr, pm, name, col,
                               old if old not in (None, "") else "（空）",
                               new if new not in (None, "") else "（空）", why], 1):
            cell = cs.cell(r0 + i, j)
            cell.value = v
            cell.alignment = Alignment(vertical="center", wrap_text=(j in (7, 8)))

    wb.save(DST)
    print("saved", DST)


if __name__ == "__main__":
    main()
