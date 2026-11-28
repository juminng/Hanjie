"""构建《通用规范汉字表》8105 字表（P5a）。

校验分四层，缺一不可：
1. 结构：三级计数 3500/3000/1605、编号 1..8105 连续、无重复；
2. 双转录互校：主表与附录2（笔画检字表）逐条比对，编号↔字必须一致；
3. 字表口径笔画：按附录2 的笔画分组，主表在**同一级内**必须非递减；
4. 外部对照：Unihan kTotalStrokes 覆盖率（记录差异，不作为判错依据）。

产出 data/glyphs/table_8105.json；未通过则退出码 1。
"""

from __future__ import annotations

import hashlib
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

from hj.glyphs import unihan, wikisource  # noqa: E402

HTML = ROOT / "build/verify/wikisource.html"
OUT = ROOT / "data/glyphs/table_8105.json"
SRC_URL = "https://zh.wikisource.org/wiki/通用规范汉字表"
OFFICIAL_URL = "http://www.gov.cn/gzdt/att/att/site1/20130819/tygfhzb.pdf"
OFFICIAL_PDF = ROOT / "data/raw/tygfhzb.pdf"
LEVELS = [("1", "一级字表", 3500), ("2", "二级字表", 3000), ("3", "三级字表", 1605)]


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def main() -> int:
    main_tbl = wikisource.parse_main(HTML)
    by_num, strokes = wikisource.parse_appendix(HTML)
    uni = unihan.load_total_strokes(ROOT / "data/unihan/Unihan_IRGSources.txt")

    report: dict = {
        "format": "hanjie-8105",
        "version": 2,
        "status": "candidate",
        "source": {
            "kind": "wikisource-transcription",
            "url": SRC_URL,
            "html_sha256": sha256(HTML),
            "fetched": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "note": "主表与附录2 分别转录，共用编号，可互校",
        },
        "official": {
            "kind": "scanned-pdf",
            "url": OFFICIAL_URL,
            "pdf_sha256": sha256(OFFICIAL_PDF) if OFFICIAL_PDF.exists() else "",
            "note": "国务院公报附件；600 DPI 1-bit 扫描，无文本层",
        },
    }

    checks: dict = {}
    entries: dict[str, list] = {}
    mismatch, missing_appendix, uni_missing = [], [], []
    order_violations = []
    ok = True

    for key, name, expect in LEVELS:
        rows = main_tbl[key]
        nums = [n for n, _ in rows]
        chars = [c for _, c in rows]
        start = 1 if key == "1" else (3501 if key == "2" else 6501)
        checks[f"level_{key}"] = {
            "name": name,
            "count": len(rows),
            "expect": expect,
            "numbering": nums == list(range(start, start + len(rows))),
            "unique": len(set(chars)) == len(chars),
        }
        ok = ok and len(rows) == expect and checks[f"level_{key}"]["numbering"] and checks[f"level_{key}"]["unique"]

        prev_s = None
        out_rows = []
        for n, c in rows:
            app = by_num.get(n)
            if app is None:
                missing_appendix.append(n)
            elif app != c:
                mismatch.append({"n": n, "main": c, "appendix": app})
            s = strokes.get(c)
            if s is not None and prev_s is not None and s < prev_s:
                order_violations.append({"n": n, "char": c, "strokes": s})
            if s is not None:
                prev_s = s
            if c not in uni:
                uni_missing.append(c)
            out_rows.append({"n": n, "char": c, "strokes": s, "strokes_unihan": uni.get(c)})
        entries[key] = out_rows

    checks["appendix_consistency"] = {
        "mismatch": len(mismatch),
        "missing": len(missing_appendix),
        "sample": mismatch[:10],
    }
    checks["stroke_order_within_level"] = {
        "violations": len(order_violations),
        "sample": order_violations[:10],
    }
    checks["unihan_missing"] = {"count": len(uni_missing), "sample": uni_missing[:10]}
    checks["all_passed"] = bool(
        ok and not mismatch and not missing_appendix and not order_violations
    )

    report["levels"] = entries
    report["checks"] = checks
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(report, ensure_ascii=False, indent=1), encoding="utf-8")

    print(f"写出 {OUT.relative_to(ROOT)}")
    for key, name, expect in LEVELS:
        c = checks[f"level_{key}"]
        print(f"  {name}: {c['count']}/{expect}，编号连续={c['numbering']}，无重复={c['unique']}")
    print(f"  附录2 互校：不一致 {len(mismatch)}，缺号 {len(missing_appendix)}")
    print(f"  级内笔画逆序：{len(order_violations)}（应为 0）")
    print(f"  Unihan 缺笔画：{len(uni_missing)}（仅记录，不作判错）")
    print(f"  结论：{'通过' if checks['all_passed'] else '未通过'}")
    return 0 if checks["all_passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
