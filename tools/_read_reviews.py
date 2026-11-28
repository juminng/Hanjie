import json
from collections import Counter

for name in ("A", "B", "C"):
    data = json.load(open(fr"E:\deepseek_r1\汉界\build\reports\_review\out_review_{name}.json", encoding="utf-8"))
    print(f"===== {name} ({len(data)} 条) =====")
    for f in data:
        if f["id"] == "SUM":
            print(f"  [结论] {f['问题']}")
            print(f"    最该做：{f['建议修复']}")
            continue
        print(f"  {f['id']} [{f['领域']}][{f['严重度']}] {f['问题']}")
        print(f"    证据: {f['证据'][:90]}")
        print(f"    修复: {f['建议修复'][:110]}")
    print()
