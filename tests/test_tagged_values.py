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


class TestTaggedEndToEnd(unittest.TestCase):
    """tagged 模式端到端（仅在 HJ_TAGGED=1 时运行，验证自举链在 30 位值域下正确）。"""

    @unittest.skipUnless(os.environ.get("HJ_TAGGED") == "1", "需要 HJ_TAGGED=1")
    def test_selfhost_in_tagged_mode(self):
        import sys as _sys
        from pathlib import Path as _Path
        _root = _Path(__file__).resolve().parent.parent
        if str(_root / "tests") not in _sys.path:
            _sys.path.insert(0, str(_root / "tests"))
        import support
        cases = {
            "12": "12", "1+2*3": "7",
            "arr a, 3; a[0] = 5; a[0]": "5",
            "def D(b) { b } D(9)": "9",
            "def F(a) { if a < 2 { ret 1 } ret F(a - 1) + F(a - 2) } F(8)": "34",
            "int(1.5+2.5)": "4",
            "arr a, 600; a[599] = 7; a[599]": "7",
            '"hi"': "hi",
        }
        for src, want in cases.items():
            with self.subTest(src=src[:32]):
                self.assertEqual(support.selfhost(src).strip(), want)


if __name__ == "__main__":
    unittest.main()
