"""校验「汉界码表 v2 提案」工作簿（含手工修改版）的一致性。

    python tools/check_lexicon_v2.py [工作簿.xlsx] [--verbose]

只读，不修改文件。结果按规则汇总，默认每个规则只列前几条。

  E 级（表不可用）：空 token、重复 token、基线外 token、缺基线 token、
                   空词/空码、槽位内重复、覆盖矩阵现状为空
  W 级（表能看但会误导）：命令词同表内撞车、跨表对同一 token 给词不一致、
                   旧格式残留、说明页换行丢失、与 ISA 同形标记不符

退出码：有 E 时 1，否则 0。
"""

from __future__ import annotations

import json
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path

from openpyxl import load_workbook

ROOT = Path(__file__).resolve().parent.parent
TOKENS = ROOT / "build/reports/tokens_py_c.json"
ISA = ROOT / "spec/isa.md"
DEFAULT_BOOK = ROOT / "build/reports/汉界码表v2提案.xlsx"

PY_SHEET = "Python 词法"
C_SHEET = "C 词法"
MATRIX = "覆盖矩阵"
V2 = "汉界码表 v2"
NOTE = "说明"

SCOPE_PSEUDO = {"Local", "Enclosing", "Built-in", "Builtin"}

# 旧格式：真词 + " / 决定"，例如 "返 / 已有"
LEGACY_RE = re.compile(r"^[^/（]{1,8}\s/\s*(已有|保留|新增|移除|删除|改名|不适用)")
LEGACY_EMPTY_RE = re.compile(r"^（无）\s*/\s*")

ACTIVE_FORMS = {"定义", "若", "否", "当", "断", "续", "返", "印", "主",
                "加", "减", "乘", "除", "余", "负", "大", "小", "大等", "小等", "等", "不等"}


class Report:
    def __init__(self) -> None:
        self.items: list[tuple[str, str, str]] = []  # (级别, 规则, 消息)

    def e(self, rule: str, msg: str) -> None:
        self.items.append(("E", rule, msg))

    def w(self, rule: str, msg: str) -> None:
        self.items.append(("W", rule, msg))

    def dump(self, verbose: bool) -> int:
        errs = [i for i in self.items if i[0] == "E"]
        warns = [i for i in self.items if i[0] == "W"]
        print(f"结论：{len(errs)} 个错误 / {len(warns)} 个警告")
        groups: dict[tuple[str, str], list[str]] = defaultdict(list)
        for level, rule, msg in self.items:
            groups[(level, rule)].append(msg)
        for (level, rule), msgs in sorted(groups.items()):
            print(f"\n[{level}] {rule}（{len(msgs)}）")
            show = msgs if verbose else msgs[:4]
            for msg in show:
                print(f"    - {msg}")
            if len(msgs) > len(show):
                print(f"    … 另有 {len(msgs) - len(show)} 条，加 --verbose 查看")
        return 1 if errs else 0


def rows_of(ws, ncols: int):
    for r in range(2, ws.max_row + 1):
        vals = tuple(ws.cell(r, c).value for c in range(1, ncols + 1))
        if all(v in (None, "") for v in vals):
            continue
        yield (r,) + vals


def load_isa_names() -> set[str]:
    pattern = re.compile(r"^\|\s*(0x[0-9A-Fa-f]{2})\s*\|\s*([^|]+?)\s*\|")
    names = set()
    for line in ISA.read_text(encoding="utf-8").splitlines():
        m = pattern.match(line)
        if m:
            names.add(m.group(2).strip())
    return names


def baseline() -> tuple[list[str], list[str]]:
    data = json.loads(TOKENS.read_text(encoding="utf-8"))
    py = [k["token"] for k in data["python"]["keywords"]]
    py += data["python"]["soft_keywords"]
    py += [o["token"] for o in data["python"]["operators"]]
    c = [k["token"] for k in data["c"]["keywords"]]
    c += data["c"]["punctuators"] + data["c"]["digraphs"]
    return py, c


