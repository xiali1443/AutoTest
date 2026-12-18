# v0.2 验收修订契约（生效于 v0.2）
补充 REST v1，全部使用软件虚拟汽车仿真。

## A / D · 断言快照、重试及对比
每个任务冻结业务用例版本、元数据以及已注册引擎 script_ref / assertion_revision / 实际引擎 expected；设备、故障、超时为单独记录的测试条件。POST /runs/{id}/retry 复用原始不可变断言快照，使用当前设备故障条件，旧版本无法确认执行身份时拒绝；POST /runs/{id}/retry-latest 显式采用当前版本，不能混同为修复证明。
GET /reports/compare：项目范围校验，按业务 case_id 对齐任务的计划及结果。每项 case_id,left,right,left_snapshot,right_snapshot,comparable,reason,left_status,right_status,change；状态 passed、failed、cancelled、error、not_run（计划但无记录）、not_selected（未选择）。只在同可信 script_ref / assertion_revision 的明确 failed→passed 计 fixed，passed→failed 计 regression。身份不一致或未知标记 not_comparable；取消、未运行、未选择、执行异常不算明确断言失败。conditions_changed 和 conditions.left/right.{device_id,faults} 显示条件变化；同一断言仅在新条件下通过不意味着生产缺陷根治。

## B · 缺陷复测
复测候选必须同项目、同业务用例、匹配原真实失败断言可信身份、后续已完成运行中的具体结果。复测匹配项通过才可作为自动解决证据；人工判定需 resolution_method=manual 和明确 resolution_reason，记录 resolved_by/resolved_at，不能冒充复测通过。不相关复测 ID 即使在人工判定中也拒绝。GET /defects/{id}/retest-candidates 提供分页候选，PATCH 服务端重复验证；前端不代替后端授权与证据检查。

## C · 调度
先过滤到期 queued，再扫描可领取任务，设备忙碌/离线/预约冲突不会饿死其他设备的即时任务。SQLite 单节点验证；分布式拓扑另验。

## E · 统一统计
报告 JSON 顶层和 summary 同口径，HTML、前端和明确标注 Mock 采用同义公式：
- planned 计划数；executed 有结果记录（包括取消及错误）；asserted = passed + failed；
- passed / failed 为明确断言，cancelled / error 分列，not_run = planned - executed；
- pass_rate = passed / asserted × 100%，无明确断言为 null、UI 显示 —；
- completion_rate = executed / planned × 100%，零计划为 0。
例：计划4项、通过1项、取消1项、未执行2项 → 通过率100%，完成度50%。工作台质量通过率排除取消及基础设施错误。

## F · CSV/XLSX 往返
显式类型标记保留 expected 的布尔、数字、对象、数组、null、纯字符串；不误将原版纯字符串 JSON 解析。保留公式防护，只导入元数据，不允许任意代码执行。

## G · 幂等
按提交用户和 Idempotency-Key 匹配原始规范化请求指纹（faults 缺省与显式 [] 为不同请求），相同请求即便设备状态或用例已变化仍返回原任务，不再建单，差异拒绝 409；历史无可信指纹不推测等价。


## v0.3 修订补充

- 自动解决依据必须为全部已知、后续、可比已完成复测中最新的通过结果；较新失败不得因不选择而被忽略。同一最新时间戳若存在冲突失败则保守禁止自动解决。候选响应增加 latest、eligible_for_resolution、superseded_by、finished_at；旧通过仍是历史证据，不是当前解决证明。人工判定仍须单独记录理由和身份。
- 本地调度默认 4 个并行工作槽，AUTOTEST_LOCAL_WORKERS 可设 1..16；同设备仍互斥，空闲设备在有槽时可独立运行。停止须取消/等待本地已拥有的工作线程，不抢占外部进程。SQLite 单节点虚拟仿真，未验证分布式环境。
- 用例 expected 支持严格 JSON 类型：备注等其他字段编辑不得改变其原有类型；显式 JSON 模式编辑解析并拒绝 NaN/Infinity 等非法值。后端在 REST create/PATCH/typed import 递归拒绝非有限数值，返回 4xx 且不写入不合法数据。
