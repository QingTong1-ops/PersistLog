"use client";

import { useEffect, useMemo, useState, type FormEvent } from 'react';
import { Button, PageHeader, Tag } from '@/components/ui';
import { LearningBoundary } from '@/components/learning/boundary';
import { withRouteGeneration } from '@/lib/route-generation/service';
import { ROUTE_GENERATION_LIVE_AVAILABLE } from '@/lib/route-generation/live';
import { DEFAULT_ROUTE_INPUT, validateGenerationInput } from '@/lib/route-generation/validation';
import { type GenerationRecord, type RouteDraft, type RouteGenerationInput, type RouteIntensity } from '@/lib/route-generation/types';
import { IS_MOCK } from '@/lib/config/data-source';
import styles from './route-generation.module.css';

const errorText = (cause: unknown) => cause instanceof Error ? cause.message : '操作失败，已保留当前输入，请重试。';

export function RouteGenerationView({ requestId, draftId }: { requestId?: string; draftId?: string }) {
  return <LearningBoundary title="诊断与路线生成" liveAvailable={ROUTE_GENERATION_LIVE_AVAILABLE}><RouteGenerationClient requestId={requestId} draftId={draftId} /></LearningBoundary>;
}

function RouteGenerationClient({ requestId: initialRequestId, draftId: initialDraftId }: { requestId?: string; draftId?: string }) {
  const [input, setInput] = useState<RouteGenerationInput>(DEFAULT_ROUTE_INPUT);
  const [requestId, setRequestId] = useState(initialRequestId);
  const [generation, setGeneration] = useState<GenerationRecord>();
  const [draft, setDraft] = useState<RouteDraft>();
  const [step, setStep] = useState(initialDraftId ? 2 : initialRequestId ? 1 : 0);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const [message, setMessage] = useState('');
  const [formErrors, setFormErrors] = useState<Record<string, string>>({});
  const [intensity, setIntensity] = useState<RouteIntensity>(DEFAULT_ROUTE_INPUT.intensity);

  useEffect(() => {
    if (!requestId) return;
    let disposed = false;
    let timer: ReturnType<typeof setTimeout> | undefined;
    const read = async () => {
      try {
        const snapshot = await withRouteGeneration(api => api.generation(requestId));
        if (disposed) return;
        setGeneration(snapshot.generation); setDraft(snapshot.draft ?? undefined);
        if (snapshot.draft) { setInput(snapshot.draft.input); setIntensity(snapshot.draft.input.intensity); setStep(1); }
        if (snapshot.generation.status === 'queued' || snapshot.generation.status === 'running') timer = setTimeout(read, 800);
        else if (snapshot.generation.status === 'failed') setError(snapshot.generation.error ?? '路线生成失败，请重试。');
      } catch (cause) { if (!disposed) setError(errorText(cause)); }
    };
    void read(); return () => { disposed = true; if (timer) clearTimeout(timer); };
  }, [requestId]);

  useEffect(() => {
    if (!initialDraftId || draft) return;
    void withRouteGeneration(api => api.draft(initialDraftId)).then(value => { setDraft(value); setInput(value.input); setIntensity(value.input.intensity); setStep(1); }).catch(cause => setError(errorText(cause)));
  }, [draft, initialDraftId]);

  const capacityLabel = useMemo(() => draft ? `${draft.input.weeks} 周 · 每日 ${draft.input.dailyMinutes} 分钟 · 有效容量约 ${draft.capacity.availableHours} 小时` : '', [draft]);
  function update<K extends keyof RouteGenerationInput>(key: K, value: RouteGenerationInput[K]) { setInput(current => ({ ...current, [key]: value })); setFormErrors(current => ({ ...current, [key]: '' })); setMessage(''); }
  async function submit(event: FormEvent) {
    event.preventDefault(); const next = { ...input, intensity }; const errors = validateGenerationInput(next); setFormErrors(errors); setError(''); if (Object.keys(errors).length) return; setBusy(true); setMessage('');
    try { const created = await withRouteGeneration(api => api.create(next, crypto.randomUUID())); setInput(next); setRequestId(created.requestId); setGeneration(created); setStep(1); window.history.replaceState(null, '', `/routes/generate?request=${encodeURIComponent(created.requestId)}`); setMessage(IS_MOCK ? '已保存输入，正在生成演示诊断与路线草案；可离开页面后通过 URL 恢复。' : '已提交生成任务，正在调用 AI 生成诊断与路线草案；可离开页面后通过 URL 恢复。'); }
    catch (cause) { setError(errorText(cause)); } finally { setBusy(false); }
  }
  async function retry() { if (!requestId) return; setBusy(true); setError(''); try { const next = await withRouteGeneration(api => api.retry(requestId, crypto.randomUUID())); setRequestId(next.requestId); setGeneration(next); setDraft(undefined); window.history.replaceState(null, '', `/routes/generate?request=${encodeURIComponent(next.requestId)}`); } catch (cause) { setError(errorText(cause)); } finally { setBusy(false); } }
  async function reloadDraft() { if (!draft) return; setBusy(true); try { const latest = await withRouteGeneration(api => api.draft(draft.id)); setDraft(latest); setInput(latest.input); setIntensity(latest.input.intensity); setMessage('已读取最新草案版本。'); } catch (cause) { setError(errorText(cause)); } finally { setBusy(false); } }
  return <div className="view"><div className={styles.page}><PageHeader title="诊断与路线生成" description="从背景、目标和困境生成路线草案，调整并确认后才进入计划。" side={<Tag variant="outline">不会覆盖执行中的路线</Tag>} />
    <p className={styles.notice}>{IS_MOCK ? 'Mock 演示 · 不调用 AI，不上传简历或项目，不创建真实路线。确认只创建本地演示草案，不自动替换当前执行路线。' : '会调用 AI 生成诊断与草案；确认只创建新的路线草案，不自动激活或覆盖当前执行路线。'}</p>
    <ol className={styles.stepper} aria-label="路线生成步骤">{['填写背景', '预览与调整', '确认草案'].map((label, index) => <li className={styles.step} data-active={step === index} data-done={step > index} key={label}>{index + 1}. {label}</li>)}</ol>
    {error && <div className={styles.error} role="alert">{error}<div className={styles.actions}>{generation?.status === 'failed' ? <Button onClick={retry} disabled={busy}>重新生成</Button> : null}<Button onClick={reloadDraft} disabled={busy || !draft}>读取最新草案</Button></div></div>}
    {step === 0 && <InputStep input={input} intensity={intensity} errors={formErrors} busy={busy} update={update} setIntensity={setIntensity} submit={submit} />}
    {step === 1 && (draft ? <DraftStep draft={draft} capacityLabel={capacityLabel} busy={busy} setDraft={setDraft} setStep={setStep} setError={setError} setMessage={setMessage} reload={reloadDraft} /> : <GenerationProgress generation={generation} />)}
    {step === 2 && draft ? <ConfirmStep draft={draft} busy={busy} setStep={setStep} setError={setError} setMessage={setMessage} /> : null}
    {message && <p className={styles.success} role="status">{message}</p>}
  </div></div>;
}

