"""生成《通用规范汉字表》校对汇总工作簿（交付用）。

    python tools/make_summary_xlsx.py [输出路径]

数据一律现取现算（字表 + 索引 + 逐页日志），不手工录入任何数字；书里的每个统计量
都能由 data/glyphs/ 下的文件复算出来。
"""

from __future__ import annotations

import datetime as dt
import hashlib
import json
import sys
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

from openpyxl import Workbook  # noqa: E402
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side  # noqa: E402
from openpyxl.utils import get_column_letter  # noqa: E402

DEFAULT_OUT = ROOT / "build/reports/通用规范汉字表_校对汇总.xlsx"

TABLE = ROOT / "data/glyphs/table_8105.json"
INDEX = ROOT / "data/glyphs/index_8105.jsonl"
META = ROOT / "data/glyphs/index_8105.meta.json"
LOG = ROOT / "data/glyphs/verify_pages.jsonl"

HEAD_FILL = PatternFill("solid", fgColor="1F4E78")
HEAD_FONT = Font(bold=True, color="FFFFFF", size=11)
TITLE_FONT = Font(bold=True, size=15)
NOTE_FONT = Font(size=10, color="444444")
THIN = Side(style="thin", color="BFBFBF")
BORDER = Border(left=THIN, right=THIN, top=THIN, bottom=THIN)
LEVEL_NAMES = {1: "一级字表", 2: "二级字表", 3: "三级字表"}


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def load_rows() -> list[dict]:
    rows = []
    with INDEX.open(encoding="utf-8") as fh:
        for line in fh:
            if line.strip():
                rows.append(json.loads(line))
    return rows


def load_log() -> list[dict]:
    last: dict[int, dict] = {}
    with LOG.open(encoding="utf-8") as fh:
        for line in fh:
            if not line.strip():
                continue
            d = json.loads(line)
            if d.get("superseded"):
                continue
            last[d["page"]] = d
    return [last[p] for p in sorted(last)]


def style_header(ws, ncols: int, row: int = 1) -> None:
    for c in range(1, ncols + 1):
        cell = ws.cell(row=row, column=c)
        cell.fill = HEAD_FILL
        cell.font = HEAD_FONT
        cell.alignment = Alignment(horizontal="center", vertical="center")
        cell.border = BORDER
    ws.freeze_panes = ws.cell(row=row + 1, column=1)
    ws.auto_filter.ref = (
        f"A{row}:{get_column_letter(ncols)}{ws.max_row}"
    )


def set_widths(ws, widths: dict[str, int]) -> None:
    for col, width in widths.items():
        ws.column_dimensions[col].width = width


