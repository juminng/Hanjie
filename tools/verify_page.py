"""逐页核对：把人工转录与字表比对，产出每页一行核对日志（P5a 核心）。

页面与编号的对应（由第 11 页 0661 反推）：
- 第 8 页：0001–0204（204 条，表体首页）
- 第 9–42 页：每页 228 条
- 第 43 页：7957–8105（149 条）

用法:
  python tools/verify_page.py 8            # 比对 build/verify/transcriptions/p008.txt
  python tools/verify_page.py 8 --write    # 同时写日志
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

TABLE = ROOT / "data/glyphs/table_8105.json"
LOGS = ROOT / "data/glyphs/verify_pages.jsonl"
TRANS = ROOT / "build/verify/transcriptions"


def page_range(page: int) -> tuple[int, int]:
    """页↔编号映射（2026-10-23 用数字 OCR 实测校准）。

    每级从新页开始，且每级首页只排 204 条、末页排不满：
      8      1–204      9–22  205–3396   23   3397–3500
      24  3501–3704    25–36 3705–6440   37   6441–6500
      38  6501–6704    39–44 6705–8072   45   8073–8105
    """
    if page == 8:
        return 1, 204
    if 9 <= page <= 22:
        start = 205 + (page - 9) * 228
        return start, start + 227
    if page == 23:
        return 3397, 3500
    if page == 24:
        return 3501, 3704
    if 25 <= page <= 36:
        start = 3705 + (page - 25) * 228
        return start, start + 227
    if page == 37:
        return 6441, 6500
    if page == 38:
        return 6501, 6704
    if 39 <= page <= 44:
        start = 6705 + (page - 39) * 228
        return start, start + 227
    if page == 45:
        return 8073, 8105
    raise SystemExit(f"页号越界: {page}（表体是 8–45）")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("page", type=int)
    ap.add_argument("--write", action="store_true", help="把一行核对日志写入 verify_pages.jsonl")
    args = ap.parse_args()

    start, end = page_range(args.page)
    path = TRANS / f"p{args.page:03d}.txt"
    if not path.exists():
        raise SystemExit(f"缺少转录文件 {path}")
    chars = "".join(path.read_text(encoding="utf-8").split())
    expect = end - start + 1
    if len(chars) != expect:
        raise SystemExit(f"转录 {len(chars)} 字，期望 {expect} 字（{start}–{end}）")

    table = json.loads(TABLE.read_text(encoding="utf-8"))
    rows = [r for k in ("1", "2", "3") for r in table["levels"][k]]
    seg = rows[start - 1 : end]

    mismatches = [
        {"n": seg[i]["n"], "table": seg[i]["char"], "scan": chars[i]}
        for i in range(len(seg))
        if seg[i]["char"] != chars[i]
    ]
    log = {
        "page": args.page,
        "range": [start, end],
        "count": expect,
        "mismatch": len(mismatches),
        "mismatches": mismatches[:20],
    }
    print(f"第 {args.page} 页：{start}–{end}，转录 {len(chars)} 字，不符 {len(mismatches)} 处")
    for m in mismatches[:20]:
        print(f"   {m['n']}: 表「{m['table']}」 vs 扫描「{m['scan']}」")

    if args.write:
        LOGS.parent.mkdir(parents=True, exist_ok=True)
        with LOGS.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(log, ensure_ascii=False) + "\n")
        print(f"   日志已追加 {LOGS.relative_to(ROOT)}")
    return 0 if not mismatches else 1


if __name__ == "__main__":
    raise SystemExit(main())
