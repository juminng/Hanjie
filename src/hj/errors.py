"""汉界统一错误类型。

所有面向用户的失败都走这里，CLI 只负责把 message 打出来并映射退出码。
"""

from __future__ import annotations


class HJError(Exception):
    """汉界错误基类。exit_code 决定 CLI 退出码（见 spec/bytecode.md §6）。"""

    exit_code = 1

    def __init__(self, message: str, line: int | None = None, col: int | None = None):
        self.message = message
        self.line = line
        self.col = col
        super().__init__(message)

    @property
    def location(self) -> str:
        if self.line is None:
            return ""
        if self.col is None:
            return f"第 {self.line} 行"
        return f"第 {self.line} 行第 {self.col} 列"

    def __str__(self) -> str:
        loc = self.location
        return f"{loc}：{self.message}" if loc else self.message


class HJNotImplemented(HJError):
    """语法合法、语义暂不支持的构造（当前只有 断/续）。"""


class HJDecodeError(HJError):
    """字节码译码失败。"""


class HJLexiconError(HJError):
    """词典或补丁文件本身有问题（格式、指纹、冲突）。"""


class HJNoSense(HJError):
    """某字形在指定槽位没有任何可用义项。"""


class HJAmbiguous(HJError):
    """某字形在指定槽位有多个义项——违反"语境唯一化"，必须由源码或补丁消除。"""

    candidates: list = []


class HJVMError(HJError):
    """运行时错误。"""

    exit_code = 3
