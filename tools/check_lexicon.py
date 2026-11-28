"""汉界词法表命令行查重（保留并固化这一功能）。

用法：
    python tools/check_lexicon.py                 # 自动找 build/reports 里最新的 v*.xlsx
    python tools/check_lexicon.py 某文件.xlsx
    python tools/check_lexicon.py --json          # 机器可读
    python tools/check_lexicon.py --fail-on 中    # 指定判定阈值（默认：有高即失败）

检查项：
    高  命令词撞名（全表唯一，按「、」拆多词）
    高  重名（同母集下同名）
    高  命令词与限定词同形（v3 硬规则）
    中  译名撞车（同母集下不同词元同译名）
    中  空命令词（整母集都空的不报）
    中  命令词不齐（同母集内有空有满）
    低  中文翻译仍是 ASCII
    低  命令词首尾空白
返回码：0 干净；1 达到失败阈值；2 参数/文件错误。
"""
from __future__ import annotations

import argparse
import collections
import glob
import json
import re
import sys
from pathlib import Path

import openpyxl

ROOT = Path(__file__).resolve().parents[1]
ASC = re.compile(r"^[A-Za-z0-9_\.\-\+\\/*=<>&|^~%@#${}\[\]()'\":,;! ]+$")
SEV_ORDER = {"高": 0, "中": 1, "低": 2}


def load(path: Path):
    wb = openpyxl.load_workbook(path, data_only=True)
    ws = wb["总表"]
    hdr = [ws.cell(1, c).value for c in range(1, ws.max_column + 1)]
    idx = {h: i + 1 for i, h in enumerate(hdr)}
    rows, parent, sub = [], "", ""
    for r in range(2, ws.max_row + 1):
        vals = {h: ws.cell(r, col).value for h, col in idx.items()}
        if vals.get("母集"):
            parent = vals["母集"]
        if vals.get("子分类"):
            sub = vals["子分类"]
        if not vals.get("名称") and not any(v not in (None, "") for v in list(vals.values())[3:]):
            continue
        if not vals.get("名称"):
            continue
        vals["母集"], vals["子分类"], vals["行号"] = parent, sub, r
        rows.append(vals)
    return rows


def split_words(v):
    if not v:
        return []
    return [w.strip() for w in re.split(r"[、，,]", str(v)) if w.strip() and w.strip() != " "]


def check(rows):
    out = []

    def add(sev, kind, r, where, problem, advice=""):
        out.append({"严重度": sev, "类型": kind, "行号": r, "位置": where,
                    "问题": problem, "建议": advice})

    cmd = collections.defaultdict(list)
    lim = collections.defaultdict(list)
    for x in rows:
        for w in split_words(x.get("命令词")):
            cmd[w].append((x["行号"], x["名称"], x["母集"]))
        for w in split_words(x.get("限定词")):
            lim[w].append((x["行号"], x["名称"]))
    for w, items in cmd.items():
        if len({n for _, n, _ in items}) > 1:
            add("高", "命令词撞名", items[0][0], w,
                "同一命令词被 " + str(len(items)) + " 个词元共用：" +
                "、".join(f"{n}（行{i}）" for i, n, _ in items), "保留一个，其余改名")
    for w, items in cmd.items():
        if w in lim:
            add("高", "命令词/限定词同形", items[0][0], w,
                f"「{w}」既是命令词（{'、'.join(n for _, n, _ in items)}）又是限定词"
                f"（{'、'.join(n for _, n in lim[w])}）", "二者不得同形")

    seen = collections.defaultdict(list)
    tr = collections.defaultdict(list)
    for x in rows:
        seen[(x["母集"], x["名称"])].append(x["行号"])
        t = str(x.get("中文翻译") or "").strip()
        if t:
            # 译名撞车只在同一母集的同一子分类内算（跨子分类同译名是正常的）
            tr[(x["母集"], x.get("子分类") or "", t)].append((x["行号"], x["名称"]))
    for (pm, n), rs in seen.items():
        if len(rs) > 1:
            add("高", "重名", rs[0], f"{pm}/{n}", f"第 {'、'.join(map(str, rs))} 行重复登记")
    for (pm, sub, t), items in tr.items():
        if len({n for _, n in items}) > 1:
            add("中", "译名撞车", items[0][0], f"{pm} / {t}",
                "、".join(f"{n}（行{i}）" for i, n in items), "按语义分译")

    by_parent = collections.defaultdict(lambda: [0, 0])
    for x in rows:
        by_parent[x["母集"]][0] += 1
        if not str(x.get("命令词") or "").strip():
            if x["名称"] in ("缩进", "空行"):
                continue
            by_parent[x["母集"]][1] += 1
    for pm, (total, empty) in by_parent.items():
        if 0 < empty < total:
            add("中", "命令词不齐", 0, pm, f"{pm} 共 {total} 行，其中 {empty} 行没有命令词", "补齐或统一留空")

    for x in rows:
        t = str(x.get("中文翻译") or "").strip()
        if t and ASC.fullmatch(t) and re.search("[A-Za-z]", t):
            add("低", "译名未汉化", x["行号"], x["名称"], f"中文翻译仍是 ASCII：{t}")
        c = str(x.get("命令词") or "")
        if c != c.strip():
            add("低", "命令词空白", x["行号"], x["名称"], f"命令词首尾有空白：{c!r}")
    out.sort(key=lambda d: (SEV_ORDER[d["严重度"]], d["行号"]))
    return out


