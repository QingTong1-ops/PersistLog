"use client";

import Link from 'next/link';
import { useCallback, useEffect, useRef, useState, type FormEvent } from 'react';
import { Check, Clock3 } from 'lucide-react';
import { Button, PageHeader, Tag } from '@/components/ui';
import { LearningBoundary } from '@/components/learning/boundary';
import { usePracticeResource } from '@/lib/practice/use-resource';
import { withQuiz } from '@/lib/quiz/service';
import { QUIZ_LIVE_AVAILABLE } from '@/lib/quiz/live';
import { QuizError, type FeedbackStatus, type QuizAnswer, type QuizDraft, type QuizFollowup, type QuizQuestion, type QuizSnapshot } from '@/lib/quiz/types';
import type { QuizRepository } from '@/lib/quiz/repository';
import { MAX_QUIZ_TEXT, timerRemaining, validateQuizText } from '@/lib/quiz/validation';
import { IS_MOCK } from '@/lib/config/data-source';
import common from '@/components/learning/learning.module.css';
import styles from './quiz.module.css';

type Mutation = (action: (api: QuizRepository) => Promise<QuizSnapshot>) => Promise<QuizSnapshot>;
const errorText = (error: unknown) => error instanceof Error ? error.message : '操作失败，输入已保留，请重试。';
const feedbackPending = (status: FeedbackStatus | null) => status === 'queued' || status === 'running';
const snapshotPending = (value: QuizSnapshot) => ['queued', 'generating', 'running'].includes(value.session.status) || value.session.answers.some(answer => feedbackPending(answer.feedbackStatus) || answer.followups.some(followup => feedbackPending(followup.feedbackStatus)));

export function QuizView(props: { sessionId?: string; questionId?: string }) {
  return <LearningBoundary title="每日提问" liveAvailable={QUIZ_LIVE_AVAILABLE}><QuizLoader {...props} /></LearningBoundary>;
}
function QuizLoader({ sessionId, questionId }: { sessionId?: string; questionId?: string }) {
  const load = useCallback((signal: AbortSignal) => withQuiz(api => sessionId ? api.detail(sessionId) : api.today(), signal), [sessionId]);
  const resource = usePracticeResource(load, undefined, false);
  if (resource.data) return <QuizSessionView key={resource.data.session.id} initial={resource.data} questionId={questionId} />;
  return <div className="view"><div className={common.page}><PageHeader title="每日提问" description="用自己的话回答，再查看反馈与参考要点。" /><section className={common.card} aria-busy={resource.loading}>
    {resource.error ? <div className={common.error} role="alert">{resource.error}<div className={common.actions}><Button onClick={resource.refresh}>重新读取</Button><Link href="/quiz">进入今日提问</Link></div></div> : <><div className="skeleton skeleton--hero" /><p>正在恢复提问会话…</p></>}
  </section></div></div>;
}

