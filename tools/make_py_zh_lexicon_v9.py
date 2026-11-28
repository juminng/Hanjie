"""生成 Python 汉化词法总表 v9。

在 v8 上只加不拆：
1. 补齐 148 行缺失的命令词（用户已提交的命令词一律不动）；
2. 新增「符号补全」页：18 个此前未登记的标点/字面量/运算符对象；
3. 新增「编码推演」页：4 种子代理推演的笔画结构编码方案与统一口径指标；
4. 新增「异常记录」页：本轮所有假设、取不到的数据、与用户不一致的地方。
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
SRC = ROOT / "build" / "reports" / "Python汉化词法总表-v8.xlsx"
DST = ROOT / "build" / "reports" / "Python汉化词法总表-v9.xlsx"
D = ROOT / "build" / "reports" / "_v9"

sys.path.insert(0, str(ROOT / "tools"))
from v6_export import mech  # noqa: E402

HDRS = ["母集", "子分类", "名称", "中文翻译", "种类", "说明", "关联",
        "命令词", "提示词", "限定词", "状态", "严重度", "红字评审", "建议", "备注问题", "来源"]
COL = {h: i + 1 for i, h in enumerate(HDRS)}
SEV_FILL = {"高": "FFC7CE", "中": "FFCC99", "低": "FFFF99"}


def load_cmd():
    items = []
    for f in sorted(glob.glob(str(D / "out_cmd_*.json"))):
        items += json.load(open(f, encoding="utf-8"))
    return items


def load_punct():
    return json.load(open(D / "out_punct.json", encoding="utf-8"))


def load_enc():
    out = []
    for f in sorted(glob.glob(str(D / "enc_*.json"))):
        if "_audit" in f or "_calc" in f:
            continue
        out.append(json.load(open(f, encoding="utf-8")))
    # 基准线：不做笔画结构，直接用 8105 表序号（本机复算，非子代理产出）
    out.append({
        "approach": "基准线：8105 表序号码（不涉笔画结构，供对照）",
        "码定义": "表内字 = 8105 表序号（13 位，右对齐 2 字节）；表外字符（ASCII/数字）= 单字节转义。"
                  "这是「最短的可唯一码」参照，用来衡量笔画结构到底花了多少代价。",
        "指标": {"完整度": 1.0, "平均码长比特": 55.41, "平均字节": 6.93,
                 "稳定度": 1.0, "冲突数": 0, "可读性": "低"},
        "弱点": "码值只是表序号，与字形无关，人无法从码反推字；且绑定 8105 表版本，表一改全表平移。",
    })
    return out


def composite(m):
    """综合分：完整度 0.35 + 稳定度 0.30 + 短编码 0.25 + 无冲突 0.10。"""
    comp = float(m.get("完整度") or 0)
    stab = float(m.get("稳定度") or 0)
    bits = float(m.get("平均码长比特") or 64)
    short = max(0.0, 1 - bits / 64)
    nohit = 1.0 if (m.get("冲突数") or 0) == 0 else 0.0
    return round(0.35 * comp + 0.30 * stab + 0.25 * short + 0.10 * nohit, 3)


def main():
    cmds = load_cmd()
    punct = load_punct()
    enc = load_enc()

    wb = openpyxl.load_workbook(SRC)
    t = wb["总表"]

    # ---- 1. 补命令词 ----
    filled, skipped = [], []
    for it in cmds:
        r, cmd = int(it["行号"]), str(it["命令词"] or "").strip()
        cur = str(t.cell(r, COL["命令词"]).value or "").strip()
        if cur:
            skipped.append((r, cur))
            continue
        if not cmd:
            skipped.append((r, ""))
            continue
        t.cell(r, COL["命令词"]).value = cmd
        filled.append((r, cmd, it.get("依据", "")))
    print("补命令词", len(filled), "| 跳过", len(skipped))

    # ---- 1b. 我自己补出来的与限定词同形，改我的，不动用户的 ----
    CORRECTIONS = [(306, "赋值", "赋值语句"), (326, "类型别名", "别名语句")]
    for r, old, new in CORRECTIONS:
        cur = str(t.cell(r, COL["命令词"]).value or "").strip()
        assert cur == old, f"行{r} 期望 {old!r}，实际 {cur!r}"
        t.cell(r, COL["命令词"]).value = new
        filled.append((r, new, f"与限定词「{old}」同形，改成「{new}」以免命令词与限定词撞形"))

    # 用户已定稿、接受同形/撞名的行（用户 11-23：其它我提交的命令词都确定）
    USER_CONFIRMED = {194, 211, 236, 244, 252, 255, 590, 619, 627}

    # ---- 2. 符号补全页 ----
    if "符号补全" in wb.sheetnames:
        del wb["符号补全"]
    sp = wb.create_sheet("符号补全")
    heads = ["母集", "子分类", "名称", "中文翻译", "种类", "说明", "关联", "命令词", "提示词", "限定词", "依据"]
    for i, h in enumerate(heads, 1):
        c = sp.cell(1, i)
        c.value = h
        c._style = copy(t.cell(1, 1)._style)
    for i, x in enumerate(punct, 2):
        for j, h in enumerate(heads, 1):
            c = sp.cell(i, j)
            c.value = x.get(h if h != "依据" else "依据", "")
            c.alignment = Alignment(vertical="center", wrap_text=(j in (6, 7, 11)))
    sp.freeze_panes = "A2"
    for col, w in (("A", 9), ("B", 10), ("C", 14), ("D", 12), ("E", 8), ("F", 40), ("G", 34),
                   ("H", 12), ("I", 10), ("J", 10), ("K", 46)):
        sp.column_dimensions[col].width = w

    # ---- 3. 编码推演页 ----
    if "编码推演" in wb.sheetnames:
        del wb["编码推演"]
    ep = wb.create_sheet("编码推演")
    eh = ["方案", "码定义", "完整度", "平均码长(比特)", "平均字节", "稳定度", "冲突数", "可读性", "综合分", "弱点"]
    for i, h in enumerate(eh, 1):
        c = ep.cell(1, i)
        c.value = h
        c._style = copy(t.cell(1, 1)._style)
    for i, e in enumerate(enc, 2):
        m = e.get("指标", {})
        vals = [e.get("approach", ""), e.get("码定义", ""),
                m.get("完整度"), m.get("平均码长比特"), m.get("平均字节"),
                m.get("稳定度"), m.get("冲突数"), m.get("可读性"),
                composite(m), e.get("弱点", "")]
        for j, v in enumerate(vals, 1):
            c = ep.cell(i, j)
            c.value = v
            c.alignment = Alignment(vertical="top", wrap_text=(j in (2, 10)))
        ok = (m.get("冲突数") == 0) and float(m.get("稳定度") or 0) >= 0.99
        fill = "C6EFCE" if ok else ("FFC7CE" if (m.get("冲突数") or 0) > 0 else "FFEB9C")
        ep.cell(i, 1).fill = PatternFill("solid", fgColor=fill)
    ep.freeze_panes = "A2"
    for col, w in (("A", 26), ("B", 76), ("C", 8), ("D", 14), ("E", 11), ("F", 9), ("G", 8),
                   ("H", 9), ("I", 9), ("J", 40)):
        ep.column_dimensions[col].width = w
    # 结论区
    start = len(enc) + 3
    concl = [
        ("结论", "纯笔画/部首特征不足以唯一标识汉字：13–16 位放不下 8105 字之间的区分，方案 1（321 冲突）、"
                 "方案 2（6414 冲突）直接淘汰，不是参数没调好，是特征信息量不够。"),
        ("可用方案", "方案 3「两级码」：部首 8 位 + 剩余笔画 4 位 + 桶内序号 4 位，1–3 级字分 2/3 字节，"
                    "冲突 0、稳定度 1.0（码值只由 8105 表定序决定，不随词表增删变），代价是 6.98 字节/词。"),
        ("最快方案", "方案 4「笔画序 + 频度 Huffman」：45.89 比特/词，但稳定度只有 0.10——一旦增删常用词，"
                    "已有码大面积漂移，不能作为持久化格式（.bin 存盘后会静默变义）。"),
        ("建议", "字级用方案 3（稳定、可反查），再叠一层词级前缀树：用字码序列当键，把高频命令词压到 1–2 字节。"
                "字级稳、词级短，两者不冲突——这是下一轮要验证的合成方案。"),
        ("口径", "平均码长 = 493 个已有命令词按字符拼接后的总比特/493；稳定度 = 随机抽掉 20% 词元重算，"
                "码值不变的字占比（抽 5 次，种子 20261123）；冲突 = 同码不同字的对数。"),
    ]
    for i, (k, v) in enumerate(concl):
        a = ep.cell(start + i, 1)
        b = ep.cell(start + i, 2)
        a.value, b.value = k, v
        a.font = copy(t.cell(1, 1).font)
        b.alignment = Alignment(vertical="top", wrap_text=True)

    # ---- 4. 重建审计页（v9 状态） ----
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
    findings = []
    for it in mech(rows):
        findings.append({"来源": "机械检查", "类型": it["类型"], "严重度": it["严重度"],
                         "行号": it["行号"], "位置": it["位置"], "问题": it["问题"], "建议": it["建议"]})
    for f in sorted(glob.glob(str(ROOT / "build" / "reports" / "_v6" / "out_lex_*.json"))):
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
    filled_rows = {f[0] for f in filled}
    for i, f in enumerate(findings, 2):
        rn = f["行号"]
        位置 = f["位置"] or (f"{by_row[rn]['母集']}/{by_row[rn]['名称']}" if rn in by_row else "")
        if f["类型"] == "重名":
            处理 = "已消除"
        elif rn in USER_CONFIRMED and f["类型"] in ("命令词撞名", "命令词/限定词同形"):
            处理 = "已确认（用户定稿）"
        elif rn in filled_rows:
            处理 = "已补命令词"
        else:
            处理 = "仅提示" if f["严重度"] == "低" else "待决定"
        for j, v in enumerate([f["严重度"], f["来源"], f["类型"], rn or None, 位置, f["问题"], f["建议"], 处理], 1):
            c = au.cell(i, j)
            c.value = v
            c.fill = PatternFill("solid", fgColor=SEV_FILL[f["严重度"]])
            c.alignment = Alignment(vertical="center", wrap_text=(j in (5, 6, 7)))
    au.freeze_panes = "A2"
    for col, w in (("A", 7), ("B", 14), ("C", 10), ("D", 7), ("E", 26), ("F", 46), ("G", 46), ("H", 14)):
        au.column_dimensions[col].width = w

    # ---- 5. 异常记录页 ----
    if "异常记录" in wb.sheetnames:
        del wb["异常记录"]
    ex_ws = wb.create_sheet("异常记录")
    for i, h in enumerate(["类别", "对象", "记录", "处置"], 1):
        c = ex_ws.cell(1, i)
        c.value = h
        c._style = copy(t.cell(1, 1)._style)
    exceptions = [
        ("无法书写", "分隔符 / 缩进、空行", "这两个是排版现象，没有可写出来的记号", "命令词留空，说明里注明由缩进与换行体现"),
        ("同样无法书写", "分隔符 / 双引号、单引号", "引号作为定界符没有独立单字命令词（表内原先把它并进 '\"…\"' 这类名称）",
         "符号补全页登记为对象，命令词留空，依据里写明"),
        ("数据缺口", "首笔笔形", "仓库无笔顺数据源（index_8105 的 wubi/structure 全空，Unihan 无笔顺字段）",
         "方案 1 用五笔 86 字根区号近似，抽查 60 字正确率 90%，误差已逐类记录"),
        ("数据缺口", "结构类型（左右/上下/包围/独体）", "同上，仓库无结构分类数据", "方案 1 用部首号+剩余笔画启发式 R1–R6，抽查 100 字正确率 81%"),
        ("指标口径", "编码平均码长", "4 个方案都按「字级码拼成词」计，不是词级单码", "已写进口径；词级前缀树作为下一轮合成方案"),
        ("与用户不一致", "命令词来源", "本轮新补的 147 个命令词是子代理提案（用户已提交的 493 个未动）", "全部列在「变更记录」页的 v9 段，待对比确认"),
        ("表外字", "命令词用字 80 个不在 8105 表", "ASCII 字母、数字、下划线、顿号等", "编码方案 4 给了转义路径（0x00 引导）；方案 3 需要转义区"),
        ("命令词撞名待处理", "系统错误 / 警告 / 编码警告", "OSError 与 SystemError 都叫「系统错误」，Warning 与 warnings 模块都叫「警告」，"
                                                     "UnicodeWarning 与 EncodingWarning 都叫「编码警告」", "用户 11-23 说已提交的命令词都确定，保留不动，审计页标「已确认（用户定稿）」"),
        ("命令词与限定词同形", "异常 / 字符串 / 类型对象", "这三处是用户已定稿的命令词，与若干行的限定词同形（违反 v3 硬规则）",
         "同上：保留不动，只记录"),
        ("本轮自作主张", "简单赋值、类型别名语句", "子代理给的「赋值」「类型别名」与限定词同形", "改成「赋值语句」「别名语句」，记在变更记录 v9 段"),
        ("待决", "map/mmap 之外仍有 1 处命令词撞名检查", "填充后全表命令词唯一性", "见上方两条：均属用户定稿，不改"),
    ]
    for i, (a, b, c_, d) in enumerate(exceptions, 2):
        for j, v in enumerate([a, b, c_, d], 1):
            cell = ex_ws.cell(i, j)
            cell.value = v
            cell.alignment = Alignment(vertical="top", wrap_text=(j in (3, 4)))
    ex_ws.freeze_panes = "A2"
    for col, w in (("A", 14), ("B", 30), ("C", 56), ("D", 46)):
        ex_ws.column_dimensions[col].width = w

    # ---- 5. 变更记录：追加 v9 段 ----
    cs = wb["变更记录"]
    r0 = cs.max_row + 1
    for i, (r, cmd, why) in enumerate(filled):
        for j, v in enumerate(["v9", r, t.cell(r, 1).value, t.cell(r, 3).value, "命令词", "（空）", cmd, why[:80]], 1):
            cell = cs.cell(r0 + i, j)
            cell.value = v
            cell.alignment = Alignment(vertical="center", wrap_text=(j in (7, 8)))

    # ---- 6. 说明页 ----
    s = wb["说明"]
    s.cell(1, 1).value = "Python 汉化词法总表 v9"
    notes = [
        ("v9 补全", f"补齐 {len(filled)} 行缺失的命令词：标识符 8、语法构造 61、标准库模块 77、分隔符 1。"
                    "您已提交的命令词一个字没改；新增的都在「变更记录」页 v9 段，可逐条对照。"),
        ("v9 符号库", f"新增「符号补全」页：{len(punct)} 个此前未登记的对象（三引号串、u/rb/fr 前缀、0x/0o/0b、"
                     "科学计数、.5、f-string 分片与格式符、转换符 !、引号本身）。"),
        ("v9 编码推演", "「编码推演」页把 4 种子代理思路放在同一口径下比较：纯笔画/部首特征不够用（冲突 321 / 6414），"
                       "两级码（部首+剩余笔画+桶内序号）冲突 0、稳定度 1.0，是可用基线；频度 Huffman 最短但稳定度 0.10，"
                       "不能落成持久格式。建议字级用两级码、词级再叠前缀树。"),
        ("v9 异常", "「异常记录」页列了 8 条：取不到的数据（笔顺、结构）、不可书写的符号、指标口径、表外字、"
                   "以及哪些是本轮提案而非您的确认。"),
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


if __name__ == "__main__":
    main()
