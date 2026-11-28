"""词典层：字形 → 代码 的唯一化裁决，以及可生长的释义补丁。

设计条款见 spec/lexicon.md。本模块只做三件事：

1. 加载 base 词典（一行一个词条）与补丁文件（增 / 覆盖 / 退役）；
2. 校验指纹与冲突，保证"补丁打在正确的 base 版本上"；
3. 按槽位裁决唯一义项——求交结果必须恰好 1 个，否则抛错，绝不静默择一。
"""

from __future__ import annotations

import hashlib
import json
import os
from dataclasses import dataclass, field, replace
from pathlib import Path

from .errors import HJAmbiguous, HJLexiconError, HJNoSense

BASE_FORMAT = "hjlex"
BASE_VERSION = 1
PATCH_EXT = ".hjlexp"

# 四类码空间：I 指令码（冻结）/ N 名词码 / Q 限定码 / S 结构码
CLASSES = {"I": "指令码", "N": "名词码", "Q": "限定码", "S": "结构码"}
STATUSES = {"active", "reserved", "retired"}

# 允许出现在哪些槽位；槽位是"语境"的具体化，唯一性只在同一槽位内求交
SLOTS = {
    "src.stmt",  # 源语句头：定义/若/当/印…
    "src.op",    # 源运算符位：加/大等/负…
    "src.name",  # 源名字位：主…
    "src.conn",  # 源连接位：的/与/则（P2 启用）
    "asm.op",    # 汇编助记符位
}

IDENTITY_FIELDS = ("id", "form", "cls")
# 行为字段：改了就会让同一 id 的语义发生漂移，只能"新增 + 退役"，不能覆盖
BEHAVIOR_FIELDS = ("code", "slot", "status")
# 覆盖只允许修改释义性字段
OVERRIDABLE = frozenset({"sense", "note"})
# 补丁级状态：只有 verified 参与语义判断
PATCH_STATUSES = {"draft", "verified", "deprecated"}


@dataclass
class Entry:
    id: str
    form: str
    cls: str
    slot: str
    code: str
    sense: str
    status: str = "active"
    note: str = ""
    source: str = "<内存>"

    def where(self) -> str:
        return f"{self.id}（{self.sense}，{self.source}）"


@dataclass
class Lexicon:
    entries: list[Entry] = field(default_factory=list)
    fingerprint: str = ""
    base_path: Path | None = None
    patches: list[Path] = field(default_factory=list)
    skipped: list[tuple[Path, str]] = field(default_factory=list)
    revision: int = 0

    # ------------------------------------------------------------ 查询

    def patch_names(self) -> list[str]:
        return [p.name for p in self.patches]

    def registered(self, form: str) -> list[Entry]:
        """该字形登记过的全部词条（任何状态），用于把"未登记"和"未启用"分开报错。"""
        return [e for e in self.entries if e.form == form]

    def by_id(self, entry_id: str) -> Entry | None:
        for e in self.entries:
            if e.id == entry_id:
                return e
        return None

    def candidates(self, form: str, slot: str) -> list[Entry]:
        return [
            e
            for e in self.entries
            if e.form == form and e.slot == slot and e.status == "active"
        ]

    def resolve(self, form: str, slot: str) -> Entry:
        """在给定槽位里把字形裁决成唯一词条。"""
        found = self.candidates(form, slot)
        if not found:
            known = sorted({e.slot for e in self.entries if e.form == form})
            detail = f"（该字已登记于槽位：{'、'.join(known)}）" if known else ""
            raise HJNoSense(f"「{form}」在槽位 {slot} 没有可用的义项{detail}")
        if len(found) > 1:
            listed = "；".join(e.where() for e in found)
            raise HJAmbiguous(
                f"「{form}」在槽位 {slot} 有 {len(found)} 个候选：{listed}"
            )
        return found[0]

    def table(self, slot: str) -> dict[str, Entry]:
        """把某槽位的全部 active 词条摊成表；同名冲突直接报歧义。"""
        out: dict[str, Entry] = {}
        for e in self.entries:
            if e.slot != slot or e.status != "active":
                continue
            if e.form in out:
                raise HJAmbiguous(
                    f"「{e.form}」在槽位 {slot} 有 2 个候选："
                    f"{out[e.form].where()}；{e.where()}"
                )
            out[e.form] = e
        return out

    def by_class(self, cls: str) -> list[Entry]:
        return [e for e in self.entries if e.cls == cls]


