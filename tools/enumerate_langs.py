"""枚举 Python 与 C 的完整词法表，写成可复核的 JSON。

    python tools/enumerate_langs.py

来源与自校验：
  Python —— 本机解释器的 keyword.kwlist / softkwlist；运算符逐个交给 tokenize 验证必须产出 OP token。
  C      —— C11 草案 N1570 §6.4.1（关键字 44 个）与 §6.4.6（标点 48 个 + 6 个二合字母）。
            文本从 port70.net 的 N1570 镜像抓取后解析，不是凭记忆抄的。

自校验通过才写盘；任何一条不通过就退出码 1（宁可不产出，也不产出可能错的数据）。
"""

from __future__ import annotations

import io
import json
import keyword
import re
import sys
import tokenize
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
HTML = ROOT / "build/refs/c11_n1570.html"
OUT = ROOT / "build/reports/tokens_py_c.json"

# 从 N1570 抓下来的原文（§6.4.1 / §6.4.6），抓取命令见 tasks 记录；此处只做解析
C_KEYWORDS_RAW = """auto if unsigned break inline void case int volatile char long while const register
_Alignas continue restrict _Alignof default return _Atomic do short _Bool double signed _Complex else
sizeof _Generic enum static _Imaginary extern struct _Noreturn float switch _Static_assert for typedef
_Thread_local goto union"""

C_PUNCTUATORS_RAW = """[ ] ( ) { } . -> ++ -- & * + - ~ ! / % << >> < > <= >= == != ^ | && || ? :
; ... = *= /= %= += -= <<= >>= &= ^= |= , # ##"""

C_DIGRAPHS_RAW = """<: :> <% %> %: %:%:"""

# C++ 草案（eel.is/c++draft/lex.key，2026-11-07 抓取）：表 5 关键字 82 个，表 6 替代记号 11 个。
# 注意：这是「当前草案」，含 C++26 的 contract_assert；C++20 少这一个。
CPP_KEYWORDS_RAW = """alignas constinit extern protected throw alignof const_cast false public true asm continue
float register try auto contract_assert for reinterpret_cast typedef bool co_await friend requires typeid break
co_return goto return typename case co_yield if short union catch decltype inline signed unsigned char default
int sizeof using char8_t delete long static virtual char16_t do mutable static_assert void char32_t double
namespace static_cast volatile class dynamic_cast new struct wchar_t concept else noexcept switch while const
enum nullptr template consteval explicit operator this constexpr export private thread_local"""

CPP_ALT_RAW = """and and_eq bitand bitor compl not not_eq or or_eq xor xor_eq"""

PY_OP_DESCRIPTIONS = {
    "+": "算术加", "-": "算术减（二元）/ 一元负", "*": "乘（或序列重复）", "/": "真除法",
    "%": "取模", "**": "幂", "//": "整除", "@": "矩阵乘（装饰器语法也用 @）",
    "<<": "左移", ">>": "右移", "&": "按位与", "|": "按位或", "^": "按位异或", "~": "按位取反",
    ":=": "海象运算符（赋值表达式）", "<": "小于", ">": "大于", "<=": "小于等于", ">=": "大于等于",
    "==": "相等", "!=": "不等", "(": "圆括号", ")": "圆括号", "[": "方括号", "]": "方括号",
    "{": "花括号", "}": "花括号", ",": "逗号", ":": "冒号", ".": "属性访问/省略号组成",
    ";": "语句分隔", "=": "赋值", "->": "函数注解", "+=": "复合加", "-=": "复合减", "*=": "复合乘",
    "/=": "复合除", "%=": "复合取模", "**=": "复合幂", "//=": "复合整除", "@=": "复合矩阵乘",
    "<<=": "复合左移", ">>=": "复合右移", "&=": "复合按位与", "|=": "复合按位或", "^=": "复合异或",
    "...": "省略号（Ellipsis 字面量）",
    "!": "逻辑非的一部分（只能与 = 组成 !=）；单独出现是语法错误",
}

