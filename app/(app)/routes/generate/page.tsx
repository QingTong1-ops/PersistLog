import { RouteGenerationView } from '@/components/routes/generate/route-generation-view';
export const metadata = { title: '诊断与路线生成' };
export default async function GenerateRoutePage({ searchParams }: { searchParams: Promise<{ request?: string; draft?: string }> }) {
  const query = await searchParams;
  return <RouteGenerationView requestId={typeof query.request === 'string' ? query.request : undefined} draftId={typeof query.draft === 'string' ? query.draft : undefined} />;
}
