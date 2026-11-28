# 词典层规范（v1.0）

状态：**已实现并被 17 项测试钉住**（`tests/test_lexicon.py`）。实现见 `src/hj/lexicon.py`，
数据见 `data/lexicon/base.hjlex` 与 `data/lexicon/patches/*.hjlexp`。

本文件回答一个问题：**同一个汉字在不同句法位置上可以有不同意思，凭什么编译器每次都能选对？**

答案是三条硬条款：分槽位、给码类、唯一化。三者缺一，运行时就会静默算错。

---

## 1. 术语

| 术语 | 含义 |
|---|---|
| **形** | 源码里出现的汉字（或汉字串），如 `大`、`大等` |
| **槽位** | 形出现的句法位置，如 `src.op`（运算符位）、`asm.op`（汇编助记符位） |
| **义项** | 某形在某槽位上的一个确定含义，带唯一 id |
| **码** | 义项对应的机器表示（运算符符号、操作码、概念号、结合规则） |

**唯一化只在同一槽位内求交**：`大` 在 `src.op` 里是"大于"，在 `asm.op` 里是 `0x13` 分支指令，
两者不冲突，因为它们不在同一个槽位。跨槽位求"唯一"是伪命题。

## 2. 唯一化条款（不可协商）

```
candidates(形, 槽位) = { 状态为 active 且 form=形 且 slot=槽位 的词条 }
|candidates| = 1  → 绑定
|candidates| = 0  → HJNoSense，报"该字在此位置没有可用义项"，并列出它已登记的槽位
|candidates| > 1  → HJAmbiguous，列出全部候选的 id、释义、来源文件:行
```

**禁止"取第一个""取最像的""按词频择优"**。歧义必须由人消除：改源码、加限定、或发补丁。

对应测试：`test_no_sense`、`test_ambiguous_lists_candidates_and_sources`。

## 3. 四类码空间

| 类 | 名称 | 例 | 判据：谁解析 | 生长方式 |
|---|---|---|---|---|
| `I` | 指令码 | 加 = `0x09` | 汇编器（`isa.py`） | **冻结**：只吃 RESERVED 槽位，加新指令要改规范+实现+测试 |
| `N` | 名词码 | 主 = `entry` | 语法/语义 | 版本化：随词典版本与补丁生长 |
| `Q` | 限定码 | 大 = `>` | 词法→语法（收窄候选） | 版本化 |
| `S` | 结构码 | 若 = `if` | 语法（决定结合与层级） | 版本化；连接词先 reserved |

**为什么结构码必须单列**：`的/与/则` 既不指称也不限定，只管结合。混进限定码会让"限定"
同时承担收窄与结合两种语义，最终无法回答"这个字到底在限定什么"。

**为什么指令码必须冻结**：字节码是持久化格式（`.bin` 会被存盘、被反汇编、被别的工具读）。
一个已发布的字节码值改含义，等于让所有历史 `.bin` 静默变义。

## 4. 文件格式

### 4.1 base 词典 `data/lexicon/base.hjlex`

UTF-8 文本，一行一个 JSON。第 1 行是头部：

```json
{"format":"hjlex","version":1,"note":"..."}
```

其余每行一个词条：

| 字段 | 必填 | 说明 |
|---|---|---|
| `id` | 是 | 全局唯一，约定 `<类>.<形>`，如 `Q.大`、`I.加` |
| `form` | 是 | 形 |
| `cls` | 是 | `I` / `N` / `Q` / `S` |
| `slot` | 是 | `src.stmt` / `src.op` / `src.name` / `src.conn` / `asm.op` |
| `code` | 是 | 该槽位上的机器表示 |
| `sense` | 是 | 一句话释义（给人看，也给报错用） |
| `status` | 否 | `active`（默认）/ `reserved` / `retired` |
| `note` | 否 | 备注 |

`reserved` 的含义：**已登记字形与码位，但语法不启用**。它不进入任何解析表，因此不改变
现有程序的行为；它的作用是防止同一个字形被别处抢注成别的意思。

