"""生成「Python 汉化词法总表 v4」：在用户改过的 v3 上插入「中文翻译」与「关联」两列。

    python tools/make_py_zh_lexicon_v4.py

原则：v3 是用户手改过的底稿，v4 **只在它上面加列**，不改任何既有单元格；
      母集/子分类沿用原顺序与合并结构，严重度配色沿用。
"""

from __future__ import annotations

import builtins
import collections
import inspect
import sys
from pathlib import Path

import openpyxl
from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))

import make_py_zh_lexicon as B  # noqa: E402
import make_py_zh_lexicon_v3 as V3  # noqa: E402

SRC = ROOT / "build/reports/Python汉化词法总表-v3.xlsx"
OUT = ROOT / "build/reports/Python汉化词法总表-v4.xlsx"

HEADER = ["母集", "子分类", "名称", "中文翻译", "种类", "说明", "关联",
          "命令词", "提示词", "限定词", "状态", "严重度", "红字评审", "建议", "备注问题", "来源"]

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

# ---------------------------------------------------------------- 中文翻译
TRANS: dict[str, str] = {
    "123": "整数", "1.5": "浮点", "1j": "虚数", "1_230_456_789": "整数",
    'abcdefghijklnmopqrstuvwxyz': "小写字母表", 'ABCDEFGHIJKLNMOPQRSTUVWXYZ': "大写字母表",
    '"..."': "字符串", 'r"..."': "原始字符串", 'f"..."': "格式化字符串", 'b"..."': "字节串",
    "\\n \\t \\\\": "转义序列", "[ ]": "列表", "( )": "元组", "{k: v}": "字典", "{x, y}": "集合",
    "None": "空值", "True": "真", "False": "假", "...": "省略号",
    "+": "加号", "-": "减号", "*": "乘号", "/": "除号", "//": "整除号", "%": "百分号",
    "**": "幂号", "@": "矩阵乘号", "<": "小于号", ">": "大于号", "<=": "小于等于号",
    ">=": "大于等于号", "==": "等于号", "!=": "不等于号", "&": "按位与", "|": "按位或",
    "^": "按位异或", "~": "按位取反", "<<": "左移", ">>": "右移", "=": "赋值号",
    ":=": "海象运算符", "+=": "累加赋值", "-=": "累减赋值", "*=": "累乘赋值",
    "/=": "累除赋值", "//=": "累整除赋值", "%=": "累余赋值", "**=": "累幂赋值",
    "&=": "累位与赋值", "|=": "累位或赋值", "^=": "累位异或赋值", "<<=": "累左移赋值",
    ">>=": "累右移赋值", "@=": "累矩乘赋值",
    "(": "左圆括号", ")": "右圆括号", "[": "左方括号", "]": "右方括号", "{": "左花括号",
    "}": "右花括号", ",": "逗号", ":": "冒号", ";": "分号", ".": "点号", "->": "箭头",
    "\\": "续行符", "#": "注释符", "缩进": "缩进", "空行": "空行",
    "def": "定义", "return": "返回", "lambda": "匿名函数", "class": "类", "if": "如果",
    "elif": "否则如果", "else": "否则", "while": "当", "for": "遍历", "break": "跳出",
    "continue": "继续", "try": "尝试", "except": "捕获", "finally": "收尾", "raise": "抛出",
    "assert": "断言", "import": "导入", "from": "来自", "as": "作为", "global": "全局",
    "nonlocal": "非局部", "del": "删除", "with": "上下文", "yield": "产出", "async": "异步",
    "await": "等待", "pass": "空语句", "in": "成员测试", "is": "同一性", "and": "逻辑与",
    "or": "逻辑或", "not": "逻辑非",
    "match": "模式匹配", "case": "模式分支", "type": "类型别名", "_": "占位符",
    "Local": "局部作用域", "Enclosing": "外层作用域", "global_": "全局作用域",
    "Built-in": "内建作用域",
    "len": "长度", "print": "打印", "input": "读入", "open": "打开", "range": "区间",
    "list": "列表", "tuple": "元组", "dict": "字典", "set": "集合", "str": "字符串",
    "int": "整数", "float": "浮点", "bool": "布尔", "bytes": "字节串", "sorted": "排序",
    "reversed": "反转", "enumerate": "枚举", "zip": "拉链", "map": "映射", "filter": "筛选",
    "sum": "求和", "min": "最小", "max": "最大", "abs": "绝对值", "round": "舍入",
    "type": "类型", "isinstance": "是实例", "issubclass": "是子类", "hasattr": "有属性",
    "getattr": "取属性", "setattr": "设属性", "delattr": "删属性", "dir": "成员表",
    "id": "标识", "hash": "散列", "iter": "迭代器", "next": "下一项", "all": "全真",
    "any": "任一真", "chr": "字符", "ord": "码位", "hex": "十六进制", "oct": "八进制",
    "bin": "二进制", "pow": "幂", "divmod": "商余", "callable": "可调用", "vars": "变量表",
    "globals": "全局表", "locals": "局部表", "repr": "表示", "format": "格式化",
    "help": "帮助", "eval": "求值", "exec": "执行", "compile": "编译",
    "ValueError": "值错误", "TypeError": "类型错误", "KeyError": "键错误",
    "IndexError": "索引错误", "AttributeError": "属性错误", "NameError": "名称错误",
    "ZeroDivisionError": "零除错误", "RuntimeError": "运行时错误", "StopIteration": "停止迭代",
    "Exception": "异常", "BaseException": "基异常", "OSError": "系统错误",
    "FileNotFoundError": "文件未找到", "ImportError": "导入错误", "AssertionError": "断言错误",
    "__init__": "初始化", "__new__": "创建", "__del__": "销毁", "__repr__": "表示",
    "__str__": "文本", "__len__": "长度", "__iter__": "迭代", "__next__": "下一项",
    "__eq__": "相等", "__lt__": "小于", "__add__": "加法", "__sub__": "减法",
    "__mul__": "乘法", "__truediv__": "真除", "__floordiv__": "整除", "__mod__": "取余",
    "__pow__": "幂", "__call__": "调用", "__enter__": "进入", "__exit__": "退出",
    "math": "数学", "os": "系统", "sys": "运行时", "json": "JSON", "re": "正则",
    "time": "时间", "datetime": "日期时间", "random": "随机", "collections": "容器",
    "itertools": "迭代工具", "functools": "函数工具", "pathlib": "路径", "io": "输入输出",
    "typing": "类型标注", "dataclasses": "数据类", "enum": "枚举", "logging": "日志",
    "subprocess": "子进程", "threading": "线程", "asyncio": "异步", "socket": "套接字",
}