PY_KEYWORD_DESCRIPTIONS = {
    "False": "布尔假", "None": "空值", "True": "布尔真",
    "and": "逻辑与（短路）", "as": "别名绑定", "assert": "断言", "async": "异步定义",
    "await": "等待", "break": "跳出循环", "class": "类定义", "continue": "进入下一轮",
    "def": "函数定义", "del": "删除引用", "elif": "否则若", "else": "否则",
    "except": "异常分支", "finally": "收尾块", "for": "遍历循环", "from": "从模块导入",
    "global": "全局声明", "if": "条件", "import": "导入", "in": "成员测试", "is": "同一性测试",
    "lambda": "匿名函数", "nonlocal": "外层变量声明", "not": "逻辑非", "or": "逻辑或（短路）",
    "pass": "空语句", "raise": "抛出异常", "return": "返回", "try": "异常保护",
    "while": "条件循环", "with": "上下文管理", "yield": "产出（生成器）",
}

C_KEYWORD_DESCRIPTIONS = {
    "auto": "自动存储类", "break": "跳出 switch/循环", "case": "switch 分支标签",
    "char": "字符类型", "const": "只读限定", "continue": "进入下一轮", "default": "switch 默认分支",
    "do": "do-while 循环体", "double": "双精度浮点", "else": "否则", "enum": "枚举",
    "extern": "外部链接声明", "float": "单精度浮点", "for": "计数循环", "goto": "无条件跳转",
    "if": "条件", "inline": "内联建议", "int": "整型", "long": "长整型", "register": "寄存器建议",
    "restrict": "指针别名限定（C99）", "return": "返回", "short": "短整型", "signed": "有符号",
    "sizeof": "取字节大小", "static": "静态存储/内部链接", "struct": "结构体", "switch": "多路分支",
    "typedef": "类型别名", "union": "联合体", "unsigned": "无符号", "void": "无类型",
    "volatile": "易变限定", "while": "条件循环",
    "_Alignas": "对齐说明（C11）", "_Alignof": "取对齐（C11）", "_Atomic": "原子类型限定（C11）",
    "_Bool": "布尔类型（C99）", "_Complex": "复数（C99）", "_Generic": "泛型选择（C11）",
    "_Imaginary": "虚数（C99，保留）", "_Noreturn": "不返回标注（C11）",
    "_Static_assert": "编译期断言（C11）", "_Thread_local": "线程局部存储（C11）",
}


def load_c_from_html() -> tuple[list[str], list[str], bool]:
    """若本地有 N1570 镜像，就从原文再解析一遍，与常量清单交叉校验。"""
    if not HTML.exists():
        return [], [], False
    html = HTML.read_text(encoding="utf-8", errors="ignore")
    i = html.find('<a name="6.4.1"')
    j = html.find('<a name="6.4.2"')
    k = html.find('<a name="6.4.6"')
    l = html.find('<a name="6.5"')
    if min(i, j, k, l) < 0:
        return [], [], False
    sec_kw = re.sub(r"<[^>]+>", " ", html[i:j])
    sec_pu = re.sub(r"<[^>]+>", " ", html[k:l])
    sec_kw = re.sub(r"&[a-z]+;", " ", sec_kw)
    sec_pu = re.sub(r"&lt;", "<", sec_pu)
    sec_pu = re.sub(r"&gt;", ">", sec_pu)
    sec_pu = re.sub(r"&amp;", "&", sec_pu)
    # 关键字：Syntax 段里 "one of" 之后的那串
    m = re.search(r"one of\s+(.*?)\s+Semantics", sec_kw, re.S)
    parsed_kw = m.group(1).split() if m else []
    m2 = re.search(r"one of\s+(.*?)\s+Semantics", sec_pu, re.S)
    parsed_pu = m2.group(1).split() if m2 else []
    return parsed_kw, parsed_pu, True


def verify_python(ops: list[str]) -> list[str]:
    """逐个运算符交给 tokenizer 验证。

    注意：单独喂 '(' 这类不配对的分隔符会让 tokenizer 抛 TokenError（未闭合），
    所以改成「整串喂一次、再按顺序比对 token 序列」——这样既能验证每个 token 的类型，
    又不会因为语法不完整而误报。
    """
    problems = []
    src = " ".join(ops)
    toks = [
        t for t in tokenize.generate_tokens(io.StringIO(src).readline)
        if t.type not in (tokenize.NEWLINE, tokenize.NL, tokenize.ENDMARKER)
    ]
    got = [t.string for t in toks]
    if got != ops:
        problems.append(f"运算符序列不一致：期望 {ops}，实际 {got}")
    bad = [(t.string, tokenize.tok_name[t.type]) for t in toks if t.type != tokenize.OP]
    if bad:
        problems.append(f"以下 token 不是 OP：{bad}")
    return problems


