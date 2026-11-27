import { IS_MOCK } from '@/lib/config/data-source';
import { live } from '@/lib/api/live';
import { getLiveCapability } from './live';
import { createMockCapability } from './mock';
import type { CapabilityRepository } from './repository';

export async function withCapability<T>(action: (api: CapabilityRepository) => Promise<T>, signal?: AbortSignal): Promise<T> {
  if (signal?.aborted) throw new DOMException('Aborted', 'AbortError');
  if (!IS_MOCK) return action(getLiveCapability());
  const user = await live.auth.me(); const api = createMockCapability(window.sessionStorage, user.id + ':' + user.created_at);
  const result = await action(api); if (signal?.aborted) throw new DOMException('Aborted', 'AbortError'); return result;
}