function QuizSessionView({ initial, questionId }: { initial: QuizSnapshot; questionId?: string }) {
  const [data, setData] = useState(initial);
  const [receivedAt, setReceivedAt] = useState(() => Date.now());
  const [selected, setSelected] = useState(questionId ?? initial.session.questions[0]?.id);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const lock = useRef(false);
  const dirty = useRef(new Set<string>());
  const markDirty = useCallback((id: string, value: boolean) => { if (value) dirty.current.add(id); else dirty.current.delete(id); }, []);
  const session = data.session;
  const historical = session.businessDate !== data.currentBusinessDate;
  const pending = snapshotPending(data);
  const active = session.questions.find(q => q.id === selected) ?? session.questions[0];
  const mutate: Mutation = async action => {
    if (lock.current) throw new QuizError('CONFLICT', '正在保存，请稍后重试。');
    lock.current = true; setBusy(true);
    try { const result = await withQuiz(action); setReceivedAt(Date.now()); setData(result); return result; }
    finally { lock.current = false; setBusy(false); }
  };
  useEffect(() => {
    if (!pending || historical) return;
    const timer = setInterval(async () => {
      if (lock.current) return;
      try { const next = await withQuiz(api => api.detail(session.id)); setReceivedAt(Date.now()); setData(next); }
      catch { /* Keep the last snapshot; the next tick or the user can retry. */ }
    }, 4000);
    return () => clearInterval(timer);
  }, [pending, historical, session.id]);
  useEffect(() => {
    const beforeUnload = (event: BeforeUnloadEvent) => { if (dirty.current.size || lock.current) { event.preventDefault(); event.returnValue = ''; } };
    const beforeLink = (event: MouseEvent) => {
      const link = (event.target as Element).closest?.('a[href]');
      if (!link || (!dirty.current.size && !lock.current)) return;
      if (!window.confirm('有尚未保存的输入或正在进行的操作。确定离开此页？建议取消后先保存草稿。')) { event.preventDefault(); event.stopPropagation(); }
    };
    window.addEventListener('beforeunload', beforeUnload); document.addEventListener('click', beforeLink, true);
    return () => { window.removeEventListener('beforeunload', beforeUnload); document.removeEventListener('click', beforeLink, true); };
  }, []);
  function choose(id: string) {
    setSelected(id);
    // Business locator only; never a data-source toggle or answer content.
    window.history.replaceState(null, '', '/quiz?' + new URLSearchParams({ session: session.id, question: id }));
    requestAnimationFrame(() => document.getElementById('quiz-heading-' + id)?.focus());
  }
  async function changeTimer(action: 'start' | 'pause' | 'resume') {
    setError('');
    try { await mutate(api => api.timer(session.id, action, session.timer.version)); }
    catch (cause) { setError(errorText(cause)); }
  }
  async function reload() {
    setError('');
    try { await mutate(api => api.detail(session.id)); }
    catch (cause) { setError(errorText(cause)); }
  }
  return <div className="view"><div className={common.page}>
    <PageHeader title="每日提问" description={session.questions.length ? `${session.questions.length} 道文字题，先回忆，再反馈；不使用语音作答。` : '今天暂时没有可作答的题目。'} side={<Link className="btn btn--secondary" href="/mistakes">错题与复习</Link>} />
    <p className={common.notice}>{IS_MOCK ? '演示数据 · 回答仅在本标签页模拟保存；反馈为预置示例，与输入内容无关，不调用 AI。请勿填写真实简历或敏感信息。' : '回答会提交到后端并生成 AI 反馈；反馈仅供学习参考，请勿填写密码、密钥等敏感信息。'}</p>
    {historical && <p className={common.notice}>正在回顾 {session.businessDate} 的会话，已保存回答不会被改写。<Link href="/quiz">进入今日提问 →</Link></p>}
    {error && <div className={common.error} role="alert">{error}<Button onClick={reload} disabled={busy}>读取最新状态</Button></div>}
    {!session.questions.length && ['queued', 'generating', 'running'].includes(session.status) ? <section className={common.card} aria-live="polite"><div className={common.empty}><h2>正在生成今日提问</h2><p>题目由后端按当前日期和用户上下文生成；页面会自动刷新状态，不会补造题目。</p></div></section> : !session.questions.length ? <section className={common.card}><div className={common.empty}><h2>暂无提问题目</h2><p>可以先继续今日计划，稍后再回来查看。</p><Link className="btn btn--primary" href="/today">返回今日计划</Link></div></section> : <>
      <section className={common.card} aria-label="作答进度与计时">
        <div className={common.head}><div><strong>{data.answeredCount} / {session.questions.length} 题已作答</strong><p className={common.muted}>{session.businessDate} · {session.timezone} · 草稿与追问不计入完成数</p></div>
          <QuizTimer data={data} receivedAt={receivedAt} disabled={busy || historical} onAction={changeTimer} />
        </div>
        <progress className={styles.progress} value={data.answeredCount} max={session.questions.length} aria-label="提问作答进度">{data.answeredCount} / {session.questions.length}</progress>
      </section>
      {data.complete && <section className={styles.success} aria-label="本次提问回顾"><h2>本次提问已完成</h2><p>{data.answeredCount} 道题的回答与{IS_MOCK ? '示例' : 'AI'}反馈已保存。下方可以逐题回顾；不会自动完成今日计划中的任务。</p></section>}
      <div className={styles.layout}>
        <nav className={styles.questions} aria-label="每日提问题目">{session.questions.map((q, index) => {
          const answered = session.answers.some(a => a.questionId === q.id);
          return <button key={q.id} type="button" aria-current={active?.id === q.id ? 'step' : undefined} disabled={busy} onClick={() => choose(q.id)}><span className={styles.number}>{answered ? <Check size={16} aria-hidden="true" /> : index + 1}</span><span>{q.category} · {q.ability}<small>{answered ? '已作答 · 可回顾' : '待作答'}</small></span></button>;
        })}</nav>
        <div className={common.stack}>
          {session.questions.map((question, index) => <QuestionPanel key={question.id} question={question} index={index} data={data} active={active?.id === question.id} busy={busy} historical={historical} mutate={mutate} markDirty={markDirty} next={() => choose(session.questions[(index + 1) % session.questions.length].id)} />)}
          <p className={common.muted}>切换题目不会丢失本页输入；离开或刷新前，请保存草稿。已提交回答保留原始版本，不覆盖历史。</p>
        </div>
      </div>
    </>}
  </div></div>;
}

