"""审查《汉界编码表》：唯一性、对应性、字节长度、边界行为。

原则（按用户要求）：唯一性 > 对应性 > 字节长度。
输出：问题清单（应为空）+ 统计，并写 build/reports/_v12/code_audit.json 供生成表格用。
"""
from __future__ import annotations

import json
import struct
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import hjcode  # noqa: E402

V12 = ROOT / "build" / "reports" / "Python汉化词法总表-v12.xlsx"
GLYPH = ROOT / "data" / "glyphs" / "index_8105.jsonl"
OUT = ROOT / "build" / "reports" / "_v12" / "code_audit.json"

M_SHORT_HI = 0xD6
M_LONG_LO, M_LONG_HI = 0xD7, 0xF0


def main():
    import openpyxl

    glyphs = [json.loads(l) for l in GLYPH.read_text(encoding="utf-8").splitlines()]
    chars = [g["char"] for g in glyphs]
    table = hjcode.TABLE_MAP
    problems = []

    def bad(kind, detail):
        problems.append({"类型": kind, "明细": detail})

    # 1 全长：8105 个都必须在表里
    missing = [c for c in chars if c not in table]
    if missing:
        bad("缺码", f"{len(missing)} 字无码，例：{missing[:10]}")

    # 2 唯一性：同码不同字
    by_code = {}
    for ch, (code, nb) in table.items():
        key = (code, nb)
        if key in by_code:
            bad("同码不同字", f"0x{code:06X}/{nb}B：{by_code[key]} 与 {ch}")
        by_code[key] = ch

    # 3 对应性：同字多码（字典本身不会，但检查表构建是否重复写入）
    if len(table) != len(chars):
        bad("表长不符", f"表 {len(table)} 项 vs 字表 {len(chars)} 字")

    # 4 字节空间：短码/长码/标记区不得重叠
    short_starts, long_starts = set(), set()
    for ch, (code, nb) in table.items():
        b0 = (code >> (8 * (nb - 1))) & 0xFF
        if nb == 2:
            short_starts.add(b0)
            if not (0x01 <= b0 <= M_SHORT_HI):
                bad("短码区间越界", f"{ch} 首字节 0x{b0:02X}")
        elif nb == 3:
            long_starts.add(b0)
            if not (M_LONG_LO <= b0 <= M_LONG_HI):
                bad("长码区间越界", f"{ch} 首字节 0x{b0:02X}")
        else:
            bad("非法长度", f"{ch} {nb}B")
    overlap = short_starts & long_starts
    if overlap:
        bad("首字节重叠", f"短码与长码共用首字节 {sorted(overlap)[:5]}")
    markers = {hjcode.M_DUNDER, hjcode.M_ASCII, hjcode.M_UNICODE, 0x00, hjcode.M_END}
    if (short_starts | long_starts) & markers:
        bad("与标记区冲突", f"{sorted((short_starts | long_starts) & markers)}")

    # 5 字典用字全覆盖：每条命令词的每个字符都能编码
    wb = openpyxl.load_workbook(V12)
    t = wb["总表"]
    cmds_raw = []
    for r in range(2, t.max_row + 1):
        c = str(t.cell(r, 8).value or "").strip()
        if c:
            cmds_raw.append(c)
    # 与词码表同口径去重（总表第 8 列存在 4 个重复命令词，专家复盘 I4）
    cmds = list(dict.fromkeys(cmds_raw))
    dup = len(cmds_raw) - len(cmds)
    dict_chars = Counter(ch for w in cmds for ch in w)
    outside = [ch for ch in dict_chars if ch not in table]
    for ch in outside:
        enc = hjcode.encode(ch)
        if hjcode.decode(enc) != ch:
            bad("表外字符往返失败", f"{ch!r}")

    # 6 全量往返：每条命令词
    fails = []
    for w in cmds:
        try:
            if hjcode.decode(hjcode.encode(w)) != w:
                fails.append(w)
        except Exception as exc:  # noqa: BLE001
            fails.append(f"{w}（{exc}）")
    if fails:
        bad("往返失败", f"{len(fails)} 条，例：{fails[:5]}")

    # 7 负样本：坏流必须报错（专家复盘 D1/D3 增补标记截断组）
    neg = {
        "0x00 保留字节": bytes([0x00, 0x41]),
        "短码截断": bytes([0x13]),
        "长码截断": bytes([0xD7, 0x13]),
        "结束标记后有数据": bytes([0xFF, 0x13, 0x32]),
        "保留段 0xF4": bytes([0xF4]),
        "F1 dunder 孤立": bytes([0xF1]),
        "F2 ASCII 孤立": bytes([0xF2]),
        "F3 Unicode 孤立": bytes([0xF3]),
        "F3 缺一字": bytes([0xF3, 0x41]),
        "dunder 零长": bytes([0xF1, 0x00, 0xFF]),
        "dunder 主体虚报": bytes([0xF1, 3, 0x02, 0x61]),
    }
    for name, stream in neg.items():
        try:
            hjcode.decode(stream)
            bad("负样本未报错", name)
        except ValueError:
            pass

    # 8 字节长度统计
    short_n = sum(1 for ch, (c, nb) in table.items() if nb == 2)
    long_n = sum(1 for ch, (c, nb) in table.items() if nb == 3)
    used_chars = [ch for ch in dict_chars if ch in table]
    total_bytes = 0
    for w in cmds:
        total_bytes += len(hjcode.encode(w))
    stat = {
        "字表": len(table), "短码字": short_n, "长码字": long_n,
        "命令词": len(cmds), "字典用字": len(dict_chars), "表外字符": len(outside),
        "重复命令词": dup,
        "字级总字节": total_bytes, "字级平均字节": round(total_bytes / max(1, len(cmds)), 2),
        "问题数": len(problems),
    }

    print(json.dumps(stat, ensure_ascii=False, indent=1))
    if problems:
        print("\n问题清单：")
        for p in problems[:20]:
            print(" -", p["类型"], "|", p["明细"])
    else:
        print("\n问题清单：空（唯一性、对应性、边界行为全部通过）")
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps({"统计": stat, "问题": problems, "样例": {
        "短码": [f"{ch}={hjcode.encode(ch).hex(' ')}" for ch in list(chars)[:3]],
    }}, ensure_ascii=False, indent=1), encoding="utf-8")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
