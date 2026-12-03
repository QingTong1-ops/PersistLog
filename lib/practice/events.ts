import { streamSSE } from '@/lib/api/client';

export type LiveReviewEvent = { type: string; [key: string]: unknown };

export async function streamReviewEvents(
  evaluationId: string,
  onEvent: (event: LiveReviewEvent) => void,
  signal?: AbortSignal,
): Promise<void> {
  for await (const event of streamSSE(`/practice/evaluations/${encodeURIComponent(evaluationId)}/events`, signal)) {
    onEvent(event as LiveReviewEvent);
  }
}
