"""三语合并：《Python + C++ + C 汉界词法总表》。

合并口径：
    · 名称（原文 token）相同 → 一行；支持语言标 Python/C/C++。
    · 命令词：Python 表优先，其次 C++，再次 C；不一致进「审计」页。
    · 提示词：三表提示词 ∪ 中文翻译，去重（词条关键信息）。
    · 限定词：三表限定词 ∪ 属性方向标签（控制流/运算/类型/内存/文本/IO/数学/程序结构/异常/容器/元编程）。
"""
from __future__ import annotations

import re
from pathlib import Path

import openpyxl
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

ROOT = Path(__file__).resolve().parents[1]
PY = ROOT / "build" / "reports" / "Python汉化词法总表-v12.xlsx"
CPP = ROOT / "build" / "reports" / "C++汉化词法总表-v1.xlsx"
C = ROOT / "build" / "reports" / "C汉化词法总表-v1.xlsx"
DST = ROOT / "build" / "reports" / "汉界三语词法总表-v1.xlsx"
HEAD = "1F4E78"

# 属性方向标签（按词条属性归类）
CTRL = {"if", "else", "for", "while", "do", "switch", "case", "default", "break", "continue",
        "goto", "return", "co_await", "co_yield", "co_return", "若", "当", "断", "续", "返", "否"}
TYPES = {"int", "char", "short", "long", "float", "double", "void", "bool", "_Bool", "auto",
         "signed", "unsigned", "const", "volatile", "restrict", "static", "register", "extern",
         "typedef", "struct", "union", "enum", "wchar_t", "char8_t", "char16_t", "char32_t",
         "size_t", "int8_t", "int16_t", "int32_t", "int64_t", "uint8_t", "uint16_t", "uint32_t",
         "uint64_t", "string", "vector", "list", "map", "set", "array", "tuple", "variant",
         "optional", "span", "string_view", "pointer"}
MEM = {"malloc", "calloc", "realloc", "free", "new", "delete", "memcpy", "memset", "memmove",
       "unique_ptr", "shared_ptr", "make_unique", "make_shared", "sizeof", "alignof"}
TEXT = {"strcpy", "strncpy", "strcat", "strlen", "strcmp", "sprintf", "snprintf", "sscanf",
        "strchr", "strstr", "isalpha", "isdigit", "isspace", "tolower", "toupper", "print",
        "format", "repr", "ascii", "encode", "decode"}
IO = {"printf", "scanf", "fopen", "fclose", "fread", "fwrite", "fprintf", "getchar", "putchar",
      "puts", "gets", "fgets", "cout", "cin", "cerr", "endl", "open", "read", "write", "close",
      "print", "input", "perror", "strerror"}
MATH = {"sqrt", "pow", "fabs", "floor", "ceil", "fmod", "sin", "cos", "tan", "exp", "log",
        "abs", "labs", "round", "hypot", "atan", "asin", "acos"}
EXC = {"try", "catch", "throw", "noexcept", "errno", "EDOM", "ERANGE", "assert", "raise",
       "except", "finally"}
META = {"template", "typename", "concept", "requires", "static_assert", "_Static_assert",
        "decltype", "typeid", "constexpr", "consteval", "constinit", "宏", "#include", "#define",
        "#ifdef", "#ifndef", "#if", "#elif", "#endif", "namespace", "using", "import", "module",
        "lambda", "表义"}
PROG = {"函数", "def", "funcdef", "定义", "主", "main"}


def attr_tags(name, kind, parent, desc):
    tags = []
    n = str(name or "")
    k = str(kind or "")
    p = str(parent or "")
    d = str(desc or "")
    blob = f"{n} {k} {p} {d}"
    if n in CTRL or "控制" in p:
        tags.append("控制流")
    if n in TYPES or k in ("类型", "修饰", "修饰与说明符") or "类型" in p:
        tags.append("类型")
    if n in MEM or "内存" in p or "堆" in p:
        tags.append("内存")
    if n in TEXT or "字符串" in d or "文本" in p:
        tags.append("文本")
    if n in IO or "IO" in p or "stdio" in p or "输入输出" in d:
        tags.append("IO")
    if n in MATH or "math" in p or "数学" in p:
        tags.append("数学")
    if n in EXC or "异常" in p or "异常" in d:
        tags.append("异常")
    if n in META or "模板" in p or "概念" in p or "预处理" in p:
        tags.append("元编程")
    if "容器" in d or "容器" in p or n in ("list", "vector", "map", "set", "deque", "queue"):
        tags.append("容器")
    if n in PROG or "函数" in k or "模块" in p:
        tags.append("程序结构")
    if k == "运算符":
        tags.append("运算")
    if not tags:
        tags.append("值")
    return tags


