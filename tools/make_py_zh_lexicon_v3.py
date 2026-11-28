"""生成「Python 汉化词法总表 v3」：v2 的基础上补齐语法构造、特殊方法与标准库模块。

    python tools/make_py_zh_lexicon_v3.py

与 v2 的差别：
  - 新增母集「语法构造」（语句/表达式/推导式等，含可编译示例）；
  - 特殊方法从 47 条扩到文档全集；
  - 新增母集「标准库模块」（sys.stdlib_module_names 全集）；
  - 总表列改为：母集/子分类/名称/种类/说明/命令词/提示词/限定词/严重度/红字评审/建议/备注问题/来源；
  - 整行按严重度着色：红 > 橙 > 黄。
"""

from __future__ import annotations

import builtins
import importlib.util
import inspect
import json
import os
import sys
from pathlib import Path

from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
sys.path.insert(0, str(ROOT / "src"))

import make_py_zh_lexicon as B  # noqa: E402

OUT = Path(os.environ.get("HJ_ZH_OUT", str(ROOT / "build/reports/Python汉化词法总表-v3.xlsx")))

HEAD_FILL = PatternFill("solid", fgColor="1F4E78")
HEAD_FONT = Font(bold=True, color="FFFFFF", size=10.5)
TITLE_FONT = Font(bold=True, size=15)
SEV_FILL = {
    "高": PatternFill("solid", fgColor="FFC7CE"),
    "中": PatternFill("solid", fgColor="FFCC99"),
    "低": PatternFill("solid", fgColor="FFFF99"),
}
THIN = Side(style="thin", color="BFBFBF")
BORDER = Border(left=THIN, right=THIN, top=THIN, bottom=THIN)

HEADER = ["母集", "子分类", "名称", "种类", "说明", "命令词", "提示词", "限定词",
          "状态", "严重度", "红字评审", "建议", "备注问题", "来源"]

SOURCE_BY_PARENT = {
    "语法构造": "文档",
    "标准库模块": "内省",
    "内置函数": "内省",
    "内置类型": "内省",
    "内置异常": "内省",
    "内置常量": "内省",
    "特殊方法": "内省",
}


