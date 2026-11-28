"""P1 验收：汉界源码 → 执行 的端到端用例（黄金文件对比）。"""

import unittest

import support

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


class TestEndToEnd(unittest.TestCase):
    def test_cases_match_expected(self):
        for name in CASES:
            with self.subTest(case=name):
                actual = support.run_case(name)
                want = support.expected(name.replace(".hj", ".expected"))
                self.assertEqual(actual, want, f"{name} 输出与期望不一致")

    def test_square_compiles_to_expected_shape(self):
        image, asm = support.api.compile_file(support.case("a_square.hj"))
        self.assertEqual(image.entry, "主")
        self.assertIn("平方:", asm)
        self.assertIn("主:", asm)
        # 白皮书 5.1 用例 A：调用点必须出现 压址/跳/回标
        self.assertIn("压址", asm)
        self.assertIn("跳 平方", asm)
        self.assertEqual(image.pool, [])

    def test_string_case_pool(self):
        image, _ = support.api.compile_file(support.case("c_string.hj"))
        self.assertEqual(image.pool, ["程序结束"])

    def test_bytes_are_32bit_words(self):
        image, _ = support.api.compile_file(support.case("a_square.hj"))
        self.assertEqual(len(image.to_bytes()) % 4, 0)


if __name__ == "__main__":
    unittest.main()
