# 对照 Python Install Manager 审察「汉界」

审查对象：`python-manager-26.4.msix`（Python Install Manager / PyManager，Python Software Foundation）
审察对象：汉界 V1.0
日期：2026-11-23　｜　性质：结构对标与缺口审计，不改动登记材料

---

## 1 包解剖（实测）

| 项 | 值 |
|---|---|
| 文件 | `python-manager-26.4.msix`，100,896,559 字节，52 个条目 |
| 身份 | `PythonSoftwareFoundation.PythonManager`，`26.4.240.0`，发布者 `CN=Python Software Foundation, O=…, L=Beaverton, S=Oregon, C=US` |
| 最低系统 | Windows.Desktop 10.0.19044，测试到 10.0.26100 |
| 能力 | `runFullTrust` + `unvirtualizedResources`（关闭注册表/文件系统虚拟化） |
| 应用数 | **10 个** Application（管理器、windowed、py/python/python3/pyw/pythonw…） |
| 执行别名 | `py.exe` `pyw.exe` `python.exe` `python3.exe` `pythonw.exe` `pythonw3.exe` `pymanager.exe` `py-manager.exe` `pywmanager.exe` `pyw-manager.exe` |
| 文件关联 | `.py` `.pyc` `.pyd` `.pyz` `.pyw` `.pyzw`（含 `AlwaysUnsafe` 标记与 ShellNew 模板） |
| 外壳集成 | COM 服务器 `pyshellext.exe`（CLSID `C7E29CB0-9691-4DE8-B72B-6719DDC0B4A1`，右键 Edit in IDLE） |
| 自动更新 | `pymanager.appinstaller`：`OnLaunch HoursBetweenUpdateChecks=24`、`ForceUpdateFromAnyVersion` |
| 内置负载 | `bundled/pythoncore-3.15-64.zip`（45 MB）、`…-arm64.zip`（44 MB）、`bundled/fallback-index.json` |
| 运行时 | `runtime/python315.dll` + `python315.zip`（stub 与标准库）、`manage.cp315-win_amd64.pyd` |
| 模板 | `templates/launcher-{32,64,arm64}{,w}.exe`（生成每版本启动器的母版） |

`pymanager.json`（3190 字节）是**配置字典**，全部路径与开关都用 `%ENV%` 占位，运行时解析：

```
install.source=%PYTHON_MANAGER_SOURCE_URL%   install.fallback_source=./bundled/fallback-index.json
install_dir=%LocalAppData%\Python            global_dir=%LocalAppData%\Python\bin
pep514_root=HKEY_CURRENT_USER\Software\Python  registry_override_key=HKLM\Software\Policies\Python\PyManager
```

`fallback-index.json` 的单条版本记录字段：`schema / id / sort-version / company / tag / install-for / run-for / alias / display-name / executable / url / hash{sha256}`。

## 2 四维对比

### 2.1 结构（包与目录）

| 维度 | PyManager | 汉界 V1.0 | 判定 |
|---|---|---|---|
| 分发形态 | MSIX + MSI + Store + winget | 源码目录 / 自制 zip 包 | 缺「安装包」概念 |
| 清单 | AppxManifest（身份、能力、别名、关联、COM） | 无清单 | **缺** |
| 多版本共存 | `%LocalAppData%\Python\<公司>\<标签>` | 无（单一源码树） | **缺** |
| 配置层次 | 内置 → base → 用户 → 附加 → 注册表策略 → 命令行 | 无 | **缺** |
| 离线索引 | `bundled/fallback-index.json` + `--download` | 无 | **缺** |
| 模板 | 每架构 launcher 母版 | 无 | 缺 |

### 2.2 协议（与系统/其他工具的契约）

