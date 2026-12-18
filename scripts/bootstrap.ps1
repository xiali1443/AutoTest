$ErrorActionPreference = "Stop"
Set-Location (Join-Path $PSScriptRoot "..")
if (!(Test-Path ".venv/Scripts/python.exe")) {
    python -m venv .venv
    if ($LASTEXITCODE -ne 0) { throw "Python 虚拟环境创建失败" }
}
& .venv/Scripts/python.exe -m pip install -r backend/requirements.txt -r engine/requirements.txt -r backend/requirements-dev.txt -r engine/requirements-dev.txt
if ($LASTEXITCODE -ne 0) { throw "Python 依赖安装失败" }
Push-Location frontend
try {
    npm.cmd ci
    if ($LASTEXITCODE -ne 0) { throw "Node 依赖安装失败" }
} finally { Pop-Location }
Write-Host "依赖安装完成。执行 .\scripts\run-local.ps1"
