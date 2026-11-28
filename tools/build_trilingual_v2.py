"""三语合并总表 v2：按「语义/用法关联」重新排布，分类采用「集合→子集」层级。

排布原则：
    · 先按母集（大集合）分组，母集内再按子分类（子集）聚集；
    · 同一子分类里，把同族词挨着放（如 if/elif/else、sin/cos/tan、malloc/free）；
    · 与三语表 v1 完全同源同数，只改排布与分类，不改任何词条内容。
"""
from __future__ import annotations

import re
from pathlib import Path

import openpyxl
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "build" / "reports" / "汉界三语词法总表-v1.xlsx"
DST = ROOT / "build" / "reports" / "汉界三语词法总表-v2.xlsx"
HEAD = "1F4E78"

# ---------------------------------------------------------------- 分类规则
# (母集, 子分类, 名称集合)：按顺序匹配，先命中先归类
CAT = [
    # —— 程序结构 ——
    ("程序结构", "入口与模块", {"main", "主", "import", "module", "export", "namespace", "using",
                             "__main__", "if __name__ == '__main__'", "内置命名空间"}),
    ("程序结构", "函数与调用", {"def", "定义", "return", "返", "lambda", "匿名函数", "表义式",
                             "std::function", "函数定义", "函数指针", "参数", "实参", "返回值"}),
    ("程序结构", "预处理", {"#include", "#define", "#undef", "#if", "#ifdef", "#ifndef", "#elif",
                        "#else", "#endif", "#pragma", "#error", "#line", "defined",
                        "__FILE__", "__LINE__", "__DATE__", "__TIME__", "宏", "include"}),
    ("程序结构", "声明与作用域", {"global", "nonlocal", "del", "global 声明", "外层声明", "区域",
                              "指域", "作用域层级"}),
    # —— 控制流 ——
    ("控制流", "条件", {"if", "elif", "else", "若", "否", "switch", "case", "default", "match",
                    "若则", "否则", "条件", "分支", "兜底"}),
    ("控制流", "循环", {"while", "for", "do", "当", "环文", "标文", "先做环", "范围 for",
                    "for (decl : range)", "遍历"}),
    ("控制流", "跳转", {"break", "continue", "goto", "舍离", "跳转", "断", "续", "label"}),
    ("控制流", "异常", {"try", "catch", "throw", "except", "finally", "raise", "noexcept",
                    "测试", "抛出", "捕获", "收尾"}),
    ("控制流", "协程", {"co_await", "co_yield", "co_return"}),
    # —— 类型 ——
    ("类型", "整数", {"int", "long", "short", "常数", "int8_t", "int16_t", "int32_t", "int64_t",
                  "uint8_t", "uint16_t", "uint32_t", "uint64_t", "size_t", "ssize_t",
                  "intptr_t", "uintptr_t", "intmax_t", "uintmax_t"}),
    ("类型", "浮点", {"float", "double", "浮点", "1.5", "3.14f", "1e9"}),
    ("类型", "字符与宽字符", {"char", "wchar_t", "char8_t", "char16_t", "char32_t", "byte"}),
    ("类型", "布尔与空", {"bool", "_Bool", "true", "false", "对错", "正确", "错误", "None",
                      "nullptr", "NULL", "空值", "无值"}),
    ("类型", "修饰与限定", {"const", "volatile", "restrict", "static", "register", "extern",
                        "mutable", "signed", "unsigned", "inline", "friend"}),
    ("类型", "复合类型", {"struct", "class", "union", "enum", "结构体", "类名", "枚举型", "类定义"}),
    ("类型", "别名与推导", {"typedef", "using", "decltype", "auto", "类型别名", "别名语句", "别名"}),
    # —— 运算 ——
    ("运算", "算术", {"+", "-", "*", "/", "%", "**", "//", "加", "减", "乘", "除", "余", "幂"}),
    ("运算", "比较", {"==", "!=", "<", ">", "<=", ">=", "<=>", "?=", "等", "不等", "大", "小",
                  "大等", "小等", "三目", "三路比较"}),
    ("运算", "逻辑", {"and", "or", "not", "&&", "||", "!", "先判", "再判", "取反"}),
    ("运算", "位运算", {"&", "|", "^", "~", "<<", ">>", "位与", "位或", "位异", "位反", "左移", "右移"}),
    ("运算", "赋值", {"=", "+=", "-=", "*=", "/=", "%=", "<<=", ">>=", "&=", "|=", "^=",
                  ":=", "赋", "赋值", "海象"}),
    ("运算", "增减与寻址", {"++", "--", "::", ".", "->", "->*", ".*", "&", "*", "sizeof",
                        "alignof", "取地址", "解引用", "指针成员"}),
    # —— 值（字面量） ——
    ("值", "数值字面量", {"123", "1_230_456_789", "0x1F", "0o17", "0b1010", "0x", "0o", "0b",
                       "l / L", "ll / LL", "u / U", "f / F"}),
    ("值", "字符串与转义", {'"..."', "'...'", '"""..."""', "'''...'''", '\\n \\t \\\\', "\\n",
                        "转义序列", "原始字符串", "f-string", "f\"{…}\"", "u8", "u\"...\"", "L'a'"}),
    ("值", "集合与字典字面量", {"[ ]", "{ }", "( )", "{k: v}", "{x, y}", "( )", "{x, y}", "字典", "集合"}),
    # —— 内存与指针 ——
    ("内存", "分配与释放", {"malloc", "calloc", "realloc", "free", "new", "delete", "分配", "释放"}),
    ("内存", "智能指针", {"unique_ptr", "shared_ptr", "weak_ptr", "make_unique", "make_shared"}),
    ("内存", "内存工具", {"memcpy", "memmove", "memset", "memcmp", "sizeof", "alignof"}),
    # —— 文本 ——
    ("文本", "字符串操作", {"strcpy", "strncpy", "strcat", "strlen", "strcmp", "strchr", "strstr",
                        "strtok", "upper", "lower", "strip", "split", "join", "replace", "find",
                        "startswith", "endswith", "长度", "字符串", "拼接"}),
    ("文本", "格式化", {"printf", "sprintf", "snprintf", "sscanf", "format", "格式化"}),
    ("文本", "字符分类与转换", {"isalpha", "isdigit", "isspace", "isupper", "islower", "tolower",
                             "toupper", "ord", "chr", "编码", "解码"}),
    # —— 输入输出 ——
    ("输入输出", "控制台", {"print", "印", "打印", "input", "读入", "cout", "cin", "cerr", "endl",
                        "getchar", "putchar", "puts", "gets"}),
    ("输入输出", "文件", {"fopen", "fclose", "fread", "fwrite", "fprintf", "fgets", "open",
                      "close", "read", "write", "打开", "文件"}),
    ("输入输出", "流与序列化", {"ostream", "istream", "fstream", "sstream", "dump", "dumps",
                            "load", "loads", "json", "序列化"}),
    # —— 数学 ——
    ("数学", "基础", {"abs", "labs", "fabs", "pow", "sqrt", "exp", "log", "hypot", "fmod",
                  "max", "min", "最大值", "最小值"}),
    ("数学", "三角", {"sin", "cos", "tan", "asin", "acos", "atan", "atan2", "sinh", "cosh", "tanh"}),
    ("数学", "取整与截断", {"floor", "ceil", "round", "trunc", "向下取整", "向上取整", "舍入"}),
    ("数学", "数值工具", {"isnan", "isinf", "isfinite", "copysign", "frexp", "ldexp", "数值"}),
    # —— 容器与迭代 ——
    ("容器", "序列", {"list", "vector", "deque", "array", "列表", "元组", "变序", "tuple"}),
    ("容器", "关联", {"map", "set", "unordered_map", "unordered_set", "字典", "集合", "集序", "映射"}),
    ("容器", "字符串容器", {"string", "string_view", "span", "bytes", "bytearray"}),
    ("容器", "迭代与算法", {"begin", "end", "iter", "next", "reverse", "迭代器", "sort", "find",
                        "count", "transform", "accumulate", "for_each", "排序", "筛选", "反转",
                        "拉链", "枚举"}),
    # —— 元编程与泛型 ——
    ("元编程", "模板", {"template", "typename", "模板", "特化", "可变参数模板"}),
    ("元编程", "概念与约束", {"concept", "requires", "概念", "约束", "要求"}),
    ("元编程", "类型特征与反射", {"typeid", "decltype", "is_same", "enable_if", "类型特征"}),
    ("元编程", "编译期求值", {"constexpr", "consteval", "constinit", "static_assert", "_Static_assert",
                          "if constexpr", "折叠表达式"}),
    # —— 并发 ——
    ("并发", "线程", {"thread", "jthread", "this_thread", "线程"}),
    ("并发", "同步与原子", {"mutex", "lock_guard", "atomic", "condition_variable", "锁", "原子"}),
    ("并发", "异步", {"async", "future", "promise", "协程"}),
    # —— 错误与诊断 ——
    ("错误与诊断", "错误码", {"errno", "EDOM", "ERANGE", "perror", "strerror", "错误号"}),
    ("错误与诊断", "断言与调试", {"assert", "NDEBUG", "断言", "断点", "breakpoint", "调试"}),
    # —— 系统与环境 ——
    ("系统", "进程与退出", {"exit", "abort", "system", "EXIT_SUCCESS", "EXIT_FAILURE", "退出"}),
    ("系统", "时间", {"time", "clock", "sleep", "chrono", "时间"}),
    ("系统", "环境与路径", {"getenv", "environ", "argv", "路径", "cwd"}),
    ("系统", "文件系统", {"filesystem", "path", "目录", "列目录", "文件"}),
]

