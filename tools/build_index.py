"""建 8105 字表索引库（P4a）：data/glyphs/index_8105.jsonl + .meta.json。

    python tools/build_index.py            # 生成/覆盖
    python tools/build_index.py --check    # 只校验现有索引是否与数据源一致（不写盘）

**确定性**：同一份字表 + 同一份 Unihan → 逐字节相同的 jsonl（建两遍比 sha256，测试里会跑）。
字段来源与「不填什么、为什么」见 `src/hj/glyphs/index.py` 头部说明与 `spec/glyphs.md` §9。
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

from hj.errors import HJError  # noqa: E402
from hj.glyphs import index as IDX  # noqa: E402
from hj.glyphs import unihan  # noqa: E402

TABLE = ROOT / "data/glyphs/table_8105.json"
UNIHAN = ROOT / "data/unihan/Unihan_IRGSources.txt"
OUT_JSONL = ROOT / "data/glyphs/index_8105.jsonl"
OUT_META = ROOT / "data/glyphs/index_8105.meta.json"
LEVEL_NAMES = {"1": "一级字表", "2": "二级字表", "3": "三级字表"}
LEVEL_EXPECT = {"1": 3500, "2": 3000, "3": 1605}


def build_entries() -> tuple[list[dict], dict]:
    table = json.loads(TABLE.read_text(encoding="utf-8"))
    total_strokes = unihan.load_total_strokes(UNIHAN)
    radical_stroke = unihan.load_radical_stroke(UNIHAN)

    entries: list[dict] = []
    for level in ("1", "2", "3"):
        for row in table["levels"][level]:
            ch = row["char"]
            ordinal = row["n"]
            rad, res = radical_stroke.get(ch, (None, None))
            entries.append(
                {
                    "ord": ordinal,
                    "uid": IDX.uid_of(ordinal),
                    "code": IDX.code_of(ch),
                    "char": ch,
                    "level": int(level),
                    "strokes": row["strokes"],
                    "strokes_unihan": total_strokes.get(ch),
                    "radical": rad,
                    "radical_name": IDX.KANGXI_RADICALS[rad - 1] if rad else None,
                    "residual": res,
                    "wubi": None,
                    "structure": None,
                }
            )

    # ---- 结构校验：任何一条不满足就拒绝写盘
    if len(entries) != 8105:
        raise HJError(f"索引条数 {len(entries)}，应为 8105")
    if [e["ord"] for e in entries] != list(range(1, 8106)):
        raise HJError("序号不是 1..8105 连续")
    if len({e["char"] for e in entries}) != 8105:
        raise HJError("索引里有重复字")
    counts = {lv: sum(1 for e in entries if e["level"] == int(lv)) for lv in LEVEL_NAMES}
    for lv, want in LEVEL_EXPECT.items():
        if counts[lv] != want:
            raise HJError(f"{LEVEL_NAMES[lv]} 计 {counts[lv]}，应为 {want}")
    no_radical = [e["char"] for e in entries if e["radical"] is None]
    if no_radical:
        raise HJError(f"{len(no_radical)} 字缺部首: {''.join(no_radical[:10])}")
    no_unihan = [e["char"] for e in entries if e["strokes_unihan"] is None]
    if no_unihan:
        raise HJError(f"{len(no_unihan)} 字缺 Unihan 笔画: {''.join(no_unihan[:10])}")
    stroke_diff = [e["char"] for e in entries if e["strokes"] != e["strokes_unihan"]]
    invariant_bad = [
        e["char"]
        for e in entries
        if e["radical_name"] is not None
        and total_strokes.get(e["radical_name"]) is not None
        and total_strokes[e["radical_name"]] + e["residual"] != e["strokes_unihan"]
    ]

    meta = {
        "format": IDX.INDEX_FORMAT,
        "count": len(entries),
        "levels": {lv: {"name": LEVEL_NAMES[lv], "count": counts[lv]} for lv in LEVEL_NAMES},
        "sources": {
            "table": {
                "path": TABLE.relative_to(ROOT).as_posix(),
                "sha256": IDX.file_sha256(TABLE),
                "status": table.get("status"),
                "version": table.get("version"),
            },
            "unihan": {
                "path": UNIHAN.relative_to(ROOT).as_posix(),
                "sha256": IDX.file_sha256(UNIHAN),
            },
            "verify_log": "data/glyphs/verify_pages.jsonl",
        },
        "fields": [
            {"name": "ord", "source": "字表 n", "note": "1..8105，不可变"},
            {"name": "uid", "source": "由 ord 派生", "note": "HZ-000661"},
            {"name": "code", "source": "字", "note": "U+8299"},
            {"name": "char", "source": "字表", "note": "单字"},
            {"name": "level", "source": "字表分级", "note": "1/2/3"},
            {"name": "strokes", "source": "字表（官方口径）", "note": ""},
            {"name": "strokes_unihan", "source": "Unihan kTotalStrokes", "note": "独立第二信号"},
            {"name": "radical", "source": "Unihan kRSUnicode", "note": "1..214"},
            {"name": "residual", "source": "Unihan kRSUnicode", "note": "剩余笔画"},
            {"name": "radical_name", "source": "康熙 214 部首", "note": "传统形"},
            {"name": "wubi", "source": None, "note": IDX.MISSING_FIELDS["wubi"]},
            {"name": "structure", "source": None, "note": IDX.MISSING_FIELDS["structure"]},
        ],
        "checks": {
            "ord_continuous": True,
            "unique_chars": True,
            "radical_covered": len(entries),
            "unihan_strokes_covered": len(entries),
            "strokes_vs_unihan_differ": {
                "count": len(stroke_diff),
                "sample": stroke_diff[:20],
                "note": "官方笔画口径与 Unihan 不同的字；两值都保留，不互相覆盖",
            },
            "radical_residual_invariant": {
                "violations": len(invariant_bad),
                "note": IDX.INVARIANT_NOTE,
            },
        },
    }
    return entries, meta


def render_jsonl(entries: list[dict]) -> str:
    lines = [json.dumps(e, ensure_ascii=False, sort_keys=False) for e in entries]
    return "\n".join(lines) + "\n"


def render_meta(meta: dict) -> str:
    return json.dumps(meta, ensure_ascii=False, indent=2) + "\n"


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true", help="只比对现有索引，不写盘")
    args = ap.parse_args()

    entries, meta = build_entries()
    text = render_jsonl(entries)
    meta_text = render_meta(meta)
    digest = hashlib.sha256(text.encode("utf-8")).hexdigest()
    meta["index"] = {
        "path": OUT_JSONL.relative_to(ROOT).as_posix(),
        "sha256": digest,
        "bytes": len(text.encode("utf-8")),
    }
    meta_text = render_meta(meta)

    if args.check:
        if not OUT_JSONL.exists():
            raise SystemExit(f"索引不存在: {OUT_JSONL}")
        current = OUT_JSONL.read_text(encoding="utf-8")
        if current != text:
            raise SystemExit("索引与数据源不一致（需重建）")
        print(f"索引一致：{len(entries)} 条，sha256 {digest[:16]}…")
        return 0

    OUT_JSONL.write_text(text, encoding="utf-8")
    OUT_META.write_text(meta_text, encoding="utf-8")
    print(f"写入 {OUT_JSONL.relative_to(ROOT)}：{len(entries)} 条，{len(text.encode('utf-8')):,} 字节")
    print(f"写入 {OUT_META.relative_to(ROOT)}")
    print(f"sha256 {digest}")
    c = meta["checks"]
    print(
        "校验：序号连续/无重字/部首全覆盖/Unihan 笔画全覆盖；"
        f"官方与 Unihan 笔画不同的字 {c['strokes_vs_unihan_differ']['count']} 个；"
        f"部首剩余不变量违例 {c['radical_residual_invariant']['violations']}（已记录原因）"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
