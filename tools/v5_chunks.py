"""v5 分片：把 api_rows.json / lex_rows.json 切成子代理可读的小块。

生成 build/reports/_v5/api_chunk_01.json ... 与 lex_chunk_01.json ...
api 块：{"chunk": n, "total": k, "items": [{"模块","名称","类型","英文","key"}]}
lex 块：{"chunk": n, "total": k, "items": [{"行号","母集","子分类","名称","中文翻译","种类","说明","关联","命令词","提示词"}]}
"""
from __future__ import annotations

import json
import math
from pathlib import Path

OUT = Path(__file__).resolve().parents[1] / "build" / "reports" / "_v5"

API_PER = 60
LEX_PER = 107


def chunk(items, per):
    n = math.ceil(len(items) / per)
    return [items[i * per:(i + 1) * per] for i in range(n)], n


def main():
    api = json.loads((OUT / "api_rows.json").read_text(encoding="utf-8"))
    lex = json.loads((OUT / "lex_rows.json").read_text(encoding="utf-8"))

    api_items = [dict(x, key=f"{x['模块']}::{x['名称']}") for x in api]
    parts, n = chunk(api_items, API_PER)
    for i, p in enumerate(parts, 1):
        data = {"chunk": i, "total": n, "items": p}
        (OUT / f"api_chunk_{i:02d}.json").write_text(
            json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")

    lex_items = []
    for idx, x in enumerate(lex, 2):
        lex_items.append({
            "行号": idx, "母集": x["母集"], "子分类": x["子分类"], "名称": x["名称"],
            "中文翻译": x["中文翻译"], "种类": x["种类"], "说明": x["说明"],
            "关联": x["关联"], "命令词": x["命令词"], "提示词": x["提示词"],
        })
    parts, n = chunk(lex_items, LEX_PER)
    for i, p in enumerate(parts, 1):
        data = {"chunk": i, "total": n, "items": p}
        (OUT / f"lex_chunk_{i:02d}.json").write_text(
            json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")

    print("api chunks", len(list(OUT.glob("api_chunk_*.json"))),
          "lex chunks", len(list(OUT.glob("lex_chunk_*.json"))))


if __name__ == "__main__":
    main()
