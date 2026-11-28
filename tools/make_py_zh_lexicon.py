"""生成「Python 汉化词法总表」：以 Python 全表面为地基，供后续收缩到汉界子集。

    python tools/make_py_zh_lexicon.py

与 make_lexicon_v2.py 的分工：
  - v2 提案回答「汉界要不要这个词」，以汉界子集为边界；
  - 本表回答「Python 这个词汉化成什么」，以 Python 全表面为边界（关键字、运算符、
    字面量、内置类型/函数/异常、特殊方法、标识符规则），供先汉化 Python、再重构汉界。

三层词规则（见 docs/决策记录.md D15）：
  命令词 = 语法动作，占保留字；提示词 = 同义/兼容别名，不占；
  限定词 = 一等对象的名词形式，进标识符空间，不占保留字。
"""

from __future__ import annotations

import builtins
import keyword
import token
from pathlib import Path

from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "build/reports/Python汉化词法总表-v2.xlsx"

HEAD_FILL = PatternFill("solid", fgColor="1F4E78")
HEAD_FONT = Font(bold=True, color="FFFFFF", size=10.5)
TITLE_FONT = Font(bold=True, size=15)
TODO_FILL = PatternFill("solid", fgColor="FFF2CC")
GROUP_FILLS = [
    PatternFill("solid", fgColor="FFFFFF"),
    PatternFill("solid", fgColor="F2F7FB"),
]
THIN = Side(style="thin", color="BFBFBF")
BORDER = Border(left=THIN, right=THIN, top=THIN, bottom=THIN)

STATUS_LEGEND = {
    "沿用": "汉界 v1 已在用，改名前先保留",
    "建议": "本表新增的汉化名，待评审",
    "保留原文": "不汉化，维持 ASCII（多为特殊方法或极冷门名）",
    "待定": "语义未定，暂不给词",
    "不采纳": "明确不进子集",
}

# ---------------------------------------------------------------- 数据
# 行格式：母集, 子分类, 名称, 种类, 说明, 命令词, 提示词, 限定词, 状态, 备注

LITERALS = [
    ("字面量", "数值", "123", "整数", "十进制整数；支持下划线分隔", "", "", "整数", "建议", "0x/0o/0b 为前缀形式"),
    ("字面量", "数值", "1.5", "浮点", "十进制小数或指数形式", "", "", "浮点", "建议", ""),
    ("字面量", "数值", "1j", "虚数", "复数字面量", "", "", "复数", "建议", ""),
    ("字面量", "数值", "1_000_000", "数字分隔符", "下划线仅可夹在数字之间", "", "", "整数", "建议", "格式约束，不是独立 token"),
    ("字面量", "文本", '"..."', "字符串", "单双引号等价；三引号可跨行", "", "", "字符串", "建议", "r/b/f 前缀改变解释方式"),
    ("字面量", "文本", 'r"..."', "原始字符串", "反斜杠不作转义", "", "", "字符串", "保留原文", "前缀参与词法"),
    ("字面量", "文本", 'f"..."', "格式化字符串", "花括号内嵌表达式", "", "", "字符串", "待定", "内嵌表达式需要单独的子语法"),
    ("字面量", "文本", 'b"..."', "字节串", "ASCII 字节序列", "", "", "字节串", "建议", ""),
    ("字面量", "文本", "\\n \\t \\\\", "转义序列", "常用转义；\\N{名称} 与 \\uXXXX 属扩展", "", "", "字符串", "建议", ""),
    ("字面量", "容器", "[ ]", "列表字面量", "有序可变序列", "", "", "列表", "建议", ""),
    ("字面量", "容器", "( )", "元组字面量", "有序不可变序列；单元素须带逗号", "", "", "元组", "建议", ""),
    ("字面量", "容器", "{k: v}", "字典字面量", "键值映射", "", "", "字典", "建议", ""),
    ("字面量", "容器", "{x, y}", "集合字面量", "无序不重复；空集合须写 set()", "", "", "集合", "建议", ""),
    ("字面量", "常量", "None", "空值", "空对象，唯一实例", "", "空", "空值", "建议", "语法上是关键字"),
    ("字面量", "常量", "True", "布尔真", "bool 的两个实例之一", "", "真", "布尔值", "建议", "语法上是关键字"),
    ("字面量", "常量", "False", "布尔假", "bool 的两个实例之一", "", "假", "布尔值", "建议", "语法上是关键字"),
    ("字面量", "常量", "...", "省略号", "Ellipsis 的唯一实例", "", "", "省略", "建议", ""),
]

