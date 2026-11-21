/* eslint-disable @typescript-eslint/no-require-imports -- Uses the existing in-memory TS harness. */
const { test } = require('node:test');
const assert = require('node:assert/strict');
const { loadSource } = require('./loader.cjs');

function setup() {
  const env = loadSource('mock');
  const { createMockQuiz, QUIZ_STORAGE_KEY } = env.load('lib/quiz/mock.ts');
  let time = Date.parse('2026-11-21T02:00:00Z'), serial = 0, date = '2026-11-21';
  const storage = { getItem: k => env.storage.get(k) ?? null, setItem: (k,v) => env.storage.set(k,v) };
  const context = () => ({ businessDate: date, timezone: 'Asia/Shanghai' });
  const api = createMockQuiz(storage, 'user:1', context, () => time, () => 'id-' + (++serial));
  const first = api.today();
  const input = { sessionId: first.session.id, questionId: first.session.questions[0].id, text: '先判断有效期，再使用验证器协商。', version: 0, consent: true, key: 'submit-1' };
  return { api, first, input, env, storage, context, createMockQuiz, QUIZ_STORAGE_KEY, advance: ms => time += ms, day: next => date = next };
}
test('P3 same-day session and versioned drafts restore; drafts never complete a question', () => {
  const { api, first, input, createMockQuiz, storage, context } = setup();
  assert.equal(api.today().session.id, first.session.id);
  const saved = api.saveDraft(input);
  assert.equal(saved.answeredCount, 0); assert.equal(saved.complete, false);
  assert.equal(saved.session.drafts[input.questionId].version, 1);
  assert.throws(() => api.saveDraft(input), e => e.code === 'CONFLICT');
  const restored = createMockQuiz(storage, 'user:1', context).detail(first.session.id);
  assert.equal(restored.session.drafts[input.questionId].text, input.text);
});
test('P3 submission requires nonempty text and separate consent, including followups', () => {
  const { api, input, env } = setup();
  assert.throws(() => api.submit({ ...input, text: ' \n ' }), e => e.code === 'VALIDATION' && !!e.fields.answer);
  assert.throws(() => api.submit({ ...input, consent: false }), e => e.code === 'VALIDATION' && !!e.fields.consent);
  assert.throws(() => api.submit({ ...input, text: '长'.repeat(10001) }), e => e.code === 'VALIDATION');
  assert.equal(api.today().answeredCount, 0);
  const { validateQuizText } = env.load('lib/quiz/validation.ts');
  assert.equal(validateQuizText('', false), '');
  api.submit(input);
  assert.throws(() => api.submitFollowup({ ...input, key: 'followup', consent: false }), e => e.code === 'VALIDATION');
  assert.throws(() => api.submitFollowup({ ...input, key: 'followup', text: '' }), e => e.code === 'VALIDATION');
});
test('P3 immutable answer/feedback binding, idempotency and mistake source deduplication', () => {
  const { api, input, env, QUIZ_STORAGE_KEY } = setup();
  const result = api.submit(input), answer = result.session.answers[0];
  assert.equal(api.submit(input).answeredCount, 1);
  assert.throws(() => api.submit({ ...input, text: 'different' }), e => e.code === 'CONFLICT');
  assert.throws(() => api.submit({ ...input, key: 'new' }), e => e.code === 'CONFLICT');
  assert.throws(() => api.saveDraft(input), e => e.code === 'CONFLICT');
  assert.equal(answer.feedback.answerId, answer.id); assert.equal(answer.feedback.answerVersion, answer.version);
  input.text = 'changed after submit'; answer.text = 'changed result object';
  const stored = JSON.parse(env.storage.get(QUIZ_STORAGE_KEY));
  assert.equal(stored.mistakes.length, 1);
  assert.notEqual(stored.mistakes[0].originalAnswer, input.text);
  assert.equal(stored.mistakes[0].answerId, api.today().session.answers[0].id);
  assert.equal(api.today().answeredCount, 1);
});
test('P3 feedback fixtures do not infer scores from answer contents', () => {
  const a = setup(), b = setup();
  const one = a.api.submit(a.input).session.answers[0];
  const two = b.api.submit({ ...b.input, text: '完全不同的输入内容，不能据此伪造评分。' }).session.answers[0];
  assert.equal(one.feedback.summary, two.feedback.summary);
  assert.equal('score' in one.feedback, false);
});
test('P3 followup drafts and immutable feedback restore without changing daily completion count', () => {
  const { api, input, createMockQuiz, storage, context } = setup();
  assert.throws(() => api.saveFollowup(input), e => e.code === 'NOT_FOUND');
  api.submit(input);
  api.saveFollowup({ ...input, text: '观察指标与补偿路径' });
  assert.throws(() => api.saveFollowup(input), e => e.code === 'CONFLICT');
  const followup = { ...input, version: 1, key: 'followup', text: '异常计数、重试上限与恢复验证。' };
  assert.equal(api.submitFollowup(followup).answeredCount, 1);
  assert.equal(api.submitFollowup(followup).answeredCount, 1);
  assert.throws(() => api.submitFollowup({ ...followup, key: 'followup2' }), e => e.code === 'CONFLICT');
  const restored = createMockQuiz(storage, 'user:1', context).detail(input.sessionId);
  assert.equal(restored.session.answers[0].followup.submitted.text, followup.text);
});
test('P3 timer pause/resume/refresh/expiry only affects display and never submits', () => {
  const { api, input, advance, env, createMockQuiz, storage, context } = setup();
  const { timerRemaining } = env.load('lib/quiz/validation.ts');
  let current = api.timer(input.sessionId, 'start', 0);
  assert.equal(timerRemaining(current.session.timer, Date.parse(current.serverNow)), 600);
  advance(20000); current = api.timer(input.sessionId, 'pause', 1);
  advance(60000); current = api.detail(input.sessionId);
  assert.equal(timerRemaining(current.session.timer, Date.parse(current.serverNow)), 580);
  assert.throws(() => api.timer(input.sessionId, 'resume', 1), e => e.code === 'CONFLICT');
  api.timer(input.sessionId, 'resume', 2);
  advance(600000); current = api.detail(input.sessionId);
  assert.equal(timerRemaining(current.session.timer, Date.parse(current.serverNow)), 0);
  assert.equal(current.answeredCount, 0);
  assert.equal(createMockQuiz(storage, 'user:1', context).detail(input.sessionId).session.timer.enabled, true);
  assert.equal(api.submit(input).answeredCount, 1);
});
test('P3 counts actual 3/5 questions, supports empty result and completion review', () => {
  const { createMockQuiz, env, context } = setup();
  const { DEMO_QUESTIONS } = env.load('lib/quiz/fixtures.ts');
  for (const size of [0, 3, 5]) {
    const raw = new Map(); const storage = { getItem: k => raw.get(k) ?? null, setItem: (k,v) => raw.set(k,v) };
    const questions = Array.from({ length: size }, (_, i) => ({ ...DEMO_QUESTIONS[i % 4], id: 'question-' + i }));
    let serial = 0;
    const api = createMockQuiz(storage, 'u', context, () => 1, () => 'id-' + (++serial), questions);
    const first = api.today(); assert.equal(first.session.questions.length, size);
    for (const question of questions) api.submit({ sessionId: first.session.id, questionId: question.id, text: 'answer', version: 0, consent: true, key: question.id });
    assert.equal(api.today().answeredCount, size); assert.equal(api.today().complete, size > 0);
    assert.equal(api.detail(first.session.id).session.answers.length, size);
  }
});
test('P3 business date switch, identity isolation and missing resource boundaries', () => {
  const { api, input, day, createMockQuiz, storage, context } = setup();
  api.saveDraft(input); day('2026-11-22');
  const today = api.today(); assert.notEqual(today.session.id, input.sessionId);
  assert.throws(() => api.submit({ ...input, version: 1 }), e => e.code === 'EXPIRED');
  assert.equal(api.detail(input.sessionId).session.drafts[input.questionId].text, input.text);
  assert.throws(() => api.detail('unknown'), e => e.code === 'NOT_FOUND');
  assert.throws(() => api.saveDraft({ ...input, sessionId: today.session.id, questionId: 'unknown' }), e => e.code === 'NOT_FOUND');
  const other = createMockQuiz(storage, 'user:2', context);
  assert.equal(other.today().answeredCount, 0);
  assert.throws(() => other.detail(input.sessionId), e => e.code === 'NOT_FOUND');
});
test('P3 storage failures are explicit; unsuccessful writes never alter persisted input', () => {
  const { createMockQuiz, storage, context, input, api } = setup();
  let denied = false;
  const fragile = { getItem: k => storage.getItem(k), setItem: (k,v) => { if (denied) throw new Error('Quota exceeded'); storage.setItem(k,v); } };
  const failing = createMockQuiz(fragile, 'user:1', context); denied = true;
  assert.throws(() => failing.saveDraft(input), e => e.code === 'STORAGE');
  assert.equal(api.detail(input.sessionId).session.drafts[input.questionId].text, '');
  const malformed = createMockQuiz({ getItem: () => '{', setItem() {} }, 'user:1', context);
  assert.throws(() => malformed.today(), e => e.code === 'STORAGE');
});
test('P3 service uses async Mock repository; Live refuses before any HTTP request', async () => {
  let calls = 0;
  const fetch = () => { calls++; throw new Error('Unexpected real network'); };
  const liveService = loadSource('live', fetch).load('lib/quiz/service.ts');
  await assert.rejects(liveService.withQuiz(api => api.today()), e => e.code === 'NOT_CONNECTED');
  assert.equal(calls, 0);
  const env = loadSource('mock', fetch);
  const p1 = env.load('lib/api/live.ts'); await p1.live.auth.login('demo@example.test', 'demo-password');
  const service = env.load('lib/quiz/service.ts');
  const session = await service.withQuiz(api => api.today());
  assert.equal(session.session.questions.length, 4);
  assert.equal(calls, 0);
  await assert.rejects(service.withQuiz(api => api.today(), AbortSignal.abort()), e => e.name === 'AbortError');
});
