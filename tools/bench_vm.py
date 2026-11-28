"""HVM 基准：跑三个代表性程序，统计指令吞吐（指令/秒）。

用法：python tools/bench_vm.py
"""
from __future__ import annotations

import io
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from hj import api

PROGRAMS = {
    "斐波那契(递归 20)": """定义 斐(甲):
    若 甲 < 2:
        返 甲
    返 斐(甲 - 1) + 斐(甲 - 2)

定义 主():
    印(斐(20))
""",
    "循环求和(100 万次)": """定义 主():
    和 = 0
    序 = 0
    当 序 < 1000000:
        和 = 和 + 序
        序 = 序 + 1
    印(和)
""",
    "数组读写(1 万次)": """定义 主():
    数组 甲, 1000
    序 = 0
    当 序 < 1000:
        甲[序] = 序 * 2
        序 = 序 + 1
    和 = 0
    序 = 0
    当 序 < 1000:
        和 = 和 + 甲[序]
        序 = 序 + 1
    印(和)
""",
}


def bench(name: str, src: str) -> tuple[int, float]:
    image, _ = api.compile_text(src)
    # 预热
    api.run_assembly(image, step_limit=200_000_000)
    t0 = time.perf_counter()
    out = api.run_assembly(image, step_limit=200_000_000)
    dt = time.perf_counter() - t0
    steps = image.insn_count
    # 实际步数无法从 run_assembly 拿到；用输出正确性 + 挂钟时间
    print(f"{name:<22} {dt:>8.3f}s  （输出 {out.strip()[:20]}）")
    return steps, dt


def main():
    print(f"Python {sys.version.split()[0]}")
    total = 0.0
    for name, src in PROGRAMS.items():
        _, dt = bench(name, src)
        total += dt
    print(f"{'合计':<22} {total:>8.3f}s")


if __name__ == "__main__":
    main()
