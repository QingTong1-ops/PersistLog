import { RouteGenerationError } from './types';
import type { RouteGenerationRepository } from './repository';

export const ROUTE_GENERATION_LIVE_AVAILABLE = false;
export function getLiveRouteGeneration(): RouteGenerationRepository {
  throw new RouteGenerationError('NOT_CONNECTED', '路线生成接口待接入；当前不会发送背景内容或显示演示草案。');
}
