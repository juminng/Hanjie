"""C 表准备：把 Python 与 C++ 两张总表的「名称→命令词」合并成复用词表。"""
import json
import openpyxl
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "build" / "reports" / "_c"
OUT.mkdir(parents=True, exist_ok=True)

seen = {}
for path in ("Python汉化词法总表-v12.xlsx", "C++汉化词法总表-v1.xlsx"):
    ws = openpyxl.load_workbook(ROOT / "build" / "reports" / path)["总表"]
    for r in range(2, ws.max_row + 1):
        name = ws.cell(r, 3).value
        cmd = str(ws.cell(r, 8).value or "").strip()
        if not name or not cmd:
            continue
        seen.setdefault(str(name), set()).add(cmd)

lines = []
for name, cmds in sorted(seen.items()):
    lines.append(f"{name}\t{'、'.join(sorted(cmds))}")
(OUT / "reuse_cmds.tsv").write_text("\n".join(lines), encoding="utf-8")
print("复用词条", len(lines))
multi = [l for l in lines if "、" in l.split("\t", 1)[1]]
print("同名多词条", len(multi))
for l in multi[:10]:
    print("  ", l[:80])