def load_known():
    p = ROOT / "tools" / "check_known.json"
    if not p.exists():
        return {}
    data = json.loads(p.read_text(encoding="utf-8"))
    return {f"{d['类型']}|{d['位置']}": d.get("理由", "") for d in data}


def find_latest() -> Path:
    files = sorted(glob.glob(str(ROOT / "build" / "reports" / "Python汉化词法总表-v*.xlsx")),
                   key=lambda p: int(re.search(r"-v(\d+)\.xlsx$", p).group(1)))
    if not files:
        raise SystemExit("找不到 build/reports/Python汉化词法总表-v*.xlsx")
    return Path(files[-1])


def main(argv=None):
    ap = argparse.ArgumentParser(description="汉界词法表查重")
    ap.add_argument("xlsx", nargs="?", help="工作簿路径，缺省取最新 v*")
    ap.add_argument("--json", action="store_true", help="输出 JSON")
    ap.add_argument("--fail-on", choices=list(SEV_ORDER), default="高", help="达到该严重度即返回 1")
    ap.add_argument("--strict", action="store_true",
                    help="连 tools/check_known.json 里已确认可接受的问题也判失败")
    args = ap.parse_args(argv)

    path = Path(args.xlsx) if args.xlsx else find_latest()
    if not path.exists():
        print(f"文件不存在：{path}", file=sys.stderr)
        return 2
    rows = load(path)
    found = check(rows)
    known = load_known()
    open_count = 0
    for d in found:
        k = f"{d['类型']}|{d['位置']}"
        if k in known:
            d["处理"] = "已接受：" + known[k]
        else:
            d["处理"] = ""
            open_count += 1
    counts = collections.Counter(d["严重度"] for d in found if not d["处理"])

    if args.json:
        print(json.dumps({"文件": str(path), "行数": len(rows),
                          "统计": dict(counts), "问题": found}, ensure_ascii=False, indent=1))
    else:
        print(f"文件：{path}\n行数：{len(rows)}")
        print(f"待处理：高 {counts.get('高', 0)} / 中 {counts.get('中', 0)} / 低 {counts.get('低', 0)}"
              f"（已接受 {len(found) - open_count} 条，见 tools/check_known.json）\n")
        mark = {"高": "!!", "中": "! ", "低": "  "}
        for d in found:
            flag = "（已接受）" if d["处理"] else ""
            print(f"{mark[d['严重度']]} [{d['严重度']}] {d['类型']:<14} 行{d['行号']:<5}{d['位置']}{flag}")
            print(f"        {d['问题']}")
            if d["处理"]:
                print(f"        = {d['处理']}")
            elif d["建议"]:
                print(f"        → {d['建议']}")

    threshold = SEV_ORDER[args.fail_on]
    if args.strict:
        open_found = found
    else:
        open_found = [d for d in found if not d["处理"]]
    if any(SEV_ORDER[d["严重度"]] <= threshold for d in open_found):
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