function QuizTimer({ data, receivedAt, disabled, onAction }: { data: QuizSnapshot; receivedAt: number; disabled: boolean; onAction: (action: 'start' | 'pause' | 'resume') => void }) {
  const [now, setNow] = useState(() => Date.now());
  const timer = data.session.timer;
  useEffect(() => {
    const tick = () => setNow(Date.now());
    const interval = setInterval(tick, 1000);
    document.addEventListener('visibilitychange', tick);
    return () => { clearInterval(interval); document.removeEventListener('visibilitychange', tick); };
  }, []);
  const left = timerRemaining(timer, Date.parse(data.serverNow) + Math.max(0, now - receivedAt));
  return <div className={styles.timer}><Clock3 size={18} aria-hidden="true" />{!timer.enabled ? <Button disabled={disabled} onClick={() => onAction('start')}>开启 {Math.round(timer.durationSeconds / 60)} 分钟计时</Button> : <>
    <output aria-label="剩余作答时间" aria-live="off">{String(Math.floor(left / 60)).padStart(2, '0')}:{String(left % 60).padStart(2, '0')}</output>
    {left > 0 ? <Button disabled={disabled} onClick={() => onAction(timer.runningSince ? 'pause' : 'resume')}>{timer.runningSince ? '暂停计时' : '继续计时'}</Button> : null}
    <span role="status">{left === 0 ? '时间已到，仍可继续作答与提交。' : timer.runningSince ? '计时中，不自动提交' : '已暂停，不自动提交'}</span>
  </>}</div>;
}

function QuestionPanel({ question, index, data, active, busy, historical, mutate, markDirty, next }: {
  question: QuizQuestion; index: number; data: QuizSnapshot; active: boolean; busy: boolean; historical: boolean;
  mutate: Mutation; markDirty: (id: string, value: boolean) => void; next: () => void;
}) {
  const answer = data.session.answers.find(a => a.questionId === question.id);
  return <section className={styles.question} hidden={!active} aria-label={`第 ${index + 1} 题`}>
    <div className={common.card}>
      <div className={common.head}><Tag variant="brand">{question.category}</Tag><span className={common.muted}>第 {index + 1} / {data.session.questions.length} 题</span></div>
      <h2 id={'quiz-heading-' + question.id} tabIndex={-1}>{question.title}</h2><p className={common.muted}>{question.source.label}</p>
      {answer ? <><h3>已提交的回答</h3><div className={styles.answer}>{answer.text}</div><p className={common.muted}>回答版本 {answer.version} · 原始内容只读</p><AnswerFeedback answer={answer} sessionId={data.session.id} busy={busy} mutate={mutate} />
        <FollowupList sessionId={data.session.id} questionId={question.id} answer={answer} historical={historical} busy={busy} mutate={mutate} markDirty={markDirty} />
        <div className={common.actions}><Button variant="primary" onClick={next} disabled={busy}>{index + 1 === data.session.questions.length ? '回顾第一题' : '下一题'}</Button></div>
      </> : historical ? <><h3>未提交的草稿</h3><div className={styles.answer}>{data.session.drafts[question.id]?.text || '没有保存过回答。'}</div></> : <AnswerEditor sessionId={data.session.id} questionId={question.id} draft={data.session.drafts[question.id]} hint={question.hint} busy={busy} mutate={mutate} markDirty={markDirty} />}
    </div>
  </section>;
}

