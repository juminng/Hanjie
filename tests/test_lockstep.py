"""落子无悔：编译产物必须携带"这一版语义是在什么环境下锁定的"。

三条不变量：
1. `.sym` 记录词典指纹、补丁清单、AST 规范化哈希；
2. 存盘 → 读回后三者不丢；
3. 同一源码两次编译得到同一 AST 哈希，改一个字符就变。
"""

import json
import shutil
import tempfile
import unittest
from pathlib import Path

import support  # noqa: F401  （把 src/ 放进 sys.path）

from hj import api, lexicon
from hj.assembler import load, save

SRC = "定义 主():\n    甲 = 1 + 2\n    印(甲)\n"


class TestLockstep(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="hjlock-"))
        self.addCleanup(shutil.rmtree, self.tmp, True)

    def test_compile_records_environment(self):
        image, _asm = api.compile_text(SRC)
        lex = lexicon.default()
        self.assertEqual(image.dict_fingerprint, lex.fingerprint)
        self.assertEqual(image.dict_patches, lex.patch_names())
        self.assertTrue(image.ast_hash.startswith("sha256:"))
        self.assertEqual(len(image.ast_hash), len("sha256:") + 64)

    def test_sym_roundtrip_keeps_metadata(self):
        image, _asm = api.compile_text(SRC)
        base = self.tmp / "prog"
        save(image, base, write_sym=True)
        self.assertEqual(image.words, load(base).words)
        again = load(base)
        self.assertEqual(again.dict_fingerprint, image.dict_fingerprint)
        self.assertEqual(again.dict_patches, image.dict_patches)
        self.assertEqual(again.ast_hash, image.ast_hash)

        sym = json.loads((self.tmp / "prog.sym").read_text(encoding="utf-8"))
        self.assertEqual(sym["dict"]["fingerprint"], image.dict_fingerprint)
        self.assertEqual(sym["ast"]["canonical_sha256"], image.ast_hash)

    def test_ast_hash_is_stable_and_source_sensitive(self):
        a, _ = api.compile_text(SRC)
        b, _ = api.compile_text(SRC)
        c, _ = api.compile_text(SRC.replace("1 + 2", "1 + 3"))
        self.assertEqual(a.ast_hash, b.ast_hash)
        self.assertNotEqual(a.ast_hash, c.ast_hash)

    def test_handwritten_assembly_has_no_environment(self):
        from hj.assembler import assemble

        image = assemble(".入口 主\n主:\n    停\n")
        self.assertEqual(image.dict_fingerprint, "")
        self.assertEqual(image.ast_hash, "")


if __name__ == "__main__":
    unittest.main()