# ---------------------------------------------------------------- 关联
# 值格式：词（中文功能）用、分隔
RELATED: dict[str, str] = {
    "if": "elif（否则如果）、else（否则）、bool（布尔真值）、Compare（比较）、not（逻辑非）、and（逻辑与）、or（逻辑或）",
    "elif": "if（如果）、else（否则）、Compare（比较）",
    "else": "if（如果）、elif（否则如果）、for（循环正常结束）、while（循环正常结束）、try（异常）",
    "for": "in（成员测试）、range（整数区间）、iter（迭代器）、next（下一项）、enumerate（带下标）、zip（并行迭代）、break（跳出）、continue（继续）、else（正常结束）、推导式（表达式生成）",
    "while": "break（跳出）、continue（继续）、else（正常结束）、条件表达式（真值判断）",
    "break": "for（遍历）、while（循环）、continue（继续）、else（循环正常结束）",
    "continue": "for（遍历）、while（循环）、break（跳出）、else（循环正常结束）",
    "def": "return（返回）、参数（形参绑定）、lambda（匿名函数）、装饰器（函数变换）、yield（生成器）、*args（可变位置参数）、**kwargs（可变关键字参数）",
    "return": "def（函数）、yield（生成器）、None（空返回值）",
    "lambda": "def（函数）、表达式（单表达式体）、map（映射）、filter（筛选）、sorted（排序键）",
    "class": "object（根类）、__init__（初始化）、super（父类代理）、@property（属性）、classmethod（类方法）、staticmethod（静态方法）、__mro__（方法解析顺序）",
    "yield": "生成器（惰性求值）、next（下一项）、send（传值）、yield from（委托）、__iter__（迭代协议）",
    "raise": "try（尝试）、except（捕获）、finally（收尾）、AssertionError（断言失败）、异常链（__cause__）",
    "try": "except（捕获）、else（未出错）、finally（收尾）、with（上下文管理）、异常（Exception）",
    "except": "try（尝试）、raise（抛出）、as（绑定异常名）、finally（收尾）、异常层级（基类捕获）",
    "finally": "try（尝试）、except（捕获）、return（返回前执行）、with（__exit__）",
    "with": "__enter__（进入）、__exit__（退出）、contextlib（上下文工具）、open（文件）、锁（同步）",
    "import": "from（来自）、as（作为）、__import__（动态导入）、importlib（导入机制）、模块（命名空间）",
    "from": "import（导入）、as（作为）、相对导入（.）、__all__（导出列表）",
    "as": "import（导入）、except（捕获异常）、with（上下文）、绑定（名字绑定）",
    "global": "nonlocal（非局部）、作用域（LEGB）、模块级（名字空间）",
    "nonlocal": "global（全局）、闭包（外层函数）、作用域（LEGB）",
    "del": "引用计数（回收）、__del__（销毁）、None（解绑）",
    "assert": "raise（抛出）、AssertionError（断言失败）、-O（优化关闭）",
    "pass": "空语句（占位）、...（省略号占位）、缩进（块结构）",
    "async": "await（等待）、asyncio（异步库）、协程（coroutine）、async for（异步遍历）、async with（异步上下文）",
    "await": "async（异步）、协程（可等待）、asyncio（事件循环）、__await__（协议）",
    "in": "for（遍历）、not in（不在）、__contains__（包含协议）",
    "is": "is not（非同一）、id（标识）、==（值相等）、None（单例）",
    "and": "or（逻辑或）、not（逻辑非）、bool（真值）、短路（求值顺序）",
    "or": "and（逻辑与）、not（逻辑非）、bool（真值）、短路（求值顺序）",
    "not": "and（逻辑与）、or（逻辑或）、bool（真值）、!=（不等）",
    "+": "__add__（加法）、__radd__（右加）、__iadd__（就地加）、+=（累加）、sum（求和）、str（拼接）",
    "-": "__sub__（减法）、__rsub__（右减）、__neg__（取负）、-=（累减）、abs（绝对值）",
    "*": "__mul__（乘法）、__rmul__（右乘）、__imul__（就地乘）、**（幂）、*= （累乘）",
    "/": "__truediv__（真除）、__rtruediv__（右真除）、//（整除）、float（结果类型）",
    "//": "__floordiv__（整除）、% （取余）、divmod（商余）、int（结果类型）",
    "%": "__mod__（取余）、//（整除）、divmod（商余）、格式化（% 占位）",
    "**": "__pow__（幂）、pow（幂函数）、math.pow（浮点幂）、右结合（求值顺序）",
    "==": "__eq__（相等）、!=（不等）、is（同一性）、__hash__（散列）",
    "!=": "__ne__（不等）、==（相等）、not（逻辑非）",
    "<": "__lt__（小于）、<=（小于等于）、sorted（排序）、比较链（链式比较）",
    ">": "__gt__（大于）、>=（大于等于）、max（最大）、比较链（链式比较）",
    "<=": "__le__（小于等于）、<（小于）、>=（大于等于）",
    ">=": "__ge__（大于等于）、>（大于）、<=（小于等于）",
    "=": "赋值语句（名字绑定）、==（相等）、:=（海象）、注解赋值（类型标注）",
    ":=": "赋值表达式（表达式内赋值）、=（赋值语句）、while（循环条件）、推导式（过滤）",
    "&": "__and__（按位与）、|（按位或）、^（按位异或）、and（逻辑与）",
    "|": "__or__（按位或）、&（按位与）、^（按位异或）、or（逻辑或）、联合类型（类型标注）",
    "^": "__xor__（按位异或）、&（按位与）、|（按位或）",
    "~": "__invert__（按位取反）、not（逻辑非）、-（取负）",
    "<<": "__lshift__（左移）、>>（右移）、进位（位运算）",
    ">>": "__rshift__（右移）、<<（左移）、floor（右移等价整除）",
    "len": " __len__（长度协议）、bool（空即假）、str（字符数）、collections（容器）",
    "print": "format（格式化）、repr（表示）、str（转字符串）、sys.stdout（标准输出）、sep/end（分隔与结尾）",
    "int": "__int__（转换）、str（字符串转整数）、float（浮点）、进制（base 参数）、bool（子类）",
    "str": "__str__（文本协议）、repr（表示）、format（格式化）、encode（编码）、join（拼接）",
    "list": "append（追加）、extend（扩展）、pop（弹出）、sort（排序）、推导式（生成）、__getitem__（下标）",
    "dict": "get（取值）、keys（键）、values（值）、items（键值）、**（解包）、defaultdict（默认值）",
    "set": "add（添加）、union（并）、intersection（交）、difference（差）、frozenset（不可变）",
    "tuple": "解包（unpacking）、命名元组（namedtuple）、不可变（immutable）",
    "range": "for（遍历）、len（长度）、list（转列表）、切片（slice）",
    "sorted": "key（排序键）、reverse（反序）、list.sort（就地排序）、lambda（键函数）",
    "enumerate": "for（遍历）、zip（并行）、start（起始下标）",
    "zip": "for（遍历）、enumerate（带下标）、dict（建字典）、strict（长度校验）",
    "map": "filter（筛选）、lambda（函数）、列表推导（等价写法）",
    "filter": "map（映射）、lambda（谓词）、列表推导（等价写法）",
    "open": "with（上下文）、read（读）、write（写）、encoding（编码）、pathlib（路径）",
    "range_": "",
    "__init__": "class（类）、__new__（创建）、self（实例）、super（父类初始化）",
    "__len__": "len（长度函数）、bool（真值）、__getitem__（下标）",
    "__iter__": "for（遍历）、iter（迭代器）、next（下一项）、生成器（yield）",
    "__eq__": "==（相等）、__hash__（散列）、__ne__（不等）",
    "__add__": "+（加号）、__radd__（右加）、__iadd__（就地加）",
    "__enter__": "with（上下文）、__exit__（退出）",
    "ValueError": "raise（抛出）、except（捕获）、try（尝试）、Exception（基类）",
    "Exception": "BaseException（基异常）、raise（抛出）、except（捕获）、try（尝试）",
    "math": "sqrt（平方根）、pi（圆周率）、floor（向下取整）、sin/cos（三角函数）、cmath（复数）",
    "json": "dumps（序列化）、loads（反序列化）、dump/load（文件）、ensure_ascii（中文转义）",
    "re": "match（匹配）、search（搜索）、findall（全找）、sub（替换）、compile（预编译）",
    "os": "path（路径）、environ（环境变量）、listdir（列目录）、mkdir（建目录）、system（命令）",
    "sys": "argv（参数）、stdout（标准输出）、path（模块路径）、exit（退出）、version（版本）",
    "datetime": "date（日期）、time（时间）、timedelta（时间差）、strftime（格式化）、timezone（时区）",
    "random": "randint（整数随机）、choice（选择）、shuffle（洗牌）、seed（种子）、uniform（浮点随机）",
    "itertools": "chain（串联）、product（笛卡尔积）、groupby（分组）、count（无限计数）、islice（切片）",
    "functools": "partial（偏函数）、lru_cache（缓存）、reduce（归约）、wraps（装饰器元信息）",
    "pathlib": "Path（路径对象）、/（拼接）、read_text（读文本）、glob（通配）、exists（存在）",
    "collections": "Counter（计数）、defaultdict（默认字典）、deque（双端队列）、namedtuple（命名元组）、OrderedDict（有序字典）",
}