OPERATORS = [
    ("运算符", "算术", "+", "算术加", "数值相加或序列拼接", "加", "", "数值", "沿用", ""),
    ("运算符", "算术", "-", "算术减 / 一元负", "二元减法与一元取负同形", "减", "负", "数值", "沿用", ""),
    ("运算符", "算术", "*", "乘", "数值相乘或序列重复", "乘", "", "数值", "沿用", ""),
    ("运算符", "算术", "/", "真除", "结果恒为浮点", "除", "", "浮点", "沿用", "与 // 必须分开命名"),
    ("运算符", "算术", "//", "整除", "向下取整", "整除", "", "整数", "建议", "Python 与 C 的截断方向不同"),
    ("运算符", "算术", "%", "取余", "余数符号随除数（与 C 相反）", "余", "", "整数", "沿用", ""),
    ("运算符", "算术", "**", "幂", "右结合", "幂", "", "整数", "建议", ""),
    ("运算符", "算术", "@", "矩阵乘", "装饰器语法复用同一符号", "矩乘", "", "矩阵", "待定", "同形不同义，需上下文区分"),
    ("运算符", "比较", "<", "小于", "支持链式比较", "小", "", "比较", "沿用", ""),
    ("运算符", "比较", ">", "大于", "", "大", "", "比较", "沿用", ""),
    ("运算符", "比较", "<=", "小于等于", "", "小等", "", "比较", "沿用", ""),
    ("运算符", "比较", ">=", "大于等于", "", "大等", "", "比较", "沿用", ""),
    ("运算符", "比较", "==", "相等", "比较值，不比较身份", "等", "", "比较", "沿用", ""),
    ("运算符", "比较", "!=", "不等", "", "不等", "", "比较", "沿用", ""),
    ("运算符", "逻辑", "and", "逻辑与", "短路求值", "与", "", "布尔值", "建议", "词形运算符，须空格分隔"),
    ("运算符", "逻辑", "or", "逻辑或", "短路求值", "或", "", "布尔值", "建议", ""),
    ("运算符", "逻辑", "not", "逻辑非", "一元", "非", "", "布尔值", "建议", ""),
    ("运算符", "逻辑", "in", "成员测试", "可接 not 构成 not in", "在", "", "容器", "建议", ""),
    ("运算符", "逻辑", "is", "同一性测试", "比较对象身份；可接 not", "即", "", "身份", "建议", ""),
    ("运算符", "位运算", "&", "按位与", "布尔值上是非短路与", "位与", "", "位串", "建议", ""),
    ("运算符", "位运算", "|", "按位或", "", "位或", "", "位串", "建议", ""),
    ("运算符", "位运算", "^", "按位异或", "", "位异或", "", "位串", "建议", ""),
    ("运算符", "位运算", "~", "按位取反", "一元", "位非", "", "位串", "建议", ""),
    ("运算符", "位运算", "<<", "左移", "", "左移", "", "位串", "建议", ""),
    ("运算符", "位运算", ">>", "右移", "", "右移", "", "位串", "建议", ""),
    ("运算符", "赋值", "=", "赋值", "语句，不是表达式", "赋", "", "赋值", "建议", "与 == 必须分开"),
    ("运算符", "赋值", ":=", "赋值表达式", "海象运算符，可嵌在表达式里", "绑定", "", "赋值", "待定", ""),
    ("运算符", "赋值", "+=", "累加", "就地加", "累加", "", "", "建议", ""),
    ("运算符", "赋值", "-=", "累减", "", "累减", "", "", "建议", ""),
    ("运算符", "赋值", "*=", "累乘", "", "累乘", "", "", "建议", ""),
    ("运算符", "赋值", "/=", "累除", "", "累除", "", "", "建议", ""),
    ("运算符", "赋值", "//=", "累整除", "", "累整除", "", "", "建议", ""),
    ("运算符", "赋值", "%=", "累余", "", "累余", "", "", "建议", ""),
    ("运算符", "赋值", "**=", "累幂", "", "累幂", "", "", "建议", ""),
    ("运算符", "赋值", "&=", "累位与", "", "累位与", "", "", "建议", ""),
    ("运算符", "赋值", "|=", "累位或", "", "累位或", "", "", "建议", ""),
    ("运算符", "赋值", "^=", "累位异或", "", "累位异或", "", "", "建议", ""),
    ("运算符", "赋值", "<<=", "累左移", "", "累左移", "", "", "建议", ""),
    ("运算符", "赋值", ">>=", "累右移", "", "累右移", "", "", "建议", ""),
    ("运算符", "赋值", "@=", "累矩乘", "", "累矩乘", "", "", "待定", ""),
]

DELIMS = [
    ("分隔符", "括号", "(", "左圆括号", "分组、调用、元组", "左圆括号", "", "元组", "建议", ""),
    ("分隔符", "括号", ")", "右圆括号", "", "右圆括号", "", "元组", "建议", ""),
    ("分隔符", "括号", "[", "左方括号", "下标、列表", "左方括号", "", "列表", "建议", ""),
    ("分隔符", "括号", "]", "右方括号", "", "右方括号", "", "列表", "建议", ""),
    ("分隔符", "括号", "{", "左花括号", "字典/集合字面量、格式化字符串占位", "左花括号", "", "字典", "建议", ""),
    ("分隔符", "括号", "}", "右花括号", "", "右花括号", "", "字典", "建议", ""),
    ("分隔符", "连接", ",", "逗号", "参数、元素、多重赋值分隔", "逗号", "", "", "建议", ""),
    ("分隔符", "连接", ":", "冒号", "块起始、切片、注解、字典键值", "冒号", "", "块", "建议", ""),
    ("分隔符", "连接", ";", "分号", "同一行多语句", "", "", "语句", "建议", ""),
    ("分隔符", "连接", ".", "点", "属性访问、浮点、相对导入", "点", "", "属性", "建议", ""),
    ("分隔符", "连接", "->", "箭头", "函数返回值注解", "箭头", "", "注解", "建议", ""),
    ("分隔符", "连接", "\\", "续行符", "行尾显式续行", "续行", "", "语句", "建议", ""),
    ("分隔符", "连接", "#", "注释符", "至行尾", "注释", "", "注释符", "建议", ""),
    ("分隔符", "排版", "缩进", "块结构", "四个空格为一级，制表符须与空格一致", "缩进", "", "块", "建议", "语法意义，不只是排版"),
    ("分隔符", "排版", "空行", "语句分隔", "顶层空行无语法作用", "", "", "语句", "建议", ""),
]

KEYWORDS = [
    # name, sense, cmd, hint, noun, status, note
    ("关键字", "定义与返回", "def", "函数定义", "定义", "定", "函数", "沿用", "双字语句词"),
    ("关键字", "定义与返回", "return", "从函数返回值", "返回", "返", "返回值", "建议", "旧单字降为提示词"),
    ("关键字", "定义与返回", "lambda", "匿名函数", "匿名", "λ", "函数", "建议", ""),
    ("关键字", "定义与返回", "class", "类定义", "类", "", "类型对象", "建议", "命令词取单字「类」，与 def 的「定义」区分"),
    ("关键字", "条件", "if", "条件为真则执行块", "如果", "若", "条件", "建议", ""),
    ("关键字", "条件", "elif", "前面的条件都不成立时再判", "若则", "否则若", "条件", "建议", ""),
    ("关键字", "条件", "else", "所有条件都不成立时执行", "否则", "否", "条件", "建议", ""),
    ("关键字", "循环", "while", "条件成立时重复执行", "当则", "当", "循环", "建议", ""),
    ("关键字", "循环", "for", "遍历可迭代对象", "遍历", "每", "迭代", "建议", ""),
    ("关键字", "循环", "break", "立即离开最近一层循环", "舍离", "断、离", "循环", "建议", "「断舍离」族取「舍离」，断 释放回标识符"),
    ("关键字", "循环", "continue", "跳过本轮剩余部分", "继续", "续", "循环", "建议", ""),
    ("关键字", "异常", "try", "保护块", "尝试", "试", "异常", "建议", ""),
    ("关键字", "异常", "except", "捕获异常", "捕获", "除", "异常", "建议", ""),
    ("关键字", "异常", "finally", "无论如何都执行", "收尾", "终", "异常", "建议", ""),
    ("关键字", "异常", "raise", "抛出异常", "抛出", "报", "异常", "建议", ""),
    ("关键字", "异常", "assert", "断言，失败即抛异常", "断言", "判", "异常", "建议", ""),
    ("关键字", "导入", "import", "导入模块", "导入", "入", "模块", "建议", ""),
    ("关键字", "导入", "from", "从模块取名字", "来源", "自", "模块", "建议", ""),
    ("关键字", "导入", "as", "绑定别名", "作为", "别", "别名", "建议", ""),
    ("关键字", "作用域", "global", "声明为模块级", "全局", "", "作用域", "建议", ""),
    ("关键字", "作用域", "nonlocal", "声明为外层函数级", "外层", "", "作用域", "建议", ""),
    ("关键字", "对象", "del", "删除引用", "删除", "删", "引用", "建议", ""),
    ("关键字", "对象", "with", "上下文管理", "附带", "带", "上下文", "建议", "进入/退出由 __enter__/__exit__ 决定"),
    ("关键字", "对象", "yield", "产出值并挂起", "产出", "让", "协程", "建议", ""),
    ("关键字", "异步", "async", "异步定义", "异步", "", "协程", "建议", ""),
    ("关键字", "异步", "await", "等待可等待对象", "等待", "待", "协程", "建议", ""),
    ("关键字", "空语句", "pass", "占位，什么也不做", "空过", "过", "语句", "建议", ""),
]

