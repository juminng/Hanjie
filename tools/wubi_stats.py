"""把五笔86 码表放到 8105 字表上做实证统计。

    python tools/wubi_stats.py [--json build/reports/wubi_stats.json]

输入：
  data/glyphs/index_8105.jsonl          我们逐字核对过的 8105 字（序号/级别/笔画/部首）
  build/refs/wubi86.dict.yaml           Rime 五笔86 词库（转自极点五笔码表）

输出（都可复算）：
  1. 覆盖率：8105 里有多少字在码表中有码，缺哪些（按级别）
  2. 全码长度分布、简码可用情况（1/2/3 字母码）
  3. 重码：全码相同的字数分布（在有码的 8105 范围内）
  4. 级别 × 码长：验证「高频短码」是否成立（一级/二级/三级作频度代理）
  5. 部首 × 首码：同部首字的首个编码字母是否高度一致（形旁前置的量化证据）
  6. 键位使用分布与熵：25 键是否被均匀压到

**口径声明**：码表来自 Rime/极点五笔体系，不是王码官方码表，简码分配也可能与官方不同；
因此本文所有结论只针对「这份码表 + 8105 字表」，不外推到「王码官方编码」。
"""

from __future__ import annotations

import argparse
import collections
import json
import math
import sys
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

INDEX = ROOT / "data/glyphs/index_8105.jsonl"
DICT = ROOT / "build/refs/wubi86.dict.yaml"
KEYS = "gfdsa hjklm trewq yuiop nbvcx".replace(" ", "")
KEY_ORDER = [
    "g", "f", "d", "s", "a",
    "h", "j", "k", "l", "m",
    "t", "r", "e", "w", "q",
    "y", "u", "i", "o", "p",
    "n", "b", "v", "c", "x",
]
AREA_OF = {}
for i, key in enumerate(KEY_ORDER):
    AREA_OF[key] = i // 5 + 1


def load_index() -> list[dict]:
    rows = []
    with INDEX.open(encoding="utf-8") as fh:
        for line in fh:
            if line.strip():
                rows.append(json.loads(line))
    return rows


def load_dict(path: Path) -> dict[str, list[str]]:
    """单字 → 码列表（保留简码与全码；按长度升序）。"""
    codes: dict[str, list[str]] = collections.defaultdict(list)
    in_body = False
    with path.open(encoding="utf-8") as fh:
        for raw in fh:
            line = raw.rstrip("\n")
            if not line or line.startswith("#"):
                continue
            if line.startswith("..."):
                in_body = True
                continue
            if not in_body:
                continue
            parts = line.split("\t")
            if len(parts) < 2:
                continue
            text, code = parts[0], parts[1].strip()
            if len(text) != 1:
                continue
            if not code or any(ch not in KEYS for ch in code):
                continue
            if code not in codes[text]:
                codes[text].append(code)
    for ch in codes:
        codes[ch].sort(key=lambda c: (len(c), c))
    return codes