def chinese_name(name: str, row: list) -> str:
    if name in TRANS:
        return TRANS[name]
    # 行结构：0 母集 1 子分类 2 名称 3 种类 4 说明 5 命令词 6 提示词 7 限定词 ...
    cmd, hint, noun = row[5], row[6], row[7]
    for cand in (noun, cmd, hint):
        if cand and len(str(cand)) <= 12:
            return str(cand)
    return str(name)


WORD_TOKEN: dict[str, str] = {}


def build_word_map(rows: list[list]) -> None:
    for row in rows:
        if row[0] == "语法构造":
            continue
        token = str(row[2])
        for field in (row[5], row[6]):
            if not field:
                continue
            for word in str(field).split("、"):
                word = word.strip()
                if word and len(word) <= 4:
                    WORD_TOKEN.setdefault(word, token)


def related(name: str, row: list) -> str:
    if name in RELATED:
        return RELATED[name]
    parent, sub = row[0], row[1]

    if parent == "语法构造":
        form = str(row[6] or "")
        hits = []
        for word, token in WORD_TOKEN.items():
            if word in form and word != token:
                hits.append(f"{token}（{word}）")
        return "、".join(dict.fromkeys(hits)) or f"{sub}（语法分类）、语法示例（见同名页）"

    if parent == "内置异常":
        cls = getattr(builtins, name, None)
        if cls is not None:
            base = cls.__mro__[1].__name__ if len(cls.__mro__) > 1 else ""
            children = [c.__name__ for c in cls.__subclasses__()][:4]
            parts = []
            if base:
                parts.append(f"{base}（基类）")
            if children:
                parts.append("、".join(f"{c}（子类）" for c in children))
            parts.append("raise（抛出）")
            parts.append("except（捕获）")
            return "、".join(parts)

    if parent == "特殊方法":
        op = dunder_op(name)
        if op:
            return f"{op}（对应运算符）、对象协议（魔术方法约定）"
        group = str(sub or "特殊方法")
        return f"{group}（分组）、对象协议（魔术方法约定）"

    if parent == "内置类型":
        return TYPE_RELATED.get(name, f"{name}（类型对象）、构造器（调用即构造）")

    if parent == "字面量":
        return LITERAL_RELATED.get(name, "字面量（值）、类型（推断）、表达式（可参与运算）")

    if parent == "分隔符":
        return SEP_RELATED.get(name, f"{sub}（分隔符）、语法形式（见说明）")

    if parent in ("作用域层级", "软关键字", "内置常量", "标识符"):
        return SMALL_RELATED.get(name, f"{sub}（概念）、见说明")

    if parent == "标准库模块":
        peers = MODULE_PEERS.get(sub, [])[:4]
        if peers:
            return "、".join(f"{p}（同类模块）" for p in peers)

    if parent == "内置函数":
        peers = FUNC_PEERS.get(sub, [])[:5]
        if peers:
            return "、".join(f"{p}（同类）" for p in peers)

    if parent == "运算符":
        d = OP_DUNDER.get(name)
        if d:
            return f"{d}（对应特殊方法）"
        if name.endswith("=") and len(name) > 1:
            base = name[:-1]
            d = OP_DUNDER.get(base)
            if d:
                return f"{d}（对应特殊方法）、{name}（就地修改）"

    note = str(row[4] or "")
    if "、" in note:
        return "、".join(f"{part}（用法）" for part in note.split("、")[:4])
    return ""


