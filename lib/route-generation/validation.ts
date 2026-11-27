import type { RouteGenerationInput, RouteIntensity, RoutePreviewInput } from './types';

export function validateGenerationInput(input: RouteGenerationInput): Record<string, string> {
  const errors: Record<string, string> = {};
  if (!input.targetRole.trim()) errors.targetRole = '请填写目标岗位。';
  if (!input.targetDate) errors.targetDate = '请选择目标日期。';
  if (!Number.isInteger(input.dailyMinutes) || input.dailyMinutes < 30 || input.dailyMinutes > 720) errors.dailyMinutes = '每日投入必须是 30–720 分钟的整数。';
  if (!Number.isInteger(input.weeks) || input.weeks < 1 || input.weeks > 52) errors.weeks = '路线周期必须是 1–52 周的整数。';
  if (!input.resumeSummary.trim() && !input.projectSummary.trim()) errors.resumeSummary = '请至少填写简历或项目摘要。';
  if (!input.dilemma.trim()) errors.dilemma = '请填写当前困境，帮助生成诊断重点。';
  if (!input.consent) errors.consent = '请确认本次内容用于路线生成演示。';
  if (!['light', 'standard', 'intense'].includes(input.intensity)) errors.intensity = '请选择路线强度。';
  return errors;
}
export function validatePreviewInput(input: RoutePreviewInput): Record<string, string> {
  const errors: Record<string, string> = {};
  if (!Number.isInteger(input.version) || input.version < 1) errors.version = '草案版本无效，请重新读取。';
  if (input.dailyMinutes != null && (!Number.isInteger(input.dailyMinutes) || input.dailyMinutes < 30 || input.dailyMinutes > 720)) errors.dailyMinutes = '每日投入必须是 30–720 分钟的整数。';
  if (input.weeks != null && (!Number.isInteger(input.weeks) || input.weeks < 1 || input.weeks > 52)) errors.weeks = '路线周期必须是 1–52 周的整数。';
  if (input.intensity != null && !['light', 'standard', 'intense'].includes(input.intensity)) errors.intensity = '请选择路线强度。';
  return errors;
}
export const DEFAULT_ROUTE_INPUT: RouteGenerationInput = {
  targetRole: 'Java 后端开发实习生', targetDate: '2027-02-28', dailyMinutes: 120, weeks: 12,
  focusAreas: ['缓存一致性', '幂等设计', '项目表达'],
  resumeSummary: '熟悉 Java 基础，完成过一个订单服务项目。使用 Spring Boot、MySQL 和 Redis 实现了基础接口。',
  projectSummary: '对缓存一致性、幂等设计和项目复盘还不够熟练。',
  dilemma: '能跟着教程完成接口，但独立排查问题较慢；回答项目问题时容易只讲功能，无法说明设计取舍。',
  consent: false, intensity: 'standard',
};
export const INTENSITY_LABEL: Record<RouteIntensity, string> = { light: '稳健', standard: '标准', intense: '集中' };
