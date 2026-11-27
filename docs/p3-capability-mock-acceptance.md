# P3-09 能力证据看板 Mock 交付验收

日期：2026-11-27。范围：`/dashboard` 能力证据区块、评估状态筛选、准备度/覆盖率、未评估边界、证据对话框与来源定位。依据 `design/p2p3/capability.html`、P3 工程计划和前端设计规范；不是后端真实联调。

## 本轮实现

- 能力区块作为 `/dashboard` 独立区块接入，不将 P2 代码评分直接转换为能力分。
- Mock 返回 11 项能力，其中 5 项已评估、6 项未评估；未评估项显示 `—` 和缺口说明，不绘制 0 分进度条。
- 展示路线内加权准备度、证据覆盖率、有效证据数、评估规则版本和时间衰减说明；这些值由 Mock 数据层返回，React 不自行计算。
- 支持全部/已评估/未评估筛选；筛选只改变能力列表，不改写数据。
- 已评估能力可打开原生 `dialog` 证据记录，查看来源类型、资源标识、版本、基础权重、有效权重、年龄和有效性；支持 Esc 关闭。
- Live 模式显示“能力证据接口待接入”，不发送能力请求，不回退 Mock。

## 数据边界

- `lib/capability/repository.ts` 定义页面异步接口；`mock.ts` 提供演示结果；`live.ts` 保持空适配器。
- Mock 证据示例包含代码/工程、回答和项目记录来源，权重分别为 1.0、0.8、0.6；30 天半衰期只作为返回的演示字段，不在前端重新计算。
- 不加入自评录入、重新评估、证据内容展开或权限绕过；真实来源权限和失效状态以后端返回为准。
- 当前本地 OpenAPI 已有 `/dashboard/capabilities`、`/capabilities`、能力详情、证据列表和来源路径，但前端 Live 映射尚未实现。

## 验证

```powershell
pnpm lint
pnpm build:mock
pnpm build:live
pnpm typecheck:mock
pnpm typecheck:live
pnpm test:p3:capability
pnpm test:p3:capability:browser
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
| 领域测试 | 总计 43 项通过：既有 P1/P2/P3-03～08 共 40 项，本轮能力 3 项 |
| 双模式构建/类型检查 | Mock、Live 构建和两套 typecheck 通过 |
| HTTP 冒烟 | 两种模式各 18 个路由壳、根路径/构建标记/rewrite 隔离通过 |
| 能力浏览器流程 | 已评估/未评估筛选、未评估空分数、证据对话框、权重/衰减、Esc 关闭通过 |
| 响应式 | 1280×720、584×761、390×844，以及 860/640/420 宽度；桌面第二列、移动布局、横向溢出检查通过 |
| Live 边界 | 能力接口待接入；测试中没有能力/证据请求，未回退 Mock |
| P1/P2/P3 回归 | 能力区块独立加载，不改变 P1/P2/P3 其他数据和流程 |

浏览器产物位于忽略目录 `.preview/p3-capability-checks/`，不提交用户 `record/` 截图。

## 未完成

- P3-10：能力 Live 适配、提问/复习/路线/能力三条闭环真实联调、权限/时区/并发/异常回归和阶段收尾。
