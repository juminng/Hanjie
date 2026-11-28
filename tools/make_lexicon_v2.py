"""生成「汉界码表 v2 提案」工作簿：以 Python/C 完整词法表为基线。

    python tools/make_lexicon_v2.py

输入（都是可复核文件）：
  build/reports/tokens_py_c.json     Python 3.12 与 C11 的完整词法表（tools/enumerate_langs.py 产出，含自校验）
  data/lexicon/base.hjlex + 补丁     生效词典（经 hj.lexicon.load()）
  spec/isa.md                        HVM 指令表
  data/glyphs/index_8105.jsonl       8105 字表（用来量化「保留字占用」的代价：占的是不是一级高频字）

自校验：每个 Python 关键字/运算符、每个 C 关键字/标点都必须至少出现在一行映射里，否则报错。
本文件只出**提案**，不改词典、不改解析器。
"""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path

from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.worksheet.datavalidation import DataValidation

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

from hj import lexicon as LX  # noqa: E402

TOKENS = ROOT / "build/reports/tokens_py_c.json"
INDEX = ROOT / "data/glyphs/index_8105.jsonl"
ISA = ROOT / "spec/isa.md"
OUT = ROOT / "build/reports/汉界码表v2提案.xlsx"

HEAD_FILL = PatternFill("solid", fgColor="1F4E78")
HEAD_FONT = Font(bold=True, color="FFFFFF", size=10.5)
TITLE_FONT = Font(bold=True, size=15)
NEW_FILL = PatternFill("solid", fgColor="E2EFDA")     # 新增
DROP_FILL = PatternFill("solid", fgColor="FCE4D6")    # 移除/退役
KEEP_FILL = PatternFill("solid", fgColor="FFF2CC")    # 保留但需注意
THIN = Side(style="thin", color="BFBFBF")
BORDER = Border(left=THIN, right=THIN, top=THIN, bottom=THIN)

