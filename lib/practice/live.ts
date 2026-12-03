import { apiFetch, ApiError } from '@/lib/api/client';
import { EMPTY_INPUT, PracticeError, type AIRun, type AIRunAttempt, type CodeStatistics, type Draft, type Followup, type HistoryFilter, type Improvement, type ReviewAttempt, type ReviewResult, type ReviewStatus, type Submission, type SubmissionInput } from './types';
import type { PracticeRepository } from './repository';

type Page<T> = { items: T[]; total: number; limit: number; offset: number };
type SelfTestDto = { provided: boolean; passed: number; total: number; failures?: string[] };
type DraftSummaryDto = { id: string; problem_title: string; language: string; version: number; status: string; source_submission_id: string | null; task_context: unknown; updated_at: string };
type DraftDto = DraftSummaryDto & { problem_source: string | null; difficulty: string; tags: string[] | null; file_name: string | null; code_text: string; line_count: number; code_hash: string; self_test: SelfTestDto | null; time_complexity: string; space_complexity: string; approach: string | null; is_independent: boolean; capability_codes: string[] | null; task_id: string | null; task_occurrence_id: string | null; last_submission_id: string | null; created_at: string };
type SubmissionSummaryDto = { id: string; problem_title: string; problem_source: string | null; language: string; difficulty: string; task_id: string | null; code_hash: string; line_count: number; self_test: SelfTestDto | null; source_submission_id: string | null; review_status: string; evaluation_count: number; latest_evaluation_id: string | null; latest_job_id: string | null; current_evaluation_id: string | null; latest_score: number | null; created_at: string };
type SubmissionDto = SubmissionSummaryDto & { draft_id: string | null; task_occurrence_id: string | null; tags: string[] | null; file_name: string | null; code_text: string; time_complexity: string; space_complexity: string; approach: string | null; is_independent: boolean; capability_codes: string[] | null; consent_version: string | null; consent_scope: string | null; task_context: unknown };
type EvaluationSummaryDto = { id: string; submission_id: string; sequence_no: number; status: string; is_current: boolean; score: number | null; level: string | null; confidence: number | null; static_risk: string | null; error_code: string | null; created_at: string; finished_at: string | null };
type EvidenceDto = { file: string; start_line: number; end_line: number; quote: string; issue: string; severity?: string; suggestion?: string };
type ImprovementDto = { id: string; title: string; action: string; how: string | null; verify: string | null; status: string; version: number; evaluation_id: string; submission_id: string };
type FollowupDto = { id: string; question: string; context?: string | null; answer: string | null; version: number };
type EvaluationDto = EvaluationSummaryDto & { job_id: string | null; summary: string | null; dimensions: Record<string, { score: number | null; reason: string }>; evidence: EvidenceDto[]; strengths: string[]; improvements: ImprovementDto[]; followups: FollowupDto[]; not_evaluated: string[]; error_detail: string | null; started_at: string | null; process_steps?: Array<{ order: number; name: string; status: string; detail: string | null }>; model?: string | null; prompt_version?: string | null; rubric_version?: string | null; ai_run?: AIRunDto | null };
type AIRunDto = { id: string; run_type: string; provider: string | null; model: string | null; prompt_version: string | null; schema_version: string | null; status: string; latency_ms: number | null; token_usage: Record<string, number> | null; quality_score: number | null; quality: { decision?: string; overall?: number; grounding?: number; completeness?: number; consistency?: number; safety?: number } | null; validation: { attempts?: AIRunAttempt[]; issues?: unknown[]; schema_valid?: boolean } | null; error_code: string | null; error_detail: string | null };
type JobDto = { id: string; status: string; stage: string | null; progress: number | null; steps: Array<{ order: number; name: string; status: string; detail?: string | null }>; updated_at: string; error: { code?: string; message?: string } | null };
type OverviewDto = { next_task: { task_id: string; title: string; task_type: string; route_title: string | null; stage_name: string | null; estimated_minutes: number; deliverable: string; capability_codes: string[] } | null; stats: { submission_count: number; scored_submission_count: number; average_score: number | null; highest_score: number | null; improvement_completed: number; improvement_total: number } };
type TrendDto = { range: { days: number; start_date: string; end_date: string; timezone: string }; submission_count: number; scored_submission_count: number; average_score: number | null; highest_score: number | null; improvement_completed: number; improvement_total: number; points: Array<{ date: string; submission_count: number; average_score: number | null; self_test_pass_rate: number | null }>; recent_submissions: SubmissionSummaryDto[] };

