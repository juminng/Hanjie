"""生成《汉界 漏洞审查报告》。"""
from __future__ import annotations

from pathlib import Path

from docx import Document
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml.ns import qn
from docx.shared import Cm, Pt, RGBColor

ROOT = Path(__file__).resolve().parents[1]
import softreg_io  # noqa: E402

OUT = softreg_io.STAGING
OUT.mkdir(parents=True, exist_ok=True)


def cnfont(run, name="宋体", size=10.5, bold=False):
    run.font.name = name
    run.font.size = Pt(size)
    run.font.bold = bold
    run._element.rPr.rFonts.set(qn("w:eastAsia"), name)


def para(doc, text, size=10.5, bold=False, indent=True, font="宋体", mono=False):
    p = doc.add_paragraph()
    if indent and not mono:
        p.paragraph_format.first_line_indent = Pt(size * 2)
    p.paragraph_format.space_after = Pt(4)
    p.paragraph_format.line_spacing = 1.3
    r = p.add_run(text)
    cnfont(r, "Consolas" if mono else font, size - (0.5 if mono else 0), bold)
    return p


def heading(doc, text, level=1):
    h = doc.add_heading(level=level)
    r = h.add_run(text)
    cnfont(r, "黑体", {0: 20, 1: 15, 2: 12.5}[level], True)
    r.font.color.rgb = RGBColor(0, 0, 0)


def table(doc, rows, widths=None, size=9):
    t = doc.add_table(rows=0, cols=len(rows[0]))
    t.style = "Table Grid"
    t.alignment = WD_TABLE_ALIGNMENT.CENTER
    for i, row in enumerate(rows):
        cells = t.add_row().cells
        for j, v in enumerate(row):
            cells[j].text = ""
            p = cells[j].paragraphs[0]
            r = p.add_run(str(v))
            cnfont(r, "宋体", size, bold=(i == 0))
            p.paragraph_format.space_after = Pt(0)
    if widths:
        for j, w in enumerate(widths):
            for row in t.rows:
                row.cells[j].width = Cm(w)


