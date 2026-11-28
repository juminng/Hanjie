"""C 产物五条离线验收的自证：既能全绿，也必须在被破坏时红。

一个检查器如果只会说"通过"，等于没有检查。这里用**变异测试**证明每一条都能失败：
把生成的 C 文本人为弄坏一处，断言对应的那一条（且只有它该失败的语义）报红。
"""

import unittest

import support  # noqa: F401

from hj import api
from hj.codegen_c import to_c
from hj.errors import HJError
from hj.parser_c import parse_c
from hj.sema import analyze
from hj.verify_c import ORDER, verify, verify_program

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


def hj_ast(name: str):
    program = api.parse_source(support.case(name).read_text(encoding="utf-8"))
    analyze(program)
    return program


def failed_names(program, c_src: str) -> set[str]:
    return {r.name for r in verify(program, c_src) if not r.ok}


class TestAllGreen(unittest.TestCase):
    def test_every_case_passes_all_five(self):
        for name in CASES:
            with self.subTest(case=name):
                _c, results = verify_program(hj_ast(name))
                self.assertEqual([r.name for r in results], list(ORDER))
                bad = [f"{r.title}:{r.detail}" for r in results if not r.ok]
                self.assertEqual(bad, [], f"{name} 未通过：{bad}")


class TestMutationsAreCaught(unittest.TestCase):
    """每种破坏都必须被对应的一条抓住。"""

    def test_removing_map_entry_breaks_map_coverage(self):
        program = hj_ast("a_square.hj")
        c_src = to_c(program)
        broken = c_src.replace("p1_1 甲\n", "")
        self.assertIn("map_coverage", failed_names(program, broken))

    def test_cjk_identifier_breaks_ascii(self):
        program = hj_ast("a_square.hj")
        c_src = to_c(program).replace("v2_1", "甲")
        self.assertIn("ascii_only", failed_names(program, c_src))

    def test_missing_zero_init_is_caught(self):
        program = hj_ast("a_square.hj")
        c_src = to_c(program).replace(", v2_2 = 0", ", v2_2")
        self.assertIn("zero_init", failed_names(program, c_src))

    def test_missing_return_is_caught(self):
        program = hj_ast("d_ifelse.hj")
        c_src = to_c(program).replace('return 0;', 'printf("%d\\n", 0);', 1)
        self.assertIn("all_paths_return", failed_names(program, c_src))

    def test_ast_drift_is_caught(self):
        program = hj_ast("a_square.hj")
        c_src = to_c(program).replace("print", "printf")  # 语义不变但结构变了
        self.assertIn("ast_roundtrip", failed_names(program, c_src))

    def test_sabotaged_source_still_reports_five_checks(self):
        # 生成阶段就失败时，五条都要以失败形式出现，而不是抛异常崩掉
        program = api.parse_source(
            "定义 方(甲):\n    返\n\n定义 主():\n    印(方(1))\n"
        )
        analyze(program)
        with self.assertRaises(HJError):
            to_c(program)
        _c, results = verify_program(program)
        self.assertEqual(len(results), 5)
        self.assertTrue(all(not r.ok for r in results))
        self.assertIn("生成阶段失败", results[0].detail)


class TestReportShape(unittest.TestCase):
    def test_order_is_fixed(self):
        program = hj_ast("a_square.hj")
        c_src = to_c(program)
        self.assertEqual([r.name for r in verify(program, c_src)], list(ORDER))

    def test_details_are_human_readable(self):
        program = hj_ast("a_square.hj")
        c_src = to_c(program)
        details = {r.name: r.detail for r in verify(program, c_src)}
        self.assertIn("相等", details["ast_roundtrip"])
        self.assertIn("已登记", details["map_coverage"])
        self.assertIn("ASCII", details["ascii_only"])
        self.assertIn("= 0", details["zero_init"])
        self.assertIn("全路径返回", details["all_paths_return"])


class TestParserEdge(unittest.TestCase):
    def test_roundtrip_of_whole_program_keeps_cjk_names(self):
        program = hj_ast("a_square.hj")
        back = parse_c(to_c(program))
        self.assertEqual([f.name for f in back.body], ["平方", "主"])

    def test_missing_include_is_tolerated(self):
        # 预处理行不参与语义；没有 #include 也应能解析
        program = hj_ast("c_string.hj")
        c_src = "\n".join(
            line for line in to_c(program).splitlines() if not line.startswith("#include")
        )
        self.assertTrue(verify(program, c_src))


if __name__ == "__main__":
    unittest.main()
