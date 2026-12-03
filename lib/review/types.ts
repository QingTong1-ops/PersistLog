export type MistakeFilter = string;
export type ErrorTypeFilter = string;
export type ReviewRating = 'wrong' | 'unsure' | 'correct';
export type ReviewPriority = 'due-first' | 'alternate';

export interface ReviewSettings {
  intervals: number[];
  dailyLimit: number;
  capacityPercent: number;
  priority: ReviewPriority;
  version: number;
  updatedAt: string | null;
}
export interface ReviewSettingsInput {
  intervals: number[];
  dailyLimit: number;
  capacityPercent: number;
  priority: ReviewPriority;
}
export interface MistakeSource {
  kind: 'quiz' | 'practice' | 'project';
  label: string;
  resourceId: string;
  recordedAt: string;
}
export interface MistakeRecord {
  id: string;
  title: string;
  knowledge: MistakeFilter;
  knowledgeLabel: string;
  errorType: string;
  errorTypeLabel: string;
  source: MistakeSource;
  stage: number;
  dueDate: string;
  originalAnswer: string;
  reference: string[];
  estimatedMinutes: number;
  status: 'due' | 'scheduled' | 'mastered';
}
export interface ReviewOverview {
  items: MistakeRecord[];
  totalDue: number;
  filteredDue: number;
  completedToday: number;
  remainingDue: number;
  dailyLimit: number;
  capacityMinutes: number;
  capacityLimitMinutes: number;
  usedMinutes: number;
  page: number;
  pageSize: number;
  totalPages: number;
  knowledgeOptions: { id: string; name: string }[];
  questionTypes: string[];
}
export interface ReviewDetail {
  mistake: MistakeRecord;
  reviewHistory: ReviewHistory[];
}
export interface ReviewHistory {
  id: string;
  mistakeId: string;
  rating: ReviewRating;
  fromStage: number;
  toStage: number;
  nextDueDate: string | null;
  reason: string;
  createdAt: string;
  sessionId: string;
  recallAnswer: string;
}
export interface ReviewSessionItem {
  itemId: string;
  mistakeId: string;
  recallDraft: { text: string; version: number; savedAt: string | null };
  recalledAnswer: string | null;
  revealed: boolean;
  rating: ReviewRating | null;
  historyId: string | null;
}
export interface ReviewSession {
  id: string;
  businessDate: string;
  timezone: string;
  itemIds: string[];
  currentIndex: number;
  items: ReviewSessionItem[];
  createdAt: string;
  completedAt: string | null;
  settingsVersion: number;
  skippedReason: string | null;
}
export interface ReviewSnapshot {
  session: ReviewSession;
  current: MistakeRecord | null;
  serverNow: string;
  currentBusinessDate: string;
  completedCount: number;
  totalCount: number;
}
export class ReviewError extends Error {
  constructor(public code: 'NOT_CONNECTED' | 'NOT_FOUND' | 'CONFLICT' | 'VALIDATION' | 'STORAGE' | 'EXPIRED' | 'LIMIT', message: string, public fields: Record<string, string> = {}) {
    super(message); this.name = 'ReviewError';
  }
}