const LANGUAGE_TO_API: Record<string, string> = { 'Python 3.11': 'python', 'Java 17': 'java', JavaScript: 'javascript', TypeScript: 'typescript' };
const LANGUAGE_FROM_API: Record<string, SubmissionInput['language']> = { python: 'Python 3.11', java: 'Java 17', javascript: 'JavaScript', typescript: 'TypeScript' };
const DIFFICULTY_TO_API: Record<string, string> = { 未标记: 'unrated', 简单: 'easy', 中等: 'medium', 困难: 'hard' };
const DIFFICULTY_FROM_API: Record<string, string> = { unrated: '未标记', easy: '简单', medium: '中等', hard: '困难' };
const STATUS_FROM_API: Record<string, ReviewStatus> = { not_started: 'pending', queued: 'pending', running: 'reviewing', succeeded: 'succeeded', not_evaluated: 'insufficient', failed: 'failed', needs_review: 'needs_review' };
const FILTER_TO_API: Record<HistoryFilter, string | undefined> = { all: undefined, pending: 'pending', succeeded: 'reviewed', insufficient: 'not_evaluated', failed: 'failed' };
const STAGE_LABEL: Record<string, string> = { queued: '排队中', preparing: '准备代码快照', reviewing: '静态评审', validating: '校验证据', saving: '保存结果', completed: '已完成', failed: '失败' };
const RISK_LABEL: Record<string, string> = { low: '低', medium: '中', high: '高' };
const DIMENSION_ORDER: Array<[string, string]> = [['correctness_risk', '正确性风险'], ['complexity', '复杂度'], ['quality', '代码质量'], ['testing', '测试与验证'], ['communication', '表达与复盘']];
const FIELD_MAP: Record<string, string> = { problem_title: 'title', problem_source: 'source', code_text: 'code', file_name: 'fileName', time_complexity: 'timeComplexity', space_complexity: 'spaceComplexity', approach: 'notes', is_independent: 'independent', self_test: 'testStatus', problem_difficulty: 'difficulty' };

function fieldsFrom(details: unknown): Record<string, string> {
  if (Array.isArray(details)) {
    const fields: Record<string, string> = {};
    for (const item of details) {
      if (!item || typeof item !== 'object') continue;
      const loc = (item as { loc?: unknown }).loc;
      const key = Array.isArray(loc) ? String(loc[loc.length - 1]) : '';
      const field = FIELD_MAP[key] ?? key;
      if (field) fields[field] = (item as { msg?: string }).msg ?? '字段不合法';
    }
    return fields;
  }
  if (details && typeof details === 'object' && 'fields' in details) return (details as { fields: Record<string, string> }).fields;
  return {};
}

async function guard<T>(action: () => Promise<T>): Promise<T> {
  try { return await action(); }
  catch (cause) {
    if (cause instanceof PracticeError) throw cause;
    if (cause instanceof ApiError) {
      const code = cause.code === 'AI_CONSENT_REQUIRED' ? 'CONSENT' : cause.code;
      throw new PracticeError(code, cause.message, fieldsFrom(cause.details));
    }
    throw cause;
  }
}

