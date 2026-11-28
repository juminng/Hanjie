"""汇总《汉界 C++ 补全总表》：语言层补点 + 前端方案 + 运行时指令缺口。

数据：build/reports/_cppgap/out_gap_*.json（子代理调研，含官方原文与中文翻译）
      + 本脚本内置的运行时指令行（依据 spec/isa.md 的保留槽位）
产物：build/reports/汉界-C++补全总表-v1.xlsx
"""
from __future__ import annotations

import glob
import json
from pathlib import Path

import openpyxl
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

ROOT = Path(__file__).resolve().parents[1]
D = ROOT / "build" / "reports" / "_cppgap"
DST = ROOT / "build" / "reports" / "汉界-C++补全总表-v1.xlsx"
HEAD = "1F4E78"
HDRS = ["分区", "子类", "项目", "中文转译建议", "建议理由", "说明",
        "资料原文", "原文中文翻译", "出处", "阶段", "工作量", "备注"]

RESERVED = "0x05–0x07、0x0E–0x0F、0x1D–0x1F、0x23–0x7F 保留（RESERVED），译码报「非法操作码」"


def runtime_rows():
    """运行时缺口：每条 = 一条建议新增的 HVM 指令。"""
    def row(sub, item, word, why, desc, opcode, stage, work, note="", src=None, tr=None):
        return {
            "分区": "运行时", "子类": sub, "项目": item, "中文转译建议": word,
            "建议理由": why, "说明": desc,
            "资料原文": src or RESERVED,
            "原文中文翻译": tr or "上述保留槽位是 spec/isa.md §5 划定的可新增指令范围。",
            "出处": "spec/isa.md §5", "阶段": stage, "工作量": work,
            "备注": note or f"建议操作码 {opcode}",
        }

    return [
        row("位运算", "按位与 &", "位与", "与逻辑「先判」区分，强调按位", "逐位相与", "0x23", "P0", "S",
            "C++ 的 & 既作按位又作取地址，需按上下文分槽位", src="bitwise AND：逐位相与，常用于掩码与位域",
            tr="按位与：对两个整数的每一位分别做逻辑与。"),
        row("位运算", "按位或 |", "位或", "单字「或」已被逻辑 or 占用", "逐位相或", "0x24", "P0", "S"),
        row("位运算", "按位异或 ^", "位异", "异或取「异」的核对义", "逐位相异或", "0x25", "P0", "S"),
        row("位运算", "按位取反 ~", "位反", "与逻辑「取反」区分", "逐位取反", "0x26", "P0", "S"),
        row("位运算", "左移 <<", "左移", "与右移成对", "左移 n 位，低位补 0", "0x27", "P0", "S"),
        row("位运算", "右移 >>", "右移", "算术/逻辑右移由类型决定", "右移 n 位", "0x28", "P0", "S"),
        row("字节访问", "按字节载入", "载字", "字 = 字节，与「载」(" + "32 位" + ")区分", "从内存取 1 字节并按无符号扩展", "0x29", "P0", "S",
            "字符串与 char 运算的前提"),
        row("字节访问", "按字节存储", "存字", "与「存」成对", "把 1 字节写入内存", "0x2A", "P0", "S"),
        row("字节访问", "按半字载入", "载半", "半字 = 16 位", "取 2 字节（wchar_t/char16_t）", "0x2B", "P0", "S"),
        row("字节访问", "按半字存储", "存半", "与「载半」成对", "写 2 字节", "0x2C", "P0", "S"),
        row("浮点", "浮点载入", "载浮", "浮点寄存器独立", "载入 float/double 常量", "0x30", "P1", "M"),
        row("浮点", "浮点加", "加浮", "算术分整/浮两套", "浮点加法", "0x31", "P1", "M"),
        row("浮点", "浮点减", "减浮", "同上", "浮点减法", "0x32", "P1", "M"),
        row("浮点", "浮点乘", "乘浮", "同上", "浮点乘法", "0x33", "P1", "M"),
        row("浮点", "浮点除", "除浮", "同上", "浮点除法", "0x34", "P1", "M"),
        row("浮点", "浮点比较", "比浮", "比较结果写条件位", "浮点大小比较", "0x35", "P1", "M"),
        row("浮点", "浮点转整数", "化整", "「化」表示类型转换", "截断或舍入为整数", "0x36", "P1", "S"),
        row("浮点", "整数转浮点", "化浮", "与「化整」成对", "整数提升为浮点", "0x37", "P1", "S"),
        row("64 位", "长整数加", "加长", "长 = 64 位", "64 位加法（寄存器对或 FP 寄存器对）", "0x42", "P2", "L"),
        row("64 位", "长整数减", "减长", "同上", "64 位减法", "0x43", "P2", "L"),
        row("64 位", "长整数乘", "乘长", "同上", "64 位乘法", "0x44", "P2", "L"),
        row("64 位", "长整数比较", "比长", "同上", "64 位比较", "0x45", "P2", "L"),
        row("堆", "分配", "分配", "与「释放」成对", "从堆分配 n 字节，返回指针", "0x40", "P1", "M",
            "当前内存固定 64 KiB，需引入堆区"),
        row("堆", "释放", "释放", "同上", "归还堆块", "0x41", "P1", "M"),
        row("I/O", "读", "读取", "与「写入」成对", "按文件描述符读入缓冲区", "0x50", "P2", "M"),
        row("I/O", "写", "写入", "同上", "按文件描述符写出缓冲区", "0x51", "P2", "M"),
        row("异常", "抛出", "抛出", "与词表「报告」区分", "构造异常对象并开始栈展开", "—", "P2", "L",
            "建议先在运行时层实现，不进 ISA（见 spec/isa.md §7 的约束）",
            src="异常展开需要逐帧清理；ISA 里没有清理指令，属运行时职责",
            tr="栈展开：从抛出点逐层退栈，调用每层的清理逻辑，直到匹配到 catch。"),
        row("虚调用", "间接调用", "跳寄", "已有指令，复用", "跳转到寄存器保存的地址（虚表项）", "0x1B", "P1", "S",
            "无需新指令；缺的是编译器侧的虚表布局约定"),
    ]


