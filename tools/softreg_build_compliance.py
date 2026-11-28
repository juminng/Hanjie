"""生成《申请文件合规审查报告》（08）。"""
from __future__ import annotations

from pathlib import Path

from docx import Document
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml.ns import qn
from docx.shared import Cm, Pt, RGBColor

ROOT = Path(__file__).resolve().parents[1]
import softreg_io  # noqa: E402
import softreg_build_docs as docs  # noqa: E402  —— 程序量单一口径

OUT = softreg_io.STAGING
NAME = "汉界高级编程语言汇编系统"
VER = "V1.0"
SIGNER = "Deepseek,东南醉逍遥"
SRC_LINES, SRC_FILES = len(docs.collect_source()[0]), len(docs.collect_source()[1])


def cnfont(run, name="宋体", size=10.5, bold=False):
    run.font.name = name
    run.font.size = Pt(size)
    run.font.bold = bold
    run._element.rPr.rFonts.set(qn("w:eastAsia"), name)


def para(doc, text, size=10.5, bold=False, indent=True):
    p = doc.add_paragraph()
    if indent:
        p.paragraph_format.first_line_indent = Pt(size * 2)
    p.paragraph_format.space_after = Pt(4)
    p.paragraph_format.line_spacing = 1.2
    r = p.add_run(text)
    cnfont(r, "宋体", size, bold)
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
    sec.left_margin = sec.right_margin = Cm(2.0)
    sec.top_margin, sec.bottom_margin = Cm(2.0), Cm(1.8)
    st = doc.styles["Normal"]
    st.font.name = "宋体"
    st.font.size = Pt(10.5)
    st.element.rPr.rFonts.set(qn("w:eastAsia"), "宋体")

    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    r = p.add_run("软件著作权登记申请文件合规审查报告")
    cnfont(r, "黑体", 20, True)
    p2 = doc.add_paragraph()
    p2.alignment = WD_ALIGN_PARAGRAPH.CENTER
    r2 = p2.add_run(f"审查对象：{NAME} {VER}　｜　审查视角：审计 + 法规对照　｜　2026-11-23")
    cnfont(r2, "宋体", 9.5)
    p3 = doc.add_paragraph()
    p3.alignment = WD_ALIGN_PARAGRAPH.CENTER
    r3 = p3.add_run(f"开发署名：{SIGNER}")
    cnfont(r3, "楷体", 11, True)

    heading(doc, "0 结论摘要", 1)
    para(doc, "**申请条件（形式要件）已满足可得受理的程度**：材料齐、格式对、字段一致；"
              "但有三处必须补齐才可提交——身份证明、开发完成日期、是否已发表；另有四处建议补强（见第 5 节）。")
    para(doc, "**原创性（实质条件）目前只能自证，不能外部举证**：代码为自研，第三方仅以「可选依赖」形式引用且未打包；"
              "但仓库没有版本库（无 .git），缺少时间线与开发过程留痕，这是原创性举证上最薄的一环。")
    table(doc, [
        ["维度", "结论", "说明"],
        ["形式要件", "基本满足", "申请表/源程序/文档齐备，格式与一致性已核"],
        ["鉴别材料", "满足", "源程序 60 页 × 50 行；文档 2 份，估算 30+ 行/页"],
        ["证明文件", "缺", "身份证明（个人身份证/单位营业执照）未附"],
        ["独创性", "可自证，待留痕", "无第三方源码复制；但无版本库与开发记录"],
        ["权利归属", "已填", "著作权人=张峻铭（1083936140@qq.com）；开发方式=独立开发已在表内声明"],
    ], widths=[2.4, 3.2, 10.6])

    heading(doc, "1 审查依据（法规与文件）", 1)
    para(doc, "本报告按下列规范性文件的形式审查要点逐条核对。条文以官方最新文本为准，本报告为实务核对，不构成法律意见。")
    table(doc, [
        ["文件", "关键条款", "审查要点"],
        ["《计算机软件保护条例》", "第四条", "受保护的软件必须由开发者**独立开发**，并已固定在某种有形物体上"],
        ["《计算机软件保护条例》", "第五条", "中国公民、法人或其他组织对其开发的软件，不论是否发表，依法享有著作权"],
        ["《计算机软件保护条例》", "第六条", "保护不延及思想、处理过程、操作方法或数学概念本身"],
        ["《计算机软件保护条例》", "第七条", "可向认定的登记机构办理登记；登记证明文件是登记事项的**初步证明**"],
        ["《计算机软件著作权登记办法》", "第九条", "应提交：申请表、鉴别材料（程序+文档）、证明文件"],
        ["《计算机软件著作权登记办法》", "第十条", "鉴别材料取源程序与任一种文档的**前、后各连续 30 页**；"
                                            "不足 60 页全部提交；**源程序每页不少于 50 行，文档每页不少于 30 行**"],
        ["《计算机软件著作权登记办法》", "第十一条", "证明文件：身份证明；合作/委托开发另附合同；权利继受另附证明"],
        ["《计算机软件著作权登记办法》", "第十二条", "符合要求的，自受理之日起 60 个工作日内完成审查"],
    ], widths=[4.2, 3.4, 8.6])

    heading(doc, "2 申请条件逐条核查", 1)
    table(doc, [
        ["条件", "依据", "本项目的证据", "结论"],
        ["独立开发", "条例第四条", "src/hj 全部为自研模块；第三方仅 fontTools/ezdxf/PIL/openpyxl 等，"
                                "且只在工具与字形导出路径按需导入，未打包、未修改", "满足（待留痕）"],
        ["已固定在有形载体", "条例第四条", "源码目录、.bin/.str/.sym 产物、8105 字表与索引文件", "满足"],
        ["主体适格", "条例第五条", "著作权人=张峻铭（联系方式已填）；开发方式声明为独立开发", "满足"],
        ["材料齐备", "办法第九条", "申请表、源程序、2 份文档已备；身份证明未附", "缺 1 项"],
        ["鉴别材料合规", "办法第十条", "源程序 60 页、每页 50 行、行号 00001–03000；文档 2 份均超过 30 行/页估", "满足"],
        ["版本与名称一致", "实务要求", "六份材料统一为「" + NAME + "」与「" + VER + "」；页眉页码齐全", "满足"],
    ], widths=[3.0, 2.6, 8.2, 2.4])

    heading(doc, "3 材料逐项实测", 1)
    table(doc, [
        ["材料", "要求", "实测", "结论"],
        ["申请表", "字段完整、与证明材料一致", "16 字段已填，著作权人=张峻铭、联系方式已填、已发表（2026-11-28）；程序量 " + f"{SRC_LINES:,}" + " 行（与 02 同口径）",
         "待补 1 项"],
        ["源程序", "前 30 + 后 30 页，每页 ≥50 行，页眉含名称版本页码", "60 页，每页 50 行，首页含开发署名，"
                                                                "页眉「" + NAME + " " + VER + " 源程序 第 N 页」", "满足"],
        ["文档一：用户手册", "每页 ≥30 行", "13 节，含命令表/术语表/流程/FAQ；估算约 99 行，按 3 页计 33 行/页", "满足（待渲染确认）"],
        ["文档二：设计说明书", "每页 ≥30 行", "13 节，含架构/模块/机制/接口/测试矩阵；估算约 104 行", "满足（待渲染确认）"],
        ["随附：编码表", "可选，体现独创性", "07-汉界编码表.xlsx：说明/字节编码/字码表/词码表/符号码/校验/注释 7 页签，"
                                       "8105 字、1436 命令词，唯一性/对应性/边界行为全过", "满足"],
        ["身份证明", "个人身份证正反面 / 单位营业执照", "未附", "缺"],
    ], widths=[2.6, 4.0, 8.2, 2.4])

    heading(doc, "4 原创性专项核查", 1)
    para(doc, "**（1）代码来源。** 核心链路（词法、语法、语义、代码生成、汇编、虚拟机、反编译、词典、字形索引）"
              "全部为自研，未复制第三方源码。对外部库的引用方式：fontTools/ezdxf 仅在字形导出路径按需导入，"
              "PIL/openpyxl/numpy 只出现在材料生成脚本中，均不随软件分发。")
    para(doc, "**（2）数据与素材来源。** Unihan（Unicode 许可）、通用规范汉字表（国家标准，用于笔画/部首口径）、"
              "Noto Serif CJK SC（SIL OFL 1.1，已随附 LICENSE）。三者用途与许可均已在文档中写明。")
    para(doc, "**（3）可区分的独创点。** 汉字同构的四层映射（语法/助记符/操作码/字形索引共用字符集）、"
              "分槽位唯一化裁决、宽形式系统性编码（宽码 = 基本码 | 0x80）、落子无悔的三项凭证、"
              "字形层「轮廓 ≠ 笔画」的边界声明。以上均为本项目的设计选择，非行业通用做法。")
    para(doc, "**（4）风险点。** 仓库**没有版本库（无 .git，无提交历史）**，无法提供开发时间线；"
              "登记只做形式审查，不查独创性，但一旦发生权属争议，缺时间线会显著削弱举证能力。")
    table(doc, [
        ["核查项", "结论", "说明"],
        ["是否复制第三方源码", "否", "核心模块自研；外部库按需导入、不打包"],
        ["是否使用了受限制的素材", "合规", "Unihan 许可、国标数据、OFL 字体并附 LICENSE"],
        ["是否与既有软件实质相似", "未见", "自研指令集/字节码/虚拟机，非现有 IR 或运行时"],
        ["开发过程留痕", "已建立", "git 仓库（2026-11-28）：2 个提交 + 标签 v1.0-softreg，署名 张峻铭"],
    ], widths=[4.6, 3.0, 9.0])

    heading(doc, "5 缺项、风险与处置", 1)
    table(doc, [
        ["编号", "项", "影响", "处置"],
        ["G1", "身份证明", "缺证明文件不予受理", "个人：身份证正反面；单位：营业执照副本加盖公章"],
        ["G2", "开发完成日期", "申请表必填，且须 ≤ 首次发表日期", "已定 2026-11-28（= 首次发表日期）"],
        ["G3", "是否已发表", "影响是否填首次发表日期", "已发表：GitHub 公开日 2026-11-28"],
        ["G4", "著作权人实名与证件号", "系统校验，符号可能被退回", "已填实名（张峻铭）；证件号由实名认证环节提供"],
        ["R1", "版本库留痕", "原创性举证", "已建立 git 仓库：2 提交 + 标签 v1.0-softreg（2026-11-28）"],
        ["R2", "文档每页行数", "无渲染环境无法精确确认", "用 Word 打开看页数：若文档 3 页，需 ≥90 行（现估算 99/104 行）"],
        ["R3", "源程序首页署名", "属自愿，不影响审查", "已放；若审查要求纯代码，可移除两行署名块"],
        ["R4", "申请表技术特点行数", "过长可能被要求精简", "现约 500 字，属常规范围"],
    ], widths=[1.4, 3.6, 6.0, 6.0])

    heading(doc, "6 提交前清单（按顺序做）", 1)
    for i, s in enumerate([
        "补身份证明（个人身份证正反面 / 单位营业执照副本加盖公章）。",
        "确认开发完成日期与是否已发表，填进申请表（著作权人已填「张峻铭」）。",
        "用 Word 打开 04/05，确认页数与每页行数（目标：每页 ≥30 行）。",
        "打印 03 源程序 60 页、04 与 05 全文；页眉页脚不要缩放（打印缩放设为「实际大小」）。",
        "签字/盖章：个人骑缝签或首页签；单位逐页盖章。",
        "提交后保留受理号；如收到补正通知，按通知逐条改并保留原件。",
        "版本库已建立（标签 v1.0-softreg），后续开发请继续提交留痕。",
    ], 1):
        para(doc, f"{i}. {s}", indent=False)

    heading(doc, "7 审查声明", 1)
    para(doc, "本报告是工程侧自查，依据的是公开的《计算机软件保护条例》《计算机软件著作权登记办法》及登记实务要点，"
              "不构成法律意见；条文编号与最新要求请以中国版权保护中心公布为准。"
              "本报告中的页数与行数为结构实测与估算（本机无 Word/LibreOffice 渲染环境），最终以 Word 打开的实际排版为准。")
    doc.save(OUT / "08-申请文件合规审查报告.docx")
    softreg_io.publish()
    print("saved", OUT / "08-申请文件合规审查报告.docx")


if __name__ == "__main__":
    main()
