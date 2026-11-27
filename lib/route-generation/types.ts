export type GenerationStatus = 'queued' | 'running' | 'succeeded' | 'failed';
export type RouteIntensity = 'light' | 'standard' | 'intense';

export interface RouteGenerationInput {
  targetRole: string;
  targetDate: string;
  dailyMinutes: number;
  weeks: number;
  focusAreas: string[];
  resumeSummary: string;
  projectSummary: string;
  dilemma: string;
  consent: boolean;
  intensity: RouteIntensity;
}
export interface RouteDiagnosis {
  strengths: string;
  priorities: string;
  expressionFocus: string;
  evidence: string;
}
export interface RouteStage {
  id: string;
  title: string;
  weekStart: number;
  weekEnd: number;
  taskCount: number;
  minutes: number;
  deliverable: string;
  locked: boolean;
  adjusted: boolean;
}
export interface RouteCapacity {
  availableHours: number;
  plannedHours: number;
  remainingHours: number;
  effectivePercent: number;
  overByHours: number;
}
export interface RouteDraft {
  id: string;
  requestId: string;
  version: number;
  input: RouteGenerationInput;
  diagnosis: RouteDiagnosis;
  status: 'draft' | 'confirmed';
  stages: RouteStage[];
  capacity: RouteCapacity;
  confirmable: boolean;
  issues: string[];
  confirmedRouteId: string | null;
  createdAt: string;
  updatedAt: string;
}
export interface GenerationRecord {
  requestId: string;
  status: GenerationStatus;
  input: RouteGenerationInput;
  diagnosis: RouteDiagnosis | null;
  draftId: string | null;
  error: string | null;
  createdAt: string;
  updatedAt: string;
}
export interface RouteGenerationSnapshot {
  generation: GenerationRecord;
  draft: RouteDraft | null;
  serverNow: string;
}
export interface RoutePreviewInput {
  version: number;
  dailyMinutes?: number;
  weeks?: number;
  targetDate?: string;
  intensity?: RouteIntensity;
  focusAreas?: string[];
}
export class RouteGenerationError extends Error {
  constructor(public code: 'NOT_CONNECTED' | 'NOT_FOUND' | 'CONFLICT' | 'VALIDATION' | 'STORAGE' | 'FAILED' | 'NOT_CONFIRMABLE', message: string, public fields: Record<string, string> = {}) {
    super(message); this.name = 'RouteGenerationError';
  }
}
