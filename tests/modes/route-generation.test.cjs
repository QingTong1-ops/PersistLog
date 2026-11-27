/* eslint-disable @typescript-eslint/no-require-imports -- Uses the existing in-memory TS harness. */
const { test } = require('node:test');
const assert = require('node:assert/strict');
const { loadSource } = require('./loader.cjs');

function setup() {
  const env = loadSource('mock');
  const { createMockRouteGeneration } = env.load('lib/route-generation/mock.ts');
  let time = Date.parse('2026-11-27T02:00:00Z'), serial = 0;
  const storage = { getItem: key => env.storage.get(key) ?? null, setItem: (key, value) => env.storage.set(key, value) };
  const api = createMockRouteGeneration(storage, 'user:1', () => time, () => 'route-' + (++serial));
  const { DEFAULT_ROUTE_INPUT } = env.load('lib/route-generation/validation.ts');
  return { api, env, input: { ...DEFAULT_ROUTE_INPUT, consent: true }, advance: ms => { time += ms; } };
}

test('P3 route generation validates input, is idempotent and progresses asynchronously', () => {
  const { api, input, advance } = setup();
  assert.throws(() => api.create({ ...input, consent: false }, 'invalid'), e => e.code === 'VALIDATION' && !!e.fields.consent);
  const created = api.create(input, 'create-1'); assert.equal(created.status, 'queued'); assert.equal(api.create(input, 'create-1').requestId, created.requestId);
  assert.equal(api.generation(created.requestId).generation.status, 'queued'); advance(700); assert.equal(api.generation(created.requestId).generation.status, 'running'); advance(2000);
  const completed = api.generation(created.requestId); assert.equal(completed.generation.status, 'succeeded'); assert.ok(completed.draft); assert.equal(completed.draft.version, 1);
});

test('P3 route draft preview recalculates capacity and preserves URL-level draft identity', () => {
  const { api, input, advance } = setup(); const created = api.create(input, 'create-2'); advance(3000); const draft = api.generation(created.requestId).draft;
  const preview = api.preview(draft.id, { version: draft.version, dailyMinutes: 90, weeks: 8, intensity: 'light' });
  assert.equal(preview.version, 2); assert.equal(preview.input.dailyMinutes, 90); assert.equal(preview.input.weeks, 8); assert.ok(preview.capacity.availableHours > 0);
  assert.throws(() => api.preview(draft.id, { version: 1, dailyMinutes: 120 }), e => e.code === 'CONFLICT');
  assert.throws(() => api.preview(draft.id, { version: 2, weeks: 0 }), e => e.code === 'VALIDATION');
});

test('P3 route stage lock and local adjustment keep locked stage immutable', () => {
  const { api, input, advance } = setup(); const created = api.create(input, 'create-3'); advance(3000); let draft = api.generation(created.requestId).draft;
  draft = api.lockStage(draft.id, 'stage-1', true, draft.version); assert.equal(draft.stages[0].locked, true);
  assert.throws(() => api.adjustStage(draft.id, 'stage-1', '增加边界演练', draft.version), e => e.code === 'CONFLICT');
  const before = draft.stages[1].taskCount; draft = api.adjustStage(draft.id, 'stage-2', '增加异常恢复演练', draft.version); assert.equal(draft.stages[0].taskCount, 28); assert.equal(draft.stages[1].taskCount, before + 2); assert.equal(draft.stages[1].adjusted, true);
});

test('P3 route confirmation blocks capacity overflow and is idempotent', () => {
  const { api, input, advance } = setup(); const created = api.create({ ...input, dailyMinutes: 30, weeks: 1, intensity: 'intense' }, 'create-4'); advance(3000); const draft = api.generation(created.requestId).draft;
  assert.equal(draft.confirmable, false); assert.ok(draft.issues.length); assert.throws(() => api.confirm(draft.id, draft.version, 'confirm-1'), e => e.code === 'NOT_CONFIRMABLE');
  const normal = setup(); const created2 = normal.api.create(normal.input, 'create-5'); normal.advance(3000); const good = normal.api.generation(created2.requestId).draft; const result = normal.api.confirm(good.id, good.version, 'confirm-2'); assert.ok(result.routeId); assert.deepEqual(normal.api.confirm(good.id, good.version, 'confirm-2'), result);
});

test('P3 route retry creates a new generation without overwriting the previous record', () => {
  const { api, input, advance } = setup(); const created = api.create(input, 'create-6'); advance(3000); const first = api.generation(created.requestId).draft; const retry = api.retry(created.requestId, 'retry-1'); assert.notEqual(retry.requestId, created.requestId); assert.equal(api.generation(created.requestId).draft.id, first.id); assert.equal(api.retry(created.requestId, 'retry-1').requestId, retry.requestId);
});

test('P3 route Live boundary fails closed before network', async () => {
  let calls = 0; const live = loadSource('live', () => { calls++; throw new Error('Unexpected network'); }).load('lib/route-generation/service.ts');
  await assert.rejects(live.withRouteGeneration(api => api.generation('request')), e => e.code === 'NOT_CONNECTED'); assert.equal(calls, 0);
});
