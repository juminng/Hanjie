"""汉界 AST → C（P2b-C）。

标识符 ASCII 化：函数 `f<k>`（入口是 `main`）、参数 `p<k>_<i>`、局部变量 `v<k>_<i>`，
原汉字名与生成名的对应关系写进文件头的 `/* hj-map ... */` 块，`parser_c` 靠它把
AST 还原成汉字名。理由与取舍见 `spec/py-c-subset.md` §8。

两条与语义有关的硬约定：
1. 局部变量一律初始化为 0——HVM 的内存是零初始化的，C 的未初始化变量是垃圾值；
2. 非入口函数必须在所有路径上 `返`，否则报错（C 里没有"HVM 残留值"这种东西）。
"""

from __future__ import annotations

import json

from . import ast_nodes as A
from .errors import HJError

CMP = {"==": "==", "!=": "!=", ">": ">", "<": "<", ">=": ">=", "<=": "<="}
BIN = {"+": "+", "-": "-", "*": "*", "/": "/", "%": "%", "**": "**",
       "&": "&", "|": "|", "^": "^", "<<": "<<", ">>": ">>"}
TYPE = "int32_t"

_C_ESC = {'\\': '\\\\', '"': '\\"', "\n": '\\n', "\r": '\\r', "\t": '\\t'}


def c_quote(text: str) -> str:
    """把字符串写成 C 字面量。

    不能复用 json.dumps：JSON 把控制字符转成 \\uXXXX，而 C11 规定通用字符名
    不得表示 < 0xA0 的字符（漏洞审查 A4）。这里改用八进制转义，任何字节都能写。
    """
    out = ['"']
    for ch in text:
        if ch in _C_ESC:
            out.append(_C_ESC[ch])
        elif ord(ch) < 0x20 or ord(ch) == 0x7F:
            out.append("\\%03o" % ord(ch))
        else:
            out.append(ch)
    out.append('"')
    return "".join(out)


from .codegen_hvm import returns_on_all_paths  # 同一判据，不复制第二份


