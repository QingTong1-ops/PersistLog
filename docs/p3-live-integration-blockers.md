# P3 Live 联调记录

核对日期：2026-12-03。

## 结论

P3 五组能力的真实主链已完成联调：每日提问、错题复习、复习设置、诊断/路线生成与确认、能力证据与来源。后端 P3 M4–M8 已交付；前端 P3-10 主链完成，剩余项是异常/权限/时区/并发回归和真实模型质量样本。

## 已验证主链

| 能力 | 真实端点 | 验证结果 |
| --- | --- | --- |
| 每日提问 | `GET /quizzes/today`、`PUT .../draft`、`POST .../submit`、`POST /quizzes/followups/{id}/answer`、`POST .../timer`、`POST .../feedback/retry` | 生成轮询、草稿/提交、反馈轮询、2 个追问分别作答、追问反馈、计时暂停/恢复、失败重试均通过 |
| 错题复习 | `GET /reviews/overview`、`GET /reviews/settings`、`GET /mistakes`、`POST /reviews/sessions`、`PUT .../items/{id}/draft`、`POST .../reveal`、`POST .../result`、`POST .../end` | 列表/知识点筛选、会话创建、回忆草稿、展开参考、评级、自动完成 3 题均通过 |
| 复习设置 | `POST /reviews/settings/preview`、`PUT /reviews/settings`、`POST /reviews/settings/reset` | 预览不落库、版本化保存、恢复默认均通过 |
| 路线生成 | `POST /routes/generate`、`GET /routes/generations/{id}`、`POST .../retry`、`POST .../preview`、`PATCH .../stages/{id}/lock`、`POST .../adjust`、`POST .../confirm` | 真实 AI 生成、轮询、重试、预览、锁定、局部调整、确认创建草稿均通过 |
| 能力证据 | `GET /dashboard/capabilities`、`GET /capabilities/{code}`、`GET /capabilities/{code}/evidence`、`GET /capability-evidence/{id}/source` | 看板、详情、证据列表、来源摘要与来源可用状态均通过 |

## 本次修复

- 复习会话项使用后端 `ReviewSessionItem.id`（不是 `mistake.id`）调用草稿/展开/评级端点。
- `/mistakes?due=due` 使用后端约定值，不再发送 `due=true`；知识点筛选改为后端返回的知识点 ID。
- 复习总览新增 `knowledge_points` 和 `question_types`，筛选项由服务端枚举驱动。
- 能力证据写入时把 AI 生成的中文能力名（如“系统设计”）规范化为英文编码（`system_design`），避免证据被静默丢弃。
- 提问上下文向模型只提供规范化后的能力编码，并在提示词中要求逐字使用。
- 提问会话状态补充 `generating`，反馈/追问反馈按 `queued/running` 自动轮询；失败时提供重试。
- 前端支持一条回答下的多个追问，并分别提交。
- 后端 MySQL 连接统一使用 UTC 会话时区，修正 `CURRENT_TIMESTAMP` 默认值与 API `Z` 时间戳不一致导致的 8 小时偏移。
- 路线阶段展示改用阶段序号（后端为 UUID），局部调整改为选择阶段后统一编辑，避免 Mock 专属 `stage-2` 判断。
- P2 代码练习 Live 适配器全部接通（草稿、提交、异步评审、五维评分、证据、改进、追问、重试、趋势）。

## 仍待处理

1. 真实 AI 偶发 JSON 解析失败或质量门禁拒绝：提问/追问/评审已有重试入口，路线生成失败后需要用户手动“重新生成”；重试仍可能再次失败。
2. 追问没有独立的草稿接口，Live 只支持直接提交追问回答。
3. 计时由后端在会话生成后自动开始；前端的 `start` 语义在 Live 下不会出现，`pause`/`resume` 已验证。
4. 权限越权、跨时区、并发评级、多标签页冲突和限流异常尚未做全量回归。
5. 历史本地库中在 UTC 会话修复前写入的时间戳仍偏移 8 小时，需要一次性迁移或重建数据。
6. 未跑真实模型黄金样本评测；当前只验证了接口链路和若干真实调用。

## 复现

```bash
# 后端（MySQL 3306、Redis 6379）
cd backend
.venv/bin/python -m uvicorn app.main:app --host 127.0.0.1 --port 8000
.venv/bin/celery -A app.worker.celery_app worker --loglevel=info --pool=solo

# 前端
cd frontend
pnpm dev:live
# 浏览器打开 http://localhost:3000/login
```
