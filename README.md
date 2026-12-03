# 恒序 persistLog · Frontend

**当前状态**：P1 保留现有实现；P2 代码练习、提交、异步评审、改进/追问和代码趋势已接入真实后端；P3 每日提问、错题复习、复习设置、路线生成与确认、能力证据已完成 Live 主链联调（2026-12-03）。视觉遵循 `docs/frontend-design-guidelines.md`。

**技术栈**：Next.js 16（App Router）+ React 19 + TypeScript；当前工程仍通过 `uwp_components` 承载旧版视觉适配

**数据状态**：由启动/构建命令选择全项目 Mock 或 Live。默认 Live；Mock 包含 P1 演示登录与数据，不依赖后端；Live 失败不会回退为示例。

**日期**：2026-12-03

**远程仓库**：<https://github.com/QingTong1-ops/PersistLog.git>

**分支**：`frontend-master`

> 恒序把「计划 / 困境」翻译成「今天做什么」，再把「今天做了什么」翻译成「有没有更接近目标」。
> Phase 1 只做计划落地、今日执行、学习路线、执行看板和企微推送；代码评审、错题复习、完整能力看板属于 Phase 2/3。

---

## 1. 快速开始

要求：Node.js ≥ 22，项目依赖已安装。使用 pnpm；也可使用 `npm run <脚本名>`，不要因此重新生成另一份依赖锁文件。

### 无后端预览（全项目 Mock）

```powershell
pnpm dev:mock
```

进入 `/login`，已预填虚拟账号 `demo@persistlog.test` / `PreviewOnly!`；点击登录后查看 P1 页面。演示登录不验证真实账号，注册仅重置演示账户，不创建真实用户。**请勿输入真实密码、Webhook、私人计划等信息。**

页面持续显示“Mock · 演示模式”，可通过“重置演示”清空本标签页模拟数据并返回登录。任务、档案等写操作只保存在当前标签页的独立 `sessionStorage`，刷新保留；关闭标签页后清除。不同标签页是独立演示副本，不模拟真实多账户权限。

### 后端联调（Live）

```powershell
# 终端 1：后端（仓库根目录）
cd D:\code\persistLog\persistLog
.\.venv\Scripts\python.exe -m uvicorn app.main:app --reload --port 8000

# 终端 2：前端
cd D:\code\persistLog\persistLogFrontend
pnpm install
Copy-Item .env.example .env.local
pnpm dev:live
```

打开 <http://localhost:3000>。仅 Live 使用 `next.config.ts` rewrite，把 `/api/v1/*` 转到 `BACKEND_API_URL`。Mock 禁用此代理，所有已支持的数据请求在浏览器本地处理，不发送 Cookie、计划或通知给后端。

本地联调种子账号（仅开发库）：`lin.frontend@example.com` / `persistlog123`。

> 开发环境请使用 `http://localhost:3000`，不要用 `127.0.0.1`，否则 Next.js 的开发资源可能被跨域策略拦截。
> 如确实需要 127.0.0.1，`next.config.ts` 已把 `127.0.0.1` 加入 `allowedDevOrigins`。
> 若改前端端口，后端 `CORS_ORIGINS` 必须加入完整 Origin；本地默认已包含 3000/3001。

### 常用脚本

