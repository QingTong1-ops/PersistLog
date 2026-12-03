import { apiFetch, jsonBody } from '@/lib/api/client';
import { QuizError, type FeedbackStatus, type QuizAnswer, type QuizFollowup, type QuizQuestion, type QuizSession, type QuizSnapshot, type QuizSubmit, type QuizWrite } from './types';
import type { QuizRepository } from './repository';

type FeedbackDto = { score: number; summary: string; dimensions: Record<string, { score?: number; reason?: string; gaps?: string[] }>; strengths: string[]; gaps: string[]; reference_points: string[]; followups: Array<string | { id?: string; question_text?: string }> };
type FollowupDto = { id: string; question_text: string; answer_text: string | null; status: string; feedback_status: string; error_code?: string | null; score: number | null; feedback: FeedbackDto | null; updated_at: string };
type AnswerDto = { id: string; question_id: string; version: number; status: string; answer_text: string; submitted_at: string | null; feedback_status: string; error_code?: string | null; score: number | null; feedback: FeedbackDto | null; followups: FollowupDto[]; mistake_id: string | null; created_at: string; updated_at: string };
type SessionDto = { id: string; session_date: string; status: string; question_count: number; timezone: string; time_limit_seconds: number; elapsed_seconds: number; remaining_seconds: number; started_at: string | null; completed_at: string | null; paused_at: string | null; is_paused: boolean; progress: { answered: number; total: number; current_question_id: string | null; completed: boolean }; questions: Array<{ id: string; order_no: number; question_type: string; question_text: string; hint: string | null; source_type: string; source_id: string | null; capability_code: string | null; answer: AnswerDto | null }>; created_at: string; updated_at: string; error_code: string | null; error_detail: string | null };

const DIMENSION_LABELS: Record<string, string> = { accuracy: '准确性', completeness: '完整性', depth: '深度', structure: '结构表达', relevance: '相关性' };
const statusOf = (value: string | null | undefined): FeedbackStatus | null => {
  if (!value) return null;
  return value === 'queued' || value === 'running' || value === 'succeeded' || value === 'failed' ? value : null;
};
const mapFeedback = (value: FeedbackDto | null) => value ? {
  answerId: '', answerVersion: 1, summary: value.summary,
  dimensions: Object.entries(value.dimensions).map(([key, item]) => ({ label: DIMENSION_LABELS[key] ?? key, detail: item.reason ?? '', score: item.score ?? null })),
  reference: value.reference_points,
  followup: typeof value.followups[0] === 'string' ? value.followups[0] : value.followups[0]?.question_text ?? '',
  mistakeId: null, status: 'succeeded' as FeedbackStatus, error: null,
} : null;
const QUESTION_TYPE_LABELS: Record<string, string> = { basic: '基础', principle: '原理', code: '代码', system_design: '设计', project: '项目', scenario: '场景', clarification: '澄清' };
const SOURCE_TYPE_LABELS: Record<string, string> = { job_target: '目标岗位', profile: '个人档案', today_task: '今日任务', mistake: '历史错题', resume_project: '简历项目', capability: '能力项', task: '今日任务' };
const CAPABILITY_LABELS: Record<string, string> = {
  algorithms: '算法', data_structures: '数据结构', computer_networks: '计算机网络', operating_systems: '操作系统',
  databases: '数据库', language_fundamentals: '语言基础', system_design: '设计', engineering: '工程化',
  project_expression: '项目表达', resume_expression: '简历表达', interview_communication: '面试沟通',
};
const mapQuestion = (value: SessionDto['questions'][number]): QuizQuestion => {
  const sourceLabel = SOURCE_TYPE_LABELS[value.source_type] ?? value.source_type;
  return {
    id: value.id,
    category: QUESTION_TYPE_LABELS[value.question_type] ?? value.question_type,
    title: value.question_text,
    hint: value.hint ?? '',
    source: { kind: value.source_type === 'mistake' ? 'mistake' : value.source_type === 'project' || value.source_type === 'resume_project' ? 'project' : 'task', resourceId: value.source_id ?? '', label: sourceLabel },
    ability: value.capability_code ? (CAPABILITY_LABELS[value.capability_code] ?? value.capability_code) : sourceLabel,
  };
};
const mapFollowup = (value: FollowupDto): QuizFollowup => ({
  id: value.id,
  question: value.question_text,
  draft: { text: value.answer_text ?? '', version: 0, savedAt: value.answer_text ? value.updated_at : null },
  submitted: value.answer_text ? { text: value.answer_text, submittedAt: value.updated_at, feedback: value.feedback?.summary ?? '', score: value.score ?? null } : null,
  feedbackStatus: statusOf(value.feedback_status),
  feedbackError: value.error_code ?? null,
});
const mapAnswer = (value: AnswerDto): QuizAnswer => {
  const feedback = mapFeedback(value.feedback) ?? { answerId: value.id, answerVersion: value.version, summary: '反馈尚未完成。', dimensions: [], reference: [], followup: '', mistakeId: value.mistake_id, status: statusOf(value.feedback_status), error: value.error_code ?? null };
  const followups = value.followups.map(mapFollowup);
  return {
    id: value.id, questionId: value.question_id, version: value.version, text: value.answer_text,
    submittedAt: value.submitted_at ?? value.updated_at,
    consent: { scope: 'quiz_feedback_demo', version: '1', grantedAt: value.created_at },
    feedback: { ...feedback, answerId: value.id, answerVersion: value.version, status: statusOf(value.feedback_status), error: value.error_code ?? null, mistakeId: value.mistake_id },
    feedbackStatus: statusOf(value.feedback_status), feedbackError: value.error_code ?? null,
    followups,
    followup: followups[0] ?? { id: '', question: '', draft: { text: '', version: 0, savedAt: null }, submitted: null, feedbackStatus: null, feedbackError: null },
  };
};
const mapSession = (value: SessionDto): QuizSnapshot => {
  const questions = value.questions.map(mapQuestion);
  const answers = value.questions.flatMap(item => item.answer ? [mapAnswer(item.answer)] : []);
  const drafts = Object.fromEntries(value.questions.map(item => [item.id, { text: item.answer?.status === 'draft' ? item.answer.answer_text : '', version: item.answer?.version ?? 0, savedAt: item.answer?.status === 'draft' ? item.answer.updated_at : null }]));
  const session: QuizSession = { id: value.id, businessDate: value.session_date, timezone: value.timezone, createdAt: value.created_at, status: value.status, questions, drafts, answers, timer: { version: 0, durationSeconds: value.time_limit_seconds, elapsedSeconds: value.elapsed_seconds, runningSince: value.is_paused ? null : value.started_at, enabled: Boolean(value.started_at) } };
  return { session, serverNow: value.updated_at, currentBusinessDate: value.session_date, answeredCount: value.progress.answered, complete: value.progress.completed };
};

