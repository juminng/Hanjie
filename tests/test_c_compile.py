"""C 产物的真实编译与运行（原 `verify_all.ps1` 第 4 层，下沉为测试）。

这一层与 `test_verify_c.py` 的离线五条互补：
- 五条证明"结构对了"（AST 往返、映射、ASCII、零初始化、全路径返回）；
- 这里证明"真的能编译、跑出来一样"，并且用**故意写坏的 C** 证明编译这一步不是摆设。

没有编译器时整类跳过，但跳过原因会明确打印——不伪装成通过。
"""

import unittest

import support  # noqa: F401

from hj import api
from hj.codegen_c import to_c
from hj.errors import HJError
from hj.sema import analyze
from hj.toolchain import compile_and_run, find_cc, is_tcc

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


class TestCCompileAndRun(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.cc = find_cc()
        if cls.cc is None:
            raise unittest.SkipTest(
                "本机没有 C 编译器（HJ_CC / PATH / %LOCALAPPDATA%\\hj-toolchain 都没找到），"
                "跳过编译运行；离线五条仍由 test_verify_c.py 覆盖"
            )

    def test_every_case_compiles_and_matches_expected(self):
        for name in CASES:
            with self.subTest(case=name):
                c_src = to_c(hj_ast(name))
                out = compile_and_run(c_src, cc=self.cc)
                want = support.expected(name.replace(".hj", ".expected"))
                self.assertEqual(out, want)

    def test_c_output_matches_hvm_output(self):
        # 不只与 .expected 比：C 与 HVM 两条独立后端的输出必须一致
        for name in CASES:
            with self.subTest(case=name):
                program = hj_ast(name)
                hvm = api.run_text(
                    support.case(name).read_text(encoding="utf-8")
                )
                c_out = compile_and_run(to_c(program), cc=self.cc)
                self.assertEqual(c_out, hvm)

    def test_division_truncates_toward_zero_in_c(self):
        # -7 / 2：C 与 HVM 都是 -3；若哪天生成器改用 floor 语义，这条会红
        out = compile_and_run(to_c(hj_ast("f_divide.hj")), cc=self.cc)
        self.assertEqual(out.splitlines()[0], "-3")

    def test_broken_c_fails_to_compile(self):
        # 证明"编译"这一步真的在编译，而不是空转
        broken = to_c(hj_ast("a_square.hj")).replace(
            "return (p1_1 * p1_1);", "return (p1_1 * p1_1)"
        )
        self.assertNotEqual(broken, to_c(hj_ast("a_square.hj")), "替换没生效，测试失效")
        with self.assertRaises(HJError) as ctx:
            compile_and_run(broken, cc=self.cc)
        self.assertIn("编译失败", str(ctx.exception))

    def test_compiler_is_usable(self):
        out = compile_and_run(
            "#include <stdio.h>\n"
            "int main(void){ printf(\"%d\\n\", 7 * 6); return 0; }\n",
            cc=self.cc,
        )
        self.assertEqual(out, "42\n")


class TestCompilerDiscovery(unittest.TestCase):
    def test_found_compiler_is_a_real_file(self):
        cc = find_cc()
        if cc is None:
            self.skipTest("本机没有 C 编译器")
        self.assertTrue(cc.exists())
        self.assertTrue(cc.is_file())

    def test_tcc_detection_matches_name(self):
        cc = find_cc()
        if cc is None:
            self.skipTest("本机没有 C 编译器")
        self.assertEqual(is_tcc(cc), cc.stem.lower().startswith("tcc"))


if __name__ == "__main__":
    unittest.main()