function InputStep({ input, intensity, errors, busy, update, setIntensity, submit }: { input: RouteGenerationInput; intensity: RouteIntensity; errors: Record<string, string>; busy: boolean; update: <K extends keyof RouteGenerationInput>(key: K, value: RouteGenerationInput[K]) => void; setIntensity: (value: RouteIntensity) => void; submit: (event: FormEvent) => void }) {
  return <form className={styles.split} onSubmit={submit} noValidate><section className={styles.card}><div className={styles.head}><div><h2>背景与目标</h2><p className={styles.muted}>填写与求职相关的技能、项目、时间和当前困境。</p></div><Tag variant="neutral">{IS_MOCK ? '演示内容' : 'AI 生成'}</Tag></div><div className={styles.formGrid}><div className={styles.field}><label htmlFor="route-target-role">目标岗位</label><input id="route-target-role" value={input.targetRole} onChange={event => update('targetRole', event.target.value)} aria-invalid={!!errors.targetRole} /><p className={styles.fieldError}>{errors.targetRole}</p></div><div className={styles.field}><label htmlFor="route-target-date">目标日期</label><input id="route-target-date" type="date" value={input.targetDate} onChange={event => update('targetDate', event.target.value)} /><p className={styles.fieldError}>{errors.targetDate}</p></div><div className={styles.field}><label htmlFor="route-daily-minutes">每日可投入时间</label><select id="route-daily-minutes" value={input.dailyMinutes} onChange={event => update('dailyMinutes', Number(event.target.value))}><option value={30}>30 分钟</option><option value={90}>90 分钟</option><option value={120}>120 分钟</option><option value={180}>180 分钟</option></select><p className={styles.fieldError}>{errors.dailyMinutes}</p></div><div className={styles.field}><label htmlFor="route-weeks">路线周期</label><select id="route-weeks" value={input.weeks} onChange={event => update('weeks', Number(event.target.value))}><option value={1}>1 周</option><option value={8}>8 周</option><option value={12}>12 周</option><option value={16}>16 周</option></select><p className={styles.fieldError}>{errors.weeks}</p></div><div className={styles.field + ' ' + styles.fieldFull}><label htmlFor="route-resume">简历摘要</label><textarea id="route-resume" value={input.resumeSummary} onChange={event => update('resumeSummary', event.target.value)} /><p className={styles.fieldError}>{errors.resumeSummary}</p></div><div className={styles.field + ' ' + styles.fieldFull}><label htmlFor="route-project">项目摘要</label><textarea id="route-project" value={input.projectSummary} onChange={event => update('projectSummary', event.target.value)} /></div><div className={styles.field + ' ' + styles.fieldFull}><label htmlFor="route-dilemma">当前困境</label><textarea id="route-dilemma" value={input.dilemma} onChange={event => update('dilemma', event.target.value)} /><p className={styles.fieldError}>{errors.dilemma}</p></div><div className={styles.field}><label htmlFor="route-intensity">路线强度</label><select id="route-intensity" value={intensity} onChange={event => setIntensity(event.target.value as RouteIntensity)}><option value="light">稳健 · 每周 6 项</option><option value="standard">标准 · 每周 7 项</option><option value="intense">集中 · 每周 8 项</option></select></div><label className={styles.consent + ' ' + styles.fieldFull}><input type="checkbox" checked={input.consent} onChange={event => update('consent', event.target.checked)} /><span>{IS_MOCK ? '我确认上述示例内容用于路线生成演示。真实实现需要单独记录路线生成授权。' : '我确认上述背景将用于 AI 路线生成，并授权记录本次生成。'}</span></label><p className={styles.fieldError + ' ' + styles.fieldFull}>{errors.consent}</p></div><div className={styles.actions}><Button type="submit" variant="primary" disabled={busy}>{busy ? '正在保存…' : '查看诊断与路线草案'}</Button></div></section><div className={styles.stack}><section className={styles.card}><h2>生成后你可以</h2><ul className={styles.checkList}><li><strong>调整强度和侧重</strong>，同步查看容量变化。</li><li><strong>锁定阶段</strong>，局部调整时保持内容与顺序。</li><li><strong>保留版本</strong>，确认只创建新草案，不覆盖执行路线。</li></ul></section><section className={styles.card}><h2>求职平台入口</h2><p className={styles.muted}>只打开固定网站，不传输账户、简历、任务或错题。</p><div className={styles.actions}><a className="btn btn--sm" href="https://leetcode.cn/" target="_blank" rel="noopener noreferrer">LeetCode</a><a className="btn btn--sm" href="https://www.nowcoder.com/" target="_blank" rel="noopener noreferrer">牛客</a></div></section></div></form>;
}

