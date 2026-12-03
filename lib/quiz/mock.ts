import { DEMO_QUESTIONS, demoFeedback } from './fixtures';
import { QuizError, type QuizAnswer, type QuizFollowup, type QuizQuestion, type QuizSession, type QuizSnapshot, type QuizSubmit, type QuizWrite, type TimerAction } from './types';
import { validateQuizText } from './validation';

export const QUIZ_STORAGE_KEY = 'persistlog:mock:quiz:v1';
interface Storage { getItem(key: string): string | null; setItem(key: string, value: string): void }
interface Database {
  version: 1; owner: string; sessions: QuizSession[];
  operations: Record<string, { signature: string; sessionId: string }>;
  /** P3-04 can consume these immutable source records; no review scheduling yet. */
  mistakes: { id: string; sessionId: string; questionId: string; answerId: string; answerVersion: number; originalAnswer: string; reference: string[] }[];
}
interface Context { businessDate: string; timezone: string }
const copy = <T>(value: T): T => JSON.parse(JSON.stringify(value));

/** Synchronous, deterministic data engine wrapped by the async service. No network or AI. */
export function createMockQuiz(storage: Storage, owner: string, context: () => Context,
  clock = () => Date.now(), makeId = () => crypto.randomUUID(), questions: QuizQuestion[] = DEMO_QUESTIONS) {
  const iso = () => new Date(clock()).toISOString();
  function write(db: Database) {
    try { storage.setItem(QUIZ_STORAGE_KEY, JSON.stringify(db)); }
    catch { throw new QuizError('STORAGE', '无法保存演示数据，请检查会话存储权限或空间；输入仍保留在页面。'); }
  }
  function read(): Database {
    let db: Database | null;
    try { const raw = storage.getItem(QUIZ_STORAGE_KEY); db = raw ? JSON.parse(raw) : null; }
    catch { throw new QuizError('STORAGE', '无法读取演示数据，请使用右下角“重置演示”后重试。'); }
    if (!db || db.owner !== owner) { db = { version: 1, owner, sessions: [], operations: {}, mistakes: [] }; write(db); }
    if (db.version !== 1 || !Array.isArray(db.sessions) || !Array.isArray(db.mistakes) || !db.operations) throw new QuizError('STORAGE', '演示数据格式不兼容，请重置演示。');
    migrate(db);
    return db;
  }
  function migrate(db: Database) {
    // Older demo snapshots only had a single follow-up. Upgrade in place so a
    // preview tab does not lose saved answers after the model change.
    for (const session of db.sessions) for (const answer of session.answers) {
      answer.feedback.dimensions = (answer.feedback.dimensions ?? []).map(item => ({ ...item, score: item.score ?? null }));
      if (answer.feedback.status === undefined) answer.feedback.status = 'succeeded';
      if (answer.feedback.error === undefined) answer.feedback.error = null;
      if (!Array.isArray(answer.followups)) {
        const existing = answer.followup;
        answer.followups = [{ id: answer.id + '-followup', question: answer.feedback.followup, draft: existing?.draft ?? { text: '', version: 0, savedAt: null }, submitted: existing?.submitted ? { ...existing.submitted, score: null } : null, feedbackStatus: existing?.submitted ? 'succeeded' : null, feedbackError: null }];
      }
      if (answer.followups.length) answer.followup = answer.followups[0];
      if (answer.feedbackStatus === undefined) answer.feedbackStatus = 'succeeded';
      if (answer.feedbackError === undefined) answer.feedbackError = null;
    }
  }
  function sessionOf(db: Database, id: string) {
    const session = db.sessions.find(s => s.id === id);
    if (!session) throw new QuizError('NOT_FOUND', '找不到这次提问，可能已重置演示或切换了账户。');
    return session;
  }
  function snapshot(session: QuizSession): QuizSnapshot {
    return copy({ session, serverNow: iso(), currentBusinessDate: context().businessDate,
      answeredCount: session.answers.length, complete: session.questions.length > 0 && session.answers.length === session.questions.length });
  }
  function ensureToday(session: QuizSession) {
    if (session.businessDate !== context().businessDate) throw new QuizError('EXPIRED', '业务日期已变化。本地输入已保留；旧会话可回顾，请进入今日提问继续。');
  }
  function questionOf(session: QuizSession, id: string) {
    const question = session.questions.find(q => q.id === id);
    if (!question) throw new QuizError('NOT_FOUND', '这道题不属于当前会话。');
    return question;
  }
  function checkText(text: string, required: boolean) {
    const error = validateQuizText(text, required);
    if (error) throw new QuizError('VALIDATION', error, { answer: error });
  }
  function checkVersion(current: number, submitted: number) {
    if (current !== submitted) throw new QuizError('CONFLICT', '内容版本已变化，未覆盖任何回答。请先读取最新状态；本地输入会保留。');
  }
  function checkConsent(consent: boolean) {
    if (!consent) throw new QuizError('VALIDATION', '请确认本次回答反馈用途后再提交。', { consent: '请确认本次回答反馈用途后再提交。' });
  }
  function duplicate(db: Database, key: string, signature: string): QuizSnapshot | null {
    if (!key.trim()) throw new QuizError('VALIDATION', '缺少提交标识，请重试。');
    const previous = db.operations[key];
    if (!previous) return null;
    if (previous.signature !== signature) throw new QuizError('CONFLICT', '重复提交的内容不同，请重新检查回答。');
    return snapshot(sessionOf(db, previous.sessionId));
  }
  function followupOf(session: QuizSession, questionId: string) {
    questionOf(session, questionId);
    const answer = session.answers.find(a => a.questionId === questionId);
    if (!answer) throw new QuizError('NOT_FOUND', '请先提交本题回答，再进行追问。');
    return answer;
  }
  return {
    today(): QuizSnapshot {
      const db = read(), current = context();
      let session = db.sessions.find(s => s.businessDate === current.businessDate);
      if (!session) {
        session = { id: makeId(), businessDate: current.businessDate, timezone: current.timezone, createdAt: iso(), status: 'ready',
          questions: copy(questions), drafts: Object.fromEntries(questions.map(q => [q.id, { text: '', version: 0, savedAt: null }])), answers: [],
          timer: { version: 0, durationSeconds: 600, elapsedSeconds: 0, runningSince: null, enabled: false } };
        db.sessions.push(session); write(db);
      }
      return snapshot(session);
    },
    detail(id: string): QuizSnapshot { return snapshot(sessionOf(read(), id)); },
    saveDraft(input: QuizWrite): QuizSnapshot {
      const db = read(), session = sessionOf(db, input.sessionId); ensureToday(session); questionOf(session, input.questionId);
      if (session.answers.some(a => a.questionId === input.questionId)) throw new QuizError('CONFLICT', '该题已提交，原始回答不可覆盖。');
      checkText(input.text, false); checkVersion(session.drafts[input.questionId].version, input.version);
      session.drafts[input.questionId] = { text: input.text, version: input.version + 1, savedAt: iso() };
      write(db); return snapshot(session);
    },
    submit(input: QuizSubmit): QuizSnapshot {
      const db = read(), signature = JSON.stringify(['answer', input]);
      const cached = duplicate(db, input.key, signature); if (cached) return cached;
      const session = sessionOf(db, input.sessionId); ensureToday(session);
      const question = questionOf(session, input.questionId); checkText(input.text, true); checkConsent(input.consent);
      if (session.answers.some(a => a.questionId === input.questionId)) throw new QuizError('CONFLICT', '该题已提交，请查看已保存的回答；不会重复计数。');
      checkVersion(session.drafts[input.questionId].version, input.version);
      const answerId = makeId();
      // Explicit fixture choice, never a score inferred from user input.
      const mistakeId = question.id === 'http-cache' || question.id === 'jvm-pool' ? makeId() : null;
      const feedback = demoFeedback(question, answerId, mistakeId);
      const followups: QuizFollowup[] = [{ id: makeId(), question: feedback.followup, draft: { text: '', version: 0, savedAt: null }, submitted: null, feedbackStatus: null, feedbackError: null }];
      const answer: QuizAnswer = { id: answerId, questionId: question.id, version: 1, text: input.text.trim(), submittedAt: iso(),
        consent: { scope: 'quiz_feedback_demo', version: '1', grantedAt: iso() }, feedback,
        feedbackStatus: 'succeeded', feedbackError: null, followups, followup: followups[0] };
      session.answers.push(answer);
      if (mistakeId) db.mistakes.push({ id: mistakeId, sessionId: session.id, questionId: question.id, answerId, answerVersion: 1, originalAnswer: answer.text, reference: feedback.reference });
      db.operations[input.key] = { signature, sessionId: session.id }; write(db); return snapshot(session);
    },
    saveFollowup(input: QuizWrite): QuizSnapshot {
      const db = read(), session = sessionOf(db, input.sessionId); ensureToday(session);
      const answer = followupOf(session, input.questionId);
      const followup = answer.followups[0];
      if (followup.submitted) throw new QuizError('CONFLICT', '追问已提交，不覆盖已保存的追问回答。');
      checkText(input.text, false); checkVersion(followup.draft.version, input.version);
      followup.draft = { text: input.text, version: input.version + 1, savedAt: iso() };
      answer.followup = answer.followups[0];
      write(db); return snapshot(session);
    },
    submitFollowup(input: QuizSubmit): QuizSnapshot {
      const db = read(), signature = JSON.stringify(['followup', input]);
      const cached = duplicate(db, input.key, signature); if (cached) return cached;
      const session = sessionOf(db, input.sessionId); ensureToday(session);
      const answer = followupOf(session, input.questionId); checkText(input.text, true); checkConsent(input.consent);
      const followup = answer.followups[0];
      if (followup.submitted) throw new QuizError('CONFLICT', '追问已提交，不覆盖已有反馈。');
      checkVersion(followup.draft.version, input.version);
      followup.submitted = { text: input.text.trim(), submittedAt: iso(), score: null, feedback: '追问示例反馈：补充可观测指标、重试边界和恢复后的验证方法。此内容为预置示例，与输入无关。' };
      followup.feedbackStatus = 'succeeded';
      answer.followup = answer.followups[0];
      db.operations[input.key] = { signature, sessionId: session.id }; write(db); return snapshot(session);
    },
    retryFeedback(sessionId: string, _answerId: string): QuizSnapshot { return snapshot(sessionOf(read(), sessionId)); },
    retryFollowup(sessionId: string, _followupId: string): QuizSnapshot { return snapshot(sessionOf(read(), sessionId)); },
    timer(id: string, action: TimerAction, version: number): QuizSnapshot {
      const db = read(), session = sessionOf(db, id); ensureToday(session);
      const timer = session.timer; checkVersion(timer.version, version);
      if ((action === 'start' && timer.enabled) || (action === 'resume' && (!timer.enabled || timer.runningSince)) || (action === 'pause' && !timer.runningSince)) throw new QuizError('CONFLICT', '计时状态已变化，请读取最新状态。');
      if (action === 'pause') {
        timer.elapsedSeconds += Math.max(0, (clock() - Date.parse(timer.runningSince!)) / 1000); timer.runningSince = null;
      } else { timer.enabled = true; timer.runningSince = iso(); }
      timer.version++; write(db); return snapshot(session);
    },
  };
}
