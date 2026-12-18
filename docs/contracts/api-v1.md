# 公共 HTTP / WebSocket 契约 v1

## 基础约定
- 基础路径 `/api/v1`，JSON UTF-8，时间为 UTC ISO-8601，ID 全部 string，字段 snake_case。
- 列表 `{"items":[],"total":0,"page":1,"page_size":20}`，查询参数 page/page_size，默认排序按业务语义。
- HTTP 200/201/204；401 未认证、403 权限不足、404 不存在、409 资源冲突、422 不合法。错误详情可为 FastAPI 标准 detail。
- `Authorization: Bearer <token>`；本地演示用户 admin/admin123, tester/tester123, developer/developer123。
- 所有设备、故障和遥测为虚拟教学数据。不能通过 API 上传或执行任意脚本/命令。

## 路由与载荷

| Method | Path (相对基础路径) | 功能 / 响应 |
|---|---|---|
| GET | /health | 存活接口；也可位于 /health |
| POST | /auth/login | body username,password；返回 access_token, token_type='bearer',user |
| GET | /auth/me | User |
| GET | /projects | Page<Project> |
| GET | /dashboard | Dashboard |
| GET | /cases | Page<Case>；支持筛选 |
| POST | /cases | CreateCase |
| GET/PATCH/DELETE | /cases/{case_id} | 查询/更新/删除 |
| GET | /devices | Page<Device> |
| GET | /runs | Page<Run> |
| POST | /runs | CreateRun |
| GET | /runs/{run_id} | Run |
| POST | /runs/{run_id}/cancel | 请求取消 |
| POST | /runs/{run_id}/retry | 重新创建任务 |
| GET | /runs/{run_id}/results | 报告结果列表 |
| GET | /runs/{run_id}/logs | 日志列表 |
| GET | /runs/{run_id}/report | HTML；format=json/csv 可选 |
| GET | /telemetry | 当前状态 Telemetry |
| GET | /telemetry/history | 历史列表 |
| POST | /faults | {faults:string[]}，空数组清除故障 |
| GET/POST | /defects | Page<Defect> / CreateDefect |
| GET/PATCH | /defects/{defect_id} | 查询/更新缺陷 |

### User
```json
{"id":"admin","username":"admin","display_name":"管理员","role":"admin"}
```
role: admin / tester / developer；后端验证授权，前端只据此呈现操作，不应代替服务端授权。

### Case
```json
{"id":"case-001","name":"蓝牙连接校验","module":"cockpit","priority":"high","preconditions":"虚拟车辆在线","steps":["连接蓝牙","读取连接状态"],"expected":"已连接","script_ref":"registered_bluetooth_case_id","description":"示例；script_ref 必须替换为引擎实际注册 ID"}
```
CreateCase 不包含 id，后端生成；script_ref 必须引用 engine.list_cases() 实际枚举。用户可维护显示名称、预期、步骤等元数据，但不得更改引擎断言的实际规则或运行任意代码。删除被历史任务引用用例应受约束或软删除。

### Run
```json
{"id":"run-001","name":"座舱回归","device_id":"virtual-001","case_ids":["case-001"],"status":"running","progress":50,"total":2,"passed":1,"failed":0,"created_at":"2026-01-01T00:00:00Z","started_at":"2026-01-01T00:00:01Z","finished_at":null,"faults":[]}
```
CreateRun = {name,device_id,case_ids,faults?:string[]}；faults 是请求执行场景的虚拟故障列表。POST 可返回已创建 Run；允许异步开始。Run status queued / running / passed / failed / cancelled / error；progress 0..100。CaseResult status passed / failed / cancelled / error。若任何实际断言失败，整次执行 failed，不能通过随机概率决定结果。过期进程中断须明确 error/cancelled，不留无限 running；同一设备不同时执行互相干扰的任务。幂等可通过 Idempotency-Key header 支持。

### CaseResult
```json
{"run_id":"run-001","case_id":"registered_bluetooth_case_id","case_name":"蓝牙连接","module":"cockpit","status":"failed","expected":true,"actual":false,"error_message":"连接状态与预期不一致","duration_ms":42,"started_at":"2026-01-01T00:00:01Z","finished_at":"2026-01-01T00:00:01.042Z","logs":["开始连接","读取连接为 false"]}
```
case_id 在引擎结果中是注册脚本 ID，REST 结果由业务层映射回 Case.id；expected/actual 允许 JSON 任意值。故障被成功检测的断言可通过，而正常功能在注入故障时可失败。

### Device / Project
```json
{"id":"virtual-001","name":"虚拟测试车 #01","status":"online","kind":"virtual"}
```
status online/offline/busy。Project 至少包含 id,name,description；版本、模块可扩展。

### Telemetry
```json
{"timestamp":"2026-01-01T00:00:01Z","device_id":"virtual-001","simulated":true,"speed_kph":38.5,"rpm":1300,"soc_pct":72.0,"voltage_v":382.7,"current_a":25.8,"battery_temp_c":27.4,"doors":{"front_left":false,"front_right":false,"rear_left":false,"rear_right":false},"windows":{"front_left":0,"front_right":0,"rear_left":0,"rear_right":0},"lights_on":false,"locked":false,"seatbelt_fastened":true,"bluetooth_connected":true,"volume":35,"hvac_on":true,"hvac_temp_c":22,"seat_heating":false,"display_on":true,"alerts":[],"can_frames":[{"timestamp":"2026-01-01T00:00:01Z","id":"0x101","data":"10 20 30","direction":"rx"}]}
```
doors true=open；windows 0..100；soc_pct/volume 0..100。CAN ID 与报文均为虚构 DBC 教学数据，禁止物理总线操作。标准 fault names: bluetooth_timeout, hvac_feedback, battery_overheat, can_drop, sensor_anomaly, device_offline, signal_delay（以注册列表为准）。

### Defect
```json
{"id":"def-001","title":"座舱连接状态未更新","severity":"high","status":"open","assignee":"tester","run_id":"run-001","case_id":"registered_bluetooth_case_id","description":"由失败断言创建","created_at":"2026-01-01T00:02:00Z","updated_at":"2026-01-01T00:02:00Z"}
```
severity critical/high/medium/low；status open/in_progress/resolved/closed。

### Dashboard
```json
{"total_runs":2,"pass_rate":50.0,"online_devices":1,"open_defects":1,"trend":[{"date":"2026-01-01","total":2,"passed":1,"failed":1}],"modules":[{"module":"cockpit","total":2,"passed":1,"failed":1}],"recent_runs":[]}
```
pass_rate 百分比 0..100，实际计算；无样本时为 0 或 null，不伪造趋势。

## WebSocket
`/api/v1/ws?token=<access_token>`。事件 frame: `{type,timestamp,data,run_id?}`。类型 `run.progress` (Run)、`run.log` (Log)、`telemetry` (Telemetry)、`alert`；客户端断线重连后重新请求 REST 当前状态。若支持任务订阅，可传 run_id；若 WS 不可用，前端使用轮询并明确连接状态。


## v0.2 QA 修订

REST v1 之前简述与 QA 修订不一致时，以 qa-v0.2.md 为准。 详见 [qa-v0.2.md](qa-v0.2.md)。
