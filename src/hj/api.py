"""对外 API：源码 → AST → HVM 汇编 → 字节码 → 执行。"""

from __future__ import annotations

import hashlib
import io
import re
from pathlib import Path

from . import ast_nodes as A
from . import lexicon
from .assembler import Assembly, assemble
from .codegen_hvm import CodeGen
from .errors import HJError
from .parser import parse
from .sema import analyze
from .vm import VM, VMResult


def parse_source(source: str) -> A.Program:
    return parse(source)


def compile_text(source: str, *, name: str = "<字符串>") -> tuple[Assembly, str]:
    """编译源码，返回（字节码镜像, HVM 汇编文本）。"""
    program = parse(source)
    analyze(program)
    cg = CodeGen(program)
    asm_text = cg.gen()
    image = assemble(asm_text, source=name)
    if image.entry != "主":
        raise HJError("内部错误：汇编结果缺少入口 主")
    # 落子无悔：把"语义环境"钉在产物上，日后可核对
    lex = lexicon.default()
    image.dict_fingerprint = lex.fingerprint
    image.dict_patches = lex.patch_names()
    image.vars = cg.vars
    image.ast_hash = "sha256:" + hashlib.sha256(
        A.canonical(program).encode("utf-8")
    ).hexdigest()
    return image, asm_text


def compile_file(path: str | Path) -> tuple[Assembly, str]:
    path = Path(path)
    if not path.exists():
        raise HJError(f"文件不存在: {path}")
    return compile_text(path.read_text(encoding="utf-8"), name=str(path))


def run_assembly(
    image: Assembly, *, entry: int | None = None, trace: bool = False,
    step_limit: int | None = None, input_bytes: bytes | None = None,
    bare: bool = False,
) -> str:
    kw = {} if step_limit is None else {"step_limit": step_limit}
    instream = io.BytesIO(input_bytes) if input_bytes is not None else None
    return VM(image, entry=entry, trace=trace, instream=instream, bare=bare, **kw).run(io.StringIO()).output


def run_text(source: str, *, trace: bool = False, step_limit: int | None = None,
             input_bytes: bytes | None = None) -> str:
    image, _asm = compile_text(source)
    return run_assembly(image, trace=trace, step_limit=step_limit, input_bytes=input_bytes)


def run_file(path: str | Path, *, trace: bool = False, step_limit: int | None = None,
             input_bytes: bytes | None = None) -> str:
    path = Path(path)
    from . import fmts

    k = fmts.kind(path)
    if k in fmts.SOURCE_KINDS:
        image, _ = compile_file(path)
    elif k == fmts.BYTECODE:
        from .assembler import load

        image = load(path)
    elif k in fmts.ZIPAPP_KINDS:
        return run_zipapp(path, trace=trace, step_limit=step_limit, input_bytes=input_bytes)
    else:
        raise HJError(
            f"不认识的文件类型: {path.suffix or '（无扩展名）'}；"
            f"支持 {', '.join(fmts.ALL)} 以及旧产物 .bin"
        )
    return run_assembly(image, trace=trace, step_limit=step_limit, input_bytes=input_bytes)


# ---------------------------------------------------------------- 可执行 ZIP（.hjz / .hjzw）

def pack_zipapp(source: str | Path, out: str | Path, *, extra: list[Path] | None = None) -> Path:
    """把程序及其依赖打成可执行 ZIP 归档。

    结构（与 Python 的 .pyz 对齐）：
        hj-app.json   清单：格式版本、入口、名称
        __main__.hj   入口源码
        ...           其余依赖文件（按需）
    """
    import json as _json
    import zipfile

    from . import fmts

    source, out = Path(source), Path(out)
    if fmts.kind(source) not in fmts.SOURCE_KINDS:
        raise HJError(f"入口必须是 .hj 或 .hjw，实际 {source.suffix}")
    if out.suffix.lower() not in fmts.ZIPAPP_KINDS:
        raise HJError(f"归档必须是 .hjz 或 .hjzw，实际 {out.suffix}")
    manifest = {"format": 1, "entry": "__main__.hj", "name": source.stem,
                "windowed": fmts.is_windowed(out)}
    out.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("hj-app.json", _json.dumps(manifest, ensure_ascii=False, indent=2))
        z.writestr("__main__.hj", source.read_text(encoding="utf-8"))
        for p in extra or []:
            p = Path(p)
            z.write(p, p.name)
    return out


def run_zipapp(path: str | Path, *, trace: bool = False, step_limit: int | None = None,
               input_bytes: bytes | None = None) -> str:
    import json as _json
    import shutil
    import tempfile
    import zipfile

    from . import fmts

    path = Path(path)
    tmp = Path(tempfile.mkdtemp(prefix="hjz-")).resolve()
    try:
        with zipfile.ZipFile(path) as z:
            # 漏洞修复（S1/D5）：逐个校验成员名，拒绝绝对路径 / 盘符 / .. 穿越
            for info in z.infolist():
                member = info.filename.replace("\\", "/")
                if member.startswith(("/", "\\")) or re.fullmatch(
                        r"[A-Za-z]:.*", member) or ".." in member.split("/"):
                    raise HJError(f"{path.name}: 归档成员路径非法（拒绝解包）: {info.filename}")
            z.extractall(tmp)
        meta_path = tmp / "hj-app.json"
        entry = "__main__.hj"  # 默认入口与 pack 写入的一致（修复前误写为 .__main__.hj）
        if meta_path.exists():
            meta = _json.loads(meta_path.read_text(encoding="utf-8"))
            if meta.get("format") != 1:
                raise HJError(f"{path.name}: 不支持的归档格式 {meta.get('format')}")
            entry = meta.get("entry") or entry
        entry_path = (tmp / entry).resolve()
        if not entry_path.is_relative_to(tmp) or not entry_path.exists():
            raise HJError(f"{path.name}: 归档里没有合法入口 {entry}")
        return run_file(entry_path, trace=trace, step_limit=step_limit, input_bytes=input_bytes)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
