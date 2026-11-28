# 汉界（HanJie）

汉字原生的编译—执行链路：一套字符—编码映射同时承担高级语言运算符、HVM 指令助记符与字形索引键。

当前进度：**P0（指令集冻结）、P1–P1.4、P2a（栈帧 + 断/续）、P2b（汉界 ⇄ Python/C 桥接）、P3（HVM 反编译）、
P4a（字形层 + 8105 索引库 + 四索引查询 + 批量 SVG/DXF 导出）、P5a（《通用规范汉字表》8105 字逐页核对）已完成，
202 项测试通过**。

```
.hj 源码 ──词法/语法/语义──▶ 统一 AST ──代码生成──▶ .hvm 汇编
                                                      │
                                            汇编（两遍 + 自动放宽）
                                                      ▼
                                          .bin 字节码 + .str 常量池
                                                      │
                                                  HVM 模拟器
```

## 快速开始

```powershell
# 本机可用随附解释器（也可用系统 python）
$py = "C:\Users\MINNG\.dsh\dsh-runtimes\dsh-primary-runtime\dependencies\python\python.exe"

& $py tools\hj.py run tests\cases\a_square.hj          # 输出 25
& $py tools\hj.py vt  tests\cases\a_square.hj --show-asm   # 编译+执行+往返校验
& $py tools\hj.py build tests\cases\b_while.hj -o build\b_while
& $py tools\hj.py to   tests\cases\a_square.hj --to py        # 生成 Python
& $py tools\hj.py vt   tests\cases\f_divide.hj --to py         # 额外做 AST 往返 + 输出比对
& $py tools\hj.py to   tests\cases\a_square.hj --to c         # 生成 C（ASCII 名 + 映射表）
& $py tools\hj.py vt   tests\cases\d_ifelse.hj --to c         # C 侧 AST 往返校验
& $py tools\check_glyph_deps.py                 # P4a 依赖与数据链路自检（7 项）
& $py tools\hj.py decompile build\b_while.bin    # .bin → 汉界源码（读 .sym 恢复名字）
& $py tools\hj.py disasm build\b_while.bin
```

跑测试：

```powershell
$env:PYTHONIOENCODING = "utf-8"
& $py -m unittest discover -s tests -t tests -v
```

## 本机验收（一条命令）

```powershell
powershell -ExecutionPolicy Bypass -File tools\verify_all.ps1
```

五层一起跑，退出码 0/1 可直接给打包脚本或 CI：

1. 单元测试（202 项，含 **C 真实编译运行**、字形层提取与往返、五条离线验收的变异自证）；
2. C 产物五条离线条件（`hj verify-c`）：AST 往返、映射完整、纯 ASCII、零初始化、全路径返回；
3. 黄金用例输出比对（HVM 执行结果 vs `.expected`）；
4. 字形层依赖与数据链路（`tools\check_glyph_deps.py`：fontTools/ezdxf/Unihan/字体/SVG/DXF）；
5. **P4a 闸门**：索引与数据源一致性、词典用字审计、三级各 60 字 SVG/DXF 导出后读回自证、字体覆盖率。

第 5 层是抽样（每级 60 字）；全量自证另有命令，见下文「字形索引」与 `spec/glyphs.md` §9.3–9.4。
`-SkipTests` / `-SkipExports` 可跳过第 1 层或第 5 层。

**C 编译运行是测试，不是脚本的私活**：`tests/test_c_compile.py` 会用本机编译器逐个编译 10 个用例并
比对输出（同时比对 HVM 与 `.expected`），还会故意写坏一处 C 证明"编译失败"能被抓到。没有编译器时
整类**明确跳过并打印原因**，不伪装通过。

也可以单跑某一层：

```powershell
& $py tools\hj.py verify-c "tests\cases\*.hj"     # 10 个文件 × 5 条
& $py tools\hj.py to   tests\cases\a_square.hj --to c -o a.c
```

**为什么要有第 2 层**：五条离线条件覆盖桥接最易出错的地方，且**被证明会失败**——`tests/test_verify_c.py`
用变异测试逐条破坏映射表、标识符、初始化与返回值，确认对应检查报红。