# ---------------------------------------------------------------- 语法构造
# (子分类, 名称, 汉化形态, 说明, 示例, 文档)
SYNTAX: list[tuple[str, str, str, str, str, str]] = [
    ("简单语句", "表达式语句", "表达式", "求值后丢弃结果，常用于函数调用", "f(1)", "simple_stmts"),
    ("简单语句", "简单赋值", "变量 赋 表达式", "首次赋值即声明", "x = 1", "assignment"),
    ("简单语句", "链式赋值", "甲 赋 乙 赋 表达式", "同一个值赋给多个名字", "a = b = 0", "assignment"),
    ("简单语句", "解包赋值", "甲, 乙 赋 表达式", "按位置拆开可迭代对象", "a, b = 1, 2", "assignment"),
    ("简单语句", "星号解包赋值", "甲, *余 赋 表达式", "带星号的名字收集剩余元素", "a, *rest = [1, 2, 3]", "assignment"),
    ("简单语句", "增强赋值", "变量 累加 表达式", "就地修改，等价于 x = x + y 的语义", "x += 1", "augmented"),
    ("简单语句", "注解赋值", "变量 冒号 类型 赋 表达式", "附类型标注，运行时不强制", "x: int = 1", "annassign"),
    ("简单语句", "断言", "断言 条件", "条件为假时抛 AssertionError", "assert x > 0", "assert"),
    ("简单语句", "空语句", "空过", "占位，编译为空操作", "pass", "pass"),
    ("简单语句", "删除", "删除 名字", "解除名字绑定", "del x", "del"),
    ("简单语句", "返回", "返回 表达式", "结束函数并带回值", "def f():\n    return x + 1", "return"),
    ("简单语句", "产出", "从文 表达式", "生成器产出一个值并挂起", "def g():\n    yield x", "yield"),
    ("简单语句", "产出并委托", "从文 自 表达式", "把迭代委托给子生成器", "def g():\n    yield from xs", "yield"),
    ("简单语句", "抛出", "报告 异常", "显式抛异常", "raise ValueError('x')", "raise"),
    ("简单语句", "跳出", "舍离", "离开最近一层循环", "for i in range(3):\n    break", "break"),
    ("简单语句", "下一轮", "跳转", "跳过本轮剩余语句", "for i in range(3):\n    continue", "continue"),
    ("简单语句", "导入模块", "领域 模块", "导入模块并绑定名字", "import math", "import"),
    ("简单语句", "导入名字", "导入 名字 自 模块", "只导入指定名字", "from math import pi", "import"),
    ("简单语句", "导入别名", "导入 模块 作为 别名", "导入时改名", "import numpy as np", "import"),
    ("简单语句", "全局声明", "区域 名字", "声明名字属于模块级", "global counter", "global"),
    ("简单语句", "外层声明", "指域 名字", "声明名字属于外层函数", "def outer():\n    x = 1\n    def inner():\n        nonlocal x", "nonlocal"),
    ("简单语句", "类型别名语句", "类型 别名 赋 类型", "3.12 的软关键字写法", "type Vec = list[float]", "type"),
    ("复合语句", "条件", "条件 表达式 冒号 块", "真值分支", "if x > 0:\n    print(x)", "if"),
    ("复合语句", "多路条件", "否则 条件 表达式 冒号 块", "前一分支不成立时再判", "if x > 0:\n    pass\nelif x == 0:\n    pass", "if"),
    ("复合语句", "否则分支", "若则 冒号 块", "所有条件都不成立时执行", "if x:\n    pass\nelse:\n    pass", "if"),
    ("复合语句", "条件循环", "循环 表达式 冒号 块", "条件成立时重复；可带 else", "while x:\n    x -= 1", "while"),
    ("复合语句", "遍历循环", "目标 变量 在 可迭代 冒号 块", "遍历可迭代对象；可带 else", "for x in xs:\n    print(x)", "for"),
    ("复合语句", "循环否则", "目标 … 否则 冒号 块", "未触发 break 时执行", "for x in xs:\n    pass\nelse:\n    print('done')", "for"),
    ("复合语句", "尝试", "测试 冒号 块", "保护块", "try:\n    f()\nexcept ValueError:\n    pass", "try"),
    ("复合语句", "捕获", "上报 异常类型 作为 名 冒号 块", "捕获并处理异常", "try:\n    f()\nexcept ValueError as e:\n    pass", "try"),
    ("复合语句", "尝试否则", "否则 冒号 块", "try 未抛异常时执行", "try:\n    f()\nexcept ValueError:\n    pass\nelse:\n    pass", "try"),
    ("复合语句", "收尾", "尾文 冒号 块", "无论如何都执行", "try:\n    f()\nfinally:\n    close()", "try"),
    ("复合语句", "附带", "行文 表达式 作为 名 冒号 块", "上下文管理，进入/退出调用 __enter__/__exit__", "with open(p) as f:\n    pass", "with"),
    ("复合语句", "函数定义", "函数 名 括号 参数 冒号 块", "定义函数", "def f(x):\n    return x", "def"),
    ("复合语句", "类定义", "别名 名 冒号 块", "定义类", "class C:\n    pass", "class"),
    ("复合语句", "装饰器", "注解 表达式", "把函数/类传给装饰器", "@dec\ndef f():\n    pass", "decorators"),
    ("复合语句", "异步函数", "排名 函数 名 括号 冒号 块", "定义协程函数", "async def f():\n    await g()", "async"),
    ("复合语句", "异步遍历", "排名 目标 变量 在 异步可迭代 冒号 块", "异步 for", "async def g():\n    async for x in aiter:\n        pass", "async"),
    ("复合语句", "异步附带", "排名 行文 表达式 冒号 块", "异步 with", "async def g():\n    async with lock:\n        pass", "async"),
    ("复合语句", "模式匹配", "匹配 表达式 冒号", "结构化模式匹配入口", "match x:\n    case 0:\n        pass", "match"),
    ("复合语句", "模式分支", "分支 模式 冒号 块", "match 的一个分支", "match x:\n    case [a, b]:\n        pass", "match"),
    ("表达式", "条件表达式", "甲 条件 乙 若则 丙", "单行 if-else，返回其一", "y = 1 if x else 2", "conditional"),
    ("表达式", "匿名函数", "表义 参数 冒号 表达式", "无名字的函数对象", "f = lambda x: x + 1", "lambda"),
    ("表达式", "布尔运算", "先判 / 再判 / 取反", "短路求值，返回操作数本身", "x and y or z", "boolean"),
    ("表达式", "比较链", "甲 小 乙 小等 丙", "链式比较等价于两两比较之与", "0 < x <= 10", "comparisons"),
    ("表达式", "调用", "可调用 括号 实参 括号", "调用函数或可调用对象", "f(1, 2, key=3)", "calls"),
    ("表达式", "参数解包", "星号 / 双星号 实参", "把序列/映射拆成位置/关键字实参", "f(*xs, **kw)", "calls"),
    ("表达式", "切片", "对象 方括号 起 冒号 止 冒号 步", "取子序列或子视图", "xs[1:5:2]", "subscriptions"),
    ("表达式", "属性访问", "对象 点 属性", "取属性", "obj.attr", "attribute"),
    ("表达式", "赋值表达式", "绑定 名", "在表达式里赋值（海象）", "if (n := len(xs)) > 0:\n    pass", "assignment-expressions"),
    ("表达式", "等待", "等待 可等待对象", "挂起协程直到结果就绪", "async def f():\n    await coro()", "await"),
    ("推导式", "列表推导", "方括号 表达式 目标 变量 在 可迭代 方括号", "生成列表", "[x * 2 for x in xs]", "comprehensions"),
    ("推导式", "集合推导", "花括号 表达式 目标 …", "生成集合", "{x for x in xs}", "comprehensions"),
    ("推导式", "字典推导", "花括号 键 冒号 值 目标 …", "生成字典", "{k: v for k, v in d.items()}", "comprehensions"),
    ("推导式", "生成器表达式", "圆括号 表达式 目标 …", "惰性生成，不建列表", "(x for x in xs)", "generator-expressions"),
    ("推导式", "推导式条件", "目标 … 条件 条件", "过滤元素", "[x for x in xs if x > 0]", "comprehensions"),
    ("模块结构", "模块文档字符串", "三引号字符串", "模块/函数/类的第一句说明", '"""说明"""', "docstrings"),
    ("模块结构", "编码声明", "注释 编码 冒号 编码名", "仅前两行有效", "# -*- coding: utf-8 -*-", "source-encoding"),
    ("模块结构", "主模块判断", "若 名 等 主模块名 冒号", "脚本入口惯用法", "if __name__ == '__main__':\n    main()", "module-main"),
    ("模块结构", "相对导入", "自 点 模块 导入 名", "包内相对导入", "from . import util", "import"),
    ("模块结构", "未来导入", "自 未来 导入 特性", "启用未来版本语义", "from __future__ import annotations", "future"),
]

