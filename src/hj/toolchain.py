"""本机 C 工具链：发现编译器、编译并运行一段 C 源码。

供 `tests/test_c_compile.py` 使用，也可被命令行复用。设计约定：

- 发现顺序：`HJ_CC` 环境变量 → PATH 上的 gcc/clang/cc/tcc → 便携目录
  `%LOCALAPPDATA%\\hj-toolchain`、`~/.hj-toolchain`（本机装的是 TCC 0.9.27）；
- tcc 需要 `-B <自身目录>` 才能找到 include/lib，其它编译器用 `-std=c11 -O0`；
- 编译失败与运行失败都抛 `HJError`，并把编译器自己的报错带出来——不吞。
"""

from __future__ import annotations

import os
import shutil
import subprocess
import tempfile
from pathlib import Path

from .errors import HJError

NAMES = ("gcc", "clang", "cc", "tcc")
EXE_NAMES = ("gcc.exe", "tcc.exe", "clang.exe", "cc.exe")


def _portable_roots() -> list[Path]:
    roots = []
    local = os.environ.get("LOCALAPPDATA")
    if local:
        roots.append(Path(local) / "hj-toolchain")
    roots.append(Path.home() / ".hj-toolchain")
    return roots


def find_cc() -> Path | None:
    """找到可用的 C 编译器；找不到返回 None（调用方决定是跳过还是报错）。"""
    env = os.environ.get("HJ_CC")
    if env and Path(env).exists():
        return Path(env)
    for name in NAMES:
        hit = shutil.which(name)
        if hit:
            return Path(hit)
    for root in _portable_roots():
        if not root.is_dir():
            continue
        for exe in EXE_NAMES:
            hits = sorted(root.rglob(exe))
            if hits:
                return hits[0]
    return None


def is_tcc(cc: Path) -> bool:
    return cc.stem.lower().startswith("tcc")


CXX_NAMES = ("g++", "clang++", "c++", "cl")
CXX_EXE_NAMES = ("g++.exe", "clang++.exe", "cl.exe")


def find_cxx() -> Path | None:
    """找到可用的 C++ 编译器（汉界 → C++ 编译验证用）；找不到返回 None。"""
    env = os.environ.get("HJ_CXX")
    if env and Path(env).exists():
        return Path(env)
    for name in CXX_NAMES:
        hit = shutil.which(name)
        if hit:
            return Path(hit)
    for root in _portable_roots():
        if not root.is_dir():
            continue
        for exe in CXX_EXE_NAMES:
            hits = sorted(root.rglob(exe))
            if hits:
                return hits[0]
    return None


def compile_args_cxx(cxx: Path, source: Path, output: Path) -> list[str]:
    args = [str(cxx)]
    if cxx.stem.lower() == "cl":
        args += ["/nologo", f"/Fe:{output}"]
    else:
        args += ["-std=c++20", "-O0"]
        args += ["-o", str(output)]
    args += [str(source)]
    return args


def compile_args(cc: Path, source: Path, output: Path) -> list[str]:
    args = [str(cc)]
    if is_tcc(cc):
        args += ["-B", str(cc.parent)]
    else:
        args += ["-std=c11", "-O0"]
    args += ["-o", str(output), str(source)]
    return args


def compile_and_run(c_source: str, *, cc: Path | None = None, timeout: int = 60) -> str:
    """编译并运行一段 C，返回它的 stdout（UTF-8 解码）。"""
    cc = cc or find_cc()
    if cc is None:
        raise HJError(
            "本机没有 C 编译器（已试 HJ_CC / PATH / %LOCALAPPDATA%\\hj-toolchain）"
        )
    with tempfile.TemporaryDirectory(prefix="hjcc-") as tmp:
        src = Path(tmp) / "prog.c"
        src.write_text(c_source, encoding="utf-8")
        exe = Path(tmp) / ("prog.exe" if os.name == "nt" else "prog")
        args = compile_args(cc, src, exe)
        try:
            proc = subprocess.run(args, capture_output=True, text=True, timeout=timeout)
        except subprocess.TimeoutExpired:
            raise HJError(f"C 编译超时（{cc.name}，>{timeout}s）") from None
        if proc.returncode != 0:
            detail = (proc.stderr or proc.stdout or "").strip()[:800]
            raise HJError(
                f"C 编译失败（{cc.name}，退出码 {proc.returncode}）：{detail}"
            )
        if not exe.exists():
            raise HJError(f"C 编译成功但没产出可执行文件（{cc.name}）")
        try:
            run = subprocess.run([str(exe)], capture_output=True, timeout=timeout)
        except subprocess.TimeoutExpired:
            raise HJError("编译产物运行超时（疑似死循环）") from None
        if run.returncode != 0:
            raise HJError(f"编译产物运行失败（退出码 {run.returncode}）")
        text = run.stdout.decode("utf-8", errors="replace")
        # Windows 的 C 运行时把 "\n" 写成 "\r\n"（文本模式翻译），
        # 这与 HVM 的"\n"不是语义差异；归一化后再比对，避免假失败。
        return text.replace("\r\n", "\n")