function GenerationProgress({ generation }: { generation?: GenerationRecord }) { return <section className={styles.card}><h2>正在生成诊断与路线草案</h2><p className={styles.muted}>任务状态来自{IS_MOCK ? ' Mock 数据层' : '后端任务'}；不会伪造诊断内容或用前端定时器代替真实任务状态。</p><div className={styles.notice}>{generation?.status === 'running' ? '正在整理背景、目标和困境…' : '任务已接收，等待开始…'}</div></section>; }

function DraftStep({ draft, capacityLabel, busy, setDraft, setStep, setError, setMessage, reload }: { draft: RouteDraft; capacityLabel: string; busy: boolean; setDraft: (value: RouteDraft) => void; setStep: (value: number) => void; setError: (value: string) => void; setMessage: (value: string) => void; reload: () => Promise<void> }) {
  const [daily, setDaily] = useState(draft.input.dailyMinutes); const [weeks, setWeeks] = useState(draft.input.weeks); const [intensity, setIntensity] = useState<RouteIntensity>(draft.input.intensity); const [instruction, setInstruction] = useState('');
  const unlocked = draft.stages.filter(stage => !stage.locked);
  const [target, setTarget] = useState(unlocked[0]?.id ?? '');
  const activeTarget = unlocked.some(stage => stage.id === target) ? target : unlocked[0]?.id ?? '';
  async function preview() { try { const next = await withRouteGeneration(api => api.preview(draft.id, { version: draft.version, dailyMinutes: daily, weeks, intensity })); setDraft(next); setMessage('草案预览已更新；仍未确认。'); } catch (cause) { setError(errorText(cause)); } }
  async function lock(stageId: string, locked: boolean) { try { setDraft(await withRouteGeneration(api => api.lockStage(draft.id, stageId, locked, draft.version))); } catch (cause) { setError(errorText(cause)); } }
  async function adjust(stageId: string) { try { if (!instruction.trim()) { setError('请先填写局部调整说明。'); return; } setDraft(await withRouteGeneration(api => api.adjustStage(draft.id, stageId, instruction, draft.version))); setInstruction(''); setMessage('已生成局部调整预览；其他阶段保持不变。'); } catch (cause) { setError(errorText(cause)); } }
  return <div className={styles.stack}><section className={styles.card}><div className={styles.head}><div><h2>诊断摘要</h2><p className={styles.muted}>{IS_MOCK ? '预置诊断只用于展示结构，不是真实 AI 结论。' : '诊断由 AI 根据你填写的背景生成；请核对后再确认草案。'}</p></div><Tag variant="neutral">{IS_MOCK ? '产品示意' : 'AI 诊断'}</Tag></div><div className={styles.diagnosis}><div className={styles.diagnosisItem}><strong>已有基础</strong><p>{draft.diagnosis.strengths}</p></div><div className={styles.diagnosisItem}><strong>优先补足</strong><p>{draft.diagnosis.priorities}</p></div><div className={styles.diagnosisItem}><strong>表达重点</strong><p>{draft.diagnosis.expressionFocus}</p></div></div></section><section className={styles.card}><div className={styles.head}><div><h2>路线草案</h2><p className={styles.muted}>{capacityLabel} · 第 {draft.version} 版</p></div><div className={styles.actions}><label className={styles.muted}>每日<select aria-label="调整每日投入" value={daily} onChange={event => setDaily(Number(event.target.value))}><option value={30}>30 分钟</option><option value={90}>90 分钟</option><option value={120}>120 分钟</option><option value={180}>180 分钟</option></select></label><label className={styles.muted}>周期<select aria-label="调整路线周期" value={weeks} onChange={event => setWeeks(Number(event.target.value))}><option value={1}>1 周</option><option value={8}>8 周</option><option value={12}>12 周</option><option value={16}>16 周</option></select></label><select aria-label="调整路线强度" value={intensity} onChange={event => setIntensity(event.target.value as RouteIntensity)}><option value="light">稳健</option><option value="standard">标准</option><option value="intense">集中</option></select><Button size="sm" onClick={preview} disabled={busy}>更新预览</Button></div></div><div className={styles.stats}><div className={styles.stat}><span className={styles.muted}>任务总量</span><strong>{draft.stages.reduce((sum, stage) => sum + stage.taskCount, 0)}<small> 项任务</small></strong></div><div className={styles.stat}><span className={styles.muted}>预计工作量</span><strong>{draft.capacity.plannedHours}<small> 小时</small></strong></div><div className={styles.stat}><span className={styles.muted}>剩余容量</span><strong>{draft.capacity.remainingHours}<small> 小时</small></strong></div></div>{draft.issues.length ? <p className={styles.notice + ' ' + styles.warning} role="alert">{draft.issues.join(' ')} 确认按钮将保持禁用。</p> : null}<div className={styles.stack}>{draft.stages.map((stage, index) => <section className={styles.stage} data-locked={stage.locked} key={stage.id}><div className={styles.stageTitle}><div><h3>第 {index + 1} 阶段 · {stage.title}</h3><span className={styles.stageMeta}>第 {stage.weekStart}–{stage.weekEnd} 周 · {stage.taskCount} 项任务 · {Math.round(stage.minutes / 60 * 10) / 10} 小时</span></div><label className={styles.consent}><input type="checkbox" checked={stage.locked} onChange={event => lock(stage.id, event.target.checked)} disabled={busy} />锁定此阶段</label></div><p>{stage.deliverable}</p>{stage.adjusted && <p className={styles.notice}>已保留局部调整记录；未锁定阶段之外的内容未被自动替换。</p>}</section>)}</div>{unlocked.length > 0 && <section className={styles.stage}><div className={styles.stageTitle}><div><h3>局部调整</h3><span className={styles.stageMeta}>锁定阶段不可调整；一次只调整一个阶段。</span></div><select aria-label="选择要调整的阶段" value={activeTarget} onChange={event => setTarget(event.target.value)}>{unlocked.map(stage => <option key={stage.id} value={stage.id}>第 {draft.stages.findIndex(item => item.id === stage.id) + 1} 阶段 · {stage.title}</option>)}</select></div><textarea aria-label="局部调整说明" placeholder="例如：增加一次异常恢复演练" value={instruction} onChange={event => setInstruction(event.target.value)} /><div className={styles.actions}><Button size="sm" onClick={() => void adjust(activeTarget)} disabled={busy || !activeTarget}>仅调整此阶段</Button></div></section>}
<div className={styles.actions}><Button onClick={() => setStep(0)}>返回修改背景</Button><Button variant="primary" disabled={busy || !draft.confirmable} onClick={() => setStep(2)}>确认路线草案</Button><Button variant="ghost" onClick={() => void reload()} disabled={busy}>刷新草案</Button></div></section></div>;
}

