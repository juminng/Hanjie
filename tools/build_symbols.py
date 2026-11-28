"""数理化符号表：符号即命令词（全角显示），提示词给中文名/读法/英文名。"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

import openpyxl

ROOT = Path(__file__).resolve().parents[1]
PY = ROOT / "build" / "reports" / "Python汉化词法总表-v12.xlsx"
OUT = ROOT / "build" / "reports" / "_hint" / "symbols.json"

sys.path.insert(0, str(ROOT / "tools"))
from hj_ime import widen  # noqa: E402


def main():
    ws = openpyxl.load_workbook(PY)["总表"]
    hdr = [ws.cell(1, c).value for c in range(1, ws.max_column + 1)]
    idx = {h: i for i, h in enumerate(hdr)}
    out = []
    parent = sub = ""
    for r in range(2, ws.max_row + 1):
        def g(k):
            i = idx.get(k)
            return ws.cell(r, i + 1).value if i is not None else None
        if g("母集"):
            parent = g("母集")
        if g("子分类"):
            sub = g("子分类")
        if parent != "数理化":
            continue
        name = str(g("名称") or "").strip()
        if not name:
            continue
        cn = str(g("中文翻译") or "").strip()
        hint = str(g("提示词") or "").strip()   # 读法（拼音）
        desc = str(g("说明") or "").strip()
        alias = []
        for a in (cn, hint) + tuple(re.split(r"[、,，\s]+", desc)):
            a = str(a).strip("（）() ")
            if a and a != name and a not in alias:
                alias.append(a)
        # 英文名：从说明里摘 ASCII 词
        for m in re.findall(r"[A-Za-z][A-Za-z0-9_-]{1,14}", desc + " " + name):
            if m.lower() not in ("nan", "sqrt", "mol"):
                pass
        cmd = widen(name)
        out.append({
            "命令词": cmd, "显示": cmd, "半角": name if cmd != name else "",
            "别名": alias[:6], "中文翻译": cn,
            "母集": "数理化", "限定词": f"{g('种类') or '符号'}·{sub}",
            "热度": 3.0, "来源": "数理化",
        })
    # 半角/全角与（学科）后缀对去重：同一符号只留一条（全角为显示）
    seen, dedup = {}, []
    for it in out:
        k = re.sub(r"[（(].*?[）)]", "", it["命令词"])
        if k in seen:
            prev = seen[k]
            for a in it["别名"]:
                if a not in prev["别名"]:
                    prev["别名"].append(a)
            continue
        seen[k] = it
        dedup.append(it)
    dedup.sort(key=lambda x: x["命令词"])
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(dedup, ensure_ascii=False, indent=1), encoding="utf-8")
    print("符号", len(dedup), "| 去重前", len(out))
    print("样例：", [(x["命令词"], x["别名"][:3]) for x in dedup[:12]])


if __name__ == "__main__":
    main()
