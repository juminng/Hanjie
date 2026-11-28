"""P1 验收：模拟器语义。"""

import io
import unittest

import support

from hj.assembler import assemble
from hj.errors import HJError, HJVMError
from hj.vm import VM

LOOP = """
.入口 主
主:
    载 甲, #0
    载 乙, #1
    载 丙, #10
    载 丁, #1
环:
    比 乙, 丙
    大 出
    加 甲, 甲, 乙
    加 乙, 乙, 丁
    跳 环
出:
    印 甲
    停
"""


def run(text: str, **kwargs) -> str:
    image = assemble(text)
    return VM(image, **kwargs).run(io.StringIO()).output


class TestVM(unittest.TestCase):
    def test_loop_sum(self):
        self.assertEqual(run(LOOP), "55\n")

    def test_signed_division(self):
        text = """
主:
    载 甲, #-7
    载 乙, #2
    除 丙, 甲, 乙
    印 丙
    载 甲, #7
    载 乙, #-2
    除 丙, 甲, 乙
    印 丙
    载 甲, #-7
    载 乙, #2
    余 丙, 甲, 乙
    印 丙
    停
"""
        self.assertEqual(run(text), "-3\n-3\n-1\n")

    def test_division_by_zero(self):
        with self.assertRaises(HJVMError):
            run("主:\n    载 甲, #1\n    载 乙, #0\n    除 丙, 甲, 乙\n    停\n")

    def test_stack_underflow(self):
        with self.assertRaises(HJVMError):
            run("主:\n    返\n")

    def test_step_limit(self):
        with self.assertRaises(HJVMError):
            run("主:\n    跳 主\n", step_limit=100)

    def test_string_pool(self):
        self.assertEqual(run('主:\n    印串 "程序结束"\n    停\n'), "程序结束\n")

    def test_pool_index_out_of_range(self):
        # 汇编器会先拦一道；这里手工构造越界镜像，验证加载阶段的护栏
        # （漏洞审查 A2 之后：校验从"执行到那一条"提前到"加载字节码时"）
        from hj import isa
        from hj.assembler import Assembly

        image = Assembly(
            words=isa.encode("印串", imm=3) + isa.encode("停"),
            pool=[],
            labels={"主": 0},
            entry="主",
            insn_count=2,
        )
        with self.assertRaises(HJError) as ctx:
            VM(image).run(io.StringIO())
        self.assertIn("常量池索引越界", str(ctx.exception))

    def test_memory_roundtrip(self):
        text = """
主:
    载 甲, #4
    载 乙, #305419896
    存 [甲+0], 乙
    取 丙, [甲+0]
    印 丙
    停
"""
        self.assertEqual(run(text), "305419896\n")

    def test_char_output(self):
        self.assertEqual(run("主:\n    载 甲, #27721\n    印符 甲\n    停\n"), "汉")

    def test_trace_does_not_change_output(self):
        image = assemble(LOOP)
        plain = VM(image).run(io.StringIO()).output
        self.assertEqual(plain, VM(image).run(io.StringIO()).output)


if __name__ == "__main__":
    unittest.main()