# 子分类没命中时的兜底：按属性方向标签落到母集
TAG_PARENT = {
    "控制流": "控制流", "运算": "运算", "类型": "类型", "内存": "内存",
    "文本": "文本", "IO": "输入输出", "数学": "数学", "异常": "错误与诊断",
    "元编程": "元编程", "容器": "容器", "程序结构": "程序结构", "值": "值",
}

ORDER = [c[0] for c in CAT] + ["值", "其它"]
PARENT_ORDER = {p: i for i, p in enumerate(dict.fromkeys(ORDER))}
SUB_ORDER = {}
for pi, (p, s, names) in enumerate(CAT):
    d = SUB_ORDER.setdefault(p, {})
    d[s] = len(d)


def classify(name: str, tags: list[str], source: str) -> tuple[str, str]:
    n = str(name).strip()
    low = n.lower()
    # 1) 全名命中
    for parent, sub, names in CAT:
        if n in names or low in names:
            return parent, sub
    # 2) 短名命中（仅对数学类模块放心用；re.Match 这类不能按 match 归到控制流）
    base = low.split("::")[-1].split(".")[-1]
    if base != low:
        if any(low.startswith(p) for p in ("math.", "cmath.", "random.", "statistics.",
                                           "decimal.", "fractions.")):
            for parent, sub, names in CAT:
                if base in names:
                    return parent, sub
        else:
            for prefix, (p, s) in MODULES:
                if low.startswith(prefix):
                    return p, s
    # 3) 模块前缀归类（Python 标准库 API / C++ std::）
    for prefix, (p, s) in MODULES:
        if low.startswith(prefix):
            return p, s
    # 4) 按来源表的母集归类
    first = str(source).split("；")[0]
    if ":" in first:
        src_parent = first.split(":", 1)[1]
        if src_parent in SOURCE_RULES:
            return SOURCE_RULES[src_parent]
    # 5) 属性方向标签兜底（「值」是默认标签，不作归类依据）
    for t in tags:
        if t in TAG_PARENT and t != "值":
            return TAG_PARENT[t], "其他"
    return "其它", "未归类"


