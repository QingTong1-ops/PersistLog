import { CapabilityError, type CapabilityBoard, type CapabilityEvidence, type CapabilityItem, type EvidenceSourceType } from './types';
import type { CapabilityRepository } from './repository';

const assessed = [
  ['algorithm', '算法', .20, 72, .78, 5, '补充动态规划和复杂度取舍的工程证据。'],
  ['structure', '数据结构', .15, 68, .72, 4, '通过代码练习和边界用例补足证据。'],
  ['os', '操作系统', .10, 63, .62, 3, '继续积累线程、进程和资源管理回答。'],
  ['database', '数据库', .10, 70, .61, 3, '补充事务隔离与索引设计的项目记录。'],
  ['engineering', '工程化', .05, 78, .71, 4, '保持提交、评审和复盘记录。'],
] as const;
const unassessed = [
  ['network', '计算机网络', .15, '还需 1 条有效证据', '去每日提问补充缓存、HTTP 和连接管理回答。'],
  ['system-design', '系统设计', .10, '还需 2 条有效证据', '通过路线草案和项目追问补充证据。'],
  ['language', '语言基础', .05, '置信度尚未达到 0.5', '继续提交可追溯的语言基础练习。'],
  ['project-expression', '项目表达', .05, '还需 2 条有效证据', '在每日提问中保留项目回答版本。'],
  ['resume', '简历表达', .03, '还需 2 条有效证据', '补充简历项目与工程产出的来源记录。'],
  ['communication', '面试沟通', .02, '尚无足够证据', '完成提问与追问后再评估。'],
] as const;
const copy = <T,>(value: T): T => JSON.parse(JSON.stringify(value));
function boardData(now: string): CapabilityBoard {
  const items: CapabilityItem[] = [
    ...assessed.map(([code, name, weight, score, confidence, evidenceCount, nextAction]) => ({ code, name, description: `${name} 的演示评估项。`, weight, score, confidence, evidenceCount, effectiveEvidenceCount: evidenceCount, assessed: true, reason: null, nextAction })),
    ...unassessed.map(([code, name, weight, reason, nextAction]) => ({ code, name, description: `${name} 尚未达到评估门槛。`, weight, score: null, confidence: code === 'language' ? .42 : 0, evidenceCount: code === 'network' ? 2 : code === 'language' ? 2 : code === 'communication' ? 0 : 1, effectiveEvidenceCount: code === 'network' ? 2 : 0, assessed: false, reason, nextAction })),
  ];
  return { routeId: 'demo-route', routeVersion: 3, routeTitle: '后端工程练习（演示）', readiness: 70, coverage: .60, assessedCount: 5, totalCount: 11, evidenceCount: 19, allEvidenceCount: 24, lastEvaluatedAt: now, ruleVersion: 'demo-capability-v1', lowConfidence: false, computedAt: now, capabilities: items };
}
function evidenceFor(code: string, now: string): CapabilityEvidence[] {
  const names: Record<string, string> = { algorithm: '算法', structure: '数据结构', os: '操作系统', database: '数据库', engineering: '工程化' };
  if (!names[code]) return [];
  const sourceTypes: EvidenceSourceType[] = ['code', 'answer', 'project'];
  return sourceTypes.map((sourceType, index) => ({ id: `${code}-evidence-${index + 1}`, capabilityCode: code, sourceType, sourceId: sourceType === 'code' ? 'submission-04' : sourceType === 'answer' ? 'quiz-answer-02' : 'project-order-service', sourceVersion: sourceType === 'code' ? 'review-2' : 'answer-v1', summary: `${names[code]}：${sourceType === 'code' ? '代码评审与证据片段' : sourceType === 'answer' ? '每日提问回答版本' : '项目设计说明'}（演示）`, score: 62 + index * 6, baseWeight: sourceType === 'code' ? 1 : sourceType === 'answer' ? .8 : .6, ageDays: index * 12, decayFactor: Number(Math.pow(.5, index * 12 / 30).toFixed(3)), effectiveWeight: Number(((sourceType === 'code' ? 1 : sourceType === 'answer' ? .8 : .6) * Math.pow(.5, index * 12 / 30)).toFixed(3)), valid: true, invalidReason: null, occurredAt: now }));
}
export function createMockCapability(_storage: { getItem(key: string): string | null }, _owner: string, clock = () => Date.now()): CapabilityRepository {
  const now = () => new Date(clock()).toISOString();
  return {
    async board(filter) { const board = boardData(now()); board.capabilities = filter === 'all' ? board.capabilities : board.capabilities.filter(item => item.assessed === (filter === 'assessed')); return copy(board); },
    async detail(code) { const item = boardData(now()).capabilities.find(value => value.code === code); if (!item) throw new CapabilityError('NOT_FOUND', '找不到该能力项。'); return copy(item); },
    async evidence(code) { if (!boardData(now()).capabilities.some(value => value.code === code)) throw new CapabilityError('NOT_FOUND', '找不到该能力项。'); return copy(evidenceFor(code, now())); },
    async source(evidenceId) { const [code] = evidenceId.split('-evidence-'); const evidence = evidenceFor(code, now()).find(item => item.id === evidenceId); if (!evidence) throw new CapabilityError('NOT_FOUND', '找不到该证据来源。'); return copy({ evidenceId, capabilityCode: code, sourceType: evidence.sourceType, sourceId: evidence.sourceId, sourceVersion: evidence.sourceVersion, summary: evidence.summary, available: true, reason: null, content: { note: '演示来源仅展示定位信息，不展开原始私密内容。' } }); },
  };
}