### 4.2 补丁 `data/lexicon/patches/*.hjlexp`

第 1 行必须是 header：

```json
{"op":"header","target":"sha256:<base 文件字节的 sha256>","status":"verified","author":"...","date":"...","note":"..."}
```

`status` 取 `draft` / `verified` / `deprecated`，缺省视为 `verified`。**只有 `verified` 的补丁参与
语义判断**；其余补丁被跳过并记入 `Lexicon.skipped`，由 `hj lex` 显示——不会静默消失。

其后每行一个操作，**只允许三种**：

| op | 形状 | 规则 |
|---|---|---|
| `+` | `{"op":"+","entry":{...完整词条...}}` | id 已存在 → 拒绝 |
| `~` | `{"op":"~","id":"...","why":"...","set":{字段:新值}}` | 目标不存在 → 拒绝；`why` 为空 → 拒绝；改 `id/form/cls` → 拒绝（改身份等于新增）；改 `code/slot/status` → 拒绝（行为字段只能"新增 + 退役"）；只允许改 `sense` / `note` |
| `-` | `{"op":"-","id":"...","why":"..."}` | 目标不存在 → 拒绝；只把状态置 `retired`，**条目保留**用于审计 |

`why` 是硬要求：覆盖与退役都在改变语言的含义，必须留下"为什么"，否则半年后没人能解释
为什么 `Q.等` 的释义变了。

**为什么 `code/slot/status` 不许覆盖**：`code` 换了，同一个 `id` 在旧程序里是加法、在新程序里
是别的意思，而 id 没变——语义悄悄漂移，任何"指纹/版本"都抓不住。正确做法是 `+` 一个新 id、
`-` 退役旧 id，让变化在词条层面可见。

对应测试：`test_override_requires_why`、`test_override_cannot_change_identity`、
`test_override_cannot_change_behavior_fields`、`test_retire_keeps_entry_for_audit`、
`test_duplicate_add_rejected`。

### 4.3 指纹与加载顺序

1. 读 base，算 `sha256:<hex>` 作为本次加载的指纹；
2. 按**文件名排序**依次应用 `patches/*.hjlexp`；
3. 每个补丁的 `target` 必须等于 base 指纹，否则**拒绝加载**（防止补丁打在错版本上）；
4. `status` 不是 `verified` 的补丁跳过应用，记入 `skipped`，由 `hj lex` 显式列出；
5. 补丁之间不互相校验指纹——它们都锚定同一个 base，顺序由文件名决定，因此"001 → 002"
   的覆盖结果是确定的（`test_patch_order_is_deterministic`）。

指纹不符时的报错要同时打印期望值与实际值，并点明"补丁打到了别的版本上"。

## 5. 与既有文件的关系

| 文件 | 角色 | 约束 |
|---|---|---|
| `spec/isa.md` / `src/hj/isa.py` | **指令码的真源** | `I` 类词条的 `code` 必须与 `isa.OPS` 一致 |
| `data/lexicon/base.hjlex` | 形的登记簿 | `I` 类由 `build/gen_lexicon.py` 从 `isa.py` 生成 |
| `src/hj/lexer.py` | 从词典建词表 | 不得再出现任何汉字硬编码表 |
| `src/hj/parser.py` | 按 KW 分派语句 | 不再自带第二份关键字表 |

漂移由测试兜住：`test_instruction_class_matches_isa` 断言 `I` 类与 `isa.OPS` 完全相等。

## 6. 生长规则（三档）

| 档 | 对象 | 手段 | 回滚 |
|---|---|---|---|
| 冻结 | `I` 类、结构码的语法角色 | 只吃 RESERVED 槽位；改语义一律禁止 | 回退代码版本 |
| 版本化 | `N` / `Q` / `S` 类 | 词典版本 + 补丁文件 | 删除/改写补丁文件即可 |
| 局部 | 源文件内的变量名、函数名 | 不经词典，按作用域解析 | 无（不落盘） |

