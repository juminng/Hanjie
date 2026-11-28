"""v5 准备：导出 v4 数据为 JSON（供子代理分片审阅/翻译），并做机械性检查。

输出目录 build/reports/_v5/：
  lex_rows.json   总表 640 行（母集/子分类已向下填充合并单元格）
  api_rows.json   标准库API 474 行
  mech_findings.json 机械检查结果
"""
from __future__ import annotations

import json
import re
import collections
from pathlib import Path

import openpyxl

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "build" / "reports" / "Python汉化词法总表-v4.xlsx"
OUT = ROOT / "build" / "reports" / "_v5"
OUT.mkdir(parents=True, exist_ok=True)

HDRS = ["母集", "子分类", "名称", "中文翻译", "种类", "说明", "关联",
        "命令词", "提示词", "限定词", "状态", "严重度", "红字评审", "建议", "备注问题", "来源"]


def load():
    wb = openpyxl.load_workbook(SRC)
    ws = wb["总表"]
    rows = []
    parent = sub = ""
    for r in range(2, ws.max_row + 1):
        vals = [ws.cell(r, c).value for c in range(1, 17)]
        if vals[0]:
            parent = vals[0]
        if vals[1]:
            sub = vals[1]
        if not any(v not in (None, "") for v in vals[2:]):
            continue
        vals[0], vals[1] = parent, sub
        rows.append(dict(zip(HDRS, vals)))
    api_ws = wb["标准库API"]
    api = []
    for r in range(2, api_ws.max_row + 1):
        m, n, k, d = (api_ws.cell(r, c).value for c in range(1, 5))
        if not n:
            continue
        api.append({"模块": m, "名称": n, "类型": k, "英文": (d or "").strip()})
    return rows, api


def mech(rows):
    f = []

    def add(kind, sev, row_no, where, detail):
        f.append({"来源": "机械检查", "类型": kind, "严重度": sev,
                  "行号": row_no, "位置": where, "问题": detail, "建议": ""})

    seen = collections.defaultdict(list)
    for i, x in enumerate(rows, 2):
        seen[(x["母集"], x["名称"])].append(i)
    for (p, n), idx in seen.items():
        if len(idx) > 1:
            add("重名", "高", idx[0], f"{p}/{n}",
                f"表内第 {'、'.join(map(str, idx))} 行重复出现 {len(idx)} 次")

    t = collections.defaultdict(list)
    for i, x in enumerate(rows, 2):
        tr = (x["中文翻译"] or "").strip()
        if tr:
            t[(x["母集"], tr)].append((i, x["名称"]))
    for (p, tr), items in t.items():
        names = {n for _, n in items}
        if len(names) > 1:
            add("译名撞车", "中", items[0][0], f"{p} / {tr}",
                "；".join(f"{n}（行{i}）" for i, n in items))

    for i, x in enumerate(rows, 2):
        miss = [k for k in ("名称", "中文翻译", "种类", "说明", "关联") if not (x[k] or "").strip()]
        if miss:
            add("空字段", "中", i, f"{x['母集']}/{x['名称']}", "缺：" + "、".join(miss))

    ascii_only = re.compile(r"[A-Za-z0-9_\.\-\+\\/*=<>&|^~%@#${}\[\]()'\":,;! ]+")
    for i, x in enumerate(rows, 2):
        name = x["名称"] or ""
        tr = (x["中文翻译"] or "").strip()
        if tr and ascii_only.fullmatch(tr) and re.search(r"[A-Za-z]", tr):
            add("译名未汉化", "低", i, f"{name}", f"中文翻译仍是 ASCII：{tr}")

    for i, x in enumerate(rows, 2):
        cmd = x["命令词"] or ""
        if cmd != cmd.strip():
            add("命令词空白", "低", i, f"{x['名称']}", f"命令词首尾有空白：{cmd!r}")

    return f


def main():
    rows, api = load()
    finds = mech(rows)
    (OUT / "lex_rows.json").write_text(json.dumps(rows, ensure_ascii=False, indent=0), encoding="utf-8")
    (OUT / "api_rows.json").write_text(json.dumps(api, ensure_ascii=False, indent=0), encoding="utf-8")
    (OUT / "mech_findings.json").write_text(json.dumps(finds, ensure_ascii=False, indent=0), encoding="utf-8")
    print("lex_rows", len(rows), "api_rows", len(api), "findings", len(finds))
    for k, v in collections.Counter((x["类型"], x["严重度"]) for x in finds).items():
        print(k, v)


if __name__ == "__main__":
    main()
