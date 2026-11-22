import { MistakesView } from '@/components/mistakes/mistakes-view';
import type { ErrorTypeFilter, MistakeFilter } from '@/lib/review/types';
export const metadata = { title: '错题与复习' };
export default async function MistakesPage({ searchParams }: { searchParams: Promise<{ knowledge?: string; errorType?: string; page?: string; session?: string; detail?: string }> }) {
  const query = await searchParams;
  const knowledge = (['all', 'network', 'jvm', 'project'].includes(query.knowledge ?? '') ? query.knowledge : 'all') as MistakeFilter;
  const errorType = (['all', 'concept', 'boundary', 'expression'].includes(query.errorType ?? '') ? query.errorType : 'all') as ErrorTypeFilter;
  return <MistakesView knowledge={knowledge} errorType={errorType} page={Math.max(1, Math.floor(Number(query.page) || 1))} sessionId={typeof query.session === 'string' ? query.session : undefined} detailId={typeof query.detail === 'string' ? query.detail : undefined} />;
}
