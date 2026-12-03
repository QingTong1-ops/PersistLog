"use client";

import Link from 'next/link';
import { useCallback, useState } from 'react';
import { Button, PageHeader, Tag } from '@/components/ui';
import { usePracticeResource } from '@/lib/practice/use-resource';
import { withReview } from '@/lib/review/service';
import { REVIEW_LIVE_AVAILABLE } from '@/lib/review/live';
import { type ErrorTypeFilter, type MistakeFilter, type ReviewSnapshot } from '@/lib/review/types';
import type { ReviewRepository as ReviewApi } from '@/lib/review/repository';
import { IS_MOCK } from '@/lib/config/data-source';
import { LearningBoundary } from '@/components/learning/boundary';
import common from '@/components/learning/learning.module.css';
import styles from '@/components/review/review.module.css';

const errorText = (cause: unknown) => cause instanceof Error ? cause.message : '操作失败，请保留输入后重试。';
const questionTypeLabels: Record<string, string> = { basic: '基础', principle: '原理', project: '项目', scenario: '场景', clarification: '澄清', concept: '概念不清', boundary: '边界遗漏', expression: '表达结构缺失' };

export function MistakesView(props: { knowledge: MistakeFilter; errorType: ErrorTypeFilter; page: number; sessionId?: string; detailId?: string }) {
  return <LearningBoundary title="错题与复习" liveAvailable={REVIEW_LIVE_AVAILABLE}><ReviewLoader {...props} /></LearningBoundary>;
}
function ReviewLoader(props: { knowledge: MistakeFilter; errorType: ErrorTypeFilter; page: number; sessionId?: string; detailId?: string }) {
  if (props.sessionId) return <ReviewSessionLoader sessionId={props.sessionId} />;
  if (props.detailId) return <ReviewDetailLoader detailId={props.detailId} />;
  return <ReviewLibraryLoader knowledge={props.knowledge} errorType={props.errorType} page={props.page} />;
}
function ReviewLibraryLoader({ knowledge, errorType, page }: { knowledge: MistakeFilter; errorType: ErrorTypeFilter; page: number }) {
  const load = useCallback((signal: AbortSignal) => withReview(api => api.overview({ knowledge, errorType, page }), signal), [errorType, knowledge, page]);
  const resource = usePracticeResource(load, undefined, false);
  if (resource.data) return <MistakeLibrary initial={resource.data} knowledge={knowledge} errorType={errorType} />;
  return <div className="view"><div className={common.page}><PageHeader title="错题与复习" description="保留原始回答和参考要点，在到期时重新作答。" /><section className={common.card} aria-busy={resource.loading}>{resource.error ? <div className={common.error} role="alert">{resource.error}<div className={common.actions}><Button onClick={resource.refresh}>重新读取</Button><Link href="/quiz">返回每日提问</Link></div></div> : <><div className="skeleton skeleton--hero" /><p>正在读取错题与今日配额…</p></>}</section></div></div>;
}
function ReviewDetailLoader({ detailId }: { detailId: string }) {
  const load = useCallback((signal: AbortSignal) => withReview(api => api.detail(detailId), signal), [detailId]);
  const resource = usePracticeResource(load, undefined, false);
  if (resource.data) return <MistakeDetail detail={resource.data} />;
  return <div className="view"><div className={common.page}><PageHeader title="错题详情" description="查看原始回答、参考要点与复习历史。" /><section className={common.card} aria-busy={resource.loading}>{resource.error ? <div className={common.error} role="alert">{resource.error}<div className={common.actions}><Button onClick={resource.refresh}>重新读取</Button><Link href="/mistakes">返回错题库</Link></div></div> : <p>正在读取错题详情…</p>}</section></div></div>;
}
function MistakeDetail({ detail }: { detail: Awaited<ReturnType<ReviewApi['detail']>> }) {
  return <div className="view"><div className={styles.page}><PageHeader title="错题详情" description="原始回答与本次复习回答分开保存，来源可以继续追溯。" side={<Link className="btn btn--secondary" href="/mistakes">返回错题库</Link>} /><section className={styles.card}><div className={styles.tags}><Tag variant="neutral">{detail.mistake.knowledgeLabel}</Tag><Tag variant="amber">{detail.mistake.errorTypeLabel}</Tag><span className={styles.badge} data-state={detail.mistake.status}>{detail.mistake.status === 'due' ? '今天到期' : detail.mistake.status === 'mastered' ? '已掌握' : `预计 ${detail.mistake.dueDate}`}</span></div><h2 className={styles.rowTitle}>{detail.mistake.title}</h2><p className={styles.muted}>来源：{detail.mistake.source.label} · 资源 {detail.mistake.source.resourceId}</p><div className={styles.detailGrid}><div><h3>原始回答</h3><p className={styles.answerText}>{detail.mistake.originalAnswer}</p></div><div><h3>参考要点</h3><p className={styles.answerText}>{detail.mistake.reference.join(' ')}</p></div></div></section><section className={styles.card}><h2>复习历史</h2>{detail.reviewHistory.length ? <ul className={styles.list}>{detail.reviewHistory.map(item => <li className={styles.row} key={item.id}><div><strong>{item.rating === 'wrong' ? '答错' : item.rating === 'unsure' ? '答对，但不确定' : '答对且确定'}</strong><p className={styles.muted}>第 {item.fromStage} 阶段 → 第 {item.toStage} 阶段 · {item.reason}</p><p className={styles.answerText}>{item.recallAnswer}</p></div><div className={styles.rowSide}><span>{item.nextDueDate ? `下次：${item.nextDueDate}` : '已掌握'}</span><small>{item.createdAt}</small></div></li>)}</ul> : <div className={styles.empty}><p>还没有复习记录。开始复习后，评级结果会显示在这里。</p><Link className="btn btn--primary" href="/mistakes">返回错题库</Link></div>}</section></div></div>;
}
function ReviewSessionLoader({ sessionId }: { sessionId: string }) {
  const load = useCallback((signal: AbortSignal) => withReview(api => api.session(sessionId), signal), [sessionId]);
  const resource = usePracticeResource(load, undefined, false);
  if (resource.data) return <ReviewSession initial={resource.data} />;
  return <div className="view"><div className={common.page}><PageHeader title="错题复习" description="恢复本次复习会话。" /><section className={common.card} aria-busy={resource.loading}>{resource.error ? <div className={common.error} role="alert">{resource.error}<div className={common.actions}><Button onClick={resource.refresh}>重新读取</Button><Link href="/mistakes">返回错题库</Link></div></div> : <><div className="skeleton skeleton--hero" /><p>正在恢复复习会话…</p></>}</section></div></div>;
}
function MistakeLibrary({ initial, knowledge, errorType }: { initial: Awaited<ReturnType<ReviewApi['overview']>>; knowledge: MistakeFilter; errorType: ErrorTypeFilter }) {
  const data = initial;
  const knowledgeOptions: Array<[MistakeFilter, string]> = [['all', '全部知识点'], ...data.knowledgeOptions.map(item => [item.id, item.name] as [string, string])];
  if (!knowledgeOptions.some(([value]) => value === knowledge)) knowledgeOptions.push([knowledge, knowledge]);
  const typeOptions: Array<[ErrorTypeFilter, string]> = [['all', '全部问题类型'], ...data.questionTypes.map(value => [value, questionTypeLabels[value] ?? value] as [string, string])];
  if (!typeOptions.some(([value]) => value === errorType)) typeOptions.push([errorType, questionTypeLabels[errorType] ?? errorType]);
  const [error, setError] = useState('');
  const [starting, setStarting] = useState(false);
  async function start() {
    setStarting(true); setError('');
    try { const snapshot = await withReview(api => api.startSession({ knowledge, errorType }, crypto.randomUUID())); window.location.href = `/mistakes?session=${encodeURIComponent(snapshot.session.id)}`; }
    catch (cause) { setError(errorText(cause)); }
    finally { setStarting(false); }
  }
  function filter(kind: 'knowledge' | 'errorType', value: string) {
    const params = new URLSearchParams({ knowledge, errorType, page: '1' }); params.set(kind, value); window.location.href = `/mistakes?${params.toString()}`;
  }
  return <div className="view"><div className={styles.page}>
    <PageHeader title="错题与复习" description="保留原始回答和参考要点，在到期时重新作答；不需要额外整理抄题任务。" side={<Link className="btn btn--secondary" href="/settings/review">复习设置</Link>} />
    <p className={common.notice}>{IS_MOCK ? '演示数据 · 原始回答、本次回忆和调度结果仅在本标签页模拟保存；不代表真实复习算法，也不会修改 P1 今日任务。' : '复习配额、到期日与阶段由服务端调度决定；原始回答和本次回忆分开保存。'}</p>
    {error && <div className={styles.error} role="alert">{error}</div>}
    <section className={styles.card} aria-label="今日复习概览"><div className={styles.stats}><div className={styles.stat}><span className={styles.muted}>今日到期</span><strong>{data.totalDue}<small> / {data.dailyLimit} 题上限</small></strong><small>全部到期数量，不受当前筛选影响</small></div><div className={styles.stat}><span className={styles.muted}>当前筛选可复习</span><strong>{data.filteredDue}</strong><small>零结果不代表服务异常</small></div><div className={styles.stat}><span className={styles.muted}>占用今日容量</span><strong>{data.usedMinutes}<small> / {data.capacityLimitMinutes} 分钟</small></strong><small>复习最多占 {Math.round(data.capacityLimitMinutes / Math.max(1, data.capacityMinutes) * 100)}%</small></div><div className={styles.stat}><span className={styles.muted}>已完成复习</span><strong>{data.completedToday}</strong><small>只统计已评级题目</small></div></div></section>
    <div className={styles.split}><section className={styles.card}><div className={styles.head}><div><h2>今日到期</h2><p className={styles.muted}>原始回答与参考要点保持独立保存。</p></div><div className={styles.filters}><label>知识点<select aria-label="按知识点筛选" value={knowledge} onChange={event => filter('knowledge', event.target.value)}>{knowledgeOptions.map(([value, label]) => <option key={value} value={value}>{label}</option>)}</select></label><label>问题类型<select aria-label="按问题类型筛选" value={errorType} onChange={event => filter('errorType', event.target.value)}>{typeOptions.map(([value, label]) => <option key={value} value={value}>{label}</option>)}</select></label></div></div>{data.items.length ? <ul className={styles.list}>{data.items.map(item => <li className={styles.row} key={item.id}><div className={styles.rowMain}><div className={styles.tags}><Tag variant="neutral">{item.knowledgeLabel}</Tag><Tag variant="amber">{item.errorTypeLabel}</Tag></div><p className={styles.rowTitle}>{item.title}</p><div className={styles.rowMeta}><span>{item.source.label}</span><span>当前阶段：第 {item.stage} 阶段</span><span>到期：{item.dueDate}</span></div><details className={styles.detail}><summary>查看原始回答与参考要点</summary><div className={styles.detailGrid}><div><h3>原始回答</h3><p>{item.originalAnswer}</p></div><div><h3>参考要点</h3><p>{item.reference.join(' ')}</p></div></div><p className={styles.muted}>来源：{item.source.kind === 'quiz' ? '每日提问' : item.source.kind === 'practice' ? '代码评审' : '项目提问'} · {item.source.resourceId}</p></details></div><div className={styles.rowSide}><span className={styles.badge} data-state={item.status}>{item.status === 'due' ? '今天到期' : item.status === 'mastered' ? '已掌握' : `预计 ${item.dueDate}`}</span><Link href={`/mistakes?detail=${encodeURIComponent(item.id)}`}>查看详情</Link></div></li>)}</ul> : <div className={styles.empty}><h3>当前筛选下没有到期错题</h3><p>可以切换知识点或问题类型；全部到期数量为 {data.totalDue}。</p><Button onClick={() => window.location.href = '/mistakes'}>查看全部</Button></div>}<div className={styles.pagination}><Button size="sm" disabled={data.page <= 1} onClick={() => window.location.href = `/mistakes?knowledge=${knowledge}&errorType=${errorType}&page=${data.page - 1}`}>上一页</Button><span className={styles.muted}>第 {data.page} / {data.totalPages} 页</span><Button size="sm" disabled={data.page >= data.totalPages} onClick={() => window.location.href = `/mistakes?knowledge=${knowledge}&errorType=${errorType}&page=${data.page + 1}`}>下一页</Button></div></section>
      <div className={styles.stack}><section className={styles.card}><div className={styles.head}><div><h2>间隔重复</h2><p className={styles.muted}>先回忆，再展开参考内容；评级后才进入下一题。</p></div></div><div className={styles.timeline}><div className={styles.timelineItem}>第 2 天 · 初次回顾</div><div className={styles.timelineItem}>第 3 天 · 再次确认</div><div className={styles.timelineItem}>第 7 天 · 阶段巩固</div><div className={styles.timelineItem}>第 14 天 · 长期记忆</div><div className={styles.timelineItem}>第 28 天 · 周期复盘</div></div><p className={styles.muted}>真实间隔由服务端配置和调度结果决定，页面不自行计算正式到期日。</p></section><section className={styles.card}><h2>开始今日复习</h2><p className={styles.muted}>当前筛选之外的到期题仍保留，不会被删除或标记为已完成。</p><div className={common.actions}><Button variant="primary" disabled={starting || !data.filteredDue} onClick={start}>{starting ? '正在创建会话…' : `开始复习（最多 ${Math.min(data.filteredDue, data.dailyLimit)} 题）`}</Button></div>{data.remainingDue > 0 && <p className={styles.notice}>今日还有 {data.remainingDue} 道到期题未处理，受每日题数与容量共同限制的题目会顺延。</p>}</section></div></div>
  </div></div>;
}

