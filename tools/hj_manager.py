"""汉界安装管理器（原型，对照 Python Install Manager / PEP 773 的结构与协议）。

它把「汉界」从「一个源码目录」变成「可安装、可列举、可多版本共存、可注册到系统的运行时」，
并保留 pymanager 的关键语义：

    标签       [<公司>/]<标签>[-<平台>]，如 1.0、1.0-64、HanJie/1.0-64
    索引       离线 index.json（字段照抄 pymanager：schema/id/sort-version/company/tag/
                install-for/alias/display-name/executable/url/hash）
    配置层次   内置默认 → ./hj-manager.json → 用户配置 → 附加配置 → 环境变量占位 → 命令行
    安装       解压到 install_dir/<公司>/<标签>，写 PEP 514 风格注册表，生成全局别名
    启动       hj exec -V:<标签> / hj -V:<标签> script.hj

为了能在不改动本机的前提下验证，所有路径都支持 --profile <目录> 重定向，
注册表写入默认关闭（--register 才写），两者合起来就是一次完整的「演练」。
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shutil
import sys
import zipfile
from pathlib import Path

HOME = Path(__file__).resolve().parent
DEFAULTS = {
    "default_tag": "%HJ_MANAGER_DEFAULT%",
    "default_platform": "%HJ_MANAGER_DEFAULT_PLATFORM%",
    "confirm": "%HJ_MANAGER_CONFIRM%",
    "automatic_install": "%HJ_MANAGER_AUTOMATIC_INSTALL%",
    "include_unmanaged": "%HJ_MANAGER_INCLUDE_UNMANAGED%",
    "install.source": "%HJ_MANAGER_SOURCE_URL%",
    "install.fallback_source": "./bundled/index.json",
    "list.format": "%HJ_MANAGER_LIST_FORMAT%",
    "install_dir": "%LocalAppData%\\HanJie",
    "download_dir": "%LocalAppData%\\HanJie\\_cache",
    "global_dir": "%LocalAppData%\\HanJie\\bin",
    "logs_dir": "%HJ_MANAGER_LOGS%",
    "bundled_dir": "./bundled",
    "registry_override_key": "HKEY_LOCAL_MACHINE\\Software\\Policies\\HanJie\\Manager",
    "user_config": "%AppData%\\HanJie\\Manager.json",
    "additional_config": "%HJ_MANAGER_CONFIG%",
    "pep514_root": "HKEY_CURRENT_USER\\Software\\HanJie",
    "start_folder": "HanJie",
    "launcher_exe": "./templates/hj.exe",
    "shebang_can_run_anything": "%HJ_MANAGER_SHEBANG_ANYTHING%",
    "shebang_templates": {
        "/usr/bin/hanjie": "hj",
        "/usr/bin/hj": "hj",
        "/usr/local/bin/hanjie": "hj",
        "/usr/local/bin/hj": "hj",
    },
}
FORMATS = ("table", "json", "jsonl", "csv", "exe", "prefix")


# ---------------------------------------------------------------- 配置
def _expand(value):
    if not isinstance(value, str):
        return value
    out, missing = re.subn(r"%([A-Za-z0-9_]+)%", lambda m: os.environ.get(m.group(1), ""), value)
    return None if missing and not out.strip("\\/ ") else out


def _merge(dst: dict, src: dict) -> dict:
    for k, v in src.items():
        if isinstance(v, dict) and isinstance(dst.get(k), dict):
            _merge(dst[k], v)
        else:
            dst[k] = v
    return dst


def _get(cfg: dict, key: str):
    cur = cfg
    for part in key.split("."):
        if not isinstance(cur, dict) or part not in cur:
            return None
        cur = cur[part]
    return cur


def load_config(profile: Path | None, extra: str | None) -> dict:
    cfg = json.loads(json.dumps(DEFAULTS))
    for path in (HOME / "hj-manager.json",):
        if path.exists():
            _merge(cfg, json.loads(path.read_text(encoding="utf-8")))
    user = _expand(_get(cfg, "user_config"))
    if user and Path(user).exists():
        _merge(cfg, json.loads(Path(user).read_text(encoding="utf-8")))
    add = extra or _expand(_get(cfg, "additional_config"))
    if add and Path(add).exists():
        _merge(cfg, json.loads(Path(add).read_text(encoding="utf-8")))
    if profile:  # 演练：把会写盘/写注册表的路径全部重定向
        cfg["install_dir"] = str(profile / "Python")
        cfg["download_dir"] = str(profile / "Python" / "_cache")
        cfg["global_dir"] = str(profile / "Python" / "bin")
        cfg["logs_dir"] = str(profile / "logs")
        cfg["pep514_root"] = r"HKEY_CURRENT_USER\Software\HanJie\Profile"
    for key in ("install_dir", "global_dir", "download_dir", "logs_dir", "bundled_dir"):
        v = _expand(_get(cfg, key))
        if v:
            _set(cfg, key, v if Path(v).is_absolute() else str((HOME / v).resolve()))
    # 其余可能写成 %ENV% 的键：解析不到就当作未设置，落到下一优先级
    for key in ("install.source", "install.fallback_source", "list.format", "default_tag",
                "default_platform", "confirm", "automatic_install", "include_unmanaged",
                "shebang_can_run_anything"):
        v = _expand(_get(cfg, key))
        _set(cfg, key, v)
    return cfg


def _set(cfg: dict, key: str, value):
    parts = key.split(".")
    cur = cfg
    for p in parts[:-1]:
        cur = cur.setdefault(p, {})
    cur[parts[-1]] = value


def log_dir(cfg):
    d = _get(cfg, "logs_dir") or os.environ.get("TEMP", ".")
    Path(d).mkdir(parents=True, exist_ok=True)
    return Path(d)


# ---------------------------------------------------------------- 索引与标签
# 发行签名（供应链，专家复盘 D5）：Ed25519 公钥，验 bundled/index.json.sig
PUBLIC_KEY_HEX = "d861d4e90781ad7d6ff2b9efcf3026f32259c58cc2f7b5d0fadf400b876eec04"
ALLOW_UNSIGNED = "--allow-unsigned" in sys.argv


def _verify_index(p: Path) -> None:
    sig_path = p.with_suffix(p.suffix + ".sig")
    if not sig_path.exists():
        if ALLOW_UNSIGNED:
            print("[警告] 索引没有签名文件，--allow-unsigned 放行")
            return
        raise SystemExit(f"索引没有签名文件: {sig_path.name}（拒绝安装；如确需可加 --allow-unsigned）")
    sys.path.insert(0, str(Path(__file__).resolve().parent / "vendor"))
    try:
        import ed25519_verify
    except ImportError:
        raise SystemExit("缺少内置验签模块 tools/vendor/ed25519_verify.py")
    ok = ed25519_verify.verify(
        bytes.fromhex(sig_path.read_text(encoding="utf-8")),
        p.read_bytes(),
        bytes.fromhex(PUBLIC_KEY_HEX),
    )
    if not ok:
        raise SystemExit(f"索引签名验证失败: {p.name}（可能被篡改）")


def load_index(cfg: dict, source: str | None = None):
    src = source or _get(cfg, "install.source") or _get(cfg, "install.fallback_source")
    if not src:
        raise SystemExit("没有可用的索引源")
    p = Path(src)
    if not p.is_absolute():
        p = (HOME / src).resolve()
    if not p.exists():
        raise SystemExit(f"索引不存在: {p}")
    _verify_index(p)
    data = json.loads(p.read_text(encoding="utf-8"))
    versions = data.get("versions", [])
    for v in versions:
        v.setdefault("company", "HanJie")
        v.setdefault("install-for", [v.get("tag", "")])
        v.setdefault("run-for", v.get("install-for", []))
    return versions, p


class Tag:
    def __init__(self, raw: str, default_company="HanJie", platform_suffix="-64"):
        self.raw = raw.strip()
        plat = platform_suffix
        body = self.raw
        for p in ("-64", "-32", "-arm64"):
            if body.lower().endswith(p):
                plat, body = p, body[: -len(p)]
                break
        if "/" in body or "\\" in body:
            company, body = re.split(r"[/\\]", body, maxsplit=1)
        else:
            company = default_company
        self.company, self.tag, self.platform = company, body, plat

    def key(self):
        return f"{self.company}/{self.tag}{self.platform}"

    def __str__(self):
        return f"{self.company}/{self.tag}{self.platform}"


def match_tags(versions, tags: list[str], default_platform="-64"):
    if not tags:
        return list(versions)
    out = []
    for t in tags:
        want = Tag(t, platform_suffix=default_platform)
        for v in versions:
            names = {f"{v['company']}/{x}".lower() for x in v["install-for"]}
            names |= {x.lower() for x in v["install-for"]}
            if f"{want.company}/{want.tag}{want.platform}".lower() in names or \
               f"{want.tag}{want.platform}".lower() in names:
                out.append(v)
    uniq, seen = [], set()
    for v in out:
        if v["id"] not in seen:
            seen.add(v["id"])
            uniq.append(v)
    return uniq


# ---------------------------------------------------------------- 注册表
def _reg_path(cfg):
    return _get(cfg, "pep514_root") or r"HKEY_CURRENT_USER\Software\HanJie"


def register(cfg, entry, install_path: Path, dry: bool):
    import winreg
    base = _reg_path(cfg)
    hive_name, _, sub = base.partition("\\")
    hive = winreg.HKEY_CURRENT_USER if hive_name.upper().endswith("_USER") else winreg.HKEY_LOCAL_MACHINE
    key_path = f"{sub}\\{entry['company']}\\{entry['tag']}"
    if dry:
        print(f"  [演练] 注册表 {base}\\{entry['company']}\\{entry['tag']} InstallPath={install_path}")
        return
    with winreg.CreateKeyEx(hive, key_path, 0, winreg.KEY_WRITE) as k:
        winreg.SetValueEx(k, "InstallPath", 0, winreg.REG_SZ, str(install_path))
        winreg.SetValueEx(k, "DisplayName", 0, winreg.REG_SZ, entry.get("display-name", entry["tag"]))
        winreg.SetValueEx(k, "SysVersion", 0, winreg.REG_SZ, entry.get("sort-version", ""))


def installed(cfg):
    root = Path(_get(cfg, "install_dir") or ".")
    out = []
    if not root.exists():
        return out
    for company in root.iterdir():
        if not company.is_dir():
            continue
        for tag in company.iterdir():
            exe = tag / "tools" / "hj.py"
            if exe.exists():
                out.append({"company": company.name, "tag": tag.name, "path": tag})
    return out


# ---------------------------------------------------------------- 命令
def cmd_list(args, cfg):
    online = args.online or args.source
    versions, idx = load_index(cfg, args.source)
    rows = []
    if online:
        for v in match_tags(versions, args.tags, _get(cfg, "default_platform") or "-64"):
            rows.append([v["company"], v["tag"], v.get("sort-version", ""), v.get("display-name", ""), "可安装"])
    else:
        for it in installed(cfg):
            rows.append([it["company"], it["tag"], "", "", str(it["path"])])
    fmt = args.format or _get(cfg, "list.format") or "table"
    if fmt not in FORMATS:
        raise SystemExit(f"不支持的格式: {fmt}")
    if fmt == "json":
        print(json.dumps({"versions": rows}, ensure_ascii=False, indent=2))
    elif fmt == "jsonl":
        for r in rows:
            print(json.dumps(r, ensure_ascii=False))
    elif fmt == "csv":
        for r in rows:
            print(",".join(r))
    elif fmt == "exe":
        for r in rows:
            print(r[4])
    elif fmt == "prefix":
        for r in rows:
            print(r[4])
    else:
        if not rows:
            print(f"没有已安装的运行时（索引：{idx}）")
            return 0
        widths = [max(len(str(r[i])) for r in rows + [["公司", "标签", "版本", "名称", "位置"]]) for i in range(5)]
        for r in [["公司", "标签", "版本", "名称", "位置"]] + rows:
            print("  ".join(str(c).ljust(widths[i]) for i, c in enumerate(r)))
    return 0


def cmd_install(args, cfg):
    versions, idx = load_index(cfg, args.source)
    picks = match_tags(versions, args.tags, _get(cfg, "default_platform") or "-64")
    if not picks:
        raise SystemExit(f"索引里没有匹配的标签: {' '.join(args.tags) or '<空>'}")
    if not args.tags and (_get(cfg, "default_tag") or ""):
        picks = match_tags(versions, [_get(cfg, "default_tag")])
    root = Path(_get(cfg, "install_dir"))
    for v in picks:
        target = Path(args.target) if args.target else root / v["company"] / v["tag"]
        print(f"[安装] {v['company']}/{v['tag']} → {target}")
        if args.dry_run:
            print("  [演练] 不写盘")
            continue
        zip_path = Path(v["url"])
        if not zip_path.is_absolute():
            zip_path = (idx.parent / v["url"]).resolve()
        if not zip_path.exists():
            raise SystemExit(f"缺少安装包: {zip_path}")
        digest = hashlib.sha256(zip_path.read_bytes()).hexdigest()
        if v.get("hash", {}).get("sha256") and digest != v["hash"]["sha256"]:
            raise SystemExit(f"哈希不符: {zip_path}")
        if target.exists():
            shutil.rmtree(target)
        # 先解到临时目录再改名：避免「解压到一半就被启动」的半成品状态
        tmp = target.with_name(target.name + ".tmp")
        if tmp.exists():
            shutil.rmtree(tmp)
        tmp.mkdir(parents=True)
        with zipfile.ZipFile(zip_path) as z:
            z.extractall(tmp)
            # 逐文件读一遍并核对 CRC：既校验完整性，又把新文件从「杀毒扫描中」的状态推过去
            import zlib

            bad = []
            for info in z.infolist():
                if info.is_dir():
                    continue
                fp = tmp / info.filename
                try:
                    data = fp.read_bytes()
                    if len(data) != info.file_size or zlib.crc32(data) & 0xFFFFFFFF != info.CRC:
                        bad.append(info.filename)
                except OSError:
                    bad.append(info.filename)
            if bad:
                shutil.rmtree(tmp, ignore_errors=True)
                raise SystemExit(f"安装校验失败（{len(bad)} 个文件不完整，例：{bad[:3]}），请重试")
            checked = len([i for i in z.infolist() if not i.is_dir()])
        tmp.rename(target)
        print(f"  已校验 {checked} 个文件（CRC 全对）")
        register(cfg, v, target, dry=not args.register)
        gdir = Path(_get(cfg, "global_dir"))
        gdir.mkdir(parents=True, exist_ok=True)
        for a in v.get("alias", []):
            p = gdir / a["name"]
            p.write_text(f'@echo off\r\n"{sys.executable}" "{(target / "tools" / "hj.py").as_posix()}" %*\r\n',
                         encoding="utf-8")
        print(f"  已注册 {len(v.get('alias', []))} 个全局别名到 {gdir}")
    return 0


def cmd_uninstall(args, cfg):
    if args.purge:
        for it in installed(cfg):
            shutil.rmtree(it["path"], ignore_errors=True)
            print(f"[卸载] {it['company']}/{it['tag']}")
        cache = Path(_get(cfg, "download_dir") or "")
        if cache.exists():
            shutil.rmtree(cache, ignore_errors=True)
        return 0
    versions = []
    for t in args.tags:
        want = Tag(t)
        hit = None
        for it in installed(cfg):
            if it["company"].lower() == want.company.lower() and it["tag"] in (want.tag, want.tag + want.platform):
                hit = it
                break
        if hit:
            versions.append(hit)
        else:
            versions.append({"company": want.company, "tag": want.tag, "path": Path(_get(cfg, "install_dir")) / want.company / want.tag})
    root = Path(_get(cfg, "install_dir"))
    for v in versions:
        p = v.get("path") or (root / v["company"] / v["tag"])
        if p.exists():
            shutil.rmtree(p)
            print(f"[卸载] {v['company']}/{v['tag']}")
        else:
            print(f"[跳过] 未安装: {v['company']}/{v['tag']}")
    return 0


def _find_runtime(cfg, tag: str | None):
    items = installed(cfg)
    if tag:
        want = Tag(tag)
        for it in items:
            if it["company"].lower() == want.company.lower() and it["tag"] in (want.tag, want.tag + want.platform):
                return it["path"]
        return None
    return items[-1]["path"] if items else None


def _resolve_runtime(cfg, tag: str | None) -> Path:
    rt = _find_runtime(cfg, tag)
    if rt is None:
        if tag:
            raise SystemExit(f"没有已安装的运行时: {tag}")
        raise SystemExit("没有已安装的运行时；先 hj install 1.0")
    return rt


def cmd_exec(args, cfg):
    tag, rest = args.tag, list(args.rest or [])
    rt = _find_runtime(cfg, tag) if tag else None
    if rt is None:
        # 第一个参数不是标签，就当成「启动默认运行时 + 该参数」
        if tag:
            rest, tag = [tag] + rest, None
        rt = _resolve_runtime(cfg, None)
    # 与 pymanager「直接跑脚本」对齐：给一个汉界文件就等价于 hj run 它
    RUNNABLE = (".hj", ".hanjie", ".hjm", ".bin", ".hjz", ".hjw", ".hjzw")
    if rest and rest[0].lower().endswith(RUNNABLE):
        rest = ["run"] + rest
    cmd = [sys.executable, str(rt / "tools" / "hj.py"), *rest]
    os.execv(sys.executable, cmd)


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)

    # 全局选项可以出现在任意位置（与 py 的行为一致），先摘出来
    profile = cfg_path = None
    cleaned = []
    i = 0
    while i < len(argv):
        a = argv[i]
        if a == "--profile" and i + 1 < len(argv):
            profile, i = argv[i + 1], i + 2
            continue
        if a.startswith("--profile="):
            profile, i = a.split("=", 1)[1], i + 1
            continue
        if a == "--config" and i + 1 < len(argv):
            cfg_path, i = argv[i + 1], i + 2
            continue
        if a.startswith("--config="):
            cfg_path, i = a.split("=", 1)[1], i + 1
            continue
        cleaned.append(a)
        i += 1
    cfg = load_config(Path(profile).resolve() if profile else None, cfg_path)
    rest = cleaned

    # 兼容 py -V:<tag> 的写法
    tag_opt = None
    if rest and rest[0].startswith("-V:"):
        tag_opt = rest[0][3:]
        rest = rest[1:]

    if not rest:
        print(__doc__)
        return 0
    sub, args = rest[0], rest[1:]
    if sub in ("help", "-h", "--help", "/?"):
        print(__doc__)
        return 0
    if sub == "list":
        p = argparse.ArgumentParser()
        p.add_argument("-f", "--format")
        p.add_argument("--online", action="store_true")
        p.add_argument("-s", "--source")
        p.add_argument("--allow-unsigned", action="store_true", help="允许无签名索引（默认拒绝）")
        p.add_argument("tags", nargs="*")
        return cmd_list(p.parse_args(args), cfg)
    if sub == "install":
        p = argparse.ArgumentParser()
        p.add_argument("-s", "--source")
        p.add_argument("-t", "--target")
        p.add_argument("--dry-run", action="store_true")
        p.add_argument("--register", action="store_true", help="真的写注册表")
        p.add_argument("--allow-unsigned", action="store_true", help="允许无签名索引（默认拒绝）")
        p.add_argument("tags", nargs="*")
        return cmd_install(p.parse_args(args), cfg)
    if sub == "uninstall":
        p = argparse.ArgumentParser()
        p.add_argument("-y", "--yes", action="store_true")
        p.add_argument("--purge", action="store_true")
        p.add_argument("tags", nargs="*")
        return cmd_uninstall(p.parse_args(args), cfg)
    if sub == "exec":
        p = argparse.ArgumentParser()
        p.add_argument("tag", nargs="?")
        p.add_argument("rest", nargs=argparse.REMAINDER)
        ns = p.parse_args(args)
        rest_args = [x for x in (ns.rest or []) if x != "--"]
        return cmd_exec(argparse.Namespace(tag=ns.tag, rest=rest_args), cfg)
    # 其余情况：当成「启动默认运行时 + 参数」处理
    return cmd_exec(argparse.Namespace(tag=tag_opt, rest=rest), cfg)


if __name__ == "__main__":
    sys.exit(main())
