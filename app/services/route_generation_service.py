from __future__ import annotations

import copy
import logging
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from uuid import uuid4
from zoneinfo import ZoneInfo

from sqlalchemy import select
from sqlalchemy.orm import Session
from sqlalchemy.orm.attributes import flag_modified

from app.ai.harness import AIGateway
from app.ai.tasks.route_generation import (
    build_route_generation_spec,
    build_stage_adjustment_spec,
    get_route_generation_provider,
)
from app.core.errors import AppError
from app.models.route import Route, RouteStage, RouteWeek, Task
from app.models.route_generation import (
    RouteDiagnosis,
    RouteDraft,
    RouteDraftAdjustment,
    RouteDraftVersion,
    RouteGenerationRequest,
)
from app.models.system import Job
from app.models.user import User
from app.schemas.route_generation import (
    CapacityIssue,
    DiagnosisBasis,
    DraftStructure,
    PreviewRequest,
    RouteCapacityOut,
    RouteConfirmOut,
    RouteDiagnosisOut,
    RouteDraftAdjustmentOut,
    RouteDraftOut,
    RouteDraftVersionSummary,
    RouteGenerationCreateResponse,
    RouteGenerationData,
    RouteGenerationInput,
    RouteGenerationOut,
    RouteValidateOut,
    StageAdjustRequest,
    StageLockRequest,
)
from app.services import consent_service, job_target_service, route_service

logger = logging.getLogger(__name__)

EFFECTIVE_CAPACITY_RATIO = 0.8
GENERATION_STALE_AFTER = timedelta(minutes=15)


def _naive_utcnow() -> datetime:
    return datetime.now(UTC).replace(tzinfo=None)


def _today(user: User) -> date:
    return datetime.now(ZoneInfo(user.timezone)).date()


def _steps() -> list[dict]:
    return [
        {"order": 1, "name": "准备背景与目标", "status": "pending"},
        {"order": 2, "name": "生成诊断与路线草案", "status": "pending"},
        {"order": 3, "name": "校验结构与容量", "status": "pending"},
        {"order": 4, "name": "保存草案", "status": "pending"},
    ]


def _set_job_step(
    job: Job,
    order: int,
    status: str,
    *,
    stage: str,
    progress: str,
    detail: str | None = None,
) -> None:
    steps = copy.deepcopy(list(job.steps_json or _steps()))
    for item in steps:
        if item.get("order") == order:
            item["status"] = status
            if detail:
                item["detail"] = detail
            break
    job.steps_json = steps
    flag_modified(job, "steps_json")
    job.stage = stage
    job.progress = Decimal(progress)


def _summary(input_data: dict) -> dict:
    return {
        "target_role": input_data.get("target_role"),
        "start_date": input_data.get("start_date"),
        "target_date": input_data.get("target_date"),
        "weeks": input_data.get("weeks"),
        "daily_minutes": input_data.get("daily_minutes"),
        "intensity": input_data.get("intensity"),
        "has_resume": bool(input_data.get("resume_summary")),
        "has_project": bool(input_data.get("project_summary")),
        "has_dilemma": bool(input_data.get("dilemma")),
        "has_assessment": bool(input_data.get("assessment_summary")),
    }


def _diagnosis_out(diagnosis: RouteDiagnosis | None) -> RouteDiagnosisOut | None:
    if diagnosis is None:
        return None
    return RouteDiagnosisOut(
        id=diagnosis.id,
        request_id=diagnosis.request_id,
        summary=diagnosis.summary or "",
        existing_strengths=list(diagnosis.existing_strengths_json or []),
        priority_gaps=list(diagnosis.priority_gaps_json or []),
        resume_issues=list(diagnosis.resume_issues_json or []),
        project_issues=list(diagnosis.project_issues_json or []),
        risks=list(diagnosis.risks_json or []),
        recommendations=list(diagnosis.recommendations_json or []),
        basis=[DiagnosisBasis.model_validate(item) for item in diagnosis.basis_json or []],
        needs_more_info=list(diagnosis.needs_more_info_json or []),
        assumptions=list(diagnosis.assumptions_json or []),
        warnings=list(diagnosis.warnings_json or []),
        model=diagnosis.model,
        ai_run_id=diagnosis.ai_run_id,
        created_at=diagnosis.created_at,
    )


