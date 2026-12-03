"use client";

import Link from 'next/link';
import { useCallback, useState } from 'react';
import { Button } from '@/components/ui';
import { IS_MOCK } from '@/lib/config/data-source';
import { usePracticeResource } from '@/lib/practice/use-resource';
import { withReview } from '@/lib/review/service';
import { REVIEW_LIVE_AVAILABLE } from '@/lib/review/live';
import { ReviewError, type ReviewSettings, type ReviewSettingsInput } from '@/lib/review/types';
import { validateReviewSettings } from '@/lib/review/validation';
import common from '@/components/learning/learning.module.css';
import styles from '@/components/review/review.module.css';

const errorText = (cause: unknown) => cause instanceof Error ? cause.message : '设置操作失败，请保留输入后重试。';

export function ReviewPanel() {
  if (!IS_MOCK && !REVIEW_LIVE_AVAILABLE) return <section className={styles.card}><h2>复习设置接口待接入</h2><p>当前为 Live 模式，不会读取、预览或保存演示配置。</p><Link href="/mistakes">返回错题库</Link></section>;
  return <ReviewSettingsResource />;
}

function ReviewSettingsResource() {
  const load = useCallback((signal: AbortSignal) => withReview(api => api.settings(), signal), []);
  const resource = usePracticeResource(load, undefined, false);
  if (!resource.data) return <section className={styles.card} aria-busy={resource.loading}>{resource.error ? <div className={styles.error} role="alert">{resource.error}<div className={common.actions}><Button onClick={resource.refresh}>重新读取</Button><Link href="/mistakes">返回错题库</Link></div></div> : <><div className="skeleton skeleton--hero" /><p>正在读取复习设置…</p></>}</section>;
  return <ReviewSettingsForm initial={resource.data} />;
}