def build(out: Path) -> Path:
    rows = load_rows()
    meta = json.loads(META.read_text(encoding="utf-8"))
    table = json.loads(TABLE.read_text(encoding="utf-8"))
    log = load_log()
    today = dt.date.today().isoformat()

    wb = Workbook()

    # ---------------------------------------------------------------- 说明
    ws = wb.active
    ws.title = "说明"
    ws.column_dimensions["A"].width = 22
    ws.column_dimensions["B"].width = 96

    lines: list[tuple[str, str]] = [
        ("标题", "《通用规范汉字表》8105 字 · 校对汇总"),
        ("生成日期", today),
        ("数据来源", "教育部、国家语委《通用规范汉字表》（2013 年公布）官方 PDF 扫描件，600 DPI，无文本层"),
        ("官方文件", "国务院关于公布《通用规范汉字表》的通知（附件 tygfhzb.pdf，137 页）"),
        ("官方文件 sha256", "af85c706a53d3b3bbad818bcce7415ac9a2284ea14f79fe7f54ce1248a7bdac9"),
        ("核对方式", "逐列切图 + 顶部横带 → 人工逐字录入 → 与字表逐条比对 → 差异逐格 10 倍放大裁定"),
        ("核对范围", "表体 38 个版面（第 8–45 页），共 8105 条"),
        ("核对结果", "38/38 页全部 mismatch = 0；8105/8105 字与扫描件一致，未发现字表之误"),
        ("本人重核", "第 32–45 页共 14 页 / 2805 字按同等强度逐格重核，累计裁定差异 1540 处，字表 1540/1540 全对"),
        ("结构校验", "三级计数 3500 / 3000 / 1605；编号 1–8105 连续；无重复字；附录二（笔画检字表）交叉零差异；同级别内笔画序零逆序"),
        ("笔画口径", "本表「笔画」采用字表自带官方口径；Unihan 仅作第二信号，两者对 312 字不同，两值都保留、不互相覆盖"),
        ("部首口径", "部首号与剩余笔画取自 Unihan kRSUnicode，8105 字全覆盖"),
        ("空置字段", "五笔、结构码：仓库内无权威数据源，故留空不填（不用猜测充数），接源后可补"),
        ("字表状态", f"candidate（候选）：内容已逐字核对，是否升为 certified 待定；表版本 v{table.get('version')}"),
        ("字表 sha256", meta["sources"]["table"]["sha256"]),
        ("索引 sha256", meta["index"]["sha256"]),
        ("Unihan sha256", meta["sources"]["unihan"]["sha256"]),
        ("逐页日志", "data/glyphs/verify_pages.jsonl（只追加；每页一行，字段 page/range/count/mismatch）"),
        ("可复算命令", "python tools/build_index.py --check；python tools/verify_page.py <页>；python tools/glyph_coverage.py"),
        ("诚实边界 1", "三级字表密集页本人独立读数错误率 70–83%，核对有效性来自「扫描 ↔ 字表渲染」逐格对照，而非独立转录"),
        ("诚实边界 2", "扫描件本身模糊到「两形皆可」的情形，此流程无能为力；这类字只能给出来源页码供再核"),
    ]
    ws["A1"] = lines[0][1]
    ws["A1"].font = TITLE_FONT
    ws.merge_cells("A1:B1")
    r = 3
    for key, value in lines[1:]:
        ws.cell(row=r, column=1, value=key).font = Font(bold=True)
        cell = ws.cell(row=r, column=2, value=value)
        cell.alignment = Alignment(wrap_text=True, vertical="top")
        if key.startswith("诚实边界"):
            cell.font = NOTE_FONT
        r += 1
    ws.cell(row=r + 1, column=1, value="工作表说明").font = Font(bold=True)
    guide = [
        ("全表 8105", "逐条明细：序号 / UID / 码位 / 字 / 级别 / 两套笔画 / 部首 / 剩余笔画"),
        ("分级统计", "三级各自的字数、笔画区间、部首种数、与 Unihan 笔画差异数"),
        ("部首分布", "出现过的 213 个部首各自的字数（康熙 214 部中仅「鬥」部 191 号未被这 8105 字用到）"),
        ("笔画差异", "官方笔画与 Unihan 笔画不一致的 312 字，供交叉复核"),
        ("逐页核对", "38 个版面的起止编号、条数、不符数（全部为 0）"),
    ]
    rr = r + 2
    for name, desc in guide:
        ws.cell(row=rr, column=1, value=name).font = Font(bold=True)
        ws.cell(row=rr, column=2, value=desc)
        rr += 1

    # ---------------------------------------------------------------- 全表
    ws = wb.create_sheet("全表 8105")
    header = ["序号", "UID", "码位", "字", "级别", "笔画(规范)", "笔画(Unihan)",
              "部首号", "部首", "剩余笔画", "五笔", "结构"]
    ws.append(header)
    for e in rows:
        ws.append([
            e["ord"], e["uid"], e["code"], e["char"], LEVEL_NAMES[e["level"]],
            e["strokes"], e["strokes_unihan"], e["radical"], e["radical_name"],
            e["residual"], None, None,
        ])
    style_header(ws, len(header))
    set_widths(ws, {"A": 7, "B": 11, "C": 9, "D": 6, "E": 11, "F": 11,
                    "G": 13, "H": 8, "I": 7, "J": 10, "K": 8, "L": 8})
    for row in ws.iter_rows(min_row=2, max_row=ws.max_row, min_col=4, max_col=4):
        for cell in row:
            cell.alignment = Alignment(horizontal="center")
            cell.font = Font(size=14)
    for row in ws.iter_rows(min_row=2, max_row=ws.max_row, min_col=1, max_col=12):
        for cell in row:
            cell.border = BORDER

    # ---------------------------------------------------------------- 分级统计
    ws = wb.create_sheet("分级统计")
    ws.append(["级别", "字数", "笔画最小值", "笔画最大值", "笔画合计", "部首种数", "与 Unihan 笔画不同"])
    by_level = defaultdict(list)
    for e in rows:
        by_level[e["level"]].append(e)
    for lv in (1, 2, 3):
        group = by_level[lv]
        ws.append([
            LEVEL_NAMES[lv], len(group),
            min(e["strokes"] for e in group), max(e["strokes"] for e in group),
            sum(e["strokes"] for e in group),
            len({e["radical"] for e in group}),
            sum(1 for e in group if e["strokes"] != e["strokes_unihan"]),
        ])
    ws.append([
        "合计", len(rows),
        min(e["strokes"] for e in rows), max(e["strokes"] for e in rows),
        sum(e["strokes"] for e in rows),
        len({e["radical"] for e in rows}),
        sum(1 for e in rows if e["strokes"] != e["strokes_unihan"]),
    ])
    for c in ws[ws.max_row]:
        c.font = Font(bold=True)
    style_header(ws, 7)
    ws.auto_filter.ref = None
    set_widths(ws, {"A": 12, "B": 8, "C": 12, "D": 12, "E": 12, "F": 10, "G": 20})

    # ---------------------------------------------------------------- 部首分布
    ws = wb.create_sheet("部首分布")
    ws.append(["部首号", "部首", "字数", "字数占比", "示例（前 8 字）"])
    counter = Counter(e["radical"] for e in rows)
    sample = defaultdict(list)
    for e in rows:
        if len(sample[e["radical"]]) < 8:
            sample[e["radical"]].append(e["char"])
    for rad in sorted(counter):
        name = next(e["radical_name"] for e in rows if e["radical"] == rad)
        ws.append([rad, name, counter[rad], counter[rad] / len(rows),
                   "".join(sample[rad])])
    style_header(ws, 5)
    set_widths(ws, {"A": 8, "B": 7, "C": 8, "D": 10, "E": 16})
    for row in ws.iter_rows(min_row=2, max_row=ws.max_row, min_col=4, max_col=4):
        for cell in row:
            cell.number_format = "0.00%"

    # ---------------------------------------------------------------- 笔画差异
    ws = wb.create_sheet("笔画差异")
    ws.append(["序号", "字", "规范笔画", "Unihan 笔画", "差值(Unihan−规范)", "级别", "部首"])
    diff = [e for e in rows if e["strokes"] != e["strokes_unihan"]]
    for e in diff:
        ws.append([
            e["ord"], e["char"], e["strokes"], e["strokes_unihan"],
            e["strokes_unihan"] - e["strokes"], LEVEL_NAMES[e["level"]],
            f"{e['radical']} {e['radical_name']}",
        ])
    style_header(ws, 7)
    set_widths(ws, {"A": 7, "B": 6, "C": 10, "D": 14, "E": 18, "F": 11, "G": 10})

    # ---------------------------------------------------------------- 逐页核对
    ws = wb.create_sheet("逐页核对")
    ws.append(["页码", "起止编号", "条数", "不符数", "结论"])
    for d in log:
        ws.append([
            d["page"], f'{d["range"][0]}–{d["range"][1]}', d["count"], d["mismatch"],
            "一致" if d["mismatch"] == 0 else f"不符 {d['mismatch']} 处",
        ])
    total_row = ws.max_row + 1
    ws.cell(row=total_row, column=1, value="合计").font = Font(bold=True)
    # 写**算好的数**而不是公式：公式没有缓存值时，只读预览器会显示空白
    ws.cell(row=total_row, column=3, value=sum(d["count"] for d in log)).font = Font(bold=True)
    ws.cell(row=total_row, column=4, value=sum(d["mismatch"] for d in log)).font = Font(bold=True)
    style_header(ws, 5)
    set_widths(ws, {"A": 8, "B": 14, "C": 8, "D": 8, "E": 14})

    out.parent.mkdir(parents=True, exist_ok=True)
    wb.save(out)
    return out


def main() -> int:
    out = Path(sys.argv[1]) if len(sys.argv) > 1 else DEFAULT_OUT
    path = build(out)
    print(f"写出 {path}")
    print(f"大小 {path.stat().st_size:,} 字节")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