| 命令 | 作用 |
| --- | --- |
| `pnpm dev:mock` | 全项目演示模式；P1/P2 和 P3 每日提问使用本地适配器 |
| `pnpm dev:live` / `pnpm dev` | 全项目真实接口模式 |
| `pnpm build:mock` | 构建演示版本到 `.next/mock` |
| `pnpm build:live` / `pnpm build` | 构建真实接口版本到 `.next/live` |
| `pnpm start:mock` | 启动已完成的 Mock 构建 |
| `pnpm start:live` / `pnpm start` | 启动已完成的 Live 构建 |
| `pnpm lint` | ESLint |
| `pnpm typecheck` | 检查工程源码，不依赖某次生成的 `.next` 类型 |
| `pnpm typecheck:mock` / `pnpm typecheck:live` | 检查源码及对应构建的路由类型 |
| `pnpm test:modes` | 启动参数、Mock P1 流程、Live 不回退及认证刷新测试 |
| `pnpm test:modes:smoke` | 两种 build 完成后验证 HTTP 路由壳、登录入口、构建标记及代理隔离 |
| `pnpm test:modes:dev` | 实际启动两种 dev 模式并检查登录页；测试仅结束自己创建的服务 |
| `pnpm test:p2` | P2 字段校验、草稿、快照、评审/重试、评分空值与统计测试 |
| `pnpm test:p2:browser` | P2 无头浏览器流程和响应式验收，准备方式见下方验收文档 |
| `pnpm test:p3` | P3 提问会话、草稿/回答/追问、计时、冲突与数据边界测试 |
| `pnpm test:p3:review` | P3 错题、复习设置、评级调度和容量边界测试 |
| `pnpm test:p3:browser` | P3 首批无头浏览器主链、响应式、Mock/Live 边界验收 |
| `pnpm test:p3:review:browser` | P3 错题/设置/复习会话浏览器流程与响应式验收 |
| `pnpm test:p3:route` | P3 路线生成、草案版本、容量、锁定、确认边界测试 |
| `pnpm test:p3:route:browser` | P3 路线生成浏览器流程与响应式验收 |
| `pnpm test:p3:capability` | P3 能力概览、未评估边界、证据来源与 Live 边界测试 |
| `pnpm test:p3:capability:browser` | P3 能力筛选、证据对话框、Esc 关闭与响应式验收 |

命令使用**英文冒号**。跨平台 Node 启动器 `scripts/run-mode.mjs` 注入 `NEXT_PUBLIC_DATA_SOURCE=mock|live`，无需改 `.env.local`，不接受页面 URL 参数切换模式。命令选择优先于继承的环境变量；不要直接用 `next dev/start` 绕过入口。

开发模式切换需要先结束旧进程再启动。需要并行预览时用不同端口，例如 `pnpm dev:mock --port 3100` 与 `pnpm dev:live --port 3101`。浏览器入口 `/` 和 `/login` 均保持登录注册行为，不因切换数据源自动登录。

生产示例：`pnpm build:mock` → `pnpm start:mock`。**模式在构建时固定，不能用 start 将 Mock 产物变成 Live。** 两套产物、开发缓存、TypeScript 增量缓存分开；启动器验证模式和 BUILD_ID，未构建/标记不匹配会拒绝启动，而不是误用另一套产物。`next-env.d.ts` 是 Next 自动生成文件，可能随最后一次运行变化；类型检查使用稳定引用和分模式配置，不依赖它选择数据源。

### P1 Mock 覆盖与限制

| 模块 | 演示覆盖 |
| --- | --- |
| 登录/注册/会话 | 虚拟身份、刷新恢复、退出、重置；不写真实认证 Cookie，不保存密码 |
| 今日/路线 | 任务读取、新增、开始/完成/延期/跳过/阻塞/解除/放弃/拆分；路线读取、新建、状态切换、容量调整；进度同步 |
| 执行看板 | 基于演示任务生成 7/30 天概览、趋势、分布及演示预测 |
| 导入 | 本地固定示例预览、编辑、确认、取消、回滚；**不解析上传文件、不调用 AI** |
| 档案/目标/授权 | 当前已接入表单的本地保存和刷新读取 |
| 通知 | 渠道、偏好、Outbox、测试/重发的本地模拟；**不会真正发送企微消息，也不保存 Webhook 原文** |

未实现的 P1 Mock 请求明确返回 `MOCK_NOT_IMPLEMENTED`，绝不转发真实后端。P1 原有占位按钮不会因为模式配置变成真实能力。P2 使用独立领域数据源，Live 返回待接入状态；Mock 的评审/调度/解析/预测仅用于预览，不作为后端算法或联调证据。

实现与验证细节见 [数据源运行说明](docs/data-source-modes.md)。

---

## 2. 当前路由

