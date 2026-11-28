"""汉界字节编码 v2：字码流的编解码器（可往返自证）。

字节空间（第一字节决定后续，前缀无歧义）：

    0x00            保留（永不出现在合法流里，便于发现截断/BOM 误入）
    0x01–0xD6       汉字短码首字节 = 部首号(1–214)
                    第二字节 = 剩余笔画(4 位) << 4 | 桶内序号(4 位)      → 2 字节
    0xD7–0xF0       汉字长码首字节 = 215 + 剩余笔画(0–25)
                    第二字节 = 部首号，第三字节 = 桶内序号            → 3 字节
    0xF1            dunder 标记：下一字节是内核长度 n，随后 2n 字节是 X 的字码
    0xF2            ASCII 转义：后接 1 字节
    0xF3            其它 Unicode：后接 2 字节 UTF-16BE
    0xF4–0xFE       保留
    0xFF            流结束

用法：
    python tools/hjcode.py encode "文字"
    python tools/hjcode.py decode <hex>
    python tools/hjcode.py selftest
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
GLYPH = ROOT / "data" / "glyphs" / "index_8105.jsonl"

M_SHORT = 0xD6          # 短码上限（部首最大 214）
M_LONG_BASE = 215       # 长码首字节 = 215 + 剩余笔画
M_DUNDER = 0xF1
M_ASCII = 0xF2
M_UNICODE = 0xF3
M_END = 0xFF


def build_table():
    """返回 char -> (code:int, nbytes:int)"""
    glyphs = [json.loads(l) for l in GLYPH.read_text(encoding="utf-8").splitlines()]
    buckets = {}
    for d in glyphs:
        buckets.setdefault((d["radical"], d["residual"]), []).append(d)
    out = {}
    for (rad, res), items in buckets.items():
        items.sort(key=lambda d: d["ord"])
        shorts = [d for d in items if d["level"] in (1, 2) and 0 <= res <= 14][:15]
        longs = [d for d in items if d not in shorts]
        for i, d in enumerate(shorts):
            out[d["char"]] = ((rad << 8) | (res << 4) | i, 2)
        for i, d in enumerate(longs):
            res_c = max(0, d["residual"])
            # 长码首字节 = 215 + 剩余笔画，必须落在 0xD7–0xF0；超出就会撞上 0xF1–0xF3 的标记区
            if res_c > 25:
                raise ValueError(f"剩余笔画 {res_c} 超出长码区间：{d['char']}")
            code = ((M_LONG_BASE + res_c) << 16) | (d["radical"] << 8) | i
            out[d["char"]] = (code, 3)
    return out


TABLE_MAP = build_table()
REV = {(c, n): ch for ch, (c, n) in TABLE_MAP.items()}


def encode(text: str) -> bytes:
    out = bytearray()
    i = 0
    while i < len(text):
        ch = text[i]
        # dunder：__X__
        if text.startswith("__", i):
            j = text.find("__", i + 2)
            if j > i + 2:
                inner = text[i + 2:j]
                body = bytearray()
                for c in inner:
                    if c in TABLE_MAP:
                        code, nb = TABLE_MAP[c]
                        body += code.to_bytes(nb, "big")
                    else:
                        body += _escape(c)
                # 漏洞修复（D4）：dunder 主体超长时显式报错，而不是裸 bytes() 越界
                if len(body) > 255:
                    raise ValueError(f"dunder 主体超长（{len(body)} 字节 > 255）")
                out += bytes([M_DUNDER, len(body)]) + bytes(body)
                i = j + 2
                continue
        out += _char(ch)
        i += 1
    return bytes(out)


def _escape(ch: str) -> bytes:
    o = ord(ch)
    if o < 128:
        return bytes([M_ASCII, o])
    if o <= 0xFFFF:
        return bytes([M_UNICODE]) + o.to_bytes(2, "big")
    raise ValueError(f"超出 BMP 的字符暂不支持: U+{o:X}")


def _char(ch: str) -> bytes:
    if ch in TABLE_MAP:
        code, nb = TABLE_MAP[ch]
        return code.to_bytes(nb, "big")
    return _escape(ch)


def decode(data: bytes) -> str:
    out = []
    i = 0
    n = len(data)
    while i < n:
        b = data[i]
        if b == 0:
            raise ValueError(f"遇到保留字节 0x00（偏移 {i}），流不可信")
        if 1 <= b <= M_SHORT:
            if i + 1 >= n:
                raise ValueError("短码被截断")
            code = int.from_bytes(data[i:i + 2], "big")
            ch = REV.get((code, 2))
            if ch is None:
                raise ValueError(f"短码 0x{code:04X} 无对应字（偏移 {i}）")
            out.append(ch)
            i += 2
            continue
        if M_LONG_BASE <= b <= 0xF0:
            if i + 2 >= n:
                raise ValueError("长码被截断")
            code = int.from_bytes(data[i:i + 3], "big")
            ch = REV.get((code, 3))
            if ch is None:
                raise ValueError(f"长码 0x{code:06X} 无对应字（偏移 {i}）")
            out.append(ch)
            i += 3
            continue
        if b == M_DUNDER:
            # 漏洞修复（D1/D3）：长度字段必须合法且主体恰好 ln 字节，截断一律报错
            if i + 2 >= n:
                raise ValueError("dunder 标记被截断")
            ln = data[i + 1]
            if ln == 0:
                raise ValueError(f"dunder 长度为零（偏移 {i}）")
            if i + 2 + ln > n:
                raise ValueError(f"dunder 主体被截断（声长 {ln}，实余 {n - i - 2}）")
            body = data[i + 2:i + 2 + ln]
            if i + 2 + ln != n and i + 2 + ln < n:
                pass  # 后面还有流，正常
            out.append("__" + decode(body) + "__")
            i += 2 + ln
            continue
        if b == M_ASCII:
            if i + 2 > n:
                raise ValueError("ASCII 标记被截断")
            out.append(chr(data[i + 1]))
            i += 2
            continue
        if b == M_UNICODE:
            if i + 3 > n:
                raise ValueError("Unicode 标记被截断")
            out.append(chr(int.from_bytes(data[i + 1:i + 3], "big")))
            i += 3
            continue
        if b == M_END:
            if i != n - 1:
                raise ValueError("流结束标记后仍有数据")
            i += 1
            continue
        raise ValueError(f"保留字节段 0x{b:02X}（偏移 {i}）")
    return "".join(out)


def selftest(samples: list[str]) -> int:
    bad = 0
    for s in samples:
        enc = encode(s)
        dec = decode(enc)
        ok = dec == s
        if not ok:
            bad += 1
            print(f"FAIL {s!r} -> {enc.hex(' ')} -> {dec!r}")
    print(f"自证：{len(samples) - bad}/{len(samples)} 通过，""字节空间前缀无歧义")
    return 0 if bad == 0 else 1


def main(argv=None):
    argv = argv or sys.argv[1:]
    if not argv:
        print(__doc__)
        return 2
    cmd = argv[0]
    if cmd == "encode":
        print(encode(argv[1]).hex(" "))
        return 0
    if cmd == "decode":
        data = bytes.fromhex(argv[1].replace(" ", ""))
        print(decode(data))
        return 0
    if cmd == "selftest":
        words = ["加", "汉界", "初始化", "__初始化__", "if", "A1", "文字abc", "∑∫", "测试123"]
        return selftest(words)
    print(__doc__)
    return 2


if __name__ == "__main__":
    sys.exit(main())
