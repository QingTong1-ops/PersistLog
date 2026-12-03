import type { QuizSnapshot, QuizSubmit, QuizWrite, TimerAction } from './types';

/** Both Mock and future HTTP adapters expose this async page-facing interface. */
export interface QuizRepository {
  today(): Promise<QuizSnapshot>;
  detail(sessionId: string): Promise<QuizSnapshot>;
  saveDraft(input: QuizWrite): Promise<QuizSnapshot>;
  submit(input: QuizSubmit): Promise<QuizSnapshot>;
  saveFollowup(input: QuizWrite): Promise<QuizSnapshot>;
  submitFollowup(input: QuizSubmit): Promise<QuizSnapshot>;
  retryFeedback(sessionId: string, answerId: string): Promise<QuizSnapshot>;
  retryFollowup(sessionId: string, followupId: string): Promise<QuizSnapshot>;
  timer(sessionId: string, action: TimerAction, version: number): Promise<QuizSnapshot>;
}