def _draft_or_404(db: Session, user: User, draft_id: str) -> RouteDraft:
    draft = db.scalar(
        select(RouteDraft).where(
            RouteDraft.id == draft_id,
            RouteDraft.user_id == user.id,
        )
    )
    if draft is None:
        raise AppError("ROUTE_DRAFT_NOT_FOUND", "路线草案不存在", status_code=404)
    return draft


def _draft_for_update(db: Session, user: User, draft_id: str) -> RouteDraft:
    draft = db.scalar(
        select(RouteDraft)
        .where(
            RouteDraft.id == draft_id,
            RouteDraft.user_id == user.id,
        )
        .with_for_update()
    )
    if draft is None:
        raise AppError("ROUTE_DRAFT_NOT_FOUND", "路线草案不存在", status_code=404)
    return draft


def _request_or_404(
    db: Session, user: User, request_id: str
) -> RouteGenerationRequest:
    request = db.scalar(
        select(RouteGenerationRequest).where(
            RouteGenerationRequest.id == request_id,
            RouteGenerationRequest.user_id == user.id,
        )
    )
    if request is None:
        raise AppError("ROUTE_GENERATION_NOT_FOUND", "生成任务不存在", status_code=404)
    return request


def _normalize_structure(data: RouteGenerationData) -> dict:
    structure = data.draft.model_dump(mode="json")
    for stage in structure["stages"]:
        # IDs are server-owned; never trust an AI-provided identifier.
        stage["id"] = str(uuid4())
        stage["locked"] = False
        for week in stage["weeks"]:
            for task in week["tasks"]:
                task["id"] = str(uuid4())
    return structure


def _structure_week_end(structure: dict) -> int:
    stages = structure.get("stages") or []
    return max((int(stage.get("end_week") or 0) for stage in stages), default=0)


def compute_capacity(
    structure: dict,
    input_data: dict,
    *,
    start_date: date,
) -> RouteCapacityOut:
    weeks = int(input_data.get("weeks") or 0)
    daily_minutes = int(input_data.get("daily_minutes") or 0)
    capacity = int(round(weeks * 7 * daily_minutes * EFFECTIVE_CAPACITY_RATIO))
    total = 0
    daily: dict[tuple[int, int], int] = {}
    issues: list[CapacityIssue] = []
    for stage in structure.get("stages") or []:
        for week in stage.get("weeks") or []:
            week_no = int(week.get("week_no") or 0)
            tasks = week.get("tasks") or []
            if not any(task.get("task_type") == "review" for task in tasks):
                issues.append(
                    CapacityIssue(
                        code="WEEKLY_REVIEW_MISSING",
                        message=f"第 {week_no} 周没有复盘/缓冲任务",
                        severity="warning",
                        stage_id=stage.get("id"),
                    )
                )
            for task in tasks:
                minutes = int(task.get("estimated_minutes") or 0)
                total += minutes
                key = (week_no, int(task.get("day_index") or 0))
                daily[key] = daily.get(key, 0) + minutes

    overages = [
        {
            "week_no": key[0],
            "day_index": key[1],
            "planned_minutes": minutes,
            "limit_minutes": daily_minutes,
        }
        for key, minutes in sorted(daily.items())
        if minutes > daily_minutes
    ]
    for item in overages:
        issues.append(
            CapacityIssue(
                code="DAILY_CAPACITY_EXCEEDED",
                message=(
                    f"第 {item['week_no']} 周第 {item['day_index']} 天"
                    f"安排 {item['planned_minutes']} 分钟，超过每日 {daily_minutes} 分钟"
                ),
            )
        )

    if total > capacity:
        issues.append(
            CapacityIssue(
                code="CAPACITY_EXCEEDED",
                message=(
                    f"总工作量 {total} 分钟，超过 80% 有效容量 {capacity} 分钟"
                ),
            )
        )
    if not structure.get("stages"):
        issues.append(
            CapacityIssue(code="DRAFT_EMPTY", message="草案没有阶段")
        )
    if _structure_week_end(structure) > weeks:
        issues.append(
            CapacityIssue(
                code="DRAFT_WEEKS_OVERFLOW",
                message="草案周数超过当前周期",
            )
        )

    target_date = input_data.get("target_date")
    target_conflict = False
    if target_date:
        target = date.fromisoformat(str(target_date))
        draft_end = start_date + timedelta(days=weeks * 7 - 1)
        if draft_end > target:
            target_conflict = True
            issues.append(
                CapacityIssue(
                    code="TARGET_DATE_CONFLICT",
                    message=(
                        f"按当前周期计划结束于 {draft_end}，晚于目标日期 {target}"
                    ),
                )
            )

    max_daily = max(daily.values(), default=0)
    over_capacity = max(total - capacity, 0)
    return RouteCapacityOut(
        weeks=weeks,
        daily_minutes=daily_minutes,
        effective_capacity_ratio=EFFECTIVE_CAPACITY_RATIO,
        total_capacity_minutes=capacity,
        total_planned_minutes=total,
        remaining_minutes=capacity - total,
        utilization=(round(total / capacity, 4) if capacity else 0.0),
        max_daily_minutes=max_daily,
        over_capacity_minutes=over_capacity,
        effective_capacity_hours=round(capacity / 60, 2),
        planned_hours=round(total / 60, 2),
        target_date=target_date,
        target_date_conflict=target_conflict,
        confirmable=not any(issue.severity == "error" for issue in issues),
        issues=issues,
        daily_overages=overages,
    )


