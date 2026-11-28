"""汉界文件扩展名：唯一真源。

对照 Python 的六种脚本/产物扩展名：

    .hj    源码                          （Python: .py）
    .hjm   编译后的字节码                （Python: .pyc）
    .hjtw  扩展模块（Windows）           （Python: .pyd）
    .hjz   程序+依赖的可执行 ZIP 归档    （Python: .pyz）
    .hjw   无控制台窗口的脚本（Windows） （Python: .pyw）
    .hjzw  可执行 ZIP 归档的无窗口版本   （Python: .pyzw）

历史兼容：`.bin` 曾用于字节码，加载时仍接受，写出一律用 `.hjm`。
`.hvm` 是汇编文本（人类可读），不属于上面六类，保持原样。
"""

from __future__ import annotations

from pathlib import Path

SOURCE = ".hj"
BYTECODE = ".hjm"
EXTENSION = ".hjtw"
ZIPAPP = ".hjz"
WINDOWED = ".hjw"
ZIPAPP_WINDOWED = ".hjzw"

# 兼容旧产物
LEGACY_BYTECODE = ".bin"
LEGACY_SOURCE = ".hanjie"

ALL = (SOURCE, BYTECODE, EXTENSION, ZIPAPP, WINDOWED, ZIPAPP_WINDOWED)

# 扩展名 → 说明（写文档、生成关联、打印帮助都用这张表）
DESCRIPTIONS = {
    SOURCE: "汉界源码",
    BYTECODE: "编译后的字节码（含同名 .str 常量池与 .sym 语义环境）",
    EXTENSION: "扩展模块（Windows，预留：当前版本无可加载的二进制扩展 ABI）",
    ZIPAPP: "程序及其依赖打包成的可执行 ZIP 归档",
    WINDOWED: "无控制台窗口的汉界脚本（Windows）",
    ZIPAPP_WINDOWED: "可执行 ZIP 归档的无窗口版本（Windows）",
}

# 哪些带控制台（用于文档与关联说明）
WINDOWED_KINDS = {WINDOWED, ZIPAPP_WINDOWED}
ZIPAPP_KINDS = {ZIPAPP, ZIPAPP_WINDOWED}
SOURCE_KINDS = {SOURCE, WINDOWED}


def suffix(path: str | Path) -> str:
    return Path(path).suffix.lower()


def kind(path: str | Path) -> str | None:
    """返回六类之一（兼容 .bin/.hanjie），不认识返回 None。"""
    s = suffix(path)
    if s == LEGACY_BYTECODE:
        return BYTECODE
    if s == LEGACY_SOURCE:
        return SOURCE
    return s if s in ALL else None


def is_source(path) -> bool:
    return kind(path) in SOURCE_KINDS


def is_bytecode(path) -> bool:
    return kind(path) == BYTECODE


def is_zipapp(path) -> bool:
    return kind(path) in ZIPAPP_KINDS


def is_windowed(path) -> bool:
    return kind(path) in WINDOWED_KINDS


def describe(path_or_suffix: str) -> str:
    k = kind(path_or_suffix) or (
        path_or_suffix if path_or_suffix in DESCRIPTIONS else None)
    return DESCRIPTIONS.get(k, "未知类型")


def windowed_counterpart(path) -> str:
    """给出同名无窗口扩展名：.hj→.hjw、.hjz→.hjzw。"""
    k = kind(path)
    if k == SOURCE:
        return str(Path(path).with_suffix(WINDOWED))
    if k == ZIPAPP:
        return str(Path(path).with_suffix(ZIPAPP_WINDOWED))
    return str(path)
