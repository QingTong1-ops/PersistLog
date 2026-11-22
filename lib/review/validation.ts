import type { ReviewSettingsInput } from './types';

export function validateReviewSettings(input: ReviewSettingsInput): Record<string, string> {
  const errors: Record<string, string> = {};
  if (input.intervals.length < 1 || input.intervals.length > 10) errors.intervals = '复习阶段数量必须在 1–10 个之间。';
  if (input.intervals.some(value => !Number.isInteger(value) || value < 1 || value > 365)) errors.intervals = '每个间隔必须是 1–365 之间的整数。';
  for (let i = 1; i < input.intervals.length; i++) if (input.intervals[i] <= input.intervals[i - 1]) errors.intervals = '复习间隔必须严格递增，请检查相邻阶段。';
  if (!Number.isInteger(input.dailyLimit) || input.dailyLimit < 1 || input.dailyLimit > 100) errors.dailyLimit = '每日复习上限必须是 1–100 的整数。';
  if (!Number.isInteger(input.capacityPercent) || input.capacityPercent < 1 || input.capacityPercent > 100) errors.capacityPercent = '容量上限必须是 1–100 的整数。';
  if (!['due-first', 'alternate'].includes(input.priority)) errors.priority = '请选择有效的到期安排。';
  return errors;
}

export const DEFAULT_REVIEW_SETTINGS: ReviewSettingsInput = {
  intervals: [2, 3, 7, 14, 28], dailyLimit: 10, capacityPercent: 35, priority: 'due-first',
};
