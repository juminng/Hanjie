"""A/B 审计：扫描汉界仓库里的外部模型引用与凭据/外发面。"""
import json
import re
from pathlib import Path

ROOT = Path(r"E:\deepseek_r1\汉界")
SKIP_DIRS = {"build", ".git", "__pycache__", "node_modules", ".pytest_cache"}
SKIP_SUFFIX = {".zip", ".docx", ".pdf", ".pyc", ".png", ".jpg", ".xlsx", ".doc"}
# 大目录（历史素材，不是代码）单独标注
BIG_DIRS = {"data/raw", "data/unihan", "AI提示词研究"}

PATTERNS = {
    "claude": re.compile(r"claude", re.I),
    "anthropic": re.compile(r"anthropic", re.I),
    "openai": re.compile(r"openai", re.I),
    "gpt": re.compile(r"\bgpt-?\d|\bgpt4|\bgpt\b", re.I),
    "deepseek": re.compile(r"deepseek", re.I),
    "api_key_word": re.compile(r"api[_-]?key|secret[_-]?key|access[_-]?token|bearer\s", re.I),
    "sk_like": re.compile(r"\bsk-[A-Za-z0-9]{8,}|\bAIza[0-9A-Za-z_\-]{20,}|\bghp_[A-Za-z0-9]{20,}"),
    "http_url": re.compile(r"https?://[^\s\"'`)<>\]]+", re.I),
}

hits = {k: [] for k in PATTERNS}
big_dir_hits = []
scanned = 0

for p in ROOT.rglob("*"):
    if not p.is_file():
        continue
    rel = p.relative_to(ROOT).as_posix()
    if any(rel == d or rel.startswith(d + "/") for d in SKIP_DIRS):
        continue
    if p.suffix.lower() in SKIP_SUFFIX:
        continue
    is_big = any(rel.startswith(d + "/") for d in BIG_DIRS)
    try:
        text = p.read_text(encoding="utf-8", errors="ignore")
    except OSError:
        continue
    scanned += 1
    for i, line in enumerate(text.splitlines(), 1):
        for name, pat in PATTERNS.items():
            if pat.search(line):
                rec = {"file": rel, "line": i, "text": line.strip()[:160], "pattern": name}
                (big_dir_hits if is_big else hits[name]).append(rec)

summary = {
    "root": str(ROOT),
    "files_scanned": scanned,
    "skipped_dirs": sorted(SKIP_DIRS | BIG_DIRS),
    "counts": {k: len(v) for k, v in hits.items()},
    "big_dir_hits": len(big_dir_hits),
}

out = ROOT / "build" / "audit"
out.mkdir(parents=True, exist_ok=True)
(out / "audit-hits.json").write_text(
    json.dumps({"summary": summary, "hits": hits, "big_dir_hits": big_dir_hits},
               ensure_ascii=False, indent=2), encoding="utf-8")

print(json.dumps(summary, ensure_ascii=False, indent=2))
print("\n--- 明细（每个模式前 8 条）---")
for name, recs in hits.items():
    if not recs:
        continue
    print(f"\n[{name}] {len(recs)} 条")
    for r in recs[:8]:
        print(f"  {r['file']}:{r['line']}  {r['text'][:110]}")
