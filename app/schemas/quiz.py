from __future__ import annotations

from datetime import date
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

from app.schemas.common import UTCDateTime

QuestionType = Literal[
    "basic",
    "principle",
    "code",
    "system_design",
    "project",
    "scenario",
    "clarification",
]
SourceType = Literal[
    "today_task",
    "mistake",
    "profile",
    "job_target",
    "resume_project",
    "capability",
]


class QuizQuestionDraft(BaseModel):
    model_config = ConfigDict(extra="forbid")

    question_type: QuestionType
    text: str = Field(min_length=1, max_length=2000)
    hint: str | None = Field(default=None, max_length=1000)
    source_type: SourceType
    source_id: str | None = Field(default=None, max_length=36)
    capability_code: str | None = Field(default=None, max_length=100)
    knowledge_point: str | None = Field(default=None, max_length=200)


class QuizGenerationData(BaseModel):
    model_config = ConfigDict(extra="forbid")

    questions: list[QuizQuestionDraft] = Field(min_length=3, max_length=5)


class FeedbackDimension(BaseModel):
    model_config = ConfigDict(extra="forbid")

    score: int = Field(ge=0, le=100)
    reason: str = Field(min_length=1, max_length=1000)
    gaps: list[str] = Field(default_factory=list, max_length=10)


class QuizDimensions(BaseModel):
    model_config = ConfigDict(extra="forbid")

    accuracy: FeedbackDimension
    completeness: FeedbackDimension
    depth: FeedbackDimension
    structure: FeedbackDimension


class QuizFeedbackData(BaseModel):
    model_config = ConfigDict(extra="forbid")

    summary: str = Field(min_length=1, max_length=2000)
    dimensions: QuizDimensions
    strengths: list[str] = Field(default_factory=list, max_length=10)
    gaps: list[str] = Field(default_factory=list, max_length=10)
    reference_points: list[str] = Field(min_length=1, max_length=12)
    followups: list[str] = Field(default_factory=list, max_length=2)


class QuizFeedbackOut(BaseModel):
    score: int
    summary: str
    dimensions: dict[str, Any] = Field(default_factory=dict)
    strengths: list[str] = Field(default_factory=list)
    gaps: list[str] = Field(default_factory=list)
    reference_points: list[str] = Field(default_factory=list)
    followups: list[str] = Field(default_factory=list)


class QuizFollowupOut(BaseModel):
    id: str
    answer_id: str
    order_no: int
    question_text: str
    context: str | None = None
    answer_text: str | None = None
    status: str
    feedback_status: str
    score: int | None = None
    feedback: QuizFeedbackOut | None = None
    mistake_id: str | None = None
    error_code: str | None = None
    created_at: UTCDateTime
    updated_at: UTCDateTime


class QuizAnswerOut(BaseModel):
    id: str
    question_id: str
    version: int
    status: str
    answer_text: str
    elapsed_seconds: int | None = None
    submitted_at: UTCDateTime | None = None
    feedback_status: str
    score: int | None = None
    feedback: QuizFeedbackOut | None = None
    followups: list[QuizFollowupOut] = Field(default_factory=list)
    mistake_id: str | None = None
    error_code: str | None = None
    created_at: UTCDateTime
    updated_at: UTCDateTime


class QuizQuestionOut(BaseModel):
    id: str
    order_no: int
    question_type: str
    question_text: str
    hint: str | None = None
    source_type: str
    source_id: str | None = None
    capability_code: str | None = None
    knowledge_point: str | None = None
    status: str
    answer: QuizAnswerOut | None = None


class QuizProgress(BaseModel):
    answered: int
    total: int
    current_question_id: str | None = None
    completed: bool


class QuizSessionOut(BaseModel):
    id: str
    session_date: date
    sequence_no: int
    status: str
    question_count: int
    timezone: str
    time_limit_seconds: int
    elapsed_seconds: int
    remaining_seconds: int
    started_at: UTCDateTime | None = None
    completed_at: UTCDateTime | None = None
    paused_at: UTCDateTime | None = None
    is_paused: bool
    context: dict[str, Any] = Field(default_factory=dict)
    source_summary: dict[str, Any] = Field(default_factory=dict)
    progress: QuizProgress
    questions: list[QuizQuestionOut] = Field(default_factory=list)
    error_code: str | None = None
    error_detail: str | None = None
    created_at: UTCDateTime
    updated_at: UTCDateTime


class QuizTodayOut(QuizSessionOut):
    pass


class QuizSessionSummary(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    session_date: date
    sequence_no: int
    status: str
    question_count: int
    created_at: UTCDateTime
    updated_at: UTCDateTime


class DraftAnswerRequest(BaseModel):
    answer_text: str = Field(min_length=1, max_length=10000)
    version: int | None = Field(default=None, ge=1)


class SubmitAnswerRequest(BaseModel):
    answer_text: str = Field(min_length=1, max_length=10000)
    elapsed_seconds: int | None = Field(default=None, ge=0, le=86400)
    version: int | None = Field(default=None, ge=1)


class FollowupAnswerRequest(BaseModel):
    answer_text: str = Field(min_length=1, max_length=10000)
    elapsed_seconds: int | None = Field(default=None, ge=0, le=86400)
    version: int | None = Field(default=None, ge=1)


class TimerAction(BaseModel):
    action: Literal["pause", "resume"]


class MistakeOut(BaseModel):
    id: str
    source_type: str
    source_id: str
    question_text: str
    question_type: str
    knowledge_point: str | None = None
    status: str
    created_at: UTCDateTime
