"""边界行为：P1 明确不支持的东西必须报错，而不是静默走样。"""

import unittest

import support

from hj import api
from hj.assembler import assemble
from hj.errors import HJError, HJVMError


def compile_src(src: str):
    return api.compile_text(src)


class TestBoundaries(unittest.TestCase):
    def test_break_outside_loop_rejected(self):
        with self.assertRaises(HJError) as ctx:
            compile_src("定义 主():\n    断\n")
        self.assertIn("循环", str(ctx.exception))

    def test_continue_outside_loop_rejected(self):
        with self.assertRaises(HJError) as ctx:
            compile_src("定义 主():\n    续\n")
        self.assertIn("循环", str(ctx.exception))

    def test_entry_missing(self):
        with self.assertRaises(HJError) as ctx:
            compile_src("定义 甲():\n    返 1\n")
        self.assertIn("主", str(ctx.exception))

    def test_return_inside_entry(self):
        with self.assertRaises(HJError) as ctx:
            compile_src("定义 主():\n    返 1\n")
        self.assertIn("返", str(ctx.exception))

    def test_too_many_params(self):
        bad = (
            "定义 多(甲, 乙, 丙, 丁, 戊):\n    返 甲\n"
            "定义 主():\n    停\n"
        )
        with self.assertRaises(HJError):
            compile_src(bad)

    def test_undefined_variable(self):
        with self.assertRaises(HJError) as ctx:
            compile_src("定义 主():\n    印(缺)\n")
        self.assertIn("缺", str(ctx.exception))

    def test_undefined_function(self):
        with self.assertRaises(HJError):
            compile_src("定义 主():\n    无此函数(1)\n")

    def test_wrong_arity(self):
        src = "定义 双(甲):\n    返 甲\n定义 主():\n    双(1, 2)\n"
        with self.assertRaises(HJError):
            compile_src(src)

    def test_string_in_arithmetic(self):
        with self.assertRaises(HJError):
            compile_src('定义 主():\n    印("a" + 1)\n')

    def test_condition_must_be_comparison(self):
        with self.assertRaises(HJError):
            compile_src("定义 主():\n    当 1:\n        印(1)\n")

    def test_tab_indent_rejected(self):
        with self.assertRaises(HJError):
            compile_src("定义 主():\n\t印(1)\n")

    def test_deep_expression_runs_out_of_temps(self):
        # 右嵌套 1 + (1 + (1 + ...)) 每层都要占住左侧临时寄存器；
        # 临时池 r4–r21 共 18 个，超过必须报错，而不是让寄存器被静默覆盖
        expr = "1"
        for _ in range(19):
            expr = f"1 + ({expr})"
        src = f"定义 主():\n    甲 = {expr}\n    印(甲)\n"
        with self.assertRaises(HJError):
            compile_src(src)

    def test_moderate_nesting_still_works(self):
        expr = "1"
        for _ in range(3):
            expr = f"1 + ({expr})"
        self.assertEqual(api.run_text(f"定义 主():\n    印({expr})\n"), "4\n")

    def test_recursion_with_local_variables(self):
        """P1.1 起调用点保存调用方变量，带局部变量的递归可工作。"""
        src = (
            "定义 累(甲):\n"
            "    乙 = 甲\n"
            "    若 甲 大 1:\n"
            "        累(甲 - 1)\n"
            "        返 乙 + 1\n"
            "    返 乙\n"
            "定义 主():\n"
            "    印(累(3))\n"
        )
        self.assertEqual(api.run_text(src), "4\n")

    def test_recursion_without_locals_works(self):
        """参数即全部状态的递归在 P1 是正确的（左侧操作数会先落到临时寄存器）。"""
        self.assertEqual(support.run_case("g_factorial.hj"), "120\n")