def frontend_rows():
    """前端方案对比：每条是一个可选技术路线。"""
    def row(item, word, why, desc, quote, tr, url, stage, work, note):
        return {"分区": "前端", "子类": "解析方案", "项目": item, "中文转译建议": word,
                "建议理由": why, "说明": desc, "资料原文": quote, "原文中文翻译": tr,
                "出处": url, "阶段": stage, "工作量": work, "备注": note}

    return [
        row("自写递归下降子集（扩展现有 parser_c）", "（不涉及命名）", "现有 parser_c 已是这个路子，改造成本最低",
            "在现有 C 子集解析器上加 struct/指针/数组/类与成员，语法表自己维护",
            "（方案说明，未逐字引用官方文档）", "—", "spec/py-c-subset.md", "P0", "M",
            "优点是可控、无外部依赖；缺点是只能覆盖手写的那一块语法"),
        row("clang -Xclang -ast-dump=json", "（不涉及命名）", "只要一个命令行开关，不用链接任何库",
            "调用 clang 输出 JSON AST，汉界侧写一个 JSON→汉界 AST 的转换器",
            "（方案说明，未逐字引用官方文档）", "—", "https://clang.llvm.org/docs/JSONCompilationDatabase.html",
            "P2", "M", "依赖本机安装 clang；覆盖全 C++；需处理 JSON 体积"),
        row("libclang（Python 绑定 clang.cindex）", "（不涉及命名）", "官方 C 接口，Python 可直接调",
            "用 libclang 的游标 API 遍历 AST，覆盖完整 C++ 语法与部分语义",
            "（方案说明，未逐字引用官方文档）", "—", "https://clang.llvm.org/doxygen/group__CINDEX.html",
            "P2", "M", "需随包携带 libclang 二进制（约 60 MB），许可证 Apache-2.0 with LLVM exceptions"),
        row("Clang 插件（ASTConsumer）", "（不涉及命名）", "能拿到最完整的语义信息（类型、模板实例化）",
            "写 C++ 插件挂在 clang 前端，遍历 ASTConsumer 后输出汉界 AST",
            "（方案说明，未逐字引用官方文档）", "—", "https://clang.llvm.org/docs/Plugins.html",
            "P2", "L", "需要编译工具链与匹配的 clang 版本，分发成本最高"),
        row("tree-sitter-cpp", "（不涉及命名）", "几 KB 的增量解析库，适合编辑器内实时解析",
            "拿到语法树（CST），无类型与语义信息，需要自己在树上做语义分析",
            "（方案说明，未逐字引用官方文档）", "—", "https://tree-sitter.github.io/tree-sitter/",
            "P1", "M", "许可证 MIT；适合「边打边解析」，不适合做完整语义"),
        row("cppyy / Cling（运行时反射）", "（不涉及命名）", "能直接调用 C++，但不是翻译",
            "基于 JIT 的运行时桥接，可执行 C++ 但不产出汉界 AST",
            "（方案说明，未逐字引用官方文档）", "—", "https://cppyy.readthedocs.io/",
            "不建议", "L", "路线不同：它是「调用 C++」而不是「翻译 C++」"),
        row("pycparser 改造", "（不涉及命名）", "现成的 C99 解析器",
            "只支持 C99，不支持类/模板/lambda，改造成本高于自写",
            "（方案说明，未逐字引用官方文档）", "—", "https://github.com/eliben/pycparser",
            "不建议", "L", "C++ 特性完全缺失"),
        row("混合：tree-sitter 递增量解析 + 自写语义", "（不涉及命名）", "兼顾编辑器体验与实现成本",
            "用 tree-sitter 拿 CST 做语法层，自写语义分析只处理汉界要用的子集",
            "（方案说明，未逐字引用官方文档）", "—", "https://tree-sitter.github.io/tree-sitter/",
            "P1", "M", "推荐路线：先能解析，再逐块加语义"),
    ]


