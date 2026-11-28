"""汇总《C++ 汉化词法总表》：去重、消歧、生成工作簿。

数据来源：build/reports/_cpp/out_cpp_*.json（8 个子代理分片）。
产物：build/reports/C++汉化词法总表-v1.xlsx
   说明 / 总表 / 指令集差距 / 审计
"""
from __future__ import annotations

import json
import glob
import collections
from pathlib import Path

import openpyxl
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

ROOT = Path(__file__).resolve().parents[1]
D = ROOT / "build" / "reports" / "_cpp"
DST = ROOT / "build" / "reports" / "C++汉化词法总表-v1.xlsx"
HEAD = "1F4E78"

# 去重时保留哪个母集（越靠前越权威）
PRIORITY = ["关键字：控制流", "关键字：类型与对象", "关键字：修饰与说明符",
            "运算符与分隔符", "字面量与预处理指令", "语句与语法构造",
            "词法：标准库头文件与命名空间", "现代 C++（C++20/23）"]

HDRS = ["母集", "子分类", "名称", "中文翻译", "种类", "说明", "关联",
        "命令词", "提示词", "限定词", "状态", "严重度", "红字评审", "建议", "备注问题", "来源"]


def load():
    rows = []
    for f in sorted(glob.glob(str(D / "out_cpp_*.json"))):
        rows += json.load(open(f, encoding="utf-8"))
    return rows


def dedupe(rows):
    """按「归一化名称」去重：把 std::same_as 与 std::same_as<T,U>、do 与 do…while 这类同一概念合并。

    同一概念的多个写法，保留最权威母集的一条，其余名称并入「提示词」（作为别名）。
    """
    best = {}
    dropped = []
    for r in rows:
        key = normalize(r["名称"])
        rank = PRIORITY.index(r["母集"]) if r["母集"] in PRIORITY else 99
        if key not in best:
            best[key] = (rank, r, [])
            continue
        old_rank, keeper, alias = best[key]
        if rank < old_rank:
            alias.append(keeper["名称"])
            alias.extend(keeper.get("_alias", []))
            best[key] = (rank, r, alias + [old_rank])
        else:
            dropped.append(r)
            alias.append(r["名称"])
            keeper["_alias"] = alias
    kept = []
    for key, (rank, keeper, alias) in best.items():
        al = [a for a in alias if isinstance(a, str) and a != keeper["名称"]]
        if al:
            hint = str(keeper.get("提示词") or "").strip()
            extra = "、".join(dict.fromkeys(al))
            keeper["提示词"] = (hint + "、" + extra) if hint else extra
        keeper.pop("_alias", None)
        kept.append(keeper)
    kept.sort(key=lambda r: (PRIORITY.index(r["母集"]) if r["母集"] in PRIORITY else 99,
                             r.get("子分类", ""), r["名称"]))
    return kept, dropped


ALIAS = {
    "and": "&&", "or": "||", "not": "!", "bitand": "&", "bitor": "|", "xor": "^",
    "compl": "~", "and_eq": "&=", "or_eq": "|=", "xor_eq": "^=", "not_eq": "!=",
    # 同一概念的另一种写法（分片代理各写各的），归一到同一条
    "? :": "?:",
    "\\n \\t \\0 \\x41 \\u00e9": "'\\n'",
    "1LL": "l / L",
    "1u": "u / U",
    "namespace X = Y": "namespace A = B;",
    "~T()": "~X()",
    "[](){}": "[capture]",
    "import X;": "import",
}


def normalize(name: str) -> str:
    s = str(name).strip()
    s = ALIAS.get(s, s)
    s = s.replace("do … while", "do").replace("do...while", "do")
    # 去掉模板参数、参数表、花括号体
    for l, r_ in (("<", ">"), ("(", ")"), ("{", "}")):
        while l in s and r_ in s:
            i, j = s.index(l), s.rindex(r_)
            if j > i:
                s = s[:i] + s[j + 1:]
            else:
                break
    s = s.rstrip(";….")
    s = " ".join(s.split())
    return s.lower() if s.isascii() else s


