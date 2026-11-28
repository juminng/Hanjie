"""生成 Python 汉化词法总表 v8。

按用户 2026-11-22 深夜的指示：
1. 绿色标记（FF92D050）的 57 行特殊方法：命令词仍是英文 dunder，把中文从「限定词」剪过来，
   写成 `__中文__`，限定词清空；中文翻译/说明若还是英文，一并补成中文。
2. mmap 命令词改为「内存映射」（用户指定），与 map 的「映射」分开。
3. __rdivmod__ 重复行（第 429 行）删掉，保留第 374 行；删行时同步修正合并单元格。
4. 语法构造的槽位词不动（用户：当作另一套，维持现状）。
"""
from __future__ import annotations

import glob
import json
import re
import sys
from copy import copy
from pathlib import Path

import openpyxl
from openpyxl.styles import Alignment, PatternFill

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "build" / "reports" / "Python汉化词法总表-v7.xlsx"
DST = ROOT / "build" / "reports" / "Python汉化词法总表-v8.xlsx"
V6 = ROOT / "build" / "reports" / "_v6"

sys.path.insert(0, str(ROOT / "tools"))
from v6_export import mech  # noqa: E402

HDRS = ["母集", "子分类", "名称", "中文翻译", "种类", "说明", "关联",
        "命令词", "提示词", "限定词", "状态", "严重度", "红字评审", "建议", "备注问题", "来源"]
COL = {h: i + 1 for i, h in enumerate(HDRS)}
SEV_FILL = {"高": "FFC7CE", "中": "FFCC99", "低": "FFFF99"}
GREEN = "FF92D050"
DUP_ROW = 429

# 绿标行的中文命名（命令词写成 __X__，X 即下表）
GREEN_NAMES = {
    "__rdivmod__": "右商余", "__rlshift__": "右左移", "__rrshift__": "右右移",
    "__rand__": "右按位与", "__ror__": "右按位或", "__rxor__": "右按位异或",
    "__iadd__": "就地加", "__isub__": "就地减", "__imul__": "就地乘",
    "__itruediv__": "就地真除", "__ifloordiv__": "就地整除", "__imod__": "就地取余",
    "__ipow__": "就地幂", "__imatmul__": "就地矩阵乘", "__ilshift__": "就地左移",
    "__irshift__": "就地右移", "__iand__": "就地按位与", "__ior__": "就地按位或",
    "__ixor__": "就地按位异或", "__matmul__": "矩阵乘", "__divmod__": "商与余",
    "__int__": "转整数", "__float__": "转浮点", "__complex__": "转复数",
    "__index__": "取整数索引", "__trunc__": "截断取整", "__floor__": "向下取整",
    "__ceil__": "向上取整", "__round__": "舍入", "__reversed__": "反向迭代",
    "__missing__": "缺键兜底", "__length_hint__": "长度提示", "__getattribute__": "属性总入口",
    "__dir__": "列出属性", "__delete__": "描述符删除", "__await__": "可等待",
    "__aiter__": "异步迭代", "__anext__": "异步下一项", "__aenter__": "异步进入",
    "__aexit__": "异步退出", "__reduce__": "归约", "__reduce_ex__": "带协议归约",
    "__getstate__": "取状态", "__setstate__": "设状态", "__copy__": "浅拷贝",
    "__deepcopy__": "深拷贝", "__class_getitem__": "类下标", "__mro_entries__": "基类解析",
    "__instancecheck__": "实例检查", "__subclasscheck__": "子类检查",
    "__prepare__": "准备命名空间", "__set_name__": "命名回调", "__sizeof__": "字节大小",
    "__fspath__": "取路径", "__buffer__": "缓冲协议", "__future__": "未来特性",
}

ASCII_ONLY = re.compile(r"^[A-Za-z0-9_\.\-\+\\/*=<>&|^~%@#${}\[\]()'\":,;! ]+$")


def is_ascii(v) -> bool:
    return bool(v) and bool(ASCII_ONLY.fullmatch(str(v).strip())) and bool(re.search(r"[A-Za-z]", str(v)))


def delete_row_with_merges(ws, idx: int) -> None:
    ranges = [(m.min_col, m.min_row, m.max_col, m.max_row) for m in ws.merged_cells.ranges]
    for c1, r1, c2, r2 in ranges:
        ws.unmerge_cells(start_row=r1, start_column=c1, end_row=r2, end_column=c2)
    ws.delete_rows(idx, 1)
    for c1, r1, c2, r2 in ranges:
        if r1 == r2 == idx:
            continue
        if r1 <= idx <= r2:
            r2 -= 1
        elif r1 > idx:
            r1 -= 1
            r2 -= 1
        if r2 >= r1:
            ws.merge_cells(start_row=r1, start_column=c1, end_row=r2, end_column=c2)


