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


class TestBareMode(unittest.TestCase):
    """裸模式（A 阶段 1）：处理 32 位满载数据（指令字）时关闭 tagged。"""

    def test_bare_flag_disables_tagged(self):
        from hj import api, isa
        # 裸模式下 载 立即数不加标签：手工程序 印 输出原值
        prog = []
        for enc in (isa.encode("载", rd=0, imm=0x2A), isa.encode("印", rs1=0), isa.encode("停")):
            prog.extend(enc)
        img = api.Assembly(words=prog, pool=[], labels={}, entry=None)
        self.assertEqual(api.run_assembly(img, bare=True).strip(), "42")

    def test_bare_off_still_prints_correctly(self):
        from hj import api, isa
        prog = []
        for enc in (isa.encode("载", rd=0, imm=42), isa.encode("印", rs1=0), isa.encode("停")):
            prog.extend(enc)
        img = api.Assembly(words=prog, pool=[], labels={}, entry=None)
        self.assertEqual(api.run_assembly(img).strip(), "42")


if __name__ == "__main__":
    unittest.main()
