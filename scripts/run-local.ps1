$ErrorActionPreference = "Stop"
$root = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path
Set-Location $root
$python = Join-Path $root ".venv/Scripts/python.exe"
if (!(Test-Path $python) -or !(Test-Path (Join-Path $root "frontend/node_modules"))) { throw "请先运行 .\scripts\bootstrap.ps1" }
$env:PYTHONPATH = "$root\backend;$root"
if (!$env:AUTOTEST_DEMO) { $env:AUTOTEST_DEMO = "1" }
if (!$env:ENGINE_MODE) { $env:ENGINE_MODE = "real" }
if (!$env:QUEUE_MODE) { $env:QUEUE_MODE = "local" }
if (!$env:VITE_PROXY_TARGET) { $env:VITE_PROXY_TARGET = "http://127.0.0.1:8000" }
$server = $null
$web = $null
try {
    $server = Start-Process -FilePath $python -ArgumentList @("-m","uvicorn","app.main:app","--host","127.0.0.1","--port","8000","--log-level","warning","--no-access-log") -WorkingDirectory $root -PassThru
    $web = Start-Process -FilePath "cmd.exe" -ArgumentList @("/k","npm.cmd run dev -- --host 127.0.0.1 --port 5173") -WorkingDirectory (Join-Path $root "frontend") -PassThru
    Write-Host "访问 http://localhost:5173；API: http://localhost:8000/docs。按 Enter 停止服务。"
    Read-Host | Out-Null
} finally {
    if ($web -and !$web.HasExited) { & taskkill /PID $web.Id /T /F | Out-Null }
    if ($server -and !$server.HasExited) { Stop-Process -Id $server.Id }
}
