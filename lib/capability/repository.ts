import type { CapabilityBoard, CapabilityFilter, CapabilityItem, CapabilityEvidence, EvidenceSource } from './types';

export interface CapabilityRepository {
  board(filter: CapabilityFilter): Promise<CapabilityBoard>;
  detail(code: string): Promise<CapabilityItem>;
  evidence(code: string): Promise<CapabilityEvidence[]>;
  source(evidenceId: string): Promise<EvidenceSource>;
}
