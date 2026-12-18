[CmdletBinding()]
param(
    [string]$PythonExe,
    [switch]$UseSystemCa
)

$ErrorActionPreference = "Stop"
$root = (Resolve-Path -LiteralPath (Join-Path $PSScriptRoot "..")).Path

function Test-PythonCandidate([string]$Candidate) {
    if ([string]::IsNullOrWhiteSpace($Candidate)) { return $false }
    if ($Candidate -match '[\\/]Microsoft[\\/]WindowsApps[\\/]') { return $false }
    try {
        # Check the actual executable, not just whether "python" exists on PATH.
        $probe = & $Candidate -I -c 'import sys, venv, ensurepip; assert sys.version_info.major == 3 and sys.version_info.minor >= 11; print("AUTOTEST_PYTHON_OK")' 2>&1
        return ($LASTEXITCODE -eq 0 -and ($probe -join ' ') -match 'AUTOTEST_PYTHON_OK')
    } catch {
        return $false
    }
}

function Resolve-ProjectPython {
    if ($PythonExe) {
        $explicit = Get-Command -Name $PythonExe -CommandType Application -ErrorAction SilentlyContinue | Select-Object -First 1
        $candidate = if ($explicit) { $explicit.Source } else { $PythonExe }
        if (!(Test-PythonCandidate $candidate)) {
            throw "指定的 Python 不可用：$PythonExe。请选择能运行 Python 3.11+ 且包含 venv、ensurepip 的 python.exe，例如官方 Python 3.12。"
        }
        return $candidate
    }

    $candidates = [System.Collections.Generic.List[string]]::new()
    foreach ($name in @('python.exe','python3.exe')) {
        foreach ($cmd in @(Get-Command -Name $name -All -CommandType Application -ErrorAction SilentlyContinue)) {
            if ($cmd.Source) { $candidates.Add($cmd.Source) }
        }
    }
    # Standard CPython installer locations only, no recursive scan of user files.
    foreach ($version in @('312','313','311','314','315')) {
        if ($env:LOCALAPPDATA) { $candidates.Add((Join-Path $env:LOCALAPPDATA "Programs\Python\Python$version\python.exe")) }
        if ($env:ProgramFiles) { $candidates.Add((Join-Path $env:ProgramFiles "Python$version\python.exe")) }
    }
    $seen = [System.Collections.Generic.HashSet[string]]::new([System.StringComparer]::OrdinalIgnoreCase)
    foreach ($candidate in $candidates) {
        if ($seen.Add($candidate) -and (Test-Path -LiteralPath $candidate -PathType Leaf)) {
            if (Test-PythonCandidate $candidate) { return $candidate }
        }
    }
    throw "找不到可用的 Python 3.11+（需要 venv、ensurepip）。PATH 中的 Python 可能是损坏的 Anaconda 或商店别名。请安装官方 Python 3.12，或使用 .\scripts\bootstrap.ps1 -PythonExe 'C:\Path\To\python.exe'。不会修改系统 PATH。"
}

function Resolve-NodeAndNpm {
    $node = Get-Command node.exe -CommandType Application -ErrorAction SilentlyContinue | Select-Object -First 1
    $npm = Get-Command npm.cmd -CommandType Application -ErrorAction SilentlyContinue | Select-Object -First 1
    if (!$node -or !$npm) { throw "需要 Node.js 22+ 和 npm.cmd。请安装 Node.js 官方 LTS 后重新运行。" }
    $version = & $node.Source --version
    $nodeExit = $LASTEXITCODE
    $nodeVersion = [regex]::Match("$version", '^v(\d+)\.')
    if ($nodeExit -ne 0 -or !$nodeVersion.Success -or [int]$nodeVersion.Groups[1].Value -lt 22) {
        throw "Node.js 版本无效：$version，需要 Node.js 22+。"
    }
    & $npm.Source --version | Out-Null
    if ($LASTEXITCODE -ne 0) { throw "npm.cmd 无法运行，请修复 Node.js 安装。" }
    return $npm.Source
}

$oldNodeOptions = $env:NODE_OPTIONS
$oldNodeOptionsSet = Test-Path Env:NODE_OPTIONS
try {
    Set-Location -LiteralPath $root
    $npm = Resolve-NodeAndNpm
    $venvDir = Join-Path $root '.venv'
    $venvPython = Join-Path $venvDir 'Scripts\python.exe'
    if (Test-Path -LiteralPath $venvDir) {
        if (!(Test-Path -LiteralPath $venvPython -PathType Leaf) -or !(Test-PythonCandidate $venvPython)) {
            throw "已有 .venv 不完整或已失效，未删除或覆盖。请先将项目内 .venv 备份/移走，再重试 bootstrap.ps1。"
        }
        if ($PythonExe) {
            [void](Resolve-ProjectPython)
            Write-Host "已有虚拟环境可用；继续复用 .venv，不会覆盖原环境。"
        }
        Write-Host "复用 Python 虚拟环境：$venvPython"
    } else {
        $python = Resolve-ProjectPython
        Write-Host "已选用 Python：$python"
        & $python -m venv $venvDir
        if ($LASTEXITCODE -ne 0 -or !(Test-PythonCandidate $venvPython)) {
            throw "虚拟环境创建失败。不会自动删除残留 .venv；请检查上方错误并重新准备项目内环境。"
        }
    }

    & $venvPython -m pip install -r backend/requirements.txt -r engine/requirements.txt -r backend/requirements-dev.txt -r engine/requirements-dev.txt
    if ($LASTEXITCODE -ne 0) { throw "Python 依赖安装失败。请检查网络或包源；系统 Python 未被修改。" }
    & $venvPython -m pip check
    if ($LASTEXITCODE -ne 0) { throw "Python 虚拟环境依赖不一致。" }

    if ($UseSystemCa) { $env:NODE_OPTIONS = ("$oldNodeOptions --use-system-ca").Trim() }
    Push-Location -LiteralPath (Join-Path $root 'frontend')
    try {
        # Lockfile reproducibility; these declared deps do not need package
        # lifecycle scripts to compile. Suppress optional audit notifications.
        & $npm ci --ignore-scripts --no-audit --no-fund
        if ($LASTEXITCODE -ne 0) { throw "Node 依赖安装失败。请检查网络；如使用系统信任链，可加 -UseSystemCa。" }
    } finally { Pop-Location }
    Write-Host "依赖安装完成。执行 .\scripts\run-local.ps1"
} finally {
    if ($oldNodeOptionsSet) { $env:NODE_OPTIONS = $oldNodeOptions }
    else { Remove-Item Env:NODE_OPTIONS -ErrorAction SilentlyContinue }
}
