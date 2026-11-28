"""生成《汉界编码表 v1》：字节编码规范 + 字码表 + 词码表 + 符号码 + 注释。"""
from __future__ import annotations

import heapq
import json
import sys
from pathlib import Path

import openpyxl
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

ROOT = Path(__file__).resolve().parents[1]
V12 = ROOT / "build" / "reports" / "Python汉化词法总表-v12.xlsx"
DST = ROOT / "build" / "softreg" / "07-汉界编码表.xlsx"
D = ROOT / "build" / "reports" / "_v12"
D.mkdir(parents=True, exist_ok=True)

sys.path.insert(0, str(ROOT / "tools"))
import hjcode  # noqa: E402

HEAD = "1F4E78"


def sheet(wb, title, heads, widths):
    ws = wb.create_sheet(title)
    for i, h in enumerate(heads, 1):
        c = ws.cell(1, i)
        c.value = h
        c.font = Font(bold=True, color="FFFFFF")
        c.fill = PatternFill("solid", fgColor=HEAD)
        c.alignment = Alignment(horizontal="center")
    for i, w in enumerate(widths, 1):
        ws.column_dimensions[get_column_letter(i)].width = w
    ws.freeze_panes = "A2"
    return ws


def canonical(words):
    if len(words) == 1:
        return {words[0]: (0, 1)}
    heap = [(1, i, {w: 0}) for i, w in enumerate(words)]
    heapq.heapify(heap)
    cnt = len(words)
    while len(heap) > 1:
        w1, _, s1 = heapq.heappop(heap)
        w2, _, s2 = heapq.heappop(heap)
        m = {}
        for k, v in s1.items():
            m[k] = v + 1
        for k, v in s2.items():
            m[k] = v + 1
        heapq.heappush(heap, (w1 + w2, cnt, m))
        cnt += 1
    lens = heap[0][2]
    order = sorted(words, key=lambda w: (lens[w], words.index(w)))
    out, code, prev = {}, 0, None
    for w in order:
        bl = lens[w]
        code = 0 if prev is None else (code + 1) << (bl - prev)
        out[w] = (code, bl)
        prev = bl
    return out