SOFT = [
    ("软关键字", "模式匹配", "match", "只在语句开头有特殊含义", "匹配", "", "分支", "待定", "3.10+；子集外"),
    ("软关键字", "模式匹配", "case", "只在 match 块内有特殊含义", "分支", "", "分支", "待定", ""),
    ("软关键字", "类型", "type", "类型别名语句（3.12）", "类型", "", "类型", "待定", "与内置 type 同名不同槽"),
    ("软关键字", "占位", "_", "交互环境里表示上一个结果", "", "", "占位", "不采纳", ""),
]

CONSTS = [
    ("内置常量", "常量", "Ellipsis", "省略号对象", "", "", "省略", "建议", "字面量 ... 是它的唯一实例"),
    ("内置常量", "常量", "NotImplemented", "运算未实现的哨兵值", "", "", "哨兵", "建议", ""),
    ("内置常量", "常量", "__debug__", "解释器是否处于调试模式", "", "", "布尔值", "保留原文", ""),
]

TYPES = [
    ("内置类型", "数值", "int", "任意精度整数", "", "", "整数", "建议", ""),
    ("内置类型", "数值", "float", "双精度浮点", "", "", "浮点", "建议", ""),
    ("内置类型", "数值", "complex", "复数", "", "", "复数", "建议", ""),
    ("内置类型", "数值", "bool", "布尔，int 的子类", "", "", "布尔值", "建议", ""),
    ("内置类型", "文本", "str", "Unicode 字符串", "", "", "字符串", "建议", ""),
    ("内置类型", "文本", "bytes", "不可变字节串", "", "", "字节串", "建议", ""),
    ("内置类型", "文本", "bytearray", "可变字节串", "", "", "字节数组", "建议", ""),
    ("内置类型", "容器", "list", "可变有序序列", "", "", "列表", "建议", ""),
    ("内置类型", "容器", "tuple", "不可变有序序列", "", "", "元组", "建议", ""),
    ("内置类型", "容器", "dict", "插入有序的键值映射", "", "", "字典", "建议", ""),
    ("内置类型", "容器", "set", "可变无序集合", "", "", "集合", "建议", ""),
    ("内置类型", "容器", "frozenset", "不可变集合", "", "", "冻结集合", "建议", ""),
    ("内置类型", "容器", "range", "等差整数序列", "", "", "范围", "建议", ""),
    ("内置类型", "容器", "slice", "切片描述符", "", "", "切片", "建议", ""),
    ("内置类型", "对象", "object", "所有类的根", "", "", "对象", "建议", ""),
    ("内置类型", "对象", "type", "类型对象，也是元类的根", "", "", "类型", "建议", ""),
    ("内置类型", "对象", "memoryview", "内存视图", "", "", "内存视图", "建议", ""),
    ("内置类型", "对象", "property", "属性描述符", "", "", "属性", "建议", ""),
    ("内置类型", "对象", "staticmethod", "静态方法描述符", "", "", "静态方法", "建议", ""),
    ("内置类型", "对象", "classmethod", "类方法描述符", "", "", "类方法", "建议", ""),
    ("内置类型", "对象", "super", "父类代理", "", "", "父类", "建议", ""),
]

