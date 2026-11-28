"""按「编号 字」对转录，构建页面字符串（消除数行号导致的整段偏移）。

用法：
  python tools/pairs_to_page.py 30 < pairs.txt
pairs.txt 每行形如：4845 啐
校验：编号必须从该页起始连续到结束，否则报错（不静默修正）。
"""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
sys.path.insert(0, str(ROOT / "src"))

from verify_page import page_range  # noqa: E402


def main() -> int:
    page = int(sys.argv[1])
    start, end = page_range(page)
    pairs: list[tuple[int, str]] = []
    for line in sys.stdin.read().splitlines():
        line = line.strip()
        if not line:
            continue
        parts = line.split()
        if len(parts) != 2 or not parts[0].isdigit():
            raise SystemExit(f"格式错误：{line!r}")
        pairs.append((int(parts[0]), parts[1]))

    nums = [n for n, _ in pairs]
    expect = list(range(start, end + 1))
    missing = sorted(set(expect) - set(nums))
    extra = sorted(set(nums) - set(expect))
    dup = sorted({n for n in nums if nums.count(n) > 1})
    if missing or extra or dup:
        print(f"编号不符：缺 {missing[:10]} 多 {extra[:10]} 重 {dup[:10]}", file=sys.stderr)
        return 1

    by_num = dict(pairs)
    text = "".join(by_num[n] for n in expect)
    cols = [text[i * 38:(i + 1) * 38] for i in range(6)]
    out = ROOT / f"build/verify/transcriptions/p{page:03d}.txt"
    out.write_text("\n".join(cols) + "\n", encoding="utf-8")
    print(f"写入 {out.relative_to(ROOT)}：{len(text)} 字（{start}–{end}），编号连续")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
