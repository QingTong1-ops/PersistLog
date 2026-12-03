# P3-07～08 路线生成与草案 Mock 交付验收

日期：2026-11-27。范围：背景输入、独立路线生成授权、异步诊断/生成状态、草案版本、容量/强度预览、阶段锁定、局部调整、超容量阻断和确认幂等。依据 `design/p2p3/route-generate.html`、P3 工程计划及前端设计规范；不是后端真实联调。

## 预览入口

```powershell
pnpm dev:mock
# 或 npm run dev:mock
```

登录后进入 `/routes/generate`。输入只保存在当前标签页的 Mock 数据中；生成任务 URL 使用 `?request=...` 恢复，不能用来切换数据源。全局“重置演示”会清除路线生成演示数据。

## 本轮实现

- 背景与目标：目标岗位、目标日期、每日投入、周期、简历/项目摘要、当前困境、强度和独立路线生成授权；未授权或输入不足不创建任务。
- 异步生成：Mock 数据层驱动 queued → running → succeeded，页面刷新后按 request ID 恢复；失败/重试保留原任务，不覆盖历史请求。
- 诊断与草案：展示已有基础、优先补足、表达重点；草案保存输入、版本、阶段结构、容量、问题和是否可确认。
- 预览与版本：调整每日投入、周期和强度生成新版本；旧版本操作返回冲突，不自动覆盖。
- 阶段锁定与局部调整：锁定阶段不能局部调整；未锁定的第 2 阶段可追加局部调整记录，其他阶段保持原内容/顺序。
- 容量边界：有效容量按 Mock 演示规则计算；超容量显示具体超出量并禁用确认。该规则不代表生产调度算法。
- 确认边界：确认只创建本地演示路线草稿，幂等键重复确认返回同一 route ID；不激活、不覆盖 P1 当前路线、不改变今日任务。
- 外部平台：只提供固定 URL 新窗口跳转，使用 `noopener noreferrer`，不携带简历、答案或账户参数。
- Live 边界（验收时）：`getLiveRouteGeneration()` 当时抛出 `NOT_CONNECTED`。2026-12-03 已接入真实端点，见 [联调验收](live-integration-acceptance.md)。

## 数据边界

- `lib/route-generation/repository.ts` 是页面使用的异步接口；`mock.ts` 集中保存模拟状态；`live.ts` 保持空适配器。
- `persistlog:mock:route-generation:v1` 按演示身份隔离，保存生成请求、草案版本、阶段锁定/调整和确认幂等记录；不写 localStorage，不把背景内容放入 URL。
- Mock 任务时间只用于展示状态恢复，不能替代后端任务轮询/SSE；真实诊断、容量、阶段分配、版本和确认结果必须由后端返回。
- 本地 OpenAPI 已有 `/routes/generate`、`/routes/generations/*`、`/routes/drafts/*`、预览/锁定/调整/校验/确认路径，但前端本轮未实现 Live 映射，不标记为已联调。

## 验证

```powershell
pnpm lint
pnpm build:mock
pnpm build:live
pnpm typecheck:mock
pnpm typecheck:live
pnpm test:p3:route
pnpm test:p3:route:browser
pnpm test:p3:review:browser
pnpm test:p3:browser
pnpm test:p2:browser
pnpm test:modes:smoke
git diff --check
```

当前工具环境没有 pnpm 可执行文件，实际使用 package scripts 对应的 Node 入口；未新增生产依赖。浏览器使用忽略目录中的 `playwright-core@1.65.1` 和本机无头 Edge。

| 范围 | 实测结果 |
| --- | --- |
| 领域测试 | 总计 40 项通过：此前 P1/模式、P2、P3-03～06 共 34 项，本轮路线 6 项 |
| 双模式构建/类型检查 | Mock、Live 构建和两套 typecheck 通过 |
| HTTP 冒烟 | 两种模式各 18 个路由壳、根路径/构建标记/rewrite 隔离通过 |
| 路线浏览器流程 | 授权/校验 → 异步状态 → 刷新恢复 → 容量阻断 → 阶段锁定/局部调整 → 确认边界通过 |
| 响应式 | 1280×720、584×761、390×844，以及 1100/860/640/420 宽度；桌面第二列、移动底栏、横向溢出检查通过 |
| Live 边界 | 显示路线生成接口待接入；测试中没有 P3 路线请求，未回退 Mock |
| P1/P2/P3 回归 | P1 今日路线不被 Mock 确认修改；P3 提问/复习和 P2 浏览器主链继续通过 |

浏览器产物位于忽略目录 `.preview/p3-route-checks/`，不提交用户 `record/` 截图。

## 未完成

- P3-09：能力看板、证据抽屉、来源权限、评估版本和覆盖率。
- P3-10：P3 三条链路真实联调、异常/并发/权限/时区验收、P1/P2/P3 阶段收尾。
- 路线生成 Live repository 及 OpenAPI 字段映射、后端任务状态/权限/幂等联调。
