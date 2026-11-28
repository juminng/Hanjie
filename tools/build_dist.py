"""组装「汉界」的可分发包（对标 pymanager 的结构）。

产物 build/dist/汉界-V1.0/：
    hj.cmd / hj_manager.py / hj-manager.json   入口与管理器
    bundled/index.json                         离线索引（字段照抄 pymanager）
    bundled/hanjie-1.0-64-1.0.0.zip            运行时包（源码 + 字体 + 数据）
    templates/                                 预留 launcher 目录（真编译时放 hj.exe）
    install.ps1 / uninstall.ps1                安装/卸载脚本
    README.md
"""
from __future__ import annotations

import hashlib
import json
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DIST_NAME = "汉界-V1.0"
DST = ROOT / "build" / "dist" / DIST_NAME
TAG = "1.0-64"
VERSION = "1.0.0"
COMPANY = "HanJie"

INCLUDE = ["src", "tools", "data", "spec", "docs", "tests"]
EXCLUDE_NAMES = {
    "softreg_build_docs.py", "softreg_build_audit.py", "softreg_build_compliance.py",
    "softreg_audit_probe.py", "softreg_audit_bytes.py", "softreg_audit_ctrl.py",
    "softreg_measure.py", "softreg_inventory.py", "softreg_count_breaks.py",
    "build_dist.py", "hj_manager.py",
}
SKIP_DIRS = {"__pycache__", ".git", "build", "dist"}


def collect_files():
    files = []
    for top in INCLUDE:
        base = ROOT / top
        if not base.exists():
            continue
        for p in sorted(base.rglob("*")):
            if p.is_dir():
                continue
            if any(part in SKIP_DIRS for part in p.parts):
                continue
            if p.name in EXCLUDE_NAMES:
                continue
            if p.suffix in (".pyc", ".ps1"):
                continue
            if p.stat().st_size > 30 * 1024 * 1024:  # 单个文件过大（如 PDF）跳过
                continue
            files.append(p)
    return files


