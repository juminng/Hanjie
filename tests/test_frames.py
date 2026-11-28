"""P2a 栈帧：变量落帧槽后，递归不再串值，断/续 有了确定的跳转目标。

这一组钉住 spec/frames.md 的四条不变量：
1. 递归中每层有独立帧，局部变量互不覆盖；
2. 深度 1000 的递归仍正确；
3. 帧越界时明确报错，不静默回绕；
4. 兄弟调用之间状态隔离。
"""

import unittest

import support  # noqa: F401  （把 src/ 放进 sys.path）

from hj import api
from hj.errors import HJVMError

LOCAL_DEPTH = """定义 探(甲):
    乙 = 甲 * 2
    若 甲 大 0:
        探(甲 - 1)
    返 乙

定义 主():
    印(探(%d))
"""


class TestFrames(unittest.TestCase):
    def test_recursion_keeps_locals(self):
        # 每层 乙 = 甲*2；若帧被复用，内层会覆盖外层，结果不会是 6
        self.assertEqual(api.run_text(LOCAL_DEPTH % 3), "6\n")

    def test_recursion_depth_1000(self):
        self.assertEqual(api.run_text(LOCAL_DEPTH % 1000), "2000\n")

    def test_sibling_calls_are_isolated(self):
        src = (
            "定义 双(甲):\n"
            "    乙 = 甲 * 2\n"
            "    返 乙\n"
            "\n"
            "定义 主():\n"
            "    甲 = 双(3)\n"
            "    乙 = 双(5)\n"
            "    印(甲)\n"
            "    印(乙)\n"
        )
        self.assertEqual(api.run_text(src), "6\n10\n")

    def test_same_name_in_two_functions(self):
        src = (
            "定义 甲函数():\n"
            "    值 = 7\n"
            "    返 值\n"
            "\n"
            "定义 乙函数():\n"
            "    值 = 9\n"
            "    返 值\n"
            "\n"
            "定义 主():\n"
            "    印(甲函数())\n"
            "    印(乙函数())\n"
        )
        self.assertEqual(api.run_text(src), "7\n9\n")

    def test_frame_overflow_is_reported(self):
        # 单槽帧 × 20000 层 = 80 KiB > 64 KiB，必须报越界而不是回绕
        with self.assertRaises(HJVMError) as ctx:
            api.run_text(LOCAL_DEPTH % 20000)
        self.assertIn("越界", str(ctx.exception))


if __name__ == "__main__":
    unittest.main()