# ---------------------------------------------------------------- 特殊方法补充
DUNDER_EXTRA: list[tuple[str, str, str, str]] = [
    # (分组, 名称, 中文释义, 返回)
    ("算术反射", "__radd__", "右加法（左操作数不支持时）", "对象"),
    ("算术反射", "__rsub__", "右减法", "对象"),
    ("算术反射", "__rmul__", "右乘法", "对象"),
    ("算术反射", "__rtruediv__", "右真除", "对象"),
    ("算术反射", "__rfloordiv__", "右整除", "对象"),
    ("算术反射", "__rmod__", "右取余", "对象"),
    ("算术反射", "__rpow__", "右幂", "对象"),
    ("算术反射", "__rmatmul__", "右矩阵乘", "对象"),
    ("算术反射", "__rdivmod__", "右商余", "元组"),
    ("算术反射", "__rlshift__", "右左移", "对象"),
    ("算术反射", "__rrshift__", "右右移", "对象"),
    ("算术反射", "__rand__", "右按位与", "对象"),
    ("算术反射", "__ror__", "右按位或", "对象"),
    ("算术反射", "__rxor__", "右按位异或", "对象"),
    ("算术就地", "__iadd__", "就地加", "对象"),
    ("算术就地", "__isub__", "就地减", "对象"),
    ("算术就地", "__imul__", "就地乘", "对象"),
    ("算术就地", "__itruediv__", "就地真除", "对象"),
    ("算术就地", "__ifloordiv__", "就地整除", "对象"),
    ("算术就地", "__imod__", "就地取余", "对象"),
    ("算术就地", "__ipow__", "就地幂", "对象"),
    ("算术就地", "__imatmul__", "就地矩阵乘", "对象"),
    ("算术就地", "__ilshift__", "就地左移", "对象"),
    ("算术就地", "__irshift__", "就地右移", "对象"),
    ("算术就地", "__iand__", "就地按位与", "对象"),
    ("算术就地", "__ior__", "就地按位或", "对象"),
    ("算术就地", "__ixor__", "就地按位异或", "对象"),
    ("算术", "__matmul__", "矩阵乘", "对象"),
    ("算术", "__divmod__", "商与余", "元组"),
    ("转换", "__int__", "转整数", "整数"),
    ("转换", "__float__", "转浮点", "浮点"),
    ("转换", "__complex__", "转复数", "复数"),
    ("转换", "__index__", "取整数索引", "整数"),
    ("转换", "__trunc__", "截断取整", "整数"),
    ("转换", "__floor__", "向下取整", "整数"),
    ("转换", "__ceil__", "向上取整", "整数"),
    ("转换", "__round__", "舍入", "整数"),
    ("容器扩展", "__reversed__", "反向迭代", "迭代器"),
    ("容器扩展", "__missing__", "字典缺键时的兜底", "对象"),
    ("容器扩展", "__length_hint__", "长度提示（给 list() 预分配）", "整数"),
    ("属性", "__getattribute__", "所有属性访问的总入口", "对象"),
    ("属性", "__dir__", "列出可用属性名", "列表"),
    ("属性", "__delete__", "描述符删除", "空"),
    ("异步", "__await__", "可等待对象协议", "迭代器"),
    ("异步", "__aiter__", "异步迭代器", "异步迭代器"),
    ("异步", "__anext__", "异步下一项", "对象"),
    ("异步", "__aenter__", "进入异步上下文", "对象"),
    ("异步", "__aexit__", "退出异步上下文", "布尔值"),
    ("序列化", "__reduce__", "pickle 归约", "元组"),
    ("序列化", "__reduce_ex__", "带协议的归约", "元组"),
    ("序列化", "__getstate__", "取对象状态", "字典"),
    ("序列化", "__setstate__", "恢复对象状态", "空"),
    ("序列化", "__copy__", "浅拷贝", "对象"),
    ("序列化", "__deepcopy__", "深拷贝", "对象"),
    ("元编程", "__class_getitem__", "下标泛型（list[int]）", "对象"),
    ("元编程", "__mro_entries__", "基类解析改写", "元组"),
    ("元编程", "__instancecheck__", "自定义 isinstance", "布尔值"),
    ("元编程", "__subclasscheck__", "自定义 issubclass", "布尔值"),
    ("元编程", "__prepare__", "类体命名空间准备", "映射"),
    ("元编程", "__set_name__", "描述符命名回调", "空"),
    ("元编程", "__sizeof__", "对象字节数", "整数"),
    ("元编程", "__fspath__", "路径协议（os.fspath）", "字符串"),
    ("元编程", "__buffer__", "缓冲协议", "内存视图"),
    ("比较反射", "__rdivmod__", "右商余（重复保护）", "元组"),
]

