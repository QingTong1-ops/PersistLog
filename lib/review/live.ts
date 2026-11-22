import { ReviewError } from './types';
import type { ReviewRepository } from './repository';

export const REVIEW_LIVE_AVAILABLE = false;
export function getLiveReview(): ReviewRepository {
  throw new ReviewError('NOT_CONNECTED', '错题复习接口待接入；当前不会发送复习回答或显示演示调度。');
}