class CodeGenC:
    def __init__(self, program: A.Program):
        self.program = program
        self.funcs = [n for n in program.body if isinstance(n, A.FuncDef)]
        self.cname: dict[str, str] = {}
        self.map_lines: list[tuple[str, str]] = []
        self.folded: dict[str, str] = {}
        self.strheap: set[str] = set()
        for idx, fd in enumerate(self.funcs, 1):
            c = "main" if fd.name == "主" else f"f{idx}"
            self.cname[fd.name] = c
            self.map_lines.append((c, fd.name))

    # ------------------------------------------------------------ 名字映射

    def plan(self, fd: A.FuncDef, idx: int):
        """返回 (hj名→C名, 参数C名列表, 局部C名列表)。"""
        mapping: dict[str, str] = {}
        params: list[str] = []
        for j, p in enumerate(fd.params, 1):
            c = f"p{idx}_{j}"
            mapping[p] = c
            params.append(c)
            self.map_lines.append((c, p))
        locals_: list[str] = []
        for name in self._collect_names(fd.body):
            if name in mapping:
                continue
            c = f"v{idx}_{len(locals_) + 1}"
            mapping[name] = c
            locals_.append(c)
            self.map_lines.append((c, name))
        return mapping, params, locals_

    def _collect_names(self, stmts) -> list[str]:
        out: list[str] = []
        stack = list(stmts)
        while stack:
            node = stack.pop(0)
            if isinstance(node, (A.Assign, A.ArrayDecl, A.IndexAssign)):
                if node.name not in out:
                    out.append(node.name)
            elif isinstance(node, A.If):
                stack.extend(node.then)
                stack.extend(node.orelse or [])
            elif isinstance(node, A.While):
                stack.extend(node.body)
        return out

    def _collect_arrays(self, stmts) -> set[str]:
        out: set[str] = set()
        stack = list(stmts)
        while stack:
            node = stack.pop(0)
            if isinstance(node, A.ArrayDecl):
                out.add(node.name)
            elif isinstance(node, A.If):
                stack.extend(node.then)
                stack.extend(node.orelse or [])
            elif isinstance(node, A.While):
                stack.extend(node.body)
        return out

    def _collect_floats(self, stmts) -> set[str]:
        out: set[str] = set()
        stack = list(stmts)
        while stack:
            node = stack.pop(0)
            if isinstance(node, A.Assign):
                if self._is_float(node.value, out):
                    out.add(node.name)
                else:
                    out.discard(node.name)
            elif isinstance(node, A.If):
                stack.extend(node.then)
                stack.extend(node.orelse or [])
            elif isinstance(node, A.While):
                stack.extend(node.body)
        return out

    def _is_float(self, node, floats: set[str]) -> bool:
        if isinstance(node, A.Literal):
            return isinstance(node.value, float)
        if isinstance(node, A.Name):
            return node.id in floats
        if isinstance(node, A.Call):
            if node.name == "化浮":
                return True
            return False
        if isinstance(node, A.BinOp):
            return self._is_float(node.left, floats) or self._is_float(node.right, floats)
        if isinstance(node, A.UnaryOp):
            return self._is_float(node.operand, floats)
        return False

    # ------------------------------------------------------------ 字符串收集（v1.57）

    def _fold_str(self, node, folded: dict[str, str]) -> str | None:
        if isinstance(node, A.Literal) and isinstance(node.value, str):
            return node.value
        if isinstance(node, A.Name):
            return folded.get(node.id)
        if isinstance(node, A.Call) and node.name == "接" and len(node.args) == 2:
            a = self._fold_str(node.args[0], folded)
            b = self._fold_str(node.args[1], folded)
            return a + b if a is not None and b is not None else None
        return None

    def _is_strheap(self, node, folded: dict[str, str], heap: set[str]) -> bool:
        if isinstance(node, A.Name):
            return node.id in heap
        if isinstance(node, A.Call):
            if node.name == "串读":
                return True
            if node.name == "接":
                return self._fold_str(node, folded) is None
        return False

    def _collect_strings(self, stmts) -> tuple[dict[str, str], set[str]]:
        """返回 (编译期字符串常量表, 堆串变量集合)。"""
        folded: dict[str, str] = {}
        heap: set[str] = set()
        stack = list(stmts)
        while stack:
            node = stack.pop(0)
            if isinstance(node, A.Assign):
                text = self._fold_str(node.value, folded)
                if text is not None:
                    folded[node.name] = text
                    heap.discard(node.name)
                elif self._is_strheap(node.value, folded, heap):
                    heap.add(node.name)
                    folded.pop(node.name, None)
            elif isinstance(node, A.If):
                stack.extend(node.then)
                stack.extend(node.orelse or [])
            elif isinstance(node, A.While):
                stack.extend(node.body)
        return folded, heap

    # ------------------------------------------------------------ 生成

    def gen(self) -> str:
        # 先统一分配名字，保证映射表只写一次、原型与定义一致
        plans = {idx: self.plan(fd, idx) for idx, fd in enumerate(self.funcs, 1)}
        lines = [
            "/* 由 汉界 生成（hj to --to c）。标识符已 ASCII 化，",
            " * 原汉字名见下方 hj-map 块；parser_c 依赖它还原 AST。 */",
            "#include <stdint.h>",
            "#include <stdio.h>",
            "#include <stdlib.h>",
            "#include <string.h>",
            "",
            "/* 动态字符串运行时（v1.57；parser_c 遇到 static 函数整体跳过） */",
            "static char *hj_read(int32_t n) {",
            "    char *p = (char *)malloc((size_t)n + 1);",
            "    size_t got = fread(p, 1, (size_t)n, stdin);",
            "    p[got] = 0;",
            "    return p;",
            "}",
            "static char *hj_concat(const char *a, const char *b) {",
            "    size_t la = strlen(a), lb = strlen(b);",
            "    char *p = (char *)malloc(la + lb + 1);",
            "    memcpy(p, a, la);",
            "    memcpy(p + la, b, lb);",
            "    p[la + lb] = 0;",
            "    return p;",
            "}",
            "static int32_t hj_byte(const char *p, int32_t i) {",
            "    return (int32_t)(unsigned char)p[i];",
            "}",
            "",
            "/* hj-map",
        ]
        lines += [f"{c} {hj}" for c, hj in self.map_lines]
        lines += ["*/", ""]

        for idx, fd in enumerate(self.funcs, 1):
            if fd.name != "主":
                lines.append(self._signature(fd, plans[idx][1]) + ";")
        lines.append("")

        for idx, fd in enumerate(self.funcs, 1):
            lines.extend(self.gen_func(fd, idx, plans[idx]))
            lines.append("")
        return "\n".join(lines).rstrip("\n") + "\n"

    def _signature(self, fd: A.FuncDef, params) -> str:
        c = self.cname[fd.name]
        if fd.name == "主":
            return "int main(void)"
        if not params:
            return f"{TYPE} {c}(void)"
        args = ", ".join(f"{TYPE} {p}" for p in params)
        return f"{TYPE} {c}({args})"

    def gen_func(self, fd: A.FuncDef, idx: int, plan) -> list[str]:
        mapping, params, locals_ = plan
        if fd.name != "主" and not returns_on_all_paths(fd.body):
            raise HJError(
                f"子集外：函数 {fd.name} 没有在所有路径上「返」（C 没有残留值语义）",
                fd.line,
            )
        arrays = self._collect_arrays(fd.body)          # 汉名集合
        arrays_c = {mapping[n] for n in arrays}          # C 名集合
        floats = self._collect_floats(fd.body)
        floats_c = {mapping[n] for n in floats}
        self.folded, self.strheap = self._collect_strings(fd.body)
        strvars_c = {mapping[n] for n in self.strheap} | {mapping[n] for n in self.folded}
        out = [self._signature(fd, params), "{"]
        scalars = [v for v in locals_
                   if v not in arrays_c and v not in floats_c and v not in strvars_c]
        if scalars:
            decl = ", ".join(f"{v} = 0" for v in scalars)
            out.append(f"    {TYPE} {decl};")
        if floats_c:
            out.append(f"    float {', '.join(f'{v} = 0' for v in locals_ if v in floats_c)};")
        for v in locals_:
            if v in arrays_c:
                out.append(f"    {TYPE} *{v} = 0;")
            elif v in strvars_c:
                out.append(f"    char *{v} = 0;")
        for stmt in fd.body:
            out.extend(self.stmt(stmt, mapping, 1))
        if fd.name == "主":
            out.append("    return 0;")
        out.append("}")
        return out

    # ------------------------------------------------------------ 语句

    def stmt(self, node, m: dict[str, str], depth: int) -> list[str]:
        pad = "    " * depth
        if isinstance(node, A.Assign):
            return [f"{pad}{m[node.name]} = {self.expr(node.value, m)};"]
        if isinstance(node, A.ArrayDecl):
            return [f"{pad}{m[node.name]} = malloc((({self.expr(node.size, m)})) * 4);"]
        if isinstance(node, A.IndexAssign):
            return [f"{pad}{m[node.name]}[{self.expr(node.index, m)}] = {self.expr(node.value, m)};"]
        if isinstance(node, A.Print):
            arg = node.arg
            text = self._fold_str(arg, self.folded)
            if text is not None:
                return [f'{pad}printf("%s\\n", {c_quote(text)});']
            if isinstance(arg, A.Name) and arg.id in self.strheap:
                return [f'{pad}printf("%s", {m[arg.id]});']
            return [f'{pad}printf("%d\\n", {self.expr(arg, m)});']
        if isinstance(node, A.Return):
            if node.value is None:
                raise HJError(f"子集外：不带值的「返」（C 需要返回表达式）", node.line)
            return [f"{pad}return {self.expr(node.value, m)};"]
        if isinstance(node, A.Break):
            return [f"{pad}break;"]
        if isinstance(node, A.Continue):
            return [f"{pad}continue;"]
        if isinstance(node, A.ExprStmt):
            if isinstance(node.expr, A.Call) and node.expr.name == "释放":
                return [f"{pad}free({m[node.expr.args[0].id]});"]
            if not isinstance(node.expr, A.Call):
                raise HJError("表达式语句只能是函数调用", node.line)
            return [f"{pad}{self.expr(node.expr, m)};"]
        if isinstance(node, A.If):
            out = [f"{pad}if {self.cond(node.cond, m)} {{"]
            for s in node.then:
                out += self.stmt(s, m, depth + 1)
            out.append(f"{pad}}}")
            if node.orelse:
                out[-1] = f"{pad}}} else {{"
                for s in node.orelse:
                    out += self.stmt(s, m, depth + 1)
                out.append(f"{pad}}}")
            return out
        if isinstance(node, A.While):
            out = [f"{pad}while {self.cond(node.cond, m)} {{"]
            for s in node.body:
                out += self.stmt(s, m, depth + 1)
            out.append(f"{pad}}}")
            return out
        raise HJError(f"子集外：语句 {type(node).__name__}", getattr(node, "line", 0))

    # ------------------------------------------------------------ 表达式

    def cond(self, node, m) -> str:
        if not isinstance(node, A.Compare):
            raise HJError("条件必须是比较表达式", node.line)
        return f"({self.expr(node.left, m)} {CMP[node.op]} {self.expr(node.right, m)})"

    def expr(self, node, m) -> str:
        if isinstance(node, A.Literal):
            if isinstance(node.value, str):
                return c_quote(node.value)
            if isinstance(node.value, float):
                return f"{node.value!r}f"  # f 后缀：字面量按 float32 舍入（对齐 HVM 位型）
            return str(node.value)
        if isinstance(node, A.Name):
            if node.id not in m:
                raise HJError(f"内部错误：变量 {node.id} 没有 C 名", node.line)
            return m[node.id]
        if isinstance(node, A.BinOp):
            return f"({self.expr(node.left, m)} {BIN[node.op]} {self.expr(node.right, m)})"
        if isinstance(node, A.UnaryOp) and node.op in ("-", "~"):
            return f"({node.op}{self.expr(node.operand, m)})"
        if isinstance(node, A.Call):
            if node.name == "释放":
                return f"free({m[node.args[0].id]})"
            if node.name == "化整":
                return f"((int32_t){self.expr(node.args[0], m)})"
            if node.name == "化浮":
                return f"((float){self.expr(node.args[0], m)})"
            if node.name == "写":
                return f"putchar({self.expr(node.args[0], m)})"
            if node.name == "读":
                return "getchar()"
            if node.name == "串读":
                return f"hj_read({self.expr(node.args[0], m)})"
            if node.name == "取字":
                return (f"hj_byte({self.expr(node.args[0], m)}, "
                        f"{self.expr(node.args[1], m)})")
            if node.name == "接":
                text = self._fold_str(node, self.folded)
                if text is not None:
                    return c_quote(text)
                return (f"hj_concat({self.expr(node.args[0], m)}, "
                        f"{self.expr(node.args[1], m)})")
            args = ", ".join(self.expr(a, m) for a in node.args)
            return f"{self.cname[node.name]}({args})" if args else f"{self.cname[node.name]}()"
        if isinstance(node, A.Index):
            if not isinstance(node.value, A.Name):
                raise HJError("子集外：下标基址只能是名字", node.line)
            return f"({m[node.value.id]}[{self.expr(node.index, m)}])"
        if isinstance(node, (A.ArrayDecl, A.IndexAssign)):
            raise HJError(f"子集外：{type(node).__name__} 只出现在语句位置", getattr(node, "line", 0))
        raise HJError(f"子集外：表达式 {type(node).__name__}", getattr(node, "line", 0))


def to_c(program: A.Program) -> str:
    return CodeGenC(program).gen()