# ---------------------------------------------------------------- 标准库
CATEGORY_RULES: list[tuple[str, tuple[str, ...]]] = [
    ("数学与数值", ("math", "cmath", "decimal", "fractions", "numbers", "statistics", "random", "operator")),
    ("文本处理", ("string", "re", "textwrap", "difflib", "unicodedata", "stringprep", "readline", "rlcompleter")),
    ("数据结构", ("collections", "heapq", "bisect", "array", "queue", "weakref", "copy", "types", "graphlib")),
    ("日期时间", ("time", "datetime", "calendar", "zoneinfo")),
    ("文件与路径", ("os", "io", "pathlib", "fileinput", "filecmp", "shutil", "tempfile", "glob", "fnmatch", "linecache", "stat", "statistics")),
    ("数据格式", ("json", "csv", "configparser", "netrc", "plistlib", "pickle", "marshal", "dbm", "sqlite3", "tomllib", "struct", "codecs")),
    ("并发", ("threading", "multiprocessing", "concurrent", "asyncio", "queue", "sched", "_thread")),
    ("网络", ("socket", "ssl", "select", "selectors", "asyncio", "http", "urllib", "ftplib", "smtplib", "poplib", "imaplib", "telnetlib", "socketserver", "xmlrpc", "ipaddress", "mailbox", "mimetypes", "uu", "quopri", "base64", "binascii", "hmac", "secrets")),
    ("开发工具", ("unittest", "doctest", "pdb", "profile", "pstats", "timeit", "trace", "tracemalloc", "faulthandler", "atexit", "signal", "gc", "inspect", "ast", "dis", "symtable", "token", "tokenize", "keyword", "compileall", "py_compile", "pyclbr", "tabnanny", "traceback", "warnings", "contextlib", "abc", "dataclasses", "enum", "typing", "types", "copyreg", "pprint", "reprlib")),
    ("加密", ("hashlib", "hmac", "secrets", "ssl")),
    ("压缩", ("zlib", "gzip", "bz2", "lzma", "zipfile", "tarfile", "shutil")),
    ("运行时", ("sys", "builtins", "site", "sysconfig", "platform", "errno", "ctypes", "resource", "subprocess", "runpy", "importlib", "pkgutil", "modulefinder", "venv", "zipapp")),
    ("国际化", ("gettext", "locale", "getpass")),
    ("调试与日志", ("logging", "logging.config", "logging.handlers", "warnings", "traceback", "pdb", "faulthandler", "cProfile")),
    ("数学常量", ("math",)),
]