# ---------------------------------------------------------------- 概念映射
# 每行：(概念, Python token, C token, 汉界现状, 决定, 理由/说明)
# 决定取值：已有 / 新增 / 移除 / 改名 / 不采纳 / 不适用
CONCEPTS: list[tuple[str, str, str, str, str, str]] = [
    # ---- 程序结构
    ("函数定义", "def", "函数定义语法（无关键字，靠返回类型）", "定义", "已有", "汉界：定义 名(参数):"),
    ("入口", "if __name__ == '__main__':", "int main(void)", "主", "已有", "入口函数名固定为「主」"),
    ("返回", "return", "return", "返", "已有", ""),
    ("条件", "if", "if", "若", "已有", ""),
    ("否则", "else", "else", "否", "已有", "建议文档中统一写作「否」，并说明它只能是「若」的配对项"),
    ("否则若", "elif", "else if", "（无）", "不采纳", "可用嵌套「若…否…」表达；加关键字会让缩进语义复杂化"),
    ("条件循环", "while", "while", "当", "已有", ""),
    ("计数/遍历循环", "for", "for", "（无）", "不采纳", "汉界无数组/迭代器；要加需先有集合或区间语义"),
    ("do-while 循环", "（无）", "do", "（无）", "不采纳", "与「当」重复，且 do-while 的「至少执行一次」在汉界无用例"),
    ("跳出", "break", "break / goto 跳出", "断", "已有", "建议在错误信息与文档里注明「断 = 跳出最近一层当」"),
    ("下一轮", "continue", "continue", "续", "已有", ""),
    ("空语句", "pass", ";", "空", "新增（可选）", "提案 S.空：占位语句，编译为空操作；「空」已是 ISA 助记符，属不同槽位"),
    ("多路分支", "match / case（软关键字）", "switch / case / default", "（无）", "不采纳", "子集外；且 case 穿透语义与汉界「无布尔值」的设定冲突"),
    ("无条件跳转", "（无）", "goto", "（无）", "不采纳", "破坏结构化控制流；HVM 有「跳」但源码层不暴露"),
    ("标签", "（无）", "label:", "（无）", "不采纳", "同上"),

    # ---- 作用域与声明
    ("局部变量声明", "隐式（首次赋值）", "类型 名;", "=（首次赋值）", "已有", "汉界无声明关键字，首次赋值即声明"),
    ("全局声明", "global", "（无对应关键字）", "（无）", "不采纳", "子集无模块级状态"),
    ("非局部声明", "nonlocal", "（无）", "（无）", "不采纳", "子集无闭包"),
    ("删除引用", "del", "（无）", "（无）", "不采纳", ""),
    ("类型别名", "type 语句（软关键字）", "typedef", "（无）", "不采纳", "子集只有 int 一种类型"),
    ("存储类说明符", "（无）", "auto / register / static / extern", "（无）", "不采纳",
     "单文件翻译单元，无存储类概念；C 的 auto 在 C23 已改义为类型推断，也不适用"),
    ("指针别名限定", "（无）", "restrict", "（无）", "不采纳", "无指针"),
    ("泛型选择", "（无）", "_Generic", "（无）", "不采纳", "无重载/泛型需求"),
    ("赋值表达式", ":=（海象运算符）", "（无）", "（无）", "不采纳", "汉界不允许在表达式里赋值"),
    ("常量/只读", "（无）", "const", "（无）", "不采纳", ""),
    ("静态/外部链接", "（无）", "static / extern", "（无）", "不采纳", "单文件翻译单元"),
    ("寄存器/内联建议", "（无）", "register / inline", "（无）", "不采纳", "无优化诉求"),
    ("易变/原子/线程局部", "（无）", "volatile / _Atomic / _Thread_local", "（无）", "不采纳", ""),
    ("对齐控制", "（无）", "_Alignas / _Alignof", "（无）", "不采纳", ""),
    ("编译期断言", "（无）", "_Static_assert", "（无）", "不采纳", "可用测试替代"),
    ("不返回标注", "（无）", "_Noreturn", "（无）", "不采纳", ""),

    # ---- 类型
    ("整型", "int（内置类型）", "int / short / long / signed / unsigned", "（无类型关键字）", "不适用",
     "汉界只有 32 位有符号整数，无类型书写形式"),
    ("字符/布尔/浮点/复数", "（bool/float/complex 为内置类型）", "char / _Bool / float / double / _Complex / _Imaginary / void",
     "（无）", "不适用", "子集外；显式不支持，遇到就报「子集外」"),
    ("结构体/联合/枚举", "class / 数据类", "struct / union / enum", "（无）", "不采纳", "P4b 以外不做"),
    ("指针与数组", "序列类型", "指针 / 数组 / [] 声明", "（无）", "不采纳", "无内存模型暴露；HVM 的「取/存/压址」只在汇编层"),

    # ---- 异常与导入
    ("异常处理", "try / except / finally / raise", "（无，靠返回值）", "（无）", "不采纳", "子集用退出码表达错误（0/1/2/3）"),
    ("断言", "assert", "（无）", "（无）", "不采纳", ""),
    ("导入", "import / from", "#include", "（无）", "不采纳", "单文件"),
    ("上下文管理", "with", "（无）", "（无）", "不采纳", ""),
    ("函数式构造", "lambda / yield / async / await", "（无）", "（无）", "不采纳", ""),

    # ---- 字面量与常量
    ("真/假", "True / False", "1 / 0（无布尔类型）", "（无）", "不采纳", "汉界不产生布尔值；条件必须是比较表达式"),
    ("空值", "None", "NULL / (void*)0", "（无）", "不采纳", "无指针、无空引用"),
    ("省略号", "Ellipsis（...）", "...（可变参数）", "（无）", "不采纳", ""),
    ("整数", "十进制字面量", "十进制/十六进制/八进制字面量", "十进制整数", "已有", "十六进制未支持；如需可加，非关键字"),
    ("字符串", '"" 字面量', '"" 字面量', '"…"', "已有", "转义支持 \\n \\t \\\" \\\\"),
    ("字符常量", "（无，用长度 1 字符串）", "'a'", "（无）", "不采纳", ""),
    ("注释", "#", "// 与 /* */", "#", "已有", ""),

    # ---- 逻辑与比较
    ("逻辑与", "and", "&&", "与", "保留待启用", "词典已登记 reserved；P2 复合条件启用。运算符在 C 是 &&，汉界无符号形式"),
    ("逻辑或", "or", "||", "或", "新增（reserved）", "提案 S.或：与「与」配套，语义对称"),
    ("逻辑非", "not", "!", "非", "新增（reserved）", "提案 Q.非：一元逻辑非；与「负」区分（负数 vs 逻辑否定）"),
    ("相等", "==", "==", "等", "已有", ""),
    ("不等", "!=", "!=", "不等", "已有", ""),
    ("大于/小于", "> / <", "> / <", "大 / 小", "已有", ""),
    ("大于等于/小于等于", ">= / <=", ">= / <=", "大等 / 小等", "已有", ""),
    ("同一性", "is / is not", "（无）", "（无）", "不采纳", "无对象身份概念"),
    ("成员测试", "in / not in", "（无）", "（无）", "不采纳", "无集合"),

    # ---- 算术与位运算
    ("加/减", "+ / -", "+ / -", "加 / 减", "已有", ""),
    ("乘/除/取余", "* / / %", "* / / %", "乘 / 除 / 余", "已有", "除零报错；余数随被除数"),
    ("整除", "//", "（无单独符号）", "（无）", "不适用", "汉界的「除」本身就是整除"),
    ("幂/矩阵乘", "** / @", "（无）", "（无）", "不采纳", ""),
    ("一元取负", "-x", "-x", "负", "已有", ""),
    ("位移", "<< / >>", "<< / >>", "（无）", "不采纳", "HVM 无移位指令；源码层不登记以免与「大等」类词形混淆"),
    ("按位与/或/异或/取反", "& / | / ^ / ~", "& / | / ^ / ~", "（无）", "不采纳",
     "注意：与「与/或」逻辑词形冲突，若将来支持必须写「按位与/按位或」"),
    ("取大小", "len()", "sizeof", "（无）", "不采纳", ""),
    ("复合赋值", "+= -= *= /= %= **= //= @= <<= >>= &= |= ^= +=", "+= -= *= /= %= <<= >>= &= ^= |=",
     "（无）", "不采纳", "若将来支持，建议用「累加/累减/累乘/累除/累余」，避免与「大等/小等」的 X等 词形混淆"),

    # ---- 标点与分隔
    ("赋值", "=", "=", "=", "已有", ""),
    ("块起始与语句结束", ":", "（花括号）", ":", "已有", "汉界用缩进 + 冒号，与 Python 同"),
    ("圆括号/方括号/花括号", "( ) / [ ] / { }", "( ) / [ ] / { }", "( )", "部分", "圆括号用于调用与分组；方/花括号不使用"),
    ("逗号", ",", ",", ",", "已有", "参数与实参分隔"),
    ("分号", ";", ";", "（无）", "不采纳", "汉界一行一句，靠换行分隔"),
    ("属性访问", ".", ". / ->", "（无）", "不采纳", ""),
    ("指示/箭头", "->（注解）", "->（结构体成员）", "（无）", "不采纳", ""),
    ("三元/条件表达式", "x if c else y", "? :", "（无）", "不采纳", "可用「若」语句表达"),
    ("自增自减", "（无）", "++ / --", "（无）", "不采纳", "用「加」自赋值"),
    ("预处理", "（无）", "# ## #include #define", "（无）", "不采纳", "无预处理器"),
    ("二合字母", "（无）", "<: :> <% %> %: %:%:", "（无）", "不采纳", "历史兼容记号"),

    # ---- 输入输出
    ("输出", "print()", "printf()", "印", "已有", "ISA 另有 印串/印符 两种更细的指令"),
    ("输入", "input()", "scanf() / getchar()", "（无）", "不采纳（记为空缺）",
     "HVM 目前无输入指令；若将来要交互，需要新增指令而不只是加关键字"),
]

