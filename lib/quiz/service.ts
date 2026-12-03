import { IS_MOCK } from '@/lib/config/data-source';
import { live } from '@/lib/api/live';
import { getLiveQuiz } from './live';
import type { QuizRepository } from './repository';

export async function withQuiz<T>(action: (api: QuizRepository) => Promise<T>, signal?: AbortSignal): Promise<T> {
  if (signal?.aborted) throw new DOMException('Aborted', 'AbortError');
  if (!IS_MOCK) return action(getLiveQuiz());
  const [user, today] = await Promise.all([live.auth.me(), live.today.get()]);
  const { createMockQuiz } = await import('./mock');
  if (signal?.aborted) throw new DOMException('Aborted', 'AbortError');
  const mock = createMockQuiz(window.sessionStorage, user.id + ':' + user.created_at, () => ({ businessDate: today.date, timezone: today.timezone }));
  const api: QuizRepository = {
    today: async () => mock.today(), detail: async id => mock.detail(id),
    saveDraft: async input => mock.saveDraft(input), submit: async input => mock.submit(input),
    saveFollowup: async input => mock.saveFollowup(input), submitFollowup: async input => mock.submitFollowup(input),
    retryFeedback: async (...args) => mock.retryFeedback(...args), retryFollowup: async (...args) => mock.retryFollowup(...args),
    timer: async (...args) => mock.timer(...args),
  };
  const result = await action(api);
  if (signal?.aborted) throw new DOMException('Aborted', 'AbortError');
  return result;
}
