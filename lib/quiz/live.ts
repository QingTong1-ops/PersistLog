import { QuizError } from './types';
import type { QuizRepository } from './repository';

export const QUIZ_LIVE_AVAILABLE = false;
export function getLiveQuiz(): QuizRepository {
  throw new QuizError('NOT_CONNECTED', '每日提问接口待接入；当前不会发送回答或显示演示反馈。');
}
