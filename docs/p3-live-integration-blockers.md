# P3 Live 联调前置条件

核对日期：2026-11-28。

## 当前状态

- 前端 P3-03～09 Mock 页面和领域测试已完成；能力、复习、路线和提问的 Live repository 已开始接入，仍需真实主链回归。
- 本轮开始前未发现 `127.0.0.1:8000` 监听进程；后端启动后已开始真实 P3 请求验证，完整主链仍未收尾。
- 本地 OpenAPI 已包含提问、复习/错题、路线生成/草案和能力证据路径；“OpenAPI 有路径”不等于前端已经联调完成。

2026-11-28 已验证：前端 Live 登录成功；`/dashboard/capabilities` 实际请求和响应映射通过；`/reviews/settings`、`/reviews/overview`、`/mistakes` 已通过直接 HTTP 读取。提问与路线生成仍受独立 AI 授权影响，当前演示账号只有 `ai_import` 授权。

## 需要后端提供/确认

### 1. 可访问的联调环境

本地方式：

```powershell
cd D:\code\persistLog\persistLog
.\.venv\Scripts\python.exe -m uvicorn app.main:app --reload --port 8000
```

前端继续使用 `.env.local` 的同源配置：`NEXT_PUBLIC_API_BASE_URL=/api/v1`，Next rewrite 指向 `http://127.0.0.1:8000`。需要一个可登录、已初始化 P1/P3 测试数据的账号；当前文档中的演示账号为 `demo@persistlog.dev` / `Demo2026!`，请确认数据库中仍可用。

### 2. 提问接口需要确认的语义

- `POST /quizzes/sessions/{session_id}/questions/{question_id}/submit` 当前请求模型没有独立的反馈/AI 授权 scope、版本和撤回状态；前端 Mock UI 有独立授权勾选。需要确认授权是否由其他接口/用户 consent 统一承担，或补充字段。
- `POST /quizzes/sessions/{session_id}/timer` 只接受 `pause` / `resume`；前端 Mock 有 `start`。需要确认新会话是否已经自动开始计时，还是需要新增 start 语义。
- 反馈、追问和答案状态的异步完成/失败/重试状态需要提供可稳定轮询的字段语义；前端不能用固定延时模拟 Live 结果。

### 3. 复习接口需要确认的语义

- 前端筛选的 `knowledge` / `errorType` 需要映射到后端 `knowledge_point_id` / `question_type` 的真实枚举或 ID；当前不能把展示文案直接当作 API 值。
- 后端 `due_priority` 使用 `due_first` / `alternate`，前端模型使用 `due-first` / `alternate`，Live 适配器需要固定映射。
- 复习结果后端使用 `certain`，前端交互使用 `correct`；需要确认最终阶段、次日重现、超额顺延和并发冲突的返回字段。
- `ReviewSessionOut` 的 `ReviewItemOut` 是权威状态；前端需按该响应映射，不继续使用 Mock 的 `MistakeRecord` 推导阶段和日期。

### 4. 路线生成接口需要确认的语义

- `/routes/generate` 请求当前没有显式幂等键；确认后端使用 `request_id`、任务 ID 还是其他幂等机制避免重复生成。
- 诊断/生成任务的状态轮询终态、失败重试是否创建新 request、原请求与新草案的关联需要确认。
- `RouteDraftOut.structure` 的真实阶段/周/任务结构需要映射到前端展示；Mock 当前使用简化阶段模型，不能直接作为 Live DTO。
- `RouteConfirmRequest.confirmation_id` 的幂等语义、版本冲突和“只创建草案不激活”边界需要后端确认。

### 5. 能力接口需要确认的语义

- 后端 source type 使用 `code_review`、`quiz_answer`、`engineering_task`、`self_assessment`、`external_assessment`；前端展示模型需要固定映射，不应把 `code` 等 Mock 值直接发送给后端。
- `readiness`、`coverage`、`evidence_count`、`all_evidence_count` 的口径需以响应和规则版本为准；前端不会自行计算。
- 证据来源 `available=false`、权限不足、来源失效和撤回授权时的内容隐藏规则需要确认；前端只展示后端允许返回的摘要。
- `route_id` 筛选、评估版本、重新评估任务是否异步及其权限范围需要确认。

## 联调顺序

1. 后端启动并确认账号/数据库/时区；先验证 `/auth/login`、`/auth/me`、`/today`。
2. 前端先接能力只读 GET：能力概览 → 能力详情/证据 → 来源；确认空分数、权限和失效状态。
3. 接复习只读和设置读写，再接复习会话写入；验证版本冲突、配额、跨日和重复评级。
4. 接路线生成任务与草案读写；验证轮询、重试、容量阻断、锁定、确认幂等和不激活当前路线。
5. 接每日提问真实回答/反馈/追问/计时；验证授权、反馈异步状态、错题来源和今日会话恢复。
6. 完成 P1/P2/P3 回归与 P3-10 阶段发布记录。

未完成真实主链、授权和异常回归前，不把 P3 阶段标记为真实联调完成；未接入的接口仍保持不可用边界。