SUMMARIES: dict[str, str] = {
    "abc": "抽象基类", "argparse": "命令行参数解析", "array": "紧凑数值数组", "ast": "抽象语法树",
    "asyncio": "异步 I/O 与事件循环", "atexit": "退出钩子", "base64": "Base64 编解码",
    "bisect": "有序列表二分", "builtins": "内建名字", "bz2": "bzip2 压缩", "calendar": "日历",
    "cmath": "复数数学", "codecs": "编解码注册表", "collections": "容器数据类型",
    "concurrent": "并发执行", "configparser": "INI 配置", "contextlib": "上下文管理器工具",
    "copy": "浅拷贝与深拷贝", "csv": "CSV 读写", "ctypes": "调用 C 动态库", "dataclasses": "数据类",
    "datetime": "日期与时间", "dbm": "键值数据库", "decimal": "十进制浮点", "difflib": "序列比较",
    "dis": "字节码反汇编", "doctest": "文档测试", "email": "邮件解析与构造", "enum": "枚举",
    "errno": "系统错误号", "faulthandler": "崩溃回溯", "fcntl": "文件锁（Unix）", "filecmp": "文件比较",
    "fileinput": "逐行读多文件", "fnmatch": "通配符匹配", "fractions": "有理数", "ftplib": "FTP 客户端",
    "functools": "高阶函数工具", "gc": "垃圾回收", "getpass": "无回显读密码", "gettext": "国际化翻译",
    "glob": "路径通配", "graphlib": "拓扑排序", "gzip": "gzip 压缩", "hashlib": "哈希算法",
    "heapq": "堆队列", "hmac": "消息认证码", "html": "HTML 转义与解析", "http": "HTTP 协议",
    "imaplib": "IMAP 客户端", "importlib": "导入机制", "inspect": "对象内省", "io": "流式 I/O",
    "ipaddress": "IP 地址", "itertools": "迭代器工具", "json": "JSON 编解码", "keyword": "关键字表",
    "linecache": "按行缓存读取", "locale": "区域设置", "logging": "日志", "lzma": "LZMA 压缩",
    "mailbox": "邮箱格式", "marshal": "Python 内部序列化", "math": "基础数学函数", "mimetypes": "扩展名与 MIME",
    "modulefinder": "依赖扫描", "multiprocessing": "多进程", "numbers": "数值抽象基类", "operator": "运算符函数形式",
    "os": "操作系统接口", "pathlib": "面向对象的路径", "pdb": "调试器", "pickle": "对象序列化",
    "pkgutil": "包工具", "platform": "平台信息", "plistlib": "plist 读写", "pprint": "美化打印",
    "profile": "性能分析", "pstats": "分析结果统计", "pty": "伪终端", "queue": "线程安全队列",
    "random": "伪随机数", "re": "正则表达式", "readline": "行编辑（GNU）", "reprlib": "受限表示",
    "resource": "资源限制（Unix）", "rlcompleter": "补全辅助", "runpy": "运行模块", "sched": "定时调度",
    "secrets": "密码学安全随机", "select": "I/O 多路复用", "selectors": "多路复用封装", "shelve": "持久化字典",
    "shlex": "shell 词法", "shutil": "高层文件操作", "signal": "信号", "site": "站点配置",
    "smtplib": "SMTP 客户端", "socket": "套接字", "socketserver": "套接字服务器框架", "sqlite3": "SQLite 数据库",
    "ssl": "TLS/SSL", "stat": "文件状态", "statistics": "统计函数", "string": "字符串常量与模板",
    "stringprep": "字符串预处理（RFC 3454）", "struct": "二进制打包", "subprocess": "子进程",
    "symtable": "符号表", "sys": "解释器运行时", "sysconfig": "构建配置", "tabnanny": "缩进检查",
    "tarfile": "tar 归档", "tempfile": "临时文件", "textwrap": "文本折行", "threading": "线程",
    "time": "时间与睡眠", "timeit": "小段计时", "token": "词法记号常量", "tokenize": "分词器",
    "tomllib": "TOML 解析", "trace": "执行跟踪", "traceback": "回溯格式化", "tracemalloc": "内存分配跟踪",
    "types": "标准类型对象", "typing": "类型标注", "unicodedata": "Unicode 数据", "unittest": "单元测试",
    "urllib": "URL 与 HTTP", "uu": "uuencode", "uuid": "UUID", "venv": "虚拟环境", "warnings": "警告控制",
    "wave": "WAV 读写", "weakref": "弱引用", "webbrowser": "浏览器控制", "zipapp": "可执行 zip",
    "zipfile": "zip 归档", "zlib": "zlib 压缩", "__future__": "未来特性导入", "zoneinfo": "时区数据库",
}


def stdlib_categories() -> dict[str, str]:
    cat: dict[str, str] = {}
    for name, members in CATEGORY_RULES:
        for m in members:
            cat.setdefault(m, name)
    return cat


