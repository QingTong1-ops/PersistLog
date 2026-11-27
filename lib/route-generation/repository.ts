import type { GenerationRecord, RouteDraft, RouteGenerationInput, RouteGenerationSnapshot, RoutePreviewInput } from './types';

export interface RouteGenerationRepository {
  create(input: RouteGenerationInput, key: string): Promise<GenerationRecord>;
  generation(requestId: string): Promise<RouteGenerationSnapshot>;
  retry(requestId: string, key: string): Promise<GenerationRecord>;
  draft(draftId: string): Promise<RouteDraft>;
  preview(draftId: string, input: RoutePreviewInput): Promise<RouteDraft>;
  lockStage(draftId: string, stageId: string, locked: boolean, version: number): Promise<RouteDraft>;
  adjustStage(draftId: string, stageId: string, instruction: string, version: number): Promise<RouteDraft>;
  validate(draftId: string, version: number): Promise<RouteDraft>;
  confirm(draftId: string, version: number, key: string): Promise<{ draftId: string; routeId: string; sourceVersion: number }>;
}