| 路由 | 页面 | 状态 |
| --- | --- | --- |
| `/login` | 登录 / 注册 | 真实后端，Access Token 内存 + Refresh HttpOnly Cookie |
| `/onboarding` | 4 步首次引导 | 档案、目标、AI 授权真实保存；步骤 3 文件仍为占位 |
| `/today` | 今日任务、容量、顺延、路线预测 | 真实 `GET /today` + occurrence 动作，乐观刷新 |
| `/import` | Markdown 上传 / 解析 / 预览 / 确认 | 真实 multipart + Job 轮询 + 确认/回滚；预览内联编辑暂为本地 |
| `/routes` | 路线列表 | 真实 `GET /routes`，新建/暂停/恢复 |
| `/routes/[id]` | 路线详情、阶段/周/任务、版本、设置 | 真实详情 + 暂停/归档/调整日期/容量 |
| `/dashboard` | 执行看板 7/30 天 | 真实 overview/trends/distribution/forecast |
| `/settings/profile` | 档案与容量 | 真实 `PUT /profile` + 主目标更新 |
| `/settings/notifications` | 企业微信推送 | 渠道/偏好/Outbox 真实读取；创建/测试/删除已接 |
| `/settings/ai` | AI 授权 | 真实 `PUT /consents`（通过 store） |
| `/settings/data` | 数据与账号 | 退出登录、会话刷新真实 |
| `/practice` | P2 代码练习 / 分页提交历史 | Live 已接入真实分页、筛选、下一任务与改进项 |
| `/practice/new` | P2 代码文件、自测、草稿与提交 | Live 已接入服务端草稿、不可变提交与 AI 授权 |
| `/practice/[id]` | P2 独立评审 / 证据 / 改进 / 追问 / 历史 | Live 已接入异步评审轮询、五维评分、证据、改进与追问 |
| `/quiz` | P3 每日提问 / 草稿 / 反馈 / 追问 / 计时 / 回顾 | Live 已接入生成轮询、反馈轮询、重试、多追问与计时 |
| `/mistakes` | P3 错题与复习 | Live 已接入列表、服务端知识点筛选、详情与复习会话写入 |
| `/settings/review` | P3 复习设置 | Live 已接入预览、版本化保存、恢复默认 |
| `/routes/generate` | P3 诊断与路线生成 | Live 已接入异步生成、草案预览、锁定、局部调整与确认 |

### P2 预览路径

`pnpm dev:mock` → `/login` → 侧栏“代码练习”。窄屏使用主内容顶部“功能目录”。预置 `/practice/04` 为成功结果，`/practice/01` 为失败与重试，`/practice/06` 为证据不足。`/dashboard#code-feedback` 查看独立的代码趋势区块。

提交的代码快照不可编辑；“修改并新建提交”进入副本表单。重试追加评审，不覆盖历史。未自测时不评定总分/正确性/等级。草稿、改进和追问仅保存在本标签页演示数据；右下角“重置演示”同时清除 P1/P2。P2 代码提交不自动完成今日任务。

P2 真实端点、AI 调用与后端授权本轮均留空，接口模型清单见 `docs/p2-contract-matrix.md`；浏览器验证与复现见 `docs/p2-mock-acceptance.md`。

### P3 首批预览路径

`pnpm dev:mock` → `/login` → “每日提问”；窄屏使用“功能目录”。回答可保存草稿、刷新恢复，提交前需单独勾选反馈用途。示例反馈与输入无关，不调用 AI。可展开追问继续回答；可开启/暂停 10 分钟计时，到期不自动提交。完成后可逐题回顾。

P3 演示数据只保存在本标签页，离开/刷新前请保存草稿；全局“重置演示”同时清除 P1/P2/P3。真实数据源仍只由启动/构建命令选择。`/quiz?session=...&question=...`、`/mistakes?session=...`、`/routes/generate?request=...` 仅定位业务记录。路线草案确认不激活或覆盖当前路线。能力看板的准备度、覆盖率、证据权重来自 Mock 数据层，不由前端计算。P3-01～03 范围见 `docs/p3-mock-acceptance.md`，P3-04～06 见 `docs/p3-review-mock-acceptance.md`，P3-07～08 见 `docs/p3-route-mock-acceptance.md`，P3-09 见 `docs/p3-capability-mock-acceptance.md`，下一检查点为 P3-10。

