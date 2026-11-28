"""生成汉界快照：仓库压缩包 + 进程清单 + 测试/环境日志。

用法：python tools/make_snapshot.py [--out build/snapshot]
产物：build/snapshot/hanjie-snapshot-<时间戳>.zip
      build/snapshot/procs-<时间戳>.txt
      build/snapshot/env-<时间戳>.txt
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import platform
import subprocess
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SKIP_DIRS = {"build", "__pycache__", ".git", "data/raw", "data/unihan", "AI提示词研究", ".pytest_cache"}
SKIP_SUFFIX = {".pyc", ".pdf", ".zip", ".docx"}
MAX_FILE = 8 * 1024 * 1024


def iter_files():
    for dirpath, dirnames, filenames in os.walk(ROOT):
        rel_dir = Path(dirpath).relative_to(ROOT).as_posix()
        dirnames[:] = [d for d in dirnames
                       if f"{rel_dir}/{d}".lstrip("./") not in SKIP_DIRS and d not in {"__pycache__", ".git"}]
        for name in filenames:
            p = Path(dirpath) / name
            if p.suffix.lower() in SKIP_SUFFIX:
                continue
            try:
                if p.stat().st_size > MAX_FILE:
                    continue
            except OSError:
                continue
            yield p, (p.relative_to(ROOT)).as_posix()


def procs_text() -> str:
    out = [f"# 进程快照 {dt.datetime.now().isoformat(timespec='seconds')}", platform.platform()]
    try:
        if os.name == "nt":
            r = subprocess.run(["wmic", "process", "get",
                                "ProcessId,Name,CommandLine", "/format:list"],
                               capture_output=True, text=True, encoding="utf-8", errors="replace")
            out.append(r.stdout[:200000])
        else:
            r = subprocess.run(["ps", "-ef"], capture_output=True, text=True)
            out.append(r.stdout[:200000])
    except Exception as exc:  # pragma: no cover
        out.append(f"进程枚举失败: {exc}")
    return "\n".join(out)


def env_text() -> str:
    lines = [
        f"# 环境快照 {dt.datetime.now().isoformat(timespec='seconds')}",
        f"python: {sys.version}",
        f"executable: {sys.executable}",
        f"platform: {platform.platform()}",
        f"cwd: {ROOT}",
        "",
        "## 关键环境变量",
    ]
    for k in ("PYTHONIOENCODING", "PYTHONPATH", "HJ_CC", "HJ_CXX", "DSH_HOME"):
        lines.append(f"{k}={os.environ.get(k, '')}")
    return "\n".join(lines)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=str(ROOT / "build" / "snapshot"))
    ap.add_argument("--skip-tests", action="store_true")
    args = ap.parse_args()
    out_dir = Path(args.out)
    out_dir.mkdir(parents=True, exist_ok=True)
    stamp = dt.datetime.now().strftime("%Y%m%d-%H%M%S")

    zpath = out_dir / f"hanjie-snapshot-{stamp}.zip"
    count = 0
    with zipfile.ZipFile(zpath, "w", zipfile.ZIP_DEFLATED) as zf:
        for p, rel in iter_files():
            try:
                zf.write(p, rel)
                count += 1
            except OSError:
                continue

    (out_dir / f"procs-{stamp}.txt").write_text(procs_text(), encoding="utf-8")
    (out_dir / f"env-{stamp}.txt").write_text(env_text(), encoding="utf-8")

    if not args.skip_tests:
        r = subprocess.run([sys.executable, "-m", "unittest", "discover", "-s", "tests", "-t", "tests"],
                           cwd=str(ROOT), capture_output=True, text=True,
                           encoding="utf-8", errors="replace",
                           env={**os.environ, "PYTHONIOENCODING": "utf-8"})
        (out_dir / f"tests-{stamp}.txt").write_text(
            f"exit={r.returncode}\n\nSTDOUT\n{r.stdout}\n\nSTDERR\n{r.stderr}", encoding="utf-8")
        test_line = (r.stderr.strip().splitlines() or ["?"])[-1]
    else:
        test_line = "skipped"

    summary = {
        "stamp": stamp,
        "zip": str(zpath),
        "files": count,
        "zip_bytes": zpath.stat().st_size,
        "tests": test_line,
    }
    (out_dir / f"summary-{stamp}.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
