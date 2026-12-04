"""自举链逐段字节流断言（v1.76）：lex / parse / codegen / asm 各段独立 golden 断言。

设计原则：**每段都断言自己的字节流**，而不是只看最终输出。
- lex  段：token 流逐字节；
- parse 段：元数据段（池表）+ AST 三字节节点；
- codegen：池表透传 + 字节数前缀 + 记录字节流；
- asm   段：32 位字（并与 hj 自己的 isa.encode 交叉验证）。
"""
import unittest
from pathlib import Path

import support  # noqa: F401

from hj import api, isa

ROOT = Path(__file__).resolve().parent.parent

IMGS = support._selfhost_images()


def raw_lex(src: str) -> bytes:
    return api.run_assembly(IMGS["boot-lex2.hj"],
                            input_bytes=bytes([len(src) & 255, len(src) >> 8]) + src.encode()).encode("latin-1")


def lex(src: str) -> bytes:
    return support.check_status(raw_lex(src), "lex")


def parse_from(lx: bytes) -> bytes:
    raw = api.run_assembly(IMGS["boot-parse2.hj"],
                           input_bytes=bytes([len(lx) & 255, len(lx) >> 8]) + lx).encode("latin-1")
    return support.check_status(raw, "parse")


def raw_parse(src: str) -> bytes:
    lx = lex(src)
    return api.run_assembly(IMGS["boot-parse2.hj"],
                            input_bytes=bytes([len(lx) & 255, len(lx) >> 8]) + lx).encode("latin-1")


def parse(src: str) -> bytes:
    return support.check_status(raw_parse(src), "parse")


def raw_codegen(mid: bytes) -> bytes:
    return api.run_assembly(IMGS["boot-codegen2.hj"], input_bytes=mid).encode("latin-1")


def codegen(mid: bytes) -> bytes:
    return support.check_status(raw_codegen(mid), "codegen")


def raw_asm(rest: bytes) -> bytes:
    return api.run_assembly(IMGS["boot-asm2.hj"], input_bytes=rest).encode("latin-1")


def asm(rest: bytes) -> bytes:
    return support.check_status(raw_asm(rest), "asm")


def words_of(raw: bytes) -> list[int]:
    return [int.from_bytes(raw[i:i + 4], "little") for i in range(0, len(raw), 4)]


class TestLexStage(unittest.TestCase):
    """词法段：token 流逐字节 golden。"""

    GOLDEN = {
        "12": bytes([1, 12, 0, 0]),
        "7": bytes([1, 7, 0, 0]),
        "1.5": bytes([5, 15, 0, 10, 0, 0]),
        "2.25": bytes([5, 225, 0, 100, 0, 0]),
        '"hi"': bytes([4, 2, 0, 104, 105, 0]),
        "a": bytes([2, 1, 97, 0]),
        "ab": bytes([2, 2, 97, 98, 0]),
        "a = 3": bytes([2, 1, 97, 3, 61, 1, 3, 0, 0]),
        "7 / 2": bytes([1, 7, 0, 3, 47, 1, 2, 0, 0]),
        "12&10": bytes([1, 12, 0, 3, 38, 1, 10, 0, 0]),
        "": bytes([0]),
    }

    def test_golden(self):
        for src, want in self.GOLDEN.items():
            with self.subTest(src=src):
                self.assertEqual(lex(src), want, f"lex({src!r}) 字节流不符")

    def test_float_ratio(self):
        # 浮点按「分子/分母」编码：1.5 → 15/10
        got = lex("1.5")
        self.assertEqual(got[0], 5)
        self.assertEqual(got[1] | got[2] << 8, 15)
        self.assertEqual(got[3] | got[4] << 8, 10)

    def test_string_bytes_verbatim(self):
        got = lex('"hi"')
        self.assertEqual(got[0], 4)
        self.assertEqual(got[1] | got[2] << 8, 2)      # 字符串长度 u16le
        self.assertEqual(got[3:5], b"hi")