MODULES = [
    ("math.", ("数学", "函数")), ("cmath.", ("数学", "复数")), ("random.", ("数学", "随机")),
    ("statistics.", ("数学", "统计")), ("decimal.", ("数学", "十进制")), ("fractions.", ("数学", "分数")),
    ("os.", ("系统", "进程与环境")), ("sys.", ("系统", "解释器")),
    ("json.", ("输入输出", "序列化")), ("re.", ("文本", "正则")), ("string.", ("文本", "模板")),
    ("collections.", ("容器", "集合类型")), ("itertools.", ("容器", "迭代工具")),
    ("functools.", ("程序结构", "高阶函数")), ("time.", ("系统", "时间")), ("datetime.", ("系统", "时间")),
    ("pathlib.", ("系统", "文件系统")), ("typing.", ("类型", "标注")),
    ("threading.", ("并发", "线程")), ("socket.", ("系统", "网络")),
]

SOURCE_RULES = {
    "字面量": ("值", "字面量"), "运算符": ("运算", "其他"), "分隔符": ("值", "标点"),
    "关键字": ("控制流", "关键字"), "软关键字": ("控制流", "关键字"),
    "内置常量": ("类型", "常量"), "内置类型": ("类型", "内置"),
    "内置函数": ("程序结构", "内置函数"), "内置异常": ("错误与诊断", "内置异常"),
    "标识符": ("程序结构", "标识符规则"), "特殊方法": ("类型", "魔术方法"),
    "语法构造": ("程序结构", "语法形态"), "标准库模块": ("系统", "标准库"),
    "标准库API": ("系统", "标准库 API"), "数理化": ("数学", "数理化"),
    "作用域层级": ("程序结构", "作用域"),
    "C 关键字：声明与类型": ("类型", "关键字"), "C 运算符与分隔符": ("运算", "其他"),
    "C 字面量与预处理": ("值", "字面量与预处理"), "C 标准库：stdio/string/stdlib": ("系统", "C 标准库"),
    "C 标准库：math/ctype/errno/limits": ("系统", "C 标准库"), "C 语句与语法构造": ("程序结构", "语句"),
    "关键字：控制流": ("控制流", "关键字"), "关键字：类型与对象": ("类型", "关键字"),
    "关键字：修饰与说明符": ("类型", "修饰"), "运算符与分隔符": ("运算", "其他"),
    "字面量与预处理指令": ("值", "字面量与预处理"), "语句与语法构造": ("程序结构", "语句"),
    "词法：标准库头文件与命名空间": ("系统", "C++ 标准库"),
    "现代 C++（C++20/23）": ("元编程", "现代特性"),
}


