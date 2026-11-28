"""生成软件著作权登记材料（申请表 / 源程序 / 用户手册 / 设计说明书 / 清单）。"""
from __future__ import annotations

from pathlib import Path

from docx import Document
from docx.enum.section import WD_SECTION
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_BREAK
from docx.oxml.ns import qn
from docx.shared import Cm, Pt, RGBColor

ROOT = Path(__file__).resolve().parents[1]
import softreg_io  # noqa: E402

OUT = softreg_io.STAGING
OUT.mkdir(parents=True, exist_ok=True)

NAME = "汉界高级编程语言汇编系统"
SHORT = "汉界"
VER = "V1.0"
OWNER = "张峻铭"
CONTACT = "1083936140@qq.com"
SIGNER = "Deepseek,东南醉逍遥"

SRC_DIRS = [ROOT / "src", ROOT / "tools"]
EXCLUDE = {"softreg_build_docs.py", "softreg_inventory.py",
           "softreg_build_audit.py", "softreg_audit_probe.py",
           "softreg_audit_bytes.py", "softreg_audit_ctrl.py"}


# ---------- 通用 ----------
def cnfont(run, name="宋体", size=10.5, bold=False):
    run.font.name = name
    run.font.size = Pt(size)
    run.font.bold = bold
    run._element.rPr.rFonts.set(qn("w:eastAsia"), name)


def para(doc, text, size=10.5, bold=False, indent=True, space_after=4, font="宋体"):
    p = doc.add_paragraph()
    if indent:
        p.paragraph_format.first_line_indent = Pt(size * 2)
    p.paragraph_format.space_after = Pt(space_after)
    p.paragraph_format.line_spacing = 1.2
    r = p.add_run(text)
    cnfont(r, font, size, bold)
    return p


def heading(doc, text, level=1):
    h = doc.add_heading(level=level)
    r = h.add_run(text)
    cnfont(r, "黑体", {0: 20, 1: 15, 2: 12.5, 3: 11}[level], bold=True)
    r.font.color.rgb = RGBColor(0, 0, 0)
    return h


def table(doc, rows, widths=None, header=True, size=9.5):
    t = doc.add_table(rows=0, cols=len(rows[0]))
    t.style = "Table Grid"
    t.alignment = WD_TABLE_ALIGNMENT.CENTER
    for i, row in enumerate(rows):
        cells = t.add_row().cells
        for j, v in enumerate(row):
            cells[j].text = ""
            p = cells[j].paragraphs[0]
            r = p.add_run(str(v))
            cnfont(r, "宋体", size, bold=(header and i == 0))
            p.paragraph_format.space_after = Pt(0)
    if widths:
        for j, w in enumerate(widths):
            for row in t.rows:
                row.cells[j].width = Cm(w)
    return t


def new_doc(title, subtitle="", signer=None):
    doc = Document()
    sec = doc.sections[0]
    sec.page_width, sec.page_height = Cm(21), Cm(29.7)
    sec.left_margin = sec.right_margin = Cm(2.2)
    sec.top_margin, sec.bottom_margin = Cm(2.2), Cm(2.0)
    style = doc.styles["Normal"]
    style.font.name = "宋体"
    style.font.size = Pt(10.5)
    style.element.rPr.rFonts.set(qn("w:eastAsia"), "宋体")
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    r = p.add_run(title)
    cnfont(r, "黑体", 18, True)
    if subtitle:
        p2 = doc.add_paragraph()
        p2.alignment = WD_ALIGN_PARAGRAPH.CENTER
        r2 = p2.add_run(subtitle)
        cnfont(r2, "宋体", 10.5)
    if signer:
        p3 = doc.add_paragraph()
        p3.alignment = WD_ALIGN_PARAGRAPH.CENTER
        p3.paragraph_format.space_before = Pt(10)
        r3 = p3.add_run(f"开发署名：{signer}")
        cnfont(r3, "楷体", 12, True)
    return doc


def header_text(doc, text, with_pageno=False):
    from docx.oxml import OxmlElement
    for sec in doc.sections:
        h = sec.header.paragraphs[0]
        h.text = ""
        h.alignment = WD_ALIGN_PARAGRAPH.CENTER
        r = h.add_run(text)
        cnfont(r, "宋体", 9)
        if with_pageno:
            r2 = h.add_run("　第 ")
            cnfont(r2, "宋体", 9)
            fld = OxmlElement("w:fldSimple")
            fld.set(qn("w:instr"), "PAGE")
            h._p.append(fld)
            r3 = h.add_run(" 页")
            cnfont(r3, "宋体", 9)


def footer_pagenum(doc, total=None):
    from docx.oxml import OxmlElement
    for sec in doc.sections:
        p = sec.footer.paragraphs[0]
        p.text = ""
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        r0 = p.add_run("第 ")
        cnfont(r0, "宋体", 9)
        fld = OxmlElement("w:fldSimple")
        fld.set(qn("w:instr"), "PAGE")
        p._p.append(fld)
        r1 = p.add_run(" 页")
        cnfont(r1, "宋体", 9)
        if total:
            r2 = p.add_run(f" / 共 {total} 页")
            cnfont(r2, "宋体", 9)


# ---------- 源程序 ----------
def collect_source():
    files = []
    for d in SRC_DIRS:
        for p in sorted(d.rglob("*.py")):
            if p.name in EXCLUDE:
                continue
            files.append(p)
    lines = []
    for p in files:
        rel = str(p.relative_to(ROOT)).replace("\\", "/")
        lines.append(f"# ===== {rel} =====")
        lines.extend(p.read_text(encoding="utf-8", errors="replace").splitlines())
        lines.append("")
    return lines, files


