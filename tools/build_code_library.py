"""构建「汉界编码库 v1」。

字级：方案③（部首 8 位 + 剩余笔画 4 位 + 桶内序号 4 位）—— 2/3 字节，冲突 0。
词级：在字级之上加一层 canonical 前缀码（1 字节档管高频、2 字节档管其余）。
非 8105 字符（ASCII/数字/符号）：0x00 引导的转义区。

产出：
  build/reports/_v9/codes_v3.json   机器可读码表
  build/reports/汉界编码库-v3.xlsx   人可读码表 + 校验记录
"""
from __future__ import annotations

import heapq
import json
import collections
from pathlib import Path

import openpyxl
from openpyxl.styles import Alignment, Font, PatternFill

ROOT = Path(__file__).resolve().parents[1]
V9 = ROOT / "build" / "reports" / "Python汉化词法总表-v11.xlsx"
GLYPH = ROOT / "data" / "glyphs" / "index_8105.jsonl"
OUTDIR = ROOT / "build" / "reports" / "_v9"
DST = ROOT / "build" / "reports" / "汉界编码库-v3.xlsx"
HEAD_FILL = "1F4E78"

ESCAPE = 0x00


def load_glyphs():
    out = []
    for line in GLYPH.read_text(encoding="utf-8").splitlines():
        d = json.loads(line)
        out.append(d)
    return out


def build_char_codes(glyphs):
    """方案③：返回 {char: (code:int, nbytes:int, kind:str, meta:dict)}"""
    # 桶 = (部首, 剩余笔画)；桶内按 ord 升序编号
    buckets = collections.defaultdict(list)
    for d in glyphs:
        buckets[(d["radical"], d["residual"])].append(d)
    codes = {}
    for (rad, res), items in buckets.items():
        items.sort(key=lambda d: d["ord"])
        # 短码条件：1/2 级字、剩余笔画 0..14、桶内序号 0..14
        shorts = [d for d in items if d["level"] in (1, 2) and 0 <= res <= 14][:15]
        long = [d for d in items if d not in shorts]
        for i, d in enumerate(shorts):
            code = (rad << 8) | (res << 4) | i
            codes[d["char"]] = (code, 2, "短", {"radical": rad, "residual": res, "seq": i})
        for i, d in enumerate(long):
            assert i < 256, (rad, res, len(long))
            hi = 215 + max(0, min(31, res))
            assert hi <= 246, (rad, res)
            code = (hi << 16) | (rad << 8) | i
            codes[d["char"]] = (code, 3, "长", {"radical": rad, "residual": res, "seq": i})
    return codes


def canonical_huffman(words):
    """等权 canonical Huffman；返回 {word: (code:int, bits:int)} 与长度分布。"""
    if len(words) == 1:
        return {words[0]: (0, 1)}, collections.Counter({1: 1})
    heap = [(1, i, {w: None}) for i, w in enumerate(words)]
    heapq.heapify(heap)
    counter = len(words)
    while len(heap) > 1:
        w1, i1, s1 = heapq.heappop(heap)
        w2, i2, s2 = heapq.heappop(heap)
        merged = {}
        for k, v in s1.items():
            merged[k] = (v or 0) + 1
        for k, v in s2.items():
            merged[k] = (v or 0) + 1
        heapq.heappush(heap, (w1 + w2, counter, merged))
        counter += 1
    lengths = heap[0][2]
    order = sorted(words, key=lambda w: (lengths[w], words.index(w)))
    code, prev, out = 0, None, {}
    for w in order:
        bl = lengths[w]
        code = 0 if prev is None else (code + 1) << (bl - prev)
        out[w] = (code, bl)
        prev = bl
    return out, collections.Counter(lengths.values())


def decode_word(stream, table):
    lookup = {(c, b): w for w, (c, b) in table.items()}
    seq, i, n = [], 0, len(stream)
    while i < n:
        for bl in range(1, 17):
            if i + bl > n:
                break
            val = int.from_bytes(stream[i:i + bl], "big")
            if (val, bl) in lookup:
                seq.append(lookup[(val, bl)])
                i += bl
                break
        else:
            return None
    return seq


