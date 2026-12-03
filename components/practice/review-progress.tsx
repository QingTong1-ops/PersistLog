"use client";
/* eslint-disable react-hooks/set-state-in-effect -- hydrate only the process-summary UI preference. */
import { useEffect, useState } from 'react';
import { Button } from '@/components/ui';
import type { AIRun, ReviewDetail, ReviewStep } from '@/lib/practice/types';
import type { LiveReviewEvent } from '@/lib/practice/events';
import { Status, dateLabel } from './common';
import { IS_MOCK } from '@/lib/config/data-source';
import styles from './practice.module.css';

export function ReviewProgress({ data, refresh, loading, live = [] }: { data: ReviewDetail; refresh: () => void; loading: boolean; live?: LiveReviewEvent[] }) {
  const { selected: attempt, submission } = data;
  const key = 'persistlog:practice:review-ui:' + submission.id + ':' + attempt.id;
  const [choice, setChoice] = useState<boolean | null>(null);
  useEffect(() => { try { const value = sessionStorage.getItem(key); setChoice(value === null ? null : value === 'open'); } catch { /* storage is optional for UI preference */ } }, [key]);
  const processing = ['pending', 'reviewing'].includes(attempt.status);
  const open = choice ?? processing;
  return <section className={styles.card} aria-labelledby="review-progress-title">
    <div className={styles.head}><div><h2 id="review-progress-title">第 {attempt.number} 次评审 · {processing ? '处理中' : '处理已结束'}</h2><p>{dateLabel(attempt.createdAt)} · {IS_MOCK ? 'Mock 模拟，不调用 AI' : '后台静态评审'}</p>{!IS_MOCK && (data.model || data.promptVersion) && <p className={styles.muted}>模型 {data.model ?? '未记录'} · 提示词 {data.promptVersion ?? '—'} · 评分规范 {data.rubricVersion ?? '—'}</p>}</div><Status value={attempt.status} /></div>
    {processing && <p className={styles.notice} role="status">{IS_MOCK ? '提交已保存，正在模拟异步评审。' : '提交已保存，评审在后台执行。'}可以离开此页，稍后通过同一地址恢复查看。</p>}
    <div className={styles.head}><span>{data.stage}</span><span className={styles.muted}>{data.progress}%</span></div>
    <div className={styles.track} role="progressbar" aria-label="评审进度" aria-valuemin={0} aria-valuemax={100} aria-valuenow={data.progress}><span style={{ width: data.progress + '%' }} /></div>
    {(processing || live.length > 0 || data.steps.length > 0) && <LiveTrace events={live} processing={processing} steps={data.steps} aiRun={data.aiRun} />}
    <details className={styles.process} open={open}><summary onClick={e => { e.preventDefault(); const next = !open; setChoice(next); try { sessionStorage.setItem(key, next ? 'open' : 'closed'); } catch { /* preference only */ } }}>评审过程摘要 · 读取范围与处理步骤</summary>
      <ol>{data.steps.length ? data.steps.map(step => <li key={step.order} data-done={step.status === 'succeeded'}>{step.name} · {step.status === 'succeeded' ? '已完成' : step.status === 'running' ? '进行中' : step.status === 'failed' ? '失败' : '待处理'}{step.detail ? ' · ' + step.detail : ''}</li>) : ['接收题目、自测和复杂度说明', '读取 ' + submission.input.fileName + ' · ' + submission.input.code.split('\n').length + ' 行', '静态分析与自测对照', '整理评分、证据和改进方向'].map((text, i) => <li key={text} data-done={data.progress >= (i + 1) * 25}>{text} · {data.progress >= (i + 1) * 25 ? '已完成' : attempt.status === 'failed' ? '未完成' : '待处理'}</li>)}</ol>
      <p className={styles.muted}>只展示后端读取范围和步骤，不展示或伪造模型内部思维链。</p>
    </details>
    {data.aiRun && <AiRunPanel run={data.aiRun} />}
    <div className={styles.footer}><span className={styles.muted}>最后读取：{dateLabel(data.updatedAt)}</span><Button size="sm" onClick={refresh} disabled={loading}>刷新进度</Button></div>
  </section>;
}