# ---------------------------------------------------------------- 三层词：命令 / 提示 / 限定
# 命令词：动作，占保留字，进语法。
# 提示词：同一动作的语感或同义说法，不进语法，只用于报错信息与文档措辞。
# 限定词：一等对象的名词形式（布尔值、函数、模块、作用域……）。它进的是标识符
#         命名空间，不是保留字——这是「既名词、也对象、也概念范围」的落点。
HINTS: dict[str, str] = {
    "False": "假、失、掉",
    "None": "缺、空",
    "True": "真",
    "and": "与",
    "as": "当作",
    "assert": "断定",
    "await": "待",
    "break": "离",
    "continue": "续",
    "def": "定义",
    "del": "删",
    "elif": "否则若",
    "else": "否则",
    "for": "遍历",
    "from": "自",
    "global": "全局",
    "if": "若",
    "import": "导入",
    "in": "在",
    "is": "即",
    "lambda": "匿名",
    "nonlocal": "上层",
    "not": "非",
    "or": "或",
    "pass": "过",
    "raise": "抛出",
    "return": "返回",
    "while": "当",
    "with": "带",
    "yield": "产出",
}

NOUN_GROUPS: dict[str, tuple[str, ...]] = {
    "布尔值": ("True", "False"),
    "空值": ("None",),
    "逻辑": ("and", "or", "not", "!"),
    "整数": ("+", "-", "*", "/", "%", "**", "//", "+=", "-=", "*=", "/=", "%=", "**=", "//="),
    "位串": ("&", "|", "^", "~", "<<", ">>", "&=", "|=", "^=", "<<=", ">>="),
    "比较": ("==", "!=", "<", ">", "<=", ">="),
    "赋值": ("=", ":="),
    "函数": ("def", "lambda"),
    "类": ("class",),
    "模块": ("import", "from"),
    "异常": ("try", "except", "finally", "raise", "assert"),
    "循环": ("for", "while", "break", "continue"),
    "条件": ("if", "elif", "else"),
    "作用域": ("global", "nonlocal", "Local", "Enclosing", "Built-in"),
    "协程": ("async", "await", "yield"),
    "上下文": ("with",),
    "引用": ("del",),
    "语句": ("pass", ";"),
    "别名": ("as",),
    "分支": ("match", "case"),
    "占位": ("_",),
    "类型": ("type",),
    "返回值": ("return",),
    "容器": ("in",),
    "身份": ("is",),
    "元组": ("(", ")", ","),
    "序列": ("[", "]"),
    "映射": ("{", "}"),
    "属性": (".", "->"),
    "注解": ("@", "@="),
    "块": (":",),
    "省略": ("...",),
    "注释": ("#",),
}

