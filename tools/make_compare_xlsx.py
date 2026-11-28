"""生成「汉界 ⇄ Python ⇄ C」命令词对照工作簿，供人工审阅。

    python tools/make_compare_xlsx.py [输出路径]

数据来源（机器读取，不手抄）：
  data/lexicon/base.hjlex + patches/*.hjlexp   经 hj.lexicon.load() 合并后的**生效词典**
  spec/isa.md                                  HVM 指令表：操作码 / 助记符 / 表单 / 语义
  spec/grammar.ebnf                            源码语法（关键字与运算符的合法用法）

**必须走 lexicon.load() 而不是直接读 base 文件**：补丁会新增（每）、覆盖释义（等）、退役（则）。
早先直接读 base 时，表里同时漏了「每」、错用了「等」的旧释义、且把已退役的「则」当作在用——
这三处失真在本版已修正。人工维护的只有「Python / C 对应物」与「审阅提示」，这两列本来就是类比。
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.worksheet.datavalidation import DataValidation

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

from hj import lexicon as LX  # noqa: E402
from hj.errors import HJError  # noqa: E402

ISA = ROOT / "spec/isa.md"
OUT = ROOT / "build/reports/汉界_Python_C_对照表.xlsx"

HEAD_FILL = PatternFill("solid", fgColor="1F4E78")
HEAD_FONT = Font(bold=True, color="FFFFFF", size=10.5)
TITLE_FONT = Font(bold=True, size=15)
WARN_FILL = PatternFill("solid", fgColor="FFF2CC")
RETIRED_FILL = PatternFill("solid", fgColor="EDEDED")
THIN = Side(style="thin", color="B7B7B7")
BORDER = Border(left=THIN, right=THIN, top=THIN, bottom=THIN)
OPINION_OPTIONS = "同意,建议改名,建议删除,待议"

# 汉界词 → (Python, C, 说明与约束, 备注)。只写类比，不写「等价」。
MAP: dict[str, tuple[str, str, str, str]] = {
    # ---- 语句
    "定义": ("def 函数名(参数):", "int 函数名(int 参数) {…}",
             "声明函数；函数名与参数名可用汉字；参数最多 4 个（甲/乙/丙/丁）", "返回槽固定在 r0（甲）"),
    "若": ("if 条件:", "if (条件) {…}", "条件成立执行块；条件必须是比较表达式（语言不产生布尔值）", ""),
    "否": ("else:", "else {…}", "与「若」配对；没有 else-if 链，只能嵌套", ""),
    "当": ("while 条件:", "while (条件) {…}", "条件成立时循环；语言里没有 for", ""),
    "断": ("break", "break", "跳出最近一层「当」；只允许出现在循环内（语义分析期检查）", ""),
    "续": ("continue", "continue", "进入最近一层循环的下一轮；同样只允许在循环内", ""),
    "返": ("return [值]", "return 值;", "从函数返回，可无返回值", "无返回值的函数要求全路径返回"),
    "印": ("print(值)", 'printf("…")',
           "输出一个整数或字符串；字符串只能是「印」的直接参数，不能存进变量", "C 侧只支持 printf 字面量"),
    "与": ("and", "&&", "并列连接（词典状态 reserved，尚未进入语法）", "未启用；不可用作名字"),
    "则": ("—", "—", "条件后件的引导词——已被补丁退役（P2 语法未定稿）", "退役，勿使用"),
    "的": ("—", "—", "修饰关系：前项限定后项（reserved，尚未进入语法）", "未启用"),
    # ---- 入口
    "主": ('if __name__ == "__main__":', "int main(void)", "程序入口函数名", ""),
    # ---- 运算符
    "加": ("+", "+", "算术加法；符号与汉字两套拼写等价", "汉字形式两侧必须分隔"),
    "减": ("-", "-", "算术减法", ""),
    "乘": ("*", "*", "算术乘法", ""),
    "除": ("/", "/（整型）", "整数除法，向零截断；除零报错（退出码 3）", "Python 的 / 是浮点，桥接用 _hj_div 对齐"),
    "余": ("%", "%", "取余；余数符号随被除数", "Python 的 % 随除数，桥接用 _hj_mod 对齐"),
    "负": ("-x", "-x", "一元取负", ""),
    "大": (">", ">", "有符号比较：大于", ""),
    "大等": (">=", ">=", "有符号比较：大于等于", ""),
    "小": ("<", "<", "有符号比较：小于", ""),
    "小等": ("<=", "<=", "有符号比较：小于等于", ""),
    "等": ("==", "==", "有符号 32 位相等比较，结果置 Z 标志；由「比」指令写入、「等」指令读取", ""),
    "不等": ("!=", "!=", "有符号不等比较", ""),
    "每": ("（无）", "（无）", "全称量词：对集合中每个元素施加后项（reserved，等 P2 集合语义）", "未启用"),
}

SYNTAX_ROWS = [
    ("语法", "=", "—", "=", "=", "首次赋值即声明局部变量（无 var / 无类型声明）", "—", "整数与字符串不能混存"),
    ("语法", ":", "—", ":", "{…} 或不写", "块起始；汉界用缩进，不写花括号", "—", "同 Python，异于 C"),
    ("语法", "#", "—", "#", "// 或 /* */", "行注释", "—", ""),
    ("语法", "缩进", "—", "缩进", "{ }", "缩进即块结构；禁用制表符，同一块内必须一致", "—", ""),
    ("语法", '"…"', "—", '"…"', '"…"', r"字符串字面量，支持 \n \t \" \\", "—", ""),
    ("语法", "( ) ,", "—", "( ) ,", "( ) ,", "调用、分组、参数分隔", "—", ""),
]

REVIEW_NOTES = [
    ("保留字过多", "「大/小/加/减/乘/除/余/等/不等/大等/小等/负」共 11 个常用字登记为运算符；"
     "词法规则是「整串命中登记词即成词」，因此这些字不能当变量名（「大 = 5」非法）。",
     "①维持；②改用双字（大于/小于/等于）；③只保留符号形式"),
    ("「断」字义偏移", "「断」在汉语里更像判断/中断/断开，与 break（跳出）不完全对应。",
     "①改「跳出」；②改「止」；③维持"),
    ("「续」可读性", "「续」表 continue 尚可，但与「继续」的直觉略有距离。", "①改「继续」；②维持"),
    ("「印」偏文言", "「印」表 print 简洁，但新读者不如「打印/输出」直观。", "①改「打印」；②改「输出」；③维持"),
    ("「返」可否省略值", "允许「返」不带表达式；文档需写明缺省返回值。", "①允许省略（现状）；②强制写「返 0」"),
    ("「若…否…」配对", "「否」单独出现易被读成否定。", "①改「否则」；②维持"),
    ("「定义」偏长", "两字关键字「定义」与「若/当/返」等单字风格不一致。", "①改「令」或「函」；②维持"),
    ("未启用的保留字", "「与」「的」在册但未进语法；「每」是补丁新增的量词；三者都占保留字位，用户不能拿来做名字。",
     "①保留（等 P2）；②先从词典移除，释放为普通名字"),
    ("「则」已退役", "补丁 001 已把「则」标记 retired（理由：P2 条件后件语法未定稿）。",
     "①保持退役记录；②彻底删除"),
    ("中文运算符必须分隔", "「1加2」非法，必须「1 加 2」或「1+2」；同 Python 的 and/or 属于词形运算符。",
     "①维持；②允许无空格（会与名字冲突，不建议）"),
    ("除/余语义差异", "汉界除零报错、余数随被除数；Python 的 / 是浮点、% 随除数；桥接层已用 _hj_div/_hj_mod 对齐。",
     "①维持（与 C 一致）；②改成 Python 语义（C 产物会不一致）"),
    ("缺 for 与集合", "只有「当」；无数组、无指针、无浮点、无 for，子集外明确报错。",
     "①维持子集；②后续引入「遍历」类关键字"),
    ("助记符与源码词同形", "「印/返/加/减/乘/除/余/等/不等/大/大等/小/小等」在 HVM 助记符与源码运算符里同名不同槽。"
     "设计上是「形→槽位」多义，但阅读汇编与源码时容易混。",
     "①维持（同一汉字在不同槽位各有一个码）；②助记符改用别字区分"),
]


def load_isa() -> list[tuple[str, str, str, str]]:
    pattern = re.compile(r"^\|\s*(0x[0-9A-Fa-f]{2})\s*\|\s*([^|]+?)\s*\|\s*([^|]*?)\s*\|\s*([^|]*?)\s*\|")
    out = []
    for line in ISA.read_text(encoding="utf-8").splitlines():
        m = pattern.match(line)
        if m:
            code, name, form, sense = m.groups()
            out.append((code, name.strip(), form.strip(), sense.strip()))
    return out


def style_header(ws, ncols: int, row: int = 1) -> None:
    for c in range(1, ncols + 1):
        cell = ws.cell(row=row, column=c)
        cell.fill = HEAD_FILL
        cell.font = HEAD_FONT
        cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
        cell.border = BORDER
    ws.freeze_panes = ws.cell(row=row + 1, column=1)


def build(out: Path) -> Path:
    lex = LX.load()
    entries = lex.entries
    isa = load_isa()

    def cls_count(cls: str) -> int:
        return sum(1 for e in entries if e.cls == cls)

    wb = Workbook()

    # ---------------------------------------------------------------- 说明
    ws = wb.active
    ws.title = "说明"
    ws.column_dimensions["A"].width = 20
    ws.column_dimensions["B"].width = 104
    ws["A1"] = "汉界 ⇄ Python ⇄ C 命令词对照表"
    ws["A1"].font = TITLE_FONT
    patches = "、".join(p.name for p in lex.patches) or "（无）"
    lines = [
        ("用途", "供人工审阅汉界的命令词（关键字 / 运算符 / 助记符），判断是否需要调整。"),
        ("数据来源", "词条经 hj.lexicon.load() 从 base + 补丁链合并后读取（不是直接读 base 文件）；"
                    "语法取自 spec/grammar.ebnf；指令取自 spec/isa.md"),
        ("生效补丁", f"{patches} —— 会新增（每）、覆盖释义（等）、退役（则）"),
        ("词条总数", f"{len(entries)} 条（I 指令 {cls_count('I')} / N 名词 {cls_count('N')} / "
                    f"Q 限定 {cls_count('Q')} / S 结构 {cls_count('S')}）"),
        ("指令行数", f"{len(isa)} 行（含宽形式）"),
        ("词典指纹", lex.fingerprint),
        ("怎么用", "在两张表的「您的意见」列下拉选择，具体想法写「备注」；「审阅提示」页 13 条议题可直接裁决。"),
        ("必须知道", "Python / C 两列是类比，不是等价转换：汉界只覆盖整数，无数组、无浮点、无 for；"
                    "子集外构造会明确报错（见 spec/py-c-subset.md）。"),
        ("状态含义", "active=在用；reserved=已登记未启用；retired=已退役（保留记录，勿使用）"),
    ]
    r = 3
    for key, value in lines:
        ws.cell(row=r, column=1, value=key).font = Font(bold=True)
        cell = ws.cell(row=r, column=2, value=value)
        cell.alignment = Alignment(wrap_text=True, vertical="top")
        r += 1

    # ---------------------------------------------------------------- 源码命令词
    ws2 = wb.create_sheet("源码命令词")
    header = ["序号", "分类", "汉界", "槽位", "词典码", "词典状态", "Python 对应", "C 对应",
              "说明与约束", "您的意见", "备注"]
    ws2.append(header)
    order = {"S": 0, "N": 1, "Q": 2}
    rows = sorted(
        [e for e in entries if e.cls in order],
        key=lambda e: (order[e.cls], e.slot, e.form),
    )
    label = {"S": "语句/连接", "N": "入口", "Q": "运算符"}
    idx = 0
    for e in rows:
        py, c, note, remark = MAP.get(e.form, ("（待补）", "（待补）", "", ""))
        idx += 1
        ws2.append([idx, label[e.cls], e.form, e.slot, e.code, e.status, py, c, note, None, remark])
    for cls, form, slot, py, c, note, status, remark in SYNTAX_ROWS:
        idx += 1
        ws2.append([idx, cls, form, slot, "—", status, py, c, note, None, remark])
    style_header(ws2, len(header))
    for col, w in {"A": 6, "B": 12, "C": 9, "D": 14, "E": 9, "F": 10, "G": 22, "H": 20,
                   "I": 46, "J": 13, "K": 24}.items():
        ws2.column_dimensions[col].width = w
    for row in ws2.iter_rows(min_row=2, max_row=ws2.max_row, min_col=1, max_col=11):
        for cell in row:
            cell.border = BORDER
            cell.alignment = Alignment(vertical="top", wrap_text=(cell.column in (9, 11)))
            if cell.column == 3:
                cell.font = Font(size=13, bold=True)
            if cell.column == 6 and cell.value == "reserved":
                cell.fill = WARN_FILL
            if cell.column == 6 and cell.value == "retired":
                cell.fill = RETIRED_FILL

    # ---------------------------------------------------------------- HVM 指令
    ws3 = wb.create_sheet("HVM 指令")
    header3 = ["操作码", "助记符", "表单", "语义", "宽形式", "源码里是否有同形词", "您的意见", "备注"]
    ws3.append(header3)
    source_forms = {e.form for e in entries if e.cls in ("Q", "S")}
    for code, name, form, sense in isa:
        wide = "是" if code.startswith("0x9") else "否"
        ws3.append([code, name, form, sense, wide, "是（不同槽位）" if name in source_forms else "否", None, None])
    style_header(ws3, len(header3))
    for col, w in {"A": 9, "B": 10, "C": 24, "D": 44, "E": 8, "F": 16, "G": 13, "H": 24}.items():
        ws3.column_dimensions[col].width = w
    for row in ws3.iter_rows(min_row=2, max_row=ws3.max_row, min_col=1, max_col=8):
        for cell in row:
            cell.border = BORDER
            cell.alignment = Alignment(vertical="top", wrap_text=(cell.column == 4))
            if cell.column == 2:
                cell.font = Font(size=12, bold=True)

    # ---------------------------------------------------------------- 审阅提示
    ws4 = wb.create_sheet("审阅提示")
    header4 = ["#", "议题", "现状与问题", "可选方向（供拍板）", "您的决定"]
    ws4.append(header4)
    for i, (topic, problem, options) in enumerate(REVIEW_NOTES, start=1):
        ws4.append([i, topic, problem, options, None])
    style_header(ws4, len(header4))
    for col, w in {"A": 5, "B": 18, "C": 62, "D": 42, "E": 18}.items():
        ws4.column_dimensions[col].width = w
    for row in ws4.iter_rows(min_row=2, max_row=ws4.max_row, min_col=1, max_col=5):
        for cell in row:
            cell.border = BORDER
            cell.alignment = Alignment(vertical="top", wrap_text=(cell.column in (3, 4)))

    dv1 = DataValidation(type="list", formula1='"' + OPINION_OPTIONS + '"', allow_blank=True)
    ws2.add_data_validation(dv1)
    dv1.add(f"J2:J{ws2.max_row}")
    dv2 = DataValidation(type="list", formula1='"' + OPINION_OPTIONS + '"', allow_blank=True)
    ws3.add_data_validation(dv2)
    dv2.add(f"G2:G{ws3.max_row}")
    dv3 = DataValidation(type="list", formula1='"维持,调整,后续再说"', allow_blank=True)
    ws4.add_data_validation(dv3)
    dv3.add(f"E2:E{ws4.max_row}")

    out.parent.mkdir(parents=True, exist_ok=True)
    wb.save(out)
    return out


def main() -> int:
    out = Path(sys.argv[1]) if len(sys.argv) > 1 else OUT
    try:
        path = build(out)
    except HJError as exc:
        print(f"错误：{exc}", file=sys.stderr)
        return 2
    print(f"写出 {path}")
    print(f"大小 {path.stat().st_size:,} 字节")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