function ReviewSession({ initial }: { initial: ReviewSnapshot }) {
  const [data, setData] = useState(initial); const [text, setText] = useState(initial.session.items.find(item => item.mistakeId === initial.current?.id)?.recallDraft.text ?? ''); const [error, setError] = useState(''); const [busy, setBusy] = useState(false);
  const currentItem = data.current ? data.session.items.find(item => item.mistakeId === data.current!.id)! : null;
  async function mutate(action: (api: ReviewApi) => Promise<ReviewSnapshot>) { if (busy) return; setBusy(true); setError(''); try { const result = await withReview(action); setData(result); setText(result.current ? result.session.items.find(item => item.mistakeId === result.current!.id)?.recallDraft.text ?? '' : ''); } catch (cause) { setError(errorText(cause)); } finally { setBusy(false); } }
  async function save() { if (!data.current || !currentItem) return; await mutate(api => api.saveRecall(data.session.id, currentItem.itemId, text, currentItem.recallDraft.version)); }
  async function reveal() { if (!data.current || !currentItem) return; await mutate(api => api.reveal(data.session.id, currentItem.itemId)); }
  async function rate(rating: 'wrong' | 'unsure' | 'correct') { if (!data.current || !currentItem) return; await mutate(api => api.rate(data.session.id, currentItem.itemId, rating, currentItem.recallDraft.version, crypto.randomUUID())); }
  async function leave() { if (!data.session.completedAt) await mutate(api => api.leave(data.session.id, '用户暂时退出复习。')); window.location.href = '/mistakes'; }
  if (!data.current || data.session.completedAt) return <div className="view"><div className={styles.page}><PageHeader title="错题与复习" description="今日复习会话已结束。" side={<Link className="btn btn--primary" href="/mistakes">返回错题库</Link>} /><section className={styles.success}><h2>{data.totalCount} 道到期题已处理</h2><p>只有完成评级的题目计入复习完成数；未评级题目不会被悄悄标记为完成。</p></section></div></div>;
  const revealed = currentItem?.revealed;
  return <div className="view"><div className={styles.page}><PageHeader title="错题复习" description="先回忆，再对照参考要点，最后选择掌握结果。" /><p className={common.notice}>{IS_MOCK ? '演示数据 · 本次回忆、评级和预计到期日仅用于 Mock 预览；不改写原始回答，也不改变 P1 今日任务。' : '本次回忆与评级会提交到后端；原始回答只读，评级结果决定下次到期日。'}</p>{error && <div className={styles.error} role="alert">{error}</div>}<section className={styles.card + ' ' + styles.reviewCard}><div className={styles.head}><div><span className={styles.muted}>第 {data.completedCount + 1} / {data.totalCount} 题</span><h2 className={styles.reviewTitle}>{data.current!.title}</h2><p className={styles.muted}>{data.current!.source.label} · 当前第 {data.current!.stage} 阶段</p></div><span className={styles.badge}>今天到期</span></div><div className={styles.field}><label htmlFor="review-recall">先用自己的话回答</label><textarea id="review-recall" className={styles.answer} value={text} disabled={busy || !!revealed} onChange={event => setText(event.target.value)} placeholder="先回忆，不要先看原始回答。" /><p className={styles.muted}>保存本次回忆不会覆盖当时的原始回答。</p></div><div className={common.actions}><Button variant="primary" disabled={busy || !!revealed || !text.trim()} onClick={save}>保存本次回忆</Button><Button disabled={busy || !!revealed} onClick={reveal}>展开原始回答与参考要点</Button><Button variant="ghost" disabled={busy} onClick={leave}>稍后再复习</Button></div>{revealed && <div className={styles.detailGrid}><div><h3>当时的回答</h3><p className={styles.answerText}>{data.current!.originalAnswer}</p></div><div><h3>参考要点</h3><p className={styles.answerText}>{data.current!.reference.join(' ')}</p></div></div>}{revealed && <><p className={styles.muted}>请根据本次回忆的实际掌握情况评级。评级成功后才进入下一题。</p><div className={styles.ratingGrid}><Button variant="danger" disabled={busy} onClick={() => rate('wrong')}>答错<small>回退一级，次日优先重现</small></Button><Button disabled={busy} onClick={() => rate('unsure')}>答对，但不确定<small>保持当前阶段</small></Button><Button variant="primary" disabled={busy} onClick={() => rate('correct')}>答对且确定<small>进入下一阶段</small></Button></div></>}</section></div></div>;
}