function ConfirmStep({ draft, busy, setStep, setError, setMessage }: { draft: RouteDraft; busy: boolean; setStep: (value: number) => void; setError: (value: string) => void; setMessage: (value: string) => void }) {
  const [confirmed, setConfirmed] = useState(false);
  async function confirm() { try { const result = await withRouteGeneration(api => api.confirm(draft.id, draft.version, crypto.randomUUID())); setConfirmed(true); setMessage(`${IS_MOCK ? '已创建演示路线草稿' : '已创建路线草稿'} ${result.routeId}；没有激活或覆盖当前路线。`); } catch (cause) { setError(errorText(cause)); } }
  return <div className={styles.confirmGrid}><section className={styles.card}><h2>确认新草案</h2><ul className={styles.checkList}><li><strong>新建一份路线草案</strong>，不覆盖正在执行的路线。</li><li><strong>保留输入、版本和局部调整</strong>，便于回溯。</li><li><strong>由你决定何时启用</strong>，创建草案不等于激活路线。</li></ul>{confirmed && <div className={styles.success} role="status"><h2>确认流程已完成</h2><p>{IS_MOCK ? '这是 Mock 演示结果，不会创建真实路线或改写 P1 任务。' : '草案已保存为路线草稿，可在路线页面确认后再激活。'}</p></div>}</section><section className={styles.card}><h2>草案摘要</h2><p className={styles.muted}>{draft.input.targetRole}</p><div className={styles.stats}><div className={styles.stat}><span className={styles.muted}>路线周期</span><strong>{draft.input.weeks}<small> 周</small></strong></div><div className={styles.stat}><span className={styles.muted}>任务总量</span><strong>{draft.stages.reduce((sum, stage) => sum + stage.taskCount, 0)}<small> 项</small></strong></div><div className={styles.stat}><span className={styles.muted}>每日投入</span><strong>{draft.input.dailyMinutes}<small> 分钟</small></strong></div></div><div className={styles.actions}><Button onClick={() => setStep(1)} disabled={busy || confirmed}>返回调整</Button><Button variant="primary" onClick={confirm} disabled={busy || confirmed || !draft.confirmable}>创建路线草稿</Button></div></section></div>;
}