FUNCS = [
    ("内置函数", "输出输入", "print", "输出到 stdout", "", "印", "输出", "建议", "汉界 v1 是关键字「印」，Python 里是函数"),
    ("内置函数", "输出输入", "input", "从 stdin 读一行", "", "读入", "输入", "建议", ""),
    ("内置函数", "输出输入", "open", "打开文件", "", "打开", "文件", "建议", ""),
    ("内置函数", "输出输入", "format", "按格式串格式化", "", "格式化", "字符串", "建议", ""),
    ("内置函数", "输出输入", "repr", "开发者可读表示", "", "表示", "字符串", "建议", ""),
    ("内置函数", "输出输入", "ascii", "转义非 ASCII 的表示", "", "转义表示", "字符串", "建议", ""),
    ("内置函数", "数学", "abs", "绝对值", "", "绝对值", "整数", "建议", ""),
    ("内置函数", "数学", "round", "四舍六入五成双", "", "舍入", "浮点", "建议", "不是四舍五入"),
    ("内置函数", "数学", "pow", "幂，可带模", "", "幂", "整数", "建议", ""),
    ("内置函数", "数学", "divmod", "商与余", "", "商余", "元组", "建议", ""),
    ("内置函数", "数学", "sum", "求和", "", "求和", "整数", "建议", ""),
    ("内置函数", "数学", "min", "最小值", "", "最小", "整数", "建议", ""),
    ("内置函数", "数学", "max", "最大值", "", "最大", "整数", "建议", ""),
    ("内置函数", "数学", "hex", "十六进制串", "", "十六进制", "字符串", "建议", ""),
    ("内置函数", "数学", "oct", "八进制串", "", "八进制", "字符串", "建议", ""),
    ("内置函数", "数学", "bin", "二进制串", "", "二进制", "字符串", "建议", ""),
    ("内置函数", "数学", "ord", "字符 → 码位", "", "码位", "整数", "建议", ""),
    ("内置函数", "数学", "chr", "码位 → 字符", "", "字符", "字符串", "建议", ""),
    ("内置函数", "序列", "len", "元素个数", "", "长度", "整数", "建议", ""),
    ("内置函数", "序列", "sorted", "返回排序后的新列表", "", "排序", "列表", "建议", ""),
    ("内置函数", "序列", "reversed", "反向迭代器", "", "反转", "迭代器", "建议", ""),
    ("内置函数", "序列", "enumerate", "带下标的迭代", "", "枚举", "迭代器", "建议", ""),
    ("内置函数", "序列", "zip", "并行迭代", "", "拉链", "迭代器", "建议", ""),
    ("内置函数", "序列", "map", "逐元素映射", "", "映射", "迭代器", "建议", ""),
    ("内置函数", "序列", "filter", "按谓词筛选", "", "筛选", "迭代器", "建议", ""),
    ("内置函数", "序列", "iter", "取迭代器", "", "迭代器", "迭代器", "建议", ""),
    ("内置函数", "序列", "next", "取下一项", "", "下一项", "迭代器", "建议", ""),
    ("内置函数", "序列", "all", "是否全为真", "", "全真", "布尔值", "建议", ""),
    ("内置函数", "序列", "any", "是否存在真", "", "任一真", "布尔值", "建议", ""),
    ("内置函数", "序列", "list", "构造列表", "", "列表", "列表", "建议", "类型与构造器同名"),
    ("内置函数", "序列", "tuple", "构造元组", "", "元组", "元组", "建议", ""),
    ("内置函数", "序列", "dict", "构造字典", "", "字典", "字典", "建议", ""),
    ("内置函数", "序列", "set", "构造集合", "", "集合", "集合", "建议", ""),
    ("内置函数", "序列", "frozenset", "构造冻结集合", "", "冻结集合", "冻结集合", "建议", ""),
    ("内置函数", "序列", "str", "转字符串", "", "字符串", "字符串", "建议", ""),
    ("内置函数", "序列", "int", "转整数", "", "整数", "整数", "建议", ""),
    ("内置函数", "序列", "float", "转浮点", "", "浮点", "浮点", "建议", ""),
    ("内置函数", "序列", "bool", "转布尔", "", "布尔值", "布尔值", "建议", ""),
    ("内置函数", "对象", "id", "对象标识（地址）", "", "标识", "整数", "建议", ""),
    ("内置函数", "对象", "hash", "哈希值", "", "散列", "整数", "建议", ""),
    ("内置函数", "对象", "type", "取类型", "", "类型", "类型", "建议", ""),
    ("内置函数", "对象", "isinstance", "是否为某类型的实例", "", "是实例", "布尔值", "建议", ""),
    ("内置函数", "对象", "issubclass", "是否为某类的子类", "", "是子类", "布尔值", "建议", ""),
    ("内置函数", "对象", "callable", "是否可调用", "", "可调用", "布尔值", "建议", ""),
    ("内置函数", "对象", "getattr", "取属性，可给默认值", "", "取属性", "对象", "建议", ""),
    ("内置函数", "对象", "setattr", "设属性", "", "设属性", "对象", "建议", ""),
    ("内置函数", "对象", "delattr", "删属性", "", "删属性", "对象", "建议", ""),
    ("内置函数", "对象", "hasattr", "是否有属性", "", "有属性", "布尔值", "建议", ""),
    ("内置函数", "对象", "dir", "列出名字", "", "成员表", "列表", "建议", ""),
    ("内置函数", "对象", "vars", "取 __dict__", "", "变量表", "字典", "建议", ""),
    ("内置函数", "对象", "globals", "模块级名字表", "", "全局表", "字典", "建议", ""),
    ("内置函数", "对象", "locals", "当前局部名字表", "", "局部表", "字典", "建议", ""),
    ("内置函数", "对象", "__import__", "动态导入模块", "", "导入模块", "模块", "待定", ""),
    ("内置函数", "调试", "help", "交互式帮助", "", "帮助", "文本", "建议", ""),
    ("内置函数", "调试", "breakpoint", "进入调试器", "", "断点", "对象", "保留原文", ""),
    ("内置函数", "调试", "compile", "把源码编译成代码对象", "", "编译", "代码对象", "保留原文", ""),
    ("内置函数", "调试", "eval", "求值表达式", "", "求值", "对象", "待定", "安全边界需单独讨论"),
    ("内置函数", "调试", "exec", "执行语句块", "", "执行", "对象", "待定", ""),
    ("内置函数", "调试", "aiter", "取异步迭代器", "", "异步迭代器", "迭代器", "保留原文", ""),
    ("内置函数", "调试", "anext", "取异步下一项", "", "异步下一项", "迭代器", "保留原文", ""),
]

# 异常：按类继承树生成，known 里给词，其余标待定
EXC_WORDS = {
    "BaseException": ("基异常", "异常"),
    "BaseExceptionGroup": ("异常组", "异常"),
    "Exception": ("异常", "异常"),
    "ExceptionGroup": ("异常组", "异常"),
    "ArithmeticError": ("算术错误", "异常"),
    "FloatingPointError": ("浮点错误", "异常"),
    "OverflowError": ("溢出错误", "异常"),
    "ZeroDivisionError": ("零除错误", "异常"),
    "AssertionError": ("断言错误", "异常"),
    "AttributeError": ("属性错误", "异常"),
    "BufferError": ("缓冲错误", "异常"),
    "EOFError": ("文件尾错误", "异常"),
    "ImportError": ("导入错误", "异常"),
    "ModuleNotFoundError": ("模块未找到", "异常"),
    "LookupError": ("查找错误", "异常"),
    "IndexError": ("索引错误", "异常"),
    "KeyError": ("键错误", "异常"),
    "MemoryError": ("内存错误", "异常"),
    "NameError": ("名称错误", "异常"),
    "UnboundLocalError": ("未绑定局部", "异常"),
    "OSError": ("系统错误", "异常"),
    "BlockingIOError": ("阻塞错误", "异常"),
    "ChildProcessError": ("子进程错误", "异常"),
    "ConnectionError": ("连接错误", "异常"),
    "BrokenPipeError": ("管道断裂", "异常"),
    "ConnectionAbortedError": ("连接中止", "异常"),
    "ConnectionRefusedError": ("连接拒绝", "异常"),
    "ConnectionResetError": ("连接重置", "异常"),
    "FileExistsError": ("文件已存在", "异常"),
    "FileNotFoundError": ("文件未找到", "异常"),
    "InterruptedError": ("被中断", "异常"),
    "IsADirectoryError": ("是目录", "异常"),
    "NotADirectoryError": ("不是目录", "异常"),
    "PermissionError": ("权限错误", "异常"),
    "ProcessLookupError": ("进程未找到", "异常"),
    "TimeoutError": ("超时错误", "异常"),
    "ReferenceError": ("引用错误", "异常"),
    "RuntimeError": ("运行时错误", "异常"),
    "NotImplementedError": ("未实现", "异常"),
    "RecursionError": ("递归错误", "异常"),
    "StopIteration": ("停止迭代", "异常"),
    "StopAsyncIteration": ("停止异步迭代", "异常"),
    "SyntaxError": ("语法错误", "异常"),
    "IndentationError": ("缩进错误", "异常"),
    "TabError": ("制表错误", "异常"),
    "SystemError": ("系统错误", "异常"),
    "SystemExit": ("系统退出", "异常"),
    "TypeError": ("类型错误", "异常"),
    "ValueError": ("值错误", "异常"),
    "UnicodeError": ("编码错误", "异常"),
    "UnicodeDecodeError": ("解码错误", "异常"),
    "UnicodeEncodeError": ("编码错误", "异常"),
    "UnicodeTranslateError": ("转码错误", "异常"),
    "Warning": ("警告", "异常"),
    "UserWarning": ("用户警告", "异常"),
    "DeprecationWarning": ("弃用警告", "异常"),
    "PendingDeprecationWarning": ("待弃用警告", "异常"),
    "SyntaxWarning": ("语法警告", "异常"),
    "RuntimeWarning": ("运行时警告", "异常"),
    "FutureWarning": ("未来警告", "异常"),
    "ImportWarning": ("导入警告", "异常"),
    "UnicodeWarning": ("编码警告", "异常"),
    "BytesWarning": ("字节警告", "异常"),
    "ResourceWarning": ("资源警告", "异常"),
    "EncodingWarning": ("编码警告", "异常"),
}

