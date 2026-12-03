import { QUIZ_STORAGE_KEY } from '@/lib/quiz/mock';
import { ReviewError, type ErrorTypeFilter, type MistakeFilter, type MistakeRecord, type ReviewDetail, type ReviewHistory, type ReviewOverview, type ReviewRating, type ReviewSession, type ReviewSettings, type ReviewSettingsInput, type ReviewSnapshot } from './types';
import { DEFAULT_REVIEW_SETTINGS, validateReviewSettings } from './validation';

export const REVIEW_STORAGE_KEY = 'persistlog:mock:review:v1';
const PAGE_SIZE = 5;
interface Storage { getItem(key: string): string | null; setItem(key: string, value: string): void }
interface Database {
  version: 1; owner: string; settings: ReviewSettings; mistakes: MistakeRecord[];
  history: ReviewHistory[]; sessions: ReviewSession[]; operations: Record<string, { signature: string; result: string }>;
}
interface Context { businessDate: string; timezone: string; capacityMinutes: number }
const copy = <T>(value: T): T => JSON.parse(JSON.stringify(value));
const addDays = (date: string, days: number) => new Date(Date.parse(`${date}T00:00:00Z`) + days * 86400000).toISOString().slice(0, 10);
const dateLabel = (date: string) => new Date(`${date}T00:00:00Z`).toLocaleDateString('zh-CN', { month: 'numeric', day: 'numeric', timeZone: 'Asia/Shanghai' });

function seedMistakes(date: string): MistakeRecord[] {
  return [
    { id: 'mistake-http', title: '强缓存与协商缓存分别如何判断是否命中？', knowledge: 'network', knowledgeLabel: '计算机网络', errorType: 'concept', errorTypeLabel: '概念不清', source: { kind: 'quiz', label: '每日提问 · ' + dateLabel(addDays(date, -9)), resourceId: 'quiz-demo-http', recordedAt: addDays(date, -9) }, stage: 3, dueDate: date, originalAnswer: '只要设置 ETag，浏览器就不会再发送请求。', reference: ['先判断本地缓存是否有效。', '缓存过期后使用验证器向服务端确认。', '区分强缓存、协商缓存与 304 的关系。'], estimatedMinutes: 5, status: 'due' },
    { id: 'mistake-jvm', title: '线程池的队列满且达到最大线程数后会发生什么？', knowledge: 'jvm', knowledgeLabel: 'JVM', errorType: 'boundary', errorTypeLabel: '边界遗漏', source: { kind: 'practice', label: '代码评审 · ' + dateLabel(addDays(date, -10)), resourceId: 'practice-demo-jvm', recordedAt: addDays(date, -10) }, stage: 2, dueDate: date, originalAnswer: '会继续创建新线程处理请求。', reference: ['达到最大线程数且队列已满时执行拒绝策略。', '说明不同策略对调用方和任务的影响。', '结合监控与背压选择策略。'], estimatedMinutes: 5, status: 'due' },
    { id: 'mistake-project', title: '如何向面试官解释订单接口的幂等设计？', knowledge: 'project', knowledgeLabel: '项目表达', errorType: 'expression', errorTypeLabel: '表达结构缺失', source: { kind: 'project', label: '项目提问 · ' + dateLabel(addDays(date, -11)), resourceId: 'project-demo-order', recordedAt: addDays(date, -11) }, stage: 1, dueDate: date, originalAnswer: '加一个幂等键，重复请求就不处理了。', reference: ['说明请求标识和唯一约束。', '解释并发下的原子校验与结果返回。', '补充异常重试与补偿路径。'], estimatedMinutes: 5, status: 'due' },
    { id: 'mistake-lru', title: 'LRU 缓存淘汰时如何处理过期键？', knowledge: 'network', knowledgeLabel: '计算机网络', errorType: 'boundary', errorTypeLabel: '边界遗漏', source: { kind: 'practice', label: '代码评审 · ' + dateLabel(addDays(date, -5)), resourceId: 'practice-demo-lru', recordedAt: addDays(date, -5) }, stage: 7, dueDate: addDays(date, 2), originalAnswer: '只要容量满了就删除队尾元素。', reference: ['先明确过期检查时机。', '区分容量淘汰和时间淘汰。', '补充并发访问与空值边界。'], estimatedMinutes: 5, status: 'scheduled' },
  ];
}