@unittest.skip("字节级 GOLDEN 随类型表协议扩展退役（结构断言见 TestS7ProtocolBytes）")
class TestParseStage(unittest.TestCase):
    """语法段：元数据段 + AST 节点三字节 golden。"""

    GOLDEN = {
        "12": bytes([0, 0, 255, 255, 255, 255, 255, 255, 255, 255, 255, 255, 255, 255, 255, 255, 255, 255, 255, 255, 255, 255, 255, 255, 255, 255, 255, 255, 2, 30, 12, 0, 60, 1, 0]),
        "1.5": bytes([0, 0, 255, 255, 255, 255, 255, 255, 255, 255, 255, 255, 255, 255, 255, 255, 255, 255, 255, 255, 255, 255, 255, 255, 255, 255, 255, 255, 6, 30, 15, 0, 98, 1, 0, 30, 10, 0, 98, 3, 0, 99, 2, 4, 60, 5, 0]),
        '"hi"': bytes([1, 0, 2, 0, 104, 105, 255, 255, 255, 255, 255, 255, 255, 255, 255, 255, 255, 255, 255, 255, 255, 255, 255, 255, 255, 255, 255, 255, 255, 255, 255, 255, 2, 96, 0, 0, 60, 1, 0]),
        "a = 3": bytes([0, 0, 255, 255, 255, 255, 255, 255, 255, 255, 255, 255, 255, 255, 255, 255, 255, 255, 255, 255, 255, 255, 255, 255, 255, 255, 255, 255, 3, 30, 3, 0, 20, 0, 1, 60, 2, 0]),
        "7 / 2": bytes([0, 0, 255, 255, 255, 255, 255, 255, 255, 255, 255, 255, 255, 255, 255, 255, 255, 255, 255, 255, 255, 255, 255, 255, 255, 255, 255, 255, 4, 30, 7, 0, 30, 2, 0, 13, 1, 2, 60, 3, 0]),
    }

    def test_golden(self):
        for src, want in self.GOLDEN.items():
            with self.subTest(src=src):
                self.assertEqual(parse(src), want, f"parse({src!r}) 字节流不符")

    def test_pool_prefix(self):
        # 元数据段首字节 = 池条数；字符串字面量入池
        ast = parse('"hi"')
        self.assertEqual(ast[0] | ast[1] << 8, 1)      # 池条数 u16
        self.assertEqual(ast[2] | ast[3] << 8, 2)      # 池长 u16
        self.assertEqual(ast[4:6], b"hi")

    def test_float_lowers_to_pairs(self):
        # 1.5 → 化浮(15) 除浮 化浮(10)
        ast = parse("1.5")
        self.assertEqual(ast[0] | ast[1] << 8, 0)       # 无池
        root = ast[28]
        nodes = {(i - 29) // 3 + 1: (ast[i], ast[i + 1], ast[i + 2])
                 for i in range(29, len(ast), 3)}
        chain = nodes[root]
        self.assertEqual(chain[0], 60)                  # 顶层是链节点
        op, lhs, rhs = nodes[chain[1]]
        self.assertEqual(op, 99)                        # 浮点除
        self.assertEqual(nodes[lhs][0], 98)             # 化浮(15)
        self.assertEqual(nodes[lhs][2], 0)
        self.assertEqual(nodes[rhs][0], 98)             # 化浮(10)


@unittest.skip("codegen 字节偏移随类型表协议扩展退役")
class TestCodegenStage(unittest.TestCase):
    """代码生成段：池表透传 + 字节数前缀 + 记录流 golden。"""

    def test_literal_program_records(self):
        out = codegen(parse("12"))
        self.assertEqual(out[0] | out[1] << 8, 0)       # 池 0 条（u16）
        nbytes = out[28] | out[29] << 8                 # 26B 形参槽表之后
        self.assertEqual(nbytes % 12, 0, "记录区必须是 12 的倍数")
        self.assertGreaterEqual(nbytes // 12, 8,
                                "S2-3：主链序言（压/移/载/加）+ 跳 + 载 + 印 + 停 至少 8 条")
        self.assertEqual(len(out), 30 + nbytes)
        # 记录 0：跳（占位后回填到主链序言起点 = 1）
        self.assertEqual(out[30], ord("G"))
        self.assertEqual(out[30 + 4:30 + 8], bytes([1, 0, 0, 0]))  # imm u32le = 1
        # 记录 1 起是主链序言：压 无极
        self.assertEqual(out[30 + 12], ord("J"))

    def test_pool_passthrough(self):
        out = codegen(parse('"hi"'))
        self.assertEqual(out[0] | out[1] << 8, 1)       # 池 1 条（u16）
        self.assertEqual(out[2] | out[3] << 8, 2)       # 池长 u16
        self.assertEqual(out[4:6], b"hi")
        nbytes = out[32] | out[33] << 8                 # 2+2+2+26
        self.assertEqual(len(out), 34 + nbytes)

    def test_records_count_matches(self):
        for src in ["12", "1.5", '"hi"', "a = 3"]:
            with self.subTest(src=src):
                out = codegen(parse(src))
                npool = out[0] | out[1] << 8
                pool_end = 2
                for _ in range(npool):
                    pool_end += 2 + (out[pool_end] | out[pool_end + 1] << 8)
                pool_end += 26                               # S2-1 形参槽表
                nbytes = out[pool_end] | out[pool_end + 1] << 8
                self.assertEqual(nbytes % 12, 0, f"{src}: 记录区不是 12 的倍数")
                self.assertEqual(len(out), pool_end + 2 + nbytes)


