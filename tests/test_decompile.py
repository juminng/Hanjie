"""P3 反编译验收：按白皮书 5.2 的可证伪条件写。

1. 往返转译后 AST 一致 → `canonical(源码 AST) == canonical(反编译 AST)`（10 个用例）；
2. 函数数量与源码相符 → 逐个用例比对函数个数与名字；
3. 栈帧剥离后无残留 压/弹 → 反编译过程中只要出现无法配对的 压/弹 就报错（另加构造用例）；
4. 无 `.sym` 时退化为 `函数_N` 且结构与带符号版一致 → 结构比较（忽略标识符）。
"""

import unittest

import support  # noqa: F401

from hj import ast_nodes as A
from hj import api
from hj.assembler import assemble
from hj.ast_nodes import canonical
from hj.codegen_hj import to_hj
from hj.decompiler import decompile
from hj.errors import HJError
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


def source_ast(name: str):
    program = api.parse_source(support.case(name).read_text(encoding="utf-8"))
    analyze(program)
    return program


def compiled(name: str):
    return api.compile_file(support.case(name))[0]


def walk(node):
    yield node
    for attr in ("body", "then", "orelse"):
        value = getattr(node, attr, None)
        if isinstance(value, list):
            for child in value:
                yield from walk(child)
    for attr in ("value", "arg", "cond", "expr", "left", "right", "operand"):
        value = getattr(node, attr, None)
        if isinstance(value, A.Node):
            yield from walk(value)


def shape(node):
    """结构指纹：忽略函数名、变量名，只比形状与常量。"""
    if isinstance(node, A.Program):
        return ("program", tuple(shape(x) for x in node.body))
    if isinstance(node, A.FuncDef):
        return ("def", len(node.params), tuple(shape(s) for s in node.body))
    if isinstance(node, A.Assign):
        return ("assign", shape(node.value))
    if isinstance(node, A.Print):
        return ("print", shape(node.arg))
    if isinstance(node, A.Return):
        return ("return", shape(node.value))
    if isinstance(node, A.If):
        return (
            "if",
            shape(node.cond),
            tuple(shape(s) for s in node.then),
            tuple(shape(s) for s in (node.orelse or [])),
        )
    if isinstance(node, A.While):
        return ("while", shape(node.cond), tuple(shape(s) for s in node.body))
    if isinstance(node, A.Break):
        return ("break",)
    if isinstance(node, A.Continue):
        return ("continue",)
    if isinstance(node, A.ExprStmt):
        return ("expr", shape(node.expr))
    if isinstance(node, A.Call):
        return ("call", len(node.args), tuple(shape(a) for a in node.args))
    if isinstance(node, A.BinOp):
        return ("bin", node.op, shape(node.left), shape(node.right))
    if isinstance(node, A.UnaryOp):
        return ("unary", node.op, shape(node.operand))
    if isinstance(node, A.Compare):
        return ("cmp", node.op, shape(node.left), shape(node.right))
    if isinstance(node, A.Literal):
        return ("lit", node.value)
    if isinstance(node, A.Name):
        return ("name",)
    raise AssertionError(f"未覆盖的节点：{type(node).__name__}")


class TestAstRoundtrip(unittest.TestCase):
    def test_decompiled_ast_equals_source(self):
        for name in CASES:
            with self.subTest(case=name):
                program = decompile(compiled(name))
                self.assertEqual(canonical(program), canonical(source_ast(name)))

    def test_decompiled_source_recompiles_and_runs(self):
        for name in CASES:
            with self.subTest(case=name):
                src = to_hj(decompile(compiled(name)))
                image, _ = api.compile_text(src)
                self.assertEqual(api.run_assembly(image), support.expected(name.replace(".hj", ".expected")))

    def test_function_count_matches(self):
        for name in CASES:
            with self.subTest(case=name):
                source = source_ast(name)
                back = decompile(compiled(name))
                self.assertEqual(len(back.body), len(source.body))
                self.assertEqual(
                    [f.name for f in back.body], [f.name for f in source.body]
                )


class TestStructure(unittest.TestCase):
    def test_if_else_keeps_branch(self):
        program = decompile(compiled("d_ifelse.hj"))
        fn = next(f for f in program.body if f.name == "判")
        outer = fn.body[0]
        self.assertIsInstance(outer, A.If)
        self.assertTrue(outer.orelse, "else 分支被丢了")

    def test_while_is_reconstructed(self):
        program = decompile(compiled("b_while.hj"))
        self.assertTrue(any(isinstance(s, A.While) for s in program.body[0].body))

    def test_break_and_continue_survive(self):
        h = decompile(compiled("h_break.hj"))
        i = decompile(compiled("i_continue.hj"))
        self.assertTrue(any(isinstance(n, A.Break) for n in walk(h)))
        self.assertTrue(any(isinstance(n, A.Continue) for n in walk(i)))

    def test_nested_loop_break_targets_inner(self):
        program = decompile(compiled("j_nested_break.hj"))
        self.assertEqual(to_hj(program).count("断"), 1)


class TestWithoutSymbols(unittest.TestCase):
    def test_names_degrade_but_shape_matches(self):
        for name in CASES:
            with self.subTest(case=name):
                image = compiled(name)
                image.labels = {}
                image.vars = {}
                image.entry = None
                bare = decompile(image)
                self.assertTrue(all(f.name.startswith("函数_") for f in bare.body))
                self.assertEqual(shape(bare), shape(source_ast(name)))


class TestOrphanPushPop(unittest.TestCase):
    def test_stray_push_is_rejected(self):
        image = assemble(
            ".入口 主\n"
            "主:\n"
            "    压 无极\n"
            "    移 无极, 太极\n"
            "    压 午\n"
            "    停\n"
        )
        with self.assertRaises(HJError) as ctx:
            decompile(image)
        self.assertIn("压/弹", str(ctx.exception))

    def test_missing_epilogue_is_rejected(self):
        image = assemble(
            ".入口 主\n"
            "主:\n"
            "    压 无极\n"
            "    移 无极, 太极\n"
            "    停\n"
        )
        with self.assertRaises(HJError):
            decompile(image)


class TestCompiledOutputShape(unittest.TestCase):
    def test_no_assembly_mnemonics_leak_into_source(self):
        src = to_hj(decompile(compiled("g_factorial.hj")))
        for mnem in ("压", "弹", "压址", "跳", "比", "移", "载"):
            self.assertNotIn(mnem, src)

    def test_entry_ends_without_return(self):
        program = decompile(compiled("a_square.hj"))
        entry = next(f for f in program.body if f.name == "主")
        self.assertFalse(any(isinstance(s, A.Return) for s in entry.body))


if __name__ == "__main__":
    unittest.main()
