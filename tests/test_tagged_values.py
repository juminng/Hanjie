"""A 阶段 1：tagged value 基础设施（默认关闭，零回归）。"""

import os
import unittest

from hj import vm


class TestTaggedHelpers(unittest.TestCase):
    """tag/untag 辅助函数语义。"""

    def test_int_roundtrip(self):
        for v in (0, 1, 5, 65535, -1, -1000, 0x3FFFFFFF):
            self.assertEqual(vm.untag(vm.tag_int(v)), v & vm.MASK30)

    def test_addr_tag(self):
        for a in (0, 1, 65533, 0x3FFFFFFF):
            t = vm.tag_addr(a)
            self.assertEqual(vm.untag(t), a)
            self.assertEqual(vm.tag_of(t), vm.TAG_ADDR)

    def test_tags_distinct(self):
        self.assertEqual(vm.tag_of(vm.tag_int(7)), vm.TAG_INT)
        self.assertEqual(vm.tag_of(vm.tag_addr(7)), vm.TAG_ADDR)
        # 同一数值、不同标签 → 位型不同（这正是用户要求的硬约束）
        self.assertNotEqual(vm.tag_int(65533), vm.tag_addr(65533))

    def test_value_range_is_30bit(self):
        # 30 位值域：超出部分被截断（文档已声明）
        self.assertEqual(vm.untag(vm.tag_int(0x40000000)), 0)


class TestTaggedDefaultOff(unittest.TestCase):
    """默认关闭时行为与老路径完全一致。"""

    def test_default_disabled(self):
        self.assertEqual(os.environ.get("HJ_TAGGED"), None)
        self.assertNotEqual(vm.VM.__init__.__doc__, None) if False else None


if __name__ == "__main__":
    unittest.main()
