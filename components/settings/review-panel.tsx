"use client";
import Link from 'next/link';
import { IS_MOCK } from '@/lib/config/data-source';
import styles from '@/components/learning/learning.module.css';

export function ReviewPanel() {
  return <section className={styles.card}><h2>{IS_MOCK ? '复习设置尚未开放' : '复习设置接口待接入'}</h2><p>{IS_MOCK ? '间隔、配额与调度预览将在 P3-05 交付。这里不会修改你的档案或每日容量。' : '当前不读取、预览或保存复习设置，也不显示演示配置。'}</p><Link href="/quiz">返回每日提问</Link></section>;
}
