"""汉界提词器：像输入法一样给命令词候选。

用法：
    python tools/hj_suggest.py "tj"                 # 拼音首字母
    python tools/hj_suggest.py "tiaojian"           # 全拼
    python tools/hj_suggest.py "条件"                # 中文前缀
    python tools/hj_suggest.py "if"                 # 英文反查
    python tools/hj_suggest.py "tj" --context 控制流 --limit 5
    python tools/hj_suggest.py "wh" --json

排序（总分）：
    匹配强度 × 2  + 上下文命中  + 热度 / 10   − 近期使用惩罚
    匹配强度：命令词前缀 3、拼音/别名/英文前缀 2、包含 1、模糊 0.5
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
HINTS = ROOT / "build" / "reports" / "_hint" / "hints.json"
RECENT = ROOT / "build" / "reports" / "_hint" / "recent.json"


def load():
    if not HINTS.exists():
        raise SystemExit(f"提示词库不存在：{HINTS}\n先跑 python tools/build_hint_library.py")
    return json.loads(HINTS.read_text(encoding="utf-8"))


def load_recent() -> list[str]:
    if RECENT.exists():
        try:
            return json.loads(RECENT.read_text(encoding="utf-8"))[:20]
        except Exception:  # noqa: BLE001
            return []
    return []


def save_recent(word: str):
    RECENT.parent.mkdir(parents=True, exist_ok=True)
    cur = [w for w in load_recent() if w != word]
    cur.insert(0, word)
    RECENT.write_text(json.dumps(cur[:20], ensure_ascii=False), encoding="utf-8")


def strength(q: str, item: dict) -> float:
    ql, cmd = q.lower(), item["命令词"]
    if cmd == q:
        return 5.0
    if cmd.startswith(q):
        return 3.6
    # 英文原名精确命中（if / while / vector）
    if any(a.lower() == ql for a in item["别名"]):
        return 3.2
    if item["全拼"] == ql or item["首字母"] == ql:
        return 2.8
    if item["全拼"].startswith(ql) or item["首字母"].startswith(ql):
        return 2.2
    if any(a.lower().startswith(ql) for a in item["别名"]):
        return 1.6
    if q in cmd:
        return 1.2
    return 0.0


def suggest(query: str, context: str | None = None, limit: int = 8):
    q = (query or "").strip()
    if not q:
        return []
    recent = load_recent()
    out = []
    for it in load():
        s = strength(q, it)
        if s <= 0:
            continue
        score = s * 2 + it["热度"] / 10.0
        if context and context in (it["限定词"], it["母集"], it["子分类"]):
            score += 2.0
        if it["命令词"] in recent:
            score -= 0.3 * (recent.index(it["命令词"]) + 1) / len(recent)
        out.append((score, s, it))
    out.sort(key=lambda x: (-x[0], x[2]["命令词"]))
    return out[:limit]


def main(argv=None):
    ap = argparse.ArgumentParser(description="汉界提词器")
    ap.add_argument("query", help="拼音/全拼/中文/英文")
    ap.add_argument("--context", help="上下文槽位（限定词/母集/子分类）")
    ap.add_argument("--limit", type=int, default=8)
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--commit", help="选中某个词，记入近期使用")
    args = ap.parse_args(argv)

    if args.commit:
        save_recent(args.commit)
        print(f"已记住：{args.commit}")
        return 0

    hits = suggest(args.query, args.context, args.limit)
    if args.json:
        print(json.dumps([{
            "命令词": it["命令词"], "分数": round(sc, 2), "匹配": s,
            "母集": it["母集"], "限定词": it["限定词"], "全拼": it["全拼"],
            "别名": it["别名"][:3],
        } for sc, s, it in hits], ensure_ascii=False, indent=1))
        return 0
    if not hits:
        print(f"没有候选：{args.query}")
        return 1
    print(f"「{args.query}」的候选（{len(hits)} 条）：")
    for i, (sc, s, it) in enumerate(hits, 1):
        print(f"  {i}. {it['命令词']:<8} {sc:>5.2f}  全拼={it['全拼']:<14}"
              f" 限定词={it['限定词'] or '-':<8} {it['母集']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
