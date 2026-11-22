import { IS_MOCK } from '@/lib/config/data-source';
import { live } from '@/lib/api/live';
import { getLiveReview } from './live';
import type { ReviewRepository } from './repository';

export async function withReview<T>(action: (api: ReviewRepository) => Promise<T>, signal?: AbortSignal): Promise<T> {
  if (signal?.aborted) throw new DOMException('Aborted', 'AbortError');
  if (!IS_MOCK) return action(getLiveReview());
  const [user, today] = await Promise.all([live.auth.me(), live.today.get()]);
  const { createMockReview } = await import('./mock');
  if (signal?.aborted) throw new DOMException('Aborted', 'AbortError');
  const mock = createMockReview(window.sessionStorage, user.id + ':' + user.created_at, () => ({ businessDate: today.date, timezone: today.timezone, capacityMinutes: today.capacity_minutes }));
  const api: ReviewRepository = {
    overview: async filter => mock.overview(filter), detail: async id => mock.detail(id), settings: async () => mock.settings(), previewSettings: async input => mock.previewSettings(input), saveSettings: async (...args) => mock.saveSettings(...args), resetSettings: async (...args) => mock.resetSettings(...args), startSession: async (...args) => mock.startSession(...args), session: async id => mock.session(id), saveRecall: async (...args) => mock.saveRecall(...args), reveal: async (...args) => mock.reveal(...args), rate: async (...args) => mock.rate(...args), leave: async (...args) => mock.leave(...args),
  };
  const result = await action(api); if (signal?.aborted) throw new DOMException('Aborted', 'AbortError'); return result;
}