def _draft_out(
    db: Session,
    draft: RouteDraft,
) -> RouteDraftOut:
    diagnosis = _diagnosis_out(db.get(RouteDiagnosis, draft.diagnosis_id)) if draft.diagnosis_id else None
    structure = DraftStructure.model_validate(draft.structure_json)
    capacity = RouteCapacityOut.model_validate(draft.capacity_json)
    stage_count = len(structure.stages)
    week_count = sum(len(stage.weeks) for stage in structure.stages)
    task_count = sum(
        len(week.tasks) for stage in structure.stages for week in stage.weeks
    )
    return RouteDraftOut(
        id=draft.id,
        request_id=draft.request_id,
        diagnosis_id=draft.diagnosis_id,
        title=draft.title,
        summary=draft.summary,
        status=draft.status,
        version=draft.current_version,
        input=RouteGenerationInput.model_validate(draft.input_json),
        diagnosis=diagnosis,
        structure=structure,
        capacity=capacity,
        issues=list(capacity.issues),
        confirmable=capacity.confirmable and draft.status == "draft",
        stage_count=stage_count,
        week_count=week_count,
        task_count=task_count,
        confirmed_route_id=draft.confirmed_route_id,
        confirmed_at=draft.confirmed_at,
        created_at=draft.created_at,
        updated_at=draft.updated_at,
    )


def _add_version(
    db: Session,
    draft: RouteDraft,
    *,
    structure: dict,
    input_data: dict,
    capacity: RouteCapacityOut,
    adjustment_type: str,
    adjustment_summary: str | None = None,
) -> None:
    db.add(
        RouteDraftVersion(
            draft_id=draft.id,
            version_no=draft.current_version + 1,
            structure_json=structure,
            input_json=input_data,
            capacity_json=capacity.model_dump(mode="json"),
            issues_json=[item.model_dump(mode="json") for item in capacity.issues],
            adjustment_type=adjustment_type,
            adjustment_summary=adjustment_summary,
        )
    )
    draft.current_version += 1
    draft.structure_json = structure
    draft.input_json = input_data
    draft.capacity_json = capacity.model_dump(mode="json")
    draft.issues_json = [item.model_dump(mode="json") for item in capacity.issues]


def _enqueue(db: Session, job: Job, request: RouteGenerationRequest) -> None:
    from app.worker.celery_app import celery_app

    if celery_app.conf.task_always_eager:
        process_generation(db, request.id, job.id)
        return
    from app.worker.tasks import route_generation_tasks

    try:
        route_generation_tasks.process_route_generation_task.delay(job.id, request.id)
    except Exception:  # noqa: BLE001
        logger.warning("route generation broker unavailable, processing inline", exc_info=True)
        process_generation(db, request.id, job.id)


def create_generation(
    db: Session,
    user: User,
    payload: RouteGenerationInput,
) -> RouteGenerationCreateResponse:
    consent_service.require_consent(db, user, "ai_route_generation")
    if payload.job_target_id:
        target = job_target_service.get_job_target(
            db, user, payload.job_target_id
        )
    else:
        target = job_target_service.resolve_default(db, user)

    start_date = payload.start_date or _today(user)
    if payload.target_date and payload.target_date < start_date:
        raise AppError(
            "TARGET_DATE_CONFLICT",
            "目标日期不能早于开始日期",
            status_code=422,
        )
    input_data = payload.model_dump(mode="json")
    input_data["start_date"] = start_date.isoformat()
    input_data["job_target_id"] = target.id
    request = RouteGenerationRequest(
        user_id=user.id,
        job_target_id=target.id,
        status="queued",
        input_json=input_data,
        summary_json=_summary(input_data),
    )
    db.add(request)
    db.flush()
    job = Job(
        user_id=user.id,
        job_type="route_generation",
        status="queued",
        stage="queued",
        steps_json=_steps(),
        progress=Decimal("0.05"),
        attempt=1,
        max_attempts=2,
        retryable=True,
        result_ref=f"route_generation:{request.id}",
    )
    db.add(job)
    db.flush()
    request.job_id = job.id
    db.commit()
    db.refresh(request)
    db.refresh(job)
    _enqueue(db, job, request)
    db.refresh(request)
    return RouteGenerationCreateResponse(
        request_id=request.id,
        job_id=job.id,
        status=request.status,
    )