MODULE_NAMES: dict[str, str] = {
    "math": "数学", "cmath": "复数数学", "random": "随机", "statistics": "统计",
    "decimal": "十进制", "fractions": "分数", "numbers": "数值", "operator": "运算符",
    "string": "字符串", "re": "正则", "textwrap": "折行", "difflib": "差异",
    "unicodedata": "Unicode 数据", "collections": "容器", "heapq": "堆", "bisect": "二分",
    "array": "数组", "queue": "队列", "weakref": "弱引用", "copy": "拷贝",
    "types": "类型对象", "graphlib": "图", "time": "时间", "datetime": "日期时间",
    "calendar": "日历", "zoneinfo": "时区", "os": "系统", "io": "输入输出",
    "pathlib": "路径", "shutil": "文件操作", "tempfile": "临时文件", "glob": "通配",
    "fileinput": "文件输入", "filecmp": "文件比较", "fnmatch": "通配匹配",
    "linecache": "行缓存", "stat": "文件状态", "json": "JSON", "csv": "CSV",
    "configparser": "配置", "tomllib": "TOML", "pickle": "序列化", "marshal": "内部序列化",
    "struct": "二进制打包", "sqlite3": "SQLite", "dbm": "键值库", "plistlib": "属性列表",
    "codecs": "编解码", "threading": "线程", "multiprocessing": "多进程",
    "concurrent": "并发", "asyncio": "异步", "sched": "调度", "socket": "套接字",
    "ssl": "加密传输", "select": "多路复用", "selectors": "多路复用", "http": "HTTP",
    "urllib": "URL", "ftplib": "FTP", "smtplib": "SMTP", "imaplib": "IMAP",
    "poplib": "POP", "ipaddress": "IP 地址", "base64": "Base64", "hmac": "消息认证",
    "secrets": "安全随机", "hashlib": "哈希", "binascii": "二进制编码", "uuid": "UUID",
    "mimetypes": "MIME", "unittest": "单元测试", "doctest": "文档测试", "pdb": "调试器",
    "timeit": "计时", "profile": "性能分析", "pstats": "统计结果", "trace": "跟踪",
    "traceback": "回溯", "warnings": "警告", "logging": "日志", "inspect": "内省",
    "ast": "语法树", "dis": "反汇编", "token": "记号", "tokenize": "分词",
    "keyword": "关键字", "symtable": "符号表", "compileall": "全量编译", "py_compile": "编译",
    "pprint": "美化打印", "reprlib": "表示", "contextlib": "上下文", "abc": "抽象基类",
    "dataclasses": "数据类", "enum": "枚举", "typing": "类型标注", "functools": "函数工具",
    "itertools": "迭代工具", "argparse": "命令行", "getopt": "选项解析", "shlex": "shell 词法",
    "cmd": "命令行框架", "readline": "行编辑", "subprocess": "子进程", "sys": "运行时",
    "builtins": "内建", "site": "站点", "sysconfig": "构建配置", "platform": "平台",
    "errno": "错误号", "ctypes": "C 调用", "resource": "资源", "runpy": "运行模块",
    "importlib": "导入机制", "pkgutil": "包工具", "venv": "虚拟环境", "zipapp": "可执行包",
    "gettext": "翻译", "locale": "区域设置", "zipfile": "ZIP", "tarfile": "TAR",
    "gzip": "GZIP", "bz2": "BZIP2", "lzma": "LZMA", "zlib": "ZLIB",
    "email": "邮件", "mailbox": "邮箱", "html": "HTML", "xml": "XML",
    "xmlrpc": "XMLRPC", "wave": "WAV", "colorsys": "颜色", "faulthandler": "崩溃回溯",
    "gc": "垃圾回收", "atexit": "退出钩子", "signal": "信号", "mmap": "内存映射",
    "__future__": "未来特性", "builtins_": "内建",
}


def stdlib_rows() -> list[tuple]:
    cat = stdlib_categories()
    rows = []
    for name in sorted(sys.stdlib_module_names):
        if name.startswith("_") and name != "__future__":
            continue
        category = cat.get(name, "其他")
        sense = SUMMARIES.get(name, "")
        noun = MODULE_NAMES.get(name, "")
        status = "建议" if noun else "待定"
        rows.append(("标准库模块", category, name, "模块", sense or "（未整理）",
                     "", "", noun, status, ""))
    return rows


def dunder_rows() -> list[tuple]:
    rows = []
    for group, name, sense, ret in DUNDER_EXTRA:
        rows.append(("特殊方法", group, name, "特殊方法", sense, "", "", sense, "建议",
                     f"返回 {ret}；双下划线名可保留 ASCII 别名"))
    return rows