### 本机 C 工具链

| 项 | 值 |
|---|---|
| 编译器 | TCC 0.9.27（x86_64 Windows），`zig cc`/gcc 因本机带宽 ~10 KB/s 未采用 |
| 位置 | `%LOCALAPPDATA%\hj-toolchain\tcc\tcc.exe` |
| 体积 | 1.63 MB / 99 个文件 |
| 系统影响 | **零**：没有运行安装器、没写注册表、没改 PATH、不需要管理员 |
| 卸载 | 直接删除 `%LOCALAPPDATA%\hj-toolchain` 整个目录 |
| 指定其它编译器 | 设置 `HJ_CC` 环境变量（测试与 `hj cc` 都认） |
| 查看当前编译器 | `& $py tools\hj.py cc` |

`hj cc` 与编译测试用同一套发现逻辑：`HJ_CC` → PATH 上的 gcc/clang/cc/tcc →
`%LOCALAPPDATA%\hj-toolchain`；tcc 会额外加 `-B <自身目录>` 以定位头文件与库。


## 语言速览

```text
定义 平方(甲):
    返 甲 * 甲

定义 主():
    甲 = 5
    平方(甲)
    印(甲)
```

- 缩进即块结构，`#` 起注释；
- 变量名可以用汉字；变量名恰好是干支（甲、乙…）时会优先绑定到同名寄存器；
- 运算符两套拼写等价：`+ - * / %` 与 `加 减 乘 除 余`，`> >= < <= == !=` 与 `大 大等 小 小等 等 不等`；汉字运算符两侧必须分隔（`1 加 2` 合法，`1加2` 不合法），因此 `加一` 可以是函数名；
- 函数参数最多 4 个，走 甲/乙/丙/丁；返回值固定在 甲；
- `印(整数)` 输出十进制，`印("字符串")` 走常量池；
- `断`/`续` 只出现在 `当` 循环内：`断` 跳出最近一层，`续` 回到条件判断处。

## 词典层（P1.2）

汉字的义项**不在代码里写死**，而是登记在 `data/lexicon/base.hjlex`，用补丁生长：

```powershell
$py = "C:\Users\MINNG\.dsh\dsh-runtimes\dsh-primary-runtime\dependencies\python\python.exe"

& $py tools\hj.py lex            # 概览：四类词条数、指纹、已应用补丁
& $py tools\hj.py lex 大         # 查一个字在各槽位上的义项与来源行
& $py tools\hj.py lex --check    # 校验 base + 补丁链可加载、每槽位无歧义

# 重新生成 base（I 类指令码从 isa.py 取，避免手抄）
& $py build\gen_lexicon.py
```

加一个字的正确姿势是**发补丁**，不是改 base：

```json
{"op":"header","target":"sha256:<base 指纹>","status":"verified","author":"你","date":"2026-10-21","note":"为什么发这个补丁"}
{"op":"+","entry":{"id":"Q.每","form":"每","cls":"Q","slot":"src.op","code":"each","sense":"全称量词","status":"reserved"}}
```

规则（`spec/lexicon.md` 为准）：补丁只能 `+` 新增 / `~` 覆盖（必须写 `why`，且只能改 `sense`/`note`）/
`-` 退役；`code`/`slot`/`status` 属于行为字段，只能"新增新 id + 退役旧 id"；指纹不符直接拒绝加载；
`status` 不是 `verified` 的补丁被跳过（`hj lex` 会列出来）；同一字形在同一槽位出现两个 active
候选，编译期报 `HJAmbiguous` 并列出候选与来源行号——**不允许静默取一个**。

编译产物会把语义环境钉在 `.sym` 里（词典指纹、生效补丁、AST 规范化哈希）；执行旧 `.bin`
时若词典指纹对不上，CLI 会警告但不阻断。

## 字形索引（P4a / P5a）

《通用规范汉字表》8105 字已**逐页核对完毕**（38 个版面，0 处不符），索引库由字表与 Unihan 生成：

