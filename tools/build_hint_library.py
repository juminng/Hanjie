"""构建汉界提示词库：把两套总表的命令词汇总成「输入法式候选」的数据底座。

每个词条产出：
    命令词     汉界里真正写出来的词
    限定词     语义槽位
    母集/子分类
    名称       Python/C++ 侧的原名（可作英文反查）
    中文翻译
    全拼/首字母  pypinyin 生成（输入法的两种常见打法）
    别名       现有提示词 + 中文翻译 + 英文名，去重
    热度       母集权重 × 词长修正（候选排序用）
"""
from __future__ import annotations

import json
import re
from pathlib import Path

import openpyxl
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter
from pypinyin import Style, lazy_pinyin

ROOT = Path(__file__).resolve().parents[1]
PY_TABLE = ROOT / "build" / "reports" / "Python汉化词法总表-v12.xlsx"
CPP_TABLE = ROOT / "build" / "reports" / "C++汉化词法总表-v1.xlsx"
OUT_JSON = ROOT / "build" / "reports" / "_hint" / "hints.json"
DST = ROOT / "build" / "reports" / "汉界提示词库-v1.xlsx"
HEAD = "1F4E78"

# 母集权重：越常用越靠前（决定默认候选顺序）
WEIGHT = {
    "关键字": 10, "运算符": 10, "分隔符": 6, "字面量": 8, "内置函数": 7, "内置类型": 7,
    "内置异常": 5, "特殊方法": 4, "语法构造": 9, "标准库模块": 3, "标识符": 3,
    "标准库API": 3, "数理化": 2, "作用域层级": 5, "软关键字": 5, "内置常量": 5,
    "汉界关键字": 12, "汉界运算符": 11,
    "关键字：控制流": 10, "关键字：类型与对象": 10, "关键字：修饰与说明符": 9,
    "运算符与分隔符": 10, "字面量与预处理指令": 7, "语句与语法构造": 9,
    "词法：标准库头文件与命名空间": 3, "现代 C++（C++20/23）": 4,
}


CORE = {
    "条件": 3, "若则": 3, "环文": 3, "标文": 3, "返回": 3, "函数": 3, "类名": 3,
    "印": 2, "舍离": 2, "跳转": 2, "测试": 2, "兜底": 2, "加": 2, "减": 2, "乘": 2,
    "除": 2, "等": 2, "不等": 2, "大": 2, "小": 2, "赋": 2, "长度": 2, "字符串": 2,
}


def rows_of(path, sheet="总表"):
    ws = openpyxl.load_workbook(path)[sheet]
    hdr = [ws.cell(1, c).value for c in range(1, ws.max_column + 1)]
    idx = {h: i for i, h in enumerate(hdr)}
    out = []
    for r in range(2, ws.max_row + 1):
        def g(k):
            i = idx.get(k)
            return ws.cell(r, i + 1).value if i is not None else None
        name = g("名称")
        cmd = str(g("命令词") or "").strip()
        if not name or not cmd:
            continue
        out.append({
            "名称": str(name), "命令词": cmd,
            "中文翻译": str(g("中文翻译") or ""),
            "母集": g("母集") or "", "子分类": g("子分类") or "",
            "限定词": str(g("限定词") or ""), "提示词": str(g("提示词") or ""),
            "种类": str(g("种类") or ""),
        })
    return out


def pinyin(word: str):
    full = "".join(lazy_pinyin(word))
    initials = "".join(lazy_pinyin(word, style=Style.FIRST_LETTER))
    return full.lower(), initials.lower()