**不允许第四档**：任何"在源码里临时给某个字赋一个新意思"的写法都必须被拒绝。否则唯一性
无法在编译期验证，白皮书"同一套字符—编码映射"的命题就落空了。

## 7. 落子无悔：产物必须携带语义环境

"落子无悔"在工程上的含义是：**语义判定一旦通过，后续阶段不再重新解释**。为此编译产物
（`.sym`）必须记录三项凭证，缺一不可：

| 凭证 | 字段 | 作用 |
|---|---|---|
| 词典指纹 | `dict.fingerprint` | 证明这次编译用的是哪一版词典 |
| 生效补丁 | `dict.patches` | 证明这版词典上叠了哪些补丁 |
| AST 哈希 | `ast.canonical_sha256` | 证明语义分析通过的那棵树没有被后续阶段改写 |

规则：

1. 指纹与风险都由编译器写入，**不允许手工编辑**（手改即失去证明力）；
2. 执行 `.bin` 时若指纹与当前词典不一致，CLI **警告但不阻断**——阻断会让"升级词典"
   变成"所有旧产物全废"，代价过大；宁可让人看见警告后再决定重新编译；
3. 手写汇编或旧产物没有这两项，CLI 提示"无法核对语义环境"，不假装有凭证；
4. `.bin` 头部暂不写指纹（那需要版本号升到 2，会打断现有 `.bin`）；该变更排在 P2.5。

对应测试：`tests/test_lockstep.py`（4 项）。

## 8. 当前实现边界（不是 bug，是范围）

1. **`N` 类不强制**：`Q`/`S`/`I` 三类必须经词典裁决；`N` 类目前只登记了 `主`（程序入口），
   用户自定义的变量名/函数名仍是"局部名"，不经词典。强制名词绑定需要 P2 的 `导入` 声明，
   否则会破坏所有现有源码。
2. **跨句指代不做**：`它/其/该` 的唯一化需要上下文状态机，属于 P2/P3。本规范只保证
   "单句内、给定槽位"的唯一性。
3. **连接词未启用**：`的/与/则` 以 `reserved` 登记，不进入解析表，因此现在写 `的` 仍被当作
   普通名字（`test_reserved_connection_words_stay_names`）。
4. **K1 已修复（P1.4）**：词法改为"先取最长字母/汉字/数字串，整串恰好是登记词才成词"，
   因此 `加一` 是名字、`加` 是运算符。代价是汉字运算符两侧必须分隔：`1加2`、`负5` 不再合法，
   必须写 `1 加 2`、`负 5`（与 Python 的 `and`/`or` 同一规则）。见 `spec/grammar.ebnf` 词法节
   与 `tests/test_boundaries.py::TestWordBoundary`。

## 9. 验收映射

| 条款 | 测试 |
|---|---|
| 四类齐全、`I` 与 `isa` 一致 | `test_base_has_four_classes`、`test_instruction_class_matches_isa` |
| 同形多码靠槽位区分 | `test_same_form_two_codespaces` |
| 无义项 | `test_no_sense` |
| 歧义硬报错并给来源 | `test_ambiguous_lists_candidates_and_sources` |
| 覆盖须写理由、不可改身份 / 行为字段 | `test_override_requires_why`、`test_override_cannot_change_identity`、`test_override_cannot_change_behavior_fields` |
| 退役保留审计 | `test_retire_keeps_entry_for_audit`、`test_retired_entry_ignored_by_resolve` |
| 指纹校验 | `test_fingerprint_mismatch_rejected` |
| 补丁顺序确定 | `test_patch_order_is_deterministic` |
| 非 verified 补丁跳过 | `test_draft_patch_is_skipped` |
| 词法真的由词典驱动 | `test_retiring_operator_removes_it_from_lexer` |
| 登记字当变量时给准确报错 | `test_reserved_word_as_variable_has_clear_error` |
| 产物携带语义环境且可读回 | `test_compile_records_environment`、`test_sym_roundtrip_keeps_metadata`、`test_ast_hash_is_stable_and_source_sensitive`、`test_handwritten_assembly_has_no_environment` |