class TestCrossFunctionVariables(unittest.TestCase):
    """跨函数调用后，调用方的变量必须保持。"""

    def test_variable_survives_call_with_arg(self):
        src = """
定义 增一(甲):
    返 甲 + 1

定义 主():
    x = 10
    增一(5)
    印(x)
"""
        self.assertEqual(api.run_text(src).strip(), "10")

    def test_variable_survives_no_arg_call(self):
        src = """
定义 计算():
    返 42

定义 主():
    y = 100
    计算()
    印(y)
"""
        self.assertEqual(api.run_text(src).strip(), "100")

    def test_multiple_variables_survive(self):
        src = """
定义 双(甲):
    返 甲 * 2

定义 主():
    a = 1
    b = 2
    c = 3
    d = 4
    双(0)
    印(a)
    印(b)
    印(c)
    印(d)
"""
        out = api.run_text(src).splitlines()
        self.assertEqual(out, ["1", "2", "3", "4"])


class TestMemoryBounds(unittest.TestCase):
    """内存访问必须做越界检查，不能回绕。"""

    def test_load_out_of_bounds(self):
        asm = """
.入口 主
主:
    载 甲, #65534
    取 乙, [甲+0]
    印 乙
"""
        image = assemble(asm)
        with self.assertRaises(HJVMError) as ctx:
            api.run_assembly(image)
        self.assertIn("越界", str(ctx.exception))

    def test_store_out_of_bounds(self):
        asm = """
.入口 主
主:
    载 甲, #65535
    载 乙, #42
    存 [甲+0], 乙
"""
        image = assemble(asm)
        with self.assertRaises(HJVMError) as ctx:
            api.run_assembly(image)
        self.assertIn("越界", str(ctx.exception))

    def test_negative_address(self):
        asm = """
.入口 主
主:
    载 甲, #-1
    取 乙, [甲+0]
"""
        image = assemble(asm)
        with self.assertRaises(HJVMError):
            api.run_assembly(image)


class TestReturnAddressValidation(unittest.TestCase):
    """返 必须跳到指令边界上。"""

    def test_return_to_invalid_address(self):
        asm = """
.入口 主
主:
    载 甲, #99999
    压 甲
    返
"""
        image = assemble(asm)
        with self.assertRaises(HJVMError) as ctx:
            api.run_assembly(image)
        self.assertIn("目标地址无效", str(ctx.exception))


class TestImmediateRange(unittest.TestCase):
    """超 32 位的立即数必须在解析阶段就报错。"""

    def test_positive_overflow(self):
        asm = """
主:
    载 甲, #4294967296
"""
        with self.assertRaises(HJError) as ctx:
            assemble(asm)
        self.assertIn("超出 32 位范围", str(ctx.exception))

    def test_negative_overflow(self):
        asm = """
主:
    载 甲, #-2147483649
"""
        with self.assertRaises(HJError) as ctx:
            assemble(asm)
        self.assertIn("超出 32 位范围", str(ctx.exception))

    def test_mem_offset_overflow(self):
        asm = """
主:
    载 甲, #0
    存 [甲+4294967296], 甲
"""
        with self.assertRaises(HJError) as ctx:
            assemble(asm)
        self.assertIn("超出 32 位范围", str(ctx.exception))

    def test_max_uint32_ok(self):
        asm = """
主:
    载 甲, #4294967295
"""
        image = assemble(asm)
        self.assertGreater(len(image.words), 0)


class TestWordBoundary(unittest.TestCase):
    """K1：汉字按最长串成词，词形运算符必须分隔。"""

    def test_operator_char_can_start_a_name(self):
        # 加 是登记过的运算符，但 加一 整串不是登记词 → 名字
        src = (
            "定义 加一(甲):\n"
            "    返 甲 + 1\n"
            "\n"
            "定义 主():\n"
            "    印(加一(4))\n"
        )
        self.assertEqual(api.run_text(src), "5\n")

    def test_chinese_operator_requires_separation(self):
        # 1加2 → INT 1 + 名字「加2」，不是加法；报错要给出可执行的提示
        with self.assertRaises(HJError) as ctx:
            compile_src("定义 主():\n    印(1加2)\n")
        self.assertIn("两侧加空格", str(ctx.exception))
        # 负5 同理：负 是运算符，但 负5 是名字
        with self.assertRaises(HJError):
            compile_src("定义 主():\n    印(负5)\n")
        # 带分隔就合法
        self.assertEqual(api.run_text("定义 主():\n    印(1 加 2)\n"), "3\n")
        self.assertEqual(api.run_text("定义 主():\n    印(-5)\n"), "-5\n")


if __name__ == "__main__":
    unittest.main()
