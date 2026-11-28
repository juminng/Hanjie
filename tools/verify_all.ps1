# 汉界本机验收：一条命令跑完五层检查。
#
#   1. 单元测试 —— 含 C 产物「真实编译 + 运行」、字形层提取与往返
#   2. C 产物五条离线条件（AST 往返 / 映射完整 / 纯 ASCII / 零初始化 / 全路径返回）
#   3. 黄金用例输出比对（HVM 执行结果 vs .expected）
#   4. 字形层依赖与数据链路（fontTools/ezdxf/Unihan/字体，tools\check_glyph_deps.py）
#   5. P4a 索引与导出闸门：索引与数据源一致、批量 SVG/DXF 导出后读回自证
#
# C 编译运行不再在本脚本里重复实现：它已经是测试的一部分，第 1 层就会跑到。
# 没有 C 编译器时那组测试明确跳过（打印原因），不伪装通过。
#
# 用法（Windows PowerShell 5.1 与 PowerShell 7 都能跑）：
#   powershell -ExecutionPolicy Bypass -File tools\verify_all.ps1
#   powershell -ExecutionPolicy Bypass -File tools\verify_all.ps1 -SkipTests
#   powershell -ExecutionPolicy Bypass -File tools\verify_all.ps1 -SkipExports   # 跳过第 5 层（慢）
#
# 退出码：0 全绿；1 有失败（可直接给 CI / 打包脚本用）。
#
# 说明：这里刻意不用 $ErrorActionPreference = "Stop"——Python 的 unittest 把结果写 stderr，
# 在 5.1 下会被当成终止错误。判定一律看 $LASTEXITCODE。

param(
    [switch]$SkipTests,
    [switch]$SkipExports,
    [string]$Python = ""
)

$env:PYTHONIOENCODING = "utf-8"
[Console]::OutputEncoding = [Text.Encoding]::UTF8

$root = Split-Path -Parent $PSScriptRoot
Push-Location $root

function Resolve-Python {
    param([string]$Hint)
    if ($Hint -and (Test-Path $Hint)) { return $Hint }
    if ($env:HJ_PY -and (Test-Path $env:HJ_PY)) { return $env:HJ_PY }
    $bundled = Join-Path $env:USERPROFILE ".dsh\dsh-runtimes\dsh-primary-runtime\dependencies\python\python.exe"
    if (Test-Path $bundled) { return $bundled }
    $cmd = Get-Command python -ErrorAction SilentlyContinue
    if ($cmd) { return $cmd.Source }
    throw "找不到 Python：请用 -Python 指定，或设置 HJ_PY"
}

$failures = 0
$py = Resolve-Python -Hint $Python
Write-Host "[环境] python = $py" -ForegroundColor DarkGray

$cc = (& $py tools\hj.py cc 2>$null)
if ($LASTEXITCODE -eq 0 -and $cc) {
    Write-Host "[环境] C 编译器 = $cc" -ForegroundColor DarkGray
} else {
    Write-Host "[环境] 未找到 C 编译器：编译运行测试会跳过（离线五条仍生效）" -ForegroundColor Yellow
}

if (-not $SkipTests) {
    Write-Host "`n== 1/5 单元测试 ==" -ForegroundColor Cyan
    & $py -m unittest discover -s tests -t tests
    if ($LASTEXITCODE -ne 0) {
        $failures++
        Write-Host "  -> 单元测试未通过" -ForegroundColor Red
    }
} else {
    Write-Host "`n== 1/5 单元测试（已跳过）==" -ForegroundColor Yellow
}

Write-Host "`n== 2/5 C 产物五条离线条件 ==" -ForegroundColor Cyan
& $py tools\hj.py verify-c "tests\cases\*.hj"
if ($LASTEXITCODE -ne 0) {
    $failures++
    Write-Host "  -> C 离线验收未通过" -ForegroundColor Red
}

