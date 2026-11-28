"""v10 准备：把 97 个「中文翻译仍是 ASCII」的模块行切片给子代理去查文档取名。"""
from __future__ import annotations

import json
import math
import re
from pathlib import Path

import openpyxl

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "build" / "reports" / "Python汉化词法总表-v9.xlsx"
OUT = ROOT / "build" / "reports" / "_v10"
OUT.mkdir(parents=True, exist_ok=True)
PER = 25

ASC = re.compile(r"^[A-Za-z0-9_\.\+\- ]+$")


def main():
    t = openpyxl.load_workbook(SRC)["总表"]
    items = []
    parent = ""
    for r in range(2, t.max_row + 1):
        if t.cell(r, 1).value:
            parent = t.cell(r, 1).value
        name = t.cell(r, 3).value
        if not name:
            continue
        tr = str(t.cell(r, 4).value or "").strip()
        if tr and ASC.match(tr) and re.search("[A-Za-z]", tr):
            items.append({
                "行号": r, "母集": parent, "名称": name, "现有中文翻译": tr,
                "种类": t.cell(r, 5).value, "说明": t.cell(r, 6).value,
                "关联": t.cell(r, 7).value, "命令词": t.cell(r, 8).value,
            })
    print("待查", len(items))
    n = math.ceil(len(items) / PER)
    for i in range(n):
        part = items[i * PER:(i + 1) * PER]
        (OUT / f"mod_chunk_{i + 1:02d}.json").write_text(
            json.dumps({"chunk": i + 1, "total": n, "items": part}, ensure_ascii=False, indent=1),
            encoding="utf-8")
    print("分片", n)


if __name__ == "__main__":
    main()