def disambiguate(rows):
    """两处真同名的不同概念：按概念分别改名。"""
    RENAME = {"L'a'": "宽字面量", "std::ranges::empty": "范围判空"}
    fixes = []
    for r in rows:
        if r["名称"] in RENAME:
            old = r["命令词"]
            r["命令词"] = RENAME[r["名称"]]
            fixes.append((r["名称"], old, r["命令词"]))
    # 预处理指令与同名关键字抢词：给预处理器加「预」前缀
    owners = {}
    for r in rows:
        if r["母集"] == "字面量与预处理指令" and r.get("子分类") == "预处理指令":
            continue
        owners.setdefault(r["命令词"], r)
    for r in rows:
        if r["母集"] != "字面量与预处理指令" or r.get("子分类") != "预处理指令":
            continue
        cmd = r["命令词"]
        if cmd in owners and owners[cmd] is not r:
            new = "预" + cmd
            k = 2
            while new in owners:
                new = "预" + cmd + str(k)
                k += 1
            fixes.append((r["名称"], cmd, new))
            r["命令词"] = new
            owners[new] = r
        else:
            owners[cmd] = r
    return rows, fixes


def main():
    raw = load()
    rows, dropped = dedupe(raw)
    rows, fixes = disambiguate(rows)

    # 剩下还有没有同词不同义
    words = collections.defaultdict(list)
    for r in rows:
        words[r["命令词"]].append(r)
    clashes = {w: v for w, v in words.items() if len(v) > 1}

    wb = openpyxl.Workbook()
    s0 = wb.active
    s0.title = "说明"
    notes = [
        ("C++ 汉化词法总表 v1", f"以 C++20/23 为边界，覆盖关键字、运算符、字面量、预处理、类型、语句、"
                              f"标准库与现代 C++。原始 {len(raw)} 条，去重后 {len(rows)} 条。"),
        ("命名规则", "语义与 Python 表相同的必须复用同一个汉界命令词（if→条件、else→若则、while→环文、"
                  "for→标文、return→返回）；语义不同的另起，冲突时加限定。"),
        ("去重口径", f"同一「名称」只保留一条，优先保留更权威的母集；本次丢弃 {len(dropped)} 条分片内重复项。"),
        ("自动消歧", f"预处理指令与同名关键字抢词时，给预处理加「预」前缀，共 {len(fixes)} 处：" +
                  "、".join(f"{a}→{c}" for a, _, c in fixes[:10])),
        ("待人工定夺", f"仍有 {len(clashes)} 个命令词被多个不同概念共用（见「审计」页），需要您逐条裁决。"),
        ("与指令集的关系", "本表只回答「C++ 的词怎么汉化」，不回答「汉界指令集够不够跑 C++」——"
                        "后者见「指令集差距」页。"),
    ]
    for i, (k, v) in enumerate(notes, 1):
        a, b = s0.cell(i, 1), s0.cell(i, 2)
        a.value, b.value = k, v
        a.font = Font(bold=True)
        b.alignment = Alignment(wrap_text=True, vertical="top")
    s0.column_dimensions["A"].width = 16
    s0.column_dimensions["B"].width = 98

    ws = wb.create_sheet("总表")
    for i, h in enumerate(HDRS, 1):
        c = ws.cell(1, i)
        c.value = h
        c.font = Font(bold=True, color="FFFFFF")
        c.fill = PatternFill("solid", fgColor=HEAD)
        c.alignment = Alignment(horizontal="center", wrap_text=True)
    ws.freeze_panes = "C2"
    for r, row in enumerate(rows, 2):
        vals = [row["母集"], row.get("子分类", ""), row["名称"], row.get("中文翻译", ""),
                row.get("种类", ""), row.get("说明", ""), row.get("关联", ""),
                row.get("命令词", ""), row.get("提示词", ""), row.get("限定词", ""),
                "建议", "", "", "", "", "C++20/23"]
        for c, v in enumerate(vals, 1):
            cell = ws.cell(r, c)
            cell.value = v
            cell.alignment = Alignment(vertical="center", wrap_text=(c in (6, 7)))
    widths = [22, 12, 18, 14, 8, 34, 34, 12, 14, 12, 6, 6, 8, 10, 12, 10]
    for i, w in enumerate(widths, 1):
        ws.column_dimensions[get_column_letter(i)].width = w
    ws.auto_filter.ref = f"A1:P{len(rows) + 1}"

    # 指令集差距
    gap = wb.create_sheet("指令集差距")
    heads = ["C++ 需要的语言能力", "例子", "现有 HVM 是否够", "缺什么", "建议新增操作码"]
    for i, h in enumerate(heads, 1):
        c = gap.cell(1, i)
        c.value = h
        c.font = Font(bold=True, color="FFFFFF")
        c.fill = PatternFill("solid", fgColor=HEAD)
    rows_g = [
        ["32 位整数算术与比较", "int a = b + c; if (a > 0)", "够", "—", "（无）"],
        ["函数调用与局部变量", "int f(int x) { ... }", "够", "栈帧 + 压址/跳/返", "（无）"],
        ["位运算", "a & b、a << 2、~a", "不够", "缺与/或/异或/取反/移位", "与 0x23、或 0x24、异或 0x25、取反 0x26、左移 0x27、右移 0x28"],
        ["字节与半字访问", "char、short、字符串", "不够", "取/存只有 32 位字", "载字 0x29、存字 0x2A、载半 0x2B、存半 0x2C"],
        ["浮点", "float/double 运算", "没有", "无 FP 寄存器与算术", "载浮 0x30、加浮 0x31、减浮 0x32、乘浮 0x33、除浮 0x34、比浮 0x35、转整数 0x36、转浮点 0x37"],
        ["64 位整数", "long long、size_t", "不够", "字长固定 32 位", "加长 0x42、减长 0x43、乘长 0x44、比长 0x45（或寄存器对约定）"],
        ["堆分配", "new/delete、std::vector 扩容", "不够", "内存是固定 64 KiB", "分配 0x40、释放 0x41"],
        ["指针与间接", "int* p; *p = 1", "部分", "有取/存但按字寻址", "（用 0x29/0x2A 补齐即可）"],
        ["虚函数与多态", "virtual void f();", "部分", "有跳寄可做间接调用，但没有虚表约定", "（无需新码，编译器约定）"],
        ["异常", "try/throw/catch", "没有", "无展开表与清理机制", "需异常展开（建议先在运行时层实现，不进 ISA）"],
        ["RAII 与析构", "obj 离开作用域销毁", "够", "编译为显式调用", "（无）"],
        ["模板与概念", "template<class T>", "不需要", "编译期展开", "（无）"],
        ["lambda 与闭包", "[&](int x){...}", "部分", "需在栈/堆上构造闭包对象", "（用 0x40 分配 + 跳寄 调用）"],
        ["线程与原子", "std::thread、std::atomic", "没有", "无并发原语", "（超出当前范围）"],
        ["协程", "co_await/co_yield", "没有", "需状态机 + 调度", "（超出当前范围）"],
        ["文件与 I/O", "std::cout、fstream", "没有", "只有 印/印串/印符", "读 0x50、写 0x51（按 fd）"],
        ["宽字符", "wchar_t、char16_t", "不够", "只有 32 位字访问", "（用 0x2B/0x29 视宽度实现）"],
    ]
    for i, row in enumerate(rows_g, 2):
        for j, v in enumerate(row, 1):
            c = gap.cell(i, j)
            c.value = v
            c.alignment = Alignment(wrap_text=True, vertical="center")
    for i, w in enumerate([26, 30, 14, 30, 52], 1):
        gap.column_dimensions[get_column_letter(i)].width = w

    # 审计
    au = wb.create_sheet("审计")
    for i, h in enumerate(["类型", "命令词", "涉及词条", "建议"], 1):
        c = au.cell(1, i)
        c.value = h
        c.font = Font(bold=True, color="FFFFFF")
        c.fill = PatternFill("solid", fgColor=HEAD)
    r = 2
    for w, items in sorted(clashes.items(), key=lambda kv: -len(kv[1])):
        c = au.cell(r, 1)
        c.value = "命令词撞名"
        c.fill = PatternFill("solid", fgColor="FFC7CE")
        au.cell(r, 2).value = w
        au.cell(r, 3).value = "、".join(f"{x['名称']}（{x['母集'][:6]}）" for x in items)
        au.cell(r, 4).value = "保留一个，其余加限定"
        r += 1
    for name, old, new in fixes:
        au.cell(r, 1).value = "已消歧"
        au.cell(r, 1).fill = PatternFill("solid", fgColor="C6EFCE")
        au.cell(r, 2).value = old
        au.cell(r, 3).value = name
        au.cell(r, 4).value = f"改为「{new}」（预处理与关键字抢词）"
        r += 1
    au.cell(r, 1).value = "去重"
    au.cell(r, 2).value = f"{len(dropped)} 条"
    au.cell(r, 3).value = "分片间重复（同名不同母集）"
    au.cell(r, 4).value = "已按母集优先级保留最权威的一条"
    for i, w in enumerate([12, 14, 56, 40], 1):
        au.column_dimensions[get_column_letter(i)].width = w

    wb.save(DST)
    print("saved", DST)
    print(f"原始 {len(raw)} → 去重 {len(rows)}｜丢弃 {len(dropped)}｜消歧 {len(fixes)}｜残留撞名 {len(clashes)}")
    print("按母集：", dict(collections.Counter(r["母集"] for r in rows)))


if __name__ == "__main__":
    main()