def build_source_doc(lines, path):
    doc = Document()
    sec = doc.sections[0]
    sec.page_width, sec.page_height = Cm(21), Cm(29.7)
    sec.left_margin, sec.right_margin = Cm(1.6), Cm(1.4)
    sec.top_margin, sec.bottom_margin = Cm(1.6), Cm(1.2)
    style = doc.styles["Normal"]
    style.font.name = "Consolas"
    style.font.size = Pt(8)
    style.element.rPr.rFonts.set(qn("w:eastAsia"), "宋体")
    style.paragraph_format.space_after = Pt(0)
    style.paragraph_format.line_spacing = 1.0

    header_text(doc, f"{NAME} {VER} 源程序", with_pageno=True)
    footer_pagenum(doc, 60)

    # 首页署名块（不占行号，也不算进 50 行/页）
    for text, font, size, bold in (
        (f"开发署名：{SIGNER}", "楷体", 10, True),
        (f"{NAME} {VER}　源程序共 {len(lines)} 行　本册为前 30 页与后 30 页", "宋体", 8, False),
    ):
        p0 = doc.add_paragraph()
        p0.alignment = WD_ALIGN_PARAGRAPH.CENTER
        r0 = p0.add_run(text)
        cnfont(r0, font, size, bold)

    head = lines[:1500]
    tail = lines[-1500:]
    seq = 0
    for page in range(60):
        if page > 0:
            doc.add_page_break()
        block = head if page < 30 else tail
        start = page * 50 if page < 30 else (page - 30) * 50
        for k in range(50):
            idx = start + k
            text = block[idx] if idx < len(block) else ""
            seq += 1
            p = doc.add_paragraph()
            r = p.add_run(f"{seq:05d}  {text}")
            cnfont(r, "Consolas", 8)
    doc.save(path)


# ---------- 主流程 ----------
def build_checklist():
    doc = new_doc("软件著作权登记材料清单与办理步骤", f"{NAME} {VER}")
    heading(doc, "一、办理路径（二选一）", 1)
    para(doc, "1. 中国版权保护中心「软件著作权登记」系统（官网在线填报，全国通办，电子证书）。这是主流路径，下文按此展开。")
    para(doc, "2. 地方版权局/版权保护中心窗口（部分省市可线下受理，材料与流程基本一致）。")
    heading(doc, "二、需要准备的材料（共 6 类）", 1)
    table(doc, [
        ["序号", "材料", "要求", "本项目对应文件"],
        ["1", "申请表", "在线填写并打印签字/盖章；软件全称、版本号、开发完成日期等须与证明材料一致",
         "02-软件著作权申请表（填写稿）.docx"],
        ["2", "源程序", "前 30 页 + 后 30 页，每页不少于 50 行；页眉含软件名称与版本号，页脚含页码",
         "03-源程序.docx（共 60 页，3000 行）"],
        ["3", "文档", "用户手册或设计说明书，前 30 页 + 后 30 页，每页不少于 30 行",
         "04-用户手册.docx、05-设计说明书.docx"],
        ["4", "随附材料（可选，建议一并提交）", "体现独创性的编码体系：汉字编码表（字节编码/字码表/词码表）",
         "07-汉界编码表.xlsx（7 个页签）"],
        ["5", "身份证明", "个人：身份证正反面复印件；单位：营业执照副本复印件加盖公章", "需您自备"],
        ["6", "权属证明", "委托开发/合作开发时需合同；原始取得的独立开发一般不需额外材料", "如需请告知"],
    ], widths=[1.2, 2.6, 7.5, 5.0])
    heading(doc, "三、逐步骤操作", 1)
    steps = [
        ("第 1 步：账号与实名", "在中国版权保护中心官网注册账号，完成个人/单位实名认证（1–2 个工作日）。"),
        ("第 2 步：确定登记信息", "填写软件全称、简称、版本号、开发完成日期、首次发表日期（未发表选「未发表」）、"
                                "开发方式（独立开发）、权利取得方式（原始取得）、软件分类。"),
        ("第 3 步：在线填申请表", "按 02 号文件逐字段照抄；技术特点一栏已写好，可直接用。"),
        ("第 4 步：上传/打印源程序与文档", "源程序用 03 号文件（60 页）；文档用 04 或 05（建议两份都提交，或按受理要求二选一）。"),
        ("第 5 步：盖章/签字", "个人申请：每页骑缝签字或首页签字；单位申请：加盖公章。电子申请按系统提示做电子签章。"),
        ("第 6 步：提交并缴费", "提交后系统给出受理号；普通办理免费（电子证书），加急件按官方标准收费。"),
        ("第 7 步：补正（如有）", "受理后 1–2 个月内若有补正通知，按通知改材料并重新提交，注意保留原件。"),
        ("第 8 步：领取证书", "电子证书在系统下载；纸质证书按登记机构通知领取。"),
    ]
    for t, d in steps:
        p = doc.add_paragraph()
        r = p.add_run(t + "：")
        cnfont(r, "黑体", 10.5, True)
        r2 = p.add_run(d)
        cnfont(r2, "宋体", 10.5)
        p.paragraph_format.left_indent = Pt(21)
        p.paragraph_format.space_after = Pt(4)
    heading(doc, "四、填写时容易踩的坑", 1)
    for s in [
        "软件全称与版本号必须处处一致：申请表、页眉、文档封面、源程序页眉，一个字都不能差。",
        "源程序每页不足 50 行会被要求补正；本项目已按每页 50 行排好，打印用 A4、不要缩放。",
        "页眉页脚里的软件名称与版本号是审查重点，务必保留（已在 03/04/05 中生成）。",
        "开发完成日期必须早于或等于首次发表日期；未发表就不填发表日期。",
        "源程序里不要出现第三方开源代码的整段复制，否则可能被要求说明权属。",
        "文档页数不足 60 页时全部提交即可（本项目文档约 20–30 页，全部提交）。",
    ]:
        para(doc, "· " + s)
    doc.save(OUT / "01-登记材料清单与办理步骤.docx")
    return doc