def main():
    py = rows_of(PY_TABLE)
    cpp = rows_of(CPP_TABLE)
    # 以 Python 表为主；C++ 表补充同名命令词的英文名称与来源
    by_cmd = {}
    for r in py:
        r["来源"] = "Python"
        by_cmd.setdefault(r["命令词"], r)
    for r in cpp:
        r["来源"] = "C++"
        if r["命令词"] in by_cmd:
            keep = by_cmd[r["命令词"]]
            if r["名称"] not in keep["名称"]:
                keep["名称"] += "｜" + r["名称"]
            keep["来源"] += "＋C++"
        else:
            by_cmd[r["命令词"]] = r

    # 汉界语言自身的词（词典 src.stmt / src.op）必须进库——它们是输入的第一对象
    lex_path = ROOT / "data" / "lexicon" / "base.hjlex"
    if lex_path.exists():
        for line in lex_path.read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            d = json.loads(line)
            if d.get("slot") == "src.stmt":
                r = {"命令词": d["form"], "中文翻译": d.get("sense", ""),
                     "名称": "", "母集": "汉界关键字", "子分类": "语句",
                     "限定词": "控制流", "提示词": d.get("sense", ""),
                     "种类": "关键字", "来源": "汉界"}
            elif d.get("slot") == "src.op":
                r = {"命令词": d["form"], "中文翻译": d.get("sense", ""),
                     "名称": "", "母集": "汉界运算符", "子分类": "运算",
                     "限定词": "运算", "提示词": d.get("sense", ""),
                     "种类": "运算符", "来源": "汉界"}
            else:
                continue
            if r["命令词"] in by_cmd:
                keep = by_cmd[r["命令词"]]
                keep["母集"] = r["母集"]
                keep["来源"] = "汉界＋" + keep["来源"]
            else:
                by_cmd[r["命令词"]] = r

    out = []
    for cmd, r in by_cmd.items():
        full, initials = pinyin(cmd)
        alias = []
        for src in (r["提示词"], r["中文翻译"]):
            for a in re.split(r"[、/｜,，\s]+", str(src or "")):
                a = a.strip()
                if a and a != cmd and a not in alias:
                    alias.append(a)
        # 原名整串作为别名（不拆词，避免 "if 语句" 把 "if" 也变成别名）
        nm = r["名称"].strip()
        for part in [p.strip() for p in nm.split("｜")]:
            if part and part != cmd and part not in alias:
                alias.append(part)
            if "::" in part:
                short = re.sub(r"[<(].*", "", part.split("::")[-1]).strip()
                if short and short != cmd and short not in alias:
                    alias.append(short)
        w = WEIGHT.get(r["母集"], 4)
        # 词短优先（输入法里 2 字词最常用），同权重下按长度微调
        w += 1.5 if len(cmd) == 2 else (0.5 if len(cmd) == 3 else 0)
        if r["来源"] == "C++":          # 只服务 C++ 的词，默认排在 Python 核心词之后
            w *= 0.7
        w += CORE.get(cmd, 0)
        out.append({
            "命令词": cmd, "全拼": full, "首字母": initials, "别名": alias,
            "中文翻译": r["中文翻译"], "名称": r["名称"], "限定词": r["限定词"],
            "母集": r["母集"], "子分类": r["子分类"], "种类": r["种类"],
            "来源": r["来源"], "热度": round(w, 1),
        })
    out.sort(key=lambda x: (-x["热度"], x["命令词"]))

    OUT_JSON.parent.mkdir(parents=True, exist_ok=True)
    OUT_JSON.write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")

    wb = openpyxl.Workbook()
    s0 = wb.active
    s0.title = "说明"
    notes = [
        ("汉界提示词库 v1", f"把 Python 总表与 C++ 总表的命令词合并去重，共 {len(out)} 条。"
                          "用途：给编辑器做「输入法式」候选——打拼音、打英文、打中文都能出正确命令词。"),
        ("字段", "全拼/首字母由 pypinyin 生成；别名 = 现有提示词 + 中文翻译 + 英文原名；"
                "热度 = 母集权重 + 词长修正，用于同分排序。"),
        ("候选规则", "匹配强度：命令词前缀 3 分、全拼/首字母前缀 2 分、别名/英文前缀 2 分、包含 1 分；"
                  "总分 = 匹配强度×2 + 上下文命中 + 热度/10。"),
        ("上下文", "限定词（如「控制流」「类型」）参与加权：光标所在语句的上下文与该词元槽位一致时 +2。"),
        ("样例", "输入 tj → 条件（关键字）；输入 hw → 环文（while）；输入 if → 条件；输入 返回 → 返回。"),
    ]
    for i, (k, v) in enumerate(notes, 1):
        a, b = s0.cell(i, 1), s0.cell(i, 2)
        a.value, b.value = k, v
        a.font = Font(bold=True)
        b.alignment = Alignment(wrap_text=True, vertical="top")
    s0.column_dimensions["A"].width = 14
    s0.column_dimensions["B"].width = 100

    ws = wb.create_sheet("提示词库")
    heads = ["命令词", "全拼", "首字母", "别名", "中文翻译", "名称", "限定词", "母集", "子分类", "种类", "来源", "热度"]
    for i, h in enumerate(heads, 1):
        c = ws.cell(1, i)
        c.value = h
        c.font = Font(bold=True, color="FFFFFF")
        c.fill = PatternFill("solid", fgColor=HEAD)
    for r, row in enumerate(out, 2):
        vals = [row["命令词"], row["全拼"], row["首字母"], "、".join(row["别名"][:6]),
                row["中文翻译"], row["名称"], row["限定词"], row["母集"], row["子分类"],
                row["种类"], row["来源"], row["热度"]]
        for c, v in enumerate(vals, 1):
            cell = ws.cell(r, c)
            cell.value = v
            cell.alignment = Alignment(vertical="center", wrap_text=(c == 4))
    for i, w in enumerate([12, 16, 10, 34, 14, 22, 14, 22, 12, 8, 12, 7], 1):
        ws.column_dimensions[get_column_letter(i)].width = w
    ws.freeze_panes = "A2"
    ws.auto_filter.ref = f"A1:L{len(out) + 1}"

    wb.save(DST)
    print("saved", DST, "| 词条", len(out))
    print("前 10：", [x["命令词"] for x in out[:10]])
    multi = sum(1 for x in out if len(x["别名"]) >= 2)
    print(f"有 ≥2 个别名的词条：{multi}")


if __name__ == "__main__":
    main()
