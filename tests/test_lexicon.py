"""词典层：唯一化裁决、补丁语义、指纹校验、词法表来源。

这一组测试钉住 spec/lexicon.md 的四条硬条款：
1. 同形多码靠槽位唯一化，同槽多义必须硬报歧义；
2. 补丁只能 + / ~ / -，覆盖必须写理由，身份字段不可改；
3. 补丁必须打在目标 base 指纹上；
4. 词法表真的来自词典（退役一个运算符，词法立刻不认它）。
"""

import shutil
import tempfile
import unittest
from pathlib import Path

import support  # noqa: F401  （把 src/ 放进 sys.path）

from hj import isa, lexicon
from hj.errors import HJAmbiguous, HJError, HJLexiconError, HJNoSense
from hj.lexer import tokenize

ROOT = Path(__file__).resolve().parent.parent
BASE = ROOT / "data" / "lexicon" / "base.hjlex"
RAW = BASE.read_bytes()


def fp() -> str:
    import hashlib

    return "sha256:" + hashlib.sha256(RAW).hexdigest()


def header(target: str | None = None, status: str | None = None) -> str:
    body = (
        '"op":"header","target":"%s","author":"测试","date":"2026-10-20",'
        '"note":"临时补丁"' % (target or fp())
    )
    if status:
        body += ',"status":"%s"' % status
    return "{" + body + "}"


class LexiconCase(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="hjlex-"))
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.base = self.tmp / "base.hjlex"
        self.base.write_bytes(RAW)
        self.pdir = self.tmp / "patches"
        self.pdir.mkdir()

    def patch(self, name: str, *lines: str) -> None:
        (self.pdir / name).write_text("\n".join([header(), *lines]) + "\n", encoding="utf-8")

    def load(self) -> lexicon.Lexicon:
        return lexicon.load(self.base, self.pdir)


class TestBase(LexiconCase):
    def test_base_has_four_classes(self):
        lex = self.load()
        self.assertTrue(lex.fingerprint.startswith("sha256:"))
        for cls in ("I", "N", "Q", "S"):
            self.assertTrue(lex.by_class(cls), f"{cls} 类没有词条")

    def test_instruction_class_matches_isa(self):
        lex = lexicon.load(BASE, patch_dir=None)
        got = {e.form: e.code for e in lex.by_class("I")}
        # 裸开/裸关 是 VM 内部指令（供汇编器/系统程序用），不要求汉字字表条目；
        # 这里只校验「词典里已有的指令字」与 ISA 编码一致。
        want = {m: f"0x{code:02X}" for m, (code, _form) in isa.OPS.items() if m in got}
        self.assertEqual(got, want)

    def test_same_form_two_codespaces(self):
        lex = lexicon.load(BASE, patch_dir=None)
        self.assertEqual(lex.resolve("大", "src.op").id, "Q.大")
        self.assertEqual(lex.resolve("大", "asm.op").id, "I.大")
        self.assertEqual(lex.resolve("大", "src.op").code, ">")
        self.assertEqual(lex.resolve("大", "asm.op").code, "0x13")

    def test_statement_table_is_complete(self):
        lex = lexicon.load(BASE, patch_dir=None)
        table = lex.table("src.stmt")
        self.assertEqual(
            set(table), {"定义", "返", "若", "否", "当", "印", "断", "续", "数组"}
        )
        # v1.47 起源运算符含位运算 6 个：& | ^ ~ << >>
        self.assertEqual(len(lex.table("src.op")), 18)  # v2.37：^ 归幂改 reserved 退出解析表


class TestUniqueness(LexiconCase):
    def test_no_sense(self):
        lex = self.load()
        with self.assertRaises(HJNoSense) as ctx:
            lex.resolve("𠀀", "src.op")
        self.assertIn("没有可用", str(ctx.exception))

    def test_ambiguous_lists_candidates_and_sources(self):
        self.patch(
            "002-重复.hjlexp",
            '{"op":"+","entry":{"id":"Q.大²","form":"大","cls":"Q","slot":"src.op",'
            '"code":">","sense":"另一个大于","status":"active"}}',
        )
        lex = self.load()
        with self.assertRaises(HJAmbiguous) as ctx:
            lex.table("src.op")
        msg = str(ctx.exception)
        self.assertIn("Q.大", msg)
        self.assertIn("Q.大²", msg)
        self.assertIn("002-重复.hjlexp", msg)

    def test_retired_entry_ignored_by_resolve(self):
        self.patch("002-退役.hjlexp", '{"op":"-","id":"S.则","why":"临时退役"}')
        lex = self.load()
        self.assertEqual(lex.by_id("S.则").status, "retired")
        with self.assertRaises(HJNoSense):
            lex.resolve("则", "src.conn")

    def test_reserved_entry_does_not_resolve(self):
        lex = lexicon.load(BASE, patch_dir=None)
        self.assertEqual(lex.by_id("Q.每").status, "reserved")
        with self.assertRaises(HJNoSense):
            lex.resolve("每", "src.op")