def get_generation(
    db: Session,
    user: User,
    request_id: str,
) -> RouteGenerationOut:
    request = _request_or_404(db, user, request_id)
    diagnosis = (
        _diagnosis_out(db.get(RouteDiagnosis, request.diagnosis_id))
        if request.diagnosis_id
        else None
    )
    return RouteGenerationOut(
        request_id=request.id,
        status=request.status,
        job_id=request.job_id,
        input_summary=dict(request.summary_json or {}),
        diagnosis=diagnosis,
        draft_id=request.draft_id,
        error_code=request.error_code,
        error_detail=request.error_detail,
        created_at=request.created_at,
        updated_at=request.updated_at,
    )


def retry_generation(
    db: Session,
    user: User,
    request_id: str,
) -> RouteGenerationCreateResponse:
    request = db.scalar(
        select(RouteGenerationRequest)
        .where(
            RouteGenerationRequest.id == request_id,
            RouteGenerationRequest.user_id == user.id,
        )
        .with_for_update()
    )
    if request is None:
        raise AppError("ROUTE_GENERATION_NOT_FOUND", "生成任务不存在", status_code=404)
    if request.status == "running":
        if request.updated_at > _naive_utcnow() - GENERATION_STALE_AFTER:
            raise AppError(
                "ROUTE_GENERATION_IN_PROGRESS",
                "路线生成仍在处理中",
                status_code=409,
                details={"job_id": request.job_id},
                retryable=True,
            )
        if request.job_id:
            stale_job = db.get(Job, request.job_id)
            if stale_job is not None:
                stale_job.status = "failed"
                stale_job.retryable = True
                stale_job.error_json = {
                    "code": "ROUTE_GENERATION_TIMEOUT",
                    "message": "生成超过 15 分钟未完成",
                }
        request.status = "failed"
        request.error_code = "ROUTE_GENERATION_TIMEOUT"
        request.error_detail = "生成超过 15 分钟未完成，已允许重试"
        db.commit()
        db.refresh(request)
    if request.status not in {"failed", "needs_review"}:
        raise AppError(
            "ROUTE_GENERATION_NOT_RETRYABLE",
            "当前生成任务不可重试",
            status_code=409,
        )
    consent_service.require_consent(db, user, "ai_route_generation")
    job = Job(
        user_id=user.id,
        job_type="route_generation",
        status="queued",
        stage="queued",
        steps_json=_steps(),
        progress=Decimal("0.05"),
        attempt=1,
        max_attempts=2,
        retryable=True,
        result_ref=f"route_generation:{request.id}",
    )
    db.add(job)
    db.flush()
    request.job_id = job.id
    request.status = "queued"
    request.error_code = None
    request.error_detail = None
    db.commit()
    db.refresh(request)
    _enqueue(db, job, request)
    db.refresh(request)
    return RouteGenerationCreateResponse(
        request_id=request.id,
        job_id=job.id,
        status=request.status,
    )


