"""C 产物的离线验收：五条不依赖 C 编译器的可判定条件。

本机没有 C 编译器，所以"C 能不能编译、跑出同样结果"无法在这里验证。
但下面五条是可离线判定的，而且覆盖了桥接最容易出错的地方：

1. **AST 往返**    汉界 AST → C → 汉界 AST，canonical 相等；
2. **映射完整**    生成 C 里出现的每个标识符都能在 `hj-map` 块里找到；
3. **纯 ASCII**    注释与字符串之外没有非 ASCII 字符（ASCII 命名决定的可证伪形式）；
4. **零初始化**    每个局部变量声明都带 `= 0`（对齐 HVM 的零初始化内存）；
5. **全路径返回**  非入口函数在每条路径上都 `return`（C 没有"HVM 残留值"语义）。

一条命令覆盖全部：

    python tools/hj.py verify-c tests\\cases\\*.hj
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from .ast_nodes import canonical
from .codegen_c import returns_on_all_paths, to_c
from .errors import HJError
from .parser_c import parse_c, read_map, tokenize

ORDER = ("ast_roundtrip", "map_coverage", "ascii_only", "zero_init", "all_paths_return")
TITLES = {
    "ast_roundtrip": "AST 往返",
    "map_coverage": "映射完整",
    "ascii_only": "纯 ASCII",
    "zero_init": "零初始化",
    "all_paths_return": "全路径返回",
}
C_KEYWORDS = {
    "if",
    "else",
    "while",
    "return",
    "break",
    "continue",
    "printf",
    "void",
    "int32_t",
    "int",
}

_COMMENT_RE = re.compile(r"/\*.*?\*/", re.S)
_LINE_COMMENT_RE = re.compile(r"//[^\n]*")
_STRING_RE = re.compile(r'"(?:\\.|[^"\\])*"')
_DECL_RE = re.compile(r"^\s*int32_t\s+([^();]+);\s*$")


@dataclass
class Result:
    name: str
    ok: bool
    detail: str = ""

    @property
    def title(self) -> str:
        return TITLES[self.name]


def strip_comments_and_strings(source: str) -> str:
    text = _COMMENT_RE.sub("", source)
    text = _LINE_COMMENT_RE.sub("", text)
    return _STRING_RE.sub('""', text)


def strip_static_helpers(source: str) -> str:
    """去掉 static 辅助函数块（parser_c 会整体跳过，这里用同一口径）。"""
    out = []
    i = 0
    n = len(source)
    while True:
        j = source.find("static", i)
        if j < 0:
            out.append(source[i:])
            return "".join(out)
        out.append(source[i:j])
        k = source.find("{", j)
        if k < 0:
            return "".join(out)
        depth = 0
        m = k
        while m < n:
            if source[m] == "{":
                depth += 1
            elif source[m] == "}":
                depth -= 1
                if depth == 0:
                    m += 1
                    break
            m += 1
        i = m


def _check_map_coverage(c_src: str) -> Result:
    try:
        names = read_map(c_src)
    except HJError as exc:
        return Result("map_coverage", False, str(exc))
    body = strip_static_helpers(c_src)
    try:
        tokens = tokenize(body)
    except HJError as exc:
        # 词法都过不去（比如出现非 ASCII 标识符）——这一条记失败，但不要中断整份报告
        return Result("map_coverage", False, f"无法词法分析：{exc}")
    missing = []
    for tok in tokens:
        if tok.kind == "ident" and tok.value not in C_KEYWORDS and tok.value not in names:
            missing.append(f"{tok.value}（第 {tok.line} 行）")
    if missing:
        return Result("map_coverage", False, "映射表缺少：" + "、".join(sorted(set(missing))))
    return Result("map_coverage", True, f"{len(names)} 个标识符已登记")


def _check_ascii(c_src: str) -> Result:
    body = strip_comments_and_strings(c_src)
    bad = sorted({ch for ch in body if ord(ch) > 127})
    if bad:
        shown = "、".join(f"{ch!r}" for ch in bad[:5])
        return Result("ascii_only", False, f"标识符区出现非 ASCII 字符：{shown}")
    return Result("ascii_only", True, "标识符区纯 ASCII")


def _check_zero_init(c_src: str) -> Result:
    suspects = []
    for lineno, line in enumerate(c_src.splitlines(), 1):
        m = _DECL_RE.match(line)
        if not m:
            continue
        for part in m.group(1).split(","):
            if "=" not in part:
                suspects.append(f"第 {lineno} 行 {part.strip()}")
    if suspects:
        return Result("zero_init", False, "未初始化的局部变量：" + "、".join(suspects))
    return Result("zero_init", True, "局部变量全部显式 = 0")


def _check_returns(program, back) -> Result:
    missing = [
        fd.name
        for fd in back.body
        if getattr(fd, "name", None) != "主" and not returns_on_all_paths(fd.body)
    ]
    if missing:
        return Result("all_paths_return", False, "这些函数不是全路径返回：" + "、".join(missing))
    return Result("all_paths_return", True, "非入口函数全部全路径返回")


def verify(program, c_src: str) -> list[Result]:
    """对一份已生成的 C 源做五条检查（顺序固定，便于比对报告）。"""
    results: list[Result] = []
    back = None
    parse_error = ""
    try:
        back = parse_c(c_src)
    except HJError as exc:
        parse_error = str(exc)

    if back is None:
        results.append(Result("ast_roundtrip", False, parse_error))
    else:
        same = canonical(back) == canonical(program)
        results.append(
            Result(
                "ast_roundtrip",
                same,
                "AST 规范化后完全相等" if same else "AST 规范化后不一致",
            )
        )

    results.append(_check_map_coverage(c_src))
    results.append(_check_ascii(c_src))
    results.append(_check_zero_init(c_src))

    if back is None:
        results.append(Result("all_paths_return", False, parse_error))
    else:
        results.append(_check_returns(program, back))

    order = {name: i for i, name in enumerate(ORDER)}
    return sorted(results, key=lambda r: order[r.name])


def verify_program(program) -> tuple[str, list[Result]]:
    """从 AST 生成 C 再逐条检查；生成阶段就失败时，五条全部记失败。"""
    try:
        c_src = to_c(program)
    except HJError as exc:
        msg = str(exc)
        return "", [Result(name, False, f"生成阶段失败：{msg}") for name in ORDER]
    return c_src, verify(program, c_src)
