from __future__ import annotations

from datetime import date
from typing import Any, Literal

from pydantic import AliasChoices, BaseModel, ConfigDict, Field, field_validator

from app.schemas.common import UTCDateTime

TaskType = Literal[
    "algorithm",
    "fundamentals",
    "engineering",
    "project",
    "resume",
    "apply",
    "review",
    "interview",
    "reflection",
]


class RouteGenerationInput(BaseModel):
    job_target_id: str | None = None
    target_role: str = Field(min_length=1, max_length=200)
    start_date: date | None = None
    target_date: date | None = None
    daily_minutes: int = Field(default=120, ge=30, le=720)
    weeks: int = Field(default=12, ge=1, le=52)
    focus_areas: list[str] = Field(default_factory=list, max_length=5)
    resume_summary: str | None = Field(default=None, max_length=10000)
    project_summary: str | None = Field(default=None, max_length=10000)
    dilemma: str | None = Field(default=None, max_length=3000)
    assessment_summary: str | None = Field(default=None, max_length=5000)
    intensity: Literal["light", "standard", "intense"] = "standard"

    @field_validator("focus_areas")
    @classmethod
    def _focus_areas(cls, values: list[str]) -> list[str]:
        cleaned = list(
            dict.fromkeys(value.strip() for value in values if value.strip())
        )
        if len(cleaned) > 5:
            raise ValueError("侧重方向最多 5 个")
        if any(len(value) > 50 for value in cleaned):
            raise ValueError("侧重方向不能超过 50 个字符")
        return cleaned


class DiagnosisBasis(BaseModel):
    model_config = ConfigDict(extra="forbid")

    source: Literal[
        "target_role",
        "resume",
        "project",
        "dilemma",
        "assessment",
    ]
    quote: str = Field(min_length=1, max_length=1000)


class DiagnosisData(BaseModel):
    model_config = ConfigDict(extra="forbid")

    summary: str = Field(min_length=1, max_length=2000)
    existing_strengths: list[str] = Field(default_factory=list, max_length=10)
    priority_gaps: list[str] = Field(default_factory=list, max_length=10)
    resume_issues: list[str] = Field(default_factory=list, max_length=10)
    project_issues: list[str] = Field(default_factory=list, max_length=10)
    risks: list[str] = Field(default_factory=list, max_length=10)
    recommendations: list[str] = Field(default_factory=list, max_length=10)
    basis: list[DiagnosisBasis] = Field(default_factory=list, max_length=12)
    needs_more_info: list[str] = Field(default_factory=list, max_length=10)


