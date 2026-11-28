"""统计六份材料的结构指标，供合规审查使用（无法渲染 PDF，用字符量估算行/页）。"""
from pathlib import Path

from docx import Document

W = Path(r'E:\deepseek_r1\汉界\build\softreg')
CHAR_PER_LINE = 39   # A4 21cm - 4.4cm 边距 = 16.6cm，10.5pt 汉字约 0.42cm/字 → 约 39 字/行
LINE_PER_PAGE = 49   # 可用高 25.7cm，10.5pt 行距 1.35 ≈ 0.52cm/行


def text_len(doc):
    n = 0
    for p in doc.paragraphs:
        n += len(p.text)
    for t in doc.tables:
        for row in t.rows:
            for cell in row.cells:
                n += len(cell.text)
    return n


def pages_of(doc):
    breaks = 0
    for p in doc.paragraphs:
        for r in p.runs:
            breaks += r._element.xml.count('w:br w:type="page"')
    return breaks + 1


for f in sorted(W.glob("*.docx")):
    d = Document(f)
    chars = text_len(d)
    pages = pages_of(d)
    lines = chars / CHAR_PER_LINE
    print(f"{f.name:<40} 字符 {chars:>6}  页 {pages:>2}  估算行 {lines:>6.0f}  行/页 {lines / pages:>5.1f}")