function AnswerFeedback({ answer, sessionId, busy, mutate }: { answer: QuizAnswer; sessionId: string; busy: boolean; mutate: Mutation }) {
  const pending = feedbackPending(answer.feedbackStatus);
  return <section className={styles.feedback} aria-label="本题回答反馈"><h3>{IS_MOCK ? '示例反馈' : '回答反馈'}</h3>
    {pending ? <p className={common.notice}>反馈正在生成，页面会自动刷新。</p> : answer.feedbackStatus === 'failed' ? <div className={common.error} role="alert">{answer.feedbackError || '反馈生成失败，请重试。'}<Button disabled={busy} onClick={() => void mutate(api => api.retryFeedback(sessionId, answer.id))}>重试反馈</Button></div> : <>
      <p className={common.notice}>{answer.feedback.summary}</p>
      <div className={styles.dimensions}>{answer.feedback.dimensions.map(d => <div key={d.label}><strong>{d.label}{d.score === null ? '' : ` ${d.score}`}</strong><p>{d.detail}</p></div>)}</div>
      <h3>参考要点</h3><ul className={styles.reference}>{answer.feedback.reference.map(point => <li key={point}>{point}</li>)}</ul>
    </>}
    <p className={common.muted}>{answer.feedback.mistakeId ? '已生成错题记录，原始回答与参考要点独立保存，可在错题复习中继续。' : '本题没有生成错题记录。'} {IS_MOCK ? '示例反馈不代表对你的回答作出了真实评分。' : '反馈由 AI 生成，仅作为学习参考。'}</p>
  </section>;
}

function FollowupList({ sessionId, questionId, answer, historical, busy, mutate, markDirty }: {
  sessionId: string; questionId: string; answer: QuizAnswer; historical: boolean; busy: boolean;
  mutate: Mutation; markDirty: (id: string, value: boolean) => void;
}) {
  const followups: QuizFollowup[] = answer.followups.length ? answer.followups : [answer.followup];
  return <details className={styles.followup}><summary>继续回答追问（{followups.length}）</summary>
    {followups.map((followup, index) => <div key={followup.id || index}>
      <p><strong>追问 {index + 1}：</strong>{followup.question || '追问内容暂不可用。'}</p>
      {followup.submitted ? <>
        <h3>已提交的追问回答</h3><div className={styles.answer}>{followup.submitted.text}</div>
        {feedbackPending(followup.feedbackStatus) ? <p className={common.notice}>追问反馈正在生成，页面会自动刷新。</p> : followup.feedbackStatus === 'failed' ? <div className={common.error} role="alert">{followup.feedbackError || '追问反馈生成失败，请重试。'}<Button disabled={busy} onClick={() => void mutate(api => api.retryFollowup(sessionId, followup.id))}>重试追问反馈</Button></div> : <p className={common.notice}>{followup.submitted.feedback || '暂无追问反馈。'}{followup.submitted.score === null ? '' : ` 得分 ${followup.submitted.score}。`}</p>}
      </> : historical ? <p className={common.muted}>此会话已结束，未提交的追问仅供回顾。</p> : <AnswerEditor sessionId={sessionId} questionId={questionId} followupId={followup.id} draft={followup.draft} followup hint="围绕原回答补充，不计为新一道每日题。" busy={busy} mutate={mutate} markDirty={markDirty} />}
    </div>)}
  </details>;
}