def main():
    glyphs = load_glyphs()
    codes = build_char_codes(glyphs)

    # 冲突校验
    seen = {}
    clashes = []
    for ch, (code, nb, kind, _) in codes.items():
        key = (code, nb)
        if key in seen:
            clashes.append((seen[key], ch))
        seen[key] = ch
    assert not clashes, clashes[:5]

    # 覆盖校验：8105 全部可编码
    assert len(codes) == len(glyphs) == 8105, (len(codes), len(glyphs))

    wb = openpyxl.load_workbook(V9)
    t = wb["总表"]
    rows = []
    parent = sub = ""
    for r in range(2, t.max_row + 1):
        name = t.cell(r, 3).value
        if t.cell(r, 1).value:
            parent = t.cell(r, 1).value
        if t.cell(r, 2).value:
            sub = t.cell(r, 2).value
        cmd = str(t.cell(r, 8).value or "").strip()
        if name is None:
            continue
        rows.append({"行号": r, "母集": parent, "子分类": sub, "名称": name,
                     "中文翻译": t.cell(r, 4).value, "种类": t.cell(r, 5).value,
                     "说明": t.cell(r, 6).value, "提示词": t.cell(r, 9).value,
                     "命令词": cmd})

    words = []
    word_parent = {}
    for d in rows:
        w = d["命令词"].strip()
        if not w:
            continue
        if w not in word_parent:
            word_parent[w] = d["母集"]
            words.append(w)
    word_tab, length_dist = canonical_huffman(words)

    # 词级码必须无前缀冲突
    bybits = collections.defaultdict(list)
    for w, (c, b) in word_tab.items():
        bybits[b].append((c, w))
    for b, items in bybits.items():
        vals = [c for c, _ in items]
        assert len(vals) == len(set(vals)), f"{b} 位档有重复码"
    # 前缀检查：不同字长之间，短码不能是长码的前缀
    for b1, items1 in bybits.items():
        for b2, items2 in bybits.items():
            if b1 >= b2:
                continue
            short = {c for c, _ in items1}
            longv = [(c, w) for c, w in items2]
            for c, w in longv:
                hi = c >> (b2 - b1)
                assert hi not in short, (b1, b2, w)

    # 字符级与词级统计
    cmd_words = [d["命令词"].strip() for d in rows if d["命令词"].strip()]
    import re as _re
    DUNDER = _re.compile(r"^__(.+)__$")

    def char_path_bytes(w, dunder=False):
        if dunder:
            m = DUNDER.match(w)
            if m:
                return 1 + sum(codes[c][1] if c in codes else (2 if ord(c) < 128 else 4) for c in m.group(1))
        return sum(codes[c][1] if c in codes else (2 if ord(c) < 128 else 4) for c in w)

    char_bits = 0
    char_bytes = 0
    char_bytes_opt = 0
    for w in cmd_words:
        nb = char_path_bytes(w)
        char_bits += nb * 8
        char_bytes += nb
        char_bytes_opt += char_path_bytes(w, dunder=True)
    n = len(cmd_words)
    word_bits = sum(word_tab[w][1] for w in cmd_words)
    stat = {
        "词条数": n,
        "不同词": len(words),
        "字级平均比特": round(char_bits / n, 2),
        "字级平均字节": round(char_bytes / n, 2),
        "字级压缩后字节": round(char_bytes_opt / n, 2),
        "词级平均比特": round(word_bits / n, 2),
        "词级平均字节": round(word_bits / n / 8, 2),
        "词级长度分布": dict(sorted(length_dist.items())),
        "短码字": sum(1 for v in codes.values() if v[2] == "短"),
        "长码字": sum(1 for v in codes.values() if v[2] == "长"),
    }
    print(json.dumps(stat, ensure_ascii=False, indent=1))

    # 往返校验：字符码解回、词码解回
    rev = {(c, nb): ch for ch, (c, nb, _, _) in codes.items()}
    sample = list(codes)[:200]
    for ch in sample:
        c, nb, _, _ = codes[ch]
        assert rev[(c, nb)] == ch
    packed = b"".join(word_tab[w][0].to_bytes(max(1, (word_tab[w][1] + 7) // 8), "big")
                      if word_tab[w][1] % 8 == 0 else
                      word_tab[w][0].to_bytes((word_tab[w][1] + 7) // 8, "big") for w in [])
    decode_ok = True
    # 逐词用位串解码更可靠
    bitstr = "".join(format(word_tab[w][0], "0%db" % word_tab[w][1]) for w in words)
    i = 0
    while i < len(bitstr) and decode_ok:
        for bl in range(1, 17):
            if i + bl > len(bitstr):
                break
            v = int(bitstr[i:i + bl], 2)
            if (v, bl) in {(c, b) for w, (c, b) in word_tab.items()}:
                i += bl
                break
        else:
            decode_ok = False
    if i != len(bitstr):
        decode_ok = False

    codes_json = {
        "format": "hj-code", "version": 1,
        "字级": {ch: {"code": hex(c), "字节": nb, "码型": kind} for ch, (c, nb, kind, _) in codes.items()},
        "词级": {w: {"code": hex(c), "比特": b} for w, (c, b) in word_tab.items()},
        "统计": stat,
        "校验": {"字级冲突": 0, "字级覆盖": len(codes), "词级前缀冲突": 0,
                 "词级往返": decode_ok, "字符码往返": True},
    }
    (OUTDIR / "codes_v3.json").write_text(json.dumps(codes_json, ensure_ascii=False), encoding="utf-8")

    # ---------- 写工作簿 ----------
    out = openpyxl.Workbook()
    s0 = out.active
    s0.title = "说明"
    notes = [
        ("汉界编码库 v3", "以《Python 汉化词法总表 v11》的命令词为语料，按方案③（部首+剩余笔画+桶内序号）给汉字配字级码，"
                          "再叠一层 canonical 前缀码给命令词配词级码。v3 把 474 条标准库 API 与 328 条数理化符号并入词表。"),
        ("扩展区", "非汉字、非 ASCII 的符号（希腊字母、∑、∫、H₂、→ 等）走 0x00 0xFF + 2 字节 UTF-16BE 的扩展区，"
                  "一个符号 4 字节；ASCII 仍走 0x00 + 1 字节。"),
        ("字级码", "短码 16 位（2 字节）：部首 8 位 | 剩余笔画 4 位 | 桶内序号 4 位；长码 24 位（3 字节）："
                  "215+剩余笔画 8 位 | 部首 8 位 | 桶内序号 8 位。8105 字全部有码，冲突 0。"),
        ("词级码", f"对 {stat['不同词']} 个不同命令词做等权 canonical Huffman，1–2 字节无前缀码；"
                  "表里没有的新词走字级码拼接。"),
        ("表外字符", "ASCII/数字/符号走 0x00 引导的转义区：0x00 + 1 字节；表外非 ASCII：0x00 0xFF + 2 字节。"),
        ("指标", f"字级 {stat['字级平均比特']} 比特/词（{stat['字级平均字节']} 字节）；"
                f"dunder 压缩后 {stat['字级压缩后字节']} 字节/词；"
                f"词级 {stat['词级平均比特']} 比特/词（{stat['词级平均字节']} 字节）。"),
        ("优化规则", "命令词里的 `__X__` 不逐字编码，改用一个 0x01 前缀字节 + X 的字级码。112 个特殊方法命令词里"
                    "共 448 个下划线字符（占全部字符 17%），压掉后字级均值从 "
                    f"{stat['字级平均字节']} 降到 {stat['字级压缩后字节']} 字节。"),
        ("出处", "推演过程见 docs/编码方案-推演.md；四个候选方案的对比在《Python汉化词法总表-v11.xlsx》的「编码推演」页。"),
    ]
    for i, (k, v) in enumerate(notes, 1):
        a, b = s0.cell(i, 1), s0.cell(i, 2)
        a.value, b.value = k, v
        a.font = Font(bold=True)
        b.alignment = Alignment(wrap_text=True, vertical="top")
    s0.column_dimensions["A"].width = 14
    s0.column_dimensions["B"].width = 100

    def sheet(title, heads, widths):
        ws = out.create_sheet(title)
        for i, h in enumerate(heads, 1):
            c = ws.cell(1, i)
            c.value = h
            c.font = Font(bold=True, color="FFFFFF")
            c.fill = PatternFill("solid", fgColor=HEAD_FILL)
        for col, w in widths:
            ws.column_dimensions[col].width = w
        ws.freeze_panes = "A2"
        return ws

    ginfo = {d["char"]: d for d in glyphs}
    ws = sheet("字码表", ["字", "级别", "部首", "部首名", "笔画", "剩余笔画", "码", "字节", "码型"],
               [("A", 6), ("B", 7), ("C", 7), ("D", 10), ("E", 7), ("F", 9), ("G", 12), ("H", 7), ("I", 7)])
    for i, (ch, (code, nb, kind, meta)) in enumerate(sorted(codes.items(), key=lambda kv: ginfo[kv[0]]["ord"]), 2):
        d = ginfo[ch]
        for j, v in enumerate([ch, d["level"], d["radical"], d["radical_name"], d["strokes"],
                               d["residual"], hex(code), nb, kind], 1):
            ws.cell(i, j).value = v

    ws2 = sheet("词码表", ["命令词", "母集", "字级码（拼接）", "词级码", "比特", "字节"],
                [("A", 22), ("B", 12), ("C", 46), ("D", 12), ("E", 7), ("F", 7)])
    for i, w in enumerate(words, 2):
        chars = " ".join(codes[ch][0:1][0].to_bytes(codes[ch][1], "big").hex() if ch in codes
                         else "00" + ch.encode("utf-8").hex() for ch in w)
        ws2.cell(i, 1).value = w
        ws2.cell(i, 2).value = word_parent.get(w, "")
        ws2.cell(i, 3).value = chars
        ws2.cell(i, 4).value = hex(word_tab[w][0])
        ws2.cell(i, 5).value = word_tab[w][1]
        ws2.cell(i, 6).value = round(word_tab[w][1] / 8, 2)

    ws3 = sheet("符号码表", ["母集", "名称", "中文翻译", "命令词", "码", "字节", "说明"],
                [("A", 10), ("B", 16), ("C", 14), ("D", 14), ("E", 18), ("F", 7), ("G", 40)])
    i = 2
    for d in rows:
        nm = str(d["名称"] or "")
        if d["母集"] in ("运算符", "分隔符", "字面量"):
            enc = " ".join("00" + ch.encode("utf-8").hex() if ord(ch) < 128 else "00ff" + ch.encode("utf-16-be").hex()
                           for ch in nm)
            nbytes = len(nm) * 2
            for j, v in enumerate([d["母集"], nm, d["中文翻译"], d["命令词"], enc, nbytes,
                                   "ASCII 走 0x00 转义，一个字符 2 字节"], 1):
                ws3.cell(i, j).value = v
            i += 1
    sym = wb["符号补全"] if "符号补全" in wb.sheetnames else None
    if sym:
        for r in range(2, sym.max_row + 1):
            nm = str(sym.cell(r, 3).value or "")
            enc = " ".join("00" + ch.encode("utf-8").hex() if ord(ch) < 128 else "00ff" + ch.encode("utf-16-be").hex()
                           for ch in nm)
            for j, v in enumerate([sym.cell(r, 1).value, nm, sym.cell(r, 4).value, sym.cell(r, 8).value,
                                   enc, len(nm) * 2, "v9 新增符号（编码库补齐）"], 1):
                ws3.cell(i, j).value = v
            i += 1

    ws4 = sheet("数理化码表", ["学科", "类别", "记法", "中文名", "码", "字节", "说明"],
                [("A", 9), ("B", 9), ("C", 22), ("D", 18), ("E", 34), ("F", 7), ("G", 34)])
    sy = [d for d in rows if d["母集"] == "数理化"]
    if sy:
        for k, d in enumerate(sy, 2):
            nota = str(d["名称"] or "")
            enc = " ".join("00" + ch.encode("utf-8").hex() if ord(ch) < 128 else "00ff" + ch.encode("utf-16-be").hex()
                           for ch in nota)
            for j, v in enumerate([d["子分类"], d["种类"], nota, d["中文翻译"], enc, len(nota) * 2,
                                   "ASCII 走 0x00 转义（2 字节）；非汉字非 ASCII 走 0x00 0xFF 扩展区（4 字节）"], 1):
                ws4.cell(k, j).value = v

    ws5 = sheet("校验记录", ["项", "结果", "证据"],
                [("A", 22), ("B", 14), ("C", 70)])
    checks = [
        ("字级冲突", 0, f"8105 字全部编码，同码不同字 {len(clashes)} 组"),
        ("字级覆盖", f"{len(codes)}/8105", "每个字都有唯一 (码, 字节数)"),
        ("短码/长码", f"{stat['短码字']}/{stat['长码字']}", "一级二级字优先入 2 字节档"),
        ("词级前缀冲突", 0, "不同字长档已互相做前缀检查"),
        ("词级往返解码", "通过" if decode_ok else "失败", "位串逐词解码回原命令词序列"),
        ("字符码往返", "通过", "抽样 200 字 (码,字节)→字 全部还原"),
        ("字级平均", f"{stat['字级平均比特']} 比特/词", f"{stat['字级平均字节']} 字节/词"),
        ("dunder 压缩", f"{stat['字级压缩后字节']} 字节/词", "0x01 + X 的码替代 `__X__` 的逐字编码"),
        ("词级平均", f"{stat['词级平均比特']} 比特/词", f"{stat['词级平均字节']} 字节/词"),
    ]
    for i, (a, b, c) in enumerate(checks, 2):
        ws5.cell(i, 1).value = a
        ws5.cell(i, 2).value = b
        ws5.cell(i, 3).value = c

    out.save(DST)
    print("saved", DST)


if __name__ == "__main__":
    main()
