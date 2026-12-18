# 本地快速启动

建议 Python 3.12、Node.js 22+、npm、Git。
解压源码后，命令行进入 AutoTest 根目录。

## Linux/macOS
```bash
bash scripts/bootstrap.sh
bash scripts/run-local.sh
```

## Windows PowerShell（v0.3）
```powershell
pwsh -NoProfile -File scripts/bootstrap.ps1
pwsh -NoProfile -File scripts/run-local.ps1
```
脚本会先检查真正能运行 Python 3.11+（推荐 3.12）、venv 与 ensurepip 的解释器，以及 Node.js 22+、npm.cmd。若 PATH 中优先的 Anaconda 或商店别名不可用，会自动尝试其他 PATH 解释器及常见官方 Python 安装目录，不会修改全局 PATH。可以明确指定自己的 Python 路径：

```powershell
pwsh -NoProfile -File scripts/bootstrap.ps1 -PythonExe 'C:\Path\To\python.exe'
```

若已有 `.venv` 损坏，脚本不会擅自删除；应先备份或移走项目内该目录，重新执行安装。依赖安装隔离在项目 .venv 与 frontend/node_modules；遇 Node 企业证书链问题可加 `-UseSystemCa`（保持 TLS 校验，不关闭证书验证）。

启动会检查 API 与前端端口可用，服务仅监听本机；无需额外 cmd 窗口。按 Enter 或 Ctrl+C 会关闭本程序启动的服务并验证端口释放。可更改端口：

```powershell
pwsh -NoProfile -File scripts/run-local.ps1 -ApiPort 18000 -WebPort 15173
```

需要验证一键启动与关闭而不写入个人数据库时，使用临时 SQLite 的烟雾模式。它实际启动 API、Vite、同源代理，登录演示账号并读取真实注册用例目录，再关闭服务。

```powershell
pwsh -NoProfile -File scripts/run-local.ps1 -SmokeTest -ApiPort 18000 -WebPort 15173
```

若系统不允许 PowerShell 脚本执行，请不要永久降低全局执行策略；可按系统允许的方式运行本项目脚本，或使用独立终端手动运行 .venv/Scripts/python.exe 与 npm.cmd。

浏览器访问 http://localhost:5173；Swagger API 为 http://localhost:8000/docs。
演示登录 admin/admin123（仅本地）；测试者 tester/tester123，开发者 developer/developer123。
本地默认 real 类型执行引擎，SQLite 存储；所有车辆均为软件模拟。Mock 切换仅用于独立 UI 验证，不作为真实引擎验收。

## 常见问题
- 5173/8000 占用：用 -ApiPort / -WebPort 指定其他端口。启动器不会结束占用端口的其他应用。
- 首次运行数据库为空：按正常流程提交任务，报告统计由提交后的结果计算。
- 拒绝远程连接：开发服务默认绑定本机，不建议在公网开放演示账户。
- 依赖安装失败：确认 Python/Node 版本、网络及包源，保留完整日志。