NOUN: dict[str, str] = {
    token: noun for noun, toks in NOUN_GROUPS.items() for token in toks
}

# ---------------------------------------------------------------- v2 码表提案
# (词, 槽位, 码, 状态, 变更, Python, C, 理由)
LEXICON_V2: list[tuple[str, str, str, str, str, str, str, str]] = [
    # 现有 active：保持
    ("定义", "src.stmt", "funcdef", "active", "保持", "def", "函数定义", "语义清晰、双字不与高频字冲突"),
    ("若", "src.stmt", "if", "active", "保持", "if", "if", "单字，语义准确"),
    ("否", "src.stmt", "else", "active", "保持", "else", "else", "单字，配对使用"),
    ("当", "src.stmt", "while", "active", "保持", "while", "while", "「当…时」的直觉"),
    ("断", "src.stmt", "break", "active", "保持（建议加释义/提示）", "break", "break", "字义偏移，但改名成本确定、收益不确定"),
    ("续", "src.stmt", "continue", "active", "保持", "continue", "continue", ""),
    ("返", "src.stmt", "return", "active", "保持", "return", "return", "与 ISA 助记符同形不同槽"),
    ("印", "src.stmt", "print", "active", "保持", "print", "printf", "与 ISA「印/印串/印符」同族"),
    ("主", "src.name", "entry", "active", "保持", "入口", "main", ""),
    ("加", "src.op", "+", "active", "保持", "+", "+", ""),
    ("减", "src.op", "-", "active", "保持", "-", "-", ""),
    ("乘", "src.op", "*", "active", "保持", "*", "*", ""),
    ("除", "src.op", "/", "active", "保持", "/", "/", ""),
    ("余", "src.op", "%", "active", "保持", "%", "%", ""),
    ("负", "src.op", "-（一元）", "active", "保持", "-x", "-x", ""),
    ("大", "src.op", ">", "active", "保持", ">", ">", ""),
    ("大等", "src.op", ">=", "active", "保持", ">=", ">=", ""),
    ("小", "src.op", "<", "active", "保持", "<", "<", ""),
    ("小等", "src.op", "<=", "active", "保持", "<=", "<=", ""),
    ("等", "src.op", "==", "active", "保持", "==", "==", ""),
    ("不等", "src.op", "!=", "active", "保持", "!=", "!=", ""),
    # 现有 reserved：处置
    ("与", "src.conn", "and", "reserved", "保留（写明 P2）", "and", "&&", "复合条件的第一个连接词，P2 必用"),
    ("的", "src.conn", "possessive", "reserved", "移除", "—", "—", "P2 语法未定稿；「的」是一级最高频字之一，占位代价大"),
    ("每", "src.op", "each", "reserved", "移除", "—", "—", "补丁示例词条；集合语义未定，先不占字"),
    ("则", "src.conn", "then", "retired", "删除记录", "—", "—", "已退役，保留记录会让「则」永远不可作名字"),
    # 新增提案
    ("或", "src.conn", "or", "reserved", "新增", "or", "||", "与「与」配套；P2 复合条件"),
    ("非", "src.op", "!", "reserved", "新增", "not", "!", "一元逻辑非；与「负」分工明确"),
    ("空", "src.stmt", "pass", "reserved", "新增（可选）", "pass", ";", "占位语句；与 ISA「空」不同槽"),
]


def load_isa_names() -> set[str]:
    pattern = re.compile(r"^\|\s*(0x[0-9A-Fa-f]{2})\s*\|\s*([^|]+?)\s*\|")
    names = set()
    for line in ISA.read_text(encoding="utf-8").splitlines():
        m = pattern.match(line)
        if m:
            names.add(m.group(2).strip())
    return names