class TestPatchRules(LexiconCase):
    def test_override_requires_why(self):
        self.patch("002-坏.hjlexp", '{"op":"~","id":"Q.等","set":{"sense":"x"}}')
        with self.assertRaises(HJLexiconError) as ctx:
            self.load()
        self.assertIn("必须写 why", str(ctx.exception))

    def test_override_cannot_change_identity(self):
        self.patch(
            "002-坏.hjlexp",
            '{"op":"~","id":"Q.等","why":"想改 id","set":{"id":"Q.等于"}}',
        )
        with self.assertRaises(HJLexiconError) as ctx:
            self.load()
        self.assertIn("身份字段", str(ctx.exception))

    def test_override_records_reason_in_source(self):
        self.patch(
            "002-改.hjlexp",
            '{"op":"~","id":"Q.等","why":"补明有符号","set":{"sense":"有符号相等"}}',
        )
        lex = self.load()
        entry = lex.by_id("Q.等")
        self.assertEqual(entry.sense, "有符号相等")
        self.assertIn("覆盖，理由：补明有符号", entry.source)

    def test_retire_keeps_entry_for_audit(self):
        self.patch("002-退役.hjlexp", '{"op":"-","id":"Q.余","why":"临时退役"}')
        lex = self.load()
        entry = lex.by_id("Q.余")
        self.assertEqual(entry.status, "retired")
        self.assertIn("退役，理由", entry.source)

    def test_fingerprint_mismatch_rejected(self):
        (self.pdir / "002-错版.hjlexp").write_text(
            "\n".join([header("sha256:" + "0" * 64), ""]), encoding="utf-8"
        )
        with self.assertRaises(HJLexiconError) as ctx:
            self.load()
        self.assertIn("指纹不符", str(ctx.exception))

    def test_duplicate_add_rejected(self):
        self.patch(
            "002-重复id.hjlexp",
            '{"op":"+","entry":{"id":"Q.等","form":"等于号","cls":"Q","slot":"src.op",'
            '"code":"==","sense":"重复 id"}}',
        )
        with self.assertRaises(HJLexiconError) as ctx:
            self.load()
        self.assertIn("id 已存在", str(ctx.exception))

    def test_patch_order_is_deterministic(self):
        self.patch(
            "001-甲.hjlexp",
            '{"op":"~","id":"Q.等","why":"第一版","set":{"sense":"A"}}',
        )
        self.patch(
            "002-乙.hjlexp",
            '{"op":"~","id":"Q.等","why":"第二版","set":{"sense":"B"}}',
        )
        lex = self.load()
        self.assertEqual(lex.by_id("Q.等").sense, "B")

    def test_override_cannot_change_behavior_fields(self):
        # code / slot / status 是行为字段：改了会让同一 id 的语义悄悄漂移
        for field in ("code", "slot", "status"):
            with self.subTest(field=field):
                (self.pdir / "002-漂移.hjlexp").write_text(
                    "\n".join(
                        [
                            header(),
                            '{"op":"~","id":"Q.等","why":"试着改行为","set":{"%s":"x"}}' % field,
                        ]
                    )
                    + "\n",
                    encoding="utf-8",
                )
                with self.assertRaises(HJLexiconError) as ctx:
                    self.load()
                self.assertIn("行为字段", str(ctx.exception))
                (self.pdir / "002-漂移.hjlexp").unlink()

    def test_draft_patch_is_skipped(self):
        (self.pdir / "002-草稿.hjlexp").write_text(
            "\n".join(
                [
                    header(status="draft"),
                    '{"op":"+","entry":{"id":"Q.偶尔","form":"偶尔","cls":"Q",'
                    '"slot":"src.op","code":"sometimes","sense":"草稿条目"}}',
                ]
            )
            + "\n",
            encoding="utf-8",
        )
        lex = self.load()
        self.assertIsNone(lex.by_id("Q.偶尔"))
        self.assertEqual([(p.name, st) for p, st in lex.skipped], [("002-草稿.hjlexp", "draft")])
        self.assertEqual(lex.patches, [])


class TestSemaMessages(LexiconCase):
    def test_reserved_word_as_variable_has_clear_error(self):
        from hj import api

        with self.assertRaises(HJError) as ctx:
            api.compile_text("定义 主():\n    印(的)\n")
        msg = str(ctx.exception)
        self.assertIn("词典登记字", msg)
        self.assertIn("reserved", msg)


class TestLexerIsDataDriven(LexiconCase):
    def test_retiring_operator_removes_it_from_lexer(self):
        # 基线：加 是运算符（OP '+'）
        lexicon.set_default(lexicon.load(BASE, patch_dir=None))
        self.addCleanup(lexicon.set_default, None)
        before = tokenize("甲 = 1 加 2")
        self.assertTrue(any(t.kind == "OP" and t.value == "+" for t in before))

        # 退役 Q.加 后，它不再是运算符，退化成普通 NAME，编译随之中断
        self.patch("002-退役.hjlexp", '{"op":"-","id":"Q.加","why":"证明词法不是硬编码"}')
        lexicon.set_default(self.load())
        after = tokenize("甲 = 1 加 2")
        self.assertTrue(any(t.kind == "NAME" and t.value == "加" for t in after))
        self.assertFalse(any(t.kind == "OP" and t.value == "+" for t in after))

        from hj import api
        from hj.errors import HJError

        with self.assertRaises(HJError):
            api.compile_text("定义 主():\n    甲 = 1 加 2\n")

    def test_reserved_connection_words_stay_names(self):
        lex = lexicon.load(BASE, patch_dir=None)
        lexicon.set_default(lex)
        self.addCleanup(lexicon.set_default, None)
        toks = tokenize("的")
        self.assertEqual(toks[0].kind, "NAME")
        self.assertEqual(toks[0].value, "的")


if __name__ == "__main__":
    unittest.main()