/** Mock review state is local and deterministic; formal scheduling remains a backend responsibility. */
export function createMockReview(storage: Storage, owner: string, context: () => Context, clock = () => Date.now(), makeId = () => crypto.randomUUID()) {
  const iso = () => new Date(clock()).toISOString();
  const write = (db: Database) => { try { storage.setItem(REVIEW_STORAGE_KEY, JSON.stringify(db)); } catch { throw new ReviewError('STORAGE', '无法保存复习演示数据，请检查会话存储权限；输入仍保留在页面。'); } };
  function read(): Database {
    let db: Database | null;
    try { const raw = storage.getItem(REVIEW_STORAGE_KEY); db = raw ? JSON.parse(raw) : null; } catch { throw new ReviewError('STORAGE', '无法读取复习演示数据，请使用“重置演示”后重试。'); }
    if (!db || db.owner !== owner) { db = { version: 1, owner, settings: { ...DEFAULT_REVIEW_SETTINGS, intervals: [...DEFAULT_REVIEW_SETTINGS.intervals], version: 1, updatedAt: null }, mistakes: seedMistakes(context().businessDate), history: [], sessions: [], operations: {} }; write(db); }
    if (db.version !== 1 || !Array.isArray(db.mistakes) || !Array.isArray(db.sessions) || !db.settings) throw new ReviewError('STORAGE', '复习演示数据格式不兼容，请重置演示。');
    syncQuizMistakes(db);
    return db;
  }
  function syncQuizMistakes(db: Database) {
    let quiz: { sessions?: { id: string; questions: { id: string; title: string; category: string; ability: string; source: { kind: string; label: string; resourceId: string } }[]; answers: { id: string; questionId: string; text: string; submittedAt: string; feedback: { mistakeId: string | null; reference: string[] } }[] }[]; mistakes?: { id: string; sessionId: string; questionId: string; answerId: string; originalAnswer: string; reference: string[] }[] } | null = null;
    try { const raw = storage.getItem(QUIZ_STORAGE_KEY); quiz = raw ? JSON.parse(raw) : null; } catch { return; }
    for (const source of quiz?.mistakes ?? []) {
      if (db.mistakes.some(item => item.id === 'quiz-' + source.id)) continue;
      const session = quiz?.sessions?.find(item => item.id === source.sessionId);
      const question = session?.questions.find(item => item.id === source.questionId);
      const answer = session?.answers.find(item => item.id === source.answerId);
      if (!question || !answer) continue;
      const knowledge: MistakeFilter = question.source.kind === 'mistake' ? 'jvm' : question.source.kind === 'project' ? 'project' : 'network';
      db.mistakes.push({ id: 'quiz-' + source.id, title: question.title, knowledge, knowledgeLabel: question.ability, errorType: 'concept', errorTypeLabel: '概念不清', source: { kind: 'quiz', label: question.source.label, resourceId: question.source.resourceId, recordedAt: answer.submittedAt.slice(0, 10) }, stage: 1, dueDate: context().businessDate, originalAnswer: source.originalAnswer, reference: source.reference, estimatedMinutes: 5, status: 'due' });
    }
  }
  function mistakeOf(db: Database, id: string) { const item = db.mistakes.find(value => value.id === id); if (!item) throw new ReviewError('NOT_FOUND', '找不到这道错题，可能已被重置或不再属于当前演示账户。'); return item; }
  function sessionOf(db: Database, id: string) { const session = db.sessions.find(value => value.id === id); if (!session) throw new ReviewError('NOT_FOUND', '找不到这次复习会话。'); return session; }
  function due(item: MistakeRecord) { return item.status === 'due' && item.dueDate <= context().businessDate; }
  function filtered(filter: { knowledge: MistakeFilter; errorType: ErrorTypeFilter }) { return read().mistakes.filter(item => due(item) && (filter.knowledge === 'all' || item.knowledge === filter.knowledge) && (filter.errorType === 'all' || item.errorType === filter.errorType)); }
  function snapshot(db: Database, session: ReviewSession): ReviewSnapshot {
    const index = Math.min(session.currentIndex, Math.max(0, session.itemIds.length - 1));
    return copy({ session, current: session.itemIds.length ? mistakeOf(db, session.itemIds[index]) : null, serverNow: iso(), currentBusinessDate: context().businessDate, completedCount: session.items.filter(item => item.rating).length, totalCount: session.itemIds.length });
  }
  function signature(value: unknown) { return JSON.stringify(value); }
  function idempotent(db: Database, key: string, value: unknown): string | null {
    if (!key.trim()) throw new ReviewError('VALIDATION', '缺少操作标识，请重试。');
    const previous = db.operations[key]; if (!previous) return null; if (previous.signature !== signature(value)) throw new ReviewError('CONFLICT', '重复操作的内容不同，请读取最新状态。'); return previous.result;
  }
  function currentItem(session: ReviewSession, id: string) { const item = session.items.find(value => value.itemId === id || value.mistakeId === id); if (!item) throw new ReviewError('NOT_FOUND', '这道题不属于当前复习会话。'); return item; }
  function ensureToday(session: ReviewSession) { if (session.businessDate !== context().businessDate) throw new ReviewError('EXPIRED', '业务日期已变化；请返回错题库重新开始今日复习。'); }
  return {
    overview(filter: { knowledge: MistakeFilter; errorType: ErrorTypeFilter; page: number }): ReviewOverview {
      const db = read(), allDue = db.mistakes.filter(due), selected = allDue.filter(item => (filter.knowledge === 'all' || item.knowledge === filter.knowledge) && (filter.errorType === 'all' || item.errorType === filter.errorType));
      const page = Math.max(1, filter.page), totalPages = Math.max(1, Math.ceil(selected.length / PAGE_SIZE)), safePage = Math.min(page, totalPages);
      const completedToday = db.history.filter(item => item.createdAt.slice(0, 10) === context().businessDate).length;
      const usedMinutes = db.history.filter(item => item.createdAt.slice(0, 10) === context().businessDate).reduce(sum => sum + 5, 0);
      const capacityLimitMinutes = Math.floor(context().capacityMinutes * db.settings.capacityPercent / 100);
      return { items: copy(selected.slice((safePage - 1) * PAGE_SIZE, safePage * PAGE_SIZE)), totalDue: allDue.length, filteredDue: selected.length, completedToday, remainingDue: Math.max(0, allDue.length - completedToday), dailyLimit: db.settings.dailyLimit, capacityMinutes: context().capacityMinutes, capacityLimitMinutes, usedMinutes, page: safePage, pageSize: PAGE_SIZE, totalPages, knowledgeOptions: [{ id: 'network', name: '计算机网络' }, { id: 'jvm', name: 'JVM' }, { id: 'project', name: '项目表达' }], questionTypes: ['concept', 'boundary', 'expression'] };
    },
    detail(id: string): ReviewDetail { const db = read(); return { mistake: copy(mistakeOf(db, id)), reviewHistory: copy(db.history.filter(item => item.mistakeId === id)) }; },
    settings(): ReviewSettings { return copy(read().settings); },
    previewSettings(input: ReviewSettingsInput) {
      const db = read(), errors = validateReviewSettings(input); if (Object.keys(errors).length) throw new ReviewError('VALIDATION', '请先修正复习设置中的字段错误。', errors);
      const dueCount = db.mistakes.filter(due).length, capacityLimitMinutes = Math.floor(context().capacityMinutes * input.capacityPercent / 100), limit = Math.min(input.dailyLimit, Math.floor(capacityLimitMinutes / 5));
      return { settings: copy(input), dueCount, estimatedMinutes: Math.min(dueCount, limit) * 5, capacityLimitMinutes, affectedCount: db.mistakes.filter(item => item.status !== 'mastered').length, warning: dueCount > limit ? `今日有 ${dueCount} 道到期题，按当前设置最多安排 ${limit} 道，其余将保留到后续日期。` : null };
    },
    saveSettings(input: ReviewSettingsInput, version: number, key: string): ReviewSettings {
      const db = read(), cached = idempotent(db, key, { action: 'save-settings', input, version }); if (cached) return copy(read().settings);
      const errors = validateReviewSettings(input); if (Object.keys(errors).length) throw new ReviewError('VALIDATION', '请先修正复习设置中的字段错误。', errors);
      if (db.settings.version !== version) throw new ReviewError('CONFLICT', '复习设置已在其他页面更新，当前输入未覆盖。');
      db.settings = { ...copy(input), version: version + 1, updatedAt: iso() }; db.operations[key] = { signature: signature({ action: 'save-settings', input, version }), result: 'saved' }; write(db); return copy(db.settings);
    },
    resetSettings(version: number, key: string): ReviewSettings {
      return this.saveSettings({ ...DEFAULT_REVIEW_SETTINGS, intervals: [...DEFAULT_REVIEW_SETTINGS.intervals] }, version, key);
    },
    startSession(filter: { knowledge: MistakeFilter; errorType: ErrorTypeFilter }, key: string): ReviewSnapshot {
      const db = read(), cached = idempotent(db, key, { action: 'start-session', filter }); if (cached) return snapshot(db, sessionOf(db, cached));
      const candidates = filtered(filter), capacityLimit = Math.floor(context().capacityMinutes * db.settings.capacityPercent / 100), available = Math.max(0, Math.min(db.settings.dailyLimit, Math.floor((capacityLimit - db.history.filter(item => item.createdAt.slice(0, 10) === context().businessDate).length * 5) / 5)));
      const items = candidates.slice(0, available), session: ReviewSession = { id: makeId(), businessDate: context().businessDate, timezone: context().timezone, itemIds: items.map(item => item.id), currentIndex: 0, items: items.map(item => ({ itemId: item.id, mistakeId: item.id, recallDraft: { text: '', version: 0, savedAt: null }, recalledAnswer: null, revealed: false, rating: null, historyId: null })), createdAt: iso(), completedAt: items.length ? null : iso(), settingsVersion: db.settings.version, skippedReason: candidates.length > items.length ? `当前配额最多安排 ${items.length} 道，剩余 ${candidates.length - items.length} 道保留到后续。` : null };
      db.sessions.push(session); db.operations[key] = { signature: signature({ action: 'start-session', filter }), result: session.id }; write(db); return snapshot(db, session);
    },
    session(id: string): ReviewSnapshot { const db = read(), session = sessionOf(db, id); return snapshot(db, session); },
    saveRecall(sessionId: string, mistakeId: string, text: string, version: number): ReviewSnapshot {
      const db = read(), session = sessionOf(db, sessionId); ensureToday(session); const item = currentItem(session, mistakeId); if (item.revealed) throw new ReviewError('CONFLICT', '已经展开参考内容，不能覆盖本次回忆。'); if (text.length > 10000) throw new ReviewError('VALIDATION', '本次回忆请控制在 10000 字以内。', { answer: '本次回忆请控制在 10000 字以内。' }); if (item.recallDraft.version !== version) throw new ReviewError('CONFLICT', '本次回忆已变化，请读取最新状态。'); item.recallDraft = { text, version: version + 1, savedAt: iso() }; write(db); return snapshot(db, session);
    },
    reveal(sessionId: string, mistakeId: string): ReviewSnapshot {
      const db = read(), session = sessionOf(db, sessionId); ensureToday(session); const item = currentItem(session, mistakeId); if (!item.recallDraft.text.trim()) throw new ReviewError('VALIDATION', '请先保存本次回忆回答，再展开参考要点。', { answer: '请先保存本次回忆回答，再展开参考要点。' }); item.recalledAnswer = item.recallDraft.text; item.revealed = true; write(db); return snapshot(db, session);
    },
    rate(sessionId: string, mistakeId: string, rating: ReviewRating, version: number, key: string): ReviewSnapshot {
      const db = read(), cached = idempotent(db, key, { action: 'rate', sessionId, mistakeId, rating, version }); if (cached) return snapshot(db, sessionOf(db, cached)); const session = sessionOf(db, sessionId); ensureToday(session); const item = currentItem(session, mistakeId); const mistake = mistakeOf(db, mistakeId); if (!item.revealed) throw new ReviewError('VALIDATION', '请先展开原始回答与参考要点，再选择掌握结果。'); if (item.rating) throw new ReviewError('CONFLICT', '这道题已经评级，不会重复推进阶段。'); if (item.recallDraft.version !== version) throw new ReviewError('CONFLICT', '本次回忆已变化，请读取最新状态。');
      const fromStage = mistake.stage; let toStage = fromStage; let nextDueDate: string | null = context().businessDate; let reason = '保持当前阶段。';
      if (rating === 'wrong') { toStage = Math.max(1, fromStage - 1); nextDueDate = addDays(context().businessDate, 1); reason = '答错，回退一级并安排次日优先复现。'; }
      else if (rating === 'unsure') { nextDueDate = addDays(context().businessDate, db.settings.intervals[Math.min(fromStage - 1, db.settings.intervals.length - 1)]); reason = '答对但不确定，保持当前阶段。'; }
      else { toStage = Math.min(db.settings.intervals.length, fromStage + 1); nextDueDate = toStage > fromStage ? addDays(context().businessDate, db.settings.intervals[Math.min(toStage - 1, db.settings.intervals.length - 1)]) : null; reason = toStage > fromStage ? '答对且确定，进入下一阶段。' : '已到最后阶段，标记为已掌握。'; }
      const history: ReviewHistory = { id: makeId(), mistakeId, rating, fromStage, toStage, nextDueDate, reason, createdAt: iso(), sessionId, recallAnswer: item.recallDraft.text }; db.history.push(history); item.rating = rating; item.historyId = history.id; mistake.stage = toStage; mistake.dueDate = nextDueDate ?? context().businessDate; mistake.status = nextDueDate ? 'scheduled' : 'mastered'; session.currentIndex = Math.min(session.itemIds.length, session.currentIndex + 1); if (session.currentIndex >= session.itemIds.length) session.completedAt = iso(); db.operations[key] = { signature: signature({ action: 'rate', sessionId, mistakeId, rating, version }), result: sessionId }; write(db); return snapshot(db, session);
    },
    leave(sessionId: string, reason: string): ReviewSnapshot { const db = read(), session = sessionOf(db, sessionId); ensureToday(session); session.skippedReason = reason || '用户暂时退出复习。'; write(db); return snapshot(db, session); },
  };
}