def main():
    rows = []
    for f in sorted(glob.glob(str(D / "out_gap_*.json"))):
        for r in json.load(open(f, encoding="utf-8")):
            if r.get("子类") == "前端方案":
                continue  # 该片产出的是 C++ 特性行，已由 frontend_rows() 取代
            rows.append(r)
    agent_n = len(rows)
    rows += runtime_rows()
    rows += frontend_rows()

    order = {"P0": 0, "P1": 1, "P2": 2}
    rows.sort(key=lambda r: (order.get(r.get("阶段"), 9), r.get("分区", ""), r.get("子类", ""), r["项目"]))

    wb = openpyxl.Workbook()
    s0 = wb.active
    s0.title = "说明"
    notes = [
        ("这张表是什么", f"把「C++ → 汉界」需要补的三层——语言层、前端、运行时——拉成一张表，"
                       f"每条给出中文转译建议、建议理由、官方原文与中文翻译，共 {len(rows)} 条"
                       f"（子代理调研 {agent_n} 条 + 运行时指令 {len(rows) - agent_n} 条）。"),
        ("怎么看", "「资料原文」是从官方文档逐字摘录的英文一句，「原文中文翻译」是它的中文；"
                "您对照这两列 + 「说明」，判断「中文转译建议」这个词是否恰如其分。"),
        ("阶段", "P0 = 打通 C 子集与位运算/字节访问（不补就跑不了 C 指针与字符串）；"
                "P1 = 类、lambda、堆、浮点；P2 = 模板、异常、64 位、I/O、协程。"),
        ("工作量", "S ≤ 1 天，M ≤ 3 天，L > 3 天（按单人估算，不含测试）。"),
        ("运行时出处", "运行时各行的「资料原文」引用的是 spec/isa.md §5 的保留槽位约定——"
                    "新增指令只能落在 0x05–0x07、0x0E–0x0F、0x1D–0x1F、0x23–0x7F 这些空格里。"),
        ("前端结论", "clang AST 覆盖最全但要带 libclang 二进制（约 60 MB）且许可证为 Apache-2.0 with LLVM exceptions；"
                  "tree-sitter-cpp 轻（几百 KB）但只给语法树、无类型信息；自写子集最可控但只能到 C++ 的一小块。"
                  "建议：P0 自写子集 + tree-sitter 兜底，P2 再评估 clang。"),
    ]
    for i, (k, v) in enumerate(notes, 1):
        a, b = s0.cell(i, 1), s0.cell(i, 2)
        a.value, b.value = k, v
        a.font = Font(bold=True)
        b.alignment = Alignment(wrap_text=True, vertical="top")
    s0.column_dimensions["A"].width = 16
    s0.column_dimensions["B"].width = 104

    ws = wb.create_sheet("补全总表")
    for i, h in enumerate(HDRS, 1):
        c = ws.cell(1, i)
        c.value = h
        c.font = Font(bold=True, color="FFFFFF")
        c.fill = PatternFill("solid", fgColor=HEAD)
        c.alignment = Alignment(horizontal="center", wrap_text=True)
    ws.freeze_panes = "C2"
    fill = {"P0": "C6EFCE", "P1": "FFEB9C", "P2": "FFC7CE"}
    for r, row in enumerate(rows, 2):
        for c, h in enumerate(HDRS, 1):
            cell = ws.cell(r, c)
            cell.value = row.get(h, "")
            cell.alignment = Alignment(vertical="top", wrap_text=(c in (4, 5, 6, 7, 8, 12)))
        ws.cell(r, 10).fill = PatternFill("solid", fgColor=fill.get(row.get("阶段"), "FFFFFF"))
    widths = [9, 13, 16, 12, 20, 30, 38, 40, 34, 6, 6, 34]
    for i, w in enumerate(widths, 1):
        ws.column_dimensions[get_column_letter(i)].width = w
    ws.auto_filter.ref = f"A1:L{len(rows) + 1}"

    # 路线
    rd = wb.create_sheet("路线")
    heads = ["阶段", "语言层", "前端", "运行时", "出口判据"]
    for i, h in enumerate(heads, 1):
        c = rd.cell(1, i)
        c.value = h
        c.font = Font(bold=True, color="FFFFFF")
        c.fill = PatternFill("solid", fgColor=HEAD)
    plan = [
        ["P0（打通 C 子集）", "若/当/定义 之外补：指针、数组、结构体访问", "自写子集扩到 struct/指针/数组",
         "位运算 6 条 + 字节/半字 4 条", "能编译并跑通 C 语言入门 20 例"],
        ["P1（面向对象）", "类、构造/析构、继承、虚函数、lambda、RAII", "自写子集 + tree-sitter 语法兜底",
         "堆 2 条 + 浮点 8 条", "能译 C++ 类与闭包的最小样例 30 例"],
        ["P2（现代 C++）", "模板、概念、异常、协程", "评估 clang AST / libclang",
         "64 位 4 条 + I/O 2 条 + 异常展开（运行时层）", "能译 STL 容器与算法调用"],
    ]
    for i, row in enumerate(plan, 2):
        for j, v in enumerate(row, 1):
            c = rd.cell(i, j)
            c.value = v
            c.alignment = Alignment(wrap_text=True, vertical="top")
        rd.cell(i, 1).fill = PatternFill("solid", fgColor=fill.get(row[0][:2], "FFFFFF"))
    for i, w in enumerate([20, 34, 30, 30, 30], 1):
        rd.column_dimensions[get_column_letter(i)].width = w

    # 资料索引
    idx = wb.create_sheet("资料索引")
    for i, h in enumerate(["出处", "条数", "说明"], 1):
        c = idx.cell(1, i)
        c.value = h
        c.font = Font(bold=True, color="FFFFFF")
        c.fill = PatternFill("solid", fgColor=HEAD)
    stat = {}
    for r in rows:
        src = r.get("出处", "")
        stat[src] = stat.get(src, 0) + 1
    for i, (k, v) in enumerate(sorted(stat.items(), key=lambda kv: -kv[1]), 2):
        idx.cell(i, 1).value = k
        idx.cell(i, 2).value = v
        idx.cell(i, 3).value = "官方文档" if k.startswith("http") else "本项目规范"
    idx.column_dimensions["A"].width = 78
    idx.column_dimensions["B"].width = 8
    idx.column_dimensions["C"].width = 16

    wb.save(DST)
    print("saved", DST, "| 行", len(rows))
    print("按分区：", {k: sum(1 for r in rows if r["分区"] == k) for k in ("语言层", "前端", "运行时")})
    print("按阶段：", {k: sum(1 for r in rows if r["阶段"] == k) for k in ("P0", "P1", "P2")})


if __name__ == "__main__":
    main()