| 维度 | PyManager | 汉界 V1.0 | 判定 |
|---|---|---|---|
| 执行别名 | Windows App Execution Alias | 无 | **缺**（原型用 PATH + .cmd 脚本替代） |
| 文件关联 | 6 类扩展名 + ShellNew + 右键 | **已定义 6 类**（见下），关联脚本 `install.ps1 -Apply` 待开 | 部分 |
| 注册表契约 | PEP 514 `HKCU\Software\Python\<公司>\<标签>\InstallPath` | 无 | **缺**（原型已实现同构的 `HKCU\Software\HanJie\…`） |
| shebang | 虚拟命令 `/usr/bin/env <ALIAS>`、`shebang_templates` | 无 | **缺** |
| 索引签名 | `.cat` 目录签名 + Authenticode 根/发布者/EKU 三重约束 | 索引里只有 sha256 | **缺**（这是供应链安全的关键差） |
| 代理 | 系统代理 + `NO_PROXY/HTTP_PROXY/HTTPS_PROXY` | 无网络行为 | 不适用 |
| 虚拟环境 | `%VIRTUAL_ENV%` 优先于默认版本 | 无 | 缺 |

### 2.3 指令（命令行语义）

| 维度 | PyManager | 汉界 V1.0 | 判定 |
|---|---|---|---|
| 安装 | `py install <TAG>`（`--source/--force/--update/--dry-run/--refresh/--target`） | 无 | 原型已实现 `hj install` |
| 列举 | `py list [-f table\|json\|jsonl\|csv\|exe\|prefix] [--online] [--one] [--only-managed]` | 无 | 原型已实现（6 种格式） |
| 卸载 | `py uninstall <TAG>` / `--purge` | 无 | 原型已实现 |
| 启动 | `py [-V:<TAG>] [script]`、`py exec` | `python tools/hj.py <子命令>` | **缺「无参即启动」的兼容层**（原型已补） |
| 帮助 | `py help [cmd]`、`cmd -?` | `hj.py -h` | 部分 |
| 日志 | `logs_dir`，`-v/-vv`、`%PYMANAGER_DEBUG%` | 无 | 缺 |
| 标签匹配 | `[<公司>/]<标签>[-<平台>]`，含范围约束 `<` `<=` `>` `>=` | 无 | 原型已实现基础匹配（范围约束未实现） |

### 2.4 字典（配置键与数据模式）

| 维度 | PyManager | 汉界 V1.0 |
|---|---|---|
| 配置键 | 30+（`default_tag` `default_platform` `logs_dir` `automatic_install` `include_unmanaged` `shebang_can_run_anything` `shebang_templates` `install.source` `install_dir` `global_dir` `download_dir` `pep514_root` `start_folder` `source_settings` `base_config` `user_config` `additional_config` `registry_override_key`…） | 无配置 |
| 占位符解析 | `%VAR%`，解析不到即视为未设置 | 原型实现同样语义 |
| 路径基准 | 相对配置文件所在目录 | 原型同 |
| 索引字段 | 12 个（见 §1） | 原型照抄 12 个 |
| 标签语法 | 公司/标签/平台三段，版本段按数值比较 | 原型实现三段，未做版本段比较 |

## 3 查漏补缺（按优先级）

**P0（没有它就不算「可安装的软件」）**

1. 安装包与清单：至少要有一个可分发归档 + 一份「身份声明」（名称/版本/公司/入口/关联）。
2. 安装目录约定与多版本共存：`<install_dir>\<公司>\<标签>`。
3. 全局入口：别名目录 + PATH 指引；Windows 正式形态用 App Execution Alias。
4. 注册与卸载：PEP 514 同构的注册表项 + 干净的卸载路径。

**P1（与系统融为一体）**

5. 文件关联：六类扩展名已定稿（`.hj` 源码、`.hjm` 字节码、`.hjtw` 扩展模块、`.hjz` 可执行 ZIP、
   `.hjw` 无窗口脚本、`.hjzw` 无窗口 ZIP），与 Python 的 `.py/.pyc/.pyd/.pyz/.pyw/.pyzw` 一一对应；
   `install.ps1 -Apply` 会写入 `HKCU\Software\Classes`。
6. shebang：让 `#! /usr/bin/hanjie` 在 Windows 上可用（Unix 上天然可用）。
7. 日志：`logs_dir`，`-v/-vv` 分级。
8. `list --one` 与标签范围约束，保证脚本可稳定选版本。

**P2（供应链与运维）**