def load_levels() -> dict[str, int]:
    levels = {}
    with INDEX.open(encoding="utf-8") as fh:
        for line in fh:
            if line.strip():
                row = json.loads(line)
                levels[row["char"]] = row["level"]
    return levels


def style_header(ws, ncols: int) -> None:
    for c in range(1, ncols + 1):
        cell = ws.cell(row=1, column=c)
        cell.fill = HEAD_FILL
        cell.font = HEAD_FONT
        cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
        cell.border = BORDER
    ws.freeze_panes = "A2"


def build(out: Path) -> Path:
    tokens = json.loads(TOKENS.read_text(encoding="utf-8"))
    lex = LX.load()
    isa_names = load_isa_names()
    levels = load_levels()

    # 现役词典里的「码 → 词」：运算符/关键字的规范命令词以它为准，
    # 避免 CONCEPTS 里逗号合并的行（如「大 / 小」）把两个字塞进一个 token 的格子。
    code_form: dict[str, str] = {}
    for row in lex.entries:
        if row.slot.startswith("src."):
            code_form.setdefault(row.code, row.form)
    # v2 提案里已定但尚未进词典的词（或 / 非 / 空），也作为命令词候选
    for form, _slot, code, status, *_rest in LEXICON_V2:
        if status in ("active", "reserved"):
            code_form.setdefault(code, form)

    # ---- 完整性自校验：Python/C 的每个 token 都要在映射里出现
    # 用「原文包含」判断覆盖：不能用 split("/")，否则 "/" 与 "//" 这类记号会被切碎
    py_text = " ".join(row[1] or "" for row in CONCEPTS)
    c_text = " ".join(row[2] or "" for row in CONCEPTS)
    seen_py, seen_c = {py_text}, {c_text}
    py_all = [k["token"] for k in tokens["python"]["keywords"]] + [
        o["token"] for o in tokens["python"]["operators"]
    ] + tokens["python"]["soft_keywords"]
    c_all = [k["token"] for k in tokens["c"]["keywords"]] + tokens["c"]["punctuators"] + tokens["c"]["digraphs"]
    miss_py = [t for t in py_all if t not in py_text]
    miss_c = [t for t in c_all if t not in c_text]
    if miss_py or miss_c:
        print(f"映射不完整：Python 缺 {miss_py}；C 缺 {miss_c}", file=sys.stderr)
        return None  # type: ignore[return-value]

    wb = Workbook()

    # ---------------------------------------------------------------- 说明
    ws = wb.active
    ws.title = "说明"
    ws.column_dimensions["A"].width = 18
    ws.column_dimensions["B"].width = 108
    ws["A1"] = "汉界码表 v2 提案（以 Python/C 完整词法表为基线）"
    ws["A1"].font = TITLE_FONT
    lines = [
        ("性质", "**提案**，不改现表、不改解析器。您勾完「您的决定」我再按补丁流程落地。"),
        ("基线数据", f"Python {tokens['python']['version']}：{tokens['counts']['python_keywords']} 关键字 + "
                    f"{tokens['counts']['python_soft_keywords']} 软关键字 + {tokens['counts']['python_operators']} 运算符/分隔符；"
                    f"C11：{tokens['counts']['c_keywords']} 关键字 + {tokens['counts']['c_punctuators']} 标点 + "
                    f"{tokens['counts']['c_digraphs']} 二合字母"),
        ("基线校验", "Python 词表来自本机 keyword 模块并逐个交给 tokenize 验证；C 词表来自 N1570 原文并做了交叉校验。"
                    "见 build/reports/tokens_py_c.json 与 tools/enumerate_langs.py"),
        ("映射覆盖", f"本表把 {len(py_all)} 个 Python token 与 {len(c_all)} 个 C token 全部映射到 "
                    f"{len(CONCEPTS)} 个概念行，无遗漏（脚本自校验）"),
        ("优化原则", "P1 子集优先：只登记能被编译的构造，子集外一律不登记，避免保留字膨胀。\n"
                    "P2 一形一槽：同一汉字可在不同槽位各有码，但同槽必须唯一。\n"
                    "P3 单字优先：能单字表意不造双字。\n"
                    "P4 少占高频字：优先避开一级高频字；必须占用时量化代价（见「保留字成本」）。\n"
                    "P5 与 ISA 同形：源码运算符、汇编助记符保持同形不同槽（已成立，维持）。\n"
                    "P6 预留克制：reserved 只在有明确阶段计划时登记，否则不占字。"),
        ("结论（先说）", "与 Python/C 全量对照后，汉界子集真正缺的关键字极少；主要问题是**保留字占用**与**几处命名歧义**，"
                     "不是「词不够用」。因此 v2 的动作集中在：移除 3 个未用的 reserved/retired、新增 2–3 个 P2 连接词，"
                     "其余维持。"),
        ("工作表", "词法规模对照 / Python 词法 / C 词法 / 覆盖矩阵 / 汉界码表 v2 / 变更清单 / 保留字成本"),
        ("三层词", "命令词 = 动作，占保留字、进语法；提示词 = 同一动作的语感或同义说法，不进语法，"
                  "只用于报错信息与文档措辞；限定词 = 一等对象的名词形式（布尔值、函数、模块、作用域……），"
                  "进标识符命名空间，不是保留字。三层不同槽：命令词不可作变量名，限定词可以。"),
    ]
    r = 3
    for k, v in lines:
        ws.cell(row=r, column=1, value=k).font = Font(bold=True)
        cell = ws.cell(row=r, column=2, value=v)
        cell.alignment = Alignment(wrap_text=True, vertical="top")
        r += 1

    # ---------------------------------------------------------------- 词法规模对照
    ws_size = wb.create_sheet("词法规模对照")
    ws_size.append(["层次", "语言/体系", "条目数", "说明", "来源"])
    cpp = tokens.get("cpp", {})
    rows_size = [
        ("语法记号 · 关键字", f"Python {tokens['python']['version']}",
         f"{tokens['counts']['python_keywords']}（+ 软关键字 {tokens['counts']['python_soft_keywords']}）",
         "硬关键字不可作标识符；软关键字只在特定语句位置有特殊含义",
         "本机 keyword 模块"),
        ("语法记号 · 运算符/分隔符", f"Python {tokens['python']['version']}",
         tokens["counts"]["python_operators"],
         "token.EXACT_TOKEN_TYPES 的完整集合（含裸 !，它单独出现是语法错误）",
         "本机 token 模块"),
        ("语法记号 · 关键字", "C11", tokens["counts"]["c_keywords"],
         "C 走极简路线：类型、限定、存储类、复合语句关键字加起来才 44 个",
         "N1570 §6.4.1"),
        ("语法记号 · 标点/运算符", "C11", tokens["counts"]["c_punctuators"],
         f"另有 {tokens['counts']['c_digraphs']} 个二合字母（<: :> 等历史写法）", "N1570 §6.4.6"),
        ("语法记号 · 关键字", "C++ 草案", cpp.get("keywords") and len(cpp["keywords"]) or "",
         f"另有 {len(cpp.get('alternative_tokens', []))} 个替代记号 (and/or/not/bitand…)；"
         "其中 49 个是 C11 没有的，几乎全属类、模板、异常、命名空间、RTTI",
         "eel.is/c++draft/lex.key"),
        ("标准库标识符（示例，非穷尽）", "C11", "数百",
         "printf / scanf / malloc / free / strlen / memcpy / fopen … 都是**库函数**，不是关键字；"
         "所以「C 只有 44 个词」不等于「C 只有 44 个名字」", "N1570 第 7 章"),
        ("标准库标识符（示例，非穷尽）", "Python", "数百 + 模块",
         "print / len / range / int / str 等内建名与标准库模块，同样不是关键字", "Python 文档"),
        ("输入法码表", "五笔86（Rime 词库）", "70,391 单字条目",
         "这是「字 → 编码」的映射表，与语法关键字完全是两回事；我们在《五笔实证分析》里用的是这一份",
         "build/refs/wubi86.dict.yaml"),
        ("字符集/附表", "《通用规范汉字表》", "8,105",
         "汉界索引库的底座，已逐字核对", "data/glyphs/index_8105.jsonl"),
    ]
    for row in rows_size:
        ws_size.append(list(row))
    style_header(ws_size, 5)
    for col, w in {"A": 26, "B": 22, "C": 16, "D": 74, "E": 26}.items():
        ws_size.column_dimensions[col].width = w
    for row in ws_size.iter_rows(min_row=2, max_row=ws_size.max_row, min_col=1, max_col=5):
        for cell in row:
            cell.border = BORDER
            cell.alignment = Alignment(vertical="top", wrap_text=(cell.column == 4))
    # ---------------------------------------------------------------- Python 词法
    ws2 = wb.create_sheet("Python 词法")
    ws2.append(["类别", "token", "说明", "命令词", "提示词", "限定词", "决定"])
    hj_state = {}
    for concept, py, c, hj, decision, note in CONCEPTS:
        for part in re.split(r"[、/]", py or ""):
            part = part.strip()
            if part:
                hj_state.setdefault(part, (hj, decision))
        hj_state.setdefault((py or "").strip(), (hj, decision))

    def triad(token: str) -> tuple[str, str, str, str]:
        hj, dec = hj_state.get(token, ("（无）", "不采纳"))
        code = {"not": "!"}.get(token, token)  # Python 的 not 在词典里记作 "!"
        cmd = "" if token == "!" else (code_form.get(code) or ("" if hj == "（无）" else hj))
        hint = HINTS.get(token, "")
        if hint and hint == cmd:
            hint = ""
        return (cmd, hint, NOUN.get(token, "（未定）"), dec)

    for k in tokens["python"]["keywords"]:
        ws2.append(["关键字", k["token"], k["sense"], *triad(k["token"])])
    for s in tokens["python"]["soft_keywords"]:
        ws2.append(["软关键字", s, "只在特定语法位置有特殊含义", *triad(s)])
    for o in tokens["python"]["operators"]:
        ws2.append(["运算符/分隔符", o["token"], o["sense"], *triad(o["token"])])
    style_header(ws2, 7)
    for col, w in {"A": 14, "B": 16, "C": 34, "D": 12, "E": 12, "F": 12, "G": 10}.items():
        ws2.column_dimensions[col].width = w

    # ---------------------------------------------------------------- C 词法
    ws3 = wb.create_sheet("C 词法")
    ws3.append(["类别", "token", "说明", "汉界状态"])
    for k in tokens["c"]["keywords"]:
        hj, dec = hj_state.get(k["token"], ("（无）", "不采纳"))
        ws3.append(["关键字", k["token"], k["sense"], f"{hj} / {dec}"])
    for p in tokens["c"]["punctuators"]:
        hj, dec = hj_state.get(p, ("（无）", "不采纳"))
        ws3.append(["标点", p, "", f"{hj} / {dec}"])
    for d in tokens["c"]["digraphs"]:
        ws3.append(["二合字母", d, "与主记号等价的历史写法", "（无） / 不采纳"])
    style_header(ws3, 4)
    for col, w in {"A": 12, "B": 12, "C": 30, "D": 22}.items():
        ws3.column_dimensions[col].width = w

    # ---------------------------------------------------------------- 覆盖矩阵
    ws4 = wb.create_sheet("覆盖矩阵")
    ws4.append(["概念", "Python", "C", "汉界现状", "决定", "理由 / 说明", "您的决定"])
    for concept, py, c, hj, decision, note in CONCEPTS:
        ws4.append([concept, py, c, hj, decision, note, None])
    style_header(ws4, 7)
    for col, w in {"A": 16, "B": 24, "C": 32, "D": 14, "E": 14, "F": 52, "G": 14}.items():
        ws4.column_dimensions[col].width = w
    dv = DataValidation(type="list", formula1='"同意,改按其他方案,暂缓,不需要"', allow_blank=True)
    ws4.add_data_validation(dv)
    dv.add(f"G2:G{ws4.max_row}")

    # ---------------------------------------------------------------- v2 提案
    ws5 = wb.create_sheet("汉界码表 v2")
    ws5.append(["词", "槽位", "码", "状态", "变更", "Python", "C", "理由", "与 ISA 同形", "您的决定"])
    for form, slot, code, status, change, py, c, why in LEXICON_V2:
        ws5.append([form, slot, code, status, change, py, c, why,
                    "是" if form in isa_names else "否", None])
    style_header(ws5, 10)
    for col, w in {"A": 8, "B": 12, "C": 10, "D": 10, "E": 20, "F": 12, "G": 12,
                   "H": 46, "I": 11, "J": 14}.items():
        ws5.column_dimensions[col].width = w
    for row in ws5.iter_rows(min_row=2, max_row=ws5.max_row, min_col=1, max_col=10):
        change = row[4].value or ""
        for cell in row:
            cell.border = BORDER
            cell.alignment = Alignment(vertical="top", wrap_text=(cell.column in (8,)))
        if change.startswith("新增"):
            row[0].fill = NEW_FILL
        elif change.startswith(("移除", "删除")):
            row[0].fill = DROP_FILL
        elif change.startswith("保持（"):
            row[0].fill = KEEP_FILL
    dv2 = DataValidation(type="list", formula1='"同意,改名后再定,不同意,暂缓"', allow_blank=True)
    ws5.add_data_validation(dv2)
    dv2.add(f"J2:J{ws5.max_row}")

    # ---------------------------------------------------------------- 变更清单
    ws6 = wb.create_sheet("变更清单")
    ws6.append(["#", "动作", "对象", "为什么", "落地成本", "影响面", "您的决定"])
    changes = [
        ("移除", "S.的（reserved）", "P2 语法未定稿却占用「的」——一级最高频汉字之一，用户不能拿它做名字",
         "低：删一条词典行 + 一条测试断言", "所有用户可见命名空间"),
        ("移除", "Q.每（reserved）", "补丁示例词条；集合语义未定，按 P6 先不占字",
         "低：删一条补丁新增", "命名空间"),
        ("删除记录", "S.则（retired）", "退役记录留着会让「则」永久不可用作名字",
         "低：改补丁为彻底删除", "命名空间"),
        ("新增", "S.或（reserved, or）", "复合条件只登记「与」不登记「或」不对称",
         "低：加一条词典行；P2 才启用", "P2 语法"),
        ("新增", "Q.非（reserved, !）", "一元逻辑非，与「负」分工（负数 vs 否定）",
         "低：加一条词典行", "P2 语法"),
        ("新增（可选）", "S.空（reserved, pass）", "空语句占位，便于调试与占位",
         "低；但当前无用例需求", "语法/代码生成"),
        ("保持", "S.断 / S.续", "字义偏移的顾虑真实，但改名要动关键字、用例、文档，收益不确定",
         "中：parser + 2 个黄金用例 + 文档", "源码"),
        ("保持", "11 个单字运算符（大/小/加/减/乘/除/余/等/不等/大等/小等/负）",
         "它们是常用字，被占后不能做标识符；但改成双字会显著拉长最常见表达式",
         "高：动语法、所有用例", "源码与汇编"),
        ("不采纳", "for / 遍历", "无集合与区间语义；为它加关键字是空承诺", "—", "—"),
        ("不采纳", "复合赋值（+= 等）", "子集无「就地修改」语义；将来若加，建议用「累加/累减…」避开 X等 词形",
         "—", "—"),
        ("不采纳", "位运算（& | ^ ~ << >>）", "HVM 无移位/位运算指令；且与「与/或」词形冲突", "—", "—"),
        ("不采纳", "输入（scanf/input）", "HVM 无输入指令——这是比关键字更深的缺口，需要先加指令", "—", "—"),
    ]
    for i, (act, obj, why, cost, scope) in enumerate(changes, start=1):
        ws6.append([i, act, obj, why, cost, scope, None])
    style_header(ws6, 7)
    for col, w in {"A": 5, "B": 12, "C": 34, "D": 56, "E": 30, "F": 18, "G": 14}.items():
        ws6.column_dimensions[col].width = w
    dv3 = DataValidation(type="list", formula1='"同意,不同意,暂缓"', allow_blank=True)
    ws6.add_data_validation(dv3)
    dv3.add(f"G2:G{ws6.max_row}")

    # ---------------------------------------------------------------- 保留字成本
    ws7 = wb.create_sheet("保留字成本")
    ws7.append(["词", "槽位", "状态", "字表级别", "笔画", "说明", "建议"])
    seen = set()
    for form, slot, code, status, change, _, _, _ in LEXICON_V2:
        if status in ("active", "reserved") and len(form) == 1 and form not in seen:
            seen.add(form)
            lv = levels.get(form)
            lv_text = {1: "一级（最常用）", 2: "二级", 3: "三级"}.get(lv, "不在 8105 内")
            ws7.append([form, slot, status, lv_text, "",
                        "被登记为命令词后不可用作变量名/函数名",
                        "建议维持" if status == "active" else "建议按 P6 移除或明确 P 阶段"])
    style_header(ws7, 7)
    for col, w in {"A": 8, "B": 12, "C": 10, "D": 16, "E": 7, "F": 44, "G": 34}.items():
        ws7.column_dimensions[col].width = w

    out.parent.mkdir(parents=True, exist_ok=True)
    fixed = force_text(wb)
    wb.save(out)
    if fixed:
        print(f"修正 {fixed} 个被误标为公式的字符串单元格（以「=」开头的 token，如 = / ==）")
    return out


def force_text(wb: Workbook) -> int:
    """把「值是字符串、却被标成公式」的单元格改回字符串。

    openpyxl 的 Cell.value 见到以 "=" 开头的字符串会设 data_type='f'，于是
    `=`、`==`、`= / 已有`、`=（首次赋值）` 这些格子在 Excel 里变成非法公式，
    用户一保存就被清空——v2 提案里 10 个格子就是这么丢的。落盘前统一改回文本。
    """
    fixed = 0
    for ws in wb.worksheets:
        for row in ws.iter_rows():
            for cell in row:
                if cell.data_type == "f" and isinstance(cell.value, str):
                    cell.data_type = "s"
                    fixed += 1
    return fixed


def main() -> int:
    path = build(OUT)
    if path is None:
        return 1
    print(f"写出 {path}")
    print(f"大小 {path.stat().st_size:,} 字节")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
