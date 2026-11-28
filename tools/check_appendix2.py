"""解析附录2《笔画检字表》，与主表做双转录互校 + 字表口径的笔画单调性检查。"""

from __future__ import annotations

import json
import re
import unicodedata
from pathlib import Path

from lxml import html as LH

HTML = Path("build/verify/wikisource.html")
TABLE = Path("data/glyphs/table_8105.json")

CN = {"一": 1, "二": 2, "三": 3, "四": 4, "五": 5, "六": 6, "七": 7, "八": 8, "九": 9, "十": 10}


def cn_num(text: str) -> int | None:
    """一 → 1，十一 → 11，二十 → 20，三十六 → 36。"""
    if text in CN:
        return CN[text]
    if "十" in text:
        head, _, tail = text.partition("十")
        tens = CN.get(head, 1) if head else 1
        ones = CN.get(tail, 0) if tail else 0
        return tens * 10 + ones
    return None


HEAD = re.compile(r"^([一二三四五六七八九十]+)画\s*$")
ENTRY = re.compile(r"^(\d{4})\s+(\S)")


def parse_appendix() -> tuple[dict[int, str], dict[str, int]]:
    doc = LH.parse(str(HTML)).getroot()
    by_num: dict[int, str] = {}
    strokes: dict[str, int] = {}
    current = None
    started = False
    for el in doc.iter():
        if not isinstance(el.tag, str):
            continue
        text = "".join(el.itertext()).strip()
        if el.tag in ("h1", "h2", "h3", "h4", "p", "div", "li", "dd", "dt"):
            m = HEAD.match(text)
            if m:
                current = cn_num(m.group(1))
                started = True
        if el.tag == "dd" and started:
            m = ENTRY.match(text)
            if m and current:
                ch = m.group(2)
                if "CJK UNIFIED IDEOGRAPH" in unicodedata.name(ch, ""):
                    n = int(m.group(1))
                    by_num[n] = ch
                    strokes[ch] = current
    return by_num, strokes


def main() -> int:
    by_num, strokes = parse_appendix()
    print(f"附录2：{len(by_num)} 条，笔画分组 {min(strokes.values())}–{max(strokes.values())} 画")

    table = json.loads(TABLE.read_text(encoding="utf-8"))
    main_rows = [r for k in ("1", "2", "3") for r in table["levels"][k]]
    print(f"主表：{len(main_rows)} 条")

    # 1) 双转录互校：同一编号在两处的字必须一致
    mismatch = []
    missing = []
    for row in main_rows:
        n, ch = row["n"], row["char"]
        if n not in by_num:
            missing.append(n)
        elif by_num[n] != ch:
            mismatch.append((n, ch, by_num[n]))
    print(f"附录2 缺号 {len(missing)}，与主表不一致 {len(mismatch)}")
    for item in mismatch[:10]:
        print("   不一致:", item)

    # 2) 用字表自己的笔画口径检查主表排序单调性
    violations = []
    prev = None
    for row in main_rows:
        s = strokes.get(row["char"])
        if s is None:
            continue
        if prev is not None and s < prev[1]:
            violations.append((row["n"], row["char"], s, prev[0], prev[1]))
        prev = (row["n"], s)
    print(f"按附录2笔画口径的逆序：{len(violations)} 处")
    for v in violations[:10]:
        print("   逆序:", v)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
