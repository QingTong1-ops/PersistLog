"use client";

import Link from 'next/link';
import { useCallback, useRef, useState } from 'react';
import { Button } from '@/components/ui';
import { IS_MOCK } from '@/lib/config/data-source';
import { usePracticeResource } from '@/lib/practice/use-resource';
import { withCapability } from '@/lib/capability/service';
import { CAPABILITY_LIVE_AVAILABLE } from '@/lib/capability/live';
import type { CapabilityEvidence, CapabilityFilter, EvidenceSource } from '@/lib/capability/types';
import styles from './capability-section.module.css';

const sourceLabel: Record<string, string> = { code: '代码 / 工程', answer: '回答', project: '项目记录', self_assessment: '自评' };
export function CapabilitySection() {
  if (!IS_MOCK && !CAPABILITY_LIVE_AVAILABLE) return <section className={styles.section} id="capability-evidence"><div className={styles.card}><h2>能力证据接口待接入</h2><p className={styles.muted}>当前为 Live 模式，不会发送请求或显示演示能力结论；不影响上方执行看板。</p><Link href="/quiz">先去每日提问</Link></div></section>;
  return <CapabilityMock />;
}
function CapabilityMock() {
  const [filter, setFilter] = useState<CapabilityFilter>('all');
  const load = useCallback((signal: AbortSignal) => withCapability(api => api.board(filter), signal), [filter]);
  const resource = usePracticeResource(load, undefined, false);
  const dialog = useRef<HTMLDialogElement>(null);
  const [selected, setSelected] = useState<{ code: string; name: string }>();
  const [evidence, setEvidence] = useState<CapabilityEvidence[]>([]);
  const [error, setError] = useState('');
  async function openEvidence(code: string, name: string) { setError(''); setSelected({ code, name }); try { setEvidence(await withCapability(api => api.evidence(code))); dialog.current?.showModal(); } catch (cause) { setError(cause instanceof Error ? cause.message : '证据读取失败。'); } }
  return <section className={styles.section} id="capability-evidence" aria-labelledby="capability-title"><div className={styles.head}><div><h2 id="capability-title">能力证据</h2><p className={styles.muted}>{IS_MOCK ? 'Mock 演示 · 能力结论来自独立证据模型，不等于单次代码评分。' : '能力结论由后端根据代码、回答和工程任务证据计算，不等于单次代码评分。'}</p></div><div className={styles.filters} role="group" aria-label="能力评估状态">{([['all', '全部能力'], ['assessed', '已评估'], ['unassessed', '未评估']] as const).map(([value, label]) => <button key={value} type="button" aria-pressed={filter === value} onClick={() => setFilter(value)}>{label}</button>)}</div></div>{error && <p className={styles.error} role="alert">{error}</p>}{!resource.data && resource.loading && <div className={styles.card} aria-busy="true"><p>正在读取能力评估…</p></div>}{resource.data && <div className={styles.layout}><div className={styles.card}><div className={styles.head}><div><h3>能力项</h3><p className={styles.muted}>未评估项不绘制 0 分，也不计入准备度。</p></div><span className={styles.muted}>{resource.data.assessedCount} / {resource.data.totalCount} 项已评估</span></div><div className={styles.list}>{resource.data.capabilities.map(item => <div className={styles.row} key={item.code}><div className={styles.name}><strong>{item.name}</strong><small>路线权重 {Math.round(item.weight * 100)}% · {item.assessed ? `置信度 ${item.confidence.toFixed(2)}` : item.reason}</small></div>{item.assessed ? <div className={styles.bar} role="img" aria-label={`${item.name} ${item.score} 分`}><span style={{ width: `${item.score}%` }} /></div> : <div className={styles.unassessed}>{item.nextAction}</div>}<div className={styles.score}>{item.score ?? '—'}<small>{item.effectiveEvidenceCount} 条有效证据</small></div>{item.assessed ? <Button size="sm" onClick={() => openEvidence(item.code, item.name)}>查看证据</Button> : <Link className="btn btn--sm" href="/quiz">去提问</Link>}</div>)}</div></div><div className={styles.side}><div className={styles.card + ' ' + styles.readiness}><span className={styles.readinessLabel}>路线内加权准备度</span><div className={styles.readinessValue}>{resource.data.readiness ?? '—'}<small> / 100</small></div><div className={styles.bar} role="img" aria-label={`已评估能力的路线内加权准备度 ${resource.data.readiness ?? '未评估'} 分`}><span style={{ width: `${resource.data.readiness ?? 0}%` }} /></div><p className={styles.muted}>只统计已评估能力，未评估项不按 0 分处理。</p></div><div className={styles.card}><div className={styles.metrics}><div className={styles.metric}><span className={styles.muted}>证据覆盖率</span><strong>{Math.round(resource.data.coverage * 100)}<small>%</small></strong></div><div className={styles.metric}><span className={styles.muted}>有效证据</span><strong>{resource.data.evidenceCount}<small> 条</small></strong></div><div className={styles.metric}><span className={styles.muted}>评估版本</span><strong>{resource.data.ruleVersion}</strong></div><div className={styles.metric}><span className={styles.muted}>证据衰减</span><strong>30<small> 天半衰期</small></strong></div></div></div><div className={styles.card}><h3>证据权重</h3><ul className={styles.weightList}><li>代码 / 工程证据 · 1.0</li><li>回答与项目记录 · 0.8 / 0.6</li><li>自评 · 0.3，未经平台核验</li></ul><p className={styles.muted}>实际评估、时间衰减和来源权限由后端领域逻辑负责。</p></div></div></div>}<EvidenceDialog dialog={dialog} selected={selected} evidence={evidence} /></section>;
}
function EvidenceDialog({ dialog, selected, evidence }: { dialog: React.RefObject<HTMLDialogElement | null>; selected?: { code: string; name: string }; evidence: CapabilityEvidence[] }) {
  const [sources, setSources] = useState<Record<string, EvidenceSource>>({});
  const [sourceErrors, setSourceErrors] = useState<Record<string, string>>({});
  async function loadSource(id: string) {
    try { const value = await withCapability(api => api.source(id)); setSources(current => ({ ...current, [id]: value })); setSourceErrors(current => ({ ...current, [id]: '' })); }
    catch (cause) { setSourceErrors(current => ({ ...current, [id]: cause instanceof Error ? cause.message : '来源读取失败。' })); }
  }
  return <dialog ref={dialog} className={styles.dialog} aria-labelledby="capability-evidence-title"><div className={styles.dialogHead}><div><h2 id="capability-evidence-title">{selected?.name ?? '证据记录'}</h2><p className={styles.muted}>来源、版本、时间衰减和有效性；只展示后端允许返回的摘要。</p></div><button className="icon-button" type="button" aria-label="关闭证据记录" onClick={() => dialog.current?.close()}>×</button></div><div className={styles.dialogBody}><div className={styles.evidence}>{evidence.map(item => <div className={styles.evidenceRow} key={item.id}><strong>{item.summary}</strong><p>{item.valid ? '有效证据，来源可追溯。' : `来源受限：${item.invalidReason ?? '未说明'}`}</p><div className={styles.evidenceMeta}><span>{sourceLabel[item.sourceType]}</span><span>{item.sourceId} · {item.sourceVersion}</span><span>基础权重 {item.baseWeight}</span><span>有效权重 {item.effectiveWeight}</span><span>{item.ageDays} 天前</span></div><Button size="sm" onClick={() => void loadSource(item.id)}>查看来源</Button>{sourceErrors[item.id] && <p role="alert" className={styles.error}>{sourceErrors[item.id]}</p>}{sources[item.id] && <div className={styles.evidenceMeta}><span>{sources[item.id].available ? '来源可用' : `来源受限：${sources[item.id].reason ?? '未说明'}`}</span>{Object.entries(sources[item.id].content).map(([key, value]) => <span key={key}>{key}：{value}</span>)}</div>}</div>)}{!evidence.length && <p className={styles.muted}>该能力还没有可展示的有效证据。</p>}</div></div></dialog>;
}
