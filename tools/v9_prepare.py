"""v9 准备：把 v8 的命名词压成 agent 可读的分片，并统计缺口。

输出 build/reports/_v9/
  lex_all.json       全部行（含笔画信息）
  cmd_chunk_XX.json  待补命令词的分片
  punct_gap.json     Python 标点/运算符 与表内已有对象的差集
  stats.json         统计摘要
"""
from __future__ import annotations

import json
import io
import keyword
import math
import tokenize
import collections
from pathlib import Path

import openpyxl

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "build" / "reports" / "Python汉化词法总表-v8.xlsx"
GLYPH = ROOT / "data" / "glyphs" / "index_8105.jsonl"
OUT = ROOT / "build" / "reports" / "_v9"
OUT.mkdir(parents=True, exist_ok=True)

HDRS = ["母集", "子分类", "名称", "中文翻译", "种类", "说明", "关联",
        "命令词", "提示词", "限定词", "状态", "严重度", "红字评审", "建议", "备注问题", "来源"]


def load_glyph():
    g = {}
    for line in GLYPH.read_text(encoding="utf-8").splitlines():
        d = json.loads(line)
        g[d["char"]] = {"strokes": d["strokes"], "radical": d["radical"],
                        "radical_name": d["radical_name"], "level": d["level"],
                        "residual": d["residual"], "ord": d["ord"]}
    return g


def rows():
    wb = openpyxl.load_workbook(SRC)
    t = wb["总表"]
    out, parent, sub = [], "", ""
    for r in range(2, t.max_row + 1):
        vals = [t.cell(r, c).value for c in range(1, 17)]
        if vals[0]:
            parent = vals[0]
        if vals[1]:
            sub = vals[1]
        if not any(v not in (None, "") for v in vals[2:]):
            continue
        vals[0], vals[1] = parent, sub
        d = dict(zip(HDRS, vals))
        d["行号"] = r
        out.append(d)
    return out


PY_OPS = [
    "(", ")", "[", "]", "{", "}", ",", ":", ";", ".", "->", "\\", "#", "@",
    "=", "+", "-", "*", "/", "//", "%", "**", "&", "|", "^", "~", "<<", ">>",
    "<", ">", "<=", ">=", "==", "!=",
    "+=", "-=", "*=", "/=", "//=", "%=", "**=", "&=", "|=", "^=", "<<=", ">>=", "@=", ":=",
    '"', "'", '"""', "'''", "f", "r", "b", "!", "...",
]


def main():
    g = load_glyph()
    rs = rows()
    for d in rs:
        cmd = str(d["命令词"] or "").strip()
        d["命令词字数"] = len(cmd)
        chars = []
        for ch in cmd:
            info = g.get(ch)
            chars.append({"ch": ch, "strokes": info["strokes"] if info else None,
                          "radical": info["radical"] if info else None,
                          "level": info["level"] if info else None} if info else {"ch": ch, "strokes": None})
        d["命令词笔画"] = chars
    (OUT / "lex_all.json").write_text(json.dumps(rs, ensure_ascii=False, indent=0), encoding="utf-8")

    empty = [d for d in rs if not str(d["命令词"] or "").strip()]
    by = collections.Counter(d["母集"] for d in empty)
    total = collections.Counter(d["母集"] for d in rs)
    print("总行", len(rs), "| 缺命令词", len(empty))
    for k in total:
        print(f"  {k:<8}{total[k]:>4} 行，缺 {by.get(k, 0)}")

    # 分片：按母集切，单片 ≤ 60 条
    groups = collections.defaultdict(list)
    for d in empty:
        groups[d["母集"]].append(d)
    chunks, cur = [], []
    for pm, items in groups.items():
        for d in items:
            cur.append({"行号": d["行号"], "母集": pm, "子分类": d["子分类"], "名称": d["名称"],
                        "中文翻译": d["中文翻译"], "种类": d["种类"], "说明": d["说明"],
                        "关联": d["关联"], "提示词": d["提示词"], "限定词": d["限定词"]})
            if len(cur) >= 60:
                chunks.append(cur)
                cur = []
    if cur:
        chunks.append(cur)
    for i, c in enumerate(chunks, 1):
        (OUT / f"cmd_chunk_{i:02d}.json").write_text(
            json.dumps({"chunk": i, "total": len(chunks), "items": c}, ensure_ascii=False, indent=1),
            encoding="utf-8")
    print("命令词分片", len(chunks))

    # Python 标点/运算符覆盖
    have = set()
    for d in rs:
        if d["母集"] in ("运算符", "分隔符", "字面量"):
            have.add(str(d["名称"] or "").strip())
    missing = [op for op in PY_OPS if op not in have]
    (OUT / "punct_gap.json").write_text(json.dumps(
        {"已有": sorted(have), "缺": missing}, ensure_ascii=False, indent=1), encoding="utf-8")
    print("已有符号", len(have), "| 缺", len(missing), missing)

    # 笔画覆盖
    chars = collections.Counter()
    for d in rs:
        for ch in str(d["命令词"] or ""):
            chars[ch] += 1
    miss = [c for c in chars if c not in g]
    print("命令词用字", len(chars), "| 8105 表外", len(miss), miss[:20])

    stats = {
        "行数": len(rs), "缺命令词": len(empty),
        "按母集缺": dict(by), "按母集总": dict(total),
        "命令词分片": len(chunks),
        "标点缺": missing,
        "命令词用字": len(chars), "表外字": miss,
        "平均命令词字数": round(sum(len(str(d["命令词"] or "")) for d in rs if d["命令词"]) /
                          max(1, sum(1 for d in rs if d["命令词"])), 2),
    }
    (OUT / "stats.json").write_text(json.dumps(stats, ensure_ascii=False, indent=1), encoding="utf-8")


if __name__ == "__main__":
    main()
