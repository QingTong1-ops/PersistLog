import { apiFetch, jsonBody } from '@/lib/api/client';
import type { ReviewRepository } from './repository';
import { type MistakeRecord, type ReviewSessionItem, type ReviewSettings, type ReviewSettingsInput, type ReviewSnapshot } from './types';

type SettingsDto = { intervals: number[]; daily_limit: number; capacity_percent: number; due_priority: 'due_first' | 'alternate'; version: number; updated_at: string };
type KnowledgePointDto = { id: string; name: string };
type OverviewDto = { date: string; due_total: number; selectable: number; completed: number; remaining: number; quota: { due_total: number; selectable: number; deferred: number; daily_limit: number; capacity_percent: number; available_minutes: number; capacity_minutes: number; per_question_minutes: number }; settings_version: number; intervals: number[]; active_session_id: string | null; knowledge_points: KnowledgePointDto[]; question_types: string[] };
type MistakeDto = { id: string; source_type: string; source_id: string; question_text: string; question_type: string; knowledge_points: KnowledgePointDto[]; stage: number; state: string; next_due_date: string | null; review_count: number; correct_count: number; original_answer_summary: string; reference_points: string[]; created_at?: string };
type MistakeDetailDto = MistakeDto & { original_answer: string; feedback: Record<string, unknown>; history: Array<{ id: string; result: string; old_stage: number; new_stage: number; old_due_date: string | null; new_due_date: string | null; settings_version: number; timezone: string; scheduled_reason: string; answer_text: string | null; created_at: string }>; updated_at: string; created_at: string };
type ItemDto = { id: string; order_no: number; status: string; mistake: MistakeDto; selected_due_date: string | null; quota_reason: string | null; revealed: boolean; original_answer: string | null; reference_points: string[]; feedback: Record<string, unknown>; answer_text: string | null; answer_version: number; draft_saved_at: string | null; attempt: { id: string; result: string; old_stage: number; new_stage: number; old_due_date: string | null; new_due_date: string | null; scheduled_reason: string; created_at: string } | null; can_submit: boolean };
type SessionDto = { id: string; session_date: string; status: string; filter: Record<string, unknown>; settings_version: number; selected_count: number; completed_count: number; quota: OverviewDto['quota']; current_item_id: string | null; items: ItemDto[]; created_at: string; updated_at: string };

const SOURCE_TYPE_LABELS: Record<string, string> = { quiz_answer: '每日提问', quiz_followup: '每日提问追问', code_review: '代码评审', engineering_task: '工程任务', self_assessment: '自评', external_assessment: '外部测评' };
const QUESTION_TYPE_LABELS: Record<string, string> = {
  basic: '基础', principle: '原理', project: '项目', scenario: '场景', clarification: '澄清',
  concept: '概念不清', boundary: '边界遗漏', expression: '表达结构缺失',
};
const today = () => new Date().toLocaleDateString('en-CA', { timeZone: 'Asia/Shanghai' });
const mapSettings = (value: SettingsDto): ReviewSettings => ({ intervals: value.intervals, dailyLimit: value.daily_limit, capacityPercent: value.capacity_percent, priority: value.due_priority === 'due_first' ? 'due-first' : 'alternate', version: value.version, updatedAt: value.updated_at });
const ratingOf = (value: string | undefined | null) => value === 'certain' ? 'correct' : value === 'unsure' ? 'unsure' : value === 'wrong' ? 'wrong' : null;
const mapMistake = (value: MistakeDto, currentDate = today()): MistakeRecord => {
  const point = value.knowledge_points[0];
  const status = value.state === 'mastered' ? 'mastered' : value.next_due_date && value.next_due_date <= currentDate ? 'due' : 'scheduled';
  return {
    id: value.id, title: value.question_text,
    knowledge: point?.id ?? 'all', knowledgeLabel: point?.name ?? '未分类',
    errorType: value.question_type, errorTypeLabel: QUESTION_TYPE_LABELS[value.question_type] ?? value.question_type,
    source: { kind: value.source_type === 'quiz_answer' || value.source_type === 'quiz_followup' ? 'quiz' : value.source_type === 'code_review' ? 'practice' : 'project', label: SOURCE_TYPE_LABELS[value.source_type] ?? value.source_type, resourceId: value.source_id, recordedAt: value.created_at ?? value.next_due_date ?? '' },
    stage: value.stage, dueDate: value.next_due_date ?? '', originalAnswer: value.original_answer_summary,
    reference: value.reference_points, estimatedMinutes: 5, status,
  };
};
const mapItem = (value: ItemDto, currentDate: string): { record: MistakeRecord; item: ReviewSessionItem } => ({
  record: mapMistake(value.mistake, currentDate),
  item: { itemId: value.id, mistakeId: value.mistake.id, recallDraft: { text: value.answer_text ?? '', version: value.answer_version, savedAt: value.draft_saved_at }, recalledAnswer: value.revealed ? value.answer_text : null, revealed: value.revealed, rating: ratingOf(value.attempt?.result), historyId: value.attempt?.id ?? null },
});
const mapSession = (value: SessionDto): ReviewSnapshot => {
  const mapped = value.items.map(item => mapItem(item, value.session_date));
  const currentItem = mapped.find(item => item.item.itemId === value.current_item_id) ?? mapped[value.completed_count];
  return {
    session: { id: value.id, businessDate: value.session_date, timezone: 'Asia/Shanghai', itemIds: mapped.map(item => item.record.id), currentIndex: Math.max(0, value.completed_count), items: mapped.map(item => item.item), createdAt: value.created_at, completedAt: value.status === 'completed' ? value.updated_at : null, settingsVersion: value.settings_version, skippedReason: null },
    current: currentItem?.record ?? null, serverNow: value.updated_at, currentBusinessDate: value.session_date, completedCount: value.completed_count, totalCount: value.selected_count,
  };
};

