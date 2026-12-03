from __future__ import annotations

from datetime import UTC, date, datetime, timedelta
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.errors import AppError
from app.models.planning import DailyPlanItem, TaskOccurrence
from app.models.profile import UserProfile
from app.models.quiz import Mistake
from app.models.review import (
    KnowledgePoint,
    MistakeKnowledgePoint,
    ReviewAttempt,
    ReviewSession,
    ReviewSessionItem,
    ReviewSettings,
)
from app.models.route import Task
from app.models.user import User
from app.schemas.review import (
    KnowledgePointOut,
    MistakeOut,
    MistakeSummary,
    ReviewAttemptOut,
    ReviewAttemptSummary,
    ReviewDraftRequest,
    ReviewItemOut,
    ReviewOverviewOut,
    ReviewPreviewOut,
    ReviewQuotaOut,
    ReviewResultOut,
    ReviewResultRequest,
    ReviewSessionOut,
    ReviewSettingsOut,
    ReviewSettingsUpdate,
    ReviewTimelinePoint,
)
from app.services import planning_service

DEFAULT_INTERVALS = [2, 3, 7, 14, 28]
DEFAULT_DAILY_LIMIT = 10
DEFAULT_CAPACITY_PERCENT = 35
DEFAULT_DUE_PRIORITY = "due_first"
REVIEW_MINUTES_PER_QUESTION = 5


def _now() -> datetime:
    return datetime.now(UTC).replace(tzinfo=None)


def _today(db: Session, user: User, on_date: date | None = None) -> date:
    return planning_service.logical_today(db, user, on_date)


def _base_capacity(db: Session, user: User) -> int:
    profile = db.get(UserProfile, user.id)
    if profile is None:
        return 96
    return max(
        int(profile.daily_available_minutes * float(profile.planning_capacity_factor)),
        30,
    )


def _settings_or_default(db: Session, user: User) -> ReviewSettings:
    settings = db.scalar(
        select(ReviewSettings).where(ReviewSettings.user_id == user.id)
    )
    if settings is not None:
        return settings
    settings = ReviewSettings(
        user_id=user.id,
        intervals_json=list(DEFAULT_INTERVALS),
        daily_limit=DEFAULT_DAILY_LIMIT,
        capacity_percent=DEFAULT_CAPACITY_PERCENT,
        due_priority=DEFAULT_DUE_PRIORITY,
        version=1,
        is_default=True,
    )
    db.add(settings)
    db.flush()
    return settings


def _settings_out(
    settings: ReviewSettings,
    *,
    affected: int = 0,
    clamped: int = 0,
) -> ReviewSettingsOut:
    return ReviewSettingsOut(
        intervals=list(settings.intervals_json or DEFAULT_INTERVALS),
        daily_limit=settings.daily_limit,
        capacity_percent=settings.capacity_percent,
        due_priority=settings.due_priority,
        version=settings.version,
        is_default=settings.is_default,
        affected_mistakes=affected,
        clamped_mistakes=clamped,
        updated_at=settings.updated_at,
    )


def get_settings(db: Session, user: User) -> ReviewSettingsOut:
    settings = _settings_or_default(db, user)
    db.commit()
    db.refresh(settings)
    return _settings_out(settings)


def _validate_intervals(intervals: list[int]) -> list[int]:
    if not 1 <= len(intervals) <= 10:
        raise AppError("REVIEW_INVALID_INTERVALS", "复习间隔必须为 1–10 个阶段", 422)
    if any(value < 1 or value > 365 for value in intervals):
        raise AppError("REVIEW_INVALID_INTERVALS", "复习间隔必须在 1–365 天", 422)
    if any(
        left >= right
        for left, right in zip(intervals, intervals[1:], strict=False)
    ):
        raise AppError("REVIEW_INVALID_INTERVALS", "复习间隔必须严格递增", 422)
    return intervals