上表 P1 行描述既有 Live 接入范围；P2/P3 行明确区分 Mock 与待接入状态。旧 `?state=` 入口不再作为数据模式/业务状态切换方式；请在 Mock 中操作任务/导入来预览状态。

开发环境顶栏「页面地图」用于导航；生产构建默认隐藏，可通过 `NEXT_PUBLIC_SHOW_DEV_NAV=true` 打开。该选项不改变数据源。

---

## 3. 目录结构

```text
persistLogFrontend/
├─ app/
│  ├─ layout.tsx                 # 根布局、Provider
│  ├─ page.tsx                   # 跳转 /today
│  ├─ globals.css                # 业务布局与旧版基础类
│  ├─ uwp.css                    # 旧版 UWP 皮肤兼容层
│  ├─ optimized.css              # optimized 正式视觉覆盖层（迁移中）
│  ├─ error.tsx / not-found.tsx
│  ├─ (app)/
│  │  ├─ layout.tsx              # 侧边栏 + 顶栏 + 移动端导航
│  │  ├─ today/
│  │  ├─ import/
│  │  ├─ routes/ + routes/[id]/
│  │  ├─ dashboard/
│  │  └─ settings/ + settings/[tab]/
│  └─ (auth)/
│     ├─ login/
│     └─ onboarding/
├─ components/
│  ├─ uwp-root.tsx               # 旧版 ThemeRoot 适配（迁移中）
│  ├─ app-shell.tsx              # 桌面侧边栏、顶栏、移动端导航、页面地图
│  ├─ brand-mark.tsx
│  ├─ ui.tsx                     # 通用 Button/Pivot/ProgressBar/Modal 包装
│  ├─ today/                     # 今日视图、任务行、任务抽屉、状态弹窗
│  ├─ import/                    # 导入状态机
│  ├─ routes/                    # 路线列表、路线详情
│  ├─ dashboard/                 # KPI、趋势、分布、预测
│  ├─ settings/                  # 四个设置面板
│  └─ auth/                      # 登录、引导
├─ lib/
│  ├─ types.ts                   # Task/Route/Dashboard/Preview 类型
│  ├─ mock-data.ts               # 未登录时保留的设计演示数据
│  ├─ auth/auth-provider.tsx     # 登录、注册、刷新、登出、会话初始化
│  ├─ store/app-store.tsx        # today/routes/profile 真实数据 + 今日动作
│  ├─ api/client.ts              # fetch、Bearer、401 单飞刷新、错误包
│  ├─ api/live.ts                # auth/today/imports/routes/dashboard/notifications
│  ├─ api/mappers.ts             # API → Task/Route/Dashboard 映射
│  └─ utils.ts                   # 状态标签、任务统计、路线进度
├─ design/
│  ├─ README.md                  # 原型索引与草稿边界
│  └─ p2p3/                      # P2 / P3 页面原型、共享样式与交互说明
├─ docs/
│  ├─ architecture.md            # 技术架构与接入说明
│  ├─ frontend-design-guidelines.md # P1 页面设计协作规范
│  └─ screenshots/               # 工程实现与历史验收截图
└─ .env.example
```

---

## 4. 架构要点

### 4.1 渲染模型

- 页面本身是 Server Component，负责读取 `searchParams` / `params` 和元数据。
- 视图组件是 Client Component（`"use client"`），负责交互和服务端状态。
- `(app)/layout.tsx` 提供 `SessionGate` + `AppShell`；未登录跳 `/login`。
- `(auth)` 使用独立全屏布局；登录成功后进入 `/today`，注册后进入 `/onboarding`。
- 数据源仅由命令决定；现有登录与路由守卫在两种模式下都保留。

### 4.2 状态层

`lib/store/app-store.tsx` 提供：