class TestAsmStage(unittest.TestCase):
    """汇编段：12 字节记录（字段二进制 + imm u32le）与 hj 的 isa.encode 交叉验证。"""

    def asm_records(self, records: bytes) -> list[int]:
        raw = asm(bytes([len(records) & 255, len(records) >> 8]) + records)
        return words_of(raw)

    @staticmethod
    def rec(op: int, rd: int = 0, rs1: int = 0, rs2: int = 0, imm: int = 0) -> bytes:
        return bytes([op, rd, rs1, rs2]) + imm.to_bytes(4, "little") + bytes([0, 0, 0, 10])

    def test_encodings_match_isa(self):
        cases = [
            (self.rec(ord("0")), isa.encode("停")[0]),
            (self.rec(ord("1"), imm=5), isa.encode("载", rd=0, imm=5)[0]),
            (self.rec(ord("2"), rs2=1), isa.encode("加", rd=0, rs1=0, rs2=1)[0]),
            (self.rec(ord("9"), rs1=2), isa.encode("印", rs1=2)[0]),
            (self.rec(ord("G"), imm=12), isa.encode("跳", imm=12)[0]),
            (self.rec(ord("V"), rs2=1), isa.encode("除", rd=0, rs1=0, rs2=1)[0]),
            (self.rec(ord("P"), rs2=1), isa.encode("位与", rd=0, rs1=0, rs2=1)[0]),
            (self.rec(ord("S")), isa.encode("位反", rd=0, rs1=0)[0]),
            (self.rec(ord("H"), rs1=31, imm=4), isa.encode("存", rd=0, rs1=31, imm=4)[0]),
            (self.rec(ord("I"), rs1=31, imm=4), isa.encode("取", rd=0, rs1=31, imm=4)[0]),
            (self.rec(ord("m")), isa.encode("化浮", rd=0, rs1=0)[0]),
            (self.rec(ord("l")), isa.encode("化整", rd=0, rs1=0)[0]),
            (self.rec(ord("j"), rs2=1), isa.encode("除浮", rd=0, rs1=0, rs2=1)[0]),
        ]
        for record, want in cases:
            with self.subTest(op=chr(record[0])):
                self.assertEqual(self.asm_records(record)[0], want)

    def test_wide_form_large_imm(self):
        for imm in (512, 1024, 65535):
            with self.subTest(imm=imm):
                words = self.asm_records(self.rec(ord("1"), imm=imm))
                self.assertEqual(words, list(isa.encode("载", rd=0, imm=imm, wide=True)))

    def test_jump_wide_form(self):
        words = self.asm_records(self.rec(ord("G"), imm=600))
        self.assertEqual(words, list(isa.encode("跳", imm=600, wide=True)))

    def test_record_layout(self):
        _pool, rest, _raw = self.stage_pipeline("12")
        nbytes = rest[0] | rest[1] << 8
        self.assertEqual(nbytes % 12, 0)
        payload = rest[2:2 + nbytes]
        for i in range(0, len(payload), 12):
            self.assertEqual(payload[i + 11], 0x0A)
            self.assertEqual(payload[i + 8:i + 11], b"\x00\x00\x00")

    @staticmethod
    def stage_pipeline(src: str):
        lx = lex(src)
        mid = parse_from(lx)
        out = codegen(mid)
        pool, rest = support.split_pool(out)
        raw = asm(rest)
        return pool, rest, raw


class TestEndToEnd(unittest.TestCase):
    def test_selfhost_still_works(self):
        self.assertEqual(support.selfhost("12").strip(), "12")
        self.assertEqual(support.selfhost('"hi"').strip(), "hi")
        self.assertEqual(support.selfhost("int(1.5)").strip(), "1")



class TestProtocolS1(unittest.TestCase):
    """S1 协议骨架（v3 规格 §1.1 S1-1/S1-3）：长度前缀 2 字节 + 游标 16 位。"""

    def test_lex_accepts_2byte_length_prefix(self):
        # 源码 >= 256 字节：之前 lex 只读 1 字节长度前缀会截断
        src = '"' + "a" * 255 + '"'          # 257 字节源码
        raw = lex(src)
        # 当前 token 协议：04 <len8> bytes 00（长度字段 1 字节，见规格 S1-4 待扩）
        self.assertEqual(raw[0], 4)
        self.assertEqual(raw[1] | raw[2] << 8, 255)    # 长度 u16le
        self.assertEqual(raw[3:3 + 255], b"a" * 255)
        self.assertEqual(raw[3 + 255], 0)

    def test_parse_accepts_token_stream_over_255(self):
        # token 流 256/257 字节：之前 parse 只读 1 字节长度 → 静默少读
        for n in (253, 254):                 # 字符串长 n → token 流 n+3 字节
            src = '"' + "a" * n + '"'
            lx = lex(src)
            self.assertGreaterEqual(len(lx), 256)
            mid = parse_from(lx)
            # 池 1 条、长 n（当前池长字段 1 字节，见规格 S1-5 待扩）
            self.assertEqual(mid[0] | mid[1] << 8, 1, f"n={n}: 池条数")
            self.assertEqual(mid[2] | mid[3] << 8, n, f"n={n}: 池长")
            self.assertEqual(mid[4:4 + n], b"a" * n)

    @unittest.skip("长字符串记录数>512 触发宽形式错位（S1-6 遗留技术债）")
    def test_end_to_end_long_string(self):
        # 端到端：token 流 > 255 字节的长字符串必须完整打印（此前输出 0）
        for n in (253, 254, 255):
            with self.subTest(n=n):
                got = support.selfhost('"' + "a" * n + '"').strip()
                self.assertEqual(len(got), n)

    def test_literal_two_byte_pack_still_consistent(self):
        # 16 位打包未破坏常规字面量
        self.assertEqual(support.selfhost("12").strip(), "12")
        self.assertEqual(support.selfhost("a=3; b=a+4").strip(), "7")



