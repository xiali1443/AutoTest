# Frontend / AutoTest
## 启动
使用 Node.js 22+，`cd frontend && npm ci && npm run dev`，默认访问 http://localhost:5173。真实后端需监听 8000（Vite 代理将 /api 转发至 http://127.0.0.1:8000，支持 WebSocket）。演示账号根据 backend 文档：admin/admin123（仅本地环境）。
`npm run build` 执行 Vue 类型检查及生产构建，产出 dist/；`npm run preview` 预览构建文件。生产 nginx 同源代理 /api，默认由根目录 Compose 提供。禁止将本地开发账号/默认 JWT 密钥暴露到公网。
`.env.example` 支持 `VITE_DATA_MODE=real|mock`、`VITE_API_BASE`、`VITE_PROXY_TARGET`。默认 real；可在登录页或系统设置中切换至 MOCK，切换会清除登录态。MOCK 使用 localStorage 和独立的确定性演示逻辑，与真实数据库隔离，页面、日志、报告均标明 MOCK；它不具备真实测试引擎能力。未提供真实后端时不自动回退为 MOCK。
## 功能与组件
- 登录、Pinia 用户状态与角色控制；后端仍负责鉴权/项目隔离。
- Dashboard：真实任务统计、近七天执行趋势、模块分布、最近任务。
- Cases：按模块与优先级分类、搜索、CRUD、批量删除、Excel 导入/导出、版本列表；只可选引擎注册脚本。
- Runs：设备选择、批量用例执行、故障场景、定时与超时、状态、取消、重试、实时日志与结果详情。
- Monitor：原创 SVG 车身状态图、ECharts 车速仪表、SOC/电流/电压/温度、座舱数据、实时历史趋势、教学 CAN 报文、告警、故障注入/清除以及历史回放。只连接本地软件仿真。
- Reports：按执行记录选择真实断言结果、预期/实际、耗时、失败原因、历史运行通过数对比、HTML/CSV/JSON/XLSX 下载、关联缺陷。
- Defects：创建/编辑、严重程度、流转状态、负责人、失败任务与用例关联，可关联复测运行。真实模式支持开发人员的缺陷权限。
- Devices：设备状态、心跳、预约；项目资源列表。
- Settings：身份、权限、数据模式信息。
## 代码组织
`src/main.ts` 路由与入口；`src/App.vue` 统一导航布局；`src/auth.ts` Pinia auth；`src/api.ts` Axios 和 WebSocket 数据适配器；`src/mock.ts` 明确标记的独立模式；`src/types.ts` REST 类型；`src/views/` 业务视图；`src/components/` 共享页面头部、状态标签、ECharts 渲染、车辆 SVG。
WebSocket 自动重连（最大退避 15 秒）并通过 REST 周期刷新保证断连后数据可用。监控页在连接中断时显示轮询状态。实时历史最多保留 60 项；回放使用已保存的历史数据。
## 验证
- `npm test`：2 个 Vitest 用例通过（独立 mock 创建执行、由确定性故障规则失败、缺陷闭环、无故障通过、报告标记，以及状态/格式工具）。
- `npm run build`：vue-tsc + Vite 生产构建通过。Vite 对超过 500 KB 的包发出体积建议，不影响构建。
- Playwright：已登录独立 MOCK，并访问工作台、用例、任务、监控、报告、缺陷、设备、设置，8 个导航页面无 JS pageerror；虚拟仪表与车辆 SVG 实际显示。截图为独立模拟数据，不能当作真实引擎结果。
- 真实后端端到端检查由架构集成负责人汇总，包含登录、真实用例列表、实时监控与任务工作流。
## 现有边界
首版不含完整项目与用户 CRUD 管理界面、独立审计日志页面、物理设备控制、三维车辆模型和复杂报表设计器。报告对比为运行汇总，未展示逐条回归比较。真正 RBAC、数据持久化、异步执行和故障结果以服务端为准。大规模数据筛选当前为前端加载上限 100 条后的本地筛选，生产部署应做服务端分页。Mock 无 Excel 导入、设备预约、定时任务。其余真实未验证操作不可视为已验收。
## 上游参考
MeterSphere、Vue Vben Admin、Allure、Grafana 借鉴企业管理布局、状态呈现和监控思路；没有复制代码/图片。源码直接依赖 Vue 3、TypeScript、Vite、Vue Router、Pinia、Element Plus、Axios、Apache ECharts，见 package.json / package-lock.json，许可证跟随各 npm 包。车辆示意为原创 SVG。

## v0.2 独立验收修复
- 报告不再由结果行数推算通过率：真实模式直接消费 JSON 报告 canonical 字段 planned、executed、asserted、passed、failed、cancelled、error、not_run、pass_rate、completion_rate；无断言为 null，界面显示 “—”。环图与统计分别显示取消、基础设施错误和未执行。
- 报告对比选定基准（左）及当前（右）。以服务端分类为准，展示脚本/断言版本快照、不可比理由和故障差异。修复仅有效失败→通过，回归仅有效通过→失败。
- 任务页面加载成功后才可创建任务，不覆盖已选设备；原快照重试和按当前版本执行为两个明确操作，均确认执行语义。
- 缺陷统一在详情弹窗处理状态；候选复测仅由服务端筛选相关、实际、可比断言。无关历史引用警告，不计作证据。解决方式区分复测通过与人工理由、操作者、时间，防止无关任务绕过验收。
- Mock 对齐快照、报告和证据逻辑；旧 Mock 运行无快照/结果时不重新推断历史执行。所有 Mock 输出仍显式标识。
- v0.2 单元/适配层验证：Vitest 7/7（取消口径、原快照/换脚本、无关复测限制、人工理由、有效断言分母、真实 API 路由及 v0.1 工作流），Vue 类型检查与 Vite 构建通过。Windows 真实 API/browser 端到端结果以集成验收报告为准，未将 Mock 计为真实引擎验收。
- v0.1 “报告对比为运行汇总”边界已由 v0.2 逐用例对比替代；项目/用户 CRUD、审计界面及大量分页等其它限制不变。

- v0.2 浏览器集成补充：修复同一 Reports 路由切换 query.id 时旧报告未刷新的问题。监听 ID、刷新列表并直接查询列表之外的关联任务，忽略过期请求；不可访问或未结束报告明确报错，不展示上一份报告。改动后 Windows Vitest 7/7、vue-tsc/Vite 构建均通过。浏览器复验由集成负责人记录。

## 下一轮独立 QA 回归修复
- 用例编辑器区分纯文本与 JSON。备注等不相关修改不会发送 expected，保留原有数字、布尔、null、数组、对象及字符串。显式 JSON 编辑需要合法语法，拒绝无法安全表示的非有限数值及越界整数；文本模式不自动解析。
- 缺陷候选明确显示当前最新有效断言。历史通过不作为新的复测解决依据，新失败阻止历史通过解决；服务端明确授权的 eligible_for_resolution 才允许使用通过证据，缺少契约字段时不推测。两次历史报告对比只是指定时点的结果，不自动代表缺陷当前解决。
- v0.3 Windows 前端 Vitest 24/24 通过（新增 15 条类型保留与显式 JSON 测试、2 条最新复测证据测试）；vue-tsc/Vite 构建均通过。真实浏览器及服务端联调由独立 QA 冻结候选验收记录汇总。