9. 索引签名：`.cat` + 根证书/发布者/EKU 约束——PyManager 26.2 起就有，汉界的索引目前只有一个 sha256，防不了「来源被换掉」。
10. 自动更新：appinstaller 的 `OnLaunch` 语义。
11. 代理与离线安装：`--download` 生成离线索引。
12. 本地化：`Resources` 语言列表（汉界当前只有中文，反而简单）。

## 4 等价可执行包（已落地原型）

产物：`build/dist/汉界-V1.0/`，结构与 PyManager 一一对应：

| PyManager | 汉界包 |
|---|---|
| `AppxManifest.xml` | `hj-manager.json`（身份/入口/配置字典） |
| `bundled/fallback-index.json` | `bundled/index.json`（12 字段 + sha256） |
| `bundled/pythoncore-*.zip` | `bundled/hanjie-1.0-64-1.0.0.zip`（140 文件 / 41.3 MB，含随附字体） |
| `py.exe` / `py manage` | `hj.cmd` → `hj_manager.py` |
| `%LocalAppData%\Python\<公司>\<标签>` | `%LocalAppData%\HanJie\<公司>\<标签>` |
| `HKCU\Software\Python\...\InstallPath` | `HKCU\Software\HanJie\...\InstallPath`（同构） |
| `templates/launcher-*.exe` | `templates/`（预留，真编译时放 `hj.exe`） |

实测记录（全部在本机跑通，注册表测试键已清理）：

```
$ hj list --online
公司      标签      版本     名称        位置
HanJie  1.0-64  1.0.0  汉界 1.0.0  可安装

$ hj install --profile build\profile --register
[安装] HanJie/1.0-64 → …\build\profile\Python\HanJie\1.0-64
  已注册 3 个全局别名到 …\build\profile\Python\bin

$ hj exec --profile build\profile -- tests\cases\a_square.hj
25

$ hj exec 1.0-64 --profile build\profile -- tests\cases\d_ifelse.hj
1

$ hj exec --profile build\profile -- build tests\cases\a_square.hj -o build\profile\a
[编译] a_square.hj → 31 条指令（宽形式 0 条），0 条字符串
```

## 5 结论

- **结构性缺口是「产品化」，不是「语言本身」**：汉界的编译器、字节码、词典、编码表都已成型，
  缺的是「装得上、找得到、能多版本共存、能被系统认得」这一层。这一层恰好是 PyManager 的全部价值所在，
  也对得上它 100 MB 的体量——其中 89 MB 是运行时负载，真正的管理器只有 300 KB。
- **最该抄的三件事**：配置字典的 `%ENV%` 占位层次、索引的 12 字段 + 哈希（再加签名）、
  以及「无参即启动、有参即转发」的兼容层。这三样决定了工具能不能被脚本无痛调用。
- **最不该抄的一件事**：把安装器做成带界面的重资产。汉界目前 300 KB 级别的管理器就够，别往 MSIX 上堆。

## 6 未做与风险

1. **签名未实现**：本包索引只有 sha256，无 Authenticode 签名；正式分发前应补。
2. **别名是 .cmd 脚本**：非 App Execution Alias，PowerShell 里可用，CMD 里可用，但不如 PATH 别名自然；
   正式形态应编译 `hj.exe` 放进 `templates/`。
3. **文件关联已写好但未在本机开启**：`install.ps1 -Apply` 会把六类扩展名写进
   `HKCU\Software\Classes\HanJie.*`；本机没有执行，避免擅自改您的默认打开方式。shebang 仍未支持。
4. **标签匹配只做等值**：范围约束（`>=1.0`）未实现。
5. **测试全部在 `--profile` 沙盒里做**：安装目录、别名、注册表都重定向到 `build/profile`，
   测试完已删除 `HKCU\Software\HanJie` 测试键；未触碰真实用户配置。
6. **实测中遇到过一次偶发 `ModuleNotFoundError`**（安装完成后立即启动，报 `hj.codegen_hj` 找不到），
   当时包内文件齐全、重装即好。怀疑是解压与新文件被杀毒软件扫描的竞态。处置：安装改为「先解到
   `<target>.tmp` 再整体改名」，避免半成品被启动；改后连续 3 轮 install→exec→uninstall 全部返回 25，未再复现。
   若日后仍复现，应把启动前的完整性校验（文件数 + 哈希）加进 `exec`。

