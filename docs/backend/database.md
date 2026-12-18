# 持久化数据与关系

采用 SQLAlchemy declarative models，使用 UTC ISO-8601 字符串保存时间、字符串业务 ID、JSON 保存步骤与执行快照。运行结果是实际引擎执行产生的独立记录，不在查询接口生成随机结果。

```mermaid
erDiagram
  USERS ||--o{ MEMBERSHIPS : joins
  PROJECTS ||--o{ MEMBERSHIPS : contains
  PROJECTS ||--o{ CASES : owns
  CASES ||--o{ CASE_REVISIONS : versions
  PROJECTS ||--o{ DEVICES : owns
  DEVICES ||--o{ RESERVATIONS : booked
  USERS ||--o{ RESERVATIONS : books
  PROJECTS ||--o{ RUNS : owns
  USERS ||--o{ RUNS : creates
  DEVICES ||--o{ RUNS : executes
  RUNS ||--o{ RESULTS : produces
  RUNS ||--o{ RUN_LOGS : records
  DEVICES ||--o{ TELEMETRY : samples
  PROJECTS ||--o{ DEFECTS : tracks
  RUNS o|--o{ DEFECTS : references
  USERS ||--o{ AUDIT : writes
```

| 表 | 核心字段/约束 |
| --- | --- |
| users | id、username unique、role、PBKDF2 带 salt 密码哈希 |
| projects, memberships | 测试项目及版本/模块 JSON，(user_id, project_id) 复合主键 |
| cases | 名称、模块、优先级、前置条件、步骤、展示预期、script_ref 注册 ID、version/active |
| case_revisions | (case_id, version) 复合主键；历史快照 |
| devices | 虚拟设备项目/状态、心跳、faults、active_run_id 资源锁 |
| reservations | 设备、用户、开始/结束时间 |
| runs | 项目/设备/创建人关联，case_ids + snapshots、faults、状态、进度、通过/失败计数、定时/超时/重试、(creator_id,idempotency_key) 唯一约束 |
| results | run_id 索引；业务 case_id、状态、引擎预期/实际、耗时及日志 |
| run_logs | run_id 索引，时间、级别、message、case_id |
| defects | 项目范围隔离，关联运行/用例、严重度、流转状态、负责人、复测 run IDs |
| telemetry | device_id 索引，timestamp 索引，模拟信号和虚拟 CAN JSON；每设备按约 600 条窗口定期清理 |
| audit | 用户、action、entity_id、timestamp、details；不保存密码和 token |

数据库 schema 来源为 `backend/app/models/entities.py`；迁移在 `backend/alembic/versions`。
