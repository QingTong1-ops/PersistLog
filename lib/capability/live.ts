import { CapabilityError } from './types';
import type { CapabilityRepository } from './repository';

export const CAPABILITY_LIVE_AVAILABLE = false;
export function getLiveCapability(): CapabilityRepository { throw new CapabilityError('NOT_CONNECTED', '能力证据接口待接入；当前不会发送请求或显示演示能力结论。'); }
