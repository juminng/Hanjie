# Python / C 子集规范（P2b）

状态：**Python 侧已实现（`src/hj/codegen_py.py`、`src/hj/parser_py.py`、`tests/test_bridge_py.py`）；
C 侧待做**。

本文件定义"汉界 ↔ 宿主语言"的可翻译交集。交集之外一律**硬报错**，不做半懂不懂的翻译
（这条与词典层的"判不了就拒绝"是同一条原则）。

---

## 1. 子集内容

| 汉界 | Python | 说明 |
|---|---|---|
| `定义 名(甲, 乙):` | `def 名(甲, 乙):` | 最多 4 个参数；CJK 标识符合法 |
| `甲 = 表达式` | `甲 = 表达式` | 首次赋值即声明 |
| `若 条件: / 否:` | `if 条件: / else:` | 条件必须是比较表达式 |
| `当 条件:` | `while 条件:` | 同上 |
| `返 [表达式]` | `return [表达式]` | |
| `印(表达式)` | `print(表达式)` | 整数按十进制输出 |
| `断` / `续` | `break` / `continue` | 必须位于循环内 |
| `+ - *` | `+ - *` | 32 位有符号语义，子集内不溢出 |
| `除 余` | `_hj_div(a, b)` / `_hj_mod(a, b)` | **向零截断**，见 §3 |
| `== != > < >= <=` | 同名运算符 | 只出现在 `若`/`当` 的条件里 |

## 2. 明确排除（出现即报错）

- 浮点数、布尔字面量、字符串变量（字符串只能作 `印` 的直接参数）
- 列表、字典、元组、下标、属性访问、切片
- `for`、`try`、`with`、`import`、类、lambda、推导式、生成器
- 三元表达式、链式比较（`a < b < c`）、逻辑运算（`and`/`or`/`not`）
- 增强赋值（`+=`）、注解赋值、多目标赋值（`a = b = 1`）
- 真值条件（`while 1:`、`while True:`）——汉界要求条件是比较
- 函数默认参数、`*args`、`**kwargs`、只关键字参数、装饰器
- 模块级可执行语句（除末尾入口调用）

报错格式统一为 `子集外（第 N 行）：<原因>`，便于定位。

## 3. 除法与取余：必须与 HVM 一致

HVM 的 `除` 是**向零截断**，`余` 的符号随被除数；Python 的 `//` 是向下取整。两者在负数上不同：

| 表达式 | HVM | Python `//` |
|---|---|---|
| `-7 / 2` | `-3` | `-4` |

因此生成器**不直接使用** `/` 或 `//`，而是发一对运行时辅助函数（仅在使用时才出现）：

```python
def _hj_div(a, b):
    if b == 0:
        raise ZeroDivisionError("除零")
    q = abs(a) // abs(b)
    return -q if (a < 0) != (b < 0) else q

def _hj_mod(a, b):
    return a - _hj_div(a, b) * b
```

约定：`_hj_` 前缀是运行时保留命名空间；`parser_py` 在解析时**丢弃**这些辅助函数的定义，
以保证"汉界 → Python → 汉界"的 AST 往返相等。

## 4. 入口标记

生成的 Python 末尾固定追加一行 `主()`，让产物可直接 `python gen.py` 运行。
`parser_py` 识别并丢弃**恰好一个位于末尾的** `主()` 表达式语句——它是入口标记，不是源程序的一部分。

## 5. 往返判定

用 `ast_nodes.canonical()`（丢弃行列号、排序键）比较两棵 AST 的 JSON 文本：

```
汉界源码 --parse--> AST₁ --codegen_py--> Python --parser_py--> AST₂
要求 canonical(AST₁) == canonical(AST₂)
```

同时运行生成的 Python，输出必须与 HVM 执行结果逐字节相同。

## 6. 保留名

以下名字不得用作函数名或参数名（会与宿主运行时冲突，生成器直接报错）：
`print`、`abs`，以及任何 `_hj_` 前缀。

## 7. C 侧（已实现）

映射表相同，差异点如下：

| 项 | Python | C |
|---|---|---|
| 标识符 | 直接保留汉字（Python 3 接受） | **ASCII 化**：函数 `f<k>`（入口 `main`）、参数 `p<k>_<i>`、局部 `v<k>_<i>` |
| 原名还原 | 不需要 | 文件头 `/* hj-map */` 块，`parser_c` 依赖它 |
| 整数 | `int` | `int32_t` |
| 印整数 | `print(x)` | `printf("%d\n", x)` |
| 印字符串 | `print("s")` | `printf("%s\n", "s")` |
| 除法/取余 | `_hj_div` / `_hj_mod`（Python 的 `//` 是向下取整） | 原生 `/`、`%`（与 HVM 同为向零截断） |
| 入口 | 末尾 `主()` | `int main(void) { … return 0; }` |
| 局部变量初值 | 天然可用 | **显式 `= 0`**：HVM 内存零初始化，C 未初始化是垃圾值 |
| 返回 | 缺省返回 `None` | 非入口函数必须**所有路径**上 `返`，否则报错（C 没有残留值语义） |

**为什么 ASCII 化**：C 标准只要求实现定义地支持扩展字符标识符；GCC 接受 UTF-8，MSVC 要
`/utf-8` 且与版本相关。为保证"拿到哪台机器都能编"，生成物在注释与字符串之外是纯 ASCII
（由 `test_identifiers_are_ascii_outside_comments_and_strings` 钉住）。

**离线验收（本机无 C 编译器时的替代口径）**：

```powershell
& $py tools\hj.py verify-c "tests\cases\*.hj"                    # 10 个文件 × 5 条
powershell -ExecutionPolicy Bypass -File tools\verify_all.ps1    # 三层一起跑
```

五条：AST 往返、映射完整、纯 ASCII、零初始化、全路径返回。实现见 `src/hj/verify_c.py`，
**其可失败性由变异测试证明**（`tests/test_verify_c.py`）：删一条映射、把标识符换成汉字、
去掉 `= 0`、把一个 `return` 换成 `printf`，对应检查必须报红——只会说"通过"的检查器等于没有检查。

**已覆盖（2026-10-22 起）**：本机安装了便携版 TCC 0.9.27（`%LOCALAPPDATA%\hj-toolchain\tcc`，
1.6 MB，无安装器/注册表/PATH 改动）。`tests/test_c_compile.py` 会**真实编译并运行**生成的 C：
10 个用例同时比对 HVM 输出与 `.expected`，并用一段故意写坏的 C 证明编译失败能被抓到。
没有编译器时整类跳过并打印原因。

仍建议在 CI 或另一台机器上用 gcc/clang 复核一次（不同编译器对未定义行为的容忍度不同）：

```powershell
hj to x.hj --to c -o x.c; cc -std=c11 x.c -o x; ./x
```
