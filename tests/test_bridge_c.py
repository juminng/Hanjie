"""P2b-C：汉界 → C → 汉界 的往返与生成物结构校验。

**本机没有 C 编译器**，所以"运行输出一致"这一关在 C 侧没有覆盖——测试只钉住：
1. AST 往返相等（canonical）；
2. 生成物在注释与字符串之外是纯 ASCII（"ASCII 名"这条决定的可证伪形式）；
3. 映射表覆盖所有出现的标识符；
4. 局部变量零初始化（对齐 HVM 的零初始化内存）；
5. 子集外构造被拒绝。
"""

import re
import unittest

import support  # noqa: F401

from hj import api
from hj.ast_nodes import canonical
from hj.codegen_c import to_c
from hj.errors import HJError
from hj.parser_c import parse_c, read_map, tokenize
from hj.sema import analyze

CASES = [
    "a_square.hj",
    "b_while.hj",
    "c_string.hj",
    "d_ifelse.hj",
    "e_calls.hj",
    "f_divide.hj",
    "g_factorial.hj",
    "h_break.hj",
    "i_continue.hj",
    "j_nested_break.hj",
]

KEYWORDS = {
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
    "malloc",
    "free",
    "putchar",
    "getchar",
    "static",
    "char",
    "hj_read",
    "hj_concat",
    "hj_byte",
}


def hj_ast(name: str):
    program = api.parse_source(support.case(name).read_text(encoding="utf-8"))
    analyze(program)
    return program


def strip_comments_and_strings(src: str) -> str:
    src = re.sub(r"/\*.*?\*/", "", src, flags=re.S)
    src = re.sub(r"//[^\n]*", "", src)
    src = re.sub(r'"(?:\\.|[^"\\])*"', '""', src)
    return src


def strip_helpers(src: str) -> str:
    """去掉 static 辅助函数块（与 parser_c 的 skip_static 同口径）。"""
    out = []
    i = 0
    n = len(src)
    while True:
        j = src.find("static", i)
        if j < 0:
            out.append(src[i:])
            return "".join(out)
        out.append(src[i:j])
        k = src.find("{", j)
        if k < 0:
            return "".join(out)
        depth = 0
        m = k
        while m < n:
            if src[m] == "{":
                depth += 1
            elif src[m] == "}":
                depth -= 1
                if depth == 0:
                    m += 1
                    break
            m += 1
        i = m


class TestRoundtripC(unittest.TestCase):
    def test_every_case_roundtrips(self):
        for name in CASES:
            with self.subTest(case=name):
                ast1 = hj_ast(name)
                c_src = to_c(ast1)
                ast2 = parse_c(c_src)
                self.assertEqual(canonical(ast2), canonical(ast1))

    def test_identifiers_are_ascii_outside_comments_and_strings(self):
        for name in CASES:
            with self.subTest(case=name):
                body = strip_comments_and_strings(to_c(hj_ast(name)))
                bad = [ch for ch in body if ord(ch) > 127]
                self.assertEqual(bad, [], "标识符区出现非 ASCII 字符")

    def test_map_covers_every_identifier(self):
        for name in CASES:
            with self.subTest(case=name):
                c_src = strip_helpers(to_c(hj_ast(name)))
                names = read_map(c_src)
                for tok in tokenize(c_src):
                    if tok.kind != "ident" or tok.value in KEYWORDS:
                        continue
                    self.assertIn(tok.value, names, f"映射表缺少 {tok.value}")

    def test_entry_compiles_to_main_with_prototypes(self):
        c_src = to_c(hj_ast("a_square.hj"))
        self.assertIn("int main(void)", c_src)
        self.assertIn("int32_t f1(int32_t p1_1);", c_src)
        # 非入口函数一定先有原型，再有定义
        self.assertLess(
            c_src.index("int32_t f1(int32_t p1_1);"),
            c_src.index("int32_t f1(int32_t p1_1)\n{"),
        )

    def test_locals_are_zero_initialized(self):
        # HVM 的内存是零初始化的；C 的未初始化变量是垃圾值，必须显式对齐
        c_src = to_c(hj_ast("a_square.hj"))
        self.assertRegex(c_src, r"int32_t v\d+_\d+ = 0")


class TestBitwiseBridge(unittest.TestCase):
    """v1.47：位运算走通 汉界 → C → 汉界 与 汉界 → HVM 两条链。"""

    SRC = """定义 主():
    甲 = 12 & 10
    乙 = 12 | 10
    丙 = 12 ⊕ 10
    丁 = ~12
    戊 = 1 << 4
    己 = -12 >> 1
    庚 = (5 & 3) | (1 << 2)
    印(甲)
    印(乙)
    印(丙)
    印(丁)
    印(戊)
    印(己)
    印(庚)
"""

    def test_execute(self):
        out = api.run_text(self.SRC).strip().split()
        self.assertEqual(out, ["8", "14", "6", "-13", "16", "-6", "5"])

    def test_roundtrip_via_c(self):
        program = api.parse_source(self.SRC)
        analyze(program)
        c_src = to_c(program)
        self.assertIn("(12&10)", c_src.replace(" ", ""))
        back = parse_c(c_src)
        self.assertEqual(canonical(back), canonical(program))

    def test_precedence_matches_c(self):
        # C 优先级：<< 高于 &，& 高于 ^，^ 高于 |；生成的 C 必须带括号，parse 回来等价
        program = api.parse_source(self.SRC)
        analyze(program)
        back = parse_c(to_c(program))
        self.assertEqual(canonical(back), canonical(program))


class TestRejectionsC(unittest.TestCase):
    def test_bare_return_rejected(self):
        program = api.parse_source(
            "定义 方(甲):\n    返\n\n定义 主():\n    印(方(1))\n"
        )
        analyze(program)
        with self.assertRaises(HJError) as ctx:
            to_c(program)
        self.assertIn("不带值的「返」", str(ctx.exception))

    def test_missing_return_on_some_path_rejected(self):
        program = api.parse_source(
            "定义 方(甲):\n    若 甲 大 0:\n        返 1\n\n定义 主():\n    印(方(1))\n"
        )
        analyze(program)
        with self.assertRaises(HJError) as ctx:
            to_c(program)
        self.assertIn("所有路径", str(ctx.exception))

    def test_parser_requires_map_block(self):
        with self.assertRaises(HJError) as ctx:
            parse_c("int main(void) { return 0; }")
        self.assertIn("hj-map", str(ctx.exception))

    def test_parser_rejects_unknown_identifier(self):
        src = "/* hj-map\nmain 主\n*/\nint main(void) { x = 1; return 0; }\n"
        with self.assertRaises(HJError) as ctx:
            parse_c(src)
        self.assertIn("映射表缺少", str(ctx.exception))

    def test_parser_rejects_unknown_printf_format(self):
        src = '/* hj-map\nmain 主\n*/\nint main(void) { printf("%f\\n", 1); return 0; }\n'
        with self.assertRaises(HJError) as ctx:
            parse_c(src)
        self.assertIn("printf", str(ctx.exception))


class TestDivisionInC(unittest.TestCase):
    def test_division_is_native(self):
        # C 的 / 与 HVM 同为向零截断，不需要辅助函数
        c_src = to_c(hj_ast("f_divide.hj"))
        self.assertNotIn("_hj_div", c_src)
        self.assertIn("/", c_src)


if __name__ == "__main__":
    unittest.main()
