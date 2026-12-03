# P2 页面接入矩阵

状态：2026-12-03，P2 Live 适配器已接入真实后端；主链已联调。

| 页面/组件 | 领域能力 | Mock | Live |
| --- | --- | --- | --- |
| `/practice` / 提交历史 | 概览、状态筛选、分页、待改进 | 独立会话存储查询 | `GET /practice/overview`、`GET /practice/submissions`、`GET /practice/improvements` |
| `/practice/new` / 表单 | 草稿、读取文本、自测、授权、创建快照 | 校验、版本冲突、幂等提交 | `GET/POST/PATCH/DELETE /practice/drafts`、`POST /practice/submissions`、`PUT /consents` |
| `/practice/[id]` / 评审 | 快照、进度、重试、历史版本 | 时间驱动的明确模拟，追加评审 | `GET /practice/submissions/{id}`、`GET .../evaluations`、`GET /practice/evaluations/{id}`、`GET /jobs/{id}`、`POST .../evaluations` |
| 结果/证据/改进/追问 | 五维评分、定位、标记与回答 | 预置结果，持久化模拟写入 | `GET /practice/evaluations/{id}`、`PATCH /practice/improvements/{id}`、`POST /practice/followups/{id}/answer` |
| `/dashboard` 代码区块 | 7/30 天统计、最近提交 | 同一 Mock 数据集聚合 | `GET /dashboard/code-trends?days=7\|30` |

模型在 `lib/practice/types.ts`，前端 DTO 与后端字段的映射集中在 `lib/practice/live.ts`。`repository.ts` 仍是页面唯一的数据接口；Live 失败不会回退 Mock。

## 关键映射

- 状态：`pending←queued/not_started`、`reviewing←running`、`succeeded←succeeded`、`insufficient←not_evaluated`、`failed←failed`、`needs_review←needs_review`。
- 筛选：前端 `pending/succeeded/insufficient/failed/all` 映射到后端 `pending/reviewed/not_evaluated/failed/all`。
- 分页：前端 `page/pageSize=5` ↔ 后端 `limit/offset` 与 `{items,total,limit,offset}`。
- 版本域：草稿用 `Draft.version`，改进项用 `Improvement.version`，追问用 `Followup.version`；不再复用 attempt 版本。
- 提交成功后显式删除对应草稿，避免旧草稿再次恢复；提交使用 `Idempotency-Key`。
- 趋势 `self_test_pass_rate` 由 0–1 转百分比，并按日期区间补齐空点。

## 口径与边界

- 提交快照不可编辑；修改只能新建提交或复制为草稿。
- 代码评审异步执行，前端轮询 job；`review_status` 在运行期可能仍为 `queued`，详情状态以 evaluation/job 为准。
- 未提供自测时正确性/测试维度不评分，总分和等级为空；`not_evaluated` 只表示证据不足，不是 0 分。
- 改进项和追问的写入失败会返回版本冲突；页面会刷新并提示，不自动重放旧写入。
- 真实 AI 偶发失败由“重新评审”重试；不伪造评分、证据或改进。