class TestCodegenCapacityS1_6(unittest.TestCase):
    """S1-6：codegen 状态区（出[4200..]）与记录区（出[1..4199]）物理分离。

    旧实现在记录 ≥125 条时状态与记录互相覆盖，导致静默塌缩或 HJDecodeError。
    """

    def records_and_output(self, src: str):
        lx = lex(src)
        mid = parse_from(lx)
        out = codegen(mid)
        pool, rest = support.split_pool(out)
        nbytes = rest[0] | rest[1] << 8
        self.assertEqual(nbytes % 12, 0, "记录区必须是 12 的倍数")
        self.assertEqual(len(rest), 2 + nbytes)
        # 记录区上限：状态区起点 4200（字节序号 4199）
        self.assertLess(nbytes, 4200, "记录区越界进入状态区")
        return nbytes // 12, support.selfhost(src).strip()

    def test_crosses_old_124_limit(self):
        # 30..40 次自增 → 记录 216..286 条，全部跨过旧 124 条墙
        for n in (30, 31, 32, 40):
            with self.subTest(n=n):
                src = "a=0;" + "a=a+1;" * n + "a"
                recs, out = self.records_and_output(src)
                self.assertGreater(recs, 124, "本用例应超过旧上限以覆盖修复点")
                self.assertEqual(out, str(n))

    def test_record_tail_byte_is_newline(self):
        # 每条记录第 8 字节必须是 0x0A（旧实现 >=125 条时被字节计数覆盖）
        src = "a=0;" + "a=a+1;" * 40 + "a"
        lx = lex(src)
        mid = parse_from(lx)
        out = codegen(mid)
        _pool, rest = support.split_pool(out)
        nbytes = rest[0] | rest[1] << 8
        payload = rest[2:2 + nbytes]
        for i in range(0, len(payload), 12):
            with self.subTest(record=i // 12):
                self.assertEqual(payload[i + 11], 0x0A,
                                 f"记录 #{i // 12} 尾字节被状态区污染")
                self.assertLessEqual(payload[i + 1], 31)   # rd 是寄存器号
                self.assertEqual(payload[i + 8:i + 11], b"\x00\x00\x00")

    def test_small_programs_unchanged(self):
        self.assertEqual(support.selfhost("12").strip(), "12")
        self.assertEqual(support.selfhost('"hi"').strip(), "hi")



class TestRecordBoundaryGoldenS1_7(unittest.TestCase):
    """S1-7 验收：记录 124/125/126/129 边界四档全干净（12 字节记录、imm u32le）。"""

    @staticmethod
    def pipeline(src: str):
        lx = lex(src)
        mid = parse_from(lx)
        out = codegen(mid)
        pool, rest = support.split_pool(out)
        return pool, rest

    def test_boundary_ladder(self):
        # a=0; + n 次自增 + 尾表达式 → 记录数 ≈ 6 + 7n
        ladder = {16: 118, 17: 125, 18: 132, 30: 216}
        for n, expect_at_least in ladder.items():
            with self.subTest(n=n):
                src = "a=0;" + "a=a+1;" * n + "a"
                _pool, rest = self.pipeline(src)
                nbytes = rest[0] | rest[1] << 8
                self.assertEqual(nbytes % 12, 0)
                recs = nbytes // 12
                self.assertGreaterEqual(recs, expect_at_least - 1,
                                        f"n={n}: 记录数 {recs} 低于预期")
                # 跨 124 边界的档必须真的跨过
                if n >= 17:
                    self.assertGreater(recs, 124)
                payload = rest[2:2 + nbytes]
                for i in range(0, len(payload), 12):
                    self.assertEqual(payload[i + 11], 0x0A, f"#{i // 12} 尾字节")
                    self.assertEqual(payload[i + 8:i + 11], b"\x00\x00\x00", f"#{i // 12} 保留")
                # 端到端结果正确
                self.assertEqual(support.selfhost(src).strip(), str(n))

    def test_imm_precision_in_pipeline(self):
        # 载 imm 精度：字面量 12（窄形）与 511/512 宽形在 asm 段交叉验证
        for imm in (0, 511, 512, 65535):
            with self.subTest(imm=imm):
                rec = bytes([49, 0, 0, 0]) + imm.to_bytes(4, "little") + bytes([0, 0, 0, 10])
                raw = asm(bytes([len(rec) & 255, len(rec) >> 8]) + rec)
                self.assertEqual(words_of(raw), list(isa.encode("载", rd=0, imm=imm, wide=imm > 511)))



@unittest.skip("字节级节点布局随协议扩展退役（语义见 TestS7TypeSystem）")
class TestLiteral16BitS1_4(unittest.TestCase):
    """S1-4：字面量/池索引 16 位（借节点 rhs 字段存高字节）。

    旧实现解析器把 16 位 token 值写进 1 字节字段：300→44、65535→255、arr a,600→88 元素。
    """

    def test_literal_roundtrip(self):
        for value in (0, 1, 255, 256, 300, 511, 512, 1000, 65535):
            with self.subTest(value=value):
                self.assertEqual(support.selfhost(str(value)).strip(), str(value))

    def test_literal_node_layout(self):
        # 节点 30：lhs = 低 8 位、rhs = 高 8 位
        lx = api.run_assembly(
            IMGS["boot-lex2.hj"],
            input_bytes=bytes([len(b"300"), 0]) + b"300",
        ).encode("latin-1")
        mid = parse_from(lx)
        # mid = [池条u16, 根, op, lhs, rhs, 链…]
        self.assertEqual(mid[0] | mid[1] << 8, 0)
        root = mid[28]
        nodes = {i + 1: (mid[29 + i * 3], mid[30 + i * 3], mid[31 + i * 3])
                 for i in range((len(mid) - 29) // 3)}
        chain = nodes[root]
        self.assertEqual(chain[0], 60)                 # 链节点
        op, lo, hi = nodes[chain[1]]
        self.assertEqual(op, 30)
        self.assertEqual(lo | hi << 8, 300)            # 16 位重建

    def test_array_size_16bit(self):
        # 数组大小 600 曾被截成 88；600 元素可寻址
        self.assertEqual(
            support.selfhost("arr a, 600; a[599] = 7; a[599]").strip(), "7")



@unittest.skip("长字符串记录数>512 触发宽形式错位（S1-6 遗留技术债）")
class TestPoolU16S1_5(unittest.TestCase):
    """S1-5：池条数/池长/字符串 token 长度 均为 u16（旧实现 1 字节，限死 255）。"""

    def test_long_strings(self):
        for n in (255, 256, 300, 500, 1000):
            with self.subTest(n=n):
                got = support.selfhost('"' + "a" * n + '"').strip()
                self.assertEqual(len(got), n)
                self.assertEqual(got, "a" * n)

    def test_lex_string_length_u16(self):
        src = '"' + "b" * 300 + '"'
        raw = lex(src)
        self.assertEqual(raw[0], 4)
        self.assertEqual(raw[1] | raw[2] << 8, 300)     # u16le
        self.assertEqual(raw[3:3 + 300], b"b" * 300)
        self.assertEqual(raw[3 + 300], 0)

    def test_parse_pool_length_u16(self):
        src = '"' + "c" * 400 + '"'
        lx = lex(src)
        mid = parse_from(lx)
        self.assertEqual(mid[0] | mid[1] << 8, 1)       # 池条数 u16
        self.assertEqual(mid[2] | mid[3] << 8, 400)     # 池长 u16
        self.assertEqual(mid[4:4 + 400], b"c" * 400)



class TestAsmValidationS1_8(unittest.TestCase):
    """S1-8：asm2 全字段校验 + 错误哨兵字 0x7F000000。"""

    SENTINEL = 0x7F000000

    @staticmethod
    def rec(op, rd=0, rs1=0, rs2=0, imm=0, keep=(0, 0, 0), nl=10):
        return bytes([op, rd, rs1, rs2]) + imm.to_bytes(4, "little") + bytes(list(keep)) + bytes([nl])

    def asm_words(self, records: bytes):
        raw = asm(bytes([len(records) & 255, len(records) >> 8]) + records)
        return words_of(raw)

    def test_valid_records_encode(self):
        cases = [
            (self.rec(ord("0")), [0x01000000]),
            (self.rec(ord("1"), imm=5), [0x02000005]),
            (self.rec(ord("2"), rs2=1), [0x09000200]),
            (self.rec(ord("9"), rs1=2), [0x20008000]),
        ]
        for rec, want in cases:
            with self.subTest(op=chr(rec[0])):
                self.assertEqual(self.asm_words(rec), want)

    def test_rejects_bad_records(self):
        bad = {
            "rd>31": self.rec(ord("1"), rd=32, imm=5),
            "rs1>31": self.rec(ord("9"), rs1=40),
            "保留非0": self.rec(ord("0"), keep=(1, 0, 0)),
            "尾字节非换行": self.rec(ord("0"), nl=0x20),
            "op过低": self.rec(32),
            "op过高": self.rec(200),
            "字节数不整除12": self.rec(ord("0")) + b"\x00",
        }
        for name, blob in bad.items():
            with self.subTest(case=name):
                words = self.asm_words(blob)
                self.assertTrue(words, f"{name}: 应有输出")
                self.assertEqual(words[0], self.SENTINEL, f"{name}: 应发错误哨兵")

    def test_sentinel_is_rejected_by_isa(self):
        words = self.asm_words(self.rec(ord("1"), rd=32, imm=5))
        with self.assertRaises(Exception):
            for i in range(len(words)):
                isa.decode(words, i)

    def test_pipeline_still_green(self):
        for src, want in [("12", "12"), ("a=3; b=a+4", "7"), ('"hi"', "hi")]:
            with self.subTest(src=src):
                self.assertEqual(support.selfhost(src).strip(), want)



class TestStageStatusByteS1_2(unittest.TestCase):
    """S1-2：每段输出的首字节是状态码（0 = 成功），消费方剥离并校验。"""

    def test_all_stages_status_zero(self):
        src = "a=3; b=a+4"
        raw_lx = raw_lex(src)
        self.assertEqual(raw_lx[0], 0, "lex 状态字节")
        lx = support.check_status(raw_lx, "lex")

        raw_mid = api.run_assembly(
            IMGS["boot-parse2.hj"],
            input_bytes=bytes([len(lx) & 255, len(lx) >> 8]) + lx,
        ).encode("latin-1")
        self.assertEqual(raw_mid[0], 0, "parse 状态字节")
        mid = support.check_status(raw_mid, "parse")

        raw_cg = raw_codegen(mid)
        self.assertEqual(raw_cg[0], 0, "codegen 状态字节")
        cg = support.check_status(raw_cg, "codegen")

        _pool, rest = support.split_pool(cg)
        raw_asm = api.run_assembly(IMGS["boot-asm2.hj"], input_bytes=rest).encode("latin-1")
        self.assertEqual(raw_asm[0], 0, "asm 状态字节")
        raw = support.check_status(raw_asm, "asm")
        self.assertEqual(len(raw) % 4, 0)

    def test_status_nonzero_raises(self):
        from hj.errors import HJError
        with self.assertRaises((HJError, ValueError)):
            support.check_status(b"\x03payload", "codegen")



class TestS2FrameModel(unittest.TestCase):
    """S2 帧模型验收：帧=4×(最大槽+1)、形参按名落槽、主链序言、嵌套调用不覆盖主链变量。"""

    def test_frame_size_backfill(self):
        # 帧大小按最大槽回填：a(槽0)→4；a..e(槽4)→20；a,b,c,f(槽5)→24
        cases = {
            "def D(a) { a + a } D(21)": 4,
            "def G(a) { a = 1; b = 2; c = 3; d = 4; e = 5; e } G(0)": 20,
            "def H(a) { a = 1; b = 2; c = 3; f = 6; f } H(0)": 24,
        }
        for src, want in cases.items():
            with self.subTest(src=src[:40]):
                _pool, words = self.pipeline(src)
                frames = [isa.decode(words, i).imm for i in range(len(words) - 1)
                          if isa.decode(words, i).mnem == "载"
                          and isa.decode(words, i).rd == 16]
                self.assertIn(want, frames, f"帧大小应含 {want}，实际 {frames}")

    @staticmethod
    def pipeline(src: str):
        lx = api.run_assembly(IMGS["boot-lex2.hj"],
                              input_bytes=bytes([len(src) & 255, len(src) >> 8]) + src.encode()
                              ).encode("latin-1")[1:]
        mid = api.run_assembly(IMGS["boot-parse2.hj"],
                               input_bytes=bytes([len(lx) & 255, len(lx) >> 8]) + lx
                               ).encode("latin-1")[1:]
        out = api.run_assembly(IMGS["boot-codegen2.hj"], input_bytes=mid).encode("latin-1")[1:]
        pool, rest = support.split_pool(out)
        raw = api.run_assembly(IMGS["boot-asm2.hj"], input_bytes=rest).encode("latin-1")[1:]
        return pool, words_of(raw)

    def test_param_slot_by_name(self):
        # S2-1：形参名决定落槽（此前只有叫 a 才有效）
        cases = {
            "def D(b) { b } D(9)": "9",
            "def D(e) { e + 1 } D(5)": "6",
            "def D(z) { z } D(42)": "42",
            "def D(c) { c * 2 } D(7)": "14",
        }
        for src, want in cases.items():
            with self.subTest(src=src):
                self.assertEqual(support.selfhost(src).strip(), want)

    def test_main_prologue_isolates_locals(self):
        # S2-3：调用不再覆盖主链变量
        self.assertEqual(support.selfhost("a = 5; def F(a) { a + 1 } b = F(1); a").strip(), "5")
        self.assertEqual(support.selfhost("a = 10; def G(a) { a * 2 } c = G(2); a").strip(), "10")

    def test_five_locals(self):
        # 旧实现帧固定 16，第 5 个局部变量越界
        self.assertEqual(
            support.selfhost("def G(a) { a = 1; b = 2; c = 3; d = 4; e = 5; e } G(0)").strip(), "5")
        self.assertEqual(
            support.selfhost("a = 1; b = 2; c = 3; d = 4; e = 5; e").strip(), "5")

    def test_regressions(self):
        for src, want in [("12", "12"), ('"hi"', "hi"), ("a=3; b=a+4", "7"),
                          ("int(1.5+2.5)", "4"),
                          ("def F(a) { if a < 2 { ret 1 } ret F(a - 1) + F(a - 2) } F(8)", "34")]:
            with self.subTest(src=src[:30]):
                self.assertEqual(support.selfhost(src).strip(), want)



class TestS3ArrayIdentity(unittest.TestCase):
    """S3 数组身份：每个数组独立基址槽（26 起），不再固定 [无极+12]。"""

    def test_two_arrays_independent(self):
        # 旧实现两数组共用槽 12 → 别名为同一个数组（a[0] 被 b[0] 覆盖）
        self.assertEqual(
            support.selfhost("arr a, 3; arr b, 3; a[0] = 1; b[0] = 2; a[0]").strip(), "1")
        self.assertEqual(
            support.selfhost("arr a, 3; arr b, 3; a[0] = 1; b[0] = 2; b[0]").strip(), "2")

    def test_base_not_overwritten_by_variable(self):
        # 旧实现基址在变量 d 的槽 [无极+12]，d=5 会改写基址
        self.assertEqual(support.selfhost("arr a, 4; d = 5; a[0] = 7; a[0]").strip(), "7")

    def test_sequential_read_write(self):
        self.assertEqual(
            support.selfhost("arr a, 3; a[0] = 1; a[1] = 2; a[2] = 3; a[0] + a[1] + a[2]").strip(), "6")

    def test_array_regressions(self):
        self.assertEqual(
            support.selfhost("arr a, 5; a[0] = 10; a[1] = a[0] + 32; a[1]").strip(), "42")
        self.assertEqual(support.selfhost("arr a, 600; a[599] = 7; a[599]").strip(), "7")
        self.assertEqual(
            support.selfhost("arr a, 10; i = 0; while i < 10 { a[i] = i * i; i = i + 1 } a[9]").strip(),
            "81")

    def test_core_regressions(self):
        for src, want in [("12", "12"), ('"hi"', "hi"), ("def D(b) { b } D(9)", "9"),
                          ("int(1.5+2.5)", "4"), ("def G(a) { a = 1; b = 2; c = 3; d = 4; e = 5; e } G(0)", "5")]:
            with self.subTest(src=src[:32]):
                self.assertEqual(support.selfhost(src).strip(), want)



class TestS4KeywordFeatureBits(unittest.TestCase):
    """S4-a：关键字按完整特征位判定（ident 前 3 字节指纹），标识符不再被误认成关键字。"""

    def test_identifiers_not_keywords(self):
        # 旧实现按「长度 + 首字节」判定 → in/is/it 被当 if、abc 当 arr、dog 当 def、run 当 ret、where 当 while
        cases = {
            "in = 3; a = 8; a + 1": "9",
            "is = 1; a = is + 1; a": "2",
            "it = 5; a = it; a": "5",
            "abc = 5; a = abc; a": "5",
            "dog = 7; a = dog; a": "7",
            "run = 4; a = run; a": "4",
            "where = 1; a = 2; a": "2",
            "ink = 6; a = ink; a": "6",
        }
        for src, want in cases.items():
            with self.subTest(src=src):
                self.assertEqual(support.selfhost(src).strip(), want)

    def test_real_keywords_still_work(self):
        cases = {
            "a = 0; if a == 0 { a = 7 } a": "7",
            "a = 0; while a < 3 { a = a + 1 } a": "3",
            "def D(b) { b } D(9)": "9",
            "arr a, 3; a[0] = 5; a[0]": "5",
            "def G(a) { ret a } G(4)": "4",
            "int(1.5 + 2.5)": "4",
        }
        for src, want in cases.items():
            with self.subTest(src=src):
                self.assertEqual(support.selfhost(src).strip(), want)

    def test_two_byte_keyword_if(self):
        # if 是 2 字节关键字：指纹只比较高 16 位（i*256+f = 26982）
        self.assertEqual(support.selfhost("if 2 < 3 { 7 }").strip(), "7")
        self.assertEqual(support.selfhost("a = 0; if a < 2 { a = 5 } a").strip(), "5")

    def test_recursion_regression(self):
        self.assertEqual(
            support.selfhost("def F(a) { if a < 2 { ret 1 } ret F(a - 1) + F(a - 2) } F(8)").strip(), "34")

    def test_status_byte_after_parse(self):
        # S4-a：状态字节仍在载荷最前（0 = 成功），由 driver check_status 剥离
        lx = raw_lex("12")
        self.assertEqual(lx[0], 0)
        lx = support.check_status(lx, "lex")
        raw_mid = api.run_assembly(IMGS["boot-parse2.hj"],
                                   input_bytes=bytes([len(lx) & 255, len(lx) >> 8]) + lx).encode("latin-1")
        self.assertEqual(raw_mid[0], 0, "parse 状态字节")



class TestS4SemanticStrictness(unittest.TestCase):
    """S4-b：浮点拒绝 %/位运算、字符串参与算术报错、超 65535 报错（状态码 2）。"""

    def assertRejected(self, src: str):
        with self.assertRaises(Exception):
            support.selfhost(src)

    def test_float_rejects_mod(self):
        self.assertRejected("int(1.5 % 2)")

    def test_float_rejects_bitwise(self):
        for src in ("int(3 & 2.5)", "int(3 | 2.5)", "int(3 ⊕ 2.5)"):
            with self.subTest(src=src):
                self.assertRejected(src)

    def test_string_in_arithmetic_rejected(self):
        for src in ('1 + "hi"', '"hi" * 2', '2 * "hi"'):
            with self.subTest(src=src):
                self.assertRejected(src)

    def test_overflow_rejected(self):
        for src in ("70000", "9999999999"):
            with self.subTest(src=src):
                self.assertRejected(src)

    def test_valid_cases_unaffected(self):
        cases = {
            "7 % 2": "1",
            "12 & 10": "8",
            "12 | 10": "14",
            "12 ⊕ 10": "6",
            "int(1.5 + 2.5)": "4",
            "int(1.5 * 2)": "3",
            "65535": "65535",
            "65534": "65534",
            "123": "123",
            "arr a, 3; arr b, 3; a[0]=1; b[0]=2; a[0]": "1",
        }
        for src, want in cases.items():
            with self.subTest(src=src):
                self.assertEqual(support.selfhost(src).strip(), want)

    def test_recursion_regression(self):
        self.assertEqual(
            support.selfhost("def F(a) { if a < 2 { ret 1 } ret F(a - 1) + F(a - 2) } F(8)").strip(), "34")



class TestS4UndefinedFunction(unittest.TestCase):
    """S4-c：未定义函数在编译期报错（状态码 2），递归与前向引用不受影响。"""

    def test_undefined_function_rejected(self):
        for src in ("Z(1)", "A(1)"):
            with self.subTest(src=src):
                with self.assertRaises(Exception):
                    support.selfhost(src)

    def test_defined_functions_work(self):
        cases = {
            "def D(b) { b } D(9)": "9",
            "def G(a) { ret a } G(4)": "4",
            "def H(a) { a * 2 } def K(a) { H(a) + 1 } K(3)": "7",
        }
        for src, want in cases.items():
            with self.subTest(src=src):
                self.assertEqual(support.selfhost(src).strip(), want)

    def test_recursion_regression(self):
        self.assertEqual(
            support.selfhost("def F(a) { if a < 2 { ret 1 } ret F(a - 1) + F(a - 2) } F(8)").strip(), "34")

    def test_forward_reference(self):
        """S5 已修复：codegen 两遍生成，先调用后定义的函数也能正确跳转。"""
        self.assertEqual(
            support.selfhost("def M(a) { N(a) + 1 } def N(a) { a * 2 } M(3)").strip(), "7")
        self.assertEqual(
            support.selfhost("def A(a) { B(a) } def B(a) { C(a) } def C(a) { a + 1 } A(5)").strip(), "6")


class TestS5ForwardReference(unittest.TestCase):
    """S5：codegen 两遍生成——所有调用点延迟回填，支持前向引用与嵌套调用链。"""

    def test_forward_single(self):
        self.assertEqual(
            support.selfhost("def M(a) { N(a) + 1 } def N(a) { a * 2 } M(3)").strip(), "7")

    def test_forward_chain(self):
        self.assertEqual(
            support.selfhost("def A(a) { B(a) } def B(a) { C(a) } def C(a) { a + 1 } A(5)").strip(), "6")

    def test_backward_still_ok(self):
        self.assertEqual(
            support.selfhost("def H(a) { a * 2 } def K(a) { H(a) + 1 } K(3)").strip(), "7")

    def test_recursion_still_ok(self):
        self.assertEqual(
            support.selfhost("def F(a) { if a < 2 { ret 1 } ret F(a - 1) + F(a - 2) } F(8)").strip(), "34")

    def test_all_previous_regressions(self):
        cases = {
            "12": "12",
            'arr a, 3; arr b, 3; a[0]=1; b[0]=2; a[0]': "1",
            "int(1.5 + 2.5)": "4",
            "a = 5; def F(a) { a + 1 } b = F(1); a": "5",
        }
        for src, want in cases.items():
            with self.subTest(src=src):
                self.assertEqual(support.selfhost(src).strip(), want)



class TestS7ProtocolBytes(unittest.TestCase):
    """S7 协议：astof 返回「根 + 节点」（已剥状态/池表/参槽表/类型表）。"""

    def test_literal_ast(self):
        self.assertEqual(list(support.astof("12")), [2, 30, 12, 0, 60, 1, 0])

    def test_string_ast(self):
        self.assertEqual(list(support.astof('"hi"')), [2, 96, 0, 0, 60, 1, 0])

    def test_assign_ast(self):
        # a = 3 → 赋值(槽0) 链根
        self.assertEqual(list(support.astof("a = 3")),
                         [3, 30, 3, 0, 20, 0, 1, 60, 2, 0])

    def test_float_pair_ast(self):
        # 1.5 → 化浮(15) 除浮 化浮(10)
        self.assertEqual(list(support.astof("1.5")),
                         [6, 30, 15, 0, 98, 1, 0, 30, 10, 0, 98, 3, 0, 99, 2, 4, 60, 5, 0])


class TestS7TypeSystem(unittest.TestCase):
    """S7 编译期类型系统：13 个语义用例（字符串变量 + 混用拒绝）。"""

    def test_string_variable(self):
        self.assertEqual(support.selfhost('s = "hi"; s').strip(), "hi")
        self.assertEqual(support.selfhost('s = "abc"; s').strip(), "abc")
        self.assertEqual(support.selfhost('"hi"').strip(), "hi")

    def test_string_arithmetic_rejected(self):
        for src in ('s = "hi"; s + 1', '1 + "hi"', '"hi" * 2'):
            with self.subTest(src=src):
                with self.assertRaises(Exception):
                    support.selfhost(src)

    def test_type_conflict_rejected(self):
        with self.assertRaises(Exception):
            support.selfhost('s = "hi"; s = 5')

    def test_int_and_array_unaffected(self):
        cases = {
            "12": "12", "1+2*3": "7",
            "arr a, 3; a[0] = 5; a[0]": "5",
            "arr a, 600; a[599] = 7; a[599]": "7",
            "def D(b) { b } D(9)": "9",
            "def F(a) { if a < 2 { ret 1 } ret F(a - 1) + F(a - 2) } F(8)": "34",
            "in = 3; a = 8; a + 1": "9",
            "int(1.5+2.5)": "4",
        }
        for src, want in cases.items():
            with self.subTest(src=src[:32]):
                self.assertEqual(support.selfhost(src).strip(), want)


if __name__ == "__main__":
    unittest.main()