def main():
    wb = openpyxl.load_workbook(SRC)
    t = wb["总表"]

    # ---------- 1. 去重（先删行，后面的绿标按名称定位） ----------
    dup_name = t.cell(DUP_ROW, 3).value
    assert dup_name == "__rdivmod__", f"第 {DUP_ROW} 行应为 __rdivmod__，实际 {dup_name!r}"
    delete_row_with_merges(t, DUP_ROW)
    deletions = [("特殊方法", "__rdivmod__", DUP_ROW, "与第 374 行重复，保留 374、删除本行（您授权去重）")]

    # ---------- 2. 绿标行：剪中文到命令词 ----------
    changes = []
    for r in range(2, t.max_row + 1):
        cell = t.cell(r, COL["命令词"])
        if not (cell.fill and cell.fill.fgColor and cell.fill.fgColor.rgb == GREEN):
            continue
        name = t.cell(r, 3).value
        inner = GREEN_NAMES.get(name)
        assert inner, f"绿标行 {r} 的名称 {name!r} 不在命名表里"
        old_cmd = cell.value
        old_lim = t.cell(r, COL["限定词"]).value
        old_tr = t.cell(r, 4).value
        old_desc = t.cell(r, 6).value
        new_cmd = f"__{inner}__"
        cell.value = new_cmd
        changes.append((r, "特殊方法", name, "命令词", old_cmd, new_cmd, "绿标：中文从限定词剪入，按 __中文__ 形式"))
        if old_lim:
            t.cell(r, COL["限定词"]).value = None
            changes.append((r, "特殊方法", name, "限定词", old_lim, None, "绿标：中文已剪到命令词，限定词清空"))
        if is_ascii(old_tr):
            t.cell(r, 4).value = inner
            changes.append((r, "特殊方法", name, "中文翻译", old_tr, inner, "原为英文 dunder，补成中文"))
        if is_ascii(old_desc) and old_lim:
            t.cell(r, 6).value = old_lim
            changes.append((r, "特殊方法", name, "说明", old_desc, old_lim, "原为英文 dunder，改用原限定词里的说明"))
        # 处理完就撤掉绿标，避免下次再被当成待办
        for col_name in ("命令词", "提示词", "限定词"):
            c = t.cell(r, COL[col_name])
            if c.fill and c.fill.fgColor and c.fill.fgColor.rgb == GREEN:
                c.fill = PatternFill(fill_type=None)

    # ---------- 3. mmap ----------
    for r in range(2, t.max_row + 1):
        if t.cell(r, 3).value == "mmap" and t.cell(r, 1).value in (None, "标准库模块"):
            old = t.cell(r, 8).value
            if old == "映射":
                t.cell(r, 8).value = "内存映射"
                changes.append((r, "标准库模块", "mmap", "命令词", old, "内存映射", "您指定：mmap=内存映射，与 map 的「映射」分开"))

    # ---------- 3b. 两处同类漏网：中文翻译还是英文 dunder ----------
    for pm, name, new_tr in (("特殊方法", "__init_subclass__", "子类初始化"),
                             ("特殊方法", "__radd__", "右加法")):
        for r in range(2, t.max_row + 1):
            if t.cell(r, 3).value == name and t.cell(r, 1).value in (None, pm):
                old = t.cell(r, 4).value
                if is_ascii(old):
                    t.cell(r, 4).value = new_tr
                    changes.append((r, pm, name, "中文翻译", old, new_tr,
                                    "与绿标同一类问题：命令词已是中文，翻译还留着英文 dunder"))

    # ---------- 重建「变更记录」（带版本列，含 v7 记录） ----------
    old_book = openpyxl.load_workbook(SRC)["变更记录"]
    prev = [[old_book.cell(r, c).value for c in range(1, 8)] for r in range(2, old_book.max_row + 1)]
    if "变更记录" in wb.sheetnames:
        del wb["变更记录"]
    cs = wb.create_sheet("变更记录")
    heads = ["版本", "行号", "母集", "名称", "列", "旧值", "新值", "依据"]
    for i, h in enumerate(heads, 1):
        c = cs.cell(1, i)
        c.value = h
        c._style = copy(t.cell(1, 1)._style)
    out = [("v7",) + tuple(p) for p in prev] + [("v8",) + c for c in changes]
    out += [("v8", d[2], d[0], d[1], "整行", "", "（已删除）", d[3]) for d in deletions]
    for i, row in enumerate(out, 2):
        for j, v in enumerate(row, 1):
            c = cs.cell(i, j)
            c.value = v if v not in (None, "") else ("（空）" if j in (6, 7) else v)
            c.alignment = Alignment(vertical="center", wrap_text=(j in (6, 7, 8)))
    cs.freeze_panes = "A2"
    for col, w in (("A", 6), ("B", 7), ("C", 12), ("D", 22), ("E", 8), ("F", 20), ("G", 24), ("H", 54)):
        cs.column_dimensions[col].width = w

    # ---------- 重建「审计」 ----------
    rows, parent, sub = [], "", ""
    for r in range(2, t.max_row + 1):
        vals = [t.cell(r, c).value for c in range(1, 17)]
        if vals[0]:
            parent = vals[0]
        if vals[1]:
            sub = vals[1]
        if not any(v not in (None, "") for v in vals[2:]):
            continue
        rows.append({"row": r, "母集": parent, "子分类": sub, **dict(zip(HDRS[2:], vals[2:]))})
    edited_rows = {c[0] for c in changes} | {d[2] for d in deletions}
    findings = []
    for it in mech(rows):
        findings.append({"来源": "机械检查", "类型": it["类型"], "严重度": it["严重度"],
                         "行号": it["行号"], "位置": it["位置"], "问题": it["问题"], "建议": it["建议"]})
    for f in sorted(glob.glob(str(V6 / "out_lex_*.json"))):
        for it in json.load(open(f, encoding="utf-8")):
            findings.append({"来源": "语义审计(改前)", "类型": it["问题类型"], "严重度": it["严重度"],
                             "行号": int(it["行号"]), "位置": "", "问题": it["问题"], "建议": it["建议"]})
    if "审计" in wb.sheetnames:
        del wb["审计"]
    au = wb.create_sheet("审计")
    hs = ["严重度", "来源", "问题类型", "行号", "研究对象", "问题", "建议", "处理"]
    for i, h in enumerate(hs, 1):
        c = au.cell(1, i)
        c.value = h
        c._style = copy(t.cell(1, 1)._style)
    order = {"高": 0, "中": 1, "低": 2}
    findings.sort(key=lambda x: (order[x["严重度"]], x["行号"]))
    by_row = {x["row"]: x for x in rows}
    CONFIRMED = {"else": "您定：若则（承接判断）", "elif": "您定：否则（否则判别）",
                 "import": "您定：领域", "from": "您定：导入", "async": "您定：排步"}
    confirmed_rows = {x["row"] for x in rows if x["名称"] in CONFIRMED}
    for i, f in enumerate(findings, 2):
        rn = f["行号"]
        位置 = f["位置"] or (f"{by_row[rn]['母集']}/{by_row[rn]['名称']}" if rn in by_row else "")
        if f["类型"] == "重名":
            处理 = "已消除"
        elif f["类型"] == "命令词撞名" and "mmap" in f["问题"]:
            处理 = "已按决定处理"
        elif rn in edited_rows:
            处理 = "已按决定处理"
        elif rn in confirmed_rows:
            处理 = "已确认"
        else:
            处理 = "仅提示" if f["严重度"] == "低" else "待决定"
        for j, v in enumerate([f["严重度"], f["来源"], f["类型"], rn or None, 位置, f["问题"], f["建议"], 处理], 1):
            c = au.cell(i, j)
            c.value = v
            c.fill = PatternFill("solid", fgColor=SEV_FILL[f["严重度"]])
            c.alignment = Alignment(vertical="center", wrap_text=(j in (5, 6, 7)))
    au.freeze_panes = "A2"
    for col, w in (("A", 7), ("B", 14), ("C", 10), ("D", 7), ("E", 26), ("F", 46), ("G", 46), ("H", 12)):
        au.column_dimensions[col].width = w

    # ---------- 说明 ----------
    s = wb["说明"]
    s.cell(1, 1).value = "Python 汉化词法总表 v8"
    notes = [
        ("v8 绿标替换", "您标绿色的 57 行特殊方法，命令词还是英文 dunder：中文从「限定词」剪过来，写成 "
                        "`__中文__` 形式，限定词清空；中文翻译、说明若还是英文，一并补成中文。共 "
                        + str(len(changes)) + " 格。"),
        ("v8 改名的分寸", "长描述型限定词收成短命令词，例如「长度提示（给 list() 预分配）」→`__长度提示__`、"
                          "「所有属性访问的总入口」→`__属性总入口__`、「自定义 isinstance」→`__实例检查__`；"
                          "原描述没丢，写进了「说明」列（原本是英文的那几行）。"),
        ("v8 去重", "`__rdivmod__` 保留第 374 行，删除重复的第 429 行；合并单元格已同步修正。"),
        ("v8 mmap", "mmap 命令词改为「内存映射」；map 保持「映射」。"),
        ("v8 未动", "语法构造的槽位词按您的意思当作另一套，维持现状（那里 else 的槽位仍写「否则」）。"),
        ("v8 仍待您定", "`pass` 命令词「空值」是否改；`Ellipsis` 命令词「对象」是否改「省略号」；"
                        "`__and__`/`__or__` 的 `__先判__`/`__再判__` 是否改成按位；字母表两行名称 m/n 颠倒。"),
    ]
    start = s.max_row + 1
    for i, (k, v) in enumerate(notes):
        a = s.cell(start + i, 1)
        b = s.cell(start + i, 2)
        a.value, b.value = k, v
        b.alignment = Alignment(vertical="top", wrap_text=True)
    s.column_dimensions["A"].width = max(s.column_dimensions["A"].width or 0, 14)
    s.column_dimensions["B"].width = 96

    wb.save(DST)
    print("saved", DST)
    print("改名", len(changes), "格；删行", len(deletions), "；合并数", len(t.merged_cells.ranges),
          "；总表行", t.max_row)


if __name__ == "__main__":
    main()
