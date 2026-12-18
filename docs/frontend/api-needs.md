# Frontend API
使用 docs/contracts/api-v1.md 定义的 /api/v1 接口；前端单一适配层 `frontend/src/api.ts`。额外已约定接口：GET /engine/cases、GET /cases/{id}/versions、GET /cases/export?format=xlsx、POST /cases/import (multipart file)、GET /faults?device_id、POST /faults {device_id,faults}、GET/POST /devices/{id}/reservations、GET /runs/{id}/report?format=xlsx、Defect PATCH retest_run_ids。后端定义为准。前端只显示/选择已注册脚本，不允许上传或运行任意代码。

v0.2 新接口：`POST /runs/{id}/retry` 保留原快照；`POST /runs/{id}/retry-latest` 当前版本；`GET /runs/{id}/report?format=json` canonical counts/rates；`GET /reports/compare?left_run_id&right_run_id` 包含每项可比性、分类、原因与脚本/断言版本快照；`GET /defects/{id}/retest-candidates` 返回相关可比有效断言列表；PATCH 缺陷使用 resolution_method / resolution_reason，人工与复测通过分别记录。