```powershell
& $py tools\hj.py glyph 芙            # 按字查（也吃 HZ-000661 / U+8299 / 序号 661）
& $py tools\hj.py glyph 芙 --lex      # 字—词—码联查：这个字出现在哪些词条、各编成什么码
& $py tools\hj.py glyph --level 1 --strokes 11 --radical 85 --limit 8   # 按级别/笔画/部首过滤
& $py tools\hj.py glyph --level 3 --svg build\out\level3.svg            # 批量导出 SVG
& $py tools\hj.py glyph --level 3 --dxf build\out\level3.dxf            # 批量导出 DXF（一字一图层）
& $py tools\verify_svg_export.py build\out\level3.svg                   # 导出后读回自证
& $py tools\verify_dxf_export.py build\out\level3.dxf
& $py tools\glyph_coverage.py                                          # 本机字体覆盖率
& $py tools\lex_glyph_audit.py                                        # 词典用字是否全在表内
& $py tools\build_index.py --check                                    # 索引与数据源是否一致
```

| 字段 | 来源 | 说明 |
|---|---|---|
| 序号 / UID / 码位 | 字表 + 派生 | `661` / `HZ-000661` / `U+8299` |
| 级别 | 字表 | 一级 3500 / 二级 3000 / 三级 1605 |
| 笔画 | 字表（官方口径）+ Unihan | 两者有 312 字不同，两值都留，不互相覆盖 |
| 部首 + 剩余笔画 | Unihan `kRSUnicode` | 8105 全覆盖 |
| 五笔 / 结构 | **无权威源** | 恒为 `null`，不猜；查询时显式标注 |

**必须知道的边界**：SVG 往返 8105/8105 逐段一致；DXF 是折线格式（16 段离散），只保证结构与坐标一致，
曲线有损已量化（最大 0.05–0.22 单位）；楷体/宋体缺 196–199 个扩展区字，雅黑全覆盖，导出时按需自动选字体。
细节见 `spec/glyphs.md` §9。

## 目录

| 路径 | 内容 |
|---|---|
| `spec/isa.md` | 指令编码（32 位定长 + 宽形式），256 槽位登记 |
| `spec/bytecode.md` | PC=指令索引、`.bin`/`.str`/`.sym` 格式、退出码 |
| `spec/grammar.ebnf` | 汉界语法 + 词形运算符分隔规则 |
| `spec/ast.md` | 统一 AST 与规范化规则 |
| `spec/lexicon.md` | 词典层：四类码空间、唯一化裁决、补丁文件格式与指纹 |
| `spec/frames.md` | 栈帧：SP/FP、帧布局、调用序列、断/续 跳转目标 |
| `spec/py-c-subset.md` | 汉界 ⇄ Python/C 的可翻译子集与拒绝清单 |
| `spec/decompile.md` | 反编译：函数切分、帧剥离、控制流还原、失败模式 |
| `spec/glyphs.md` | 字形层：依赖、轮廓≠笔画、确定性、往返验证、授权提醒 |
| `data/unihan/` | Unihan 数据（笔画数 kTotalStrokes / 部首 kRSUnicode） |
| `data/glyphs/` | `table_8105.json` 字表、`index_8105.jsonl` 索引 + `.meta.json`、`verify_pages.jsonl` 逐页核对日志 |
| `spec/external-refs.md` | 外部依据（Unihan GCP 为主追溯源） |
| `docs/实施计划.md` | 里程碑、验收、风险 |
| `docs/决策记录.md` | D1–D9 决策与修订历史 |
| `src/hj/` | 全部实现（零第三方依赖） |
| `data/lexicon/` | `base.hjlex` 基础词典 + `patches/*.hjlexp` 释义补丁 |
| `tests/` | 202 项测试 + 黄金用例 |
| `tools/hj.py` | 命令行入口 |
| `tools/verify_all.ps1` | 本机验收一条命令：五层（测试 / C 离线五条 / 黄金用例 / 字形链路 / 索引与导出闸门） |

## 已实现