DUNDER_OP = {
    "__add__": "+", "__sub__": "-", "__mul__": "*", "__truediv__": "/",
    "__floordiv__": "//", "__mod__": "%", "__pow__": "**", "__matmul__": "@",
    "__eq__": "==", "__ne__": "!=", "__lt__": "<", "__le__": "<=", "__gt__": ">",
    "__ge__": ">=", "__and__": "&", "__or__": "|", "__xor__": "^", "__invert__": "~",
    "__lshift__": "<<", "__rshift__": ">>", "__neg__": "-（一元）", "__pos__": "+（一元）",
    "__divmod__": "divmod", "__abs__": "abs", "__contains__": "in", "__call__": "()",
}
OP_DUNDER = {v: k for k, v in DUNDER_OP.items()}

# 反射/就地变体：__radd__ → +（右操作数），__iadd__ → +=（就地）
_OP_NAMES = {
    "add": "+", "sub": "-", "mul": "*", "truediv": "/", "floordiv": "//",
    "mod": "%", "pow": "**", "matmul": "@", "divmod": "divmod",
    "lshift": "<<", "rshift": ">>", "and": "&", "or": "|", "xor": "^",
}

TYPE_RELATED = {
    "int": "__int__（转换）、__add__（加法）、str（转字符串）、bool（子类）、进制（base 参数）",
    "float": "__float__（转换）、int（截断）、round（舍入）、math（数学库）、is_integer（是否整数）",
    "complex": "real（实部）、imag（虚部）、abs（模）、cmath（复数库）",
    "bool": "int（父类）、True/False（实例）、__bool__（真值）、and/or/not（逻辑）",
    "str": "__str__（文本）、encode（编码）、format（格式化）、join（拼接）、repr（表示）",
    "bytes": "bytearray（可变）、decode（解码）、encode（编码）、b（字节串前缀）",
    "bytearray": "bytes（不可变）、append（追加）、decode（解码）、memoryview（视图）",
    "list": "append（追加）、extend（扩展）、pop（弹出）、sort（排序）、推导式（生成）",
    "tuple": "解包（unpacking）、namedtuple（命名元组）、不可变（immutable）",
    "dict": "get（取值）、keys/values/items（视图）、**（解包）、defaultdict（默认值）",
    "set": "add（添加）、union（并）、intersection（交）、frozenset（不可变）",
    "frozenset": "set（可变）、可哈希（hashable）、集合运算（并交差）",
    "range": "for（遍历）、len（长度）、list（转列表）、切片（slice）",
    "slice": "下标（subscription）、start/stop/step（三段）、切片语法（a:b:c）",
    "object": "__init__（初始化）、__class__（类型）、isinstance（判定）、继承（基类）",
    "type": "class（类）、isinstance（实例判定）、__mro__（方法解析）、元类（metaclass）",
    "memoryview": "bytes（字节）、buffer（缓冲协议）、切片（视图）、cast（重解释）",
    "property": "getter/setter/deleter（读写删）、装饰器（@property）、描述符（descriptor）",
    "staticmethod": "classmethod（类方法）、装饰器（@staticmethod）、self/cls（参数）",
    "classmethod": "staticmethod（静态方法）、cls（类参数）、装饰器（@classmethod）",
    "super": "class（类）、__mro__（解析顺序）、父类调用（协作继承）",
}