def process_generation(
    db: Session,
    request_id: str,
    job_id: str,
) -> None:
    request = db.scalar(
        select(RouteGenerationRequest)
        .where(RouteGenerationRequest.id == request_id)
        .with_for_update()
    )
    job = db.get(Job, job_id)
    if request is None or job is None or request.status != "queued":
        db.rollback()
        return
    user = db.get(User, request.user_id)
    if user is None:
        _fail_request(db, request, job, "USER_NOT_FOUND", "用户不存在", False)
        return

    request.status = "running"
    job.status = "running"
    job.started_at = _naive_utcnow()
    _set_job_step(
        job,
        1,
        "succeeded",
        stage="preparing",
        progress="0.15",
        detail="已保存背景与目标",
    )
    _set_job_step(
        job,
        2,
        "running",
        stage="generating",
        progress="0.40",
        detail="正在生成诊断与草案",
    )
    db.commit()

    provider = get_route_generation_provider()
    try:
        result = AIGateway(provider, db).run(
            build_route_generation_spec(),
            {"input": request.input_json},
            user=user,
        )
    except AppError as exc:
        _fail_request(db, request, job, exc.code, exc.message, exc.retryable)
        return
    except Exception as exc:  # noqa: BLE001
        logger.exception("unexpected route generation failure")
        _fail_request(
            db,
            request,
            job,
            "ROUTE_GENERATION_FAILED",
            f"路线生成内部错误: {type(exc).__name__}",
            True,
        )
        return

    if result.needs_review:
        request.status = "needs_review"
        request.error_code = "AI_OUTPUT_NEEDS_REVIEW"
        request.error_detail = "AI 输出需要人工复核，未写入草案"
        job.status = "succeeded"
        job.retryable = True
        job.finished_at = _naive_utcnow()
        _set_job_step(
            job,
            2,
            "succeeded",
            stage="completed",
            progress="1.00",
            detail="输出需人工复核",
        )
        db.commit()
        return

    data: RouteGenerationData = result.data
    structure = _normalize_structure(data)
    input_data = dict(request.input_json)
    start = date.fromisoformat(input_data["start_date"])
    capacity = compute_capacity(structure, input_data, start_date=start)

    diagnosis = RouteDiagnosis(
        user_id=user.id,
        request_id=request.id,
        summary=data.diagnosis.summary,
        existing_strengths_json=list(data.diagnosis.existing_strengths),
        priority_gaps_json=list(data.diagnosis.priority_gaps),
        resume_issues_json=list(data.diagnosis.resume_issues),
        project_issues_json=list(data.diagnosis.project_issues),
        risks_json=list(data.diagnosis.risks),
        recommendations_json=list(data.diagnosis.recommendations),
        basis_json=[
            item.model_dump(mode="json") for item in data.diagnosis.basis
        ],
        needs_more_info_json=list(data.diagnosis.needs_more_info),
        assumptions_json=list(data.assumptions),
        warnings_json=list(data.warnings),
        model=provider.model or None,
        ai_run_id=result.ai_run_id,
    )
    db.add(diagnosis)
    db.flush()

    draft = RouteDraft(
        user_id=user.id,
        request_id=request.id,
        job_target_id=request.job_target_id,
        diagnosis_id=diagnosis.id,
        title=data.draft.title,
        summary=data.draft.summary,
        status="draft",
        current_version=1,
        structure_json=structure,
        input_json=input_data,
        capacity_json=capacity.model_dump(mode="json"),
        issues_json=[item.model_dump(mode="json") for item in capacity.issues],
    )
    db.add(draft)
    db.flush()
    db.add(
        RouteDraftVersion(
            draft_id=draft.id,
            version_no=1,
            structure_json=structure,
            input_json=input_data,
            capacity_json=capacity.model_dump(mode="json"),
            issues_json=[item.model_dump(mode="json") for item in capacity.issues],
            adjustment_type="generated",
            adjustment_summary="AI 初始生成",
        )
    )
    request.diagnosis_id = diagnosis.id
    request.draft_id = draft.id
    request.status = "succeeded"
    request.error_code = None
    request.error_detail = None
    job.status = "succeeded"
    job.retryable = False
    job.finished_at = _naive_utcnow()
    _set_job_step(
        job,
        2,
        "succeeded",
        stage="validating",
        progress="0.80",
        detail="AI 输出已通过 Schema/依据校验",
    )
    _set_job_step(
        job,
        3,
        "succeeded",
        stage="completed",
        progress="1.00",
        detail="容量与结构已计算",
    )
    _set_job_step(job, 4, "succeeded", stage="completed", progress="1.00")
    db.commit()


def _fail_request(
    db: Session,
    request: RouteGenerationRequest,
    job: Job,
    code: str,
    message: str,
    retryable: bool,
) -> None:
    request.status = "failed"
    request.error_code = code
    request.error_detail = message[:2000]
    job.status = "failed"
    job.retryable = retryable
    job.error_json = {"code": code, "message": message}
    job.finished_at = _naive_utcnow()
    steps = copy.deepcopy(list(job.steps_json or _steps()))
    for item in steps:
        if item.get("status") in {"pending", "running"}:
            item["status"] = "failed"
            item["detail"] = message[:300]
            break
    job.steps_json = steps
    flag_modified(job, "steps_json")
    job.stage = "failed"
    job.progress = Decimal("1.00")
    db.commit()