def syntax_rows() -> list[tuple]:
    rows = []
    for sub, name, form, desc, _example, doc in SYNTAX:
        # 语法构造不是新词：命令词留空，中文形态放提示词
        rows.append(("语法构造", sub, name, "语法", desc, "", form, "",
                     "建议", f"示例见「语法示例」页；docs.python.org/3/reference/{doc}.html"))
    return rows


NOUN_FIX = {"match": "匹配式", "type": "类型别名", "case": "分支体"}


def apply_severity(data: list[tuple]) -> list[tuple]:
    """给每行补 严重度/评审/建议/来源，并按总表列序重排（14 列）。"""
    flags = {token: (level, msg) for token, level, msg in B.FLAGS}
    out = []
    for row in data:
        parent, sub, name, kind, sense, cmd, hint, noun, status, note = row
        noun = NOUN_FIX.get(name, noun)
        level = ""
        review = ""
        advice = ""
        if name in flags:
            level, review = flags[name]
            advice = B.SUGGEST.get(name, "")
        source = "红字" if name in B.RED else SOURCE_BY_PARENT.get(parent, "词典")
        out.append((parent, sub, name, kind, sense, cmd, hint, noun,
                    status, level, review, advice, note, source))
    return out


def build(out: Path) -> Path:
    base, _merged = B.apply_red(B.rows())
    data = base + syntax_rows() + dunder_rows() + stdlib_rows()
    data = apply_severity(data)
    wb = Workbook()

    # ---- 说明
    ws = wb.active
    ws.title = "说明"
    ws.column_dimensions["A"].width = 16
    ws.column_dimensions["B"].width = 108
    ws["A1"] = "Python 汉化词法总表 v3"
    ws["A1"].font = TITLE_FONT
    counts: dict[str, int] = {}
    for r in data:
        counts[r[0]] = counts.get(r[0], 0) + 1
    lines = [
        ("定位", "先汉化 Python，再收缩到汉界子集。以 Python 3.12 全表面为边界。"),
        ("本版新增", "语法构造（语句/表达式/推导式，含可编译示例）、特殊方法补至文档全集、"
                    "标准库模块全集；总表加「严重度/红字评审/建议/备注问题/来源」五列。"),
        ("着色", "整行底色：红=高（会直接翻错），橙=中（语义可疑），黄=低（措辞可商量）。"),
        ("三层词", "命令词=语法动作，占保留字；提示词=同义/兼容别名，不占；"
                  "限定词=一等对象名词，进标识符空间，不占。"),
        ("分类", "、".join(f"{k}（{v}）" for k, v in counts.items())),
        ("已知空洞", "标准库模块里未整理的标「待定」；语法构造只列构造，不列全部产生式。"),
    ]
    r = 3
    for k, v in lines:
        ws.cell(row=r, column=1, value=k).font = Font(bold=True)
        cell = ws.cell(row=r, column=2, value=v)
        cell.alignment = Alignment(wrap_text=True, vertical="top")
        r += 1

    # ---- 总表
    ws2 = wb.create_sheet("总表")
    ws2.append(HEADER)
    for c in range(1, len(HEADER) + 1):
        cell = ws2.cell(1, c)
        cell.fill = HEAD_FILL
        cell.font = HEAD_FONT
        cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
    ws2.freeze_panes = "A2"

    for idx, row in enumerate(data, start=2):
        ws2.append(list(row))

    # 合并母集 / 子分类
    groups = []
    i = 0
    while i < len(data):
        parent = data[i][0]
        j = i
        while j + 1 < len(data) and data[j + 1][0] == parent:
            j += 1
        groups.append((i, j))
        i = j + 1
    for gi, (i, j) in enumerate(groups):
        top, bottom = i + 2, j + 2
        if bottom > top:
            ws2.merge_cells(start_row=top, start_column=1, end_row=bottom, end_column=1)
        cell = ws2.cell(top, 1)
        cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
        cell.font = Font(bold=True, size=11)
        k = i
        while k <= j:
            sub = data[k][1]
            m = k
            while m + 1 <= j and data[m + 1][1] == sub:
                m += 1
            if m > k:
                ws2.merge_cells(start_row=k + 2, start_column=2, end_row=m + 2, end_column=2)
            ws2.cell(k + 2, 2).alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
            k = m + 1

    # 严重度整行着色必须在合并之后：合并会丢掉落单格样式。
    # A/B 是合并的母集与子分类，无法逐行变色，所以着色从 C 列开始。
    for idx, row in enumerate(data, start=2):
        level = row[9]
        fill = SEV_FILL.get(level)
        if fill is None:
            continue
        for c in range(3, len(HEADER) + 1):
            ws2.cell(idx, c).fill = fill

    for rr in range(2, ws2.max_row + 1):
        for c in range(1, len(HEADER) + 1):
            cell = ws2.cell(rr, c)
            cell.border = BORDER
            if c in (5, 11, 13):
                cell.alignment = Alignment(vertical="top", wrap_text=True)
    for col, w in {"A": 12, "B": 14, "C": 20, "D": 9, "E": 30, "F": 10, "G": 14,
                   "H": 12, "I": 8, "J": 7, "K": 34, "L": 10, "M": 30, "N": 8}.items():
        ws2.column_dimensions[col].width = w

    # ---- 语法示例
    ws3 = wb.create_sheet("语法示例")
    ws3.append(["子分类", "构造", "汉化形态", "示例", "文档"])
    for c in range(1, 6):
        ws3.cell(1, c).fill = HEAD_FILL
        ws3.cell(1, c).font = HEAD_FONT
    for sub, name, form, _desc, example, doc in SYNTAX:
        ws3.append([sub, name, form, example, f"https://docs.python.org/3/reference/{doc}.html"])
    for col, w in {"A": 12, "B": 18, "C": 40, "D": 46, "E": 56}.items():
        ws3.column_dimensions[col].width = w
    for rr in range(2, ws3.max_row + 1):
        for c in range(1, 6):
            cell = ws3.cell(rr, c)
            cell.border = BORDER
            cell.alignment = Alignment(vertical="top", wrap_text=(c in (3, 4, 5)))

    # ---- 标准库 API
    ws4 = wb.create_sheet("标准库API")
    ws4.append(["模块", "名称", "类型", "说明（docstring 首行）"])
    for c in range(1, 5):
        ws4.cell(1, c).fill = HEAD_FILL
        ws4.cell(1, c).font = HEAD_FONT
    core = ["math", "os", "sys", "json", "re", "time", "datetime", "random",
            "collections", "itertools", "functools", "pathlib"]
    for mod_name in core:
        spec = importlib.util.find_spec(mod_name)
        if spec is None:
            continue
        try:
            mod = __import__(mod_name)
        except Exception:
            continue
        for name in sorted(dir(mod)):
            if name.startswith("_"):
                continue
            obj = getattr(mod, name)
            if inspect.isfunction(obj) or inspect.isbuiltin(obj):
                kind = "函数"
            elif inspect.isclass(obj):
                kind = "类"
            elif inspect.ismodule(obj):
                kind = "模块"
            else:
                kind = "常量"
            doc = (inspect.getdoc(obj) or "").splitlines()
            summary = doc[0] if doc else ""
            ws4.append([mod_name, name, kind, summary[:120]])
    for col, w in {"A": 14, "B": 26, "C": 8, "D": 90}.items():
        ws4.column_dimensions[col].width = w

    # ---- 修订对照
    ws5 = wb.create_sheet("修订对照")
    ws5.append(["token", "原方案", "红字", "差异", "严重度", "评审"])
    for c in range(1, 7):
        ws5.cell(1, c).fill = HEAD_FILL
        ws5.cell(1, c).font = HEAD_FONT
    original = {(r[2]): r for r in B.rows()}
    flags = {token: (level, msg) for token, level, msg in B.FLAGS}
    for token, (word, _extra) in B.RED.items():
        old = original.get(token)
        old_word = (old[5] or old[7]) if old else ""
        level, msg = flags.get(token, ("", ""))
        ws5.append([token, old_word, word, "改" if old_word != word else "同", level, msg])
    for col, w in {"A": 12, "B": 14, "C": 14, "D": 8, "E": 8, "F": 56}.items():
        ws5.column_dimensions[col].width = w
    for rr in range(2, ws5.max_row + 1):
        level = ws5.cell(rr, 5).value
        if level in SEV_FILL:
            for c in range(1, 7):
                ws5.cell(rr, c).fill = SEV_FILL[level]

    # ---- 待定
    ws6 = wb.create_sheet("待定")
    ws6.append(["母集", "子分类", "名称", "说明"])
    for c in range(1, 5):
        ws6.cell(1, c).fill = HEAD_FILL
        ws6.cell(1, c).font = HEAD_FONT
    for row in data:
        if row[8] == "待定":
            ws6.append([row[0], row[1], row[2], row[4]])
    for col, w in {"A": 14, "B": 14, "C": 26, "D": 56}.items():
        ws6.column_dimensions[col].width = w

    out.parent.mkdir(parents=True, exist_ok=True)
    fixed = B.force_text(wb)
    wb.save(out)
    if fixed:
        print(f"修正 {fixed} 个以「=」开头、被误当公式的单元格")
    return out


def main() -> int:
    out = build(OUT)
    print(f"写出 {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
