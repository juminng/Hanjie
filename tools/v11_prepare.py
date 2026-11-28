"""v11 准备：把 474 条标准库 API 切成命名分片；导出已有命令词供查重。"""
from __future__ import annotations

import glob
import json
import math
from pathlib import Path

import openpyxl

ROOT = Path(__file__).resolve().parents[1]
V10 = ROOT / "build" / "reports" / "Python汉化词法总表-v10.xlsx"
D10 = ROOT / "build" / "reports" / "_v10"
OUT = ROOT / "build" / "reports" / "_v11"
OUT.mkdir(parents=True, exist_ok=True)
PER = 80


def main():
    wb = openpyxl.load_workbook(V10)
    t = wb["总表"]
    cmds = []
    for r in range(2, t.max_row + 1):
        c = str(t.cell(r, 8).value or "").strip()
        if c:
            for w in c.split("、"):
                if w.strip():
                    cmds.append((w.strip(), t.cell(r, 1).value or "", t.cell(r, 3).value))

    sy = wb["数理化符号"]
    for r in range(2, sy.max_row + 1):
        n = str(sy.cell(r, 4).value or "").strip()
        if n:
            cmds.append((n, "数理化", sy.cell(r, 3).value))

    seen, lines = set(), []
    for w, pm, nm in cmds:
        if w in seen:
            continue
        seen.add(w)
        lines.append(f"{w}\t{pm}\t{nm}")
    (OUT / "existing_cmds.txt").write_text("\n".join(sorted(lines)), encoding="utf-8")
    print("已有命令词", len(lines))

    api = wb["标准库API"]
    items = []
    for r in range(2, api.max_row + 1):
        mod, name = api.cell(r, 1).value, api.cell(r, 2).value
        if not name:
            continue
        items.append({"行号": r, "模块": mod, "名称": name, "类型": api.cell(r, 3).value,
                      "英文": api.cell(r, 4).value, "中文说明": api.cell(r, 5).value,
                      "常用度": api.cell(r, 6).value})
    print("API", len(items))
    n = math.ceil(len(items) / PER)
    for i in range(n):
        part = items[i * PER:(i + 1) * PER]
        (OUT / f"api_chunk_{i + 1:02d}.json").write_text(
            json.dumps({"chunk": i + 1, "total": n, "items": part}, ensure_ascii=False, indent=1),
            encoding="utf-8")
    print("分片", n)


if __name__ == "__main__":
    main()
