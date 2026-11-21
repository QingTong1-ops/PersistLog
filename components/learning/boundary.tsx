"use client";
import Link from 'next/link';
import { PageHeader } from '@/components/ui';
import { IS_MOCK } from '@/lib/config/data-source';
import styles from './learning.module.css';

export function LearningBoundary({ title, liveAvailable = false, children }: { title: string; liveAvailable?: boolean; children: React.ReactNode }) {
  if (!IS_MOCK && !liveAvailable) return <div className="view"><div className={styles.page}><PageHeader title={title} description="此功能尚未开放真实数据访问。" /><section className={styles.card}><h2>{title}接口待接入</h2><p>当前为 Live 模式，不会发送请求或显示演示结果。</p><Link href="/today">返回今日计划</Link></section></div></div>;
  return <>{children}</>;
}
export function PlannedLearningPage({ title, task, back = '/quiz' }: { title: string; task: string; back?: string }) {
  return <LearningBoundary title={title}><div className="view"><div className={styles.page}><PageHeader title={title} description="此模块将在后续检查点交付。" /><section className={styles.card}><h2>{title}尚未开放</h2><p>已预留页面入口，{task} 的交互仍待开发。当前不创建记录、不安排复习，也不修改已有路线。</p><Link href={back}>返回{back === '/routes' ? '学习路线' : '每日提问'}</Link></section></div></div></LearningBoundary>;
}
