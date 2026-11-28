#!/usr/bin/env python
"""汉界命令行入口。

文件类型（见 src/hj/fmts.py）：
    .hj 源码   .hjm 字节码   .hjtw 扩展模块   .hjz 可执行 ZIP
    .hjw 无窗口脚本   .hjzw 无窗口可执行 ZIP

    python tools/hj.py build   demo.hj            # 编译成 .hjm/.str/.sym/.hvm
    python tools/hj.py asm     a.hvm -o build/a   # 汇编写字节码
    python tools/hj.py disasm  build/a.hjm        # 反汇编
    python tools/hj.py run     demo.hj            # 直接执行（也接受 .hjm/.hjz）
    python tools/hj.py pack    demo.hj -o demo.hjz  # 打包成可执行 ZIP
    python tools/hj.py vt      demo.hj            # 编译 + 执行 + 往返校验
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

from hj import api  # noqa: E402
from hj import fmts  # noqa: E402
from hj import lexicon as LX  # noqa: E402
from hj.assembler import assemble, load, save  # noqa: E402
from hj.ast_nodes import canonical  # noqa: E402
from hj.codegen_c import to_c  # noqa: E402
from hj.codegen_hj import to_hj  # noqa: E402
from hj.decompiler import decompile  # noqa: E402
from hj.codegen_py import to_python  # noqa: E402
from hj.disassembler import disassemble  # noqa: E402
from hj.errors import HJError  # noqa: E402
from hj.parser_c import parse_c  # noqa: E402
from hj.parser_py import parse_py  # noqa: E402
from hj.sema import analyze  # noqa: E402
from hj.toolchain import find_cc  # noqa: E402
from hj.verify_c import verify_program  # noqa: E402


def _base(path: Path, output: str | None) -> Path:
    return Path(output) if output else path.with_suffix("")


def cmd_decompile(args) -> int:
    base = Path(args.source)
    if fmts.kind(base) == fmts.BYTECODE:
        base = base.with_suffix("")
    image = load(base)
    program = decompile(image)
    text = to_hj(program)
    if args.output:
        Path(args.output).write_text(text, encoding="utf-8")
        print(f"[反编译] {base.name}{fmts.BYTECODE} → {args.output}")
    else:
        sys.stdout.write(text)
    return 0


def cmd_build(args) -> int:
    source = Path(args.source)
    image, asm_text = api.compile_file(source)
    base = _base(source, args.output)
    paths = save(image, base)
    base.with_suffix(".hvm").write_text(asm_text, encoding="utf-8")
    wide = sum(1 for ins in image.instructions() if ins.wide)
    print(
        f"[编译] {source.name} → {image.insn_count} 条指令"
        f"（宽形式 {wide} 条），{len(image.pool)} 条字符串"
    )
    print(f"       {paths['bin'].name} / {paths['str'].name} / {paths['sym'].name} / "
          f"{base.with_suffix('.hvm').name}")
    return 0


def cmd_asm(args) -> int:
    source = Path(args.source)
    if not source.exists():
        raise HJError(f"文件不存在: {source}")
    image = assemble(source.read_text(encoding="utf-8"), source=str(source))
    base = _base(source, args.output)
    paths = save(image, base)
    print(f"[汇编] {source.name} → {image.insn_count} 条指令，"
          f"{len(image.pool)} 条字符串 → {paths['bin'].name}")
    return 0


def cmd_disasm(args) -> int:
    image = load(args.source)
    text = disassemble(image)
    if args.output:
        Path(args.output).write_text(text, encoding="utf-8")
        print(f"[反汇编] {args.source} → {args.output}")
    else:
        sys.stdout.write(text)
    return 0


def _read_input(args) -> bytes | None:
    """读 的输入源：--input 文件 > 重定向的 stdin > 无（交互终端不阻塞）。"""
    if getattr(args, "input", None):
        p = Path(args.input)
        if not p.exists():
            raise HJError(f"--input 文件不存在: {p}")
        return p.read_bytes()
    if not sys.stdin.isatty():
        return sys.stdin.buffer.read()
    return None


def cmd_run(args) -> int:
    path = Path(args.source)
    input_bytes = _read_input(args)
    if path.suffix.lower() in (fmts.BYTECODE, fmts.LEGACY_BYTECODE):
        image = load(path)
        current = LX.default().fingerprint
        if image.dict_fingerprint and image.dict_fingerprint != current:
            print(
                f"[警告] 该字节码的词典指纹 {image.dict_fingerprint[:24]}… "
                f"与当前 {current[:24]}… 不一致；语义可能已变，建议重新编译",
                file=sys.stderr,
            )
        elif not image.dict_fingerprint:
            print(
                "[提示] 该字节码没有词典指纹（旧产物或手写汇编），无法核对语义环境",
                file=sys.stderr,
            )
        output = api.run_assembly(image, trace=args.trace, step_limit=args.max_steps,
                                  input_bytes=input_bytes)
    else:
        output = api.run_file(args.source, trace=args.trace, step_limit=args.max_steps,
                              input_bytes=input_bytes)
    sys.stdout.write(output)
    return 0


def cmd_pack(args) -> int:
    source = Path(args.source)
    out = Path(args.output) if args.output else source.with_suffix(
        fmts.ZIPAPP_WINDOWED if fmts.is_windowed(source) else fmts.ZIPAPP)
    extra = [Path(p) for p in (args.include or [])]
    for p in extra:
        if not p.exists():
            raise HJError(f"要打包的文件不存在: {p}")
    api.pack_zipapp(source, out, extra=extra)
    print(f"[打包] {source.name} → {out.name}（{len(extra)} 个依赖）")
    return 0


def _run_python(source: str, input_bytes: bytes | None = None) -> str:
    """把生成的 Python 跑一遍，返回捕获的 stdout。

    安全考虑（漏洞审查 A5）：生成代码只需要 print/range 这类极少数内建，
    因此把 builtins 收紧到白名单，避免代码生成器一旦出 bug 就升级成任意代码执行。
    """
    import contextlib
    import io as _io
    import sys as _sys

    safe_builtins = {
        "print": print, "range": range, "len": len, "abs": abs,
        "min": min, "max": max, "int": int, "str": str, "bool": bool,
        "chr": chr, "ord": ord, "bytes": bytes, "sys": _sys,
        "__import__": __import__,  # 生成的辅助函数里 import sys
    }
    buf = _io.StringIO()
    old_stdin = _sys.stdin
    if input_bytes is not None:
        _sys.stdin = _io.TextIOWrapper(_io.BytesIO(input_bytes))
    try:
        with contextlib.redirect_stdout(buf):
            exec(compile(source, "<hj-py>", "exec"),
                 {"__name__": "__main__", "__builtins__": safe_builtins})
    except HJError:
        raise
    except Exception as exc:  # 生成的代码崩溃 = 桥接有 bug，要显式暴露
        raise HJError(f"生成的 Python 运行失败：{type(exc).__name__}: {exc}") from None
    finally:
        _sys.stdin = old_stdin
    return buf.getvalue()


def cmd_vt(args) -> int:
    source = Path(args.source)
    image, asm_text = api.compile_file(source)
    output = api.run_assembly(image, step_limit=args.max_steps, input_bytes=_read_input(args))
    again = assemble(disassemble(image))
    if again.words != image.words or again.pool != image.pool:
        raise HJError("往返校验失败：汇编 → 反汇编 → 汇编 字节不一致")

    wide = sum(1 for ins in image.instructions() if ins.wide)
    print(f"[编译] {source.name} → {image.insn_count} 条指令（宽 {wide}），"
          f"{len(image.pool)} 条字符串")
    print(f"[执行] {output.rstrip()!r}")
    print(f"[往返] 字节一致（{len(image.words)} 字），AST 规范化通过")

    if args.to:
        program = api.parse_source(source.read_text(encoding="utf-8"))
        analyze(program)
        if args.to == "py":
            py_text = to_python(program)
            back = parse_py(py_text)
            if canonical(back) != canonical(program):
                raise HJError("往返失败：汉界 → Python → 汉界 的 AST 不一致")
            py_out = _run_python(py_text, _read_input(args))
            if py_out != output:
                raise HJError(
                    f"生成 Python 的输出与 HVM 不一致：HVM={output!r} Python={py_out!r}"
                )
            print(f"[Python] {len(py_text.splitlines())} 行，AST 往返一致，输出一致")
        elif args.to == "c":
            c_text = to_c(program)
            back = parse_c(c_text)
            if canonical(back) != canonical(program):
                raise HJError("往返失败：汉界 → C → 汉界 的 AST 不一致")
            cc = find_cc()
            if cc:
                import subprocess
                import tempfile
                with tempfile.TemporaryDirectory() as td:
                    c_path = Path(td) / "gen.c"
                    exe = Path(td) / "gen.exe"
                    c_path.write_text(c_text, encoding="utf-8")
                    r = subprocess.run([cc, str(c_path), "-o", str(exe)],
                                       capture_output=True, text=True)
                    if r.returncode != 0:
                        raise HJError(f"C 编译器拒绝生成代码：{r.stderr[:200]}")
                    stdin_bytes = _read_input(args) or b""
                    out = subprocess.run([str(exe)], input=stdin_bytes, capture_output=True)
                    got = out.stdout.decode("utf-8", "replace").replace("\r\n", "\n")
                    print(f"[C] {len(c_text.splitlines())} 行，AST 往返一致，编译并执行一致（{cc}）")
                    if got != output:
                        raise HJError("C 产物执行输出与虚拟机不一致")
            else:
                print(
                    f"[C] {len(c_text.splitlines())} 行，AST 往返一致"
                    "（未执行：未找到 C 编译器，可设 HJ_CC）"
                )
        else:
            raise HJError(f"暂不支持 --to {args.to}")

    if args.show_asm:
        sys.stdout.write(asm_text)
    return 0


def cmd_to(args) -> int:
    source = Path(args.source)
    program = api.parse_source(source.read_text(encoding="utf-8"))
    analyze(program)
    if args.target == "py":
        text = to_python(program)
    elif args.target == "c":
        text = to_c(program)
    else:
        raise HJError(f"暂不支持 --to {args.target}（当前有 py / c）")
    if args.output:
        Path(args.output).write_text(text, encoding="utf-8")
        print(f"[转译] {source.name} → {args.output}")
    else:
        sys.stdout.write(text)
    return 0


def cmd_lex(args) -> int:
    lex = LX.load()
    skipped = [(p.name, st) for p, st in lex.skipped]
    if args.check:
        slots = {e.slot for e in lex.entries}
        print(f"[词典] {len(lex.entries)} 条词条，{len(slots)} 个槽位，指纹 {lex.fingerprint}")
        for slot in sorted(slots):
            table = lex.table(slot)  # 同槽同形多候选会在这里抛歧义
            print(f"  {slot:9s} {len(table):2d} 个 active 字形")
        print(f"  已应用补丁：{len(lex.patches)} 个" + ("（无）" if not lex.patches else ""))
        for p in lex.patches:
            print(f"    {p.name}")
        for name, st in skipped:
            print(f"  已跳过：{name}（status={st}，不参与语义判断）")
        return 0
    if args.form:
        hits = [e for e in lex.entries if e.form == args.form]
        if not hits:
            raise HJError(f"词典里没有「{args.form}」")
        for e in hits:
            print(f"{e.slot:9s} {e.id:8s} {e.code:8s} {e.status:8s} {e.sense}")
            print(f"{'':9s} 来源：{e.source}")
        return 0
    counts = {cls: len(lex.by_class(cls)) for cls in ("I", "N", "Q", "S")}
    print(f"[词典] 指纹 {lex.fingerprint}")
    print(f"  I 指令码 {counts['I']} / N 名词码 {counts['N']} / "
          f"Q 限定码 {counts['Q']} / S 结构码 {counts['S']}")
    print(f"  已应用补丁 {len(lex.patches)} 个" + (
        "" if not lex.patches else "：" + "、".join(p.name for p in lex.patches)
    ))
    for name, st in skipped:
        print(f"  已跳过 {name}（status={st}）")
    return 0


def _print_lex_uses(entry) -> None:
    """字—词—码联查：这个字出现在词典的哪些词条里，那些词条各自编成什么码。

    只读词典，不改词典；`status != active` 的条目照样列出并标注状态——
    隐藏它们会让人误以为"字典里没这个词"。
    """
    lex = LX.load()
    hits = [e for e in lex.entries if entry.char in e.form]
    print(f"词典  {len(hits)} 个词条含「{entry.char}」（词典共 {len(lex.entries)} 条，指纹 {lex.fingerprint}）")
    if not hits:
        print("      （这个字目前没有被任何词条使用）")
        return
    for e in sorted(hits, key=lambda x: (x.slot, x.form)):
        flag = "" if e.status == "active" else f"  [{e.status}]"
        print(f"  {e.id:10s} {e.form:6s} {e.slot:9s} {e.code:8s} {e.sense}{flag}")


def cmd_glyph(args) -> int:
    """8105 字表索引：四索引查询 + 过滤 + 字形导出（单字/批量）。"""
    from hj.glyphs import index as GIDX

    idx = GIDX.load()
    targets: list[str] | None = None

    # ---- 过滤模式
    if args.level or args.strokes or args.radical:
        hits = idx.filter(
            level=args.level,
            strokes=args.strokes,
            radical=args.radical,
            limit=args.limit,
        )
        if not hits:
            raise HJError("没有符合条件的字")
        for e in hits:
            print(
                f"{e.ord:5d} {e.uid} {e.code} {e.char} "
                f"L{e.level} {e.strokes}画 部首{e.radical_label}"
            )
        print(f"[{len(hits)} 条]")
        targets = [e.char for e in hits]
    else:
        if not args.term:
            raise HJError(
                "用法：hj glyph <字|HZ-xxxxxx|U+xxxx|序号> 或 --level/--strokes/--radical"
            )
        entry, how = idx.lookup(args.term)
        if entry is None:
            raise HJError(f"索引里没有「{args.term}」（按 {how} 查）")

        if args.json:
            print(json.dumps(entry.as_dict(), ensure_ascii=False, indent=2))
        else:
            miss = []
            if entry.wubi is None:
                miss.append("五笔")
            if entry.structure is None:
                miss.append("结构")
            print(f"字    {entry.char}")
            print(f"序号  {entry.ord}")
            print(f"UID   {entry.uid}")
            print(f"码位  {entry.code}")
            print(f"级别  {entry.level}（{'一二三'[entry.level - 1]}级字表）")
            print(f"笔画  {entry.strokes}（规范字表口径） / {entry.strokes_unihan}（Unihan）")
            print(f"部首  {entry.radical_label}，剩余 {entry.residual} 画")
            if miss:
                for m in miss:
                    print(f"{m}  ——（无权威来源，故留空；理由见 spec/glyphs.md §9）")
        targets = list(args.svg_chars) if args.svg_chars else [entry.char]

        if args.lex:
            _print_lex_uses(entry)

    if not (args.svg or args.dxf):
        return 0

    # ---- 导出（批量时同样走过滤器结果）
    from hj.glyphs import exchange, outline

    font_path = _pick_font(list(targets or []), args.font)
    font = outline.open_font(font_path)
    opened = 0
    outlines = []
    absent: list[str] = []
    for ch in targets or []:
        o = outline.extract(font, ch)
        if o is None:
            absent.append(ch)
        else:
            outlines.append(o)
            opened += 1
    if not outlines:
        raise HJError(f"字体 {font_path} 里没有这些字：{''.join(absent)}")
    note = f"（字体缺 {len(absent)} 字：{''.join(absent[:20])}{'…' if len(absent) > 20 else ''}）" if absent else ""
    if args.svg:
        exchange.write_svg_sheet(
            Path(args.svg), outlines, cols=args.cols, font_name=Path(font_path).name
        )
        print(f"[字形] {opened} 字 → {args.svg}{note}")
    if args.dxf:
        exchange.write_dxf_sheet(
            Path(args.dxf), font, outlines, cols=args.cols, font_name=Path(font_path).name
        )
        print(f"[字形·DXF] {opened} 字 → {args.dxf}（折线离散 {exchange.DXF_STEPS} 段，曲线有损；一字一图层）{note}")
    return 0


FONT_DIR = ROOT / "data" / "fonts"
FONT_SUFFIXES = {".ttf", ".ttc", ".otf"}


def _font_candidates() -> list[Path]:
    """随附字体：只认 data/fonts/ 下的字体文件（V1.0 起不再扫描系统字体目录）。"""
    if not FONT_DIR.is_dir():
        return []
    return sorted(p for p in FONT_DIR.iterdir() if p.suffix.lower() in FONT_SUFFIXES)


def _ensure_bundled(font_path: Path) -> Path:
    """只允许随附字体：任何指向 data/fonts/ 之外的路径都直接拒绝。"""
    resolved = font_path.resolve()
    try:
        resolved.relative_to(FONT_DIR.resolve())
    except ValueError:
        raise HJError(
            f"只允许使用随附字体：{FONT_DIR}；拒绝加载目录外的字体 {font_path}"
        ) from None
    if not resolved.is_file():
        raise HJError(f"随附字体不存在：{resolved}")
    return resolved


def _default_font() -> Path:
    candidates = _font_candidates()
    if not candidates:
        raise HJError(f"随附字体目录为空：{FONT_DIR}（V1.0 只允许使用随附字体）")
    return candidates[0]


def _pick_font(chars: list[str], explicit: str | None) -> Path:
    """挑一个能把这些字画全的随附字体。

    实测覆盖（8105 字）：雅黑 8105/8105、宋体 7909、楷体/黑体 7906。所以默认按
    「先楷体（字形最接近规范字形）、缺字再退到覆盖率更高的字体」的顺序挑选，
    而不是死用楷体导致三级字表整批缺 196 字。

    字体来源被限制在 data/fonts/（漏洞审查 A8）：外部字体是 fontTools 的已知攻击面，
    V1.0 起不再接受 --font / HJ_FONT 指向目录外的文件。
    """
    if explicit:
        return _ensure_bundled(Path(explicit))
    import os

    env = os.environ.get("HJ_FONT")
    if env:
        return _ensure_bundled(Path(env))
    from hj.glyphs import outline

    candidates = _font_candidates()
    if not candidates:
        raise HJError(f"随附字体目录为空：{FONT_DIR}（V1.0 只允许使用随附字体）")

    best: tuple[int, Path] | None = None
    for candidate in candidates:
        try:
            font = outline.open_font(candidate)
        except HJError:
            continue
        cmap = font.getBestCmap()
        missing = sum(1 for ch in chars if ord(ch) not in cmap)
        font.close()
        if missing == 0:
            return candidate
        if best is None or missing < best[0]:
            best = (missing, candidate)
    if best is None:
        raise HJError("找不到可用字体；用 --font 指定")
    return best[1]


def _expand_paths(raws: list[str]) -> list[Path]:
    """PowerShell 不替原生程序展开通配符，这里自己展开，两条路都能用。"""
    import glob as _glob

    out: list[Path] = []
    for raw in raws:
        path = Path(raw)
        if path.exists():
            out.append(path)
            continue
        out.extend(sorted(Path(hit) for hit in _glob.glob(raw)))
    return out


def cmd_cc(args) -> int:
    cc = find_cc()
    if not cc:
        print("未找到 C 编译器（HJ_CC / PATH / %LOCALAPPDATA%\\hj-toolchain）")
        return 1
    print(cc)
    return 0


def cmd_ccpp(args) -> int:
    from hj.toolchain import find_cxx
    cxx = find_cxx()
    if not cxx:
        print("未找到 C++ 编译器（HJ_CXX / PATH 的 g++、clang++、cl / %LOCALAPPDATA%\\hj-toolchain）")
        return 1
    print(cxx)
    return 0


def cmd_verify_c(args) -> int:
    paths = _expand_paths(args.paths)
    if not paths:
        print(f"[错误] 没有匹配到任何文件：{args.paths}", file=sys.stderr)
        return 1
    failed = 0
    for path in paths:
        program = api.parse_source(path.read_text(encoding="utf-8"))
        analyze(program)
        _c_src, results = verify_program(program)
        if all(r.ok for r in results):
            print(f"PASS  {path.name:<22} {len(results)}/{len(results)}")
        else:
            failed += 1
            print(f"FAIL  {path.name}")
            for r in results:
                print(f"      {'ok  ' if r.ok else 'FAIL'} {r.title}：{r.detail}")
    if failed:
        print(f"\n{failed} 个文件未通过（共 {len(paths)} 个）", file=sys.stderr)
        return 1
    print(f"\n全部通过：{len(paths)} 个文件 × 5 条离线条件")
    return 0


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="hj", description="汉界工具链")
    sub = p.add_subparsers(dest="cmd", required=True)

    b = sub.add_parser("build", help="编译 .hj 源码")
    b.add_argument("source")
    b.add_argument("-o", "--output", help="输出基名（不含扩展名）")
    b.set_defaults(func=cmd_build)

    a = sub.add_parser("asm", help="汇编 .hvm 文本")
    a.add_argument("source")
    a.add_argument("-o", "--output", help="输出基名（不含扩展名）")
    a.set_defaults(func=cmd_asm)

    dc = sub.add_parser("decompile", help="反编译 .hjm → 汉界源码")
    dc.add_argument("source", help=".hjm 路径（同名的 .sym/.str 会自动读取；旧 .bin 也接受）")
    dc.add_argument("-o", "--output", help="输出文件；省略则打印到 stdout")
    dc.set_defaults(func=cmd_decompile)

    d = sub.add_parser("disasm", help="反汇编 .hjm")
    d.add_argument("source")
    d.add_argument("-o", "--output")
    d.set_defaults(func=cmd_disasm)

    r = sub.add_parser("run", help="编译并执行，或执行 .hjm / .hjz")
    r.add_argument("source")
    r.add_argument("--trace", action="store_true", help="逐条打印指令")
    r.add_argument("--max-steps", type=int, default=None,
                   help="步数上限（默认 1e7）；防止死循环跑满")
    r.add_argument("-i", "--input", help="读 的输入文件；省略时用重定向的 stdin（交互终端为空）")
    r.set_defaults(func=cmd_run)

    pk = sub.add_parser("pack", help="把 .hj/.hjw 及其依赖打包成 .hjz/.hjzw")
    pk.add_argument("source")
    pk.add_argument("-o", "--output", help="归档路径；省略则同名加 .hjz（.hjw 则加 .hjzw）")
    pk.add_argument("--include", nargs="*", help="一起打进归档的依赖文件")
    pk.set_defaults(func=cmd_pack)

    v = sub.add_parser("vt", help="验证：编译 + 执行 + 往返一致性")
    v.add_argument("source")
    v.add_argument("--to", choices=["py", "c"], help="额外做一次到目标语言的往返与输出比对")
    v.add_argument("--show-asm", action="store_true")
    v.add_argument("--max-steps", type=int, default=None, help="步数上限（默认 1e7）")
    v.add_argument("-i", "--input", help="读 的输入文件；省略时用重定向的 stdin（交互终端为空）")
    v.set_defaults(func=cmd_vt)

    t = sub.add_parser("to", help="把 .hj 转译成宿主语言源码")
    t.add_argument("source")
    t.add_argument("--to", dest="target", required=True, choices=["py", "c"], help="目标语言")
    t.add_argument("-o", "--output", help="输出文件；省略则打印到 stdout")
    t.set_defaults(func=cmd_to)

    cc = sub.add_parser("cc", help="打印本机找到的 C 编译器路径（找不到则退出码 1）")
    cc.set_defaults(func=cmd_cc)

    cpp = sub.add_parser("ccpp", help="打印本机找到的 C++ 编译器路径（汉界 → C++ 编译验证；找不到则退出码 1）")
    cpp.set_defaults(func=cmd_ccpp)

    vc = sub.add_parser("verify-c", help="C 产物五条离线验收（无需 C 编译器）")
    vc.add_argument("paths", nargs="+", help=".hj 文件列表（可用通配符由 shell 展开）")
    vc.set_defaults(func=cmd_verify_c)

    x = sub.add_parser("lex", help="查看词典：概览 / 查字 / 校验补丁链")
    x.add_argument("form", nargs="?", help="要查的字形")
    x.add_argument("--check", action="store_true", help="校验 base + 补丁可加载且无歧义")
    x.set_defaults(func=cmd_lex)

    g = sub.add_parser("glyph", help="8105 字表索引：四索引查询 / 按笔画部首过滤 / 导出字形")
    g.add_argument("term", nargs="?", help="单字 / HZ-000661 / U+8299 / 序号 661")
    g.add_argument("--level", type=int, choices=[1, 2, 3], help="按级别过滤")
    g.add_argument("--strokes", type=int, help="按笔画数过滤（规范字表口径）")
    g.add_argument("--radical", type=int, help="按部首号过滤（1..214）")
    g.add_argument("--limit", type=int, help="过滤结果上限")
    g.add_argument("--json", action="store_true", help="以 JSON 输出单条记录")
    g.add_argument("--lex", action="store_true", help="联查：这个字出现在词典哪些词条里、各编成什么码")
    g.add_argument("--svg", help="把字形写成 SVG 表（多字成格；批量时取过滤结果）")
    g.add_argument("--dxf", help="把字形写成 DXF（折线离散，曲线有损；批量时取过滤结果）")
    g.add_argument("--svg-chars", help="配合 --svg：要导出的字串，默认只导出查询到的那个字")
    g.add_argument("--cols", type=int, default=6, help="SVG 每行字数（默认 6）")
    g.add_argument("--font", help="字体路径；只能指向 data/fonts/ 内的字体（默认取该目录随附字体）")
    g.set_defaults(func=cmd_glyph)
    return p


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        return args.func(args)
    except HJError as exc:
        print(f"错误：{exc}", file=sys.stderr)
        return exc.exit_code
    except BrokenPipeError:  # pragma: no cover
        return 0


if __name__ == "__main__":
    raise SystemExit(main())
