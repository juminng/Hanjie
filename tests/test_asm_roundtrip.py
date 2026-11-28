"""P0 验收：.hvm → .hjm → .hvm → .hjm 逐字节一致。"""

import unittest

import support

from hj.assembler import assemble, decode_all
from hj.errors import HJError

BASIC = """
; 基础算术 + 前向/后向分支 + 字符串池
.入口 主
主:
    载 甲, #5
    载 乙, #700
    加 丙, 甲, 乙
    比 丙, 乙
    大 达标
    载 丙, #0
达标:
    跳 结束
    载 丙, #99
结束:
    印 丙
    印串 "完成"
    停
"""

MEMORY = """
.入口 主
主:
    载 甲, #1
    载 乙, #100
    存 [甲+8], 乙
    取 丙, [甲+8]
    加 丙, 丙, 甲
    印 丙
    停
"""

STACK = """
.入口 主
主:
    载 甲, #7
    压 甲
    载 甲, #0
    弹 乙
    印 乙
    停
"""


class TestAssembleRoundtrip(unittest.TestCase):
    def test_basic_roundtrip(self):
        first, second = support.roundtrip(BASIC)
        self.assertEqual(first.words, second.words)
        self.assertEqual(first.pool, second.pool)
        self.assertEqual(first.labels, second.labels)

    def test_memory_roundtrip(self):
        first, second = support.roundtrip(MEMORY)
        self.assertEqual(first.words, second.words)

    def test_stack_roundtrip(self):
        first, second = support.roundtrip(STACK)
        self.assertEqual(first.words, second.words)

    def test_pool_dedup(self):
        text = "主:\n    印串 \"甲\"\n    印串 \"甲\"\n    停\n"
        image = assemble(text)
        self.assertEqual(image.pool, ["甲"])

    def test_wide_relaxation(self):
        # 600 条空指令把后面的标签推到 512 之外，跳转必须放宽
        lines = [".入口 主", "主:"] + ["    空"] * 600
        lines += ["    跳 尾", "尾:", "    印 甲", "    停"]
        image = assemble("\n".join(lines) + "\n")
        wide = [ins for ins in decode_all(image.words) if ins.wide]
        self.assertEqual(len(wide), 1)
        self.assertEqual(wide[0].mnem, "跳")
        self.assertGreater(wide[0].imm, 511)

        second = assemble(support.disassemble(image))
        self.assertEqual(image.words, second.words)

    def test_undefined_label(self):
        with self.assertRaises(HJError):
            assemble("主:\n    跳 不存在\n")

    def test_duplicate_label(self):
        with self.assertRaises(HJError):
            assemble("主:\n    停\n主:\n    停\n")

    def test_unknown_mnemonic(self):
        with self.assertRaises(HJError):
            assemble("主:\n    飞行 甲\n")

    def test_pool_limit(self):
        body = "\n".join(f'    印串 "串{i}"' for i in range(513))
        with self.assertRaises(HJError):
            assemble(f"主:\n{body}\n    停\n")


if __name__ == "__main__":
    unittest.main()
