"""汉界（HanJie）：汉字原生的编译—执行链路。

公开入口：
    hj.api.compile_text / run_text      —— 源码 → 字节码 → 输出
    hj.asm.assemble / disassemble       —— 汇编/反汇编
    hj.vm.VM                            —— 模拟器
"""

from __future__ import annotations

__version__ = "0.1.0"