def check_tokens(ws, label: str, expect: list[str], rep: Report, layout: str = "legacy"):
    """layout='triad' 读 7 列（命令/提示/限定/决定），'legacy' 读 4 列（词 / 决定）。"""
    table: dict[str, str] = {}
    nouns: dict[str, str] = {}
    seen: Counter[str] = Counter()
    ncols = 7 if layout == "triad" else 6
    for row in rows_of(ws, ncols):
        lineno, token = row[0], row[2]
        if layout == "triad":
            sense, cmd, hint, noun, dec = row[3], row[4], row[5], row[6], row[7]
        else:
            sense, cmd, dec = row[3], row[4], row[5]
            hint = noun = None

        token = "" if token is None else str(token).strip()
        if not token:
            rep.e("空 token", f"{label} 第 {lineno} 行：token 单元格被清空，说明还是「{str(sense or '')[:16]}」")
            continue
        seen[token] += 1
        if token in SCOPE_PSEUDO:
            rep.e("非关键字", f"{label} 第 {lineno} 行：{token} 是 LEGB 作用域概念，不是 Python 关键字")
        elif token not in expect:
            rep.e("基线外 token", f"{label} 第 {lineno} 行：{token!r} 不在基线词表里")

        cmd = "" if cmd is None else str(cmd).strip()
        dec = "" if dec is None else str(dec).strip()
        table[token] = cmd

        if layout == "triad":
            noun = "" if noun is None else str(noun).strip()
            nouns[token] = noun
            if not noun or noun == "（未定）":
                rep.e("限定词未填", f"{label} 第 {lineno} 行：{token!r} 没有一等对象名")
            if not cmd and dec not in ("不采纳", "不适用"):
                rep.w("命令词为空", f"{label} 第 {lineno} 行：{token!r}（决定：{dec or '空'}）")
        else:
            if not cmd:
                rep.w("命令词为空", f"{label} 第 {lineno} 行：{token!r}")
            elif LEGACY_RE.match(cmd) and cmd.split("/")[0].strip() in ACTIVE_FORMS:
                rep.w("旧格式残留", f"{label} 第 {lineno} 行：{token} → {cmd!r}")

    dup = [t for t, n in seen.items() if n > 1]
    for t in dup:
        rep.e("重复 token", f"{label}：{t!r} 出现 {seen[t]} 次")
    for t in expect:
        if t not in table:
            rep.e("缺基线 token", f"{label}：{t!r} 整行不见了")

    if layout == "triad":
        cmds = {v for v in table.values() if v}
        for token, noun in nouns.items():
            if noun and noun in cmds:
                rep.e(
                    "命令词与限定词撞名",
                    f"{label}：{token!r} 的限定词 {noun!r} 同时是某个命令词——"
                    f"命令词占保留字，限定词占标识符，两者不能同形",
                )
    return table


def check_v2(ws, isa_names: set[str], rep: Report) -> None:
    slots: dict[str, set[str]] = defaultdict(set)
    for row in rows_of(ws, 10):
        lineno, form, slot, code, status, change = row[0], row[1], row[2], row[3], row[4], row[5]
        form = "" if form is None else str(form).strip()
        if not form:
            rep.e("空词", f"{V2} 第 {lineno} 行：词为空")
            continue
        if not code:
            rep.e("空码", f"{V2} 第 {lineno} 行：{form!r} 的码被清空（状态 {status}，变更 {change}）")
        key = str(slot)
        if form in slots[key]:
            rep.e("槽位内重复", f"{V2} 第 {lineno} 行：{slot} 里 {form!r} 重复")
        slots[key].add(form)
        want = "是" if form in isa_names else "否"
        got = row[8]
        if got in ("是", "否") and got != want:
            rep.w("ISA 同形标记", f"{V2} 第 {lineno} 行：{form!r} 标 {got}，应为 {want}")