DUNDERS = [
    ("特殊方法", "构造析构", "__init__", "实例初始化", "初始化", "初始化"),
    ("特殊方法", "构造析构", "__new__", "实例创建", "创建", "创建"),
    ("特殊方法", "构造析构", "__del__", "实例销毁", "销毁", "销毁"),
    ("特殊方法", "构造析构", "__init_subclass__", "子类初始化钩子", "", "创建"),
    ("特殊方法", "表示", "__repr__", "开发者表示", "表示", "文本"),
    ("特殊方法", "表示", "__str__", "用户可读表示", "文本", "文本"),
    ("特殊方法", "表示", "__bytes__", "字节表示", "字节表示", "字节串"),
    ("特殊方法", "表示", "__format__", "格式化", "格式化", "文本"),
    ("特殊方法", "容器", "__len__", "长度", "长度", "整数"),
    ("特殊方法", "容器", "__getitem__", "下标读取", "取下标", "对象"),
    ("特殊方法", "容器", "__setitem__", "下标写入", "设下标", "对象"),
    ("特殊方法", "容器", "__delitem__", "下标删除", "删下标", "对象"),
    ("特殊方法", "容器", "__contains__", "成员判断", "含", "布尔值"),
    ("特殊方法", "迭代", "__iter__", "取迭代器", "迭代", "迭代器"),
    ("特殊方法", "迭代", "__next__", "取下一项", "下一项", "对象"),
    ("特殊方法", "比较", "__eq__", "相等", "相等", "布尔值"),
    ("特殊方法", "比较", "__ne__", "不等", "不相等", "布尔值"),
    ("特殊方法", "比较", "__lt__", "小于", "小于", "布尔值"),
    ("特殊方法", "比较", "__le__", "小于等于", "小于等于", "布尔值"),
    ("特殊方法", "比较", "__gt__", "大于", "大于", "布尔值"),
    ("特殊方法", "比较", "__ge__", "大于等于", "大于等于", "布尔值"),
    ("特殊方法", "比较", "__hash__", "哈希值", "散列", "整数"),
    ("特殊方法", "比较", "__bool__", "真值", "真值", "布尔值"),
    ("特殊方法", "算术", "__add__", "加法", "加法", "对象"),
    ("特殊方法", "算术", "__sub__", "减法", "减法", "对象"),
    ("特殊方法", "算术", "__mul__", "乘法", "乘法", "对象"),
    ("特殊方法", "算术", "__truediv__", "真除法", "真除法", "对象"),
    ("特殊方法", "算术", "__floordiv__", "整除运算", "整除运算", "对象"),
    ("特殊方法", "算术", "__mod__", "取余数", "取余数", "对象"),
    ("特殊方法", "算术", "__pow__", "幂运算", "幂运算", "对象"),
    ("特殊方法", "算术", "__neg__", "取负", "取负", "对象"),
    ("特殊方法", "算术", "__pos__", "取正", "取正", "对象"),
    ("特殊方法", "算术", "__abs__", "绝对值", "绝对值", "对象"),
    ("特殊方法", "算术", "__invert__", "按位取反", "按位取反", "对象"),
    ("特殊方法", "位运算", "__and__", "按位与", "按位与", "对象"),
    ("特殊方法", "位运算", "__or__", "按位或", "按位或", "对象"),
    ("特殊方法", "位运算", "__xor__", "按位异或", "按位异或", "对象"),
    ("特殊方法", "位运算", "__lshift__", "左移运算", "左移运算", "对象"),
    ("特殊方法", "位运算", "__rshift__", "右移运算", "右移运算", "对象"),
    ("特殊方法", "调用", "__call__", "可调用", "调用", "对象"),
    ("特殊方法", "上下文", "__enter__", "进入上下文", "进入", "对象"),
    ("特殊方法", "上下文", "__exit__", "退出上下文", "退出", "布尔值"),
    ("特殊方法", "属性", "__getattr__", "属性缺失时兜底", "取属性", "对象"),
    ("特殊方法", "属性", "__setattr__", "设置属性", "设属性", "对象"),
    ("特殊方法", "属性", "__delattr__", "删除属性", "删属性", "对象"),
    ("特殊方法", "属性", "__get__", "描述符读取", "描述符读", "对象"),
    ("特殊方法", "属性", "__set__", "描述符写入", "描述符写", "对象"),
]