def get_draft(db: Session, user: User, draft_id: str) -> RouteDraftOut:
    return _draft_out(db, _draft_or_404(db, user, draft_id))


def list_versions(
    db: Session,
    user: User,
    draft_id: str,
) -> list[RouteDraftVersionSummary]:
    draft = _draft_or_404(db, user, draft_id)
    versions = list(
        db.scalars(
            select(RouteDraftVersion)
            .where(RouteDraftVersion.draft_id == draft.id)
            .order_by(RouteDraftVersion.version_no.desc())
        )
    )
    return [
        RouteDraftVersionSummary(
            version=item.version_no,
            adjustment_type=item.adjustment_type,
            adjustment_summary=item.adjustment_summary,
            capacity=RouteCapacityOut.model_validate(item.capacity_json),
            created_at=item.created_at,
        )
        for item in versions
    ]


def _check_version(draft: RouteDraft, version: int) -> None:
    if draft.current_version != version:
        raise AppError(
            "VERSION_CONFLICT",
            "草案版本已变化，请刷新后重试",
            status_code=409,
            details={
                "current_version": draft.current_version,
                "expected_version": version,
            },
        )


def preview_draft(
    db: Session,
    user: User,
    draft_id: str,
    payload: PreviewRequest,
) -> RouteDraftOut:
    draft = _draft_for_update(db, user, draft_id)
    if draft.status != "draft":
        raise AppError("ROUTE_DRAFT_NOT_EDITABLE", "已确认草案不能修改", status_code=409)
    _check_version(draft, payload.version)
    input_data = copy.deepcopy(draft.input_json)
    if "daily_minutes" in payload.model_fields_set and payload.daily_minutes is not None:
        input_data["daily_minutes"] = payload.daily_minutes
    if "weeks" in payload.model_fields_set and payload.weeks is not None:
        input_data["weeks"] = payload.weeks
    if "target_date" in payload.model_fields_set:
        input_data["target_date"] = (
            payload.target_date.isoformat() if payload.target_date else None
        )
    if "intensity" in payload.model_fields_set and payload.intensity is not None:
        input_data["intensity"] = payload.intensity
    if "focus_areas" in payload.model_fields_set and payload.focus_areas is not None:
        input_data["focus_areas"] = list(dict.fromkeys(payload.focus_areas))
    start = date.fromisoformat(input_data["start_date"])
    if input_data.get("target_date") and date.fromisoformat(input_data["target_date"]) < start:
        raise AppError("TARGET_DATE_CONFLICT", "目标日期不能早于开始日期", status_code=422)
    capacity = compute_capacity(draft.structure_json, input_data, start_date=start)
    _add_version(
        db,
        draft,
        structure=draft.structure_json,
        input_data=input_data,
        capacity=capacity,
        adjustment_type="preview",
        adjustment_summary="调整参数预览",
    )
    db.commit()
    db.refresh(draft)
    return _draft_out(db, draft)


def lock_stage(
    db: Session,
    user: User,
    draft_id: str,
    stage_id: str,
    payload: StageLockRequest,
) -> RouteDraftOut:
    draft = _draft_for_update(db, user, draft_id)
    if draft.status != "draft":
        raise AppError("ROUTE_DRAFT_NOT_EDITABLE", "已确认草案不能修改", status_code=409)
    _check_version(draft, payload.version)
    structure = copy.deepcopy(draft.structure_json)
    found = False
    for stage in structure.get("stages") or []:
        if stage.get("id") == stage_id:
            stage["locked"] = payload.locked
            found = True
            break
    if not found:
        raise AppError("STAGE_NOT_FOUND", "草案阶段不存在", status_code=404)
    capacity = compute_capacity(
        structure,
        draft.input_json,
        start_date=date.fromisoformat(draft.input_json["start_date"]),
    )
    _add_version(
        db,
        draft,
        structure=structure,
        input_data=draft.input_json,
        capacity=capacity,
        adjustment_type="lock",
        adjustment_summary="锁定阶段" if payload.locked else "解锁阶段",
    )
    db.commit()
    db.refresh(draft)
    return _draft_out(db, draft)