def check_matrix(ws, py_table: dict[str, str], rep: Report) -> None:
    for row in rows_of(ws, 7):
        lineno, concept, py, hj = row[0], row[1], row[2], row[4]
        hj = "" if hj is None else str(hj).strip()
        if not hj:
            rep.e("矩阵现状为空", f"{MATRIX} 第 {lineno} 行：{concept}")
            continue
        if not py or "（无）" in str(py):
            continue
        for part in re.split(r"[、/]", str(py)):
            part = part.strip()
            cmd = py_table.get(part, "")
            head = cmd.split("/")[0].strip()
            if not head or head.startswith("（无）"):
                continue
            if head != hj and "/" not in hj:
                rep.w("两表词不一致",
                       f"{MATRIX} 第 {lineno} 行「{concept}」= {hj!r}，"
                       f"但 {PY_SHEET} 的 {part!r} = {head!r}")


DECISION_WORDS = {"不采纳", "已有", "保留", "新增", "移除", "删除", "改名", "不适用"}


def check_clash(py_table, c_table, rep: Report) -> None:
    for label, table in ((PY_SHEET, py_table), (C_SHEET, c_table)):
        owner: dict[str, list[str]] = defaultdict(list)
        for token, cmd in table.items():
            if " / " in cmd:  # 旧格式行（词 / 决定），不是纯命令词，跳过
                continue
            for word in re.split(r"[、/]", cmd):
                word = word.strip()
                if not word or word.startswith("（无）") or word in DECISION_WORDS:
                    continue
                if not re.fullmatch(r"[\u4e00-\u9fff]{1,4}", word):
                    continue
                owner[word].append(token)
        for word, toks in owner.items():
            if len(set(toks)) > 1:
                rep.w("同表命令词撞车", f"{label}：{word!r} 同时给了 {sorted(set(toks))}")


def check_note(ws, original, rep: Report) -> None:
    if original is None:
        return
    for r in range(1, min(ws.max_row, original.max_row) + 1):
        new, old = ws.cell(r, 2).value, original.cell(r, 2).value
        if isinstance(old, str) and isinstance(new, str) and "\n" in old and "\n" not in new:
            rep.w("说明换行丢失", f"{NOTE} B{r}：原来的 {old.count(chr(10)) + 1} 行被压成一段")


def check_formulas(wb, rep: Report) -> None:
    """openpyxl 把以 = 开头的字符串写成公式；Excel 一保存就会把它们清空。"""
    for ws in wb.worksheets:
        for row in ws.iter_rows():
            for cell in row:
                if cell.data_type == "f" and isinstance(cell.value, str):
                    rep.e(
                        "误标为公式",
                        f"{ws.title}!{cell.coordinate}：{cell.value!r} 是文本，却被存成公式，"
                        f"Excel 保存时会清空",
                    )


def layout_of(ws) -> str:
    return "triad" if ws.cell(1, 7).value else "legacy"


def main(argv: list[str]) -> int:
    args = [a for a in argv[1:] if not a.startswith("--")]
    verbose = "--verbose" in argv
    path = Path(args[0]) if args else DEFAULT_BOOK
    if not path.exists():
        print(f"文件不存在：{path}")
        return 2

    py_expect, c_expect = baseline()
    wb = load_workbook(path)
    original = None
    if path.name.endswith("-修改.xlsx"):
        cand = path.with_name(path.name.replace("-修改", ""))
        if cand.exists():
            original = load_workbook(cand)

    rep = Report()
    check_formulas(wb, rep)
    py_ws, c_ws = wb[PY_SHEET], wb[C_SHEET]
    py_table = check_tokens(py_ws, PY_SHEET, py_expect, rep, layout_of(py_ws))
    c_table = check_tokens(c_ws, C_SHEET, c_expect, rep, layout_of(c_ws))
    check_v2(wb[V2], load_isa_names(), rep)
    check_matrix(wb[MATRIX], py_table, rep)
    check_clash(py_table, c_table, rep)
    if original is not None:
        check_note(wb[NOTE], original[NOTE], rep)

    print(f"校验：{path.name}（Python 基线 {len(py_expect)}，C 基线 {len(c_expect)}）")
    return rep.dump(verbose)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