Write-Host "`n== 3/5 黄金用例输出 ==" -ForegroundColor Cyan
$bad = 0
foreach ($case in Get-ChildItem "tests\cases\*.hj" | Sort-Object Name) {
    $expectedPath = $case.FullName -replace "\.hj$", ".expected"
    if (-not (Test-Path $expectedPath)) {
        Write-Host ("  FAIL  {0,-22} 缺少 .expected（不能当作通过）" -f $case.Name) -ForegroundColor Red
        $bad++
        continue
    }
    $expected = (Get-Content -Raw -Encoding UTF8 $expectedPath).TrimEnd("`r", "`n")
    $actual = ((& $py tools\hj.py run $case.FullName) -join "`n").TrimEnd("`r", "`n")
    if ($actual -eq $expected) {
        Write-Host ("  PASS  {0,-22} {1}" -f $case.Name, ($expected -replace "`n", "\n"))
    } else {
        Write-Host ("  FAIL  {0,-22} 期望 {1}，实际 {2}" -f $case.Name, ($expected -replace "`n", "\n"), ($actual -replace "`n", "\n")) -ForegroundColor Red
        $bad++
    }
}
if ($bad -gt 0) { $failures++ }

Write-Host "`n== 4/5 字形层依赖与数据链路 ==" -ForegroundColor Cyan
& $py tools\check_glyph_deps.py
if ($LASTEXITCODE -ne 0) {
    $failures++
    Write-Host "  -> 字形层依赖未通过" -ForegroundColor Red
}

if (-not $SkipExports) {
    Write-Host "`n== 5/5 索引与导出闸门 ==" -ForegroundColor Cyan

    Write-Host "  -- 索引与数据源一致性 --" -ForegroundColor DarkGray
    & $py tools\build_index.py --check
    if ($LASTEXITCODE -ne 0) {
        $failures++
        Write-Host "  -> 索引与数据源不一致（需重建 tools\build_index.py）" -ForegroundColor Red
    }

    $exportDir = Join-Path $root "build\verify-exports"
    New-Item -ItemType Directory -Force -Path $exportDir | Out-Null

    Write-Host "  -- 词典用字审计 --" -ForegroundColor DarkGray
    & $py tools\lex_glyph_audit.py
    if ($LASTEXITCODE -ne 0) {
        $failures++
        Write-Host "  -> 词典用字审计未通过" -ForegroundColor Red
    }

    Write-Host "  -- 抽样导出 + 读回自证（每级 60 字，快闸门）--" -ForegroundColor DarkGray
    foreach ($lv in 1, 2, 3) {
        $svg = Join-Path $exportDir "l$lv.svg"
        $dxf = Join-Path $exportDir "l$lv.dxf"
        & $py tools\hj.py glyph --level $lv --limit 60 --svg $svg | Out-Null
        if ($LASTEXITCODE -ne 0) {
            $failures++
            Write-Host ("  -> 第 {0} 级 SVG 导出失败" -f $lv) -ForegroundColor Red
            continue
        }
        & $py tools\verify_svg_export.py $svg
        if ($LASTEXITCODE -ne 0) {
            $failures++
            Write-Host ("  -> 第 {0} 级 SVG 读回自证未通过" -f $lv) -ForegroundColor Red
        }

        & $py tools\hj.py glyph --level $lv --limit 60 --dxf $dxf | Out-Null
        if ($LASTEXITCODE -ne 0) {
            $failures++
            Write-Host ("  -> 第 {0} 级 DXF 导出失败" -f $lv) -ForegroundColor Red
            continue
        }
        & $py tools\verify_dxf_export.py $dxf
        if ($LASTEXITCODE -ne 0) {
            $failures++
            Write-Host ("  -> 第 {0} 级 DXF 自证未通过" -f $lv) -ForegroundColor Red
        }
    }

    Write-Host "  -- 字体覆盖率 --" -ForegroundColor DarkGray
    & $py tools\glyph_coverage.py
    # 覆盖率是信息项：本机少字体不该判红，只要工具本身能跑
    if ($LASTEXITCODE -ne 0) {
        $failures++
        Write-Host "  -> 覆盖率报告执行失败" -ForegroundColor Red
    }
} else {
    Write-Host "`n== 5/5 索引与导出闸门（已跳过）==" -ForegroundColor Yellow
}

Pop-Location

Write-Host ""
if ($failures -eq 0) {
    Write-Host "全部通过" -ForegroundColor Green
    exit 0
}
Write-Host "$failures 组检查未通过" -ForegroundColor Red
exit 1