def _preview_capacity(db: Session, user: User, percent: int) -> tuple[int, int]:
    capacity = int(_base_capacity(db, user) * percent / 100)
    return capacity, max(0, capacity // REVIEW_MINUTES_PER_QUESTION)


def preview_settings(
    db: Session,
    user: User,
    payload: Any,
) -> ReviewPreviewOut:
    intervals = _validate_intervals(payload.intervals)
    preview_date = payload.preview_date or _today(db, user)
    capacity, by_capacity = _preview_capacity(db, user, payload.capacity_percent)
    due = db.scalar(
        select(func.count(Mistake.id)).where(
            Mistake.user_id == user.id,
            Mistake.state != "mastered",
            Mistake.next_due_date <= preview_date,
        )
    ) or 0
    active = db.scalar(
        select(func.count(Mistake.id)).where(
            Mistake.user_id == user.id,
            Mistake.state != "mastered",
        )
    ) or 0
    clamped = db.scalar(
        select(func.count(Mistake.id)).where(
            Mistake.user_id == user.id,
            Mistake.stage >= len(intervals),
        )
    ) or 0
    return ReviewPreviewOut(
        timeline=[
            ReviewTimelinePoint(
                stage=index,
                interval_days=value,
                label=f"阶段 {index + 1}：{value} 天后复习",
            )
            for index, value in enumerate(intervals)
        ],
        projected_daily_limit=payload.daily_limit,
        projected_capacity_minutes=capacity,
        projected_selectable=min(int(due), payload.daily_limit, by_capacity),
        affected_mistakes=int(active),
        clamped_mistakes=int(clamped),
        preview_date=preview_date,
    )


def save_settings(
    db: Session,
    user: User,
    payload: ReviewSettingsUpdate,
    *,
    reset: bool = False,
) -> ReviewSettingsOut:
    intervals = list(DEFAULT_INTERVALS if reset else payload.intervals)
    _validate_intervals(intervals)
    settings = _settings_or_default(db, user)
    if settings.version != payload.version:
        raise AppError(
            "VERSION_CONFLICT",
            "复习设置已被修改，请刷新后重试",
            status_code=409,
        )
    settings.intervals_json = intervals
    settings.daily_limit = DEFAULT_DAILY_LIMIT if reset else payload.daily_limit
    settings.capacity_percent = (
        DEFAULT_CAPACITY_PERCENT if reset else payload.capacity_percent
    )
    settings.due_priority = DEFAULT_DUE_PRIORITY if reset else payload.due_priority
    settings.version += 1
    settings.is_default = reset
    clamped = 0
    affected = 0
    mistakes = list(
        db.scalars(
            select(Mistake).where(
                Mistake.user_id == user.id,
                Mistake.state != "mastered",
            )
        )
    )
    for mistake in mistakes:
        affected += 1
        if mistake.stage >= len(intervals):
            mistake.stage = len(intervals) - 1
            clamped += 1
        mistake.interval_version = settings.version
    db.commit()
    db.refresh(settings)
    return _settings_out(settings, affected=affected, clamped=clamped)


def _quota(
    db: Session,
    user: User,
    settings: ReviewSettings,
    on_date: date,
    *,
    knowledge_point_id: str | None = None,
    question_type: str | None = None,
) -> tuple[dict, list[Mistake]]:
    due_query = select(Mistake).where(
        Mistake.user_id == user.id,
        Mistake.state != "mastered",
        Mistake.next_due_date <= on_date,
    )
    due_total = db.scalar(
        select(func.count(Mistake.id)).where(
            Mistake.user_id == user.id,
            Mistake.state != "mastered",
            Mistake.next_due_date <= on_date,
        )
    ) or 0
    filtered_query = due_query
    if question_type:
        filtered_query = filtered_query.where(Mistake.question_type == question_type)
    if knowledge_point_id:
        filtered_query = filtered_query.join(
            MistakeKnowledgePoint,
            MistakeKnowledgePoint.mistake_id == Mistake.id,
        ).where(MistakeKnowledgePoint.knowledge_point_id == knowledge_point_id)
    filtered = list(
        db.scalars(
            filtered_query.order_by(
                (Mistake.state == "learning").desc(),
                Mistake.next_due_date,
                Mistake.stage,
                Mistake.id,
            )
        )
    )
    capacity, by_capacity = _preview_capacity(
        db, user, settings.capacity_percent
    )
    max_count = min(settings.daily_limit, by_capacity)
    selected = min(len(filtered), max_count)
    deferred = max(0, len(filtered) - selected)
    reasons: list[str] = []
    if len(filtered) > settings.daily_limit:
        reasons.append(f"超过每日题数上限 {settings.daily_limit}")
    if len(filtered) > by_capacity:
        reasons.append(f"超过今日复习容量 {capacity} 分钟")
    quota = {
        "due_total": int(due_total),
        "selectable": selected,
        "deferred": deferred,
        "daily_limit": settings.daily_limit,
        "capacity_percent": settings.capacity_percent,
        "available_minutes": capacity,
        "capacity_minutes": capacity,
        "per_question_minutes": REVIEW_MINUTES_PER_QUESTION,
        "deferred_reasons": reasons,
    }
    return quota, filtered[:selected]


def _quota_out(quota: dict) -> ReviewQuotaOut:
    return ReviewQuotaOut(
        due_total=int(quota.get("due_total", 0)),
        selectable=int(quota.get("selectable", 0)),
        deferred=int(quota.get("deferred", 0)),
        daily_limit=int(quota.get("daily_limit", DEFAULT_DAILY_LIMIT)),
        capacity_percent=int(quota.get("capacity_percent", 35)),
        available_minutes=int(quota.get("available_minutes", 0)),
        capacity_minutes=int(quota.get("capacity_minutes", 0)),
        per_question_minutes=int(
            quota.get("per_question_minutes", REVIEW_MINUTES_PER_QUESTION)
        ),
        deferred_reasons=list(quota.get("deferred_reasons", [])),
    )


def _normalized(name: str) -> str:
    return " ".join(name.strip().casefold().split())


def _ensure_knowledge_points(db: Session, mistake: Mistake) -> list[KnowledgePoint]:
    rows = list(
        db.scalars(
            select(KnowledgePoint)
            .join(
                MistakeKnowledgePoint,
                MistakeKnowledgePoint.knowledge_point_id == KnowledgePoint.id,
            )
            .where(MistakeKnowledgePoint.mistake_id == mistake.id)
        )
    )
    if rows or not mistake.knowledge_point:
        return rows
    normalized = _normalized(mistake.knowledge_point)
    point = db.scalar(
        select(KnowledgePoint).where(
            KnowledgePoint.user_id == mistake.user_id,
            KnowledgePoint.normalized_name == normalized,
        )
    )
    if point is None:
        point = KnowledgePoint(
            user_id=mistake.user_id,
            name=mistake.knowledge_point.strip()[:200],
            normalized_name=normalized[:200],
        )
        db.add(point)
        db.flush()
    db.add(
        MistakeKnowledgePoint(
            mistake_id=mistake.id,
            knowledge_point_id=point.id,
        )
    )
    db.flush()
    return [point]


def _reference_points(mistake: Mistake) -> list[str]:
    return [
        str(item)
        for item in (mistake.reference_points_json or [])
        if str(item).strip()
    ]


def _summary(db: Session, mistake: Mistake) -> MistakeSummary:
    points = _ensure_knowledge_points(db, mistake)
    return MistakeSummary(
        id=mistake.id,
        source_type=mistake.source_type,
        source_id=mistake.source_id,
        question_text=mistake.question_text,
        question_type=mistake.question_type,
        knowledge_points=[
            KnowledgePointOut(id=point.id, name=point.name) for point in points
        ],
        stage=mistake.stage,
        state=mistake.state,
        next_due_date=mistake.next_due_date,
        review_count=mistake.review_count,
        correct_count=mistake.correct_count,
        original_answer_summary=mistake.original_answer[:300],
        reference_points=_reference_points(mistake),
    )


def _attempt_out(attempt: ReviewAttempt) -> ReviewAttemptOut:
    return ReviewAttemptOut(
        id=attempt.id,
        result=attempt.result,
        old_stage=attempt.old_stage,
        new_stage=attempt.new_stage,
        old_due_date=attempt.old_due_date,
        new_due_date=attempt.new_due_date,
        settings_version=attempt.settings_version,
        timezone=attempt.timezone,
        scheduled_reason=attempt.scheduled_reason,
        answer_text=attempt.answer_text,
        created_at=attempt.created_at,
    )


def _attempt_summary(attempt: ReviewAttempt) -> ReviewAttemptSummary:
    return ReviewAttemptSummary(
        id=attempt.id,
        result=attempt.result,
        old_stage=attempt.old_stage,
        new_stage=attempt.new_stage,
        old_due_date=attempt.old_due_date,
        new_due_date=attempt.new_due_date,
        scheduled_reason=attempt.scheduled_reason,
        created_at=attempt.created_at,
    )


def list_mistakes(
    db: Session,
    user: User,
    *,
    knowledge_point_id: str | None = None,
    question_type: str | None = None,
    state: str | None = None,
    due: str | None = None,
    limit: int = 20,
    offset: int = 0,
    on_date: date | None = None,
) -> tuple[list[MistakeSummary], int]:
    query = select(Mistake).where(Mistake.user_id == user.id)
    count_query = select(func.count(Mistake.id)).where(Mistake.user_id == user.id)
    if question_type:
        query = query.where(Mistake.question_type == question_type)
        count_query = count_query.where(Mistake.question_type == question_type)
    if state:
        query = query.where(Mistake.state == state)
        count_query = count_query.where(Mistake.state == state)
    if due == "due":
        target = on_date or _today(db, user)
        query = query.where(
            Mistake.state != "mastered", Mistake.next_due_date <= target
        )
        count_query = count_query.where(
            Mistake.state != "mastered", Mistake.next_due_date <= target
        )
    if knowledge_point_id:
        query = query.join(
            MistakeKnowledgePoint,
            MistakeKnowledgePoint.mistake_id == Mistake.id,
        ).where(MistakeKnowledgePoint.knowledge_point_id == knowledge_point_id)
        count_query = count_query.join(
            MistakeKnowledgePoint,
            MistakeKnowledgePoint.mistake_id == Mistake.id,
        ).where(MistakeKnowledgePoint.knowledge_point_id == knowledge_point_id)
    total = db.scalar(count_query) or 0
    rows = list(
        db.scalars(
            query.order_by(Mistake.next_due_date.is_(None), Mistake.next_due_date, Mistake.created_at.desc())
            .offset(offset)
            .limit(limit)
        )
    )
    summaries = [_summary(db, item) for item in rows]
    db.commit()
    return summaries, int(total)


def get_mistake(db: Session, user: User, mistake_id: str) -> MistakeOut:
    mistake = db.scalar(
        select(Mistake).where(
            Mistake.id == mistake_id,
            Mistake.user_id == user.id,
        )
    )
    if mistake is None:
        raise AppError("MISTAKE_NOT_FOUND", "错题不存在", status_code=404)
    points = _ensure_knowledge_points(db, mistake)
    history = list(
        db.scalars(
            select(ReviewAttempt)
            .where(ReviewAttempt.mistake_id == mistake.id)
            .order_by(ReviewAttempt.created_at.desc())
        )
    )
    db.commit()
    return MistakeOut(
        id=mistake.id,
        source_type=mistake.source_type,
        source_id=mistake.source_id,
        question_text=mistake.question_text,
        question_type=mistake.question_type,
        knowledge_points=[
            KnowledgePointOut(id=point.id, name=point.name) for point in points
        ],
        stage=mistake.stage,
        state=mistake.state,
        next_due_date=mistake.next_due_date,
        review_count=mistake.review_count,
        correct_count=mistake.correct_count,
        original_answer=mistake.original_answer,
        reference_points=_reference_points(mistake),
        feedback=dict(mistake.feedback_json or {}),
        history=[_attempt_out(item) for item in history],
        created_at=mistake.created_at,
        updated_at=mistake.updated_at,
    )


def mistake_history(
    db: Session,
    user: User,
    mistake_id: str,
    *,
    limit: int = 20,
    offset: int = 0,
) -> list[ReviewAttemptOut]:
    mistake = db.scalar(
        select(Mistake).where(
            Mistake.id == mistake_id,
            Mistake.user_id == user.id,
        )
    )
    if mistake is None:
        raise AppError("MISTAKE_NOT_FOUND", "错题不存在", status_code=404)
    rows = list(
        db.scalars(
            select(ReviewAttempt)
            .where(ReviewAttempt.mistake_id == mistake.id)
            .order_by(ReviewAttempt.created_at.desc())
            .offset(offset)
            .limit(limit)
        )
    )
    return [_attempt_out(item) for item in rows]


def _find_active_session(
    db: Session, user: User, session_date: date
) -> ReviewSession | None:
    return db.scalar(
        select(ReviewSession)
        .where(
            ReviewSession.user_id == user.id,
            ReviewSession.session_date == session_date,
            ReviewSession.status.in_(["active", "paused"]),
        )
        .order_by(ReviewSession.created_at.desc())
    )


def start_session(
    db: Session,
    user: User,
    payload: Any,
    on_date: date | None = None,
) -> ReviewSessionOut:
    session_date = on_date or _today(db, user)
    active = _find_active_session(db, user, session_date)
    if active is not None:
        return _session_out(db, active)
    settings = _settings_or_default(db, user)
    quota, selected = _quota(
        db,
        user,
        settings,
        session_date,
        knowledge_point_id=payload.knowledge_point_id,
        question_type=payload.question_type,
    )
    session = ReviewSession(
        user_id=user.id,
        session_date=session_date,
        status="active",
        filter_json={
            "knowledge_point_id": payload.knowledge_point_id,
            "question_type": payload.question_type,
            "due_only": payload.due_only,
        },
        quota_json=quota,
        settings_version=settings.version,
        selected_count=len(selected),
        completed_count=0,
    )
    db.add(session)
    db.flush()
    items = []
    for index, mistake in enumerate(selected, start=1):
        item = ReviewSessionItem(
            session_id=session.id,
            mistake_id=mistake.id,
            order_no=index,
            status="pending",
            selected_due_date=mistake.next_due_date,
            quota_reason="到期优先",
        )
        db.add(item)
        items.append((item, mistake))
    db.flush()
    if items:
        plan = planning_service.ensure_today(db, user, session_date)
        max_order = db.scalar(
            select(func.max(DailyPlanItem.order_no)).where(
                DailyPlanItem.daily_plan_id == plan.id
            )
        ) or 0
        for item, mistake in items:
            task = Task(
                user_id=user.id,
                title=f"复习：{mistake.question_text[:80]}",
                description="到期错题复习，完成后记录掌握结果。",
                task_type="review",
                priority="P1",
                estimated_minutes=REVIEW_MINUTES_PER_QUESTION,
                planned_date=session_date,
                due_date=session_date,
                deliverable="完成错题复习并记录掌握结果",
                acceptance_criteria="提交答错 / 不确定 / 确定之一",
                source_type="review",
                source_id=mistake.id,
                status="active",
            )
            db.add(task)
            db.flush()
            occurrence = TaskOccurrence(
                user_id=user.id,
                task_id=task.id,
                daily_plan_id=plan.id,
                occurrence_date=session_date,
                timezone=user.timezone,
                status="pending",
                priority_snapshot="P1",
                planned_minutes=REVIEW_MINUTES_PER_QUESTION,
                remaining_minutes=REVIEW_MINUTES_PER_QUESTION,
            )
            db.add(occurrence)
            db.flush()
            max_order += 1
            db.add(
                DailyPlanItem(
                    daily_plan_id=plan.id,
                    task_occurrence_id=occurrence.id,
                    order_no=max_order,
                    planned_minutes=REVIEW_MINUTES_PER_QUESTION,
                )
            )
            item.task_id = task.id
            item.task_occurrence_id = occurrence.id
    db.commit()
    db.refresh(session)
    return _session_out(db, session)


def _session_or_404(db: Session, user: User, session_id: str) -> ReviewSession:
    session = db.scalar(
        select(ReviewSession).where(
            ReviewSession.id == session_id,
            ReviewSession.user_id == user.id,
        )
    )
    if session is None:
        raise AppError("REVIEW_SESSION_NOT_FOUND", "复习会话不存在", status_code=404)
    return session


def _item_or_404(
    db: Session, session: ReviewSession, item_id: str
) -> ReviewSessionItem:
    item = db.scalar(
        select(ReviewSessionItem).where(
            ReviewSessionItem.id == item_id,
            ReviewSessionItem.session_id == session.id,
        )
    )
    if item is None:
        raise AppError("REVIEW_ITEM_NOT_FOUND", "复习题目不存在", status_code=404)
    return item


def _session_out(db: Session, session: ReviewSession) -> ReviewSessionOut:
    items = list(
        db.scalars(
            select(ReviewSessionItem)
            .where(ReviewSessionItem.session_id == session.id)
            .order_by(ReviewSessionItem.order_no)
        )
    )
    completed = sum(1 for item in items if item.status == "completed")
    current = next(
        (item.id for item in items if item.status != "completed"),
        None,
    )
    quota = _quota_out(dict(session.quota_json or {}))
    return ReviewSessionOut(
        id=session.id,
        session_date=session.session_date,
        status=session.status,
        filter=dict(session.filter_json or {}),
        settings_version=session.settings_version,
        selected_count=session.selected_count,
        completed_count=completed,
        quota=quota,
        current_item_id=current,
        items=[
            _item_out(db, item, completed) for item in items
        ],
        created_at=session.created_at,
        updated_at=session.updated_at,
    )


def _item_out(
    db: Session, item: ReviewSessionItem, completed: int | None = None
) -> ReviewItemOut:
    mistake = db.get(Mistake, item.mistake_id)
    if mistake is None:
        raise AppError("MISTAKE_NOT_FOUND", "错题不存在", status_code=404)
    attempt = db.get(ReviewAttempt, item.review_attempt_id) if item.review_attempt_id else None
    return ReviewItemOut(
        id=item.id,
        order_no=item.order_no,
        status=item.status,
        mistake=_summary(db, mistake),
        selected_due_date=item.selected_due_date,
        quota_reason=item.quota_reason,
        revealed=item.revealed_at is not None,
        revealed_at=item.revealed_at,
        original_answer=(
            mistake.original_answer if item.revealed_at is not None else None
        ),
        reference_points=(
            _reference_points(mistake) if item.revealed_at is not None else []
        ),
        feedback=(
            dict(mistake.feedback_json or {})
            if item.revealed_at is not None
            else {}
        ),
        answer_text=item.answer_text,
        answer_version=item.answer_version,
        draft_saved_at=item.draft_saved_at,
        attempt=_attempt_summary(attempt) if attempt else None,
        can_submit=item.status != "completed" and item.revealed_at is not None,
    )


def get_session(db: Session, user: User, session_id: str) -> ReviewSessionOut:
    return _session_out(db, _session_or_404(db, user, session_id))


def overview(
    db: Session,
    user: User,
    on_date: date | None = None,
) -> ReviewOverviewOut:
    session_date = on_date or _today(db, user)
    settings = _settings_or_default(db, user)
    sessions = list(
        db.scalars(
            select(ReviewSession)
            .where(
                ReviewSession.user_id == user.id,
                ReviewSession.session_date == session_date,
            )
            .order_by(ReviewSession.created_at.desc())
        )
    )
    active = next(
        (item for item in sessions if item.status in {"active", "paused"}),
        None,
    )
    latest = active or (sessions[0] if sessions else None)
    if latest is not None and latest.quota_json:
        quota = dict(latest.quota_json)
        completed = latest.completed_count
        due_total = int(quota.get("due_total", 0))
        selectable = int(quota.get("selectable", 0))
    else:
        quota, _selected = _quota(db, user, settings, session_date)
        completed = 0
        due_total = int(quota["due_total"])
        selectable = int(quota["selectable"])
    db.commit()
    knowledge_points = list(
        db.scalars(
            select(KnowledgePoint)
            .where(
                KnowledgePoint.user_id == user.id,
                KnowledgePoint.status == "active",
            )
            .order_by(KnowledgePoint.name)
        )
    )
    question_types = list(
        db.scalars(
            select(Mistake.question_type)
            .where(Mistake.user_id == user.id)
            .distinct()
            .order_by(Mistake.question_type)
        )
    )
    return ReviewOverviewOut(
        date=session_date,
        due_total=due_total,
        selectable=selectable,
        completed=completed,
        remaining=max(0, selectable - completed),
        quota=_quota_out(quota),
        settings_version=settings.version,
        intervals=list(settings.intervals_json or DEFAULT_INTERVALS),
        active_session_id=active.id if active else None,
        knowledge_points=[
            KnowledgePointOut(id=item.id, name=item.name)
            for item in knowledge_points
        ],
        question_types=[str(item) for item in question_types if item],
    )


def draft_answer(
    db: Session,
    user: User,
    session_id: str,
    item_id: str,
    payload: ReviewDraftRequest,
) -> ReviewItemOut:
    session = _session_or_404(db, user, session_id)
    if session.status == "completed":
        raise AppError("REVIEW_SESSION_COMPLETED", "复习会话已完成", status_code=409)
    item = _item_or_404(db, session, item_id)
    if item.status == "completed":
        raise AppError("REVIEW_ITEM_COMPLETED", "该题已提交掌握结果", status_code=409)
    text = payload.answer_text.strip()
    if not text:
        raise AppError("EMPTY_REVIEW_ANSWER", "复习回答不能为空", status_code=422)
    if item.answer_version > 0:
        if payload.version is None or payload.version != item.answer_version:
            raise AppError(
                "VERSION_CONFLICT",
                "复习回答版本已变化，请刷新后重试",
                status_code=409,
            )
    item.answer_text = text
    item.answer_version += 1
    item.draft_saved_at = _now()
    db.commit()
    db.refresh(item)
    return _item_out(db, item)


def reveal_item(
    db: Session,
    user: User,
    session_id: str,
    item_id: str,
) -> ReviewItemOut:
    session = _session_or_404(db, user, session_id)
    item = _item_or_404(db, session, item_id)
    if item.status == "completed":
        raise AppError("REVIEW_ITEM_COMPLETED", "该题已提交掌握结果", status_code=409)
    if item.revealed_at is None:
        item.revealed_at = _now()
        db.commit()
        db.refresh(item)
    return _item_out(db, item)


def _schedule(
    settings: ReviewSettings,
    mistake: Mistake,
    result: str,
    today: date,
) -> tuple[int, str, date | None, str]:
    intervals = list(settings.intervals_json or DEFAULT_INTERVALS)
    old_stage = mistake.stage
    if result == "wrong":
        new_stage = max(0, old_stage - 1)
        due = today + timedelta(days=1)
        state = "learning"
        reason = "答错：阶段回退一级，次日优先重现"
    elif result == "unsure":
        new_stage = min(old_stage, len(intervals) - 1)
        due = today + timedelta(days=intervals[new_stage])
        state = "reviewing"
        reason = "答对但不确定：保持阶段，按当前间隔安排"
    else:
        new_stage = old_stage + 1
        if new_stage >= len(intervals):
            new_stage = len(intervals)
            due = None
            state = "mastered"
            reason = "答对且确定：完成最后阶段，进入已掌握"
        else:
            due = today + timedelta(days=intervals[old_stage])
            state = "reviewing"
            reason = "答对且确定：进阶，按当前阶段间隔安排"
    return new_stage, state, due, reason


def submit_result(
    db: Session,
    user: User,
    session_id: str,
    item_id: str,
    payload: ReviewResultRequest,
) -> ReviewResultOut:
    session = db.scalar(
        select(ReviewSession)
        .where(
            ReviewSession.id == session_id,
            ReviewSession.user_id == user.id,
        )
        .with_for_update()
    )
    if session is None:
        raise AppError("REVIEW_SESSION_NOT_FOUND", "复习会话不存在", status_code=404)
    if session.status == "completed":
        raise AppError("REVIEW_SESSION_COMPLETED", "复习会话已完成", status_code=409)
    item = db.scalar(
        select(ReviewSessionItem)
        .where(
            ReviewSessionItem.id == item_id,
            ReviewSessionItem.session_id == session.id,
        )
        .with_for_update()
    )
    if item is None:
        raise AppError("REVIEW_ITEM_NOT_FOUND", "复习题目不存在", status_code=404)
    if item.status == "completed":
        raise AppError("REVIEW_ITEM_COMPLETED", "该题已提交掌握结果", status_code=409)
    if item.revealed_at is None:
        raise AppError(
            "REVIEW_REVEAL_REQUIRED",
            "请先展开原始回答与参考要点",
            status_code=422,
        )
    text = (payload.answer_text or item.answer_text or "").strip()
    if not text:
        raise AppError("EMPTY_REVIEW_ANSWER", "请先保存本次回忆回答", status_code=422)
    if payload.version is not None and payload.version != item.answer_version:
        raise AppError(
            "VERSION_CONFLICT",
            "复习回答版本已变化，请刷新后重试",
            status_code=409,
        )
    mistake = db.scalar(
        select(Mistake)
        .where(Mistake.id == item.mistake_id, Mistake.user_id == user.id)
        .with_for_update()
    )
    if mistake is None:
        raise AppError("MISTAKE_NOT_FOUND", "错题不存在", status_code=404)
    settings = _settings_or_default(db, user)
    today = session.session_date
    old_stage = mistake.stage
    old_due = mistake.next_due_date
    new_stage, state, due, reason = _schedule(
        settings, mistake, payload.result, today
    )
    attempt = ReviewAttempt(
        user_id=user.id,
        mistake_id=mistake.id,
        session_id=session.id,
        item_id=item.id,
        result=payload.result,
        old_stage=old_stage,
        new_stage=new_stage,
        old_due_date=old_due,
        new_due_date=due,
        settings_version=settings.version,
        timezone=user.timezone,
        scheduled_reason=reason,
        answer_text=text,
    )
    db.add(attempt)
    db.flush()
    mistake.stage = new_stage
    mistake.state = state
    mistake.next_due_date = due
    mistake.last_reviewed_at = _now()
    mistake.review_count += 1
    if payload.result == "certain":
        mistake.correct_count += 1
    mistake.interval_version = settings.version
    item.status = "completed"
    item.answer_text = text
    item.answer_version += 1
    item.review_attempt_id = attempt.id
    if item.task_occurrence_id:
        occurrence = db.get(TaskOccurrence, item.task_occurrence_id)
        if occurrence is not None:
            occurrence.status = "completed"
            occurrence.completed_at = _now()
            occurrence.actual_minutes = payload.elapsed_seconds or REVIEW_MINUTES_PER_QUESTION
    session.completed_count = sum(
        1
        for row in db.scalars(
            select(ReviewSessionItem).where(
                ReviewSessionItem.session_id == session.id
            )
        )
        if row.status == "completed" or row.id == item.id
    )
    if session.completed_count >= session.selected_count:
        session.status = "completed"
        session.completed_at = _now()
    next_item = db.scalar(
        select(ReviewSessionItem)
        .where(
            ReviewSessionItem.session_id == session.id,
            ReviewSessionItem.status != "completed",
            ReviewSessionItem.id != item.id,
        )
        .order_by(ReviewSessionItem.order_no)
    )
    db.commit()
    db.refresh(item)
    db.refresh(session)
    return ReviewResultOut(
        item=_item_out(db, item),
        attempt=_attempt_summary(attempt),
        next_item_id=next_item.id if next_item else None,
        completed=session.completed_count,
        total=session.selected_count,
    )


def end_session(
    db: Session,
    user: User,
    session_id: str,
) -> ReviewSessionOut:
    session = _session_or_404(db, user, session_id)
    if session.status == "completed":
        return _session_out(db, session)
    session.status = "paused"
    db.commit()
    db.refresh(session)
    return _session_out(db, session)
