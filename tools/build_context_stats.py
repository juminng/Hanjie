"""提词器上下文统计：从真实 .hj 语料统计「命令词频率」与「前词→后词」共现。

输出：build/reports/_hint/context.json
    {"freq": {命令词: 次数}, "after": {前词: {后词: 次数}}, "files": N}

语料：tests/cases/*.hj（黄金用例）。
消费方：tools/hj_ime.py 的 suggest()——上下文命中时用真实共现加权。
"""
from __future__ import annotations

import json
import sys
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT))

from hj import lexicon  # noqa: E402
from hj.lexer import Lexer  # noqa: E402

OUT = ROOT / "build" / "reports" / "_hint" / "context.json"


def main():
    lex = lexicon.default()
    keywords = set(lex.table("src.stmt"))
    ops = set(lex.table("src.op"))
    asm_ops = set(lex.table("asm.op"))
    vocab = keywords | ops | asm_ops

    freq: Counter[str] = Counter()
    after: dict[str, Counter[str]] = defaultdict(Counter)
    files = 0

    for p in sorted((ROOT / "tests" / "cases").glob("*.hj")):
        files += 1
        toks = Lexer(p.read_text(encoding="utf-8")).run()
        prev = None
        for t in toks:
            word = None
            if t.kind == "KW" and t.value in keywords:
                word = t.value
            elif t.kind == "OP" and t.value in ops:
                word = t.value
            if word is None:
                continue
            freq[word] += 1
            if prev:
                after[prev][word] += 1
            prev = word

    data = {
        "freq": dict(freq.most_common()),
        "after": {k: dict(v.most_common(20)) for k, v in after.items()},
        "files": files,
        "tokens": sum(freq.values()),
    }
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"语料 {files} 个文件，{data['tokens']} 个词元，{len(freq)} 个不同命令词")
    print("高频：", dict(freq.most_common(8)))
    print("「若」之后：", dict(after["若"].most_common(5)) if "若" in after else "无")


if __name__ == "__main__":
    main()