# ---------------------------------------------------------------- 路径


def default_base_path() -> Path:
    env = os.environ.get("HJ_LEXICON_BASE")
    if env:
        return Path(env)
    return Path(__file__).resolve().parents[2] / "data" / "lexicon" / "base.hjlex"


def default_patch_dir() -> Path | None:
    if "HJ_LEXICON_PATCHES" in os.environ:
        raw = os.environ["HJ_LEXICON_PATCHES"]
        return Path(raw) if raw else None
    return Path(__file__).resolve().parents[2] / "data" / "lexicon" / "patches"


# ---------------------------------------------------------------- 解析


def _fingerprint(raw: bytes) -> str:
    return "sha256:" + hashlib.sha256(raw).hexdigest()


def _check_entry(obj: object, where: str) -> Entry:
    if not isinstance(obj, dict):
        raise HJLexiconError(f"{where}：词条必须是 JSON 对象")
    missing = [k for k in ("id", "form", "cls", "slot", "code", "sense") if k not in obj]
    if missing:
        raise HJLexiconError(f"{where}：词条缺少字段 {'、'.join(missing)}")
    cls = obj["cls"]
    if cls not in CLASSES:
        raise HJLexiconError(f"{where}：未知码类 {cls!r}（只有 I/N/Q/S）")
    slot = obj["slot"]
    if slot not in SLOTS:
        raise HJLexiconError(f"{where}：未知槽位 {slot!r}")
    status = obj.get("status", "active")
    if status not in STATUSES:
        raise HJLexiconError(f"{where}：未知状态 {status!r}")
    for key in ("id", "form", "code", "sense"):
        if not isinstance(obj[key], str) or not obj[key]:
            raise HJLexiconError(f"{where}：字段 {key} 必须是非空字符串")
    return Entry(
        id=obj["id"],
        form=obj["form"],
        cls=cls,
        slot=slot,
        code=obj["code"],
        sense=obj["sense"],
        status=status,
        note=str(obj.get("note", "")),
        source=where,
    )


def load_base(path: Path | None = None) -> Lexicon:
    path = Path(path) if path is not None else default_base_path()
    if not path.exists():
        raise HJLexiconError(f"词典不存在: {path}")
    raw = path.read_bytes()
    text = raw.decode("utf-8").lstrip("\ufeff")
    lex = Lexicon(fingerprint=_fingerprint(raw), base_path=path)

    lines = text.splitlines()
    if not lines:
        raise HJLexiconError(f"词典为空: {path}")
    try:
        header = json.loads(lines[0])
    except json.JSONDecodeError as exc:
        raise HJLexiconError(f"{path.name}:1：头部不是合法 JSON（{exc.msg}）") from None
    if header.get("format") != BASE_FORMAT or header.get("version") != BASE_VERSION:
        raise HJLexiconError(
            f"{path.name}:1：头部必须是 {{format: {BASE_FORMAT}, version: {BASE_VERSION}}}"
        )

    seen: set[str] = set()
    for lineno, line in enumerate(lines[1:], 2):
        if not line.strip():
            continue
        try:
            obj = json.loads(line)
        except json.JSONDecodeError as exc:
            raise HJLexiconError(f"{path.name}:{lineno}：{exc.msg}") from None
        entry = _check_entry(obj, f"{path.name}:{lineno}")
        if entry.id in seen:
            raise HJLexiconError(f"{path.name}:{lineno}：词条 id 重复: {entry.id}")
        seen.add(entry.id)
        lex.entries.append(entry)
    return lex


