# 外部参考与可追溯性

本文件登记所有外部依据，标明主/次追溯源与失效预案。白皮书正文的引用不构成依据——依据以本表为准。

## 1. 汉字部件规范（GF 3001—1997）

| 优先级 | 来源 | 地址 | 用途 |
|---|---|---|---|
| **主** | Unicode Unihan 数据库 `GCP` 字段（GCP-00001 至 GCP-00130） | https://www.unicode.org/Public/UCD/latest/ucd/Unihan.zip （`Unihan_IRGSources.txt`） | 机器可读的部件表，直接派生自 GF 3001—1997 的 130 个部件 |
| 次 | GF 3001—1997 官方 PDF（教育部） | http://www.moe.gov.cn/ewebeditor/uploadfile/2015/01/12/20150112165337190.pdf | 人工比对与条款引用 |
| 三 | 《信息处理用 GB 13000.1 字符集汉字部件规范》摘要 | 各标准数据库 | 部件命名与拆分规则的文字说明 |

**2026-10-23 核实**：上表“次”源已下载核对——`通用规范汉字表.pdf` 这个名字是误标，**该 URL 实际是 GF 3001—1997
《汉字部件规范》**（20 页，扫描件，无文本层，sha256 `567e39f9…6884`）。文件名与内容不符，引用时必须写清。

**为什么把 Unihan 当主源**：教育部旧链接是 2015 年的 ewebeditor 路径，历史上多次迁移；Unihan 随 Unicode 版本发布，有版本号、有校验和、可直接 diff。GCP 字段的 130 个部件与 GF 3001—1997 的部件表一一对应，足以作为 P4 部件层的锚点。

失效预案：若 Unihan 的 GCP 字段在后续版本被移除或改名，P4 降级为“只用字体导出 + 结构码索引”，部件层标注为不可验证，不阻塞 P4a 交付。

## 2. 字形数据

| 来源 | 地址 | 用途 |
|---|---|---|
| fontTools `TTFont` / `glyphSet` | https://fonttools.readthedocs.io/en/latest/ttLib/ttFont.html | 读取 glyf / CFF 轮廓 |
| fontTools `pens` | https://fonttools.readthedocs.io/en/latest/pens/index.html | 自定义 Pen 采样贝塞尔曲线 |

字体来源不写死：P4a 接受用户提供的任意含中日韩字形的 OpenType 字体；测试用开源字体（如 Noto Sans CJK / 思源黑体）。

## 3. 指令集与 IR 参考

| 来源 | 地址 | 借用的点 |
|---|---|---|
| Patmos（VLIW 定长编码） | https://theses.hal.science/tel-03143979v1/preview/NAJI_Amine_2019.pdf | 定长字 + 操作码高位置位的宽窄区分 |
| WebAssembly | https://webassembly.github.io/spec/core/binary/values.html | LEB128 变长立即数（作为 D2 的备选路径） |
| Harvard DASH 多语言统一 IR | https://dash.harvard.edu/server/api/core/bitstreams/4929c558-fd86-4a90-8d96-b974839b60c9/content | N×N 转译矩阵的架构论证 |
| Vybe（Rust，共享 AST） | https://github.com/opensitez/vybe | 共享 AST 的工程形态 |
| Honny VM（GO-HVM） | https://github.com/Honneamise/GO-HVM | 栈式 CALL/RET 约定 |

## 4. 字表（《通用规范汉字表》2013）

| 优先级 | 来源 | 地址 / 本地副本 | 状态（2026-10-23 核实） |
|---|---|---|---|
| **主** | 国务院公报 2013 年第 25 号（国发〔2013〕23 号） | https://www.gov.cn/gongbao/content/2013/content_2481095.htm | 正文是 HTML，**表格是 116 张 jpg 图片**，无文本层 |
| 主（附件） | 同上公报的 PDF 附件 `tygfhzb.pdf` | http://www.gov.cn/gzdt/att/att/site1/20130819/tygfhzb.pdf<br>本地 `data/raw/tygfhzb.pdf`（95.95 MB，137 页，sha256 `af85c706…dac9`） | **扫描件**：每页一张 4960×7016（600 DPI）1-bit RunLength 位图，文本层 0 字 |
| 次 | 教育部语用司公布页 | https://hudong.moe.gov.cn/jyb_sjzl/ziliao/A19/201306/t20130601_186002.html | 页面可访问，附件形式待核 |

**这对 P5a 的影响（必须写清）**：原计划“用 pdfplumber 做布局提取”**不成立**——官方文件没有文本层，
pdfplumber 抽不出一个字。可行的只有两条：

1. **图像识别**：把 600 DPI 位图切格 → 逐字识别 → 结构校验；
2. **外部文本副本**：找到带文本层的转写本，再用官方扫描件抽样核对。

**已做的可行性证据**：我们自己解码了位图（PDF 里的 RunLength + 1-bit 可直接解），第 13 页能清楚看到
一级字表 0661–0888。Windows 内置中文 OCR 在**单字**上不可靠（芙→夫、丽→卪，偏旁丢失），不能直接用于地基数据。

P5 的验收以**覆盖率**为准，不以“PDF 是否相同”为准；PDF 版本变了只要覆盖率达到即可。

## 5. 依赖清单

| 依赖 | 用途 | 阶段 |
|---|---|---|
| Python 3.12 | 运行时 | 全程 |
| `fonttools` | 字形轮廓 | P4 |
| `pdfplumber` | 字表 PDF 布局提取（pypdf 只读原始文本层，无法还原多列排版，已弃用） | P5a |
| `ezdxf` | 读回校验导出的 DXF（仅测试） | P4 测试 |