IDENT_RULES = [
    ("标识符", "命名规则", "首字符", "字母/下划线/汉字，不能是数字", "", "", "标识符", "建议", "PEP 3131 允许 Unicode 字母"),
    ("标识符", "命名规则", "后续字符", "字母/数字/下划线/汉字", "", "", "标识符", "建议", ""),
    ("标识符", "命名规则", "大小写", "区分大小写", "", "", "标识符", "建议", ""),
    ("标识符", "命名规则", "归一化", "标识符按 NFKC 归一化后比较", "", "", "标识符", "建议", ""),
    ("标识符", "命名规则", "保留字", "不能与关键字同名；软关键字在特定位置除外", "", "", "标识符", "建议", ""),
    ("标识符", "命名规则", "前导下划线", "_x 约定为内部名，__x 触发名称改写", "", "", "标识符", "建议", ""),
    ("标识符", "命名规则", "双下划线", "__x__ 约定为特殊方法/属性", "", "", "标识符", "建议", ""),
    ("标识符", "命名规则", "数字开头", "123abc 不是标识符，而是语法错误", "", "", "标识符", "建议", ""),
]


# ---------------------------------------------------------------- 生成


def _with_kind(items, kind: str) -> list[tuple]:
    """给「母集, 子分类, 名称, 说明, 命令词, 提示词, 限定词, 状态, 备注」补上「种类」。"""
    return [(r[0], r[1], r[2], kind) + tuple(r[3:]) for r in items]


def _op_norm(items, kind: str) -> list[tuple]:
    """运算符/分隔符的行是「母集, 子分类, 名称, 说明, 备注, 命令词, 提示词, 限定词, 状态, 空」，
    补上「种类」并换到统一列序。"""
    out = []
    for parent, sub, name, sense, note, cmd, hint, noun, status, _spare in items:
        out.append((parent, sub, name, kind, sense, cmd, hint, noun, status, note))
    return out


def rows() -> list[tuple]:
    out = [(r[0], r[1], r[2], "字面量") + tuple(r[4:]) for r in LITERALS]
    out += _op_norm(OPERATORS, "运算符")
    out += _op_norm(DELIMS, "分隔符")
    out += _with_kind(KEYWORDS, "关键字")
    # LEGB：按红字方案作为「作用域层级」一等对象登记；G 层见关键字 global（区域）
    out += [
        ("作用域层级", "L", "Local", "概念", "函数内部的局部名字空间；LEGB 的 L", "", "", "定域",
         "建议", "红字：定域。不是 Python token，是一等对象/概念行"),
        ("作用域层级", "E", "Enclosing", "概念", "外层函数的名字空间；LEGB 的 E", "", "", "限域",
         "建议", "红字：限域"),
        ("作用域层级", "B", "Built-in", "概念", "内建名字空间；LEGB 的 B", "", "", "全域",
         "建议", "红字：全域。G 层见关键字 global（区域）"),
    ]
    out += _with_kind(SOFT, "软关键字")
    out += _with_kind(CONSTS, "常量")
    out += _with_kind(TYPES, "类型")
    type_names = {r[2] for r in TYPES}
    # 类型名同时也是构造器；已在内置类型里登记，函数区不再重复
    out += [r for r in _with_kind(FUNCS, "函数") if r[2] not in type_names]
    out += _with_kind(IDENT_RULES, "规则")

    # 异常：按 builtins 里的实际继承关系展开
    order = [
        "BaseException", "Exception", "ArithmeticError", "ZeroDivisionError",
        "OverflowError", "FloatingPointError", "AssertionError", "AttributeError",
        "BufferError", "EOFError", "ImportError", "ModuleNotFoundError",
        "LookupError", "IndexError", "KeyError", "MemoryError", "NameError",
        "UnboundLocalError", "OSError", "BlockingIOError", "ChildProcessError",
        "ConnectionError", "BrokenPipeError", "ConnectionAbortedError",
        "ConnectionRefusedError", "ConnectionResetError", "FileExistsError",
        "FileNotFoundError", "InterruptedError", "IsADirectoryError",
        "NotADirectoryError", "PermissionError", "ProcessLookupError",
        "TimeoutError", "ReferenceError", "RuntimeError", "NotImplementedError",
        "RecursionError", "StopIteration", "StopAsyncIteration", "SyntaxError",
        "IndentationError", "TabError", "SystemError", "SystemExit", "TypeError",
        "ValueError", "UnicodeError", "UnicodeDecodeError", "UnicodeEncodeError",
        "UnicodeTranslateError", "Warning", "UserWarning", "DeprecationWarning",
        "PendingDeprecationWarning", "SyntaxWarning", "RuntimeWarning",
        "FutureWarning", "ImportWarning", "UnicodeWarning", "BytesWarning",
        "ResourceWarning", "EncodingWarning", "BaseExceptionGroup",
        "ExceptionGroup",
    ]
    for name in order:
        cls = getattr(builtins, name, None)
        base = cls.__mro__[1].__name__ if cls and len(cls.__mro__) > 1 else "—"
        word, _noun = EXC_WORDS.get(name, ("待定", "异常"))
        status = "建议" if word != "待定" else "待定"
        out.append(("内置异常", base, name, "异常类", f"继承自 {base}", "", "", word, status, ""))

    for parent, sub, name, sense, word, noun in DUNDERS:
        status = "建议" if word else "保留原文"
        out.append((parent, sub, name, "特殊方法", sense, "", "", word, status,
                    f"返回 {noun}；双下划线名可保留 ASCII 别名"))

    # 统一成 10 列：缺备注补空串，多出来的直接报错（避免静默错位）
    normalized = []
    for row in out:
        row = list(row)
        while len(row) < 10:
            row.append("")
        if len(row) != 10:
            raise ValueError(f"行字段数不对：{row}")
        normalized.append(tuple(row))
    return normalized


# ---------------------------------------------------------------- 红字修订
# 来自 build/reports/汉界码表v2提案-修.xlsx（Python 词法 D/E 列红字）。
# 规则：语法词的词进「命令词」，旧命令词降为「提示词」；字面量的词进「限定词」。
RED: dict[str, tuple[str, str]] = {
    "False": ("错误", "假、失、掉"),
    "None": ("查值", "值测试、值、身份判断"),
    "True": ("正确", "真"),
    "and": ("先判", "与"),
    "as": ("作为", ""),
    "assert": ("判断", ""),
    "async": ("排名", ""),
    "await": ("暂代", ""),
    "break": ("舍离", ""),
    "class": ("别名", ""),
    "continue": ("跳转", ""),
    "def": ("函数", ""),
    "del": ("删除", ""),
    "elif": ("否则", ""),
    "else": ("若则", ""),
    "except": ("上报", ""),
    "finally": ("尾文", ""),
    "for": ("目标", ""),
    "from": ("导入", ""),
    "global": ("区域", "域、作用域、顶层函数作用域"),
    "if": ("条件", ""),
    "import": ("领域", ""),
    "in": ("查位", ""),
    "is": ("判位", ""),
    "lambda": ("表义", ""),
    "nonlocal": ("指域", ""),
    "not": ("取反", ""),
    "or": ("再判", ""),
    "pass": ("空值", ""),
    "raise": ("报告", ""),
    "return": ("返回", ""),
    "try": ("测试", ""),
    "while": ("循环", ""),
    "with": ("行文", ""),
    "yield": ("从文", ""),
}