def adjust_stage(
    db: Session,
    user: User,
    draft_id: str,
    stage_id: str,
    payload: StageAdjustRequest,
) -> RouteDraftAdjustmentOut:
    draft = _draft_for_update(db, user, draft_id)
    if draft.status != "draft":
        raise AppError("ROUTE_DRAFT_NOT_EDITABLE", "已确认草案不能修改", status_code=409)
    _check_version(draft, payload.version)
    stage = next(
        (
            item
            for item in draft.structure_json.get("stages") or []
            if item.get("id") == stage_id
        ),
        None,
    )
    if stage is None:
        raise AppError("STAGE_NOT_FOUND", "草案阶段不存在", status_code=404)
    if stage.get("locked"):
        raise AppError("STAGE_LOCKED", "阶段已锁定，不能调整", status_code=409)
    consent_service.require_consent(db, user, "ai_route_generation")

    adjustment = RouteDraftAdjustment(
        user_id=user.id,
        draft_id=draft.id,
        stage_id=stage_id,
        instruction=payload.instruction,
        status="running",
        old_version=draft.current_version,
    )
    db.add(adjustment)
    db.flush()
    adjustment_payload = {
        "input": draft.input_json,
        "weeks": int(draft.input_json.get("weeks") or 0),
        "stage": {
            "id": stage_id,
            "name": stage.get("name"),
            "objective": stage.get("objective"),
            "start_week": stage.get("start_week"),
            "end_week": stage.get("end_week"),
            "weeks": stage.get("weeks"),
        },
        "instruction": payload.instruction,
    }
    try:
        result = AIGateway(get_route_generation_provider(), db).run(
            build_stage_adjustment_spec(),
            adjustment_payload,
            user=user,
        )
    except AppError as exc:
        adjustment.status = "failed"
        adjustment.error_code = exc.code
        adjustment.error_detail = exc.message[:2000]
        db.commit()
        raise
    except Exception as exc:  # noqa: BLE001
        adjustment.status = "failed"
        adjustment.error_code = "ROUTE_STAGE_ADJUSTMENT_FAILED"
        adjustment.error_detail = type(exc).__name__
        db.commit()
        raise AppError(
            "ROUTE_STAGE_ADJUSTMENT_FAILED",
            "阶段调整失败",
            status_code=502,
            retryable=True,
        ) from exc

    if result.needs_review:
        adjustment.status = "failed"
        adjustment.error_code = "AI_OUTPUT_NEEDS_REVIEW"
        adjustment.error_detail = "AI 输出需要人工复核"
        db.commit()
        raise AppError(
            "AI_OUTPUT_NEEDS_REVIEW",
            "阶段调整输出需要人工复核",
            status_code=409,
        )

    new_stage = result.data.stage.model_dump(mode="json")
    new_stage["id"] = stage_id
    new_stage["locked"] = False
    for week in new_stage.get("weeks") or []:
        for task in week.get("tasks") or []:
            task["id"] = str(uuid4())
    structure = copy.deepcopy(draft.structure_json)
    for index, item in enumerate(structure.get("stages") or []):
        if item.get("id") == stage_id:
            structure["stages"][index] = new_stage
            break
    capacity = compute_capacity(
        structure,
        draft.input_json,
        start_date=date.fromisoformat(draft.input_json["start_date"]),
    )
    _add_version(
        db,
        draft,
        structure=structure,
        input_data=draft.input_json,
        capacity=capacity,
        adjustment_type="stage_adjustment",
        adjustment_summary=payload.instruction[:500],
    )
    adjustment.status = "succeeded"
    adjustment.new_version = draft.current_version
    adjustment.ai_run_id = result.ai_run_id
    db.commit()
    db.refresh(draft)
    db.refresh(adjustment)
    return RouteDraftAdjustmentOut(
        adjustment_id=adjustment.id,
        draft=_draft_out(db, draft),
    )


def validate_draft(
    db: Session,
    user: User,
    draft_id: str,
    version: int,
) -> RouteValidateOut:
    draft = _draft_or_404(db, user, draft_id)
    _check_version(draft, version)
    capacity = compute_capacity(
        draft.structure_json,
        draft.input_json,
        start_date=date.fromisoformat(draft.input_json["start_date"]),
    )
    impact = (
        f"计划 {capacity.planned_hours} 小时 / 有效容量 "
        f"{capacity.effective_capacity_hours} 小时；"
        f"每日最多 {capacity.max_daily_minutes} 分钟"
    )
    return RouteValidateOut(
        draft_id=draft.id,
        version=draft.current_version,
        confirmable=capacity.confirmable and draft.status == "draft",
        capacity=capacity,
        issues=capacity.issues,
        impact_summary=impact,
    )


