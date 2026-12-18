# Frontend API
使用 docs/contracts/api-v1.md 定义的 /api/v1 接口；前端单一适配层 `frontend/src/api.ts`。额外已约定接口：GET /engine/cases、GET /cases/{id}/versions、GET /cases/export?format=xlsx、POST /cases/import (multipart file)、GET /faults?device_id、POST /faults {device_id,faults}、GET/POST /devices/{id}/reservations、GET /runs/{id}/report?format=xlsx、Defect PATCH retest_run_ids。后端定义为准。前端只显示/选择已注册脚本，不允许上传或运行任意代码。
