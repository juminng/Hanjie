"""自举第五步（v1.64）：汉界写的递归下降解析器（token 流 → AST 编码）。

token 流：首字节 = token 数，其后每 token 1 字节（数字 1..9、'(' 40、')' 41、
'+' 43、'-' 45、'*' 42、'/' 47）。
AST 输出：首字节 = 根节点号，随后每节点 3 字节 (op, lhs, rhs)；op 0..9 字面量、
10 '+'、11 '-'、12 '*'、13 '/'。
"""
import unittest
from pathlib import Path

import support  # noqa: F401

from hj import api

ROOT = Path(__file__).resolve().parent.parent
PARSE = (ROOT / "examples" / "boot-parse.hj").read_text(encoding="utf-8")

OPS = {ord("+"): 10, ord("-"): 11, ord("*"): 12, ord("/"): 13}


def tokens_of(expr: str) -> bytes:
    toks = [c for c in expr if c != " "]
    return bytes([len(toks)]) + bytes(ord(c) for c in toks)


def parse(expr: str) -> bytes:
    return api.run_text(PARSE, input_bytes=tokens_of(expr)).encode("latin-1")


class Ref:
    """参考实现：同样的编码规则，递归下降。"""

    def __init__(self):
        self.nodes = []

    def factor(self, toks, i):
        ch = toks[i]
        if ch == "(":
            node, i = self.expr(toks, i + 1)
            return node, i + 1          # 跳过 ')'
        self.nodes.append((int(ch), 0, 0))
        return len(self.nodes), i + 1

    def term(self, toks, i):
        left, i = self.factor(toks, i)
        while i < len(toks) and toks[i] in "*/":
            opch = toks[i]
            right, i = self.factor(toks, i + 1)
            self.nodes.append((12 if opch == "*" else 13, left, right))
            left = len(self.nodes)
        return left, i

    def expr(self, toks, i):
        left, i = self.term(toks, i)
        while i < len(toks) and toks[i] in "+-":
            op = 10 if toks[i] == "+" else 11
            right, i = self.term(toks, i + 1)
            self.nodes.append((op, left, right))
            left = len(self.nodes)
        return left, i


def reference(expr: str) -> bytes:
    toks = [c for c in expr if c != " "]
    ref = Ref()
    root, _ = ref.expr(toks, 0)
    out = bytearray([root])
    for op, lhs, rhs in ref.nodes:
        out += bytes([op, lhs, rhs])
    return bytes(out)


def evaluate(ast: bytes) -> int:
    root = ast[0]
    table = {}
    for k in range(1, len(ast), 3):
        op, lhs, rhs = ast[k], ast[k + 1], ast[k + 2]
        node = (k - 1) // 3 + 1
        if op < 10:
            table[node] = op
        elif op == 10:
            table[node] = table[lhs] + table[rhs]
        elif op == 11:
            table[node] = table[lhs] - table[rhs]
        elif op == 12:
            table[node] = table[lhs] * table[rhs]
        else:
            table[node] = table[lhs] // table[rhs]
    return table[root]


CASES = ["1", "1+2", "1+2*3", "(1+2)*3", "8/2+3", "9-2-3", "2*(3+4)-5"]


class TestBootstrapParser(unittest.TestCase):
    def test_matches_reference(self):
        for expr in CASES:
            with self.subTest(expr=expr):
                self.assertEqual(parse(expr), reference(expr), f"表达式 {expr} 的 AST 编码不一致")

    def test_precedence(self):
        # 1+2*3 的根必须是 '+'，右子节点是 '*'
        ast = parse("1+2*3")
        root = ast[0]
        ops = {i // 3 + 1: ast[i] for i in range(1, len(ast), 3)}
        self.assertEqual(ops[root], 10)          # 根是 '+'
        self.assertIn(12, ops.values())          # 存在 '*' 节点

    def test_evaluation(self):
        for expr, want in [("1+2*3", 7), ("(1+2)*3", 9), ("8/2+3", 7),
                           ("9-2-3", 4), ("2*(3+4)-5", 9)]:
            with self.subTest(expr=expr):
                self.assertEqual(evaluate(parse(expr)), want)


if __name__ == "__main__":
    unittest.main()
