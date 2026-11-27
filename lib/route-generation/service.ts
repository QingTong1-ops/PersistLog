import { IS_MOCK } from '@/lib/config/data-source';
import { live } from '@/lib/api/live';
import { getLiveRouteGeneration } from './live';
import type { RouteGenerationRepository } from './repository';

export async function withRouteGeneration<T>(action: (api: RouteGenerationRepository) => Promise<T>, signal?: AbortSignal): Promise<T> {
  if (signal?.aborted) throw new DOMException('Aborted', 'AbortError');
  if (!IS_MOCK) return action(getLiveRouteGeneration());
  const user = await live.auth.me();
  const { createMockRouteGeneration } = await import('./mock');
  if (signal?.aborted) throw new DOMException('Aborted', 'AbortError');
  const mock = createMockRouteGeneration(window.sessionStorage, user.id + ':' + user.created_at);
  const api: RouteGenerationRepository = {
    create: async (...args) => mock.create(...args), generation: async id => mock.generation(id), retry: async (...args) => mock.retry(...args), draft: async id => mock.draft(id), preview: async (...args) => mock.preview(...args), lockStage: async (...args) => mock.lockStage(...args), adjustStage: async (...args) => mock.adjustStage(...args), validate: async (...args) => mock.validate(...args), confirm: async (...args) => mock.confirm(...args),
  };
  const result = await action(api); if (signal?.aborted) throw new DOMException('Aborted', 'AbortError'); return result;
}