# 红字把名词放进了命令词列，与原来的限定词撞名时，限定词改叫“X对象/式/体”
NOUN_ALT = {
    "def": "函数对象",
    "lambda": "函数对象",
    "if": "条件式",
    "elif": "条件式",
    "else": "条件式",
    "while": "循环体",
    "break": "循环体",
    "continue": "循环体",
    "as": "别名绑定",
}

FLAGS: list[tuple[str, str, str]] = [
    ("elif", "高", "红字给「否则」，而 else 给「若则」——两者语义互换，建议对调"),
    ("async", "高", "「排名」与异步无关，疑为笔误；建议用「异步」"),
    ("import", "中", "import=领域、from=导入：import 才是「导入」，from 更接近「来源」"),
    ("class", "中", "「别名」与 as=作为 语义重叠；类定义更适合「类」"),
    ("except", "中", "except=上报、raise=报告：一个捕获、一个抛出，建议改为「捕获/抛出」"),
    ("def", "低", "名词「函数」当命令词；已把限定词改为「函数对象」以免撞名"),
    ("if", "低", "「条件」当命令词；已把限定词改为「条件式」"),
    ("while", "低", "「循环」当命令词；已把限定词改为「循环体」"),
    ("pass", "低", "「空值」与 None 的空值语义接近；且 None 现用「查值」"),
    ("finally", "低", "尾文/行文/从文 三「文」字族，含义不直观，建议观察后再说"),
    ("for", "低", "「目标」是动作对象而非动作，遍历语义丢失"),
]


SUGGEST = {
    "elif": "若则", "else": "否则", "async": "异步", "import": "导入",
    "from": "来源", "class": "类", "except": "捕获", "raise": "抛出",
    "def": "定义", "if": "如果", "while": "当则", "pass": "空过", "for": "遍历",
    "finally": "收尾",
}


def _join_words(*parts: str) -> str:
    """按「、」拆开去重后重拼，避免「假」+「假、失、掉」拼出重复。"""
    seen: list[str] = []
    for part in parts:
        for word in str(part).split("、"):
            word = word.strip()
            if word and word not in seen:
                seen.append(word)
    return "、".join(seen)


def apply_red(data: list[tuple]) -> tuple[list[tuple], int]:
    """把红字修订并进主表，返回（新表, 并入行数）。"""
    syntax = {"关键字", "运算符", "分隔符", "软关键字"}
    out = []
    merged = 0
    for row in data:
        parent, sub, name, kind, sense, cmd, hint, noun, status, note = row
        if name in RED:
            word, extra = RED[name]
            old_cmd = cmd
            if parent in syntax:
                hint = _join_words(cmd, hint, extra)
                cmd = word
                hint = "、".join(w for w in hint.split("、") if w and w != cmd)
            else:
                noun = word
                hint = _join_words(hint, extra)
                hint = "、".join(w for w in hint.split("、") if w and w != noun)
            noun = NOUN_ALT.get(name, noun)
            note = (note + "；" if note else "") + "红字修订"
            status = "沿用" if (status == "沿用" and word == old_cmd) else "建议"
            merged += 1
        out.append((parent, sub, name, kind, sense, cmd, hint, noun, status, note))
    return out, merged


def style_header(ws, ncols: int) -> None:
    for c in range(1, ncols + 1):
        cell = ws.cell(row=1, column=c)
        cell.fill = HEAD_FILL
        cell.font = HEAD_FONT
        cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
    ws.freeze_panes = "A2"


def force_text(wb: Workbook) -> int:
    fixed = 0
    for ws in wb.worksheets:
        for row in ws.iter_rows():
            for cell in row:
                if cell.data_type == "f" and isinstance(cell.value, str):
                    cell.data_type = "s"
                    fixed += 1
    return fixed