LITERAL_RELATED = {
    "123": "int（整数类型）、0x/0o/0b（其他进制）、_（数字分隔）、算术运算（+ - * //）",
    "1.5": "float（浮点类型）、e（指数写法）、round（舍入）、decimal（精确小数）",
    "1j": "complex（复数类型）、cmath（复数库）、real/imag（实虚部）",
    "1_230_456_789": "int（整数）、_（分隔符）、可读性（长数字分组）",
    'abcdefghijklnmopqrstuvwxyz': "str（字符串）、标识符（可作为名字）、isalpha（字母判定）",
    'ABCDEFGHIJKLNMOPQRSTUVWXYZ': "str（字符串）、标识符（可作为名字）、常量命名（全大写约定）",
    '"..."': "str（字符串）、转义（\\n）、repr（表示）、f-string（格式化）",
    'r"..."': "原始字符串（不转义）、正则（re）、路径（Windows 反斜杠）",
    'f"..."': "格式化字符串（内嵌表达式）、format（格式化）、{}（占位）",
    'b"..."': "bytes（字节串）、编码（ASCII）、decode（解码）",
    "\\n \\t \\\\": "转义（escape）、原始字符串（r）、repr（显示）",
    "[ ]": "list（列表）、下标（索引）、推导式（[x for x in xs]）、append（追加）",
    "( )": "tuple（元组）、分组（优先级）、调用（函数）、生成器表达式",
    "{k: v}": "dict（字典）、键值（key/value）、**（解包）、推导式（字典推导）",
    "{x, y}": "set（集合）、frozenset（不可变）、去重（唯一性）、集合运算",
    "None": "NoneType（类型）、is（单例判定）、默认返回值、Optional（类型标注）",
    "True": "bool（布尔）、1（等价整数）、if（条件）、and/or/not（逻辑）",
    "False": "bool（布尔）、0（等价整数）、if（条件）、not（逻辑非）",
    "...": "Ellipsis（对象）、切片省略（a[...]）、占位（stub）、类型标注（Tuple[int, ...]）",
}