const OUTCOME_LABELS: Record<string, string> = { accepted: '通过', needs_review: '需人工复核', rejected: '拒绝', schema_invalid: '结构不合法', provider_error: '模型服务错误' };
const QUALITY_LABELS: Array<[keyof NonNullable<AIRun['quality']>, string]> = [['grounding', '依据'], ['completeness', '完整'], ['consistency', '一致'], ['safety', '安全']];
function AiRunPanel({ run }: { run: AIRun }) {
  const tokens = run.tokenUsage ?? {};
  return <details className={styles.process}><summary>AI 运行轨迹 · 尝试、校验与用量</summary>
    <div className={styles.meta}>
      <span>状态：{run.status}</span>
      {run.latencyMs != null && <span>总耗时：{run.latencyMs} ms</span>}
      {tokens.total_tokens != null && <span>Token：{tokens.total_tokens}（输入 {tokens.prompt_tokens ?? '—'} / 输出 {tokens.completion_tokens ?? '—'}）</span>}
      {run.qualityScore != null && <span>质量分：{Math.round(run.qualityScore * 100)} / 100</span>}
    </div>
    {run.quality && <p className={styles.muted}>质量决策：{OUTCOME_LABELS[run.quality.decision ?? ''] ?? run.quality.decision ?? '—'} · {QUALITY_LABELS.map(([key, label]) => `${label} ${run.quality?.[key] == null ? '—' : Math.round(Number(run.quality[key]) * 100) + '%'}`).join(' · ')}</p>}
    <ol className={styles.list}>{run.attempts.map(attempt => <li key={attempt.attempt}><strong>第 {attempt.attempt} 次 · {OUTCOME_LABELS[attempt.outcome] ?? attempt.outcome}</strong>
      {attempt.usage?.total_tokens != null && <span className={styles.muted}> · {attempt.usage.total_tokens} token</span>}
      {attempt.code && <span className={styles.muted}> · {attempt.code}</span>}
      {(attempt.issues ?? []).map((issue, index) => <p key={index} className={styles.muted}>{issue.code}：{issue.message}</p>)}
      {(attempt.errors ?? []).map((error, index) => <p key={index} className={styles.muted}>{error.msg}</p>)}
    </li>)}</ol>
    {run.errorCode && <p className={styles.error} role="alert">{run.errorCode}：{run.errorDetail ?? '未提供详情'}</p>}
    <p className={styles.muted}>只展示运行审计与校验结果，不展示或伪造模型内部思维链。</p>
  </details>;
}

const EVENT_LABELS: Record<string, string> = { attempt_started: '开始尝试', attempt: '尝试结果', quality: '质量校验', done: '评审完成', tool_call: '调用工具', tool_result: '工具结果', run: '模型运行', step: '步骤' };
function LiveTrace({ events, processing, steps, aiRun }: { events: LiveReviewEvent[]; processing: boolean; steps: ReviewStep[]; aiRun: AIRun | null }) {
  const delta = events.filter(event => event.type === 'delta').map(event => String(event.text ?? '')).join('');
  const liveRows = events.filter(event => !['delta', 'heartbeat', 'snapshot'].includes(event.type));
  const fallbackRows = steps.map(step => ({ type: 'step', step }));
  const rows = liveRows.length ? liveRows : fallbackRows;
  const tools = steps.filter(step => step.name.startsWith('工具：')).length || liveRows.filter(event => event.type === 'tool_call').length;
  const recent = rows.slice(-6);
  const attempts = aiRun?.attempts ?? [];
  const summary = liveRows.length
    ? `${processing ? '进行中' : '已结束'} · 已接收 ${liveRows.length} 个事件${tools ? ` · ${tools} 次工具` : ''}${delta ? ` · ${delta.length} 字` : ''}`
    : `${processing ? '进行中' : '已结束'} · ${steps.length} 个步骤${tools ? ` · ${tools} 次工具` : ''}`;
  return <details className={styles.liveTrace} aria-live="polite">
    <summary><strong>实时过程</strong><span className={styles.liveMeta}>{summary}</span></summary>
    {recent.length > 0 && <ul className={styles.liveList}>{recent.map((event, index) => <li key={index}>{liveEventText(event as LiveReviewEvent)}</li>)}</ul>}
    {attempts.length > 0 && <p className={styles.liveMeta}>尝试 {attempts.map(attempt => `第 ${attempt.attempt} 次 · ${OUTCOME_LABELS[attempt.outcome] ?? attempt.outcome}`).join(' · ')}</p>}
    {delta && <details className={styles.process}><summary>模型原始输出（实时）</summary><pre className={styles.answerText}>{delta.slice(-6000)}</pre></details>}
    <p className={styles.muted}>来自后端事件流；断线或刷新后退回步骤记录。只展示运行审计与工具轨迹，不展示模型内部思维链。</p>
  </details>;
}
function liveEventText(event: LiveReviewEvent): string {
  const label = EVENT_LABELS[event.type] ?? event.type;
  if (event.type === 'step' && event.step && typeof event.step === 'object') {
    const step = event.step as { name?: string; status?: string };
    return `${label} · ${step.name ?? ''} · ${step.status ?? ''}`;
  }
  if (event.type === 'tool_call') return `${label} · ${String(event.name ?? '')}`;
  if (event.type === 'tool_result') return `${label} · ${String(event.name ?? '')}：${String(event.summary ?? '完成')}`;
  if (event.type === 'attempt') return `${label} · 第 ${String(event.attempt ?? '')} 次 · ${String(event.outcome ?? '')}`;
  if (event.type === 'quality' && event.quality && typeof event.quality === 'object') return `${label} · ${String((event.quality as { decision?: string }).decision ?? '')}`;
  if (event.type === 'run') return `${label} · ${String(event.status ?? '')}`;
  return label;
}