export const QUIZ_LIVE_AVAILABLE = true;
export function getLiveQuiz(): QuizRepository {
  const consent = () => apiFetch<unknown>('/consents').then(items => { const list = Array.isArray(items) ? items : []; if (!list.some(item => typeof item === 'object' && item !== null && (item as { scope?: string; granted_at?: string; revoked_at?: string | null }).scope === 'ai_quiz_feedback' && (item as { granted_at?: string }).granted_at && !(item as { revoked_at?: string | null }).revoked_at)) throw new QuizError('VALIDATION', '每日提问需要先在 AI 授权中开启回答反馈。'); });
  const refresh = async (sessionId: string) => mapSession(await apiFetch<SessionDto>(`/quizzes/sessions/${encodeURIComponent(sessionId)}`));
  return {
    async today() { await consent(); const value = await apiFetch<SessionDto>('/quizzes/today'); return mapSession(value); },
    async detail(id) { return mapSession(await apiFetch<SessionDto>(`/quizzes/sessions/${encodeURIComponent(id)}`)); },
    async saveDraft(input: QuizWrite) { await apiFetch<AnswerDto>(`/quizzes/sessions/${encodeURIComponent(input.sessionId)}/questions/${encodeURIComponent(input.questionId)}/draft`, { method: 'PUT', body: jsonBody({ answer_text: input.text, version: input.version || undefined }) }); return refresh(input.sessionId); },
    async submit(input: QuizSubmit) { await consent(); await apiFetch<AnswerDto>(`/quizzes/sessions/${encodeURIComponent(input.sessionId)}/questions/${encodeURIComponent(input.questionId)}/submit`, { method: 'POST', headers: { 'Idempotency-Key': input.key }, body: jsonBody({ answer_text: input.text, version: input.version || undefined }) }); return refresh(input.sessionId); },
    async saveFollowup() { throw new QuizError('NOT_CONNECTED', '后端仅提供追问提交接口，暂不支持独立保存追问草稿。'); },
    async submitFollowup(input: QuizSubmit) { await consent(); const session = await apiFetch<SessionDto>(`/quizzes/sessions/${encodeURIComponent(input.sessionId)}`); const answer = session.questions.flatMap(item => item.answer ? [item.answer] : []).find(item => item.question_id === input.questionId); const followup = input.followupId ? answer?.followups.find(item => item.id === input.followupId) : answer?.followups[0]; if (!followup) throw new QuizError('NOT_FOUND', '找不到当前回答的追问。'); await apiFetch(`/quizzes/followups/${encodeURIComponent(followup.id)}/answer`, { method: 'POST', headers: { 'Idempotency-Key': input.key }, body: jsonBody({ answer_text: input.text, version: input.version || undefined }) }); return refresh(input.sessionId); },
    async retryFeedback(sessionId: string, answerId: string) { await apiFetch(`/quizzes/answers/${encodeURIComponent(answerId)}/feedback/retry`, { method: 'POST' }); return refresh(sessionId); },
    async retryFollowup(sessionId: string, followupId: string) { await apiFetch(`/quizzes/followups/${encodeURIComponent(followupId)}/feedback/retry`, { method: 'POST' }); return refresh(sessionId); },
    async timer(sessionId, action) { const backendAction = action === 'pause' ? 'pause' : 'resume'; return mapSession(await apiFetch<SessionDto>(`/quizzes/sessions/${encodeURIComponent(sessionId)}/timer`, { method: 'POST', body: jsonBody({ action: backendAction }) })); },
  };
}