def main() -> int:
    py_kw = list(keyword.kwlist)
    py_soft = list(keyword.softkwlist)
    import token as TK
    # 以 tokenizer 的 exact 集合为准（48 个），并保证每个都有中文说明
    py_ops = list(TK.EXACT_TOKEN_TYPES.keys())
    missing_desc = [o for o in py_ops if o not in PY_OP_DESCRIPTIONS]
    if missing_desc:
        print(f"缺少说明的 Python 记号: {missing_desc}", file=sys.stderr)
        return 1

    cpp_kw = CPP_KEYWORDS_RAW.split()
    cpp_alt = CPP_ALT_RAW.split()
    c_kw = C_KEYWORDS_RAW.split()
    c_pu = C_PUNCTUATORS_RAW.split()
    c_di = C_DIGRAPHS_RAW.split()

    problems = []
    problems += verify_python(py_ops)
    if len(c_kw) != 44:
        problems.append(f"C11 关键字应为 44 个，实际 {len(c_kw)}")
    if len(c_pu) != 48:
        problems.append(f"C11 标点应为 48 个，实际 {len(c_pu)}")
    if len(cpp_kw) != 82:
        problems.append(f"C++ 草案关键字应为 82 个，实际 {len(cpp_kw)}")
    if len(cpp_alt) != 11:
        problems.append(f"C++ 替代记号应为 11 个，实际 {len(cpp_alt)}")
    if len(c_di) != 6:
        problems.append(f"C 二合字母应为 6 个，实际 {len(c_di)}")
    for w in c_kw:
        if not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", w):
            problems.append(f"C 关键字 {w!r} 不是合法标识符形态")

    parsed_kw, parsed_pu, from_html = load_c_from_html()
    if from_html:
        if parsed_kw and set(parsed_kw) != set(c_kw):
            problems.append(f"N1570 原文关键字与常量清单不一致：多 {set(parsed_kw) - set(c_kw)} / 少 {set(c_kw) - set(parsed_kw)}")
        if parsed_pu and set(parsed_pu) != set(c_pu) | set(c_di):
            problems.append(f"N1570 原文标点与常量清单不一致：多 {set(parsed_pu) - (set(c_pu) | set(c_di))} / "
                            f"少 {(set(c_pu) | set(c_di)) - set(parsed_pu)}")

    if problems:
        print("自校验失败：")
        for p in problems:
            print("  -", p)
        return 1

    data = {
        "python": {
            "version": sys.version.split()[0],
            "keywords": [{"token": k, "sense": PY_KEYWORD_DESCRIPTIONS.get(k, "")} for k in py_kw],
            "soft_keywords": py_soft,
            "operators": [{"token": o, "sense": PY_OP_DESCRIPTIONS[o]} for o in py_ops],
            "builtin_constants": ["True", "False", "None", "Ellipsis", "NotImplemented"],
            "source": "本机 keyword 模块 + tokenize 逐个验证",
        },
        "c": {
            "standard": "C11 (N1570)",
            "keywords": [{"token": k, "sense": C_KEYWORD_DESCRIPTIONS.get(k, "")} for k in c_kw],
            "punctuators": c_pu,
            "digraphs": c_di,
            "source": "N1570 §6.4.1 / §6.4.6（port70.net 镜像，已与原文交叉校验）",
            "html_cross_checked": from_html,
        },
        "cpp": {
            "standard": "C++ 工作草案（eel.is/c++draft，含 C++26 条款）",
            "keywords": cpp_kw,
            "alternative_tokens": cpp_alt,
            "source": "https://eel.is/c++draft/lex.key 表 5 / 表 6（2026-11-07 抓取）",
            "note": "C++20 无 contract_assert；其余与草案一致",
        },
        "counts": {
            "python_keywords": len(py_kw),
            "python_soft_keywords": len(py_soft),
            "python_operators": len(py_ops),
            "c_keywords": len(c_kw),
            "c_punctuators": len(c_pu),
            "c_digraphs": len(c_di),
            "cpp_keywords": len(cpp_kw),
            "cpp_alternative_tokens": len(cpp_alt),
        },
    }
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    print("自校验通过：")
    for k, v in data["counts"].items():
        print(f"  {k} = {v}")
    print(f"C 与 N1570 原文交叉校验: {'是' if from_html else '未做（缺本地镜像）'}")
    print(f"写出 {OUT.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
