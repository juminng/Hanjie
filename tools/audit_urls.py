import collections
import json
import urllib.parse
from pathlib import Path

ROOT = Path(r"E:\deepseek_r1\汉界")
d = json.loads((ROOT / "build" / "audit" / "audit-hits.json").read_text(encoding="utf-8"))

hosts = collections.Counter()
for rec in d["hits"]["http_url"]:
    for tok in rec["text"].split():
        if tok.startswith("http"):
            u = tok.strip("()[]<>,`\"'")
            try:
                hosts[urllib.parse.urlparse(u).netloc] += 1
            except Exception:
                pass

print("URL hosts:")
for h, c in hosts.most_common(25):
    print(f"  {c:3d}  {h}")

print("\nAPI/模型端点检查:")
suspect = [r for r in d["hits"]["http_url"]
           if any(k in r["text"].lower() for k in ("api.", "/v1/", "anthropic", "openai", "claude"))]
print("  可疑条数:", len(suspect))
for r in suspect[:8]:
    print("  ", f"{r['file']}:{r['line']}", r["text"][:110])

print("\n大目录命中构成:")
big = d["big_dir_hits"]
cnt = collections.Counter()
for r in big:
    cnt[r["file"].split("/")[0] + "/" + (r["file"].split("/")[1] if "/" in r["file"][len(r["file"].split('/')[0]) + 1:] else "")] += 1
for k, v in cnt.most_common(8):
    print(f"  {v:5d}  {k}")