def load(path, lang):
    ws = openpyxl.load_workbook(path)["总表"]
    hdr = [ws.cell(1, c).value for c in range(1, ws.max_column + 1)]
    idx = {h: i for i, h in enumerate(hdr)}
    rows = []
    parent = sub = ""
    for r in range(2, ws.max_row + 1):
        def g(k):
            i = idx.get(k)
            return ws.cell(r, i + 1).value if i is not None else None
        if g("母集"):
            parent = g("母集")
        if g("子分类"):
            sub = g("子分类")
        name = g("名称")
        cmd = str(g("命令词") or "").strip()
        if not name or not cmd:
            continue
        rows.append({"名称": str(name), "命令词": cmd,
                     "提示词": str(g("提示词") or ""), "限定词": str(g("限定词") or ""),
                     "中文翻译": str(g("中文翻译") or ""), "种类": str(g("种类") or ""),
                     "说明": str(g("说明") or ""), "母集": parent, "子分类": sub,
                     "语言": lang})
    return rows


def split(v):
    return [x.strip() for x in re.split(r"[、/｜,，;；\s]+", str(v or "")) if x.strip()]


# 合并用的归一化：同一概念的多种拼写归到一行
MERGE_ALIAS = {
    "do … while": "do", "do...while": "do", "else if": "else",
    "a->b": "->", "a.b": ".", "&x": "&", "*p": "*",
    "T f(…) { }": "函数定义", "T f(…) { … }": "函数定义",
    "class X { … };": "类定义", "class X : Y { … };": "类定义",
    "空语句 ;": "空语句", "表达式;": "表达式语句",
    "[捕获](参数) { }": "匿名函数", "[捕获] -> 返回类型 { }": "匿名函数",
    "1LL": "l / L", "1u / 1U": "u / U", "_Bool / bool": "_Bool",
    "_Static_assert / static_assert": "_Static_assert",
    "1L": "l / L", "#（宏体）": "#（宏体内）",
    "*（乘）": "*", "/（除）": "/", "+（一元）": "+（一元正号）", "-（一元）": "-（一元取负）",
    "? :": "?:", "namespace X = Y": "namespace A = B;", "~T()": "~X()",
    "[](){}": "[capture]", "import X;": "import",
}


def norm(name: str) -> str:
    s = str(name).strip()
    s = MERGE_ALIAS.get(s, s)
    for l, r_ in (("<", ">"), ("(", ")"), ("{", "}")):
        while l in s and r_ in s:
            i, j = s.index(l), s.rindex(r_)
            if j > i:
                s = s[:i] + s[j + 1:]
            else:
                break
    s = s.rstrip(";….")
    return " ".join(s.split())


