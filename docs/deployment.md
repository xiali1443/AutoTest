# 部署说明

## Docker Compose（本地演示）
安装 Docker Engine 或 Docker Desktop（含 Compose v2）。从根目录执行：

```shell
docker compose up --build -d
docker compose ps
docker compose logs -f
```

访问 http://localhost:8080；独立 API 文档 http://localhost:8000/docs。
后端数据持久化于 autotest-data 命名卷。停止服务用 `docker compose down`；不要使用 `down -v` 除非确认需要删除本地数据。

默认容器后端执行真实软件仿真、使用 SQLite 与本地任务运行器。Nginx 代理 /api 路径与 WebSocket 升级，其他路径使用 SPA 回退。浏览器仍连接同源，防止硬编码 API 主机。
这不是公网生产环境。若迁移生产需配置强密钥/密码、TLS、数据库迁移、备份、监控和认证审计，按后端实现评估 MySQL、Redis 和 Celery 支持。

## 验证
实际验证结果看 [acceptance.md](acceptance.md)。本地没有 Docker 时，不能声称容器镜像已实际构建/运行。

## 可选 MySQL 8 + Redis / Celery 演示拓扑

```shell
docker compose -f compose.yaml -f compose.distributed.yaml up --build -d
docker compose -f compose.yaml -f compose.distributed.yaml ps
```

可选配置将业务数据库切换到 MySQL，使用 Redis broker、Celery worker 和 beat 调度器。数据库/Redis 仅 Compose 私有网络可访问，内置密码只用于本地教学样例。与 SQLite 实例使用不同的数据卷，不自动迁移旧数据。此拓扑未在当前环境实际运行，不能作为已验证的生产部署或高可用保证；尤其要单独验证 worker 崩溃恢复、数据库迁移、并发锁与任务分发。

WebSocket 浏览器连接使用临时 JWT 查询参数。默认启动脚本降低 Uvicorn 日志级别、禁用访问日志；Nginx /api 访问日志关闭，以避免记录连接令牌。生产环境须改用适当的短期 WS 授权票据并确认所有反向代理、负载均衡和日志系统对敏感参数脱敏。
