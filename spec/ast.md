# 统一 AST 规范

AST 是汉界 / Python 子集 / C 子集 / HVM 反编译四条前端与四类代码生成器之间的唯一枢纽。往返判定只看本文件定义的规范化结果。

## 1. 节点

| 节点 | 字段 | 说明 |
|---|---|---|
| Program | body | 顶层 `FuncDef` 序列 |
| FuncDef | name, params, body | 参数名列表，最多 4 个 |
| VarDecl | name, value | 显式声明；P1 用首次赋值隐式产生 |
| Assign | name, value | |
| If | cond, then, orelse | `orelse` 为空时必须是 `None`，不是 `[]` |
| While | cond, body | |
| Return | value | 无值返回时 `value is None` |
| Break | — | P2 才有代码生成 |
| Continue | — | 同上 |
| Call | name, args | |
| Print | arg | `印(...)`，独立节点而非 Call 的特例 |
| BinOp | op, left, right | op ∈ `+ - * / %` |
| UnaryOp | op, operand | op ∈ `-` |
| Compare | op, left, right | op ∈ `== != > < >= <=` |
| Literal | value | Python `int` 或 `str` |
| Name | id | 变量引用 |
| ExprStmt | expr | 调用语句 |

每个节点带 `line`（仅用于报错，规范化时丢弃）。

## 2. 规范化规则（往返比较的唯一口径）

1. 丢弃 `line`、注释、缩进信息；
2. `Literal` 用 Python 原生类型，不做常量折叠、不做进制归一（`0x10` 在汉界里不合法，无需处理）；
3. 空 `orelse` 写 `None`，空 `body` 写 `[]`；
4. 汉字运算符在**词法层**折成符号（`大等` → `>=`），AST 里不出现汉字算符；
5. 序列化固定用 `json.dumps(obj, ensure_ascii=False, sort_keys=True)`；
6. 函数顺序保持源序，不做重排——顺序本身是可比对的结构信息。

## 3. 规范化示例

`tests/cases/a_square.hj` 的 `ast_nodes.canonical()` 输出（缩进仅为可读性，实际是单行 JSON）：

```json
{
  "body": [
    {
      "kind": "FuncDef",
      "name": "平方",
      "params": ["甲"],
      "body": [
        {"kind": "Return", "value": {
          "kind": "BinOp", "op": "*",
          "left": {"kind": "Name", "id": "甲"},
          "right": {"kind": "Name", "id": "甲"}}}
      ]
    },
    {
      "kind": "FuncDef",
      "name": "主",
      "params": [],
      "body": [
        {"kind": "Assign", "name": "甲", "value": {"kind": "Literal", "value": 5}},
        {"kind": "ExprStmt", "expr": {
          "kind": "Call", "name": "平方", "args": [{"kind": "Name", "id": "甲"}]}},
        {"kind": "Print", "arg": {"kind": "Name", "id": "甲"}}
      ]
    }
  ],
  "kind": "Program"
}
```

每个节点都带 `kind` 标签：没有它，`If` 与 `While` 这类同形节点无法区分。
字段顺序由 `sort_keys` 决定，唯一真源是 `src/hj/ast_nodes.py`。

## 4. 各前端的义务

| 前端 | 必须 | 禁止 |
|---|---|---|
| 汉界 parser | 产出全部节点 | 在语法层做类型推断 |
| Python 子集 parser | 只接受 `def/return/if/elif/else/while/赋值/print/算术比较` | 静默忽略 `class`、`import`、列表、f-string；遇到即报错并给行列 |
| C 子集 parser | 只接受 `int` 函数、局部 `int` 变量、`if/else/while/return/printf("字面量")` | 指针、结构体、数组、宏 |
| HVM 反编译器 | 从字节码重建同构节点 | 在无法识别时猜测结构；不能识别就报错或降级为 `函数_N` |

## 5. 往返不变量

- `hj → py → hj`：规范化 AST 相等；
- `hj → c → hj`：同上；
- `hj → hvm → hj`：节点结构相等，函数名由 `.sym` 恢复（无 `.sym` 时只比较结构，名字忽略）。

不满足任一条，按白皮书 5.2 视为架构缺陷。