def main():
    all_rows = load(PY, "Python") + load(CPP, "C++") + load(C, "C")
    print("三表原始行", len(all_rows))

    groups = {}
    order = {"Python": 0, "C++": 1, "C": 2}
    for r in all_rows:
        key = norm(r["名称"]) or str(r["名称"]).strip()  # 归一化成空（如“( )”）时用原名
        if key not in groups:
            groups[key] = r.copy()
            groups[key]["_cmds"] = {r["语言"]: r["命令词"]}
            groups[key]["_hints"] = set(split(r["提示词"]))
            groups[key]["_lims"] = set(split(r["限定词"]))
            groups[key]["_langs"] = {r["语言"]}
            groups[key]["_parents"] = [f"{r['语言']}:{r['母集']}"]
            continue
        g = groups[key]
        if order[r["语言"]] < order[g["语言"]]:
            g.update({k: r[k] for k in ("命令词", "中文翻译", "种类", "说明")})
        g["_cmds"][r["语言"]] = r["命令词"]
        g["_hints"] |= set(split(r["提示词"]))
        g["_lims"] |= set(split(r["限定词"]))
        g["_langs"].add(r["语言"])
        g["_parents"].append(f"{r['语言']}:{r['母集']}")

    audit = []
    out = []
    for key, g in groups.items():
        cmds = g["_cmds"]
        if len(set(cmds.values())) > 1:
            audit.append({"类型": "同名异词", "名称": key,
                          "详情": "、".join(f"{lang}「{cmd}」" for lang, cmd in cmds.items()),
                          "处理": "已取 Python 优先（" + cmds.get("Python", "—") + "）"})
        tags = attr_tags(key, g["种类"], g["母集"], g["说明"])
        hints = [h for h in g["_hints"] if h and h != key and h != g["命令词"]]
        lims = [l for l in g["_lims"] if l and l not in tags]
        out.append({
            "名称": key, "汉界命令词": g["命令词"],
            "汉界提示词": "、".join(hints[:8]),
            "汉界限定词": "·".join(tags) + ("｜" + "、".join(lims[:4]) if lims else ""),
            "中文翻译": g["中文翻译"], "种类": g["种类"], "说明": g["说明"],
            "支持语言": "/".join(sorted(g["_langs"], key=lambda x: order[x])),
            "出处母集": "；".join(g["_parents"][:4]),
        })
    out.sort(key=lambda r: (r["名称"].isascii(), r["名称"]))

    # 命令词撞形检查（合并后）
    words = {}
    clash = []
    for r in out:
        w = r["汉界命令词"]
        if w in words and words[w] != r["名称"]:
            clash.append({"类型": "命令词撞形", "名称": f"{words[w]} 与 {r['名称']}",
                          "详情": f"共用「{w}」", "处理": "需人工裁决"})
        else:
            words[w] = r["名称"]

    wb = openpyxl.Workbook()
    s0 = wb.active
    s0.title = "说明"
    notes = [
        ("汉界三语词法总表 v1", f"Python（1442）+ C++（811）+ C（501）三张总表按「名称」合并，共 {len(out)} 个词元。"),
        ("三列口径", "命令词 = 汉界里真正写出来的词（Python 表优先）；提示词 = 词条关键信息（功能要点、别名、中文翻译的并集）；"
                   "限定词 = 属性方向标签（控制流/运算/类型/内存/文本/IO/数学/异常/元编程/容器/程序结构）＋原有限定词。"),
        ("支持语言", "同一词元在三种语言里的存在情况：Python/C/C++。例如 if 是 Python/C/C++，printf 只有 C。"),
        ("审计", f"同名异词 {sum(1 for a in audit if a['类型'] == '同名异词')} 处，命令词撞形 {len(clash)} 处，"
                "全部列在「审计」页，需要您逐条定夺。"),
        ("原则", "同一概念三种语言共享一个汉界词——汉界只有一门语言。"),
    ]
    for i, (k, v) in enumerate(notes, 1):
        a, b = s0.cell(i, 1), s0.cell(i, 2)
        a.value, b.value = k, v
        a.font = Font(bold=True)
        b.alignment = Alignment(wrap_text=True, vertical="top")
    s0.column_dimensions["A"].width = 16
    s0.column_dimensions["B"].width = 104

    ws = wb.create_sheet("总表")
    heads = ["名称", "汉界命令词", "汉界提示词", "汉界限定词", "中文翻译", "种类", "说明", "支持语言", "出处母集"]
    for i, h in enumerate(heads, 1):
        c = ws.cell(1, i)
        c.value = h
        c.font = Font(bold=True, color="FFFFFF")
        c.fill = PatternFill("solid", fgColor=HEAD)
        c.alignment = Alignment(horizontal="center", wrap_text=True)
    ws.freeze_panes = "A2"
    for r, row in enumerate(out, 2):
        for c, h in enumerate(heads, 1):
            cell = ws.cell(r, c)
            cell.value = row[h]
            cell.alignment = Alignment(vertical="center", wrap_text=(c in (3, 4, 7, 9)))
    widths = [20, 14, 40, 34, 16, 10, 40, 16, 34]
    for i, w in enumerate(widths, 1):
        ws.column_dimensions[get_column_letter(i)].width = w
    ws.auto_filter.ref = f"A1:I{len(out) + 1}"

    au = wb.create_sheet("审计")
    for i, h in enumerate(["类型", "名称", "详情", "处理"], 1):
        c = au.cell(1, i)
        c.value = h
        c.font = Font(bold=True, color="FFFFFF")
        c.fill = PatternFill("solid", fgColor=HEAD)
    for i, a in enumerate(audit + clash, 2):
        for j, h in enumerate(("类型", "名称", "详情", "处理"), 1):
            cell = au.cell(i, j)
            cell.value = a.get(h, "")
            cell.alignment = Alignment(wrap_text=True, vertical="top")
        au.cell(i, 1).fill = PatternFill("solid", fgColor="FFEB9C")
    for i, w in enumerate([14, 34, 44, 30], 1):
        au.column_dimensions[get_column_letter(i)].width = w

    wb.save(DST)
    print("saved", DST, "| 词元", len(out))
    print("同名异词", sum(1 for a in audit if a['类型'] == '同名异词'), "| 撞形", len(clash))
    for a in audit[:12]:
        print("  异词:", a["名称"], "|", a["详情"], "|", a["处理"])
    for a in clash[:12]:
        print("  撞形:", a["名称"], "|", a["详情"])


if __name__ == "__main__":
    main()