- 登录后加载 `GET /today`、`GET /routes`、`GET /profile`、`GET /job-targets`，映射为页面使用的 `Task` / `RouteRecord` / `DemoUser`。
- 今日动作：开始、完成、延期、跳过、阻塞、解除、放弃、拆分；每个动作调用 occurrence API，成功后重新拉取 today + routes。
- 路线状态：暂停 / 恢复 / 归档 / 调整日期与容量。
- 通知连接状态、AI 授权状态。
- 派生指标：完成率、容量、路线进度。

Store 从空状态加载所选适配器；Live 网络错误保留错误或已读取数据，不注入示例数据。登出/切换身份清空用户状态，过期响应不得回写。`lib/mock-data.ts` 中剩余历史常量/模板不是 Live 回退来源。

### 4.3 API 层

- `lib/api/client.ts`：`apiFetch<T>`、`ApiError`、`X-Request-ID`、`credentials: include`、401 单飞刷新、失败重试一次。
- `lib/api/live.ts`：auth / today / imports / routes / dashboard / notifications 的真实端点与类型。
- `lib/api/mappers.ts`：TodayItem → Task、RouteDetail → 路线/阶段、Dashboard → 图表数据集。
- `lib/auth/auth-provider.tsx`：登录、注册、`/auth/me` 初始化、刷新、登出；SessionGate 负责路由守卫。
- 认证契约：Access Token 内存，Refresh Token HttpOnly Cookie；前端不写 localStorage。
- 部署：Next rewrite 把 `/api/v1/*` 转到 `BACKEND_API_URL`，浏览器同源，避免 Cookie `SameSite` 问题。
- 导入接入：`POST /imports` + `GET /jobs/{id}` 轮询 + `GET/PATCH /imports/{id}/preview` + 确认/回滚。
- 指标口径：看板数字与今日页、路线详情共用同一后端口径。

### 4.4 样式

当前页面以 `docs/frontend-design-guidelines.md` 和 React 实现为基准：

- `app/optimized.css` 已接入根布局，提供当前 Shell、Today、Dashboard、Routes、Import、Settings、Auth 的共享视觉 token 和响应式覆盖。
- `app/globals.css`、`app/uwp.css`、`uwp-root.tsx` 与 `uwp_components` 暂作为兼容层保留；新页面不再扩展 UWP 专属视觉规则。
- 新页面优先复用 optimized token 与现有业务组件，保持浅色工作区、216px 桌面侧栏、12px 卡片圆角和清晰的信息层级。
- 桌面主内容必须位于 `.app-shell` 第二列；窄屏按 `860 / 640 / 560 / 420px` 断点重排，具体规则见设计协作规范。
- 不恢复已清理的 P1 静态原型和重复预览图；需要回溯旧方案时查阅 Git 历史。P2 / P3 规划原型仅在 `design/p2p3/`，不代表真实功能已经实现。深色主题不作为当前已验收能力。

---

## 5. 模块提交记录

按模块拆分提交，便于回溯：

| 提交 | 内容 |
| --- | --- |
| `94b382e` | Next.js + TypeScript 工程、全局样式、根布局 |
| `d54cb39` | 设计系统、数据层、AppShell、页面骨架 |
| `b9bf225` | 登录 / 注册、4 步首次引导 |
| `4f4051b` | 今日执行、任务抽屉、完成/延期/跳过/阻塞/拆分 |
| `582fd29` | Markdown 导入状态机、预览、问题清单、确认/回滚 |
| `5649a7b` | 路线列表、路线详情、阶段/周/任务、版本、调整 |
| `7103605` | 执行看板、7/30 天趋势、分布、预测 |
| `ab210aa` | 档案、企微推送、AI 授权、数据与账号 |
| `docs`（上一轮） | API 客户端、环境变量、架构文档、README、截图 |
| **本次联调** | Next rewrite、AuthProvider/SessionGate、真实 today/import/routes/dashboard/settings、API mappers、联调文档与截图 |
| **Phase 1 收尾** | 空计划回填、`/today/items` 手动加任务、预览 PATCH、阶段/周进度、验收文档与截图 |
| **旧版 UWP 视觉重构** | `uwp_components`、ThemeRoot、`app/uwp.css`；作为迁移前实现保留 |

