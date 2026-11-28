"""汉界输入法引擎：状态机 + 自动记忆 + 全半角归一。

职责分界（见 docs/输入法与符号规范.md）：
    引擎侧（本文件）：状态机、候选排序、习惯记忆、全半角转换
    宿主侧（编辑器/IDE）：捕获按键、渲染候选窗口（下方居中）、文件监视

用法：
    python tools/hj_ime.py suggest 求和              # 候选（含符号）
    python tools/hj_ime.py commit ∑ --after 积分      # 记忆一次输入
    python tools/hj_ime.py stats                     # 个人习惯统计
    python tools/hj_ime.py keys shift+ctrl           # 演示状态机按键
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
HINTS = ROOT / "build" / "reports" / "_hint" / "hints.json"
SYMBOLS = ROOT / "build" / "reports" / "_hint" / "symbols.json"
CONTEXT = ROOT / "build" / "reports" / "_hint" / "context.json"
USAGE = Path.home() / "AppData" / "Roaming" / "HanJie" / "usage.json"

# ---------------------------------------------------------------- 全半角
# 只有「有全半角之分的符号」参与转换；字母/数字/空格不转（标识符与分隔符语义）
WIDE = {ch: chr(0xFF00 + ord(ch) - 0x20) for ch in "!\"#$%&'()*+,-./:;<=>?@[\\]^_`{|}~"}
NARROW = {v: k for k, v in WIDE.items()}


def widen(text: str) -> str:
    """输入/存储统一为全角。"""
    return "".join(WIDE.get(ch, ch) for ch in text)


def narrow(text: str) -> str:
    """转译输出统一为半角。"""
    return "".join(NARROW.get(ch, ch) for ch in text)


# ---------------------------------------------------------------- 数据
def load_items():
    items = []
    if HINTS.exists():
        items += json.loads(HINTS.read_text(encoding="utf-8"))
    if SYMBOLS.exists():
        items += json.loads(SYMBOLS.read_text(encoding="utf-8"))
    return items


def load_usage() -> dict:
    if USAGE.exists():
        try:
            return json.loads(USAGE.read_text(encoding="utf-8"))
        except Exception:  # noqa: BLE001
            return {}
    return {"freq": {}, "after": {}, "recent": []}


def save_usage(usage: dict):
    USAGE.parent.mkdir(parents=True, exist_ok=True)
    USAGE.write_text(json.dumps(usage, ensure_ascii=False, indent=1), encoding="utf-8")


def commit(word: str, after: str | None = None):
    usage = load_usage()
    usage.setdefault("freq", {})
    usage.setdefault("after", {})
    usage.setdefault("recent", [])
    usage["freq"][word] = usage["freq"].get(word, 0) + 1
    if after:
        usage["after"].setdefault(after, {})
        usage["after"][after][word] = usage["after"][after].get(word, 0) + 1
    usage["recent"] = [w for w in usage["recent"] if w != word][:19]
    usage["recent"].insert(0, word)
    save_usage(usage)


# ---------------------------------------------------------------- 匹配与排序
def strength(q: str, item: dict) -> float:
    ql = q.lower()
    cmd = str(item.get("命令词") or "")
    full = str(item.get("全拼") or "")
    init = str(item.get("首字母") or "")
    alias = [str(a) for a in item.get("别名", [])]
    if cmd == q:
        return 5.0
    if cmd.startswith(q):
        return 3.6
    if any(a.lower() == ql for a in alias):
        return 3.2
    if full == ql or init == ql:
        return 2.8
    if full.startswith(ql) or init.startswith(ql):
        return 2.2
    if any(a.lower().startswith(ql) for a in alias):
        return 1.6
    if q in cmd:
        return 1.2
    return 0.0


def load_context() -> dict:
    if CONTEXT.exists():
        try:
            return json.loads(CONTEXT.read_text(encoding="utf-8"))
        except Exception:  # noqa: BLE001
            return {}
    return {}


def suggest(query: str, context: str | None = None, limit: int = 8):
    q = (query or "").strip()
    if not q:
        return []
    usage = load_usage()
    ctx = load_context()
    freq, after, recent = usage.get("freq", {}), usage.get("after", {}), usage.get("recent", [])
    follow = ctx.get("after", {}).get(context, {}) if context else {}
    total = sum(follow.values()) or 1
    out = []
    for it in load_items():
        s = strength(q, it)
        if s <= 0:
            continue
        cmd = str(it.get("命令词") or "")
        score = s * 2 + float(it.get("热度") or 0) / 10.0
        if context and context in (str(it.get("限定词") or ""), str(it.get("母集") or "")):
            score += 2.0
        # 真实语料共现加成：该词确实常跟在上下文之后
        if cmd in follow:
            score += 1.5 * follow[cmd] / total * 10
        # 个人习惯加成：词频（对数）+ 上下文共现（对数）
        if cmd in freq:
            score += 1.0 + 0.5 * min(6, freq[cmd]) / 6
        if context and cmd in after.get(context, {}):
            score += 1.5
        # 近期使用加成
        if cmd in recent:
            score += 0.8 * (1 - recent.index(cmd) / len(recent))
        out.append((score, s, it))
    out.sort(key=lambda x: (-x[0], str(x[2].get("命令词") or "")))
    return out[:limit]


# ---------------------------------------------------------------- 状态机
class ImeState:
    """输入法状态机（宿主把按键事件喂给 on_key）。

    默认输入习惯（无开关）：
        Shift     中英文输入切换
        CapsLock  大小写切换
        Tab       缩进
    候选选择由方向键/数字键承担，Esc 关闭候选窗口。
    """

    def __init__(self):
        self.chinese = True      # 中文输入
        self.caps = False        # 大小写

    def on_key(self, key: str, shift: bool = False, ctrl: bool = False) -> str | None:
        """处理一个按键，返回事件描述；按键名小写，如 'shift'、'capslock'、'tab'、'a'。"""
        k = key.lower()
        if k == "shift" or (shift and k in ("", "shift")):
            self.chinese = not self.chinese
            return f"切换为 {'中文' if self.chinese else '英文'}输入"
        if k == "capslock":
            self.caps = not self.caps
            return f"大小写切换 → {'大写' if self.caps else '小写'}"
        if k == "tab":
            return "缩进"
        return None


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    if not argv:
        print(__doc__)
        return 0
    cmd, args = argv[0], argv[1:]
    if cmd == "suggest":
        query = args[0] if args else ""
        context = None
        if "--after" in args:
            context = args[args.index("--after") + 1]
        hits = suggest(query, context, 8)
        if not hits:
            print(f"没有候选：{query}")
            return 1
        print(f"「{query}」候选：")
        for i, (sc, s, it) in enumerate(hits, 1):
            print(f"  {i}. {it.get('命令词')}  {sc:>5.2f}  别名={('、'.join(map(str, it.get('别名', [])[:4])))}")
        return 0
    if cmd == "commit":
        word = widen(args[0])
        after = widen(args[args.index("--after") + 1]) if "--after" in args else None
        commit(word, after)
        print(f"已记忆：{word}" + (f"（在 {after} 之后）" if after else ""))
        return 0
    if cmd == "stats":
        u = load_usage()
        print("个人词频：", sorted(u.get("freq", {}).items(), key=lambda kv: -kv[1])[:10])
        print("近期使用：", u.get("recent", [])[:10])
        return 0
    if cmd == "widen":
        print(widen(" ".join(args)))
        return 0
    if cmd == "narrow":
        print(narrow(" ".join(args)))
        return 0
    if cmd == "keys":
        st = ImeState()
        for k in args:
            ev = st.on_key(k)
            if ev:
                print(" ", ev)
        return 0
    print(__doc__)
    return 2


if __name__ == "__main__":
    sys.exit(main())
