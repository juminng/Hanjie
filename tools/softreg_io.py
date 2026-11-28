"""登记材料的落盘小工具：先写暂存目录，再发布到 build/softreg。

好处：当某个 .docx 正被 Word 打开（文件被占用）时，不会让整批生成失败——
其余文件照常更新，被占用的那个报出来，等它关掉后重跑即可。
"""
from __future__ import annotations

import shutil
from pathlib import Path

STAGING = Path(__file__).resolve().parents[1] / "build" / "softreg" / "_staging"
TARGET = Path(__file__).resolve().parents[1] / "build" / "softreg"


def stage(name: str) -> Path:
    STAGING.mkdir(parents=True, exist_ok=True)
    return STAGING / name


def publish(verbose: bool = True) -> list[str]:
    """把暂存目录里的 .docx/.xlsx 复制到目标目录，返回失败的清单。"""
    failed = []
    for src in sorted(STAGING.glob("*")):
        if not src.is_file():
            continue
        dst = TARGET / src.name
        try:
            shutil.copy2(src, dst)
            if verbose:
                print(f"  发布 {src.name}")
        except PermissionError:
            failed.append(src.name)
            if verbose:
                print(f"  跳过 {src.name}（被占用，估计正被打开）")
    if failed:
        print("以下文件未更新（关闭后重跑）：" + "、".join(failed))
    return failed