def entropy(counts: collections.Counter) -> float:
    total = sum(counts.values())
    if total == 0:
        return 0.0
    return -sum((n / total) * math.log2(n / total) for n in counts.values() if n)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--json", help="把完整统计写成 JSON")
    args = ap.parse_args()

    rows = load_index()
    codes = load_dict(DICT)
    level_name = {1: "一级", 2: "二级", 3: "三级"}

    # ---- 1. 覆盖率
    have = [r for r in rows if r["char"] in codes]
    missing = [r for r in rows if r["char"] not in codes]
    per_level_total = collections.Counter(r["level"] for r in rows)
    per_level_have = collections.Counter(r["level"] for r in have)
    per_level_missing = collections.Counter(r["level"] for r in missing)

    # ---- 2. 全码长度 / 简码
    full_len = collections.Counter()
    shortest_len = collections.Counter()
    for r in have:
        ch = r["char"]
        full_len[len(codes[ch][-1])] += 1
        shortest_len[len(codes[ch][0])] += 1

    # ---- 3. 重码（在 8105 有码字的范围内）
    by_full = collections.defaultdict(list)
    for r in have:
        by_full[codes[r["char"]][-1]].append(r["char"])
    conflicts = {c: v for c, v in by_full.items() if len(v) > 1}
    conflict_chars = sum(len(v) for v in conflicts.values())

    # 重码按级别拆开：口径是「该字在全 8105 范围内的全码是否与他人相同」，
    # 不能只在级别内部统计（否则跨级共码会被漏掉，各级相加也不等于总数）
    collided_chars = {ch for chars in conflicts.values() for ch in chars}
    collisions_by_level = {}
    for lv in (1, 2, 3):
        group = [r["char"] for r in have if r["level"] == lv]
        dup = sum(1 for ch in group if ch in collided_chars)
        collisions_by_level[level_name[lv]] = {
            "chars": len(group),
            "in_collision": dup,
            "rate": dup / len(group) if group else 0.0,
        }

    # 一字母码（一级简码）落到了哪些字上
    one_letter_chars = "".join(r["char"] for r in have if len(codes[r["char"]][0]) == 1)

    # ---- 4. 级别 × 码长
    level_stats = {}
    for lv in (1, 2, 3):
        group = [r for r in have if r["level"] == lv]
        if not group:
            continue
        fulls = [len(codes[r["char"]][-1]) for r in group]
        briefs = [len(codes[r["char"]][0]) for r in group]
        level_stats[lv] = {
            "count": len(group),
            "avg_full_len": sum(fulls) / len(fulls),
            "avg_brief_len": sum(briefs) / len(briefs),
            "one_letter": sum(1 for n in briefs if n == 1),
            "two_letter": sum(1 for n in briefs if n == 2),
            "three_letter": sum(1 for n in briefs if n == 3),
            "four_letter_only": sum(1 for n in briefs if n == 4),
        }

    # ---- 5. 部首 × 首码一致性
    radical_groups = defaultdict(list)
    for r in have:
        radical_groups[r["radical"]].append(r)
    consistency = []
    for radical, group in radical_groups.items():
        if len(group) < 10:
            continue
        firsts = collections.Counter(codes[r["char"]][-1][0] for r in group)
        top_letter, top_n = firsts.most_common(1)[0]
        consistency.append({
            "radical": radical,
            "radical_name": group[0]["radical_name"],
            "chars": len(group),
            "modal_first": top_letter,
            "share": top_n / len(group),
            "entropy_bits": entropy(firsts),
        })
    consistency.sort(key=lambda d: -d["share"])

    # 基线：全体首码字母的熵，用于对照「同部首是否更集中」
    overall_first = collections.Counter(codes[r["char"]][-1][0] for r in have)

    # ---- 6. 键位使用分布
    key_use = collections.Counter()
    for r in have:
        for ch in codes[r["char"]][-1]:
            key_use[ch] += 1
    per_area = collections.Counter()
    for key, n in key_use.items():
        per_area[AREA_OF[key]] += n

    summary = {
        "dict": {
            "path": str(DICT.relative_to(ROOT)),
            "single_char_entries": len(codes),
        },
        "index": {"total": len(rows)},
        "coverage": {
            "have": len(have),
            "missing": len(missing),
            "rate": len(have) / len(rows),
            "per_level": {
                level_name[lv]: {
                    "total": per_level_total[lv],
                    "have": per_level_have[lv],
                    "missing": per_level_missing[lv],
                }
                for lv in (1, 2, 3)
            },
            "missing_sample": "".join(r["char"] for r in missing[:60]),
        },
        "code_length": {
            "full": dict(sorted(full_len.items())),
            "shortest": dict(sorted(shortest_len.items())),
        },
        "collisions": {
            "distinct_full_codes": len(by_full),
            "codes_with_multiple_chars": len(conflicts),
            "chars_in_collision": conflict_chars,
            "rate": conflict_chars / len(have) if have else 0.0,
            "by_level": collisions_by_level,
            "worst": sorted(
                ({"code": c, "chars": "".join(v)} for c, v in conflicts.items()),
                key=lambda d: -len(d["chars"]),
            )[:10],
        },
        "one_letter_chars": one_letter_chars,
        "level_stats": level_stats,
        "radical_first_letter": {
            "groups_ge10": len(consistency),
            "mean_share": sum(d["share"] for d in consistency) / len(consistency) if consistency else 0,
            "mean_entropy_bits": sum(d["entropy_bits"] for d in consistency) / len(consistency) if consistency else 0,
            "median_share": sorted(d["share"] for d in consistency)[len(consistency) // 2] if consistency else 0,
            "perfect_groups": sum(1 for d in consistency if d["share"] == 1.0),
            "top10": consistency[:10],
        },
        "keys": {
            "usage": {k: key_use[k] for k in KEY_ORDER},
            "entropy_bits": entropy(key_use),
            "max_entropy_bits": math.log2(25),
            "per_area": dict(sorted(per_area.items())),
        },
        "baseline_first_letter_entropy": entropy(overall_first),
    }

    # ---- 控制台摘要
    print(f"码表：{summary['dict']['single_char_entries']} 个单字条目（{summary['dict']['path']}）")
    print(f"覆盖率：{summary['coverage']['have']}/{summary['index']['total']}"
          f"（{summary['coverage']['rate']:.2%}），缺 {summary['coverage']['missing']} 字")
    for name, d in summary["coverage"]["per_level"].items():
        print(f"  {name}：{d['have']}/{d['total']}，缺 {d['missing']}")
    print(f"全码长度分布：{summary['code_length']['full']}")
    print(f"最短码长度分布：{summary['code_length']['shortest']}")
    print(f"一字母码（一级简码）{len(summary['one_letter_chars'])} 字：{summary['one_letter_chars']}")
    print(f"全码重码：{summary['collisions']['distinct_full_codes']} 个不同全码，"
          f"{summary['collisions']['codes_with_multiple_chars']} 个码对应多字，"
          f"涉及 {summary['collisions']['chars_in_collision']} 字"
          f"（{summary['collisions']['rate']:.2%}）")
    for lv, d in summary["level_stats"].items():
        print(f"  {level_name[lv]}：{d['count']} 字，平均全码 {d['avg_full_len']:.2f}，"
              f"平均最短码 {d['avg_brief_len']:.2f}，一/二/三字母简码 "
              f"{d['one_letter']}/{d['two_letter']}/{d['three_letter']}")
    r = summary["radical_first_letter"]
    print(f"部首首码一致性：{r['groups_ge10']} 个部首（≥10 字），平均一致率 {r['mean_share']:.2%}，"
          f"完全一致 {r['perfect_groups']} 个；全体首码熵 {summary['baseline_first_letter_entropy']:.2f} bit")
    k = summary["keys"]
    print(f"键位使用熵：{k['entropy_bits']:.3f} / {k['max_entropy_bits']:.3f} bit；"
          f"各区击键量 {k['per_area']}")

    if args.json:
        out = Path(args.json)
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"写出 {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