function AnswerEditor({ sessionId, questionId, followupId, draft, hint, followup = false, busy, mutate, markDirty }: {
  sessionId: string; questionId: string; followupId?: string; draft: QuizDraft; hint: string; followup?: boolean; busy: boolean;
  mutate: Mutation; markDirty: (id: string, value: boolean) => void;
}) {
  const [text, setText] = useState(draft.text);
  const [baseline, setBaseline] = useState(draft.text);
  const [version, setVersion] = useState(draft.version);
  const [consent, setConsent] = useState(false);
  const [errors, setErrors] = useState<Record<string, string>>({});
  const [message, setMessage] = useState('');
  const [conflict, setConflict] = useState(false);
  const [alreadySubmitted, setAlreadySubmitted] = useState(false);
  const submission = useRef<{ signature: string; key: string } | null>(null);
  const id = `${questionId}-${followup ? followupId ?? 'followup' : 'answer'}`;
  useEffect(() => { markDirty(id, text !== baseline); return () => markDirty(id, false); }, [id, text, baseline, markDirty]);
  async function write(submit: boolean) {
    if (busy) return;
    const fields: Record<string, string> = {};
    const error = validateQuizText(text, submit); if (error) fields.answer = error;
    if (submit && !consent) fields.consent = '请确认本次回答反馈用途后再提交。';
    setErrors(fields); setMessage(''); setConflict(false);
    if (Object.keys(fields).length) return;
    const input = { sessionId, questionId, followupId, text, version };
    const signature = JSON.stringify([input, consent]);
    if (submission.current?.signature !== signature) submission.current = { signature, key: crypto.randomUUID() };
    const payload = { ...input, consent, key: submission.current.key };
    try {
      const result = await mutate(api => submit ? followup ? api.submitFollowup(payload) : api.submit(payload) : followup ? api.saveFollowup(input) : api.saveDraft(input));
      const saved = followup
        ? result.session.answers.find(a => a.questionId === questionId)?.followups.find(f => f.id === followupId)?.draft
        : result.session.drafts[questionId];
      if (saved) setVersion(saved.version);
      setBaseline(text); markDirty(id, false);
      setMessage(submit ? (IS_MOCK ? '演示回答已提交。' : '回答已提交。') : (IS_MOCK ? '演示草稿已保存，刷新可恢复。' : '草稿已保存，刷新可恢复。'));
    } catch (cause) {
      setErrors(cause instanceof QuizError && Object.keys(cause.fields).length ? cause.fields : { form: errorText(cause) });
      setConflict(cause instanceof QuizError && cause.code === 'CONFLICT');
    }
  }
  async function reloadVersion() {
    try {
      const latest = await mutate(async api => {
        const result = await api.detail(sessionId);
        const answer = result.session.answers.find(a => a.questionId === questionId);
        if (followup ? answer?.followups.find(f => f.id === followupId)?.submitted : answer) {
          setAlreadySubmitted(true);
          throw new QuizError('CONFLICT', '已有提交，不能覆盖。本地输入仍在下方，可先复制保留，再查看已提交记录。');
        }
        if (result.session.businessDate !== result.currentBusinessDate) throw new QuizError('EXPIRED', '日期已变化。本地输入仍保留，请先复制后进入今日提问。');
        return result;
      });
      const saved = followup
        ? latest.session.answers.find(a => a.questionId === questionId)?.followups.find(f => f.id === followupId)?.draft
        : latest.session.drafts[questionId];
      if (saved) setVersion(saved.version);
      setErrors({}); setConflict(false);
      setMessage('已读取最新版本；本地输入保留，请检查后重新保存。');
    } catch (cause) { setErrors({ form: errorText(cause) }); }
  }
  async function showSubmitted() {
    if (!window.confirm('切换到已提交记录将关闭本地编辑区，请先复制需要保留的输入。继续查看？')) return;
    try { await mutate(api => api.detail(sessionId)); }
    catch (cause) { setErrors({ form: errorText(cause) }); }
  }
  function onSubmit(event: FormEvent) { event.preventDefault(); void write(true); }
  return <form onSubmit={onSubmit} noValidate>
    <div className={styles.field}><label htmlFor={id}>{followup ? '追问回答' : '你的回答'}</label><textarea id={id} value={text} disabled={busy} onChange={e => { setText(e.target.value); setMessage(''); }} aria-invalid={!!errors.answer} aria-describedby={`${id}-hint ${id}-error`} placeholder="用自己的话写下回答…" />
      <span className={common.muted} id={`${id}-hint`}>{hint} {text.length} / {MAX_QUIZ_TEXT} 字</span>
      <p className={styles.fieldError} id={`${id}-error`} role={errors.answer ? 'alert' : undefined}>{errors.answer}</p>
    </div>
    <label className={styles.consent}><input type="checkbox" checked={consent} disabled={busy} onChange={e => setConsent(e.target.checked)} aria-invalid={!!errors.consent} aria-describedby={`${id}-consent-error`} /><span>{IS_MOCK ? `我确认本次${followup ? '追问' : '回答'}用于反馈演示（仅本地保存，不发送第三方 AI）` : `我确认本次${followup ? '追问' : '回答'}会提交到后端并用于生成 AI 反馈`}</span></label>
    <p className={styles.fieldError} id={`${id}-consent-error`} role={errors.consent ? 'alert' : undefined}>{errors.consent}</p>
    {errors.form && <div className={common.error} role="alert">{errors.form}{conflict && !alreadySubmitted && <Button disabled={busy} onClick={reloadVersion}>读取最新版本并保留本地输入</Button>}{alreadySubmitted && <Button disabled={busy} onClick={showSubmitted}>查看已提交记录</Button>}</div>}
    <div className={common.actions}><Button variant="primary" type="submit" disabled={busy}>{busy ? '正在保存…' : followup ? `提交追问${IS_MOCK ? '，查看示例反馈' : ''}` : `完成本题${IS_MOCK ? '，查看示例反馈' : '，查看反馈'}`}</Button>{(!followup || IS_MOCK) && <Button disabled={busy} onClick={() => void write(false)}>{followup ? '保存追问草稿' : '保存草稿'}</Button>}</div>
    <p className={styles.saved} role="status">{message || (text !== baseline ? '有未保存的输入' : draft.savedAt ? '草稿已保存' : '')}</p>
  </form>;
}
