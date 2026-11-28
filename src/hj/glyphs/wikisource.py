"""维基文库转写本的解析（主表 + 附录2 笔画检字表）。

两个部分**分别转录、共用编号**，因此可以互相校验：
- 主表给"第 n 号是哪个字"；
- 附录2 给"这个字几笔"，同时重复一遍编号。
两边对不上，就说明至少一处转写有误。
"""

from __future__ import annotations

import re
import unicodedata
from pathlib import Path

from lxml import html as LH

HEAD_MAIN = re.compile(r"^(\d{4})\s+(\S)")
HEAD_GROUP = re.compile(r"^([一二三四五六七八九十]+)画\s*$")

CN = {"一": 1, "二": 2, "三": 3, "四": 4, "五": 5, "六": 6, "七": 7, "八": 8, "九": 9, "十": 10}
LEVELS = {"一级字表": "1", "二级字表": "2", "三级字表": "3"}


def cn_num(text: str) -> int | None:
    if text in CN:
        return CN[text]
    if "十" in text:
        head, _, tail = text.partition("十")
        tens = CN.get(head, 1) if head else 1
        ones = CN.get(tail, 0) if tail else 0
        return tens * 10 + ones
    return None


def _is_ideograph(ch: str) -> bool:
    return "CJK UNIFIED IDEOGRAPH" in unicodedata.name(ch, "")


def _walk(doc):
    for el in doc.iter():
        if isinstance(el.tag, str):
            yield el


def parse_main(path: str | Path) -> dict[str, list[tuple[int, str]]]:
    """主表：{级别: [(编号, 字), ...]}。遇到「附件」即停止。"""
    doc = LH.parse(str(path)).getroot()
    out: dict[str, list[tuple[int, str]]] = {key: [] for key in LEVELS.values()}
    current = None
    stopped = False
    for el in _walk(doc):
        if el.tag in ("h1", "h2", "h3"):
            title = "".join(el.itertext()).strip()
            if title.startswith("附件"):
                stopped = True
            if title in LEVELS:
                current = LEVELS[title]
        elif el.tag == "dd" and current and not stopped:
            m = HEAD_MAIN.match("".join(el.itertext()).strip())
            if m and _is_ideograph(m.group(2)):
                out[current].append((int(m.group(1)), m.group(2)))
    return out


def parse_appendix(path: str | Path) -> tuple[dict[int, str], dict[str, int]]:
    """附录2：({编号: 字}, {字: 笔画数})。"""
    doc = LH.parse(str(path)).getroot()
    by_num: dict[int, str] = {}
    strokes: dict[str, int] = {}
    current = None
    started = False
    for el in _walk(doc):
        text = "".join(el.itertext()).strip()
        if el.tag in ("h1", "h2", "h3", "h4", "p", "div", "li", "dt", "dd"):
            m = HEAD_GROUP.match(text)
            if m:
                current = cn_num(m.group(1))
                started = True
                continue
        if el.tag == "dd" and started:
            m = HEAD_MAIN.match(text)
            if m and current and _is_ideograph(m.group(2)):
                by_num[int(m.group(1))] = m.group(2)
                strokes[m.group(2)] = current
    return by_num, strokes
