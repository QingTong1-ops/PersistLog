/* eslint-disable @typescript-eslint/no-require-imports -- Uses the existing in-memory TS harness. */
const { test } = require('node:test');
const assert = require('node:assert/strict');
const { loadSource } = require('./loader.cjs');

function setup() {
  const env = loadSource('mock');
  const { createMockReview, REVIEW_STORAGE_KEY } = env.load('lib/review/mock.ts');
  const { createMockQuiz } = env.load('lib/quiz/mock.ts');
  let time = Date.parse('2026-11-22T02:00:00Z');
  const storage = { getItem: k => env.storage.get(k) ?? null, setItem: (k, v) => env.storage.set(k, v) };
  const context = () => ({ businessDate: '2026-11-22', timezone: 'Asia/Shanghai', capacityMinutes: 144 });
  const api = createMockReview(storage, 'user:1', context, () => time, (() => { let n = 0; return () => 'review-' + (++n); })());
  return { api, env, storage, context, createMockReview, createMockQuiz, REVIEW_STORAGE_KEY, advance: ms => { time += ms; } };
}

test('P3 review overview separates all due from filtered and paginated counts', () => {
  const { api } = setup();
  const all = api.overview({ knowledge: 'all', errorType: 'all', page: 1 });
  assert.equal(all.totalDue, 3); assert.equal(all.filteredDue, 3); assert.equal(all.items.length, 3);
  const network = api.overview({ knowledge: 'network', errorType: 'all', page: 1 });
  assert.equal(network.filteredDue, 1); assert.equal(network.totalDue, 3);
  const empty = api.overview({ knowledge: 'jvm', errorType: 'expression', page: 1 });
  assert.equal(empty.filteredDue, 0); assert.equal(empty.totalPages, 1); assert.equal(empty.items.length, 0);
});

test('P3 settings validate, preview without save, save by version and restore defaults', () => {
  const { api } = setup();
  const initial = api.settings(); assert.deepEqual(Array.from(initial.intervals), [2, 3, 7, 14, 28]);
  assert.throws(() => api.previewSettings({ intervals: [2, 2, 7], dailyLimit: 10, capacityPercent: 35, priority: 'due-first' }), e => e.code === 'VALIDATION' && !!e.fields.intervals);
  const preview = api.previewSettings({ intervals: [1, 4, 9], dailyLimit: 2, capacityPercent: 20, priority: 'alternate' });
  assert.equal(preview.settings.dailyLimit, 2); assert.equal(api.settings().dailyLimit, 10); assert.ok(preview.capacityLimitMinutes > 0);
  const saved = api.saveSettings(preview.settings, initial.version, 'settings-1');
  assert.equal(saved.version, 2); assert.equal(api.saveSettings(preview.settings, initial.version, 'settings-1').version, 2);
  assert.throws(() => api.saveSettings({ ...preview.settings, dailyLimit: 3 }, initial.version, 'settings-2'), e => e.code === 'CONFLICT');
  const reset = api.resetSettings(saved.version, 'settings-reset'); assert.deepEqual(Array.from(reset.intervals), [2, 3, 7, 14, 28]); assert.equal(reset.dailyLimit, 10); assert.equal(reset.version, 3);
});

test('P3 review session requires recall before reveal and rating, then advances once', () => {
  const { api } = setup();
  const start = api.startSession({ knowledge: 'all', errorType: 'all' }, 'start-1');
  assert.equal(start.totalCount, 3); assert.equal(start.completedCount, 0);
  assert.throws(() => api.reveal(start.session.id, start.current.id), e => e.code === 'VALIDATION');
  const saved = api.saveRecall(start.session.id, start.current.id, '先判断缓存是否有效，再协商。', 0);
  assert.equal(saved.session.items[0].recallDraft.version, 1);
  const revealed = api.reveal(start.session.id, start.current.id); assert.equal(revealed.session.items[0].revealed, true);
  assert.throws(() => api.saveRecall(start.session.id, start.current.id, '覆盖原回忆', 1), e => e.code === 'CONFLICT');
  const rated = api.rate(start.session.id, start.current.id, 'wrong', 1, 'rate-1');
  assert.equal(rated.completedCount, 1); assert.equal(rated.session.currentIndex, 1); assert.equal(api.rate(start.session.id, start.current.id, 'wrong', 1, 'rate-1').completedCount, 1);
  assert.throws(() => api.rate(start.session.id, start.current.id, 'correct', 1, 'rate-2'), e => e.code === 'CONFLICT');
  const detail = api.detail(start.current.id); assert.equal(detail.mistake.stage, 2); assert.equal(detail.mistake.dueDate, '2026-11-23'); assert.equal(detail.reviewHistory.length, 1);
});

