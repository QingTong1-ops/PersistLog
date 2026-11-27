export type CapabilityFilter = 'all' | 'assessed' | 'unassessed';
export type EvidenceSourceType = 'code' | 'answer' | 'project' | 'self_assessment';

export interface CapabilityItem {
  code: string;
  name: string;
  description: string;
  weight: number;
  score: number | null;
  confidence: number;
  evidenceCount: number;
  effectiveEvidenceCount: number;
  assessed: boolean;
  reason: string | null;
  nextAction: string | null;
}
export interface CapabilityBoard {
  routeId: string;
  routeVersion: number;
  routeTitle: string;
  readiness: number | null;
  coverage: number;
  assessedCount: number;
  totalCount: number;
  evidenceCount: number;
  allEvidenceCount: number;
  lastEvaluatedAt: string | null;
  ruleVersion: string;
  lowConfidence: boolean;
  computedAt: string;
  capabilities: CapabilityItem[];
}
export interface CapabilityEvidence {
  id: string;
  capabilityCode: string;
  sourceType: EvidenceSourceType;
  sourceId: string;
  sourceVersion: string;
  summary: string;
  score: number;
  baseWeight: number;
  ageDays: number;
  decayFactor: number;
  effectiveWeight: number;
  valid: boolean;
  invalidReason: string | null;
  occurredAt: string;
}
export interface EvidenceSource {
  evidenceId: string;
  capabilityCode: string;
  sourceType: EvidenceSourceType;
  sourceId: string;
  sourceVersion: string;
  summary: string;
  available: boolean;
  reason: string | null;
  content: Record<string, string>;
}
export class CapabilityError extends Error {
  constructor(public code: 'NOT_CONNECTED' | 'NOT_FOUND' | 'STORAGE', message: string) { super(message); this.name = 'CapabilityError'; }
}