def build(out: Path) -> Path:
    data, merged = apply_red(rows())
    wb = Workbook()

    ws = wb.active
    ws.title = "说明"
    ws.column_dimensions["A"].width = 16
    ws.column_dimensions["B"].width = 112
    ws["A1"] = "Python 汉化词法总表 v1"
    ws["A1"].font = TITLE_FONT
    counts: dict[str, int] = {}
    for r in data:
        counts[r[0]] = counts.get(r[0], 0) + 1
    lines = [
        ("定位", "先汉化 Python，再收缩到汉界子集。本表以 Python 全表面为边界，"
                 "不以汉界现有实现为边界——缺的构造在这里先定名，落地时再决定取舍。"),
        ("三层词", "命令词 = 语法动作，占保留字；提示词 = 同义或兼容别名，不占；"
                  "限定词 = 一等对象的名词形式，进标识符空间，不占保留字。"),
        ("命名约定", "语句关键字用双字（返回、如果、当则、舍离）；运算符保持单字（加、减、大、小、等）；"
                   "内置名用名词或动宾（整数、字符串、长度、排序）；异常统一「X 错误」；"
                   "特殊方法优先用动词（初始化、长度、进入）。"),
        ("分类", "、".join(f"{k}（{v}）" for k, v in counts.items())),
        ("状态", "；".join(f"{k}={v}" for k, v in STATUS_LEGEND.items())),
        ("红字并入", f"已并入 {merged} 行红字修订：语法词的词进「命令词」，旧命令词降为「提示词」；"
                    "字面量的词进「限定词」。与红字原义不同的地方列在「红字评审」页。"),
        ("怎么用", "① 先看「总表」的母集分组；② 「待定」页是必须补词的空洞；"
                 "③ 「一致性」页列出命令词重复与命令词/限定词撞名，必须先清零再落地。"),
    ]
    r = 3
    for k, v in lines:
        ws.cell(row=r, column=1, value=k).font = Font(bold=True)
        cell = ws.cell(row=r, column=2, value=v)
        cell.alignment = Alignment(wrap_text=True, vertical="top")
        r += 1

    ws2 = wb.create_sheet("总表")
    header = ["母集", "子分类", "名称", "种类", "说明", "命令词", "提示词", "限定词", "状态", "备注"]
    ws2.append(header)
    style_header(ws2, len(header))

    for idx, row in enumerate(data, start=2):
        ws2.append(list(row))
        if row[8] == "待定":
            for c in range(1, len(header) + 1):
                ws2.cell(row=idx, column=c).fill = TODO_FILL

    # 按 data 的原始顺序分组再合并——合并后单元格变 None，不能再用单元格值判边界
    groups: list[tuple[int, int]] = []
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
        cell = ws2.cell(row=top, column=1)
        cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
        cell.font = Font(bold=True, size=11)
        fill = GROUP_FILLS[gi % 2]
        for rr in range(top, bottom + 1):
            for c in range(1, len(header) + 1):
                cur = ws2.cell(row=rr, column=c)
                if cur.fill.fgColor.rgb in (None, "00000000"):
                    cur.fill = fill

        k = i
        while k <= j:
            sub = data[k][1]
            m = k
            while m + 1 <= j and data[m + 1][1] == sub:
                m += 1
            if m > k:
                ws2.merge_cells(start_row=k + 2, start_column=2, end_row=m + 2, end_column=2)
            ws2.cell(row=k + 2, column=2).alignment = Alignment(
                horizontal="center", vertical="center", wrap_text=True
            )
            k = m + 1

    for rr in range(2, ws2.max_row + 1):
        for c in range(1, len(header) + 1):
            cell = ws2.cell(row=rr, column=c)
            cell.border = BORDER
            if c in (5, 10):
                cell.alignment = Alignment(vertical="top", wrap_text=True)
    for col, w in {"A": 12, "B": 14, "C": 18, "D": 10, "E": 34,
                   "F": 10, "G": 12, "H": 12, "I": 8, "J": 34}.items():
        ws2.column_dimensions[col].width = w

    # ---- 待定页
    ws3 = wb.create_sheet("待定")
    ws3.append(["母集", "子分类", "名称", "说明", "缺什么"])
    style_header(ws3, 5)
    for row in data:
        parent, sub, name, _kind, sense, cmd, _hint, noun, status, _note = row
        if status != "待定":
            continue
        missing = []
        if not cmd and parent in ("关键字", "软关键字", "运算符", "分隔符"):
            missing.append("命令词")
        if not noun:
            missing.append("限定词")
        if parent in ("内置函数", "内置类型", "内置异常", "特殊方法", "内置常量") and not noun:
            missing.append("限定词")
        ws3.append([parent, sub, name, sense, "、".join(missing) or "取舍"])
    for col, w in {"A": 12, "B": 14, "C": 22, "D": 34, "E": 16}.items():
        ws3.column_dimensions[col].width = w

    # ---- 一致性页
    ws4 = wb.create_sheet("一致性")
    ws4.append(["问题", "对象", "详情", "处理"])
    style_header(ws4, 4)
    seen: dict[str, list[str]] = {}
    for row in data:
        parent, _sub, name, _kind, _sense, cmd, _hint, _noun, status, _note = row
        if status == "待定" or not cmd:
            continue
        seen.setdefault(cmd, []).append(f"{parent}:{name}")
    for word, owners in seen.items():
        if len(owners) > 1:
            ws4.append(["命令词重复", word, "、".join(owners), "必须唯一，改名或合并"])
    nouns = {row[7] for row in data if row[7]}
    for word in sorted(nouns & set(seen)):
        ws4.append(["命令词与限定词撞名", word, "命令词占保留字、限定词占标识符", "两者不得同形"])
    for col, w in {"A": 22, "B": 16, "C": 52, "D": 30}.items():
        ws4.column_dimensions[col].width = w

    # ---- 红字评审页：并入后仍需你拍板的地方
    ws_flag = wb.create_sheet("红字评审")
    ws_flag.append(["token", "严重度", "问题", "当前（红字）", "我的建议"])
    style_header(ws_flag, 5)
    index = {r[2]: r for r in data}
    for token, level, msg in FLAGS:
        row = index.get(token)
        current = (row[5] or row[7]) if row else ""
        ws_flag.append([token, level, msg, current, SUGGEST.get(token, "")])
    for r in range(2, ws_flag.max_row + 1):
        for c in range(1, 6):
            cell = ws_flag.cell(r, c)
            cell.border = BORDER
            cell.alignment = Alignment(vertical="top", wrap_text=(c == 3))
        if ws_flag.cell(r, 2).value == "高":
            ws_flag.cell(r, 2).fill = PatternFill("solid", fgColor="FCE4D6")
    for col, w in {"A": 12, "B": 8, "C": 64, "D": 14, "E": 12}.items():
        ws_flag.column_dimensions[col].width = w

    # ---- 汉界迁移页：v1 关键字 → 本表新词，附黄金用例里的出现次数
    ws5 = wb.create_sheet("汉界迁移")
    ws5.append(["汉界 v1", "本表新词", "层", "迁移动作", "用例出现（行首）"])
    style_header(ws5, 5)
    migration = [
        ("若", "条件", "命令词", "旧单字降为提示词；elif/else 的「否则/若则」分配见「红字评审」"),
        ("否", "若则", "命令词", "红字把 else 定为「若则」，与 elif 的「否则」互换，待你确认"),
        ("当", "循环", "命令词", "旧字降为提示词；名词当命令词，限定词已改为「循环体」"),
        ("返", "返回", "命令词", "红字与原方案一致"),
        ("断", "舍离", "命令词", "旧字释放回标识符空间"),
        ("续", "跳转", "命令词", "红字改「跳转」，原「继续」降为提示词"),
        ("印", "输出", "限定词", "从关键字降为内置函数名；提示词保留「印」"),
        ("定义", "定义", "命令词", "红字未改"),
        ("主", "主", "限定词", "入口函数名不变"),
    ]
    case_files = list((ROOT / "tests/cases").rglob("*.hj"))
    for old, new, layer, action in migration:
        n = 0
        for f in case_files:
            for line in f.read_text(encoding="utf-8").splitlines():
                if line.strip().startswith(old):
                    n += 1
        ws5.append([old, new, layer, action, n])
    for col, w in {"A": 12, "B": 12, "C": 10, "D": 46, "E": 16}.items():
        ws5.column_dimensions[col].width = w

    out.parent.mkdir(parents=True, exist_ok=True)
    fixed = force_text(wb)
    wb.save(out)
    if fixed:
        print(f"修正 {fixed} 个以「=」开头、被 openpyxl 误当公式的单元格")
    return out


def main() -> int:
    out = build(OUT)
    rows_n = len(rows())
    print(f"写出 {out}")
    print(f"共 {rows_n} 行")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