- 32 位定长指令集，宽形式（`0x80` 位 + 32 位载荷），汇编器自动放宽
- 两遍扫描 + 单调定点布局，标签可前向引用
- 汇编 → 反汇编 → 汇编 **逐字节一致**（含 >512 指令的远跳转）
- 模拟器：算术/比较/分支/栈/内存/字符串池/步数上限，全部错误有明确退出码
  （内存越界、`返` 跳到非指令边界、立即数超 32 位都在运行/汇编期报错，不回绕、不静默截断）
- 汉界前端：缩进词法、递归下降语法、函数级语义检查
- **Python 桥接（P2b）**：`hj to --to py` 生成 Python 源码，`hj vt --to py` 做「AST 往返 + 输出一致」双校验；
  除法/取余用 `_hj_div`/`_hj_mod` 保证与 HVM 同为向零截断；子集外构造（浮点、列表、`import`、真值条件…）一律报「子集外（第 N 行）」
- **C 桥接（P2b）**：`hj to --to c` 生成 `int32_t` 的 C；标识符 ASCII 化（`f1`/`p1_1`/`v2_1`）并附
  `/* hj-map */` 映射表，`parser_c` 靠它还原汉字名；局部变量显式零初始化、非入口函数要求全路径 `返`。
  产物用本机 TCC 真实编译并运行，10/10 与 `.expected` 一致
- **栈帧（P2a）**：变量落 `[FP+4i]` 帧槽，`太极`(r30)=SP、`无极`(r31)=FP；
  递归每层独立帧，深度 1000 不串值；`断/续` 编译成对循环出口/循环头的跳转（见 `spec/frames.md`）
- **反编译（P3）**：`hj decompile x.bin` 把字节码还原成汉界源码——帧剥离、表达式折叠、if/while/断/续 结构还原；
  10 个用例反编译后的 AST 与源码 **`canonical` 完全相等**，重新编译执行输出一致；无 `.sym` 时函数名退化为 `函数_N` 且结构不变
- **字形层（P4a 完成）**：fontTools 提取轮廓、SVG 写出后读回**逐段一致**（8105/8105）、DXF 折线成表
  （一字一图层 + 布局表，结构与坐标一致，曲线离散有损已量化）；**笔画数来自字典数据不来自轮廓**
  （实测「人」2 笔只有 1 个轮廓）；依赖装在隔离目录，`tools\check_glyph_deps.py` 一条命令自检
- **8105 索引库（P4a）**：`data/glyphs/index_8105.jsonl` 8105 条（序号/UID/码位/级别/两套笔画/部首），
  四索引 O(1)、确定性重建（重建后 sha256 相同）；五笔与结构码因无权威源**留空并标注**，不用猜测填
- **字表逐页核对（P5a）**：38 个版面 / 8105 字全部人工核对，`mismatch: 0`，日志
  `data/glyphs/verify_pages.jsonl` 逐页可查；三级计数 3500/3000/1605、编号连续、无重字、附录二交叉零差异
- **词典层**：汉字与关键字/运算符不再硬编码在词法里，而是由 `data/lexicon/base.hjlex`
  登记、由 `patches/*.hjlexp` 补丁生长；同一字形在不同槽位（源码运算符位 / 汇编助记符位）
  各自唯一，同槽出现两个候选即编译期报歧义（见 `spec/lexicon.md`）
- 代码生成：帧槽分配（参数在前、变量按首次出现）、调用点保存活跃临时寄存器、if/while 结构化

## 已知边界（P2a 的范围，不是 bug）

- **递归**：每层有自己的帧，局部变量不串值（`tests/test_frames.py`：深度 1000、`探(3)=6`）。
  上限来自内存：`最大深度 ≈ 65536 / (4 × 槽数)`，单槽约 16000 层；超了报内存越界，不回绕。
- **单帧 256 槽**（1 KiB）：超过在代码生成阶段报错。
- 条件必须是比较表达式（不产生布尔值）
- 字符串只能是 `印(...)` 的直接参数，不能存入变量
- 参数最多 4 个；表达式嵌套 >6 层会报临时寄存器耗尽
