# 代码评审可观测性：A → B → C

日期：2026-12-03。目标是把代码评审从“提交后等结果”变成可审计、可实时观察、可查看工具调用的过程。

## A. AI 运行审计轨迹

后端在 `GET /api/v1/practice/evaluations/{id}` 的响应中新增 `ai_run`：

- `provider` / `model` / `prompt_version` / `schema_version` / `status`
- `latency_ms`、`token_usage`（输入 / 输出 / 总计）
- `quality`（`grounding` / `completeness` / `consistency` / `safety` / `decision`）
- `validation.attempts`（每次尝试的 outcome、issues、usage、错误）
- `error_code` / `error_detail`

数据来自 `ai_runs`；不返回 `input_snapshot`、完整 `output_json` 或模型原始推理，避免泄露用户代码和提示词。

前端在评审页“AI 运行轨迹”折叠面板中展示质量决策、各维度得分、每次尝试结果、耗时和 token 用量。

## B. 实时事件流

后端：

- `GET /api/v1/practice/evaluations/{id}/events`（`text/event-stream`），使用当前用户鉴权。
- 事件通过 Redis pub/sub 发布到 `ai:job:{job_id}`，事件类型包括：
  - `snapshot`：订阅时的评审状态与步骤
  - `step`：准备快照 / AI 静态评审 / 校验 / 保存
  - `delta`：模型流式输出的原始 JSON 片段（非工具模式）
  - `attempt_started` / `attempt` / `quality`
  - `tool_call` / `tool_result`（C）
  - `done` / `heartbeat`
- Provider 使用 `stream: true`（`stream_options.include_usage`）时增量输出；非流式或工具模式则没有 `delta`，但仍有步骤/工具事件。
- Redis 不可用时只记录日志，评审继续执行；前端流失败时保留原有轮询。
- SSE 响应使用 `Cache-Control: no-cache, no-transform`，避免 Next 生产代理的 gzip 缓冲把事件攒到评审结束后一次性下发。

前端：

- `lib/api/client.ts` 的 `streamSSE` 用 `fetch + ReadableStream` 读取事件（`EventSource` 无法带 Authorization）。
- 评审页在运行中打开事件流，以一行可折叠的“实时过程”显示事件数、工具次数和耗时摘要；展开后可看最近事件和模型原始输出（嵌套折叠）；`done` 后刷新最终结果。
- 实时行默认折叠，避免把流式过程当作正文铺开；计数会随事件到达实时更新。

## C. 只读工具调用

评审 Provider 包装为 `CodeReviewToolProvider`，模型可调用以下工具：

| 工具 | 作用 | 限制 |
| --- | --- | --- |
| `read_code_lines(start_line, end_line)` | 读取提交代码的行范围 | 最多 120 行 / 12000 字符 |
| `search_code(query, max_results)` | 字面量、不区分大小写搜索 | 最多 20 条命中 |
| `list_symbols()` | 列出函数/类/接口及行号 | 最多 200 个 |
| `self_test_summary()` | 读取用户声明的自测信息 | 只是声明，不执行 |

安全边界：

- 工具只读取 `CodeSubmission.code_text` 和提交时的 `self_test` 快照。
- 不执行代码、不运行测试、不访问网络或外部系统。
- 最多 4 轮工具调用、8 次工具调用；超过后强制模型输出最终 JSON。
- 工具输出会作为 `tool` 消息回给模型；最终结果仍经过原有 Schema + 质量门禁。

持久化与展示：

- 工具调用追加到 `job.steps_json` / `evaluation.process_steps_json`，名称如“工具：list_symbols”。
- 实时事件流同时推送 `tool_call` / `tool_result`，前端“实时过程”面板展示。
- AiRun 的 `token_usage` 汇总所有工具轮次。

## 真实联调样例

对一段包含 `Cache` 类和 `normalize_key` 函数的 Python 提交：

- 模型依次调用 `list_symbols`、`self_test_summary`、`read_code_lines`；
- 工具结果分别返回“识别到 5 个函数/类定义”“已读取自测信息”“读取 cache.py 第 1–25 行”；
- 评审最终 65 分，`ai_run.token_usage.total_tokens=15257`，`validation.attempts[0].outcome=accepted`；
- 评审页“评审过程摘要”中可看到 4 个流水线步骤 + 3 个工具步骤。

## 仍未实现

1. 不展示模型原始 chain-of-thought / `reasoning_content`，只展示审计、校验和工具轨迹。
2. 工具调用期间没有 token 级流式输出；工具模式只有事件流。
3. 工具集合固定为只读代码检查，未开放执行代码、运行测试或访问网络。
4. 事件流依赖 Redis；Redis 不可用时退化为轮询。
5. 工具调用轮次/次数是固定上限，未按代码规模动态调整。
