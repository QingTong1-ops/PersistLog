/** Frontend domain models, not a claim about the future backend DTOs. */
export interface QuizSource {
  kind: 'task' | 'mistake' | 'project' | 'scenario';
  resourceId: string;
  label: string;
}
export interface QuizQuestion {
  id: string; category: string; title: string; hint: string;
  source: QuizSource; ability: string;
}
export interface QuizDraft { text: string; version: number; savedAt: string | null }
export type FeedbackStatus = 'queued' | 'running' | 'succeeded' | 'failed';
export interface QuizFeedback {
  answerId: string; answerVersion: number; summary: string;
  dimensions: { label: string; detail: string; score: number | null }[];
  reference: string[]; followup: string; mistakeId: string | null;
  status: FeedbackStatus | null; error: string | null;
}
export interface QuizFollowup {
  id: string; question: string;
  draft: QuizDraft;
  submitted: { text: string; submittedAt: string; feedback: string; score: number | null } | null;
  feedbackStatus: FeedbackStatus | null; feedbackError: string | null;
}
export interface QuizAnswer {
  id: string; questionId: string; version: number; text: string; submittedAt: string;
  consent: { scope: 'quiz_feedback_demo'; version: '1'; grantedAt: string };
  feedback: QuizFeedback;
  feedbackStatus: FeedbackStatus | null; feedbackError: string | null;
  followups: QuizFollowup[];
  /** First follow-up, kept for the single-follow-up Mock UI. */
  followup: QuizFollowup;
}
export interface QuizTimer {
  version: number; durationSeconds: number; elapsedSeconds: number;
  runningSince: string | null; enabled: boolean;
}
export interface QuizSession {
  id: string; businessDate: string; timezone: string; createdAt: string; status: string;
  questions: QuizQuestion[]; drafts: Record<string, QuizDraft>; answers: QuizAnswer[];
  timer: QuizTimer;
}
export interface QuizSnapshot {
  session: QuizSession; serverNow: string; currentBusinessDate: string;
  answeredCount: number; complete: boolean;
}
export interface QuizWrite {
  sessionId: string; questionId: string; text: string; version: number;
}
export interface QuizSubmit extends QuizWrite { key: string; consent: boolean; followupId?: string }
export type TimerAction = 'start' | 'pause' | 'resume';
export class QuizError extends Error {
  constructor(public code: 'NOT_CONNECTED' | 'NOT_FOUND' | 'CONFLICT' | 'VALIDATION' | 'STORAGE' | 'EXPIRED', message: string, public fields: Record<string, string> = {}) {
    super(message); this.name = 'QuizError';
  }
}
