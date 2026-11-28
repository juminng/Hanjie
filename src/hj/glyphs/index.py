"""8105 字表索引库（P4a）：序号 / UID / 码位 / 笔画 / 部首 / 级别 + 四索引查询。

**数据来源只有一个字表，其余字段一律来自可核对的外部数据，人工不填、不猜**：

| 字段 | 来源 | 说明 |
|---|---|---|
| `ord` | 字表 `n` | 1..8105，逐级递增、不可变 |
| `uid` | 由 `ord` 派生 | `HZ-000661`，零填充 6 位 |
| `code` | 字本身 | `U+8299`，大写十六进制、至少 4 位 |
| `char` | 字表 | 单字符 |
| `level` | 字表分级 | 1/2/3（3500/3000/1605） |
| `strokes` | 字表（官方） | 《通用规范汉字表》自己的笔画口径 |
| `strokes_unihan` | Unihan `kTotalStrokes` | 独立第二信号 |
| `radical` / `residual` | Unihan `kRSUnicode` | 部首号 1..214 + 剩余笔画 |
| `radical_name` | 康熙 214 部首序列 | 部首字（传统形） |
| `wubi` | **无来源** | 恒为 `null`，理由见 `MISSING_FIELDS` |
| `structure` | **无来源** | 恒为 `null`，理由见 `MISSING_FIELDS` |

**必须写清的两件事**（都在 `spec/glyphs.md` §9 有对应说明）：

1. 五笔与结构码在仓库里**没有权威数据源**。Unihan 不含五笔，也不含「左右/上下/独体」这种
   结构分类。让人工或启发式去填，就是把猜测写进索引——所以这两列**留空并标注原因**，
   等有可核对的数据源再接。空字段不等于"没有"，查询时要显式说明。
2. Unihan 的 `kRSUnicode` 剩余笔画是按**简体部首字形**计的（手→扌、門→门、飛→飞），
   因此 `strokes_unihan == 部首笔画 + 剩余笔画` 这个直觉等式在 8105 里对 3589 字不成立。
   本模块**原样收录 Unihan 值，不做"补齐"**；该实测数字见 `INVARIANT_NOTE`。
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from pathlib import Path

from ..errors import HJError

INDEX_FORMAT = "hanjie-glyph-index/1"

# 康熙 214 部首（传统形），顺序即 Unihan kRSUnicode 的部首号 1..214。
KANGXI_RADICALS = (
    "一丨丶丿乙亅二亠人儿入八冂冖冫几凵刀力勹匕匚匸十卜卩厂厶又"
    "口囗土士夂夊夕大女子宀寸小尢尸屮山巛工己巾干幺广廴廾弋弓彐彡彳"
    "心戈戶手支攴文斗斤方无日曰月木欠止歹殳毋比毛氏气水火爪父爻爿片牙牛犬"
    "玄玉瓜瓦甘生用田疋疒癶白皮皿目矛矢石示禸禾穴立"
    "竹米糸缶网羊羽老而耒耳聿肉臣自至臼舌舛舟艮色艸虍虫血行衣襾"
    "見角言谷豆豕豸貝赤走足身車辛辰辵邑酉釆里"
    "金長門阜隶隹雨靑非"
    "面革韋韭音頁風飛食首香"
    "馬骨高髟鬥鬯鬲鬼"
    "魚鳥鹵鹿麥麻"
    "黃黍黑黹"
    "黽鼎鼓鼠"
    "鼻齊"
    "齒"
    "龍"
    "龜"
    "龠"
)

if len(KANGXI_RADICALS) != 214:  # 写死在导入期，抄错立刻炸
    raise HJError(f"康熙部首表应为 214 个，实际 {len(KANGXI_RADICALS)}")

MISSING_FIELDS = {
    "wubi": "仓库内无五笔权威数据源（Unihan 不含五笔）；不填、不猜，待接入可核对来源",
    "structure": "仓库内无汉字结构权威数据源；「左右/上下/独体」类判定不可由 Unihan 推出，故留空",
}

INVARIANT_NOTE = (
    "Unihan kRSUnicode 的剩余笔画按简体部首字形计（手→扌、門→门、飛→飞），"
    "故 strokes_unihan == 部首笔画 + 剩余笔画 在 8105 中对 3589 字不成立；本索引原样收录，不做补齐。"
)


def uid_of(ordinal: int) -> str:
    """序号 → 稳定 UID：661 → HZ-000661。"""
    if not 1 <= ordinal <= 8105:
        raise HJError(f"序号越界: {ordinal}（1..8105）")
    return f"HZ-{ordinal:06d}"


def code_of(char: str) -> str:
    """字 → 码位字符串：芙 → U+8299（大写、至少 4 位）。"""
    if len(char) != 1:
        raise HJError(f"需要一个字符，收到 {char!r}")
    return f"U+{ord(char):04X}"


@dataclass(frozen=True)
class Entry:
    ord: int
    uid: str
    code: str
    char: str
    level: int
    strokes: int
    strokes_unihan: int | None
    radical: int
    radical_name: str | None
    residual: int | None
    wubi: None = None
    structure: None = None

    def as_dict(self) -> dict:
        return {
            "ord": self.ord,
            "uid": self.uid,
            "code": self.code,
            "char": self.char,
            "level": self.level,
            "strokes": self.strokes,
            "strokes_unihan": self.strokes_unihan,
            "radical": self.radical,
            "radical_name": self.radical_name,
            "residual": self.residual,
            "wubi": self.wubi,
            "structure": self.structure,
        }

    @property
    def radical_label(self) -> str:
        """部首的人类可读形式：85 水。"""
        return f"{self.radical} {self.radical_name}" if self.radical_name else str(self.radical)


class GlyphIndex:
    """内存索引：8105 条，四索引 O(1)。"""

    def __init__(self, entries: list[Entry], meta: dict | None = None):
        self.entries = entries
        self.meta = meta or {}
        self._by_char = {e.char: e for e in entries}
        self._by_uid = {e.uid: e for e in entries}
        self._by_code = {e.code: e for e in entries}
        self._by_ord = {e.ord: e for e in entries}
        if len(self._by_char) != len(entries):
            raise HJError("索引里有重复字")
        if len(self._by_uid) != len(entries):
            raise HJError("索引里有重复 UID")

    def __len__(self) -> int:
        return len(self.entries)

    # ------------------------------------------------------------ 四索引

    def by_char(self, char: str) -> Entry | None:
        return self._by_char.get(char)

    def by_uid(self, uid: str) -> Entry | None:
        return self._by_uid.get(uid.strip().upper())

    def by_code(self, code: str) -> Entry | None:
        key = code.strip().upper()
        if not key.startswith("U+"):
            key = "U+" + key
        return self._by_code.get(key)

    def by_ord(self, ordinal: int) -> Entry | None:
        return self._by_ord.get(ordinal)

    def lookup(self, term: str) -> tuple[Entry | None, str]:
        """自动判别查询词属于哪个索引，返回 (条目, 命中的索引名)。"""
        t = term.strip()
        if not t:
            return None, "空查询"
        if t.upper().startswith("HZ-"):
            return self.by_uid(t), "uid"
        if t.upper().startswith("U+"):
            return self.by_code(t), "code"
        if t.isdigit():
            return self.by_ord(int(t)), "ord"
        if len(t) == 1:
            return self.by_char(t), "char"
        return None, "无法判别（用 HZ-xxxxxx / U+xxxx / 序号 / 单字）"

    # ------------------------------------------------------------ 过滤

    def filter(
        self,
        level: int | None = None,
        strokes: int | None = None,
        radical: int | None = None,
        limit: int | None = None,
    ) -> list[Entry]:
        out = []
        for e in self.entries:
            if level is not None and e.level != level:
                continue
            if strokes is not None and e.strokes != strokes:
                continue
            if radical is not None and e.radical != radical:
                continue
            out.append(e)
            if limit is not None and len(out) >= limit:
                break
        return out


def _read_jsonl(path: Path) -> list[Entry]:
    entries = []
    with path.open(encoding="utf-8") as fh:
        for line in fh:
            if not line.strip():
                continue
            d = json.loads(line)
            entries.append(
                Entry(
                    ord=d["ord"],
                    uid=d["uid"],
                    code=d["code"],
                    char=d["char"],
                    level=d["level"],
                    strokes=d["strokes"],
                    strokes_unihan=d["strokes_unihan"],
                    radical=d["radical"],
                    radical_name=d["radical_name"],
                    residual=d["residual"],
                    wubi=d.get("wubi"),
                    structure=d.get("structure"),
                )
            )
    return entries


def default_paths(root: Path | None = None) -> tuple[Path, Path]:
    base = root or Path(__file__).resolve().parents[3]
    return (
        base / "data/glyphs/index_8105.jsonl",
        base / "data/glyphs/index_8105.meta.json",
    )


def load(path: str | Path | None = None, meta_path: str | Path | None = None) -> GlyphIndex:
    idx_path, meta_default = default_paths()
    path = Path(path) if path else idx_path
    if not path.exists():
        raise HJError(f"索引不存在: {path}（运行 python tools/build_index.py）")
    meta_file = Path(meta_path) if meta_path else meta_default
    meta = json.loads(meta_file.read_text(encoding="utf-8")) if meta_file.exists() else {}
    return GlyphIndex(_read_jsonl(path), meta)


def file_sha256(path: str | Path) -> str:
    h = hashlib.sha256()
    with Path(path).open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()