SEP_RELATED = {
    "(": "调用（f()）、分组（优先级）、元组（(1, 2)）、生成器表达式",
    ")": "调用（f()）、分组（优先级）、元组（(1, 2)）",
    "[": "下标（xs[0]）、列表（[1, 2]）、切片（xs[1:2]）、推导式",
    "]": "下标（xs[0]）、列表（[1, 2]）、切片（xs[1:2]）",
    "{": "字典（{k: v}）、集合（{1, 2}）、f-string 占位（f\"{x}\"）",
    "}": "字典（{k: v}）、集合（{1, 2}）、f-string 占位",
    ",": "参数分隔（f(a, b)）、元组（(1, 2)）、解包（a, b = 1, 2）",
    ":": "块起始（if x:）、切片（a[1:2]）、注解（x: int）、字典键值",
    ";": "多条语句（a=1; b=2）、REPL 常用、不推荐（可读性差）",
    ".": "属性访问（obj.attr）、浮点（1.5）、相对导入（from . import）",
    "->": "返回注解（def f() -> int）、类型标注（typing）",
    "\\": "显式续行（行尾反斜杠）、括号内自动续行（更推荐）",
    "#": "注释（# 说明）、编码声明（# -*- coding -*-）、shebang（#!）",
    "缩进": "块结构（冒号后缩进）、四个空格（PEP 8）、制表符（不建议）",
    "空行": "语句分隔（顶层空行）、PEP 8（函数间两行）",
}

SMALL_RELATED = {
    "Local": "作用域（LEGB 的 L）、局部变量（函数内）、global（全局声明）",
    "Enclosing": "作用域（LEGB 的 E）、闭包（外层函数）、nonlocal（外层声明）",
    "Built-in": "作用域（LEGB 的 B）、builtins（内建名）、名字解析（查找顺序）",
    "match": "case（模式分支）、模式（pattern）、解构（destructuring）、3.10+",
    "case": "match（模式匹配）、模式（pattern）、守卫（if 条件）、通配符（_）",
    "type": "类型标注（typing）、别名（alias）、3.12+、isinstance（判定）",
    "_": "占位（忽略值）、REPL（上一结果）、国际化（gettext）、通配（match）",
    "Ellipsis": "...（字面量）、切片（a[...]）、占位（stub）",
    "NotImplemented": "NotImplementedError（异常）、__eq__（比较协议）、二元运算回退",
    "__debug__": "-O（优化开关）、assert（断言）、调试模式",
}

