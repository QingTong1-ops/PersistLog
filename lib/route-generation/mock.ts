import { RouteGenerationError, type GenerationRecord, type RouteDraft, type RouteGenerationInput, type RouteGenerationSnapshot, type RouteIntensity, type RoutePreviewInput } from './types';
import { validateGenerationInput, validatePreviewInput } from './validation';

export const ROUTE_GENERATION_STORAGE_KEY = 'persistlog:mock:route-generation:v1';
interface Storage { getItem(key: string): string | null; setItem(key: string, value: string): void }
interface Database { version: 1; owner: string; generations: GenerationRecord[]; drafts: RouteDraft[]; operations: Record<string, { signature: string; result: string }> }
const copy = <T,>(value: T): T => JSON.parse(JSON.stringify(value));
const nowIso = (clock: () => number) => new Date(clock()).toISOString();

function calculate(input: RouteGenerationInput, intensity = input.intensity, stageAdjustment = false) {
  const effectivePercent = 80;
  const availableHours = Math.round(input.weeks * 7 * input.dailyMinutes * effectivePercent / 100 / 60 * 10) / 10;
  const baseTasksPerWeek = intensity === 'light' ? 6 : intensity === 'intense' ? 8 : 7;
  const taskCount = baseTasksPerWeek * input.weeks + (stageAdjustment ? 2 : 0);
  const plannedHours = Math.round(taskCount * 1.5 * 10) / 10;
  const remainingHours = Math.round((availableHours - plannedHours) * 10) / 10;
  const overByHours = Math.max(0, -remainingHours);
  return { availableHours, plannedHours, remainingHours, effectivePercent, overByHours, taskCount };
}
function makeStages(input: RouteGenerationInput, intensity: RouteIntensity, locked: Record<string, boolean> = {}, adjusted: Record<string, boolean> = {}): RouteDraft['stages'] {
  const per = Math.ceil(input.weeks / 3), counts = intensity === 'light' ? 6 : intensity === 'intense' ? 8 : 7;
  return [
    { id: 'stage-1', title: '基础与验证', weekStart: 1, weekEnd: Math.min(input.weeks, per), taskCount: counts * per, minutes: counts * per * 90, deliverable: '缓存对比表、幂等设计说明与自测记录。', locked: !!locked['stage-1'], adjusted: !!adjusted['stage-1'] },
    { id: 'stage-2', title: '订单项目实践', weekStart: per + 1, weekEnd: Math.min(input.weeks, per * 2), taskCount: counts * per, minutes: counts * per * 90, deliverable: '缓存一致性方案、幂等接口实现与异常恢复说明。', locked: !!locked['stage-2'], adjusted: !!adjusted['stage-2'] },
    { id: 'stage-3', title: '表达与复盘', weekStart: per * 2 + 1, weekEnd: input.weeks, taskCount: counts * Math.max(1, input.weeks - per * 2), minutes: counts * Math.max(1, input.weeks - per * 2) * 90, deliverable: '项目讲解提纲、追问记录与每周复盘。', locked: !!locked['stage-3'], adjusted: !!adjusted['stage-3'] },
  ];
}
function draftFrom(input: RouteGenerationInput, requestId: string, id: string, version: number, clock: () => number, locks: Record<string, boolean> = {}, adjusted: Record<string, boolean> = {}): RouteDraft {
  const cap = calculate(input); const stages = makeStages(input, input.intensity, locks, adjusted);
  const issues = cap.overByHours > 0 ? [`预计工作量超出有效容量 ${cap.overByHours} 小时。可降低强度、延长周期或缩小范围。`] : [];
  return { id, requestId, version, input: copy(input), diagnosis: { strengths: '能完成基础接口，已有 Java、Spring Boot、MySQL 和 Redis 项目基础。', priorities: '优先补足缓存一致性、幂等设计和异常恢复。', expressionFocus: '从只讲功能转向说明设计取舍与验证依据。', evidence: '来自本次填写的项目摘要与当前困境；不是外部测评结论。' }, status: 'draft', stages, capacity: { availableHours: cap.availableHours, plannedHours: cap.plannedHours, remainingHours: cap.remainingHours, effectivePercent: cap.effectivePercent, overByHours: cap.overByHours }, confirmable: issues.length === 0, issues, confirmedRouteId: null, createdAt: nowIso(clock), updatedAt: nowIso(clock) };
}

