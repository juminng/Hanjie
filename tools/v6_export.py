"""v6 准备：读用户新改的 v4，导出数据 + 机械检查（重点：命令词唯一性）。

输出 build/reports/_v6/
  lex_rows.json / api_rows.json / mech_findings.json / lex_chunk_XX.json
"""
from __future__ import annotations

import json
import math
import re
import collections
from pathlib import Path

import openpyxl

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "build" / "reports" / "Python汉化词法总表-v4.xlsx"
OUT = ROOT / "build" / "reports" / "_v6"
OUT.mkdir(parents=True, exist_ok=True)

HDRS = ["母集", "子分类", "名称", "中文翻译", "种类", "说明", "关联",
        "命令词", "提示词", "限定词", "状态", "严重度", "红字评审", "建议", "备注问题", "来源"]
LEX_PER = 110


def load():
    wb = openpyxl.load_workbook(SRC)
    ws = wb["总表"]
    rows, parent, sub = [], "", ""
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


def split_words(v):
    if not v:
        return []
    # 只在顿号/中英文逗号处切；斜杠属于运算符本身（/=、//=），不能当分隔符
    return [w.strip() for w in re.split(r"[、，,]", str(v)) if w.strip() and w.strip() not in (" ",)].copy()


def mech(rows):
    f = []

    def add(kind, sev, row_no, where, problem, advice=""):
        f.append({"来源": "机械检查", "类型": kind, "严重度": sev, "行号": row_no,
                  "位置": where, "问题": problem, "建议": advice})

    # 1 命令词全局撞名（命令词是真正上语言的词，撞名最致命）
    cmd = collections.defaultdict(list)
    for i, x in enumerate(rows, 2):
        for w in split_words(x["命令词"]):
            cmd[w].append((i, x["名称"], x["母集"]))
    for w, items in cmd.items():
        if len({n for _, n, _ in items}) > 1:
            add("命令词撞名", "高", items[0][0], w,
                "同一命令词被 " + str(len(items)) + " 个词元共用：" +
                "、".join(f"{n}（行{i}，{p}）" for i, n, p in items),
                "保留一个，其余改名")

    # 2 命令词与限定词同形（docs 里的硬规则）
    lim = collections.defaultdict(list)
    for i, x in enumerate(rows, 2):
        for w in split_words(x["限定词"]):
            lim[w].append((i, x["名称"]))
    for w, items in cmd.items():
        if w in lim:
            add("命令词/限定词同形", "高", items[0][0], w,
                f"「{w}」既是命令词（{'、'.join(n for _, n, _ in items)}）又是限定词（{'、'.join(n for _, n in lim[w])}）",
                "按硬规则二者不得同形")

    # 3 同母集内重名 / 译名撞车
    seen = collections.defaultdict(list)
    tr = collections.defaultdict(list)
    for i, x in enumerate(rows, 2):
        seen[(x["母集"], x["名称"])].append(i)
        if (x["中文翻译"] or "").strip():
            tr[(x["母集"], x["中文翻译"].strip())].append((i, x["名称"], x["命令词"]))
    for (p, n), idx in seen.items():
        if len(idx) > 1:
            add("重名", "高", idx[0], f"{p}/{n}", f"第 {'、'.join(map(str, idx))} 行重复登记")
    for (p, t), items in tr.items():
        if len({n for _, n, _ in items}) > 1:
            add("译名撞车", "中", items[0][0], f"{p} / {t}",
                "、".join(f"{n}（行{i}，命令词={c}）" for i, n, c in items), "按语义分译")

    # 4 空字段
    for i, x in enumerate(rows, 2):
        miss = [k for k in ("名称", "中文翻译", "种类", "说明", "关联") if not str(x[k] or "").strip()]
        if miss:
            add("空字段", "中", i, f"{x['母集']}/{x['名称']}", "缺：" + "、".join(miss))

    # 5 同一母集内命令词填写不完整（全空的母集视为设计如此，不报）
    by_parent = collections.defaultdict(lambda: [0, 0])
    for i, x in enumerate(rows, 2):
        by_parent[x["母集"]][0] += 1
        if not str(x["命令词"] or "").strip():
            by_parent[x["母集"]][1] += 1
    for p, (total, empty) in by_parent.items():
        if 0 < empty < total:
            add("命令词不齐", "中", 0, p,
                f"{p} 共 {total} 行，其中 {empty} 行没有命令词，同一母集内不一致",
                "补齐或统一留空")

    # 6 中文翻译仍是 ASCII
    ascii_only = re.compile(r"[A-Za-z0-9_\.\-\+\\/*=<>&|^~%@#${}\[\]()'\":,;! ]+")
    for i, x in enumerate(rows, 2):
        t = (x["中文翻译"] or "").strip()
        if t and ascii_only.fullmatch(t) and re.search(r"[A-Za-z]", t):
            add("译名未汉化", "低", i, x["名称"], f"中文翻译仍是 ASCII：{t}")

    return f


def chunk_all(rows):
    items = []
    for idx, x in enumerate(rows, 2):
        items.append({"行号": idx, "母集": x["母集"], "子分类": x["子分类"], "名称": x["名称"],
                      "中文翻译": x["中文翻译"], "种类": x["种类"], "说明": x["说明"],
                      "关联": x["关联"], "命令词": x["命令词"], "提示词": x["提示词"],
                      "限定词": x["限定词"]})
    n = math.ceil(len(items) / LEX_PER)
    for i in range(n):
        part = items[i * LEX_PER:(i + 1) * LEX_PER]
        (OUT / f"lex_chunk_{i + 1:02d}.json").write_text(
            json.dumps({"chunk": i + 1, "total": n, "items": part}, ensure_ascii=False, indent=1),
            encoding="utf-8")
    return n


def main():
    rows, api = load()
    finds = mech(rows)
    (OUT / "lex_rows.json").write_text(json.dumps(rows, ensure_ascii=False, indent=0), encoding="utf-8")
    (OUT / "api_rows.json").write_text(json.dumps(api, ensure_ascii=False, indent=0), encoding="utf-8")
    (OUT / "mech_findings.json").write_text(json.dumps(finds, ensure_ascii=False, indent=0), encoding="utf-8")
    n = chunk_all(rows)
    print("行", len(rows), "api", len(api), "发现", len(finds), "分片", n)
    for k, v in collections.Counter((x["类型"], x["严重度"]) for x in finds).items():
        print(k, v)


if __name__ == "__main__":
    main()