原型与设计文档的历史仍保留在前面的 `ed45972` 提交。

---

## 6. 验证

最新真实联调验证（2026-12-03，macOS + MySQL 3306 + Redis 6379 + 真实 DeepSeek）：双模式 build/typecheck、43 项领域测试、P2/P3 无头浏览器验收、真实后端 P1–P3 主链均通过。逐项证据、修复与遗留项见 `docs/live-integration-acceptance.md`。

以下为历史 P1 联调记录（本地后端 8000 + 前端 3000），不是本轮重跑：

```bash
pnpm lint        # 通过
pnpm typecheck   # 通过
pnpm build       # 通过
```

真实链路覆盖：

- 登录后 `/today` 返回 3 项 / 140 分钟 / 有效容量 144；刷新页面仍保持登录。
- 完成「TCP 三次握手」后：今日 0% → 33%（1/3），路线 0% → 17%（1/6），后端 `/today` 与 `/dashboard/overview` 同步。
- 导入真实 Markdown：上传 → Job 轮询 → 预览（2 阶段 / 2 周 / 3 任务 / 180 分钟）→ 编辑任务 → `PATCH preview` → 前端显示编辑后的标题。
- 今日手动添加「Phase1 回归任务」后 4 项；刷新页面仍为 4 项，证明 `POST /today/items` 已持久化。
- 空计划回填：新用户先 `GET /today` 生成 0 项计划，再导入路线；同一 `plan_id` 下一次 `GET /today` 自动补齐 3 项 / 140 分钟。
- 路线详情阶段/周进度直接来自后端：阶段 `1/4 · 25%`、周 `完成 1/3`。
- 看板 7/30 天、分布、预测、路线进度均来自真实接口。
- 设置档案显示 180 分钟 / 80% / 有效 144；未配置企微时显示「未配置」，测试按钮禁用。
- 后端 `pytest` 全绿。
- 桌面 1440px 与移动端 390px 布局通过。

截图（以下为 Phase 1 联调时的旧版 UWP 验收记录，不代表当前页面视觉）：

| 今日 | 执行看板 |
| --- | --- |
| ![今日](docs/screenshots/today.png) | ![执行看板](docs/screenshots/dashboard.png) |

| 导入上传 | 设置 |
| --- | --- |
| ![导入上传](docs/screenshots/import.png) | ![设置](docs/screenshots/settings.png) |

更多：[登录](docs/screenshots/login.png)、[移动端今日](docs/screenshots/today-mobile.png)。

联调演示账户（`demo@persistlog.dev`）：

今日与看板演示截图和正式截图内容重复，已删除重复文件。

[演示路线详情](docs/screenshots/demo-route.png)

---

## 7. 已知限制

1. 引导步骤 3 的文件选择仍是占位，导入在 `/import` 完成。
2. 企微测试发送需要有效 Webhook；`send_time` 已存储但定时调度仍按后端默认时间。
3. P2 已有可选无头浏览器流程验收；P1 全量真实接口 E2E 和 CI 仍待补充。
4. 真实 AI 输出存在偶发 JSON/质量门禁失败；前端已提供反馈重试和重新评审入口，但路线生成失败后需手动重新生成。
5. P2/P3 Live 主链已完成，但权限越权、跨时区、并发冲突和多标签页的异常回归仍待补；不能用 Mock 预置反馈、演示调度或演示评分代替真实结论。
6. 后端 MySQL 连接已统一使用 UTC 会话时区；历史本地库中未迁移的旧时间戳可能仍偏移 8 小时。

---

## 8. 下一步