export function createMockRouteGeneration(storage: Storage, owner: string, clock = () => Date.now(), makeId = () => crypto.randomUUID()) {
  const read = (): Database => {
    let db: Database | null;
    try { const raw = storage.getItem(ROUTE_GENERATION_STORAGE_KEY); db = raw ? JSON.parse(raw) : null; } catch { throw new RouteGenerationError('STORAGE', '无法读取路线生成演示数据，请重置演示后重试。'); }
    if (!db || db.owner !== owner) { db = { version: 1, owner, generations: [], drafts: [], operations: {} }; write(db); }
    if (db.version !== 1 || !Array.isArray(db.generations) || !Array.isArray(db.drafts)) throw new RouteGenerationError('STORAGE', '路线生成演示数据格式不兼容，请重置演示。');
    return db;
  };
  const write = (db: Database) => { try { storage.setItem(ROUTE_GENERATION_STORAGE_KEY, JSON.stringify(db)); } catch { throw new RouteGenerationError('STORAGE', '无法保存路线生成演示数据，请检查会话存储权限；输入仍保留在页面。'); } };
  const generationOf = (db: Database, id: string) => { const item = db.generations.find(value => value.requestId === id); if (!item) throw new RouteGenerationError('NOT_FOUND', '找不到这次路线生成任务。'); return item; };
  const draftOf = (db: Database, id: string) => { const item = db.drafts.find(value => value.id === id); if (!item) throw new RouteGenerationError('NOT_FOUND', '找不到这份路线草案。'); return item; };
  const updateGeneration = (db: Database, item: GenerationRecord) => {
    const elapsed = clock() - Date.parse(item.createdAt);
    if ((item.status === 'queued' || item.status === 'running') && elapsed >= 2500) {
      item.status = 'succeeded'; item.updatedAt = nowIso(clock);
      if (!item.draftId) { const draft = draftFrom(item.input, item.requestId, makeId(), 1, clock); db.drafts.push(draft); item.draftId = draft.id; item.diagnosis = draft.diagnosis; }
      write(db);
    } else if (item.status === 'queued' && elapsed >= 500) { item.status = 'running'; item.updatedAt = nowIso(clock); write(db); }
  };
  const snapshot = (db: Database, generation: GenerationRecord): RouteGenerationSnapshot => { updateGeneration(db, generation); return copy({ generation, draft: generation.draftId ? draftOf(db, generation.draftId) : null, serverNow: nowIso(clock) }); };
  const checkVersion = (draft: RouteDraft, version: number) => { if (draft.version !== version) throw new RouteGenerationError('CONFLICT', '草案版本已变化，当前操作未覆盖最新内容。请重新读取。'); };
  const commitDraft = (db: Database, draft: RouteDraft) => { draft.version += 1; draft.updatedAt = nowIso(clock); draft.confirmable = draft.issues.length === 0; write(db); return copy(draft); };
  return {
    create(input: RouteGenerationInput, key: string): GenerationRecord {
      const errors = validateGenerationInput(input); if (Object.keys(errors).length) throw new RouteGenerationError('VALIDATION', '请先补充背景与授权信息。', errors);
      const db = read(), previous = db.operations[key]; if (previous) return copy(generationOf(db, previous.result));
      const requestId = makeId(); const generation: GenerationRecord = { requestId, status: 'queued', input: copy(input), diagnosis: null, draftId: null, error: null, createdAt: nowIso(clock), updatedAt: nowIso(clock) }; db.generations.push(generation); db.operations[key] = { signature: JSON.stringify(input), result: requestId }; write(db); return copy(generation);
    },
    generation(requestId: string): RouteGenerationSnapshot { const db = read(); return snapshot(db, generationOf(db, requestId)); },
    retry(requestId: string, key: string): GenerationRecord { const db = read(), old = generationOf(db, requestId); if (old.status === 'queued' || old.status === 'running') throw new RouteGenerationError('CONFLICT', '生成任务仍在进行中，请稍后刷新。'); const previous = db.operations[key]; if (previous) return copy(generationOf(db, previous.result)); const next: GenerationRecord = { ...copy(old), requestId: makeId(), status: 'queued', draftId: null, diagnosis: null, error: null, createdAt: nowIso(clock), updatedAt: nowIso(clock) }; db.generations.push(next); db.operations[key] = { signature: JSON.stringify(old.input), result: next.requestId }; write(db); return copy(next); },
    draft(draftId: string): RouteDraft { return copy(draftOf(read(), draftId)); },
    preview(draftId: string, input: RoutePreviewInput): RouteDraft {
      const db = read(), draft = draftOf(db, draftId); const errors = validatePreviewInput(input); if (Object.keys(errors).length) throw new RouteGenerationError('VALIDATION', '调整参数不合法。', errors); checkVersion(draft, input.version);
      const nextInput = { ...draft.input, dailyMinutes: input.dailyMinutes ?? draft.input.dailyMinutes, weeks: input.weeks ?? draft.input.weeks, targetDate: input.targetDate ?? draft.input.targetDate, intensity: input.intensity ?? draft.input.intensity, focusAreas: input.focusAreas ?? draft.input.focusAreas };
      const locks = Object.fromEntries(draft.stages.filter(stage => stage.locked).map(stage => [stage.id, true])); const adjusted = Object.fromEntries(draft.stages.filter(stage => stage.adjusted).map(stage => [stage.id, true])); const next = draftFrom(nextInput, draft.requestId, draft.id, draft.version, clock, locks, adjusted); Object.assign(draft, next); return commitDraft(db, draft);
    },
    lockStage(draftId: string, stageId: string, locked: boolean, version: number): RouteDraft { const db = read(), draft = draftOf(db, draftId); checkVersion(draft, version); const stage = draft.stages.find(value => value.id === stageId); if (!stage) throw new RouteGenerationError('NOT_FOUND', '找不到要锁定的阶段。'); stage.locked = locked; return commitDraft(db, draft); },
    adjustStage(draftId: string, stageId: string, instruction: string, version: number): RouteDraft { const db = read(), draft = draftOf(db, draftId); checkVersion(draft, version); const stage = draft.stages.find(value => value.id === stageId); if (!stage) throw new RouteGenerationError('NOT_FOUND', '找不到要调整的阶段。'); if (stage.locked) throw new RouteGenerationError('CONFLICT', '已锁定阶段不能局部调整。'); if (!instruction.trim()) throw new RouteGenerationError('VALIDATION', '请填写局部调整说明。', { instruction: '请填写局部调整说明。' }); stage.adjusted = true; stage.deliverable += ' 已补充一次异常恢复演练（演示）。'; stage.taskCount += 2; stage.minutes += 180; draft.capacity.plannedHours = Math.round((draft.capacity.plannedHours + 3) * 10) / 10; draft.capacity.remainingHours = Math.round((draft.capacity.availableHours - draft.capacity.plannedHours) * 10) / 10; draft.capacity.overByHours = Math.max(0, -draft.capacity.remainingHours); draft.issues = draft.capacity.overByHours > 0 ? [`预计工作量超出有效容量 ${draft.capacity.overByHours} 小时。`] : []; return commitDraft(db, draft); },
    validate(draftId: string, version: number): RouteDraft { const db = read(), draft = draftOf(db, draftId); checkVersion(draft, version); return copy(draft); },
    confirm(draftId: string, version: number, key: string) { const db = read(), draft = draftOf(db, draftId); const previous = db.operations[key]; if (previous) return { draftId, routeId: previous.result, sourceVersion: version }; checkVersion(draft, version); if (!draft.confirmable) throw new RouteGenerationError('NOT_CONFIRMABLE', '当前草案存在容量问题，不能确认。'); if (draft.confirmedRouteId) return { draftId, routeId: draft.confirmedRouteId, sourceVersion: draft.version }; const routeId = 'draft-route-' + makeId(); draft.confirmedRouteId = routeId; draft.status = 'confirmed'; draft.confirmable = false; draft.updatedAt = nowIso(clock); db.operations[key] = { signature: JSON.stringify({ draftId, version }), result: routeId }; write(db); return { draftId, routeId, sourceVersion: version }; },
  };
}