def main():
    if DST.exists():
        import shutil
        shutil.rmtree(DST)
    (DST / "bundled").mkdir(parents=True)
    (DST / "templates").mkdir()
    (DST / "vendor").mkdir()
    # 验签模块随管理器分发（与 hj_manager.py 同目录）
    for src in (ROOT / "tools" / "vendor").glob("*.py"):
        (DST / "vendor" / src.name).write_text(
            src.read_text(encoding="utf-8"), encoding="utf-8")

    files = collect_files()
    zip_path = DST / "bundled" / f"hanjie-{TAG}-{VERSION}.zip"
    with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as z:
        for p in files:
            z.write(p, p.relative_to(ROOT).as_posix())
    digest = hashlib.sha256(zip_path.read_bytes()).hexdigest()
    print(f"运行时包 {zip_path.name}：{len(files)} 个文件，{zip_path.stat().st_size / 1048576:.1f} MB，sha256 {digest[:16]}…")

    index = {
        "schema": 1,
        "requires_signature": False,
        "versions": [{
            "schema": 1,
            "id": f"hanjie-{TAG}-{VERSION}",
            "sort-version": VERSION,
            "company": COMPANY,
            "tag": TAG,
            "install-for": [f"{VERSION}-64", TAG, "1-64", "1.0"],
            "run-for": [f"{VERSION}-64", TAG, "1-64", "1.0"],
            "alias": [
                {"target": "hj.cmd", "name": "hj.cmd"},
                {"target": "hj.cmd", "name": f"hj-{VERSION}.cmd"},
                {"target": "hj.cmd", "name": "hj-1.cmd"},
                {"target": "hjw.cmd", "name": "hjw.cmd", "windowed": 1},
            ],
            "display-name": f"汉界 {VERSION}",
            "executable": "hj.cmd",
            "url": zip_path.name,
            "hash": {"sha256": digest},
        }],
    }
    (DST / "bundled" / "index.json").write_text(
        json.dumps(index, ensure_ascii=False, indent=2), encoding="utf-8")

    config = {
        "install": {"source": "%HJ_MANAGER_SOURCE_URL%", "fallback_source": "./bundled/index.json"},
        "list": {"format": "%HJ_MANAGER_LIST_FORMAT%"},
        "registry_override_key": "HKEY_LOCAL_MACHINE\\Software\\Policies\\HanJie\\Manager",
        "confirm": "%HJ_MANAGER_CONFIRM%",
        "automatic_install": "%HJ_MANAGER_AUTOMATIC_INSTALL%",
        "include_unmanaged": "%HJ_MANAGER_INCLUDE_UNMANAGED%",
        "install_dir": "%LocalAppData%\\HanJie",
        "download_dir": "%LocalAppData%\\HanJie\\_cache",
        "global_dir": "%LocalAppData%\\HanJie\\bin",
        "bundled_dir": "./bundled",
        "logs_dir": "%HJ_MANAGER_LOGS%",
        "default_tag": "%HJ_MANAGER_DEFAULT%",
        "default_platform": "%HJ_MANAGER_DEFAULT_PLATFORM%",
        "user_config": "%AppData%\\HanJie\\Manager.json",
        "additional_config": "%HJ_MANAGER_CONFIG%",
        "pep514_root": "HKEY_CURRENT_USER\\Software\\HanJie",
        "start_folder": "HanJie",
        "launcher_exe": "./templates/hj.exe",
        "shebang_templates": {
            "/usr/bin/hanjie": "hj", "/usr/bin/hj": "hj",
            "/usr/local/bin/hanjie": "hj", "/usr/local/bin/hj": "hj",
        },
    }
    (DST / "hj-manager.json").write_text(json.dumps(config, ensure_ascii=False, indent=2), encoding="utf-8")

    (DST / "hj_manager.py").write_text(
        (ROOT / "tools" / "hj_manager.py").read_text(encoding="utf-8"), encoding="utf-8")

    (DST / "hj.cmd").write_text(
        "@echo off\r\n"
        "setlocal\r\n"
        "if not defined HJ_PY set \"HJ_PY=python\"\r\n"
        "\"%HJ_PY%\" \"%~dp0hj_manager.py\" %*\r\n", encoding="utf-8")

    # 无控制台版本：优先 pythonw.exe（存在则用它，没控制台窗口）
    (DST / "hjw.cmd").write_text(
        "@echo off\r\n"
        "setlocal\r\n"
        "set \"HJW=pythonw\"\r\n"
        "where pythonw >nul 2>nul || set \"HJW=python\"\r\n"
        "%HJW% \"%~dp0hj_manager.py\" %*\r\n", encoding="utf-8")

    (DST / "install.ps1").write_text(
        "# 汉界 V1.0 安装（对标 pymanager 的安装语义）\n"
        "# 默认只演练；加 -Apply 才真正写安装目录、注册表与文件关联\n"
        "param([switch]$Apply, [string]$Profile)\n"
        "$ErrorActionPreference = 'Stop'\n"
        "$here = Split-Path -Parent $MyInvocation.MyCommand.Path\n"
        "$a = @('install', '--source', (Join-Path $here 'bundled/index.json'))\n"
        "if (-not $Apply) { $a += '--dry-run' }\n"
        "else { $a += '--register' }\n"
        "if ($Profile) { $a += @('--profile', $Profile) }\n"
        "& python (Join-Path $here 'hj_manager.py') @a\n"
        "if ($Apply) {\n"
        "  # 六类文件关联（每用户 Classes）\n"
        "  $types = @{ '.hj'='HanJie.Source'; '.hjm'='HanJie.Bytecode'; '.hjtw'='HanJie.Extension';\n"
        "              '.hjz'='HanJie.App'; '.hjw'='HanJie.Windowed'; '.hjzw'='HanJie.AppWindowed' }\n"
        "  $verbs = @{ 'HanJie.Source'=$here+'\\hj.cmd run \"%1\"'; 'HanJie.Bytecode'=$here+'\\hj.cmd run \"%1\"';\n"
        "              'HanJie.App'=$here+'\\hj.cmd run \"%1\"'; 'HanJie.Windowed'=$here+'\\hjw.cmd run \"%1\"';\n"
        "              'HanJie.AppWindowed'=$here+'\\hjw.cmd run \"%1\"'; 'HanJie.Extension'=$here+'\\hj.cmd help' }\n"
        "  foreach ($ext in $types.Keys) {\n"
        "    New-Item -Path \"HKCU:\\Software\\Classes\\$ext\" -Force | Out-Null\n"
        "    Set-ItemProperty -Path \"HKCU:\\Software\\Classes\\$ext\" -Name '(Default)' -Value $types[$ext]\n"
        "  }\n"
        "  foreach ($t in $verbs.Keys) {\n"
        "    New-Item -Path \"HKCU:\\Software\\Classes\\$t\\shell\\open\\command\" -Force | Out-Null\n"
        "    Set-ItemProperty -Path \"HKCU:\\Software\\Classes\\$t\\shell\\open\\command\" -Name '(Default)' -Value $verbs[$t]\n"
        "  }\n"
        "  Write-Host '已写入六类文件关联（HKCU\\Software\\Classes）。'\n"
        "}\n"
        "Write-Host '提示：把 %LocalAppData%\\HanJie\\bin 加入 PATH 后，hj 命令即可全局使用。'\n",
        encoding="utf-8")

    (DST / "uninstall.ps1").write_text(
        "param([switch]$Purge, [string]$Profile)\n"
        "$here = Split-Path -Parent $MyInvocation.MyCommand.Path\n"
        "$a = @('uninstall')\n"
        "if ($Purge) { $a += '--purge' } else { $a += '1.0' }\n"
        "if ($Profile) { $a += @('--profile', $Profile) }\n"
        "& python (Join-Path $here 'hj_manager.py') @a\n", encoding="utf-8")

    (DST / "README.md").write_text(
        f"# {DIST_NAME} 可分发包\n\n"
        "结构与 Python Install Manager 对齐：索引（bundled/index.json）、配置层次（hj-manager.json）、"
        "安装目录（%LocalAppData%\\HanJie）、全局别名（bin/）、PEP 514 风格注册表。\n\n"
        "## 文件类型\n\n"
        "| 扩展名 | 含义 | Python 对应 |\n|---|---|---|\n"
        "| `.hj` | 源码 | .py |\n"
        "| `.hjm` | 编译后的字节码 | .pyc |\n"
        "| `.hjtw` | 扩展模块（Windows，预留） | .pyd |\n"
        "| `.hjz` | 程序+依赖的可执行 ZIP | .pyz |\n"
        "| `.hjw` | 无控制台窗口脚本（Windows） | .pyw |\n"
        "| `.hjzw` | 可执行 ZIP 的无窗口版本 | .pyzw |\n\n"
        "`install.ps1 -Apply` 会把六类扩展名写入 `HKCU\\Software\\Classes`（默认只演练，不改系统）。\n\n"
        "## 试用（不写盘、不写注册表）\n\n"
        "```\npython hj_manager.py list --online\n"
        "python hj_manager.py install --dry-run --profile build/profile\n"
        "python hj_manager.py install --profile build/profile --register\n"
        "python hj_manager.py exec --profile build/profile -- tests/cases/a_square.hj\n"
        "python hj_manager.py exec --profile build/profile -- app.hjz\n```\n\n"
        "## 正式安装\n\n"
        "```\npowershell -ExecutionPolicy Bypass -File install.ps1 -Apply\n```\n", encoding="utf-8")

    print("完成：", DST)
    for p in sorted(DST.rglob("*")):
        if p.is_file():
            print(f"  {p.relative_to(DST)}  {p.stat().st_size}")


if __name__ == "__main__":
    main()