1. 增加 TanStack Query 缓存与请求去重，减少 today/routes/dashboard 的重复拉取。
2. 补 Playwright：登录 → 导入 → 今日完成 → 看板 → 设置；CI 跑 lint/typecheck/build/E2E。
3. 接真实企微 Webhook 验证测试发送、失败重试、Outbox。
4. 补生产部署配置：同源反向代理、HTTPS Cookie、CORS 白名单与监控。
5. 继续补齐 P1 真实使用记录和 P2/P3 异常回归（权限、时区、并发、多标签页）。
6. P3-10 剩余：跨模块异常/权限回归、真实模型质量样本与阶段发布记录。

---

## 9. 分支与推送

```bash
git remote -v
# origin  https://github.com/QingTong1-ops/PersistLog.git (fetch)
# origin  https://github.com/QingTong1-ops/PersistLog.git (push)

git branch -vv
# * frontend-master ... origin/frontend-master
```

前端在 `frontend-master`，后端代码在 `backend-main`，两个分支历史独立；合并策略在前端工程化稳定后再确定。

---

## 10. 文档索引

| 文档 | 内容 |
| --- | --- |
| [docs/architecture.md](docs/architecture.md) | 技术架构、数据流、API 接入方式 |
| [docs/data-source-modes.md](docs/data-source-modes.md) | 全项目启动/构建模式、P1 Mock 覆盖和验证记录 |
| [docs/p2-engineering-plan.md](docs/p2-engineering-plan.md) | P2 任务计划与 Mock/Live 接入步骤 |
| [docs/p2-contract-matrix.md](docs/p2-contract-matrix.md) | P2 页面与真实端点映射、Live 适配与写入版本域 |
| [docs/p2-mock-acceptance.md](docs/p2-mock-acceptance.md) | P2 Mock 实现、测试复现、浏览器验证与剩余边界 |
| [docs/p3-engineering-plan.md](docs/p3-engineering-plan.md) | P3 任务计划与 Mock/Live 接入步骤 |
| [docs/p3-contract-matrix.md](docs/p3-contract-matrix.md) | P3 五组能力矩阵、后端复核与未定契约 |
| [docs/p3-mock-acceptance.md](docs/p3-mock-acceptance.md) | P3-01～03 首批实现、测试复现和剩余边界 |
| [docs/p3-review-mock-acceptance.md](docs/p3-review-mock-acceptance.md) | P3-04～06 错题、设置、复习会话 Mock 实现与验收 |
| [docs/p3-route-mock-acceptance.md](docs/p3-route-mock-acceptance.md) | P3-07～08 路线生成/草案 Mock 实现与验收 |
| [docs/p3-capability-mock-acceptance.md](docs/p3-capability-mock-acceptance.md) | P3-09 能力证据 Mock 实现与验收 |
| [docs/p3-live-integration-blockers.md](docs/p3-live-integration-blockers.md) | P3-10 Live 联调记录、已解决项和剩余边界 |
| [docs/live-integration-acceptance.md](docs/live-integration-acceptance.md) | 2026-12-03 P2/P3 真实后端联调证据、修复与遗留项 |
| [docs/ai-observability.md](docs/ai-observability.md) | 代码评审 AI 审计轨迹、实时事件流与只读工具调用 |
| [docs/phase1-acceptance.md](docs/phase1-acceptance.md) | Phase 1 验收、回填/预览/加任务证据与上线检查 |
| [docs/frontend-design-guidelines.md](docs/frontend-design-guidelines.md) | **当前 P1 页面设计协作基准**：视觉、布局、动效、细节与文字内容 |
| [design/p2p3/README.md](design/p2p3/README.md) | **P2 / P3 规划原型**：页面、主流程、异常状态、数据口径与工程边界 |
| [docs/01-产品与功能.md](https://github.com/QingTong1-ops/PersistLog/blob/backend-main/docs/01-产品与功能.md) | 产品范围、功能规格、验收 |
| [docs/02-技术设计.md](https://github.com/QingTong1-ops/PersistLog/blob/backend-main/docs/02-技术设计.md) | 架构、数据、API、算法 |
| [docs/openapi.json](https://github.com/QingTong1-ops/PersistLog/blob/backend-main/docs/openapi.json) | 当前后端契约 |

---

**维护者**：恒序 persistLog  
**最后更新**：2026-11-27
