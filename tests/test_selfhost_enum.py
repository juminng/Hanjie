"""自举枚举器交叉验证：枚举器清单 ↔ 自举链实际结果。

枚举器 ``examples/selfhost-enum.hj``（用汉界自身编写）输出若干行::

    3+4|7
    12&10|8
    7/2|3

协议：每行 ``<expr>|<expect>``，expr 仅含 ASCII、无空格、无 ``|``；expect 为十进制
整数（可为负）。空行与 ``#`` 注释行忽略。

本测试：
1. setUpClass 读取枚举器源码，用 hj 的 ``api.compile_text`` 编译，以空输入运行，
   拿到枚举器输出文本；
2. 逐行解析 ``expr|expect``；
3. 对每条 expr 调用 ``support.selfhost(expr)``（复用自举链缓存），strip 后与 expect 比对；
4. 汇总断言失败数为 0，并列出前 10 条明细；
5. 断言语义用例数不少于 100 条。

枚举器文件尚不存在时 skip（而不是 fail），给出清晰原因。
"""

from __future__ import annotations

import unittest
from pathlib import Path

import support  # 复用 tests/support.py：注入 src/ 路径 + 自举链镜像缓存
from hj import api

ROOT = Path(__file__).resolve().parent.parent
ENUMERATOR = ROOT / "examples" / "selfhost-enum.hj"
REL_ENUMERATOR = "examples/selfhost-enum.hj"

MIN_CASES = 100
DETAIL_LIMIT = 10


def parse_enum_output(text: str):
    """解析枚举器输出。

    返回 ``(cases, bad_lines)``：
    - cases: ``[(expr, expect), ...]``，expect 保持十进制字符串；
    - bad_lines: ``[(lineno, line, reason), ...]``，格式不符合协议的行。

    统一按 ``\\n`` 切分前先替换 CRLF，兼容 Windows 换行。
    """
    cases: list[tuple[str, str]] = []
    bad_lines: list[tuple[int, str, str]] = []
    text = text.replace("\r\n", "\n")
    for lineno, raw in enumerate(text.split("\n"), start=1):
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        if line.count("|") != 1:
            bad_lines.append((lineno, line, "应恰有一个 '|'"))
            continue
        expr, expect = (part.strip() for part in line.split("|"))
        if not expr:
            bad_lines.append((lineno, line, "expr 为空"))
            continue
        try:
            int(expect, 10)
        except ValueError:
            bad_lines.append((lineno, line, f"expect 不是十进制整数：{expect!r}"))
            continue
        cases.append((expr, expect))
    return cases, bad_lines


class TestSelfhostEnum(unittest.TestCase):
    """编译并回放 examples/selfhost-enum.hj 的枚举清单。"""

    cases: list[tuple[str, str]] = []
    bad_lines: list[tuple[int, str, str]] = []
    enum_output: str = ""

    @classmethod
    def setUpClass(cls) -> None:
        if not ENUMERATOR.exists():
            raise unittest.SkipTest(
                f"枚举器 {REL_ENUMERATOR} 不存在：请先用汉界编写该枚举器，"
                "本测试会自动编译它并逐条比对自举链结果。"
            )
        source = ENUMERATOR.read_text(encoding="utf-8")
        image, _asm = api.compile_text(source, name=str(ENUMERATOR))
        # 以空输入运行枚举器，拿到完整清单文本
        cls.enum_output = api.run_assembly(image, input_bytes=b"")
        cls.cases, cls.bad_lines = parse_enum_output(cls.enum_output)

    def test_case_count_at_least_100(self) -> None:
        """枚举器至少给出 100 条有效用例，避免只验证少数几个表达式。"""
        self.assertGreaterEqual(
            len(self.cases),
            MIN_CASES,
            msg=(
                f"枚举器只给出 {len(self.cases)} 条有效用例，低于下限 {MIN_CASES} 条"
                f"（原始输出 {len(self.enum_output)} 字符，格式错误 {len(self.bad_lines)} 行）"
            ),
        )

    def test_protocol_lines_well_formed(self) -> None:
        """非空非注释行必须严格符合 expr|expect 协议。"""
        if not self.bad_lines:
            return
        lines = [f"枚举器有 {len(self.bad_lines)} 行不符合 expr|expect 协议："]
        for lineno, line, reason in self.bad_lines[:DETAIL_LIMIT]:
            lines.append(f"  行 {lineno}: {reason}: {line!r}")
        if len(self.bad_lines) > DETAIL_LIMIT:
            lines.append(f"  …其余 {len(self.bad_lines) - DETAIL_LIMIT} 行从略")
        self.fail("\n".join(lines))

    def test_all_cases_match_selfhost(self) -> None:
        """逐条用自举链执行 expr，汇总所有不符（前 10 条明细）。"""
        failures: list[tuple[str, str, str]] = []
        for expr, expect in self.cases:
            try:
                actual = support.selfhost(expr).strip()
            except Exception as exc:  # 自举链拒绝/崩溃也记为一条失败，便于一次性汇总
                actual = f"<异常 {type(exc).__name__}: {exc}>"
            if actual != expect:
                failures.append((expr, expect, actual))

        if not failures:
            return
        lines = [f"自举结果与期望不符：{len(failures)}/{len(self.cases)} 条失败"]
        for i, (expr, expect, actual) in enumerate(failures[:DETAIL_LIMIT], start=1):
            lines.append(f"  {i}. expr={expr!r} / 期望={expect!r} / 实际={actual!r}")
        if len(failures) > DETAIL_LIMIT:
            lines.append(f"  …其余 {len(failures) - DETAIL_LIMIT} 条失败从略")
        self.fail("\n".join(lines))


if __name__ == "__main__":
    unittest.main()