function ReviewSettingsForm({ initial }: { initial: ReviewSettings }) {
  const [saved, setSaved] = useState(initial);
  const [form, setForm] = useState<ReviewSettingsInput>(() => ({ intervals: [...initial.intervals], dailyLimit: initial.dailyLimit, capacityPercent: initial.capacityPercent, priority: initial.priority }));
  const [preview, setPreview] = useState<{ dueCount: number; estimatedMinutes: number; capacityLimitMinutes: number; affectedCount: number; warning: string | null }>();
  const [errors, setErrors] = useState<Record<string, string>>({});
  const [message, setMessage] = useState('');
  const [busy, setBusy] = useState(false);
  const [conflict, setConflict] = useState(false);
  function updateInterval(index: number, value: string) { setForm(current => ({ ...current, intervals: current.intervals.map((item, position) => position === index ? Number(value) : item) })); setMessage(''); }
  async function previewForm() {
    const nextErrors = validateReviewSettings(form); setErrors(nextErrors); setMessage(''); setConflict(false); if (Object.keys(nextErrors).length) return;
    setBusy(true); try { const result = await withReview(api => api.previewSettings(form)); setPreview(result); setMessage('预览已更新；尚未保存到账户。'); } catch (cause) { setErrors({ form: errorText(cause) }); } finally { setBusy(false); }
  }
  async function save() {
    const nextErrors = validateReviewSettings(form); setErrors(nextErrors); setMessage(''); setConflict(false); if (Object.keys(nextErrors).length) return;
    setBusy(true); try { const next = await withReview(api => api.saveSettings(form, saved.version, crypto.randomUUID())); setSaved(next); setPreview(undefined); setMessage(IS_MOCK ? '复习设置已保存到当前 Mock 会话。' : '复习设置已保存到账户，新的复习调度将使用该配置。'); } catch (cause) { setErrors({ form: errorText(cause) }); setConflict(cause instanceof ReviewError && cause.code === 'CONFLICT'); } finally { setBusy(false); }
  }
  async function reset() {
    setBusy(true); setErrors({}); setMessage(''); try { const next = await withReview(api => api.resetSettings(saved.version, crypto.randomUUID())); setSaved(next); setForm({ intervals: [...next.intervals], dailyLimit: next.dailyLimit, capacityPercent: next.capacityPercent, priority: next.priority }); setPreview(undefined); setMessage('已恢复默认设置并保存；已有复习记录不会被删除。'); } catch (cause) { setErrors({ form: errorText(cause) }); setConflict(cause instanceof ReviewError && cause.code === 'CONFLICT'); } finally { setBusy(false); }
  }
  async function reloadSettings() { try { const next = await withReview(api => api.settings()); setSaved(next); setForm({ intervals: [...next.intervals], dailyLimit: next.dailyLimit, capacityPercent: next.capacityPercent, priority: next.priority }); setErrors({}); setConflict(false); setMessage('已读取最新设置；当前表单已同步。'); } catch (cause) { setErrors({ form: errorText(cause) }); } }
  return <div className={styles.stack}><section className={styles.card}><div className={styles.head}><div><h2>复习设置</h2><p className={styles.muted}>调整复习节奏和每日投入，让错题进入现有计划。修改预览不会立即保存。</p></div><Link className="btn btn--secondary btn--sm" href="/mistakes">返回错题库</Link></div><p className={common.notice}>{IS_MOCK ? '演示数据 · 当前设置仅保存到本标签页，不改变真实账户、P1 今日容量或已完成复习记录。正式调度规则以后端为准。' : '设置保存到账户；到期日、配额和容量由后端按当前配置计算，已完成复习记录不会被删除。'}</p><div className={styles.field}><label>复习间隔</label><div className={styles.intervals}>{form.intervals.map((value, index) => <div className={styles.field} key={index}><label htmlFor={`review-interval-${index}`}>第 {index + 1} 阶段</label><input className={styles.settingInput} id={`review-interval-${index}`} type="number" min="1" max="365" step="1" value={value} onChange={event => updateInterval(index, event.target.value)} /></div>)}</div><p className={styles.muted}>默认 [2, 3, 7, 14, 28] 表示从当前阶段到下一阶段的间隔天数，不是累计日期。</p><p className={styles.fieldError} role={errors.intervals ? 'alert' : undefined}>{errors.intervals}</p></div><div className={styles.settingsGrid}><div className={styles.field}><label htmlFor="review-daily-limit">每日复习上限</label><input className={styles.settingInput} id="review-daily-limit" type="number" min="1" max="100" step="1" value={form.dailyLimit} onChange={event => setForm(current => ({ ...current, dailyLimit: Number(event.target.value) }))} /><p className={styles.fieldError}>{errors.dailyLimit}</p></div><div className={styles.field}><label htmlFor="review-capacity-percent">占今日学习容量上限</label><input className={styles.settingInput} id="review-capacity-percent" type="number" min="1" max="100" step="1" value={form.capacityPercent} onChange={event => setForm(current => ({ ...current, capacityPercent: Number(event.target.value) }))} /><p className={styles.fieldError}>{errors.capacityPercent}</p></div><div className={styles.field}><label htmlFor="review-priority">到期任务安排</label><select className={styles.settingInput} id="review-priority" value={form.priority} onChange={event => setForm(current => ({ ...current, priority: event.target.value as ReviewSettingsInput['priority'] }))}><option value="due-first">优先复习到期题，再安排新任务</option><option value="alternate">复习与新任务交替进行</option></select><p className={styles.fieldError}>{errors.priority}</p></div></div>{errors.form && <div className={styles.error} role="alert">{errors.form}{conflict && <Button size="sm" onClick={reloadSettings}>读取最新设置</Button>}</div>}<div className={styles.formActions}><Button disabled={busy} onClick={reset}>恢复默认</Button><Button disabled={busy} onClick={previewForm}>更新预览</Button><Button variant="primary" disabled={busy} onClick={save}>保存设置</Button></div><p className={styles.muted} role="status">{message}</p></section><section className={styles.card}><h2>间隔预览</h2>{preview ? <><div className={styles.stats}><div className={styles.stat}><span className={styles.muted}>今日到期</span><strong>{preview.dueCount}</strong></div><div className={styles.stat}><span className={styles.muted}>预计复习时长</span><strong>{preview.estimatedMinutes}<small> 分钟</small></strong></div><div className={styles.stat}><span className={styles.muted}>容量上限</span><strong>{preview.capacityLimitMinutes}<small> 分钟</small></strong></div><div className={styles.stat}><span className={styles.muted}>受影响记录</span><strong>{preview.affectedCount}</strong></div></div>{preview.warning && <p className={styles.notice + ' ' + styles.warning}>{preview.warning}</p>}</> : <div className={styles.empty}><p>修改字段后点击“更新预览”。预览只反映当前表单，不等于已保存。</p></div>}<div className={styles.timeline}><div className={styles.timelineItem}>答错：回退一级，次日优先重现</div><div className={styles.timelineItem}>答对但不确定：保持当前阶段</div><div className={styles.timelineItem}>答对且确定：进入下一阶段</div></div></section></div>;
}