def build_form(n_lines=0, n_files=0):
    doc = new_doc("计算机软件著作权登记申请表（填写稿）", f"{NAME} {VER}")
    heading(doc, "一、软件基本信息", 1)
    table(doc, [
        ["字段", "填写内容"],
        ["软件全称", NAME],
        ["软件简称", SHORT],
        ["版本号", VER],
        ["开发完成日期", "（请填写：建议 2026-11-28，与登记基线 v1.41 一致）"],
        ["首次发表日期", "2026-11-28（GitHub 仓库 juminng/Hanjie 转为公开之日；选「已发表」）"],
        ["开发方式", "独立开发"],
        ["权利取得方式", "原始取得"],
        ["软件分类", "应用软件 → 编程语言与开发工具（如系统无此选项，选「其他」并填：中文编程语言编译器）"],
        ["著作权人", OWNER],
        ["著作权人联系方式", CONTACT],
        ["权利范围", "全部权利"],
        ["程序设计语言及版本", "Python 3.12.14（编译器实现语言）；汉界语言 V1.0（自研，中文关键字）"],
        ["程序量", f"{n_lines} 行（{n_files} 个 Python 源文件，含编译器、虚拟机、反编译器、字形层与工具链）"],
        ["硬件环境", "x86-64 PC，4 GB 以上内存，500 MB 可用磁盘"],
        ["软件环境（开发）", "Windows 10/11（64 位）；Python 3.12.14；标准库 + fontTools/ezdxf（字形层可选）；"
                          "MSVC 2019+ 或 TCC 0.9.27（C 产物编译测试）"],
        ["软件环境（运行）", "Windows / Linux / macOS；Python 3.12 及以上；核心编译器与虚拟机仅依赖 Python 标准库"],
    ], widths=[4.0, 12.5])
    heading(doc, "二、主要功能与技术特点", 1)
    para(doc, "本软件是一套汉字原生的编译—执行系统：源码、汇编助记符、字节码操作码与字形索引共用同一套汉字字符集，"
              "不寄生在 Python/C 运行时之上，而是自带中间表示、指令集、字节码与虚拟机。")
    para(doc, "主要功能：")
    for s in [
        "编译：把 .hj 中文源码经词法、语法、语义分析编译为统一 AST，再生成 HVM 汇编文本（.hvm）。",
        "汇编：两遍汇编 + 立即数自动放宽，产出 32 位定长字节码（.hjm）、字符串常量池（.str）与语义环境凭证（.sym）。",
        "执行：内置 HVM 虚拟机模拟器，支持栈帧、函数调用、断点与继续。",
        "反编译与反汇编：从 .hjm 还原汉界源码或汇编文本，读 .sym 恢复变量名。",
        "多语言桥接：汉界源码与 Python 源码、C 源码之间的双向转译与往返校验。",
        "字形层：8105 个规范汉字的多索引查询（单字、编号、码位、序号），按笔画/部首过滤，批量导出 SVG 与 DXF 字形。",
        "词典层：分槽位的词义唯一化，形—义—码三元绑定，支持补丁与指纹校验。",
        "提词器：2094 个命令词候选库，拼音/首字母/中文别名/英文反查四路输入，上下文与个人习惯加权排序。",
        "内置输入法引擎：中英文切换、大小写、缩进默认习惯；全半角归一（显示全角、转译半角）；使用习惯自动记忆。",
        "三语词法体系：Python/C/C++ 词法总表与转译对照，同一概念三种语言共用同一汉界命令词。",
    ]:
        para(doc, "· " + s)
    para(doc, "技术特点：")
    for s in [
        "汉字同构：同一个汉字可同时是高级语言运算符、汇编指令助记符、字节码操作码的可读映射与字形索引键，四者通过统一的字符—编码映射表焊接。",
        "指令集冻结：8 位操作码 + 32 位定长字，宽形式用 0x80 标志位系统性放宽，规范与实现逐行一致并有测试钉住。",
        "语义唯一化：同一字形在不同句法槽位可有不同含义，但同一槽位内候选必须唯一，歧义硬报错并列出全部候选来源。",
        "落子无悔：编译产物携带词典指纹、生效补丁与 AST 哈希三项凭证，保证编译期判定不被后续阶段改写。",
        "可证伪的验收：258 项单元测试（截至 2026-11-28，含专家复盘 12 项 + 立即数算术 6 项 + 字节码 v2 3 项 + 位运算/字节访问 10 项）+ 五条 C 产物离线判定 + 字形层往返自证，一条命令跑完，退出码可直接接 CI。",
        "零第三方依赖的核心链路：编译器、虚拟机、反编译器只用 Python 标准库，便于分发与审查。",
    ]:
        para(doc, "· " + s)
    heading(doc, "三、需要您补充的字段", 1)
    for s in [
        f"著作权人已填「{OWNER}」，联系方式已填（{CONTACT}）；证件号码由申报系统实名认证环节提供，无需手写。",
        "开发完成日期与是否已发表已定：完成 2026-11-28、已发表（首次发表日期同 2026-11-28），见申请表。",
        "若有合作开发者或委托开发，需补合同与权属约定。",
    ]:
        para(doc, "· " + s)
    doc.save(OUT / "02-软件著作权申请表（填写稿）.docx")


