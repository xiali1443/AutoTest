# AutoTest 版本记录

## v1.0
- 从已冻结 v0.4 晋升为本地软件仿真作品版本；只修改版本元数据及交付文档，不新增业务行为。
- 独立 QA 与最终版本直接运行验收见 docs/release-v1.0.md；真实汽车、生产安全及未运行的分布式部署不作通过声明。

## v0.4
- 独立 QA P1 修订：虚拟车辆实时/历史遥测、模拟故障和异步操作绑定设备身份、代次及最新请求；避免 A→B 与 A→B→A 迟到响应错误显示。新增独立真实浏览器回归。
- 云端复验与独立本地 v1.0 门槛记录在 docs/qa-v0.4.md、docs/release-criteria.md；Windows 专项实测来自上版 v0.3，未声称本版再次直接运行 Windows。

## v0.3
- 修复第二轮独立 QA：Windows 干净 bootstrap / 协作关闭、多设备有界并行、最新复测证据、严格 JSON 及 UI 类型编辑。
- 两轮实际 Windows Python 122/122；24 Vitest、真实浏览器与启动/退出复验。详见 docs/qa-v0.3.md。

## v0.2
- 修复 v0.1 QA：冻结断言身份、可信比较与缺陷复测、调度、统一统计、typed CSV/XLSX、幂等、Windows 清理。
- 两轮实际 Windows Python 105/105；7 Vitest、真实浏览器和持久化验证。详见 docs/acceptance.md。

## v0.1
- 初始本地虚拟汽车测试管理平台，三模块及集成验收。
- 所有车辆、CAN、故障为教学软件仿真；不属于真实车辆生产环境。