export const REVIEW_LIVE_AVAILABLE = true;
export function getLiveReview(): ReviewRepository {
  const settingsInput = (input: ReviewSettingsInput, version: number) => ({ intervals: input.intervals, daily_limit: input.dailyLimit, capacity_percent: input.capacityPercent, due_priority: input.priority === 'due-first' ? 'due_first' : 'alternate', version });
  const refresh = async (sessionId: string) => mapSession(await apiFetch<SessionDto>(`/reviews/sessions/${encodeURIComponent(sessionId)}`));
  return {
    async overview(filter) {
      const query = new URLSearchParams({ limit: '20', offset: String(Math.max(0, (filter.page - 1) * 20)), due: 'due' });
      if (filter.knowledge !== 'all') query.set('knowledge_point_id', filter.knowledge);
      if (filter.errorType !== 'all') query.set('question_type', filter.errorType);
      const [overview, mistakes] = await Promise.all([
        apiFetch<OverviewDto>('/reviews/overview'),
        apiFetch<{ items: MistakeDto[]; total: number }>(`/mistakes?${query}`),
      ]);
      return {
        items: mistakes.items.map(item => mapMistake(item, overview.date)),
        totalDue: overview.due_total, filteredDue: mistakes.total, completedToday: overview.completed, remainingDue: overview.remaining,
        dailyLimit: overview.quota.daily_limit, capacityMinutes: overview.quota.capacity_minutes,
        capacityLimitMinutes: Math.floor(overview.quota.capacity_minutes * overview.quota.capacity_percent / 100),
        usedMinutes: Math.max(0, overview.quota.capacity_minutes - overview.quota.available_minutes),
        page: filter.page, pageSize: 20, totalPages: Math.max(1, Math.ceil(mistakes.total / 20)),
        knowledgeOptions: overview.knowledge_points ?? [], questionTypes: overview.question_types ?? [],
      };
    },
    async detail(id) { const value = await apiFetch<MistakeDetailDto>(`/mistakes/${encodeURIComponent(id)}`); return { mistake: mapMistake(value), reviewHistory: value.history.map(item => ({ id: item.id, mistakeId: id, rating: ratingOf(item.result) ?? 'wrong', fromStage: item.old_stage, toStage: item.new_stage, nextDueDate: item.new_due_date, reason: item.scheduled_reason, createdAt: item.created_at, sessionId: '', recallAnswer: item.answer_text ?? '' })) }; },
    async settings() { return mapSettings(await apiFetch<SettingsDto>('/reviews/settings')); },
    async previewSettings(input) { const value = await apiFetch<{ projected_selectable: number; projected_capacity_minutes: number; affected_mistakes: number; clamped_mistakes: number; timeline: unknown[] }>('/reviews/settings/preview', { method: 'POST', body: jsonBody({ ...settingsInput(input, 1), preview_date: undefined }) }); return { settings: input, dueCount: value.projected_selectable, estimatedMinutes: value.projected_selectable * 5, capacityLimitMinutes: value.projected_capacity_minutes, affectedCount: value.affected_mistakes, warning: value.clamped_mistakes ? `${value.clamped_mistakes} 道题会因配额或容量顺延。` : null }; },
    async saveSettings(input, version) { return mapSettings(await apiFetch<SettingsDto>('/reviews/settings', { method: 'PUT', body: jsonBody(settingsInput(input, version)) })); },
    async resetSettings(version) { return mapSettings(await apiFetch<SettingsDto>('/reviews/settings/reset', { method: 'POST', body: jsonBody({ version }) })); },
    async startSession(filter, key) { const value = await apiFetch<SessionDto>('/reviews/sessions', { method: 'POST', headers: { 'Idempotency-Key': key }, body: jsonBody({ knowledge_point_id: filter.knowledge === 'all' ? null : filter.knowledge, question_type: filter.errorType === 'all' ? null : filter.errorType, due_only: true }) }); return mapSession(value); },
    async session(id) { return refresh(id); },
    async saveRecall(sessionId, itemId, text, version) { await apiFetch<ItemDto>(`/reviews/sessions/${encodeURIComponent(sessionId)}/items/${encodeURIComponent(itemId)}/draft`, { method: 'PUT', body: jsonBody({ answer_text: text, version }) }); return refresh(sessionId); },
    async reveal(sessionId, itemId) { await apiFetch<ItemDto>(`/reviews/sessions/${encodeURIComponent(sessionId)}/items/${encodeURIComponent(itemId)}/reveal`, { method: 'POST' }); return refresh(sessionId); },
    async rate(sessionId, itemId, rating, version, key) { await apiFetch(`/reviews/sessions/${encodeURIComponent(sessionId)}/items/${encodeURIComponent(itemId)}/result`, { method: 'POST', headers: { 'Idempotency-Key': key }, body: jsonBody({ result: rating === 'correct' ? 'certain' : rating, version }) }); return refresh(sessionId); },
    async leave(sessionId, reason) { return mapSession(await apiFetch<SessionDto>(`/reviews/sessions/${encodeURIComponent(sessionId)}/end`, { method: 'POST', body: jsonBody({ reason }) })); },
  };
}