def confirm_draft(
    db: Session,
    user: User,
    draft_id: str,
    version: int,
) -> RouteConfirmOut:
    draft = db.scalar(
        select(RouteDraft)
        .where(RouteDraft.id == draft_id, RouteDraft.user_id == user.id)
        .with_for_update()
    )
    if draft is None:
        raise AppError("ROUTE_DRAFT_NOT_FOUND", "路线草案不存在", status_code=404)
    if draft.status != "draft":
        raise AppError("ROUTE_DRAFT_NOT_EDITABLE", "草案已确认", status_code=409)
    _check_version(draft, version)
    capacity = compute_capacity(
        draft.structure_json,
        draft.input_json,
        start_date=date.fromisoformat(draft.input_json["start_date"]),
    )
    if not capacity.confirmable:
        raise AppError(
            "ROUTE_DRAFT_NOT_CONFIRMABLE",
            "草案未通过容量或结构校验",
            status_code=422,
            details={"issues": [item.model_dump() for item in capacity.issues]},
        )
    target = (
        job_target_service.get_job_target(db, user, draft.job_target_id)
        if draft.job_target_id
        else job_target_service.resolve_default(db, user)
    )
    input_data = draft.input_json
    start = date.fromisoformat(input_data["start_date"])
    weeks = int(input_data["weeks"])
    end = start + timedelta(days=weeks * 7 - 1)
    structure = DraftStructure.model_validate(draft.structure_json)
    route = Route(
        user_id=user.id,
        job_target_id=target.id,
        title=draft.title,
        description=draft.summary,
        status="draft",
        source_type="ai_generated",
        source_id=draft.id,
        start_date=start,
        end_date=end,
        daily_capacity_minutes=int(input_data["daily_minutes"]),
        current_version=1,
    )
    db.add(route)
    db.flush()

    for stage_order, stage in enumerate(structure.stages, start=1):
        stage_start = start + timedelta(days=(stage.start_week - 1) * 7)
        stage_end = start + timedelta(days=stage.end_week * 7 - 1)
        route_stage = RouteStage(
            route_id=route.id,
            name=stage.name,
            objective=stage.objective,
            order_no=stage_order,
            start_date=stage_start,
            end_date=stage_end,
            weight=Decimal(str(stage.weight)),
            exit_criteria=stage.objective,
        )
        db.add(route_stage)
        db.flush()
        for week in stage.weeks:
            week_start = start + timedelta(days=(week.week_no - 1) * 7)
            week_end = week_start + timedelta(days=6)
            route_week = RouteWeek(
                stage_id=route_stage.id,
                week_no=week.week_no,
                focus=week.focus,
                milestone=week.milestone,
                start_date=week_start,
                end_date=week_end,
            )
            db.add(route_week)
            db.flush()
            for task_data in week.tasks:
                planned_date = start + timedelta(
                    days=(week.week_no - 1) * 7 + task_data.day_index - 1
                )
                db.add(
                    Task(
                        user_id=user.id,
                        route_id=route.id,
                        stage_id=route_stage.id,
                        week_id=route_week.id,
                        title=task_data.title,
                        description=stage.objective,
                        learning_objective=stage.objective,
                        task_type=task_data.task_type,
                        priority=task_data.priority,
                        difficulty=None,
                        estimated_minutes=task_data.estimated_minutes,
                        planned_date=planned_date,
                        due_date=planned_date,
                        deliverable=task_data.deliverable,
                        acceptance_criteria=task_data.acceptance_criteria,
                        resources_json=list(task_data.resources) or None,
                        capability_tags_json=list(task_data.capability_tags) or None,
                        needs_review=False,
                        is_splittable=True,
                        source_type="ai_generated",
                        source_id=draft.id,
                        status="active",
                    )
                )
    db.flush()
    route_service._create_version(
        db,
        route,
        user,
        change_type="ai_generated",
        change_summary=f"从路线草案 {draft.id} 确认生成",
    )
    draft.status = "confirmed"
    draft.confirmed_route_id = route.id
    draft.confirmed_at = _naive_utcnow()
    draft.capacity_json = capacity.model_dump(mode="json")
    draft.issues_json = [item.model_dump(mode="json") for item in capacity.issues]
    db.commit()
    db.refresh(route)
    return RouteConfirmOut(
        draft_id=draft.id,
        route_id=route.id,
        route_status=route.status,
        source_version=draft.current_version,
        created_at=route.created_at,
    )