def build_manual():
    doc = new_doc("用户手册", f"{NAME} {VER}", signer=SIGNER)
    header_text(doc, f"{NAME} {VER} 用户手册", with_pageno=True)
    footer_pagenum(doc)

    heading(doc, "1 软件简介", 1)
    para(doc, "汉界是一套汉字原生的编译—执行系统。它把「汉字」同时用作高级语言的关键字与运算符、虚拟机指令的助记符、"
              "字节码操作码的可读映射，以及字形数据库的索引键。用它可以写 .hj 源码、编译成字节码在自带虚拟机上执行，"
              "也可以反向从字节码还原源码。")
    para(doc, "系统由五部分组成：编译器（词法/语法/语义 → 统一 AST → HVM 汇编）、汇编器（两遍 + 自动放宽）、"
              "虚拟机（栈帧 + 指令模拟）、反编译器（字节码 → 源码）、字形层与词典层。")

    heading(doc, "2 运行环境", 1)
    table(doc, [
        ["项", "要求"],
        ["操作系统", "Windows 10/11、Linux、macOS（x86-64 或 arm64）"],
        ["运行时", "Python 3.12 及以上；核心功能仅用标准库"],
        ["字体", "随附 Noto Serif CJK SC（SIL OFL 1.1，约 24.5 MB），位于 data/fonts/；"
                 "覆盖 8105/8105 规范汉字。--font 与 HJ_FONT 只能指向该目录内的文件"],
        ["C 编译器", "可选，仅「C 产物真实编译」测试需要（MSVC 或 TCC）"],
        ["磁盘", "源码与数据约 165 MB（含 8105 字表与字形数据 162 MB、字体 24.5 MB）"],
    ], widths=[4.0, 12.0])

    heading(doc, "3 安装与运行", 1)
    para(doc, "无需安装：把整个目录复制到任意位置，用 Python 解释器运行 tools/hj.py 即可。")
    para(doc, "Windows PowerShell 示例：")
    para(doc, '    $py = "python"\n    & $py tools\\hj.py run tests\\cases\\a_square.hj', indent=False, font="Consolas", size=9.5)
    para(doc, "若系统里有多个 Python，建议显式指定 3.12 解释器路径。")

    heading(doc, "4 快速上手", 1)
    para(doc, "第一个程序（tests/cases/a_square.hj 的精简版）：")
    para(doc, "    边长 = 5\n    面积 = 边长 * 边长\n    印(面积)", indent=False, font="Consolas", size=9.5)
    para(doc, "运行：", indent=False)
    para(doc, "    & $py tools\\hj.py run 你的文件.hj", indent=False, font="Consolas", size=9.5)
    para(doc, "输出 25。整个链路的完整校验：")
    para(doc, "    & $py tools\\hj.py vt 你的文件.hj", indent=False, font="Consolas", size=9.5)
    para(doc, "vt = verify & test：编译、执行、往返一致性一次跑完，任何一步不一致都会给出行号级错误。")

    heading(doc, "5 命令行参考", 1)
    para(doc, "统一入口：python tools/hj.py <子命令> [参数]。共 12 个子命令。")
    table(doc, [
        ["子命令", "作用", "常用参数"],
        ["build", "编译 .hj 源码为字节码", "source；-o 输出基名"],
        ["asm", "汇编 .hvm 文本", "source；-o 输出基名"],
        ["run", "编译并执行，或直接执行 .hjm / .hjz", "source；--trace 逐条打印指令；--max-steps 步数上限"],
        ["vt", "编译 + 执行 + 往返一致性校验", "source；--to py|c 追加目标语言往返；--show-asm；--max-steps"],
        ["to", "把 .hj 转译成 Python 或 C 源码", "source；--to py|c；-o 输出文件"],
        ["pack", "把 .hj/.hjw 及依赖打包成 .hjz/.hjzw 归档", "source；-o 归档路径；--include 依赖文件"],
        ["decompile", "字节码 → 汉界源码", "source(.hjm)；-o 输出文件，省略则打印"],
        ["disasm", "字节码 → 汇编文本", "source(.hjm)；-o 输出文件"],
        ["cc", "打印本机可用的 C 编译器路径", "无；找不到返回码 1"],
        ["verify-c", "C 产物五条离线验收（无需编译器）", "一个或多个 .hj 路径"],
        ["lex", "查看词典：概览 / 查字 / 校验补丁链", "form 字形；--check"],
        ["glyph", "8105 字表索引查询与字形导出", "term；--level/--strokes/--radical 过滤；"
                                               "--svg/--dxf 导出；--lex 联查词典；--json"],
    ], widths=[2.4, 6.6, 7.0])
    para(doc, "所有命令的退出码：0 成功；1 校验失败、参数错误或文件不存在；2 内部错误（预留）；3 运行期错误（如除零）。")

    heading(doc, "6 语言速查", 1)
    para(doc, "汉界的关键字与运算符都是汉字，与 Python 语义一一对应。完整对照见随附《Python 汉化词法总表》。常用示例如下（全部可直接编译运行）：")
    table(doc, [
        ["含义", "汉界写法", "对应 Python"],
        ["定义函数", "定义 名(甲, 乙): … 返 值", "def … return"],
        ["赋值", "名 = 表达式", "x = expr"],
        ["条件", "若 条件: … 否: …", "if / else"],
        ["循环", "当 条件: … 断 ／ 续", "while … break/continue"],
        ["输出", "印(值) ／ 印(\"文本\")", "print"],
        ["判等", "?= （求等）", "=="],
        ["赋值/判等兼用", "= （对称判等与赋值）", "= / =="],
    ], widths=[3.0, 7.0, 5.0])

    heading(doc, "7 常见错误与处理", 1)
    table(doc, [
        ["现象", "原因", "处理"],
        ["报「该字在此位置没有可用义项」", "用了词典里没登记在该槽位的字", "用 hj lex 查该字登记了哪些槽位"],
        ["报歧义并列出多个候选", "同一槽位有多条同形词条", "改源码用词，或加限定，或补丁退役其中一个"],
        ["宽指令缺载荷字 / 文件截断", ".hjm 不完整", "重新编译；不要手工截断字节码"],
        ["行号对不上", "合并了多行或用了续行符", "看 vt 输出的行号是源码物理行"],
        ["报「无法识别的字符 '\\ufeff'」", "旧版本对带 BOM 的文件报错；V1.0 已容错，若仍报错说明是更早的版本", "用无 BOM 的 UTF-8 重存，或升级"],
        ["执行疑似卡住", "死循环由步数上限拦截（默认一千万步）", "run 时加 --max-steps 200000 缩小上限"],
        ["想换字体", "V1.0 只认 data/fonts/ 内的字体", "把新的 .ttf/.ttc/.otf 放进去（建议 OFL 授权），或用 --font 指向该目录内的文件"],
    ], widths=[5.0, 5.5, 5.5])

    heading(doc, "8 文件格式", 1)
    para(doc, "汉界用六种扩展名界定「源码—产物—应用」三层，与 Python 的 .py/.pyc/.pyd/.pyz/.pyw/.pyzw 一一对应：")
    table(doc, [
        ["扩展名", "内容", "说明"],
        [".hj", "汉界源码", "UTF-8，一行一条语句（Python: .py）"],
        [".hjm", "编译后的字节码 v2", "32 位定长字；头部含指令区 CRC32 与常量池哈希，同名 .str/.sym 一起生成（Python: .pyc）"],
        [".hjtw", "扩展模块（Windows）", "预留：当前版本无可加载的二进制扩展 ABI（Python: .pyd）"],
        [".hjz", "可执行 ZIP 归档", "程序及其依赖打包，`hj run app.hjz` 直接执行（Python: .pyz）"],
        [".hjw", "无控制台窗口脚本（Windows）", "与 .hj 同语法，关联到 hjw 命令后不弹黑框（Python: .pyw）"],
        [".hjzw", "无窗口版可执行 ZIP 归档", "Python: .pyzw"],
    ], widths=[3.0, 5.0, 8.5])
    para(doc, "配套文件（不单独作为入口）：")
    table(doc, [
        ["扩展名", "内容", "说明"],
        [".hvm", "HVM 汇编文本", "助记符为汉字，可直接 asm"],
        [".str", "字符串常量池", "UTF-8，按索引引用"],
        [".sym", "语义环境凭证", "词典指纹 + 生效补丁 + AST 哈希"],
        [".hjlex / .hjlexp", "词典 base / 补丁", "JSON Lines，带指纹校验"],
        ["旧产物 .bin", "字节码（兼容）", "加载仍接受，新产物一律写 .hjm"],
    ], widths=[3.0, 5.0, 8.5])

    heading(doc, "9 术语表", 1)
    table(doc, [
        ["术语", "含义"],
        ["形", "源码里出现的汉字或汉字串，如「大」「大等」"],
        ["槽位", "形出现的句法位置，如 src.op（运算符位）、asm.op（汇编助记符位）"],
        ["义项", "某形在某槽位上的一个确定含义，带唯一 id"],
        ["码", "义项对应的机器表示：运算符符号、操作码、概念号或结合规则"],
        ["帧槽", "函数局部变量在内存栈里的位置，按 [FP+4i] 编址"],
        ["宽形式", "立即数超出 9 位时自动切换的两字指令，操作码置 0x80 位"],
        ["常量池", "字符串字面量的集中存储区，.str 文件，按索引引用"],
        ["语义环境", "编译产物记录的三项凭证：词典指纹、生效补丁、AST 哈希"],
    ], widths=[3.0, 13.5])

    heading(doc, "10 一个完整流程", 1)
    para(doc, "下面以 tests/cases/a_square.hj 为例，把编译、执行、反编译、转译四条路径各走一遍（输出为实测）。")
    para(doc, "① 源码：", indent=False, bold=True)
    para(doc, "定义 平方(甲):\n    返 甲 * 甲\n\n定义 主():\n    甲 = 5\n    乙 = 平方(甲)\n    印(乙)", indent=False, font="Consolas", size=9)
    para(doc, "② 编译：python tools/hj.py build a_square.hj -o build/a_square", indent=False, font="Consolas", size=9)
    para(doc, "   输出：[编译] a_square.hj → 31 条指令（宽形式 0 条），0 条字符串；生成 .hjm/.str/.sym/.hvm 四个文件。", indent=False)
    para(doc, "③ 执行：python tools/hj.py run a_square.hj → 输出 25。", indent=False)
    para(doc, "④ 反编译：python tools/hj.py decompile build/a_square.hjm → 还原出与源码语义等价的 .hj 文本，"
              "变量名从同名 .sym 里恢复。", indent=False)
    para(doc, "⑤ 转译：python tools/hj.py to a_square.hj --to c → 生成带 hj-map 映射块的 C 源码，"
              "可交给 MSVC/TCC 编译运行，输出同样是 25。", indent=False)

    heading(doc, "11 性能与限制", 1)
    para(doc, "解释执行：HVM 为纯 Python 模拟器，单次执行受步数上限保护（默认一千万步）。"
              "编译为可执行 C 后可脱离 Python 运行。")
    para(doc, "规模：8105 字索引约 1.6 MB；字形轮廓按需从字体提取，批量导出 8105 字约需数分钟。")
    para(doc, "不支持：浮点、异常捕获的完整语义、类与继承、模块系统；这些属于后续版本范围，"
              "当前子集见 spec/py-c-subset.md。")

    heading(doc, "12 配套资料", 1)
    table(doc, [
        ["资料", "用途"],
        ["Python 汉化词法总表（v12）", "Python 全表面的中文命名、中文翻译、关联与审计记录"],
        ["C 汉化词法总表（v1）", "C99/C11 词法面，复用 Python 命令词"],
        ["C++ 汉化词法总表（v1）", "C++20/23 词法面，复用 Python 命令词"],
        ["汉界三语词法总表（v4）", "Python/C/C++ 合并总表：语言 → 语义母集 → 子分类，命令词跨语言一致"],
        ["汉界提示词库（v1）", "2094 命令词候选库：全拼/首字母/别名/英文反查"],
        ["输入法与符号规范", "符号即命令词、默认键位习惯、全半角统一规则"],
        ["汉界编码表（v1）", "字码、词码、字节布局与校验记录"],
        ["用户手册（本文）", "安装、命令、语言速查、错误处理"],
        ["设计说明书", "架构、模块、机制、接口、测试"],
    ], widths=[5.5, 11.0])

    heading(doc, "13 常见问题（FAQ）", 1)
    for q, a in [
        ("必须有 Python 吗？", "编译与执行需要 Python 3.12+；若只要运行结果，可先用 `hj to --to c` 生成 C 源码再编译成原生可执行文件。"),
        ("为什么汉字运算符两边要有空格？", "词法规则是「先取最长汉字串，整串恰好是登记词才成词」，所以 `1加2` 会被读成 `1` 与名字 `加2`。"
                                        "这与 Python 的 `and`/`or` 同一条规则。"),
        ("能写浮点数吗？", "当前子集只有 32 位整数（含回绕语义），浮点属后续版本。"),
        ("`.hjm` 能跨版本运行吗？", "能，但会核对词典指纹：不一致时只警告不阻断，并提示重新编译。指令集已冻结，操作码含义不变。"),
        ("词典怎么扩展？", "在 `data/lexicon/base.hjlex` 加词条，或用补丁 `.hjlexp`；补丁必须写 `why`，且不能改身份与行为字段。"),
        ("字形导出为什么只用随附字体？", "外部字体是解析器的已知攻击面，V1.0 起把字体来源限制在 `data/fonts/`。"),
    ]:
        p = doc.add_paragraph()
        r = p.add_run("问：" + q)
        cnfont(r, "黑体", 10.5, True)
        para(doc, "答：" + a)
    doc.save(OUT / "04-用户手册.docx")