const text = (value: string | null | undefined) => value ?? '';
const mapInput = (dto: DraftDto | SubmissionDto): SubmissionInput => ({
  ...EMPTY_INPUT,
  title: dto.problem_title,
  language: LANGUAGE_FROM_API[dto.language] ?? 'Python 3.11',
  difficulty: DIFFICULTY_FROM_API[dto.difficulty] ?? '未标记',
  source: text(dto.problem_source) || '自由练习',
  taskId: dto.task_id ?? undefined,
  tags: (dto.tags ?? []).join(', '),
  fileName: dto.file_name ?? '',
  code: dto.code_text,
  timeComplexity: dto.time_complexity,
  spaceComplexity: dto.space_complexity,
  notes: text(dto.approach),
  testStatus: dto.self_test?.provided ? 'provided' : 'untested',
  passed: dto.self_test?.provided ? String(dto.self_test.passed) : '',
  total: dto.self_test?.provided ? String(dto.self_test.total) : '',
  failedTest: dto.self_test?.failures?.[0] ?? '',
  independent: dto.is_independent,
  consent: false,
});
const mapDraft = (dto: DraftDto): Draft => ({ id: dto.id, version: dto.version, savedAt: dto.updated_at, input: mapInput(dto) });
const codeInput = (input: SubmissionInput, parentId?: string) => ({
  problem_title: input.title,
  problem_source: input.source || null,
  difficulty: DIFFICULTY_TO_API[input.difficulty] ?? 'unrated',
  tags: input.tags.split(/[,，]/).map(item => item.trim()).filter(Boolean).slice(0, 10),
  language: LANGUAGE_TO_API[input.language] ?? 'python',
  file_name: input.fileName || null,
  code_text: input.code,
  self_test: input.testStatus === 'provided' && input.passed.trim() !== '' && input.total.trim() !== '' ? { provided: true, passed: Number(input.passed) || 0, total: Number(input.total) || 0, failures: input.failedTest ? [input.failedTest] : [] } : null,
  time_complexity: input.timeComplexity,
  space_complexity: input.spaceComplexity,
  approach: input.notes || null,
  is_independent: input.independent,
  task_id: input.taskId ?? null,
  source_submission_id: parentId ?? input.originSubmissionId ?? null,
});
const summaryToSubmission = (dto: SubmissionSummaryDto): Submission => {
  const status = STATUS_FROM_API[dto.review_status] ?? 'pending';
  const count = Math.max(1, dto.evaluation_count || 1);
  const attempts: ReviewAttempt[] = Array.from({ length: count }, (_, index) => ({
    id: index === count - 1 && dto.latest_evaluation_id ? dto.latest_evaluation_id : `${dto.id}-attempt-${index + 1}`,
    number: index + 1,
    version: 1,
    status: index === count - 1 ? status : 'succeeded',
    createdAt: dto.created_at,
    finishedAt: null,
    error: null,
    result: index === count - 1 && dto.latest_score != null ? { score: dto.latest_score, grade: null, confidence: 0, risk: '', dimensions: [], evidence: [], improvements: [], followups: [] } : null,
  }));
  return {
    id: dto.id, createdAt: dto.created_at, parentId: dto.source_submission_id ?? undefined,
    input: {
      ...EMPTY_INPUT, title: dto.problem_title, source: text(dto.problem_source) || '自由练习',
      language: LANGUAGE_FROM_API[dto.language] ?? 'Python 3.11', difficulty: DIFFICULTY_FROM_API[dto.difficulty] ?? '未标记',
      taskId: dto.task_id ?? undefined, testStatus: dto.self_test?.provided ? 'provided' : 'untested',
      passed: dto.self_test?.provided ? String(dto.self_test.passed) : '', total: dto.self_test?.provided ? String(dto.self_test.total) : '',
      failedTest: dto.self_test?.failures?.[0] ?? '',
    },
    attempts,
  };
};
const mapAiRun = (dto: AIRunDto): AIRun => ({
  id: dto.id, runType: dto.run_type, provider: dto.provider, model: dto.model, promptVersion: dto.prompt_version, schemaVersion: dto.schema_version,
  status: dto.status, latencyMs: dto.latency_ms, tokenUsage: dto.token_usage, qualityScore: dto.quality_score, quality: dto.quality,
  attempts: Array.isArray(dto.validation?.attempts) ? dto.validation.attempts : [], errorCode: dto.error_code, errorDetail: dto.error_detail,
});
const mapResult = (dto: EvaluationDto): ReviewResult => ({
  score: dto.score,
  grade: dto.level,
  confidence: dto.confidence ?? 0,
  risk: dto.static_risk ? (RISK_LABEL[dto.static_risk] ?? dto.static_risk) : '未评估',
  dimensions: DIMENSION_ORDER.map(([key, label]) => ({ label, score: dto.dimensions?.[key]?.score ?? null, reason: dto.dimensions?.[key]?.reason ?? '' })),
  evidence: (dto.evidence ?? []).map((item, index) => ({ id: `evidence-${index + 1}`, fileName: item.file, start: item.start_line, end: item.end_line, snippet: item.quote, explanation: item.suggestion ? `${item.issue} 建议：${item.suggestion}` : item.issue })),
  improvements: (dto.improvements ?? []).filter(item => Boolean(item.id)).map((item): Improvement => ({ id: item.id, title: item.title, method: item.how ? `${item.action} ${item.how}` : item.action, verification: text(item.verify), completed: item.status === 'completed', version: item.version })),
  followups: (dto.followups ?? []).filter(item => Boolean(item.id)).map((item): Followup => ({ id: item.id, question: item.question, answer: text(item.answer), version: item.version })),
});
const mapAttempt = (dto: EvaluationSummaryDto | null, submissionId: string, fallbackStatus: ReviewStatus, fallbackError: string | null, full?: EvaluationDto): ReviewAttempt => {
  const status = dto ? STATUS_FROM_API[dto.status] ?? 'pending' : fallbackStatus;
  return {
    id: dto?.id ?? `${submissionId}-latest`,
    number: dto?.sequence_no ?? 1,
    version: 1,
    status,
    createdAt: dto?.created_at ?? new Date().toISOString(),
    finishedAt: dto?.finished_at ?? null,
    error: fallbackError ?? dto?.error_code ?? null,
    result: full ? mapResult(full) : dto && dto.score != null ? { score: dto.score, grade: dto.level, confidence: dto.confidence ?? 0, risk: dto.static_risk ? (RISK_LABEL[dto.static_risk] ?? dto.static_risk) : '未评估', dimensions: [], evidence: [], improvements: [], followups: [] } : null,
  };
};

