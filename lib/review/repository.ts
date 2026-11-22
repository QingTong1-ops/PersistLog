import type { ErrorTypeFilter, MistakeFilter, ReviewDetail, ReviewOverview, ReviewSession, ReviewSettings, ReviewSettingsInput, ReviewSnapshot, ReviewRating } from './types';

export interface ReviewRepository {
  overview(filter: { knowledge: MistakeFilter; errorType: ErrorTypeFilter; page: number }): Promise<ReviewOverview>;
  detail(id: string): Promise<ReviewDetail>;
  settings(): Promise<ReviewSettings>;
  previewSettings(input: ReviewSettingsInput): Promise<{ settings: ReviewSettingsInput; dueCount: number; estimatedMinutes: number; capacityLimitMinutes: number; affectedCount: number; warning: string | null }>;
  saveSettings(input: ReviewSettingsInput, version: number, key: string): Promise<ReviewSettings>;
  resetSettings(version: number, key: string): Promise<ReviewSettings>;
  startSession(filter: { knowledge: MistakeFilter; errorType: ErrorTypeFilter }, key: string): Promise<ReviewSnapshot>;
  session(id: string): Promise<ReviewSnapshot>;
  saveRecall(sessionId: string, mistakeId: string, text: string, version: number): Promise<ReviewSnapshot>;
  reveal(sessionId: string, mistakeId: string): Promise<ReviewSnapshot>;
  rate(sessionId: string, mistakeId: string, rating: ReviewRating, version: number, key: string): Promise<ReviewSnapshot>;
  leave(sessionId: string, reason: string): Promise<ReviewSnapshot>;
}
