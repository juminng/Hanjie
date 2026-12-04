"""词典用字审计：词条里的每个字是否都在 8105 规范字表内（P4a 字—词—码联查的体检）。

    python tools/lex_glyph_audit.py
    python tools/lex_glyph_audit.py --json

只读：词典与索引都不改。审计三件事：
1. 词条用字是否全部命中 8105（缺的逐条列出，不静默跳过）；
2. 词条用字的级别分布（一级/二级/三级/表外）；
3. 8105 里被词典用到的字有多少（覆盖率，说明词典还很薄）。
"""

from __future__ import annotations

import argparse
import json
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

from hj import lexicon as LX  # noqa: E402
from hj.glyphs import index as IDX  # noqa: E402


def _is_cjk(ch: str) -> bool:
    """是否汉字（CJK 基本区 + 扩展 A）。非汉字符号不强制要求字形索引。"""
    o = ord(ch)
    return 0x4E00 <= o <= 0x9FFF or 0x3400 <= o <= 0x4DBF


def audit() -> dict:
    idx = IDX.load()
    lex = LX.load()

    used: Counter[str] = Counter()
    outside: list[dict] = []
    for e in lex.entries:
        for ch in e.form:
            used[ch] += 1
            if ch.isascii():
                continue  # ASCII 字符走 0xF2 转义，由 audit_code_table 的表外往返负责
            if not _is_cjk(ch):
                continue  # 非汉字（数学符号 × ÷ ≤ ≥ ≠ ∧ ∨ ¬ ≪ ≫ ⊕ 等）不占汉字字形索引
            if idx.by_char(ch) is None:
                outside.append({"entry": e.id, "form": e.form, "char": ch})

    # 级别分布按**不同的字**计（38 个），出现次数另计（63 次）——两者不能混
    per_level: Counter[int] = Counter()
    for ch in used:
        hit = idx.by_char(ch)
        if hit is not None:
            per_level[hit.level] += 1

    ascii_chars = {ch for ch in used if ch.isascii()}
    non_han = {ch for ch in used if not ch.isascii() and not _is_cjk(ch)}
    return {
        "lexicon_entries": len(lex.entries),
        "lexicon_chars": len(used),
        "ascii_chars": len(ascii_chars),
        "math_symbols": len(non_han),
        "chars_in_table": len(used) - len(ascii_chars) - len(non_han) - len({o["char"] for o in outside}),
        "chars_outside_table": len({o["char"] for o in outside}),
        "outside": outside,
        "per_level": dict(sorted(per_level.items())),
        "char_occurrences": sum(used.values()),
        "index_coverage": {
            "used": len({c for c in used if idx.by_char(c) is not None}),
            "total": len(idx),
        },
        "most_used": [{"char": c, "count": n} for c, n in used.most_common(10)],
    }


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args()

    r = audit()
    if args.json:
        print(json.dumps(r, ensure_ascii=False, indent=2))
        return 0

    print(f"词典 {r['lexicon_entries']} 条，用到 {r['lexicon_chars']} 个不同的字")
    print(f"  在表内 {r['chars_in_table']} 个；表外 {r['chars_outside_table']} 个")
    print(f"  级别分布（按不同的字，共出现 {r['char_occurrences']} 次）：" + "，".join(
        f"{'一二三'[lv - 1]}级 {n}" for lv, n in r["per_level"].items()
    ))
    print(f"  索引覆盖：8105 中被词典用到的 {r['index_coverage']['used']} 字"
          f"（{r['index_coverage']['used'] / r['index_coverage']['total']:.1%}）")
    print("  最常用：" + "、".join(f"{d['char']}×{d['count']}" for d in r["most_used"]))
    if r["outside"]:
        print(f"表外字 {r['chars_outside_table']} 个：")
        for o in r["outside"]:
            print(f"  {o['entry']:10s} {o['form']:8s} 字「{o['char']}」不在 8105")
    else:
        print("表外字：无 —— 词典全部用字都在《通用规范汉字表》内")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
