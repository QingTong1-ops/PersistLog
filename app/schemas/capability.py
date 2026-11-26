from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field

from app.schemas.common import UTCDateTime

EvidenceSourceType = Literal[
    "code_review",
    "quiz_answer",
    "engineering_task",
    "self_assessment",
    "external_assessment",
]


class CapabilityDefinitionOut(BaseModel):
    code: str
    name: str
    description: str | None = None
    sort_order: int


class CapabilityItemOut(BaseModel):
    code: str
    name: str
    description: str | None = None
    weight: float
    target_level: int
    score: float | None = None
    assessed: bool
    confidence: float
    evidence_count: int
    effective_evidence_count: int
    reason: str | None = None
    next_action: str | None = None


class CapabilityBoardOut(BaseModel):
    route_id: str | None = None
    route_version: int | None = None
    job_target_id: str | None = None
    job_target_title: str | None = None
    readiness: float | None = None
    coverage: float
    assessed_count: int
    total_count: int
    evidence_count: int
    all_evidence_count: int
    last_evaluated_at: UTCDateTime | None = None
    rule_version: str
    low_confidence: bool
    computed_at: UTCDateTime
    capabilities: list[CapabilityItemOut] = Field(default_factory=list)


class CapabilityDetailOut(BaseModel):
    code: str
    name: str
    description: str | None = None
    weight: float
    target_level: int
    score: float | None = None
    assessed: bool
    confidence: float
    evidence_count: int
    reason: str | None = None
    next_action: str | None = None
    rule_version: str
    computed_at: UTCDateTime


class CapabilityEvidenceOut(BaseModel):
    id: str
    capability_code: str
    source_type: str
    source_id: str
    source_version: str
    summary: str
    score: int
    base_weight: float
    age_days: float
    decay_factor: float
    effective_weight: float
    valid: bool
    invalid_reason: str | None = None
    occurred_at: UTCDateTime


class CapabilityEvidenceListOut(BaseModel):
    items: list[CapabilityEvidenceOut]
    total: int
    limit: int
    offset: int


class EvidenceSourceOut(BaseModel):
    evidence_id: str
    capability_code: str
    source_type: str
    source_id: str
    source_version: str
    summary: str
    available: bool
    reason: str | None = None
    content: dict[str, Any] = Field(default_factory=dict)


class SelfAssessmentRequest(BaseModel):
    capability_code: str = Field(min_length=1, max_length=64)
    score: int = Field(ge=0, le=100)
    source_type: Literal["self_assessment", "external_assessment"] = "self_assessment"
    source_note: str = Field(min_length=1, max_length=1000)
    occurred_at: UTCDateTime | None = None


class RecalculateRequest(BaseModel):
    route_id: str | None = None
    reason: str | None = Field(default=None, max_length=500)


class RecalculateOut(BaseModel):
    snapshot_id: str
    route_id: str | None = None
    route_version: int | None = None
    readiness: float | None = None
    coverage: float
    assessed_count: int
    total_count: int
    evidence_count: int
    all_evidence_count: int
    rule_version: str
    computed_at: UTCDateTime


class IntegrationLinkOut(BaseModel):
    key: str
    name: str
    url: str
    description: str | None = None