class DraftTask(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str | None = None
    title: str = Field(min_length=1, max_length=300)
    task_type: TaskType
    priority: Literal["P0", "P1", "P2"] = "P1"
    estimated_minutes: int = Field(ge=15, le=240)
    day_index: int = Field(ge=1, le=7)
    deliverable: str = Field(min_length=1, max_length=1000)
    acceptance_criteria: str = Field(min_length=1, max_length=2000)
    capability_tags: list[str] = Field(default_factory=list, max_length=6)
    resources: list[str] = Field(default_factory=list, max_length=10)


class DraftWeek(BaseModel):
    model_config = ConfigDict(extra="forbid")

    week_no: int = Field(ge=1, le=52)
    focus: str | None = Field(default=None, max_length=500)
    milestone: str = Field(min_length=1, max_length=1000)
    tasks: list[DraftTask] = Field(min_length=1, max_length=8)


class DraftStage(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str | None = None
    name: str = Field(min_length=1, max_length=200)
    objective: str | None = Field(default=None, max_length=2000)
    weight: float = Field(default=1.0, ge=0.0, le=100.0)
    start_week: int = Field(ge=1, le=52)
    end_week: int = Field(ge=1, le=52)
    weeks: list[DraftWeek] = Field(min_length=1)
    locked: bool = False


class DraftStructure(BaseModel):
    model_config = ConfigDict(extra="forbid")

    title: str = Field(min_length=1, max_length=200)
    summary: str = Field(min_length=1, max_length=3000)
    stages: list[DraftStage] = Field(min_length=1, max_length=8)


class RouteGenerationData(BaseModel):
    model_config = ConfigDict(extra="forbid")

    diagnosis: DiagnosisData
    draft: DraftStructure
    assumptions: list[str] = Field(default_factory=list, max_length=10)
    warnings: list[str] = Field(default_factory=list, max_length=10)


class RouteStageAdjustmentData(BaseModel):
    model_config = ConfigDict(extra="forbid")

    stage: DraftStage
    summary: str = Field(min_length=1, max_length=1000)
    warnings: list[str] = Field(default_factory=list, max_length=10)


class CapacityIssue(BaseModel):
    code: str
    message: str
    severity: Literal["error", "warning"] = "error"
    stage_id: str | None = None


class RouteCapacityOut(BaseModel):
    weeks: int
    daily_minutes: int
    effective_capacity_ratio: float
    total_capacity_minutes: int
    total_planned_minutes: int
    remaining_minutes: int
    utilization: float
    max_daily_minutes: int
    over_capacity_minutes: int
    effective_capacity_hours: float
    planned_hours: float
    target_date: date | None = None
    target_date_conflict: bool = False
    confirmable: bool
    issues: list[CapacityIssue] = Field(default_factory=list)
    daily_overages: list[dict[str, Any]] = Field(default_factory=list)


class RouteDiagnosisOut(BaseModel):
    id: str
    request_id: str
    summary: str
    existing_strengths: list[str] = Field(default_factory=list)
    priority_gaps: list[str] = Field(default_factory=list)
    resume_issues: list[str] = Field(default_factory=list)
    project_issues: list[str] = Field(default_factory=list)
    risks: list[str] = Field(default_factory=list)
    recommendations: list[str] = Field(default_factory=list)
    basis: list[DiagnosisBasis] = Field(default_factory=list)
    needs_more_info: list[str] = Field(default_factory=list)
    assumptions: list[str] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
    model: str | None = None
    ai_run_id: str | None = None
    created_at: UTCDateTime


class RouteDraftVersionSummary(BaseModel):
    version: int
    adjustment_type: str
    adjustment_summary: str | None = None
    capacity: RouteCapacityOut
    created_at: UTCDateTime


class RouteDraftOut(BaseModel):
    id: str
    request_id: str
    diagnosis_id: str | None = None
    title: str
    summary: str | None = None
    status: str
    version: int
    input: RouteGenerationInput
    diagnosis: RouteDiagnosisOut | None = None
    structure: DraftStructure
    capacity: RouteCapacityOut
    issues: list[CapacityIssue] = Field(default_factory=list)
    confirmable: bool
    stage_count: int
    week_count: int
    task_count: int
    confirmed_route_id: str | None = None
    confirmed_at: UTCDateTime | None = None
    created_at: UTCDateTime
    updated_at: UTCDateTime


class RouteGenerationCreateResponse(BaseModel):
    request_id: str
    job_id: str
    status: str


class RouteGenerationOut(BaseModel):
    request_id: str
    status: str
    job_id: str | None = None
    input_summary: dict[str, Any] = Field(default_factory=dict)
    diagnosis: RouteDiagnosisOut | None = None
    draft_id: str | None = None
    error_code: str | None = None
    error_detail: str | None = None
    created_at: UTCDateTime
    updated_at: UTCDateTime


class PreviewRequest(BaseModel):
    version: int = Field(ge=1)
    daily_minutes: int | None = Field(default=None, ge=30, le=720)
    weeks: int | None = Field(default=None, ge=1, le=52)
    target_date: date | None = None
    intensity: Literal["light", "standard", "intense"] | None = None
    focus_areas: list[str] | None = Field(default=None, max_length=5)


class StageLockRequest(BaseModel):
    version: int = Field(ge=1)
    locked: bool


class StageAdjustRequest(BaseModel):
    version: int = Field(ge=1)
    instruction: str = Field(min_length=1, max_length=2000)


class RouteDraftAdjustmentOut(BaseModel):
    adjustment_id: str
    draft: RouteDraftOut


class RouteValidateOut(BaseModel):
    draft_id: str
    version: int
    confirmable: bool
    capacity: RouteCapacityOut
    issues: list[CapacityIssue] = Field(default_factory=list)
    impact_summary: str


class RouteConfirmRequest(BaseModel):
    version: int = Field(ge=1)
    confirmation_id: str | None = Field(default=None, max_length=64)


class RouteConfirmOut(BaseModel):
    draft_id: str
    route_id: str
    route_status: str
    source_version: int
    created_at: UTCDateTime


class RouteDraftSummary(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    title: str
    status: str
    current_version: int = Field(
        validation_alias=AliasChoices("current_version", "version")
    )
    created_at: UTCDateTime
    updated_at: UTCDateTime
