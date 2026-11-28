"""P2b Python 桥接：汉界 → Python → 汉界 的往返与输出一致性。

判定标准（spec/py-c-subset.md §5）：
- canonical(AST₁) == canonical(AST₂)，行列号不参与比较；
- 生成的 Python 运行输出与 HVM 执行结果逐字节相同；
- 子集外的构造必须报"子集外"并带行号，不静默翻译。
"""

import io
import unittest
from contextlib import redirect_stdout

import support  # noqa: F401  （把 src/ 放进 sys.path）

from hj import api
from hj.ast_nodes import canonical
from hj.codegen_py import to_python
from hj.errors import HJError
from hj.parser_py import parse_py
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


def hj_ast(name: str):
    program = api.parse_source(support.case(name).read_text(encoding="utf-8"))
    analyze(program)
    return program


def run_py(source: str) -> str:
    buf = io.StringIO()
    with redirect_stdout(buf):
        exec(compile(source, "<gen>", "exec"), {"__name__": "__main__"})
    return buf.getvalue()


class TestRoundtrip(unittest.TestCase):
    def test_every_case_roundtrips(self):
        for name in CASES:
            with self.subTest(case=name):
                ast1 = hj_ast(name)
                py = to_python(ast1)
                ast2 = parse_py(py)
                self.assertEqual(canonical(ast2), canonical(ast1))

    def test_generated_python_matches_expected_output(self):
        for name in CASES:
            with self.subTest(case=name):
                py = to_python(hj_ast(name))
                want = support.expected(name.replace(".hj", ".expected"))
                self.assertEqual(run_py(py), want)

    def test_entry_marker_is_dropped(self):
        py = to_python(hj_ast("a_square.hj"))
        self.assertTrue(py.rstrip().endswith("主()"))
        back = parse_py(py)
        from hj import ast_nodes as A

        self.assertEqual([f.name for f in back.body], ["平方", "主"])
        self.assertFalse(any(isinstance(n, A.ExprStmt) for n in back.body))

    def test_cjk_identifiers_survive(self):
        py = to_python(hj_ast("a_square.hj"))
        self.assertIn("def 平方(甲):", py)
        self.assertEqual(parse_py(py).body[0].params, ["甲"])


class TestDivisionSemantics(unittest.TestCase):
    def test_helper_emitted_only_when_needed(self):
        self.assertNotIn("_hj_div", to_python(hj_ast("a_square.hj")))
        self.assertIn("_hj_div", to_python(hj_ast("f_divide.hj")))

    def test_truncation_matches_hvm(self):
        # -7 / 2：HVM 与生成的 Python 都必须是 -3（Python 的 // 会给 -4）
        src = "定义 主():\n    印(-7 / 2)\n    印(-7 % 2)\n"
        program = api.parse_source(src)
        analyze(program)
        py = to_python(program)
        self.assertEqual(run_py(py), api.run_text(src))
        self.assertEqual(run_py(py), "-3\n-1\n")


class TestSubsetRejections(unittest.TestCase):
    def reject(self, src: str, needle: str = "子集外"):
        with self.assertRaises(HJError) as ctx:
            parse_py(src)
        self.assertIn(needle, str(ctx.exception))

    def test_float_literal_now_allowed(self):
        # v1.59：浮点字面量已接入 Python 桥接
        program = parse_py("def 主():\n    甲 = 1.5\n")
        from hj.ast_nodes import canonical as _canon
        from hj.codegen_py import to_python as _to_py
        self.assertEqual(_canon(parse_py(_to_py(program))), _canon(program))

    def test_bool_literal(self):
        self.reject("def 主():\n    甲 = True\n", "布尔")

    def test_list_literal(self):
        self.reject("def 主():\n    甲 = [1, 2]\n", "表达式")

    def test_import(self):
        self.reject("import os\n", "模块顶层")

    def test_truthy_condition(self):
        self.reject("def 主():\n    while 1:\n        break\n", "比较表达式")

    def test_chained_compare(self):
        self.reject("def 主():\n    if 1 < 甲 < 3:\n        return\n", "链式")

    def test_augmented_assign(self):
        self.reject("def 主():\n    甲 += 1\n", "增强赋值")

    def test_print_two_args(self):
        self.reject("def 主():\n    print(1, 2)\n", "1 个位置参数")

    def test_default_parameter(self):
        self.reject("def f(甲=1):\n    return 甲\n", "默认参数")

    def test_string_in_assignment_now_allowed(self):
        # v1.51：字符串可以作为变量值（池索引语义），语义检查放行
        program = parse_py('def 主():\n    甲 = "s"\n')
        analyze(program)  # 不再拒绝


class TestReservedNames(unittest.TestCase):
    def test_print_as_function_name_rejected(self):
        program = api.parse_source("定义 print():\n    返 1\n定义 主():\n    停\n")
        with self.assertRaises(HJError) as ctx:
            to_python(program)
        self.assertIn("冲突", str(ctx.exception))

    def test_helper_prefix_rejected(self):
        program = api.parse_source("定义 _hj_x():\n    返 1\n定义 主():\n    停\n")
        with self.assertRaises(HJError):
            to_python(program)


if __name__ == "__main__":
    unittest.main()
