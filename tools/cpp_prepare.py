"""C++ 汉化词法总表：把 Python 总表的命令词导出，供 C++ 表复用同一套汉界词。"""
import json
import openpyxl
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "build" / "reports" / "Python汉化词法总表-v12.xlsx"
OUT = ROOT / "build" / "reports" / "_cpp"
OUT.mkdir(parents=True, exist_ok=True)

t = openpyxl.load_workbook(SRC)["总表"]
rows = []
for r in range(2, t.max_row + 1):
    name = t.cell(r, 3).value
    cmd = str(t.cell(r, 8).value or "").strip()
    if not name or not cmd:
        continue
    rows.append(f"{name}\t{cmd}")

(OUT / "python_cmds.tsv").write_text("\n".join(rows), encoding="utf-8")
print("导出 Python 词条", len(rows))

# 常用核心词单列一张，供子代理优先复用
core = ["if", "else", "for", "while", "do", "switch", "case", "default", "break", "continue",
        "return", "class", "struct", "enum", "namespace", "using", "template", "try", "catch",
        "throw", "new", "delete", "this", "public", "private", "protected", "virtual",
        "const", "static", "operator", "sizeof", "true", "false", "nullptr", "void", "int",
        "float", "double", "char", "bool", "auto", "include", "for_each", "sort", "find",
        "vector", "string", "map", "set", "cout", "cin"]
lines = [f"{a}\t{b}" for a, b in (l.split("\t") for l in rows) if a in core]
(OUT / "core_cmds.tsv").write_text("\n".join(lines), encoding="utf-8")
print("核心词", len(lines))
print("\n".join(lines[:20]))