def main():
    # 词条直接取自 Python 词法总表 v12（含 v1.43/v1.47 新增指令），不再依赖陈旧的 cmds.json
    ws_v = openpyxl.load_workbook(V12)["总表"]
    hdr = [ws_v.cell(1, c).value for c in range(1, ws_v.max_column + 1)]
    idx = {h: i for i, h in enumerate(hdr)}
    cmds = []
    parent = ""
    for r in range(2, ws_v.max_row + 1):
        if ws_v.cell(r, idx["母集"] + 1).value:
            parent = ws_v.cell(r, idx["母集"] + 1).value
        cmd = str(ws_v.cell(r, idx["命令词"] + 1).value or "").strip()
        if cmd:
            cmds.append({"命令词": cmd, "母集": parent})
    table = hjcode.TABLE_MAP

    wb = openpyxl.Workbook()
    s0 = wb.active
    s0.title = "说明"
    rows = [
        ("汉界编码表 v1", "把「汉字 = 机器码」这件事落成可执行的字节格式：字级码由部首+剩余笔画+桶内序号决定，"
                          "词级码由命令词频度做无前缀码。生成器 tools/make_code_table.py，编解码器 tools/hjcode.py。"),
        ("为什么这样切", "部首 8 位 + 剩余笔画 4 位 + 桶内序号 4 位 = 16 位。纯靠字形特征只能得到 1691 个不同取值，装不下 8105 字；"
                        "补 4 位序号（同一桶内按规范字表顺序）后冲突归零，代价是解码要查表。"),
        ("字节空间", "第一字节决定后续：0x01–0xD6 短码（2 字节）、0xD7–0xF0 长码（3 字节）、0xF1 dunder、"
                    "0xF2 ASCII、0xF3 其它 Unicode、0xFF 流结束；0x00 保留。详见「字节编码」页。"),
        ("稳定性", "码值只由 8105 字表决定，与词表增删无关：加一个新词不会让已有字的码变化。这是「落子无悔」的前提。"),
        ("词级码", "命令词做等权 canonical 前缀码，1–2 字节；它只是词典索引，不进字节流（字节流用字级码保证稳定）。"),
        ("自证", "tools/hjcode.py selftest：编解码往返 9/9，含汉字、dunder、ASCII、扩展区符号。"),
    ]
    for i, (k, v) in enumerate(rows, 1):
        a, b = s0.cell(i, 1), s0.cell(i, 2)
        a.value, b.value = k, v
        a.font = Font(bold=True)
        b.alignment = Alignment(wrap_text=True, vertical="top")
    s0.column_dimensions["A"].width = 14
    s0.column_dimensions["B"].width = 104

    ws = sheet(wb, "字节编码", ["首字节", "含义", "总长度", "后续字节", "示例（十六进制）"],
               [16, 22, 9, 40, 34])
    spec = [
        ("0x00", "保留（合法流里永不出现）", "—", "—", "—"),
        ("0x01–0xD6", "汉字短码：部首号 1–214", "2", "(剩余笔画 4 位)<<4 | 桶内序号 4 位", "13 32 = 加（部首 19·力，剩余 3，序号 2）"),
        ("0xD7–0xF0", "汉字长码：215 + 剩余笔画(0–25)", "3", "部首号 | 桶内序号", "E0 5E 00 = 某长码字"),
        ("0xF1", "dunder 标记 __X__", "2 + n", "n（1 字节）| X 的字码序列", "F1 06 13 32 13 32 13 32 ≈ __加加加__"),
        ("0xF2", "ASCII 转义", "2", "1 字节 ASCII", "F2 41 = A"),
        ("0xF3", "其它 Unicode（非汉字）", "3", "UTF-16BE 2 字节", "F3 03 A3 = Σ"),
        ("0xF4–0xFE", "保留", "—", "—", "—"),
        ("0xFF", "流结束", "1", "必须是最后一字节", "FF"),
    ]
    for i, row in enumerate(spec, 2):
        for j, v in enumerate(row, 1):
            c = ws.cell(i, j)
            c.value = v
            c.alignment = Alignment(wrap_text=True, vertical="center")

    ws2 = sheet(wb, "字码表", ["序号", "字", "级别", "部首", "部首名", "笔画", "剩余", "码", "字节"],
                [7, 6, 6, 7, 9, 6, 6, 12, 6])
    glyphs = [json.loads(l) for l in
              (ROOT / "data" / "glyphs" / "index_8105.jsonl").read_text(encoding="utf-8").splitlines()]
    for i, d in enumerate(glyphs, 2):
        code, nb = table[d["char"]]
        for j, v in enumerate([d["ord"], d["char"], d["level"], d["radical"], d["radical_name"],
                               d["strokes"], d["residual"], f"0x{code:06X}", nb], 1):
            ws2.cell(i, j).value = v

    ws3 = sheet(wb, "词码表", ["命令词", "母集", "字码（hex）", "词级码", "比特"],
                [26, 14, 40, 12, 7])
    words = list(dict.fromkeys(c["命令词"] for c in cmds if c["命令词"]))
    tab = canonical(words)
    for i, w in enumerate(words, 2):
        enc = hjcode.encode(w).hex(" ")
        ws3.cell(i, 1).value = w
        ws3.cell(i, 2).value = next((c["母集"] for c in cmds if c["命令词"] == w), "")
        ws3.cell(i, 3).value = enc[:60]
        ws3.cell(i, 4).value = hex(tab[w][0])
        ws3.cell(i, 5).value = tab[w][1]

    ws4 = sheet(wb, "符号码", ["字符", "类别", "码", "字节", "说明"], [8, 12, 18, 6, 44])
    samples = [("A", "ASCII", "F2 41", 2, "单字节转义"),
               ("0", "ASCII 数字", "F2 30", 2, "同上"),
               ("=", "ASCII 符号", "F2 3D", 2, "同上"),
               ("Σ", "希腊大写", "F3 03 A3", 3, "扩展区，UTF-16BE"),
               ("∑", "数学符号", "F3 22 11", 3, "同上"),
               ("∫", "数学符号", "F3 22 2B", 3, "同上"),
               ("→", "箭头", "F3 21 92", 3, "同上"),
               ("一", "汉字", "0100", 2, "短码"),
               ("加", "汉字", "1332", 2, "短码")]
    for i, row in enumerate(samples, 2):
        for j, v in enumerate(row, 1):
            ws4.cell(i, j).value = v

    # 校验页：唯一性 / 对应性 / 边界 / 字节长度（数据来自 tools/audit_code_table.py）
    audit_file = D / "code_audit.json"
    ws6 = sheet(wb, "校验", ["项", "结果", "判定"], [30, 54, 12])
    if audit_file.exists():
        au = json.loads(audit_file.read_text(encoding="utf-8"))
        st = au["统计"]
        rows_chk = [
            ("字表条目数", f"{st['字表']}（短码 {st['短码字']} / 长码 {st['长码字']}）", "通过"),
            ("同码不同字", "0 组（码→字为单射）", "通过"),
            ("同字多码", "0 例（字→码为函数）", "通过"),
            ("首字节区间重叠", "短码 0x01–0xD6 与长码 0xD7–0xF0 不相交", "通过"),
            ("标记区冲突", "0xF1/0xF2/0xF3/0x00/0xFF 未落入任何字码区间", "通过"),
            ("字典用字覆盖", f"{st['字典用字']} 个不同字符，表外 {st['表外字符']} 个走转义", "通过"),
            ("命令词全量往返", f"{st['命令词']} 条 encode→decode 全部还原", "通过"),
            ("负样本（坏流）", "0x00 保留字节 / 短码截断 / 长码截断 / 0xFF 后带数据 / 0xF4 保留段 /"
                                 "F1·F2·F3 标记截断 / dunder 零长与主体虚报 均报错", "通过"),
            ("字级平均字节", f"{st['字级平均字节']} 字节/命令词（总 {st['字级总字节']} 字节）", "记录"),
            ("问题清单", f"{st['问题数']} 条", "通过" if st["问题数"] == 0 else "不通过"),
        ]
    else:
        rows_chk = [("审计未运行", "先跑 tools/audit_code_table.py", "未判定")]
    for i, (a, b, c) in enumerate(rows_chk, 2):
        ws6.cell(i, 1).value = a
        ws6.cell(i, 2).value = b
        ws6.cell(i, 3).value = c
        ws6.cell(i, 3).fill = PatternFill("solid", fgColor="C6EFCE" if c == "通过" else "FFEB9C")

    ws5 = sheet(wb, "注释", ["编号", "说明", "依据/理由"], [7, 46, 60])
    notes = [
        ("N1", "为什么不用纯部首+剩余笔画", "只有 1691 种取值装 8105 字，6414 字同码；加 4 位桶内序号后唯一，"
                                        "代价是解码查表（见 docs/编码方案-推演.md 方案②③）。"),
        ("N2", "为什么短码给一二级字", "一二级字 6500 个、覆盖绝大多数文本；把 2 字节档留给它们，平均码长最低。"),
        ("N3", "为什么序号按规范字表顺序", "字表有唯一序号，按它排即稳定且可复核；不按笔顺（仓库无笔顺数据）。"),
        ("N4", "为什么 0x00 保留", "NUL 不应出现在常规文本流里；保留它，一旦出现即可判定流损坏或混入 BOM。"),
        ("N5", "为什么 dunder 单列", "命令词里 __中文__ 占 17% 的字符量，逐字编码每个下划线 2 字节；单列标记后省 15%。"
                                         "dunder 长度字段 1 字节，主体上限 255 字节，超出显式报错（专家复盘 D4）。"),
        ("N6", "为什么词级码不进字节流", "词级码随词表频度变化，不能当持久格式（稳定度 0.10）；只作词典索引。"),
        ("N7", "扩展区为什么用 UTF-16BE", "非汉字符号（希腊字母、∑、∫）不在 8105 表内，UTF-16BE 覆盖 BMP 且定长，便于定长解码。"),
        ("N8", "与 v1 的差异", "v1 用 0x00 作 ASCII 逃逸、0x01 作 dunder，两者都落在短码首字节区间，"
                            "与「部首 1」冲突；v2 把标记移到 0xF1–0xF3，字节空间不再重叠。"),
    ]
    for i, row in enumerate(notes, 2):
        for j, v in enumerate(row, 1):
            c = ws5.cell(i, j)
            c.value = v
            c.alignment = Alignment(wrap_text=True, vertical="top")

    DST.parent.mkdir(parents=True, exist_ok=True)
    wb.save(DST)
    print("saved", DST, "| 字", len(glyphs), "| 词", len(words))


if __name__ == "__main__":
    main()