def build_design():
    doc = new_doc("设计说明书", f"{NAME} {VER}", signer=SIGNER)
    header_text(doc, f"{NAME} {VER} 设计说明书", with_pageno=True)
    footer_pagenum(doc)

    heading(doc, "1 设计目标与边界", 1)
    para(doc, "目标是验证一个命题：汉字可以同时承担高级语言语法、汇编助记符与字形索引键三种角色，"
              "并且这条链路不依赖英文中介。为此系统自建中间表示、指令集、字节码与虚拟机，而不是把中文关键字翻译成英文后交给既有的运行时。")
    para(doc, "边界：字形层只做索引与轮廓导出，不做笔画切分（字体里没有笔顺信息）；"
              "名词绑定不做强制；跨句指代不在本期范围。")

    heading(doc, "2 总体架构", 1)
    para(doc, "七层模型（自底向上）：")
    table(doc, [
        ["层", "名称", "职责", "实现位置"],
        ["L0", "物理层", "不在本软件范围", "—"],
        ["L1", "机器码层", "32 位定长字、8 位操作码、宽形式标志", "src/hj/isa.py"],
        ["L2", "汇编层", "汉字助记符、两遍汇编、立即数自动放宽", "src/hj/assembler.py"],
        ["L3", "虚拟机层", "栈帧、指令模拟、断与续", "src/hj/vm.py、frames.md"],
        ["L4", "统一 AST 层", "汉界/Python/C 共享的中间表示", "src/hj/ast_nodes.py"],
        ["L5", "多语言桥接层", "汉界 ⇄ Python ⇄ C 双向转译", "codegen_py.py / parser_py.py / codegen_c.py / parser_c.py"],
        ["L6", "汉字数据层", "笔画/部首/字形轮廓/结构关系", "src/hj/glyphs/"],
        ["L7", "应用语义层", "词典、诊断、反编译、工具链", "lexicon.py、decompiler.py、toolchain.py"],
    ], widths=[1.2, 3.0, 7.0, 5.0])
    para(doc, "数据流：")
    para(doc, ".hj 源码 → 词法（词典驱动）→ 语法（AST）→ 语义（槽位唯一化）→ 代码生成（HVM 汇编）→ "
              "汇编（两遍，自动放宽）→ .hjm + .str + .sym → 虚拟机执行 → 输出",
         indent=False, font="Consolas", size=9)

    heading(doc, "3 模块设计", 1)
    table(doc, [
        ["模块", "职责", "关键点"],
        ["isa.py", "指令集唯一真源", "操作码表、寄存器表、宽形式判定、合法性校验"],
        ["lexer.py", "词法分析", "由词典驱动，不硬编码汉字表；最长匹配 + 整串成词"],
        ["parser.py", "汉界语法分析", "递归下降，产生统一 AST"],
        ["sema.py", "语义分析", "槽位唯一化、类型与帧槽分配、拒绝入口返回"],
        ["codegen_hvm.py", "AST → HVM 汇编", "寄存器约定、调用点保存临时寄存器、帧开关"],
        ["assembler.py", "两遍汇编", "第一遍定地址，第二遍定值；超出 9 位立即数自动放宽；跳转目标是指令索引"],
        ["vm.py", "虚拟机", "32 位回绕算术、栈帧、除零与越界报错、断/续"],
        ["decompiler.py", "反编译", "骨架识别、帧剥离、控制流还原；读 .sym 恢复名字"],
        ["lexicon.py", "词典", "四类码空间（I/N/Q/S）、分槽位唯一化、补丁链与指纹"],
        ["glyphs/", "字形层", "8105 索引、四索引查询、SVG/DXF 导出、往返自证"],
        ["toolchain.py", "流水线编排", "编译→汇编→执行→校验的编排与错误收集"],
        ["hj.py", "命令行入口", "12 个子命令，统一退出码"],
    ], widths=[3.0, 5.0, 8.0])

    heading(doc, "4 关键机制", 1)
    heading(doc, "4.1 词典唯一化", 2)
    para(doc, "同一个字形在不同句法槽位（如运算符位、语句位、汇编助记符位）可以有不同含义；但在同一槽位内，"
              "候选必须唯一：0 个候选报「无义项」，多于 1 个报歧义并列出全部候选条目的 id、释义与来源文件行号。"
              "禁止「取第一个」「按词频择优」。")
    para(doc, "词典以 JSON Lines 存储，base 文件带指纹，补丁锚定指纹；覆盖只允许改释义与备注，身份与行为字段只能「新增 + 退役」。")
    heading(doc, "4.2 指令集与宽形式", 2)
    para(doc, "固定 32 位字：操作码 8 位、三个寄存器字段各 5 位、立即数 9 位。立即数超出 9 位时自动切换宽形式："
              "操作码置 0x80 位，后跟 32 位载荷字，指令变 2 字。可放宽的助记符是封闭集合，其余助记符带 0x80 位判为非法。")
    heading(doc, "4.3 栈帧", 2)
    para(doc, "变量不占寄存器，统一落在 [FP+4i] 帧槽；调用时被调方先保存调用方 FP，再令 FP=SP，"
              "按局部槽数抬高栈顶，参数落槽后即可释放参数寄存器。这样调用不再覆盖调用方的局部状态，"
              "跨调用只需保存活跃临时寄存器（r16–r21）。")
    heading(doc, "4.4 落子无悔", 2)
    para(doc, "编译产物 .sym 记录词典指纹、生效补丁与 AST 规范化哈希三项凭证。执行旧产物时若指纹不一致只警告不阻断，"
              "但会明确打印差异，避免「升级词典导致所有旧产物作废」。")
    heading(doc, "4.5 字形层", 2)
    para(doc, "以《通用规范汉字表》8105 字为基准，建立四个索引（单字、HZ 编号、Unicode 码位、序号），"
              "笔画数与部首取自权威表并在 0 缺失的前提下逐条校验；字形轮廓从字体提取、往返比对坐标与折线数，"
              "导出 SVG/DXF 后可读回自证。")

    heading(doc, "5 数据结构与文件格式", 1)
    table(doc, [
        ["对象", "结构", "校验"],
        ["指令字", "8 位操作码 | 5 位 Rd | 5 位 Rs1 | 5 位 Rs2 | 9 位立即数", "保留位、宽形式、载荷完整性"],
        ["字节码 .hjm", "指令索引序列（非字节地址）", "跳转目标 < 指令数、池索引 < 池长"],
        [".str", "UTF-8 字符串按索引", "索引越界即报错"],
        [".sym", "指纹 + 补丁列表 + AST 哈希", "手写汇编无此文件时提示「无法核对语义环境」"],
        [".hjlex", "JSON Lines，一行一词条", "id 唯一、形/槽位/码三字段必填"],
    ], widths=[3.0, 8.0, 5.0])

    heading(doc, "6 接口设计", 1)
    para(doc, "命令行接口：12 个子命令（build/asm/run/vt/to/pack/decompile/disasm/cc/verify-c/lex/glyph），"
              "统一退出码：0 成功、1 校验失败、2 文件不存在、3 运行期错误。")
    para(doc, "Python 接口：toolchain.py 暴露编译与执行函数，api.py 提供稳定入口，供脚本与测试复用。")

    heading(doc, "7 测试与验收", 1)
    para(doc, "258 项单元测试；一条命令五层验收（verify_all.ps1）：单元测试、C 产物五条离线条件、"
              "黄金用例输出比对、字形层依赖与数据链路、P4a 门禁（索引一致性、词典用字审计、三级各 60 字 SVG/DXF 往返）。")
    para(doc, "变异自证：故意写坏 C 产物时测试必须失败，证明校验器不是摆设。")

    heading(doc, "8 已知限制与后续", 1)
    for s in [
        "笔画切分与笔顺不在字形层范围（字体不含笔顺信息）。",
        "名词绑定未强制，跨句指代未实现。",
        "连接词（的/与/则）以保留状态登记，尚未启用。",
        "C 产物为可读转译，不追求与手写 C 同等优化。",
    ]:
        para(doc, "· " + s)

    heading(doc, "9 汉化编码与字节格式", 1)
    para(doc, "字形码（字级）：部首 8 位 + 剩余笔画 4 位 + 桶内序号 4 位 = 16 位；一级/二级字且剩余≤14、序号≤14 者用 2 字节短码，"
              "其余用 3 字节长码。码值只由《通用规范汉字表》的定序决定，与词表增删无关。")
    table(doc, [
        ["首字节", "含义", "长度", "后续"],
        ["0x00", "保留", "—", "—"],
        ["0x01–0xD6", "汉字短码（部首号）", "2", "剩余笔画<<4 | 桶内序号"],
        ["0xD7–0xF0", "汉字长码（215+剩余笔画）", "3", "部首号 | 桶内序号"],
        ["0xF1", "dunder 标记 __X__", "2+n", "n | X 的字码"],
        ["0xF2", "ASCII 转义", "2", "1 字节"],
        ["0xF3", "其它 Unicode（仅 BMP）", "3", "UTF-16BE 2 字节；非 BMP 报错"],
        ["0xF4–0xFE", "保留", "—", "—"],
        ["0xFF", "流结束", "1", "—"],
    ], widths=[3.0, 6.5, 2.0, 6.0])
    para(doc, "词级码：对命令词做等权 canonical 前缀码（1–2 字节），仅作词典索引，不参与字节流——词表一变它就变，"
              "不能当持久格式。编码表与注释见随附《汉界编码表》，编解码器为 tools/hjcode.py，往返自证 9/9 通过。")

    heading(doc, "10 错误处理策略", 1)
    table(doc, [
        ["阶段", "错误类型", "退出码", "处理方式"],
        ["词法", "无法识别的字符 / 未闭合字符串 / 缩进不一致", "1", "报行号列号，停止编译"],
        ["语法", "意外记号 / 括号不配对", "1", "报行号，给出期望的记号"],
        ["语义", "未定义函数 / 无义项 / 歧义 / 入口含返", "1", "报行号，歧义时列出全部候选来源"],
        ["汇编", "立即数越界 / 未知助记符 / 标签未定义", "1", "报源行号"],
        ["加载", "魔数不符 / 版本不支持 / 条数不符 / 目标越界 / 池越界", "1", "拒绝执行，不静默"],
        ["运行", "除零 / 值栈上下溢 / 内存越界 / 步数超限", "3", "报具体地址或步数"],
    ], widths=[2.2, 7.0, 2.0, 5.5])
    para(doc, "原则只有一条：**凡是能证明产物损坏的情况，一律报错，不做「就近匹配」或「按最像的处理」**。"
              "这条原则在字节码校验、词典唯一化、字形往返三处一致执行。")

    heading(doc, "11 测试矩阵", 1)
    table(doc, [
        ["层", "内容", "规模"],
        ["单元", "词法、语法、语义、汇编、虚拟机、反编译、词典、字形索引", "258 项"],
        ["端到端", "黄金用例：源码 → 字节码 → 执行 → 期望输出比对", "10 个 .hj 用例"],
        ["桥接", "汉界 ⇄ Python ⇄ C 的双向转译与 AST 往返", "各 10 例"],
        ["离线验收", "C 产物五条判定：AST 往返、映射完整、纯 ASCII、零初始化、全路径返回", "全用例"],
        ["字形", "索引四查、笔画/部首过滤、SVG/DXF 导出后读回自证", "抽样 3×60 字"],
    ], widths=[2.2, 9.0, 5.5])

    heading(doc, "12 版本与部署", 1)
    para(doc, "版本号 V1.0 对应内部设计记录 v1.32。发布形态为源码目录 + 随附字体 + 数据文件，"
              "不含编译产物；运行时只依赖 Python 3.12 标准库（字形导出另需 fontTools/ezdxf）。")
    para(doc, "部署方式：整目录复制即可，无需安装；`python tools/hj.py` 为唯一入口。"
              "字节码为持久化格式，指令集已冻结（P0），新版本不得改变已发布操作码的含义。")

    heading(doc, "13 模块接口一览", 1)
    table(doc, [
        ["模块", "对外接口", "说明"],
        ["api", "compile_text / compile_file / run_assembly / run_text / run_file", "源码到执行的唯一入口"],
        ["isa", "encode / decode / decode_all / validate_flow", "指令编解码与静态校验"],
        ["assembler", "assemble / load / save / Assembly", "文本汇编与字节码文件读写"],
        ["vm", "VM(asm, entry=, step_limit=).run()", "解释执行，返回 VMResult"],
        ["decompiler", "decompile(asm)", "字节码 → AST"],
        ["lexicon", "default() / Lexicon.table() / patches()", "词典加载与槽位唯一化"],
        ["glyphs.index", "lookup / filter / iterate", "8105 字表四索引查询"],
        ["glyphs.outline", "open_font / extract / font_digest", "字形轮廓提取"],
        ["hjcode", "encode / decode", "汉化字节编码（字级码）"],
    ], widths=[2.6, 8.0, 6.0])
    doc.save(OUT / "05-设计说明书.docx")


def main():
    lines, files = collect_source()
    print("源文件", len(files), "总行", len(lines))
    build_checklist()
    build_form(len(lines), len(files))
    build_source_doc(lines, OUT / "03-源程序.docx")
    build_manual()
    build_design()
    for p in sorted(OUT.glob("*.docx")):
        print(p.name, p.stat().st_size)
    softreg_io.publish()


if __name__ == "__main__":
    main()