IDENT_RELATED = {
    "首字符": "标识符（名字）、unicode（PEP 3131）、关键字（冲突）",
    "后续字符": "标识符（名字）、数字（不可开头）、下划线（约定）",
    "大小写": "标识符（区分大小写）、命名约定（PEP 8）",
    "归一化": "unicodedata（NFKC）、标识符比较、兼容字符",
    "保留字": "keyword（关键字表）、软关键字（上下文）、名字冲突",
    "前导下划线": "私有约定（_x）、名称改写（__x）、导入（* 不导出）",
    "双下划线": "特殊方法（__x__）、名称改写（__x）、数据模型",
    "数字开头": "语法错误、标识符规则、数字字面量",
}


def dunder_op(name: str) -> str:
    if name in DUNDER_OP:
        return DUNDER_OP[name]
    body = name.strip("_")
    for prefix, mark in (("r", "右操作数"), ("i", "就地")):
        if body.startswith(prefix) and body[1:] in _OP_NAMES:
            sym = _OP_NAMES[body[1:]]
            suffix = "=" if prefix == "i" else ""
            return f"{sym}{suffix}（{mark}）"
    return ""

MODULE_PEERS = collections.defaultdict(list)
FUNC_PEERS = collections.defaultdict(list)


def build_peers(rows: list[list]) -> None:
    for row in rows:
        parent, sub, name = row[0], row[1], row[2]
        if parent == "标准库模块" and name not in MODULE_PEERS[sub]:
            MODULE_PEERS[sub].append(name)
        if parent == "内置函数" and name not in FUNC_PEERS[sub]:
            FUNC_PEERS[sub].append(name)


def load_user_rows() -> list[list]:
    ws = openpyxl.load_workbook(SRC)["总表"]
    out = []
    parent = sub = None
    for r in range(2, ws.max_row + 1):
        vals = [ws.cell(r, c).value for c in range(1, 15)]
        if all(v is None for v in vals):
            continue
        if vals[0]:
            parent = vals[0]
        else:
            vals[0] = parent
        if vals[1]:
            sub = vals[1]
        else:
            vals[1] = sub
        out.append(vals)
    return out