def main():
    doc = Document()
    sec = doc.sections[0]
    sec.page_width, sec.page_height = Cm(21), Cm(29.7)
    sec.left_margin = sec.right_margin = Cm(2.2)
    sec.top_margin, sec.bottom_margin = Cm(2.2), Cm(2.0)
    st = doc.styles["Normal"]
    st.font.name = "宋体"
    st.font.size = Pt(10.5)
    st.element.rPr.rFonts.set(qn("w:eastAsia"), "宋体")

    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    r = p.add_run("汉界 漏洞审查报告")
    cnfont(r, "黑体", 20, True)
    p2 = doc.add_paragraph()
    p2.alignment = WD_ALIGN_PARAGRAPH.CENTER
    r2 = p2.add_run("审查对象：汉界高级编程语言汇编系统 V1.0 ｜ 审查方式：静态读码 + 动态探针 ｜ 2026-11-23")
    cnfont(r2, "宋体", 9.5)

    heading(doc, "0 结论先行", 1)
    para(doc, "这套东西比预期干净：语言层没有网络、没有文件系统、没有 eval/exec 暴露给用户代码，"
              "字节码解码器把「保留操作码 / 宽位 / 载荷缺失 / 条数不符」都挡住了，内存与值栈越界、除零都硬报错。")
    para(doc, "第一轮审查发现 2 个中等、5 个低危、1 个信息级问题，全部已修复。"
              "第二轮（2026-11-28，三专家独立复盘）针对 v1.33–v1.41 新增攻击面（.hjz 归档、跳寄、印符、"
              "hjcode 截断流、.str 常量池、整数边界）再发现 A9–A16 共 8 条，其中 A9/A13 为高，除 A16 的签名项外全部已修复；"
              "对应回归测试共 12 项并入测试套件（当前 239 项）。下面是逐条证据。")
    table(doc, [
        ["编号", "级别", "问题", "状态"],
        ["A1", "中", "越界跳转静默停机：篡改或损坏的字节码跳转越界时，虚拟机当成正常结束（rc=0），与 spec §7.4 冲突", "已修复"],
        ["A2", "中", "反汇编器不校验常量池索引（spec §7.5 要求拒绝），只有执行时才报错", "已修复"],
        ["A3", "低", "带 UTF-8 BOM 的 .hj 文件报「无法识别的字符 '\\ufeff'」，Windows 记事本保存的文件必踩", "已修复"],
        ["A4", "低", "字符串含控制字符时，生成的 C 里出现 \\u0001，属非法通用字符名，C 编译器会拒绝", "已修复"],
        ["A5", "低", "vt --to py 用 exec 执行生成的 Python：当前无注入路径，但缺纵深防御", "已修复"],
        ["A6", "低", "死循环有 1e7 步上限但没有命令行开关，单次可能跑几十秒", "已修复"],
        ["A7", "低", "字符串转义表不含 \\r 与其它控制字符，.hvm/.str 往返对这类字符不保真", "已修复"],
        ["A8", "信息", "字形层用 fontTools 解析 --font 指定的外部字体，不可信字体是已知攻击面", "已修复"],
        ["A9", "高", ".hjz 归档入口无路径校验：绝对路径/.. 穿越可执行归档外的任意 .hj 程序（zip-slip 家族）；默认入口曾误写 .__main__.hj", "已修复（v1.41 专家复盘）"],
        ["A10", "中", "跳寄（寄存器间接跳）目标越界时静默正常退出：A1 的修复只覆盖静态立即数目标", "已修复（v1.41 专家复盘）"],
        ["A11", "中", "印符 不校验码位：寄存器值落 Unicode 代理区时输出层裸崩（UnicodeEncodeError），不走 HJVMError 退出码 3", "已修复（v1.41 专家复盘）"],
        ["A12", "中", "hjcode.decode 对截断流无统一边界检查：F1/F2 孤立抛裸 IndexError、F3 缺字节静默错译、dunder 长度虚报静默部分解码", "已修复（v1.41 专家复盘）"],
        ["A13", "高", ".str 常量池原样按行写盘：字符串含 \\n 时被拆行，重载后池索引静默错位、程序输出错误文本且零报错", "已修复（v1.41 专家复盘）"],
        ["A14", "中", "除/余 对 -2^31 ÷ -1 静默回绕（C 未定义行为），三语桥接下结果不一致且 spec 未写该边界", "已修复（v1.41 专家复盘）"],
        ["A15", "低", "decode 对未用字段归零不对称（rd/rs1/rs2 归零、imm 不归零）；encode 对表单外非零字段不拒绝", "已修复（v1.41 专家复盘）"],
        ["A16", "低", "分发索引只有 sha256 无签名；hjcode 顶部死引用已废弃的 codes_meta.json 路径", "部分修复（死引用已删；签名列入 P2）"],
    ], widths=[1.4, 1.2, 11.0, 2.0])

    heading(doc, "1 审查范围与方法", 1)
    para(doc, "范围：src/hj 全部模块（词法、语法、语义、代码生成、汇编、虚拟机、反编译、词典、字形层、工具链）、"
              "tools/hj.py 命令行、以及 .hj/.hvm/.bin/.str/.sym 四类输入的解析路径。")
    para(doc, "方法：① 对危险 API 做全量检索（eval/exec/pickle/subprocess/os.system/shell=True/网络/压缩包）；"
              "② 逐条读关键解析器与虚拟机的边界检查；③ 写 6 个动态探针构造畸形输入（BOM、篡改指令字、截断字节码、"
              "无限递归、无限循环、除零、控制字符），看实际行为是否与规范一致。探针脚本留在 build/audit 与 tools 下，可复跑。")

    heading(doc, "2 逐条发现", 1)

    heading(doc, "A1 越界跳转静默停机（中）", 2)
    para(doc, "证据：把 .bin 第 4 条指令改成「跳 999」（共 7 条指令），disasm 与 run 都返回 0，没有任何报错。")
    para(doc, "反汇编：rc=0；运行：rc=0，输出为空。", mono=True)
    para(doc, "根因：src/hj/vm.py 主循环第 83 行 `if pc >= len(self.words): break`——把「PC 越界」当作正常结束。"
              "而 spec/isa.md §7 第 4 条明确要求「跳转目标 ≥ 指令数」必须被拒绝，不能静默执行。")
    para(doc, "影响：损坏或被篡改的字节码会「看起来跑完了」，产物完整性判定被绕过；若上层靠退出码判断成败，会误判。")
    para(doc, "修复：加载时对全部跳转类指令做目标校验（decode_all 时顺手检查）；或在 run 里区分「顺序执行落到末尾」与"
              "「跳转落到越界」——前者合法，后者抛 HJVMError。")

    heading(doc, "A2 反汇编器不校验常量池索引（中）", 2)
    para(doc, "证据：把「印串 #400」写进只有 0 个字符串的程序，disasm rc=0 正常反汇编；run 时才报「常量池索引越界: 400（池长 0）」。")
    para(doc, "根因：常量池越界检查只在 VM 执行时做，spec §7.5 要求校验器（含反汇编/译码阶段）就拒绝。")
    para(doc, "影响：静态分析工具（反汇编、反编译）会把畸形字节码当合法输入处理，下游如果据此生成源码，"
              "错误会被推迟到运行期甚至被掩盖。")
    para(doc, "修复：disassembler 在译码后遍历一遍，校验每个常量池引用 < len(pool)。")

    heading(doc, "A3 UTF-8 BOM 让词法直接失败（低）", 2)
    para(doc, "证据：用 Windows PowerShell 的 `Set-Content -Encoding utf8`（带 BOM）写 .hj，"
              "运行报「第 1 行第 1 列：无法识别的字符: '\\ufeff'」。")
    para(doc, "影响：Windows 记事本、部分编辑器默认写 BOM，新手第一次就撞墙，且错误信息不指向「文件编码」这个真因。")
    para(doc, "修复：词法入口剥掉开头的 \\ufeff；报错时提示「文件带 UTF-8 BOM，请另存为无 BOM」。")

    heading(doc, "A4 控制字符会生成非法 C（低）", 2)
    para(doc, "证据：字符串里塞一个裸 0x01，`hj to --to c` 产出 `printf(\"%s\\n\", \"A\\u0001B\");`。"
              "C11 规定通用字符名不得表示 < 0xA0 的字符（$ @ ` 除外），这条在严格编译器下不合法。")
    para(doc, "影响：「汉界 → C」的产物流式不可移植；同样的输入走 Python 分支是合法的（\\u0001 在 Python 里没问题）。")
    para(doc, "修复：C 分支把控制字符转成八进制转义（\\001）或十六进制（\\x01），不要复用 json.dumps。")

    heading(doc, "A5 exec 执行生成代码缺纵深防御（低）", 2)
    para(doc, "证据：tools/hj.py:127 `exec(compile(source, \"<hj-py>\", \"exec\"), {\"__name__\": \"__main__\"})`，"
              "source 是代码生成器产出的 Python。")
    para(doc, "评估：目前没有注入路径——字符串走 json.dumps 转义，标识符字符集被词法限制为「字母/数字/下划线」，"
              "未定义函数在语义阶段就被拒（试过 `印串(...)`，报「未定义的函数」）。所以这不是可利用漏洞。")
    para(doc, "但它是「一旦代码生成器出 bug 就升级为任意代码执行」的单点。建议：把生成的 Python 放到子进程里跑，"
              "或 exec 时去掉 builtins（`{\"__builtins__\": {}}` 再按需注入 print）。")

    heading(doc, "A6 死循环上限不可调（低）", 2)
    para(doc, "证据：vm.py 有 DEFAULT_STEP_LIMIT = 10_000_000，超过即报「步数超限，疑似死循环」；"
              "但命令行没有暴露这个开关，一次失控执行要跑满一千万步才停。")
    para(doc, "修复：hj run / vt 增加 --max-steps，默认给个小值（如 100 万步）。")

    heading(doc, "A7 字符串转义不覆盖 \\r（低）", 2)
    para(doc, "证据：textutil.py 的 _ESCAPES 只有 \\\\ \\n \\t \"。输入含 \\r 时，.hvm/.str 里会写入裸 CR，"
              "按行解析在 Windows 上可能错位；unquote 对未知转义保留「反斜杠+字符」两字符，往返不保真。")
    para(doc, "修复：把 \\r 与其余 C0 控制字符也纳入转义表，并对 unquote 增加往返断言测试。")

    heading(doc, "A8 字体解析是外部攻击面（信息）", 2)
    para(doc, "证据：glyph --font 接受任意字体路径，交给 fontTools 解析。fontTools 历史上有多起畸形字体导致的崩溃/DoS 报告。")
    para(doc, "建议：默认只用随附字体；允许外部字体时先算哈希并限制文件大小，或在子进程里解析。")

    heading(doc, "3 修复与复验", 1)
    para(doc, "上面每一条都已改代码并复跑探针；202 项单元测试全绿。下面是修复后的实测输出。")
    table(doc, [
        ["项", "修复位置", "复验结果"],
        ["A1", "isa.validate_flow()，VM 构造与反汇编器都调用", "跳 487 → 错误：跳 的目标 487 不在指令边界上（指令 3），rc=1"],
        ["A2", "同上，校验印串的池索引", "常量池索引越界: 400（池长 0，指令 3），disasm 即返回 rc=1"],
        ["A3", "lexer.Lexer.__init__ 剥掉 \\ufeff", "带 BOM 的 .hj 正常运行，输出 1"],
        ["A4", "codegen_c.c_quote()，控制字符用八进制", "printf(\"%s\\n\", \"A\\001B\"); 合法 C"],
        ["A5", "hj._run_python 收紧 builtins 白名单", "vt --to py 正常，生成代码只能用到 print/range 等白名单内建"],
        ["A6", "run/vt 增加 --max-steps", "--max-steps 5000 → 错误：步数超限（5000 步），rc=3"],
        ["A7", "textutil 增 \\r 转义与反转义", "quote/unquote 往返新增 \\r 分支"],
        ["A8", "hj._ensure_bundled()：字体路径必须落在 data/fonts/ 内；随附 Noto Serif CJK SC（OFL 1.1）",
         "glyph --font C:\\Windows\\Fonts\\simkai.ttf → 错误：只允许使用随附字体；随附字体可正常导出 SVG/DXF"],
    ], widths=[1.2, 6.5, 8.5])
    para(doc, "回归：python -m unittest discover -s tests -t tests → Ran 202 tests, OK。"
              "唯一改动的测试是 test_pool_index_out_of_range——它原来断言「执行时抛 HJVMError」，"
              "现在校验提前到加载阶段（抛 HJDecodeError），测试改为断言错误信息含「常量池索引越界」，"
              "这属于契约变严，不是放宽。")

    heading(doc, "4 做对的地方（不必改）", 1)
    for s in [
        "字节码文件头有魔数 HJVM、版本、指令条数三重校验；截断文件报「指令条数不符：文件头写 7，实际译码 2 条」。",
        "保留操作码（0x7F）、非宽形式带宽位（「加」+0x80）、宽指令缺载荷，全部在译码阶段硬拒。",
        "内存 64 KiB 与值栈都有上限，越界立即报错；无限递归被「内存写入越界: 地址 65536」挡住，不是崩溃退出。",
        "除零、值栈下溢、指令指针落在指令中间，都有明确错误信息。",
        "子进程调用编译器时用参数数组、不经过 shell，没有命令注入面。",
        "语言层没有 import/文件/网络原语，用户源码无法直接触达宿主文件系统。",
        "词典补丁必须写 why，身份字段与行为字段只能「新增+退役」不能覆盖，避免语义静默漂移。",
    ]:
        para(doc, "· " + s)

    heading(doc, "5 建议的修复顺序", 1)
    table(doc, [
        ["优先级", "项", "工作量", "理由"],
        ["P0", "A1 越界跳转", "1 小时", "直接违反已冻结规范，且影响产物完整性判定"],
        ["P0", "A2 常量池校验", "1 小时", "同上，规范已写明"],
        ["P1", "A3 BOM 容错", "10 分钟", "Windows 用户第一次使用就踩，性价比最高"],
        ["P1", "A4 C 控制字符", "30 分钟", "只影响 C 分支，但属正确性问题"],
        ["P2", "A5/A6/A7", "半天", "纵深防御与可运维性，不影响当前功能"],
        ["P3", "A8 字体", "视需要", "只有在允许外部字体时才需要"],
    ], widths=[1.6, 4.0, 2.4, 7.0])
    para(doc, "复跑方式：python tools/softreg_audit_probe.py、python tools/softreg_audit_bytes.py、"
              "python tools/softreg_audit_ctrl.py（前两个会写 build/audit 下的临时文件）。")
    doc.save(OUT / "06-漏洞审查报告.docx")
    softreg_io.publish()
    print("saved", OUT / "06-漏洞审查报告.docx")


if __name__ == "__main__":
    main()
