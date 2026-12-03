import type { QuizFeedback, QuizQuestion } from './types';

/** Preview fixtures only. Never import these into React or the Live adapter. */
export const DEMO_QUESTIONS: QuizQuestion[] = [
  { id: 'http-cache', category: '基础', title: '强缓存和协商缓存的区别是什么？', hint: '可以从是否发起请求、响应头与失效条件三个方面回答。', source: { kind: 'task', resourceId: 'demo-http-task', label: '今日任务 · HTTP 缓存（示例）' }, ability: '计算机网络' },
  { id: 'jvm-pool', category: '原理', title: '线程池的队列满且达到最大线程数后会发生什么？', hint: '解释线程池接收任务的顺序，并说明拒绝策略对调用方的影响。', source: { kind: 'mistake', resourceId: 'demo-jvm-mistake', label: '历史错题 · JVM（示例）' }, ability: 'Java 并发' },
  { id: 'order-service', category: '项目', title: '订单接口如何避免重复请求造成重复下单？', hint: '先说明场景，再解释幂等键、原子性与失败重试的取舍。', source: { kind: 'project', resourceId: 'demo-order-project', label: '简历项目 · 订单服务（示例）' }, ability: '项目表达' },
  { id: 'cache-consistency', category: '场景', title: '更新数据库后，如何处理缓存一致性问题？', hint: '考虑更新顺序、并发读写与删除失败后的补偿。', source: { kind: 'scenario', resourceId: 'demo-backend-target', label: '目标岗位 · 缓存一致性（示例）' }, ability: '系统设计' },
];
const REFERENCES: Record<string, string[]> = {
  'http-cache': ['强缓存有效时可直接使用本地副本。', '协商缓存使用 ETag / Last-Modified 等验证器向服务端确认。', '说明 Cache-Control、缓存失效与 304 的关系。'],
  'jvm-pool': ['达到线程上限且队列已满时执行拒绝策略。', '区分抛出异常、调用方执行和丢弃任务的后果。', '结合监控、背压和业务重要性选择策略。'],
  'order-service': ['为业务请求分配可追溯的幂等标识。', '用唯一约束或原子操作避免并发重复写入。', '说明失败重试与结果查询的边界。'],
  'cache-consistency': ['明确数据库与缓存更新顺序。', '分析并发窗口和失败后的补偿路径。', '说明一致性要求与性能之间的取舍。'],
};
export function demoFeedback(question: QuizQuestion, answerId: string, mistakeId: string | null): QuizFeedback {
  return { answerId, answerVersion: 1,
    summary: '示例反馈：尝试先给出结论，再用一个边界场景解释。此文案为预置示例，与输入内容无关。',
    dimensions: [{ label: '准确性', detail: '检查关键概念与发生条件是否对应。', score: 72 }, { label: '完整性', detail: '补充失败分支与适用边界。', score: 68 }, { label: '结构表达', detail: '按结论、依据、例子的顺序组织。', score: 75 }],
    reference: REFERENCES[question.id] ?? ['说明结论、依据与边界场景。'],
    followup: '如果这一方案的关键步骤失败，你会如何观察并恢复？', mistakeId,
    status: 'succeeded', error: null,
  };
}
