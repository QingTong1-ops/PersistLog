import type { QuizTimer } from './types';

/** Demo input protection; production limit must be agreed with the backend. */
export const MAX_QUIZ_TEXT = 10000;
export function validateQuizText(text: string, required = true): string {
  if (required && !text.trim()) return '请先写下你的回答，再提交。';
  if (text.length > MAX_QUIZ_TEXT) return `回答请控制在 ${MAX_QUIZ_TEXT} 字以内。`;
  return '';
}
/** Display-only clock arithmetic, never submits an answer or assigns a score. */
export function timerRemaining(timer: QuizTimer, now: number): number {
  const running = timer.runningSince ? Math.max(0, (now - Date.parse(timer.runningSince)) / 1000) : 0;
  return Math.max(0, Math.ceil(timer.durationSeconds - timer.elapsedSeconds - running));
}