async function currentDraftId(): Promise<{ id: string; version: number } | null> {
  const page = await apiFetch<Page<DraftSummaryDto>>('/practice/drafts?limit=1&offset=0');
  const item = page.items[0];
  return item ? { id: item.id, version: item.version } : null;
}

export const PRACTICE_LIVE_AVAILABLE = true;
export function getLivePractice(): PracticeRepository {
  return {
    async overview(filter = 'all', page = 1) {
      return guard(async () => {
        const [overview, improvements] = await Promise.all([
          apiFetch<OverviewDto>('/practice/overview?days=30'),
          apiFetch<Page<ImprovementDto>>('/practice/improvements?status=open&limit=3&offset=0'),
        ]);
        let target = Math.max(1, page);
        let submissions = await fetchSubmissions(target, filter);
        const totalPages = Math.max(1, Math.ceil(submissions.total / 5));
        if (target > totalPages) { target = totalPages; submissions = await fetchSubmissions(target, filter); }
        return {
          currentTask: overview.next_task ? { title: overview.next_task.title, source: [overview.next_task.route_title, overview.next_task.stage_name].filter(Boolean).join(' · ') || overview.next_task.task_type, minutes: overview.next_task.estimated_minutes } : { title: '暂无待练任务', source: '完成今日任务或从今日页进入', minutes: 0 },
          history: submissions.items.map(summaryToSubmission),
          total: submissions.total, page: target, pageSize: 5,
          improvements: improvements.items.map(item => ({ submissionId: item.submission_id, reviewId: item.evaluation_id, item: { id: item.id, title: item.title, method: item.how ? `${item.action} ${item.how}` : item.action, verification: text(item.verify), completed: item.status === 'completed', version: item.version } })),
        };
      });
    },
    async draft() {
      return guard(async () => {
        const current = await currentDraftId();
        if (!current) return null;
        return mapDraft(await apiFetch<DraftDto>(`/practice/drafts/${encodeURIComponent(current.id)}`));
      });
    },
    async saveDraft(input, version) {
      return guard(async () => {
        if (version > 0) {
          const current = await currentDraftId();
          if (!current) throw new PracticeError('NOT_FOUND', '草稿已不存在，请刷新后重新编辑。');
          return mapDraft(await apiFetch<DraftDto>(`/practice/drafts/${encodeURIComponent(current.id)}`, { method: 'PATCH', body: JSON.stringify({ ...codeInput(input), version }) }));
        }
        return mapDraft(await apiFetch<DraftDto>('/practice/drafts', { method: 'POST', body: JSON.stringify(codeInput(input)) }));
      });
    },
    async deleteDraft(version) {
      return guard(async () => {
        if (version <= 0) return;
        const current = await currentDraftId();
        if (!current) return;
        await apiFetch(`/practice/drafts/${encodeURIComponent(current.id)}?version=${version}`, { method: 'DELETE' });
      });
    },
    async submit(input, key, _version, parentId) {
      return guard(async () => {
        if (!input.consent) throw new PracticeError('VALIDATION', '请先确认代码静态评审授权。', { consent: '请先确认代码静态评审授权。' });
        await apiFetch('/consents', { method: 'PUT', body: JSON.stringify({ scope: 'ai_code_review', version: 'v1', granted: true }) });
        const submission = await apiFetch<SubmissionDto>('/practice/submissions', { method: 'POST', headers: { 'Idempotency-Key': key }, body: JSON.stringify(codeInput(input, parentId)) });
        const current = await currentDraftId();
        if (current) await apiFetch(`/practice/drafts/${encodeURIComponent(current.id)}?version=${current.version}`, { method: 'DELETE' }).catch(() => undefined);
        return submission.id;
      });
    },
    async detail(id, reviewId) {
      return guard(async () => {
        const [submission, evaluations] = await Promise.all([
          apiFetch<SubmissionDto>(`/practice/submissions/${encodeURIComponent(id)}`),
          apiFetch<Page<EvaluationSummaryDto>>(`/practice/submissions/${encodeURIComponent(id)}/evaluations?limit=100&offset=0`),
        ]);
        const ordered = [...evaluations.items].sort((a, b) => a.sequence_no - b.sequence_no);
        const selectedSummary = (reviewId ? ordered.find(item => item.id === reviewId) : undefined) ?? ordered[ordered.length - 1] ?? null;
        const selectedFull = selectedSummary ? await apiFetch<EvaluationDto>(`/practice/evaluations/${encodeURIComponent(selectedSummary.id)}`) : undefined;
        const terminal = Boolean(selectedSummary && !['queued', 'running'].includes(selectedSummary.status));
        let job: JobDto | undefined;
        if (selectedSummary && ['queued', 'running'].includes(selectedSummary.status)) {
          const jobId = selectedFull?.job_id ?? submission.latest_job_id;
          if (jobId) job = await apiFetch<JobDto>(`/jobs/${encodeURIComponent(jobId)}`).catch(() => undefined);
        }
        const fallbackStatus: ReviewStatus = STATUS_FROM_API[submission.review_status] ?? 'pending';
        const selected = mapAttempt(selectedSummary, id, fallbackStatus, null, terminal ? selectedFull : undefined);
        if (!selectedSummary) selected.result = null;
        const attempts = ordered.map((item, index) => mapAttempt(item, id, fallbackStatus, null, terminal && index === ordered.length - 1 ? selectedFull : undefined));
        if (!attempts.length) attempts.push(selected);
        const latest = attempts[attempts.length - 1];
        const progress = job?.progress != null ? Math.round(job.progress * 100) : selected.status === 'succeeded' || selected.status === 'insufficient' || selected.status === 'needs_review' ? 100 : selected.status === 'failed' ? 35 : selected.status === 'reviewing' ? 50 : 0;
        const stage = job?.stage ? (STAGE_LABEL[job.stage] ?? job.stage) : selected.status === 'pending' ? '排队中' : selected.status === 'reviewing' ? '静态评审' : selected.status === 'failed' ? '失败' : '已完成';
        return {
          submission: {
            id: submission.id, createdAt: submission.created_at, parentId: submission.source_submission_id ?? undefined,
            input: mapInput(submission), attempts,
          },
          selected, latest, progress, stage,
          steps: (job?.steps?.length ? job.steps : selectedFull?.process_steps ?? []).slice().sort((a, b) => a.order - b.order).map(item => ({ order: item.order, name: item.name, status: item.status, detail: item.detail ?? null })),
          model: selectedFull?.model ?? null, promptVersion: selectedFull?.prompt_version ?? null, rubricVersion: selectedFull?.rubric_version ?? null,
          aiRun: selectedFull?.ai_run ? mapAiRun(selectedFull.ai_run) : null,
          updatedAt: job?.updated_at ?? selectedSummary?.finished_at ?? selectedSummary?.created_at ?? submission.created_at,
        };
      });
    },
    async retry(id, key) {
      return guard(async () => {
        await apiFetch('/consents', { method: 'PUT', body: JSON.stringify({ scope: 'ai_code_review', version: 'v1', granted: true }) });
        const value = await apiFetch<{ evaluation_id: string }>(`/practice/submissions/${encodeURIComponent(id)}/evaluations`, { method: 'POST', headers: { 'Idempotency-Key': key } });
        return value.evaluation_id;
      });
    },
    async improve(_id, _reviewId, itemId, completed, version) {
      await guard(async () => { await apiFetch(`/practice/improvements/${encodeURIComponent(itemId)}`, { method: 'PATCH', body: JSON.stringify({ version, status: completed ? 'completed' : 'open' }) }); });
    },
    async answer(_id, _reviewId, questionId, answer, version) {
      await guard(async () => { await apiFetch(`/practice/followups/${encodeURIComponent(questionId)}/answer`, { method: 'POST', body: JSON.stringify({ answer, version }) }); });
    },
    async statistics(days) {
      return guard(async () => {
        const data = await apiFetch<TrendDto>(`/dashboard/code-trends?days=${days}`);
        const points = fillTrendPoints(data);
        return {
          days, submissions: data.submission_count, scored: data.scored_submission_count,
          average: data.average_score, highest: data.highest_score,
          improved: data.improvement_completed, improvements: data.improvement_total,
          points, recent: data.recent_submissions.map(summaryToSubmission),
        };
      });
    },
  };
}

async function fetchSubmissions(page: number, filter: HistoryFilter): Promise<Page<SubmissionSummaryDto>> {
  const query = new URLSearchParams({ limit: '5', offset: String((page - 1) * 5), sort: 'created_at_desc' });
  const status = FILTER_TO_API[filter];
  if (status) query.set('review_status', status);
  return apiFetch<Page<SubmissionSummaryDto>>(`/practice/submissions?${query}`);
}

function fillTrendPoints(data: TrendDto): CodeStatistics['points'] {
  const existing = new Map(data.points.map(item => [item.date, item]));
  const points: CodeStatistics['points'] = [];
  const start = new Date(`${data.range.start_date}T00:00:00Z`);
  const end = new Date(`${data.range.end_date}T00:00:00Z`);
  for (let cursor = start.getTime(); cursor <= end.getTime(); cursor += 86400000) {
    const date = new Date(cursor).toISOString().slice(0, 10);
    const item = existing.get(date);
    points.push({ date, average: item?.average_score ?? null, selftest: item?.self_test_pass_rate == null ? null : Math.round(item.self_test_pass_rate * 1000) / 10, count: item?.submission_count ?? 0 });
  }
  return points;
}