def build(out: Path) -> Path:
    rows = load_user_rows()
    build_peers(rows)
    build_word_map(rows)
    wb = Workbook()

    ws = wb.active
    ws.title = "说明"
    ws.column_dimensions["A"].width = 16
    ws.column_dimensions["B"].width = 108
    ws["A1"] = "Python 汉化词法总表 v4"
    ws["A1"].font = TITLE_FONT
    counts = collections.Counter(r[0] for r in rows)
    lines = [
        ("定位", "先汉化 Python，再收缩到汉界子集；本表以 Python 3.12 全表面为边界。"),
        ("v4 新增", "「中文翻译」列：该词元的通行中文译名（与汉界的命名决定分开）；"
                   "「关联」列：该词元牵涉的语法/用法/常用形式，括号内是功能说明。"),
        ("v3 保留", "v3 里你手改的所有单元格、新增行（1_230_456_789、大小写字母表等）原样保留，"
                   "v4 只加列，不改值。"),
        ("着色", "整行底色：红=高（会直接翻错）、橙=中（语义可疑）、黄=低（措辞可商量）；"
                "母集/子分类是合并列，无法逐行变色，故着色从 C 列开始。"),
        ("分类", "、".join(f"{k}（{v}）" for k, v in counts.items())),
    ]
    r = 3
    for k, v in lines:
        ws.cell(row=r, column=1, value=k).font = Font(bold=True)
        cell = ws.cell(row=r, column=2, value=v)
        cell.alignment = Alignment(wrap_text=True, vertical="top")
        r += 1

    ws2 = wb.create_sheet("总表")
    ws2.append(HEADER)
    for c in range(1, len(HEADER) + 1):
        cell = ws2.cell(1, c)
        cell.fill = HEAD_FILL
        cell.font = HEAD_FONT
        cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
    ws2.freeze_panes = "A2"

    for idx, row in enumerate(rows, start=2):
        parent, sub, name, kind, sense, cmd, hint, noun = row[:8]
        status, level, review, advice, note, source = row[8:14]
        ws2.append([parent, sub, name, chinese_name(name, row), kind, sense,
                    related(name, row), cmd, hint, noun, status, level, review,
                    advice, note, source])

    # 合并母集/子分类
    i = 0
    while i < len(rows):
        j = i
        while j + 1 < len(rows) and rows[j + 1][0] == rows[i][0]:
            j += 1
        top, bottom = i + 2, j + 2
        if bottom > top:
            ws2.merge_cells(start_row=top, start_column=1, end_row=bottom, end_column=1)
        k = i
        while k <= j:
            m = k
            while m + 1 <= j and rows[m + 1][1] == rows[k][1]:
                m += 1
            if m > k:
                ws2.merge_cells(start_row=k + 2, start_column=2, end_row=m + 2, end_column=2)
            k = m + 1
        i = j + 1
    for rr in range(2, ws2.max_row + 1):
        for c in (1, 2):
            cell = ws2.cell(rr, c)
            cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
            if c == 1:
                cell.font = Font(bold=True, size=11)

    # 着色（合并后再涂，避开 A/B 合并列）
    for idx, row in enumerate(rows, start=2):
        level = row[9]
        fill = SEV_FILL.get(level)
        if fill:
            for c in range(3, len(HEADER) + 1):
                ws2.cell(idx, c).fill = fill

    for rr in range(2, ws2.max_row + 1):
        for c in range(1, len(HEADER) + 1):
            cell = ws2.cell(rr, c)
            cell.border = BORDER
            if c in (6, 7, 13, 15):
                cell.alignment = Alignment(vertical="top", wrap_text=True)
    for col, w in {"A": 12, "B": 12, "C": 20, "D": 12, "E": 9, "F": 28, "G": 44,
                   "H": 10, "I": 14, "J": 12, "K": 7, "L": 7, "M": 30, "N": 10,
                   "O": 28, "P": 8}.items():
        ws2.column_dimensions[col].width = w

    # 语法示例 / 标准库API / 修订对照
    ws3 = wb.create_sheet("语法示例")
    ws3.append(["子分类", "构造", "汉化形态", "示例", "文档"])
    for c in range(1, 6):
        ws3.cell(1, c).fill = HEAD_FILL
        ws3.cell(1, c).font = HEAD_FONT
    for sub, name, form, _desc, example, doc in V3.SYNTAX:
        ws3.append([sub, name, form, example, f"https://docs.python.org/3/reference/{doc}.html"])

    ws4 = wb.create_sheet("标准库API")
    ws4.append(["模块", "名称", "类型", "说明（docstring 首行）"])
    for c in range(1, 5):
        ws4.cell(1, c).fill = HEAD_FILL
        ws4.cell(1, c).font = HEAD_FONT
    for mod_name in ["math", "os", "sys", "json", "re", "time", "datetime", "random",
                     "collections", "itertools", "functools", "pathlib"]:
        try:
            mod = __import__(mod_name)
        except Exception:
            continue
        for name in sorted(dir(mod)):
            if name.startswith("_"):
                continue
            obj = getattr(mod, name)
            kind = ("函数" if inspect.isbuiltin(obj) or inspect.isfunction(obj)
                    else "类" if inspect.isclass(obj)
                    else "模块" if inspect.ismodule(obj) else "常量")
            doc = (inspect.getdoc(obj) or "").splitlines()
            ws4.append([mod_name, name, kind, (doc[0] if doc else "")[:120]])

    ws5 = wb.create_sheet("修订对照")
    ws5.append(["token", "原方案", "红字", "差异", "严重度", "评审"])
    for c in range(1, 7):
        ws5.cell(1, c).fill = HEAD_FILL
        ws5.cell(1, c).font = HEAD_FONT
    flags = {t: (lv, msg) for t, lv, msg in B.FLAGS}
    base_rows = {r[2]: r for r in B.rows()}
    for token, (word, _extra) in B.RED.items():
        old = base_rows.get(token)
        old_word = (old[5] or old[7]) if old else ""
        lv, msg = flags.get(token, ("", ""))
        ws5.append([token, old_word, word, "改" if old_word != word else "同", lv, msg])

    # 待定
    ws6 = wb.create_sheet("待定")
    ws6.append(["母集", "子分类", "名称", "中文翻译", "说明"])
    for c in range(1, 6):
        ws6.cell(1, c).fill = HEAD_FILL
        ws6.cell(1, c).font = HEAD_FONT
    for row in rows:
        if row[8] == "待定":
            ws6.append([row[0], row[1], row[2], chinese_name(row[2], row), row[4]])
    for col, w in {"A": 14, "B": 12, "C": 24, "D": 12, "E": 50}.items():
        ws6.column_dimensions[col].width = w

    out.parent.mkdir(parents=True, exist_ok=True)
    fixed = B.force_text(wb)
    wb.save(out)
    if fixed:
        print(f"修正 {fixed} 个「=」开头被误当公式的单元格")
    return out


def main() -> int:
    out = build(OUT)
    print(f"写出 {out}")
    print(f"行数 {len(load_user_rows())}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
