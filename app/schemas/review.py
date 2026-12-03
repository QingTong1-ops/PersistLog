from __future__ import annotations

from datetime import date
from typing import Any, Literal

from pydantic import BaseModel, Field

from app.schemas.common import UTCDateTime

ReviewResult = Literal["wrong", "unsure", "certain"]


class KnowledgePointOut(BaseModel):
    id: str
    name: str


class MistakeSummary(BaseModel):
    id: str
    source_type: str
    source_id: str
    question_text: str
    question_type: str
    knowledge_points: list[KnowledgePointOut] = Field(default_factory=list)
    stage: int
    state: str
    next_due_date: date | None = None
    review_count: int
    correct_count: int
    original_answer_summary: str
    reference_points: list[str] = Field(default_factory=list)


class ReviewAttemptOut(BaseModel):
    id: str
    result: str
    old_stage: int
    new_stage: int
    old_due_date: date | None = None
    new_due_date: date | None = None
    settings_version: int
    timezone: str
    scheduled_reason: str
    answer_text: str | None = None
    created_at: UTCDateTime


class MistakeOut(BaseModel):
    id: str
    source_type: str
    source_id: str
    question_text: str
    question_type: str
    knowledge_points: list[KnowledgePointOut] = Field(default_factory=list)
    stage: int
    state: str
    next_due_date: date | None = None
    review_count: int
    correct_count: int
    original_answer: str
    reference_points: list[str] = Field(default_factory=list)
    feedback: dict[str, Any] = Field(default_factory=dict)
    history: list[ReviewAttemptOut] = Field(default_factory=list)
    created_at: UTCDateTime
    updated_at: UTCDateTime


class ReviewSettingsOut(BaseModel):
    intervals: list[int]
    daily_limit: int
    capacity_percent: int
    due_priority: str
    version: int
    is_default: bool
    affected_mistakes: int = 0
    clamped_mistakes: int = 0
    updated_at: UTCDateTime


class ReviewResetRequest(BaseModel):
    version: int = Field(ge=1)


class ReviewSettingsUpdate(BaseModel):
    intervals: list[int] = Field(min_length=1, max_length=10)
    daily_limit: int = Field(ge=1, le=100)
    capacity_percent: int = Field(ge=1, le=100)
    due_priority: Literal["due_first", "alternate"] = "due_first"
    version: int = Field(ge=1)


class ReviewPreviewRequest(BaseModel):
    intervals: list[int] = Field(min_length=1, max_length=10)
    daily_limit: int = Field(ge=1, le=100)
    capacity_percent: int = Field(ge=1, le=100)
    due_priority: Literal["due_first", "alternate"] = "due_first"
    preview_date: date | None = None


class ReviewTimelinePoint(BaseModel):
    stage: int
    interval_days: int
    label: str


class ReviewPreviewOut(BaseModel):
    timeline: list[ReviewTimelinePoint]
    projected_daily_limit: int
    projected_capacity_minutes: int
    projected_selectable: int
    affected_mistakes: int
    clamped_mistakes: int
    preview_date: date


class ReviewQuotaOut(BaseModel):
    due_total: int
    selectable: int
    deferred: int
    daily_limit: int
    capacity_percent: int
    available_minutes: int
    capacity_minutes: int
    per_question_minutes: int
    deferred_reasons: list[str] = Field(default_factory=list)


class ReviewAttemptSummary(BaseModel):
    id: str
    result: str
    old_stage: int
    new_stage: int
    old_due_date: date | None = None
    new_due_date: date | None = None
    scheduled_reason: str
    created_at: UTCDateTime


class ReviewItemOut(BaseModel):
    id: str
    order_no: int
    status: str
    mistake: MistakeSummary
    selected_due_date: date | None = None
    quota_reason: str | None = None
    revealed: bool
    revealed_at: UTCDateTime | None = None
    original_answer: str | None = None
    reference_points: list[str] = Field(default_factory=list)
    feedback: dict[str, Any] = Field(default_factory=dict)
    answer_text: str | None = None
    answer_version: int
    draft_saved_at: UTCDateTime | None = None
    attempt: ReviewAttemptSummary | None = None
    can_submit: bool


class ReviewSessionOut(BaseModel):
    id: str
    session_date: date
    status: str
    filter: dict[str, Any] = Field(default_factory=dict)
    settings_version: int
    selected_count: int
    completed_count: int
    quota: ReviewQuotaOut
    current_item_id: str | None = None
    items: list[ReviewItemOut] = Field(default_factory=list)
    created_at: UTCDateTime
    updated_at: UTCDateTime


class ReviewStartRequest(BaseModel):
    knowledge_point_id: str | None = None
    question_type: str | None = None
    due_only: bool = True


class ReviewDraftRequest(BaseModel):
    answer_text: str = Field(min_length=1, max_length=10000)
    version: int | None = Field(default=None, ge=0)


class ReviewResultRequest(BaseModel):
    result: ReviewResult
    answer_text: str | None = Field(default=None, max_length=10000)
    version: int | None = Field(default=None, ge=0)
    elapsed_seconds: int | None = Field(default=None, ge=0, le=86400)


class ReviewResultOut(BaseModel):
    item: ReviewItemOut
    attempt: ReviewAttemptSummary
    next_item_id: str | None = None
    completed: int
    total: int


class ReviewOverviewOut(BaseModel):
    date: date
    due_total: int
    selectable: int
    completed: int
    remaining: int
    quota: ReviewQuotaOut
    settings_version: int
    intervals: list[int]
    active_session_id: str | None = None
    knowledge_points: list[KnowledgePointOut] = Field(default_factory=list)
    question_types: list[str] = Field(default_factory=list)


class MistakeListOut(BaseModel):
    items: list[MistakeSummary]
    total: int
    limit: int
    offset: int
