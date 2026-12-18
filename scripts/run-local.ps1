[CmdletBinding()]
param(
    [ValidateRange(1,65535)][int]$ApiPort = 8000,
    [ValidateRange(1,65535)][int]$WebPort = 5173,
    [switch]$SmokeTest
)

$ErrorActionPreference = "Stop"
$root = (Resolve-Path -LiteralPath (Join-Path $PSScriptRoot "..")).Path
$python = Join-Path $root ".venv\Scripts\python.exe"
if (!(Test-Path -LiteralPath $python -PathType Leaf) -or
    !(Test-Path -LiteralPath (Join-Path $root "frontend\node_modules\vite\bin\vite.js") -PathType Leaf)) {
    throw "请先运行 .\scripts\bootstrap.ps1。"
}
if ($ApiPort -eq $WebPort) { throw "API 端口和前端端口必须不同。" }
Set-Location -LiteralPath $root
$argsList = @("-B", (Join-Path $PSScriptRoot "run_local.py"), "--api-port", "$ApiPort", "--web-port", "$WebPort")
if ($SmokeTest) { $argsList += "--smoke" }
& $python @argsList
if ($LASTEXITCODE -ne 0) { throw "AutoTest 启动或关闭失败（退出码 $LASTEXITCODE）。请查看上方诊断。" }
