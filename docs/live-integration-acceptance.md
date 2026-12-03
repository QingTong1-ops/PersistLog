# P2/P3 真实后端联调验收记录

日期：2026-12-03。环境：macOS、MySQL 3306、Redis 6379、FastAPI 8000、Next.js 3000、真实 DeepSeek Provider（`AI_PROVIDER=deepseek`）。前端使用 `pnpm dev:live`，后端通过 Next rewrite 访问 `/api/v1`。

## 验收范围

| 项 | 结果 |
| --- | --- |
| 后端全量测试 | 198 项通过（含新增能力编码规范化测试） |
| 前端 `typecheck:mock` / `typecheck:live` | 通过 |
| 前端 `build:mock` / `build:live` | 通过 |
| 前端领域测试 `tests/modes/*.test.cjs` | 43 项通过 |
| 无头浏览器验收（quiz/review/route/capability/practice） | 通过 |
| P1 登录、今日、看板 | 通过 |
| P2 提交 → 异步评审 → 评分/证据/改进/追问 → 重试 | 通过 |
| P3 提问 → 反馈 → 多追问 → 追问反馈 | 通过 |
| P3 复习列表 → 会话 → 回忆/展开/评级 → 完成 | 通过 |
| P3 复习设置预览/保存/恢复默认 | 通过 |
| P3 路线生成 → 轮询/重试 → 预览/锁定 → 确认草稿 | 通过 |
| P3 能力看板 → 详情 → 证据 → 来源 | 通过 |

## 真实调用证据（摘要）

- P2 提交「反转链表」后异步评审返回 91 分 / A，五维评分、3 条证据、3 条改进、3 条追问均成功渲染；勾选改进项返回“改进状态已保存”。
- P2 追问回答保存成功；点击“重新评审”追加第 2 次评审并完成轮询。
- P2 另一次提交「两数之和」返回 81 分 / B+，证明评分来自真实评审而非预置数据。
- P3 每日提问真实生成 4 题（`capability_code` 为 `system_design`）；回答 51 分、18 分，追问反馈 4 分；两名追问可分别填写。
- P3 复习完成 3 道到期题，会话自动结束；设置预览、保存、恢复默认均成功。
- P3 路线真实生成 12 周 / 36 任务草案；预览切换每日 180 分钟、锁定第 1 阶段、确认后创建路线草稿 `0d7348ec-...`。
- P3 能力看板在 4 条 `system_design` 证据后评估为 28.3 分、置信度 0.8；证据来源弹出层显示来源可用及摘要字段。

## 本次修复

### 前端

- P2 `lib/practice/live.ts` 从 `NOT_CONNECTED` 改为完整真实适配器：草稿列表/详情、创建/更新/删除、不可变提交、异步评审、证据、改进、追问、重试、趋势。
- P2 版本域改为改进项/追问各自的 `version`；修复原先使用 attempt 版本导致的 409。
- P2 评审详情只对终态展示结果，运行中不再提前渲染空评分卡；轮询使用后端 job 的 `progress/stage/steps`。
- P3 复习会话使用 session item id；修复 `due=true` → `due=due`；知识点/问题类型筛选改由后端枚举驱动。
- P3 提问补充 `generating` 状态、反馈与追问反馈轮询、失败重试、多追问；Live 下隐藏不支持的“保存追问草稿”。
- P3 路线阶段使用序号而非 UUID 末位；局部调整改为“选择阶段 + 单编辑区”；Live 文案与授权提示修正。
- 能力证据弹层新增“查看来源”，调用 `/capability-evidence/{id}/source` 并展示允许返回的摘要。
- P2/P3 页面文案按 Mock/Live 分支，Live 不再显示“演示/不调用 AI/接口待接入”等错误提示。

### 后端

- `capability_service.normalize_capability_code`：接受英文编码、中文名称和带空白的输入；证据写入、代码提交能力标签、工程任务证据统一规范化，未知值才忽略。
- 提问上下文只提供规范化能力编码，提示词要求逐字使用；题目落库前再次规范化。
- MySQL 连接 `init_command=SET time_zone='+00:00'`，使 `CURRENT_TIMESTAMP` 默认值与 API 的 UTC `Z` 序列化一致。
- 复习总览新增 `knowledge_points` 与 `question_types`，供前端筛选使用。

## 剩余边界

1. 真实 AI 输出仍可能 JSON 解析失败或触发质量门禁；重试入口已补齐，但路线生成需要用户手动重新生成。
2. 追问草稿没有后端端点；Live 仅支持直接提交追问回答。
3. 计时在会话生成后由后端自动开始；`start` 语义只存在于 Mock。
4. 权限越权、跨时区、并发评级、多标签页冲突、限流异常尚未全量回归。
5. 在 UTC 会话修复前写入的历史时间戳仍偏移 8 小时；开发库已通过重置/新建数据规避，生产需一次性迁移。
6. 未完成真实模型黄金样本评测与 P3-10 阶段发布评审。

## 复现

```bash
cd backend
.venv/bin/python -m uvicorn app.main:app --host 127.0.0.1 --port 8000
.venv/bin/celery -A app.worker.celery_app worker --loglevel=info --pool=solo

cd ../frontend
pnpm dev:live
```

浏览器打开 `http://localhost:3000/login`。联调使用本地开发库中新建的账号；复习会话验证前在开发库把该账号的 `mistakes.next_due_date` 调整为当天（仅测试数据）。
