import { QuizView } from '@/components/quiz/quiz-view';
export const metadata = { title: '每日提问' };
export default async function QuizPage({ searchParams }: { searchParams: Promise<{ session?: string; question?: string }> }) {
  const query = await searchParams;
  return <QuizView sessionId={typeof query.session === 'string' ? query.session : undefined} questionId={typeof query.question === 'string' ? query.question : undefined} />;
}