def apply_patch(lex: Lexicon, path: Path) -> None:
    path = Path(path)
    text = path.read_text(encoding="utf-8").lstrip("\ufeff")
    lines = text.splitlines()
    if not lines:
        raise HJLexiconError(f"{path.name}：补丁为空")

    try:
        header = json.loads(lines[0])
    except json.JSONDecodeError as exc:
        raise HJLexiconError(f"{path.name}:1：头部不是合法 JSON（{exc.msg}）") from None
    if header.get("op") != "header":
        raise HJLexiconError(f"{path.name}:1：第一行必须是 header")
    target = header.get("target")
    if target != lex.fingerprint:
        raise HJLexiconError(
            f"{path.name}:1：补丁目标指纹不符\n"
            f"  期望 base 指纹：{target}\n"
            f"  实际 base 指纹：{lex.fingerprint}（补丁打到了别的版本上）"
        )

    status = header.get("status", "verified")
    if status not in PATCH_STATUSES:
        raise HJLexiconError(
            f"{path.name}:1：未知补丁状态 {status!r}（只有 draft / verified / deprecated）"
        )
    if status != "verified":
        lex.skipped.append((path, status))
        return

    for lineno, line in enumerate(lines[1:], 2):
        if not line.strip():
            continue
        where = f"{path.name}:{lineno}"
        try:
            obj = json.loads(line)
        except json.JSONDecodeError as exc:
            raise HJLexiconError(f"{where}：{exc.msg}") from None
        op = obj.get("op")
        if op == "+":
            entry = _check_entry(obj.get("entry"), where)
            if entry.id in {e.id for e in lex.entries}:
                raise HJLexiconError(f"{where}：新增词条 id 已存在: {entry.id}")
            entry.source = where
            lex.entries.append(entry)
        elif op == "~":
            entry_id = obj.get("id")
            if not entry_id:
                raise HJLexiconError(f"{where}：覆盖操作缺少 id")
            why = str(obj.get("why", "")).strip()
            if not why:
                raise HJLexiconError(f"{where}：覆盖 {entry_id} 必须写 why（为什么改）")
            changes = obj.get("set")
            if not isinstance(changes, dict) or not changes:
                raise HJLexiconError(f"{where}：覆盖 {entry_id} 缺少 set")
            bad = [k for k in IDENTITY_FIELDS if k in changes]
            if bad:
                raise HJLexiconError(
                    f"{where}：不允许修改身份字段 {'、'.join(bad)}（改身份等于新增词条）"
                )
            drift = [k for k in BEHAVIOR_FIELDS if k in changes]
            if drift:
                raise HJLexiconError(
                    f"{where}：{'、'.join(drift)} 是行为字段，覆盖会让同一 id 的语义漂移；"
                    f"请用 + 新增词条并 - 退役 {entry_id}"
                )
            unknown = [k for k in changes if k not in OVERRIDABLE]
            if unknown:
                raise HJLexiconError(
                    f"{where}：~ 只能修改 {'、'.join(sorted(OVERRIDABLE))}，"
                    f"不能改 {'、'.join(sorted(unknown))}"
                )
            current = next((e for e in lex.entries if e.id == entry_id), None)
            if current is None:
                raise HJLexiconError(f"{where}：覆盖目标不存在: {entry_id}")
            merged = {**current.__dict__, **changes}
            merged.pop("source", None)
            new = Entry(**merged)
            new.source = f"{where}（覆盖，理由：{why}）"
            lex.entries[lex.entries.index(current)] = new
        elif op == "-":
            entry_id = obj.get("id")
            if not entry_id:
                raise HJLexiconError(f"{where}：退役操作缺少 id")
            why = str(obj.get("why", "")).strip()
            if not why:
                raise HJLexiconError(f"{where}：退役 {entry_id} 必须写 why")
            current = next((e for e in lex.entries if e.id == entry_id), None)
            if current is None:
                raise HJLexiconError(f"{where}：退役目标不存在: {entry_id}")
            current.status = "retired"
            current.source = f"{where}（退役，理由：{why}）"
        else:
            raise HJLexiconError(f"{where}：未知操作 {op!r}（只有 + / ~ / -）")

    lex.patches.append(path)
    lex.revision += 1


def load(base: Path | None = None, patch_dir: Path | None = None) -> Lexicon:
    lex = load_base(base)
    if patch_dir is None:
        patch_dir = default_patch_dir()
    if patch_dir is not None and Path(patch_dir).is_dir():
        for path in sorted(Path(patch_dir).glob(f"*{PATCH_EXT}")):
            apply_patch(lex, path)
    return lex


# ---------------------------------------------------------------- 默认实例


_default: Lexicon | None = None


def default() -> Lexicon:
    global _default
    if _default is None:
        _default = load()
    return _default


def set_default(lex: Lexicon | None) -> None:
    """测试与工具用：替换或清空进程内默认词典。"""
    global _default
    _default = lex
