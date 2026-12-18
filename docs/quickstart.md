# 本地快速启动

建议 Python 3.12、Node.js 22+、npm、Git。
解压源码后，命令行进入 AutoTest 根目录。

## Linux/macOS
```bash
bash scripts/bootstrap.sh
bash scripts/run-local.sh
```

## Windows PowerShell
```powershell
.\scripts\bootstrap.ps1
.\scripts\run-local.ps1
```
如果 Windows 禁止运行 PowerShell 脚本，可使用以下分终端方法（不必永久修改系统执行策略）。
```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r backend/requirements.txt -r engine/requirements.txt
$env:PYTHONPATH="$PWD\backend;$PWD"
.\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --log-level warning --no-access-log
```
另开一个终端，从根目录执行：
```powershell
cd frontend
npm.cmd ci
npm.cmd run dev
```

浏览器访问 http://localhost:5173；Swagger API 为 http://localhost:8000/docs。
演示登录 admin/admin123（仅本地）；测试者 tester/tester123，开发者 developer/developer123。
本地默认 real 类型执行引擎，SQLite 存储；所有车辆均为软件模拟。Mock 切换仅用于独立 UI 验证，不作为真实引擎验收。

## 常见问题
- 5173/8000 占用：先关闭自己已启动的相关服务，或调整后端端口、Vite 代理和启动参数。
- 首次运行数据库为空：按正常流程提交任务，报告统计由提交后的结果计算。
- 拒绝远程连接：开发服务默认绑定本机，不建议在公网开放演示账户。
- 依赖安装失败：确认 Python/Node 版本、网络及包源，保留完整日志。