def main():
    wb = openpyxl.load_workbook(SRC)
    ws = wb["总表"]
    hdr = [ws.cell(1, c).value for c in range(1, ws.max_column + 1)]
    idx = {h: i for i, h in enumerate(hdr)}
    rows = []
    for r in range(2, ws.max_row + 1):
        rows.append({h: ws.cell(r, i + 1).value for h, i in idx.items()})

    for r in rows:
        tags = [t for t in str(r["汉界限定词"]).split("｜")[0].split("·") if t]
        p, s = classify(r["名称"], tags, str(r.get("出处母集") or ""))
        r["母集"] = p
        r["子分类"] = s

    def key(r):
        return (PARENT_ORDER.get(r["母集"], 99),
                SUB_ORDER.get(r["母集"], {}).get(r["子分类"], 99),
                str(r["名称"]).lower())
    rows.sort(key=key)

    out = openpyxl.Workbook()
    s0 = out.active
    s0.title = "说明"
    notes = [
        ("汉界三语词法总表 v2", f"与 v1 同源同数（{len(rows)} 词元），只重新排布：按语义与用法关联分组，"
                             "分类采用「集合→子集」两级。"),
        ("排布原则", "先母集（程序结构/控制流/类型/运算/值/内存/文本/输入输出/数学/容器/元编程/并发/错误与诊断/系统），"
                  "母集内再分子集（如控制流→条件/循环/跳转/异常/协程）；同子集里同族词挨着（if/elif/else）。"),
        ("怎么读", "A 列是母集、B 列是子分类（合并单元格）；同格子里上下相邻的词就是「用法相关」的一组。"),
        ("分类树", "「分类树」页列出完整的两级结构与每类词数。"),
        ("与 v1 的关系", "词条内容（命令词/提示词/限定词/翻译/说明/支持语言）一字未改。"),
    ]
    for i, (k, v) in enumerate(notes, 1):
        a, b = s0.cell(i, 1), s0.cell(i, 2)
        a.value, b.value = k, v
        a.font = Font(bold=True)
        b.alignment = Alignment(wrap_text=True, vertical="top")
    s0.column_dimensions["A"].width = 14
    s0.column_dimensions["B"].width = 104

    ws2 = out.create_sheet("总表")
    heads = ["母集", "子分类", "名称", "汉界命令词", "汉界提示词", "汉界限定词",
             "中文翻译", "种类", "说明", "支持语言", "出处母集"]
    for i, h in enumerate(heads, 1):
        c = ws2.cell(1, i)
        c.value = h
        c.font = Font(bold=True, color="FFFFFF")
        c.fill = PatternFill("solid", fgColor=HEAD)
        c.alignment = Alignment(horizontal="center", wrap_text=True)
    for r, row in enumerate(rows, 2):
        for c, h in enumerate(heads, 1):
            cell = ws2.cell(r, c)
            cell.value = row.get(h, "")
            cell.alignment = Alignment(vertical="center", wrap_text=(c in (5, 6, 9, 11)))
    # 合并母集与子分类列
    i = 2
    while i <= len(rows) + 1:
        j = i
        while j + 1 <= len(rows) + 1 and ws2.cell(j + 1, 1).value == ws2.cell(i, 1).value:
            j += 1
        if j > i:
            ws2.merge_cells(start_row=i, start_column=1, end_row=j, end_column=1)
        k = i
        while k <= j:
            m = k
            while m + 1 <= j and ws2.cell(m + 1, 2).value == ws2.cell(k, 2).value:
                m += 1
            if m > k:
                ws2.merge_cells(start_row=k, start_column=2, end_row=m, end_column=2)
            k = m + 1
        i = j + 1
    ws2.freeze_panes = "C2"
    widths = [12, 14, 20, 14, 40, 32, 14, 9, 36, 14, 26]
    for i, w in enumerate(widths, 1):
        ws2.column_dimensions[get_column_letter(i)].width = w
    ws2.auto_filter.ref = f"A1:K{len(rows) + 1}"

    # 分类树
    tree = out.create_sheet("分类树")
    for i, h in enumerate(["母集", "子分类", "词数", "示例"], 1):
        c = tree.cell(1, i)
        c.value = h
        c.font = Font(bold=True, color="FFFFFF")
        c.fill = PatternFill("solid", fgColor=HEAD)
    r = 2
    for p, s, _ in CAT:
        items = [x["名称"] for x in rows if x["母集"] == p and x["子分类"] == s]
        if not items:
            continue
        tree.cell(r, 1).value = p
        tree.cell(r, 2).value = s
        tree.cell(r, 3).value = len(items)
        tree.cell(r, 4).value = "、".join(str(x) for x in items[:8]) + ("…" if len(items) > 8 else "")
        r += 1
    for x in rows:
        if x["母集"] not in [c[0] for c in CAT]:
            tree.cell(r, 1).value = x["母集"]
            tree.cell(r, 2).value = x["子分类"]
            tree.cell(r, 3).value = tree.cell(r, 3).value or 0 + 1
    for i, w in enumerate([14, 16, 8, 80], 1):
        tree.column_dimensions[get_column_letter(i)].width = w

    # 审计照搬 v1
    au = out.create_sheet("审计")
    src_au = wb["审计"] if "审计" in wb.sheetnames else None
    if src_au:
        for i in range(1, src_au.max_column + 1):
            au.cell(1, i).value = src_au.cell(1, i).value
            au.cell(1, i).font = Font(bold=True, color="FFFFFF")
            au.cell(1, i).fill = PatternFill("solid", fgColor=HEAD)
        for r in range(2, src_au.max_row + 1):
            for c in range(1, src_au.max_column + 1):
                cell = au.cell(r, c)
                cell.value = src_au.cell(r, c).value
                cell.alignment = Alignment(wrap_text=True, vertical="top")

    out.save(DST)
    print("saved", DST, "| 词元", len(rows))
    from collections import Counter
    print("按母集：", dict(Counter(r["母集"] for r in rows)))


if __name__ == "__main__":
    main()