test('P3 ratings implement distinct mock outcomes and unfinished sessions do not count', () => {
  const { api } = setup();
  const start = api.startSession({ knowledge: 'all', errorType: 'all' }, 'start-2');
  const rateOne = (snapshot, rating, key, text) => { const id = snapshot.current.id; const saved = api.saveRecall(snapshot.session.id, id, text, 0); api.reveal(snapshot.session.id, id); return api.rate(snapshot.session.id, id, rating, saved.session.items.find(item => item.mistakeId === id).recallDraft.version, key); };
  const afterWrong = rateOne(start, 'wrong', 'wrong-1', '回忆一');
  const afterUnsure = rateOne(afterWrong, 'unsure', 'unsure-1', '回忆二');
  const afterCorrect = rateOne(afterUnsure, 'correct', 'correct-1', '回忆三');
  assert.equal(afterCorrect.completedCount, 3); assert.equal(afterCorrect.session.completedAt !== null, true);
  assert.equal(api.overview({ knowledge: 'all', errorType: 'all', page: 1 }).completedToday, 3);
  assert.equal(api.detail('mistake-http').reviewHistory.length, 1);
  assert.equal(api.detail('mistake-project').mistake.status, 'scheduled');
});

test('P3 capacity and daily limits preserve overflow reason and do not delete due records', () => {
  const { api } = setup();
  api.saveSettings({ intervals: [2, 3, 7, 14, 28], dailyLimit: 1, capacityPercent: 1, priority: 'due-first' }, 1, 'limit-1');
  const start = api.startSession({ knowledge: 'all', errorType: 'all' }, 'start-limited');
  assert.equal(start.totalCount, 0); assert.match(start.session.skippedReason, /保留到后续/);
  const overview = api.overview({ knowledge: 'all', errorType: 'all', page: 1 });
  assert.equal(overview.totalDue, 3); assert.equal(overview.completedToday, 0);
});

test('P3 quiz-generated mistakes sync into review without overwriting original answers', () => {
  const { api, storage, context, createMockQuiz } = setup();
  const quiz = createMockQuiz(storage, 'user:1', () => ({ businessDate: '2026-11-22', timezone: 'Asia/Shanghai' }), () => Date.parse('2026-11-22T02:00:00Z'), () => 'quiz-1');
  const session = quiz.today(); quiz.submit({ sessionId: session.session.id, questionId: 'http-cache', text: '我的原始提问回答', version: 0, consent: true, key: 'quiz-submit' });
  const after = api.overview({ knowledge: 'all', errorType: 'all', page: 1 });
  const generated = after.items.find(item => item.id === 'quiz-quiz-1');
  assert.ok(generated); assert.equal(generated.originalAnswer, '我的原始提问回答'); assert.equal(generated.source.kind, 'quiz');
});

test('P3 review Live boundary fails closed and storage failure preserves previous state', async () => {
  const { loadSource } = require('./loader.cjs');
  let calls = 0; const live = loadSource('live', () => { calls++; throw new Error('Unexpected network'); }).load('lib/review/service.ts');
  await assert.rejects(live.withReview(api => api.settings()), e => e.code === 'NOT_CONNECTED'); assert.equal(calls, 0);
  const { createMockReview, storage, context, api } = setup();
  const failing = createMockReview({ getItem: k => storage.getItem(k), setItem: () => { throw new Error('quota'); } }, 'user:1', context);
  assert.throws(() => failing.saveSettings({ intervals: [2, 3, 7, 14, 28], dailyLimit: 9, capacityPercent: 35, priority: 'due-first' }, 1, 'fail'), e => e.code === 'STORAGE');
  assert.equal(api.settings().dailyLimit, 10);
});
