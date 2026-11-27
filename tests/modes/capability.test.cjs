/* eslint-disable @typescript-eslint/no-require-imports -- Uses the existing in-memory TS harness. */
const { test } = require('node:test');
const assert = require('node:assert/strict');
const { loadSource } = require('./loader.cjs');

function setup() { const env = loadSource('mock'); const { createMockCapability } = env.load('lib/capability/mock.ts'); const storage = { getItem: () => null, setItem() {} }; const api = createMockCapability(storage, 'user:1', () => Date.parse('2026-11-27T02:00:00Z')); return { api, env }; }
test('P3 capability board separates assessed and unassessed without drawing zero scores', async () => {
  const { api } = setup(); const all = await api.board('all'); assert.equal(all.assessedCount, 5); assert.equal(all.totalCount, 11); assert.equal(all.readiness, 70); assert.equal(all.coverage, .6); assert.equal(all.capabilities.filter(item => item.score === null).length, 6);
  assert.equal((await api.board('assessed')).capabilities.length, 5); assert.equal((await api.board('unassessed')).capabilities.length, 6);
});
test('P3 capability evidence exposes source weight and decay, not frontend recalculation', async () => {
  const { api } = setup(); const evidence = await api.evidence('algorithm'); assert.equal(evidence.length, 3); assert.equal(evidence[0].baseWeight, 1); assert.ok(evidence[1].decayFactor < 1); assert.ok(evidence.every(item => item.valid));
  const source = await api.source(evidence[0].id); assert.equal(source.available, true); assert.equal(source.sourceId, evidence[0].sourceId); assert.equal(source.content.note.includes('演示'), true);
  await assert.rejects(api.evidence('unknown'), e => e.code === 'NOT_FOUND'); await assert.rejects(api.source('unknown-evidence-1'), e => e.code === 'NOT_FOUND');
});
test('P3 capability Live boundary fails closed before network', async () => { let calls = 0; const live = loadSource('live', () => { calls++; throw new Error('Unexpected network'); }).load('lib/capability/service.ts'); await assert.rejects(live.withCapability(api => api.board('all')), e => e.code === 'NOT_CONNECTED'); assert.equal(calls, 0); });
