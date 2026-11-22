from __future__ import annotations

from collections import defaultdict
from datetime import UTC, date, datetime, time, timedelta
from zoneinfo import ZoneInfo

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models.practice import (
    CodeEvaluation,
    CodeImprovement,
    CodeSubmission,
)
from app.models.route import Task
from app.models.user import User
from app.schemas.practice import (
    CodeTrendPoint,
    CodeTrendsOut,
    PracticeOverviewOut,
    PracticeRange,
    PracticeStats,
    PracticeSubmissionSummary,
    PracticeTaskContext,
)
from app.services import practice_service

DIMENSION_KEYS = (
    "correctness_risk",
    "complexity",
    "quality",
    "testing",
    "communication",
)


def _zone(user: User) -> ZoneInfo:
    return ZoneInfo(user.timezone)


def _local_range(user: User, days: int) -> tuple[date, date, str]:
    zone = _zone(user)
    end = datetime.now(zone).date()
    start = end - timedelta(days=days - 1)
    return start, end, user.timezone


def _utc_boundary(day: date, zone: ZoneInfo) -> datetime:
    return (
        datetime.combine(day, time.min, tzinfo=zone)
        .astimezone(UTC)
        .replace(tzinfo=None)
    )


def _submissions(
    db: Session,
    user: User,
    start: date,
    end: date,
) -> list[CodeSubmission]:
    zone = _zone(user)
    start_dt = _utc_boundary(start, zone)
    end_dt = _utc_boundary(end + timedelta(days=1), zone)
    return list(
        db.scalars(
            select(CodeSubmission)
            .where(
                CodeSubmission.user_id == user.id,
                CodeSubmission.created_at >= start_dt,
                CodeSubmission.created_at < end_dt,
            )
            .order_by(CodeSubmission.created_at.desc(), CodeSubmission.id.desc())
        )
    )


def _local_date(value: datetime, user: User) -> date:
    return value.replace(tzinfo=UTC).astimezone(_zone(user)).date()


def _scored(submissions: list[CodeSubmission]) -> list[CodeSubmission]:
    return [
        submission
        for submission in submissions
        if submission.review_status == "succeeded"
        and submission.latest_score is not None
    ]


def _self_test_rate(submissions: list[CodeSubmission]) -> float | None:
    passed = 0
    total = 0
    for submission in submissions:
        data = submission.self_test_json
        if not data or not data.get("provided"):
            continue
        passed += int(data.get("passed") or 0)
        total += int(data.get("total") or 0)
    if total <= 0:
        return None
    return round(passed / total, 4)


def _dimension_averages(
    evaluations: list[CodeEvaluation],
) -> dict[str, float] | None:
    sums: dict[str, int] = defaultdict(int)
    counts: dict[str, int] = defaultdict(int)
    for evaluation in evaluations:
        dimensions = evaluation.dimensions_json or {}
        for key in DIMENSION_KEYS:
            value = (dimensions.get(key) or {}).get("score")
            if value is not None:
                sums[key] += int(value)
                counts[key] += 1
    if not counts:
        return None
    return {
        key: round(sums[key] / counts[key], 2)
        for key in DIMENSION_KEYS
        if counts[key] > 0
    }


def _evaluation_map(
    db: Session,
    submissions: list[CodeSubmission],
) -> dict[str, CodeEvaluation]:
    ids = {
        submission.current_evaluation_id
        for submission in submissions
        if submission.current_evaluation_id
    }
    if not ids:
        return {}
    evaluations = db.scalars(
        select(CodeEvaluation).where(CodeEvaluation.id.in_(ids))
    )
    return {evaluation.id: evaluation for evaluation in evaluations}


def _summary(submission: CodeSubmission) -> PracticeSubmissionSummary:
    return PracticeSubmissionSummary(
        id=submission.id,
        problem_title=submission.problem_title,
        problem_source=submission.problem_source,
        language=submission.language,
        difficulty=submission.difficulty,
        task_id=submission.task_id,
        code_hash=submission.code_hash,
        line_count=submission.line_count,
        self_test=(
            practice_service._self_test_out(submission.self_test_json)  # noqa: SLF001
        ),
        source_submission_id=submission.source_submission_id,
        review_status=submission.review_status,
        evaluation_count=submission.evaluation_count,
        latest_evaluation_id=submission.latest_evaluation_id,
        latest_job_id=submission.latest_job_id,
        current_evaluation_id=submission.current_evaluation_id,
        latest_score=submission.latest_score,
        created_at=submission.created_at,
    )


def _improvement_stats(
    db: Session,
    user: User,
    submission_ids: list[str],
) -> tuple[int, int, int]:
    base = (
        select(func.count())
        .select_from(CodeImprovement)
        .join(
            CodeEvaluation,
            CodeEvaluation.id == CodeImprovement.evaluation_id,
        )
        .where(
            CodeImprovement.user_id == user.id,
            CodeEvaluation.is_current.is_(True),
            CodeImprovement.submission_id.in_(submission_ids),
        )
    )
    total = int(db.scalar(base) or 0) if submission_ids else 0
    completed = (
        int(db.scalar(base.where(CodeImprovement.status == "completed")) or 0)
        if submission_ids
        else 0
    )
    pending = int(
        db.scalar(
            select(func.count())
            .select_from(CodeImprovement)
            .join(
                CodeEvaluation,
                CodeEvaluation.id == CodeImprovement.evaluation_id,
            )
            .where(
                CodeImprovement.user_id == user.id,
                CodeEvaluation.is_current.is_(True),
                CodeImprovement.status == "open",
            )
        )
        or 0
    )
    return completed, total, pending


def _next_task(
    db: Session,
    user: User,
) -> PracticeTaskContext | None:
    task = db.scalar(
        select(Task)
        .where(
            Task.user_id == user.id,
            Task.task_type.in_(("algorithm", "practice")),
            Task.status == "active",
            Task.deleted_at.is_(None),
        )
        .order_by(
            Task.planned_date.is_(None),
            Task.planned_date,
            Task.created_at,
            Task.id,
        )
        .limit(1)
    )
    if task is None:
        return None
    return practice_service._task_context(  # noqa: SLF001
        db,
        user,
        task.id,
        None,
        strict=False,
    )


def overview(
    db: Session,
    user: User,
    days: int,
) -> PracticeOverviewOut:
    start, end, timezone = _local_range(user, days)
    submissions = _submissions(db, user, start, end)
    scored = _scored(submissions)
    completed, total, pending = _improvement_stats(
        db, user, [item.id for item in submissions]
    )
    scores = [item.latest_score for item in scored if item.latest_score is not None]
    return PracticeOverviewOut(
        range=PracticeRange(
            days=days,
            start_date=start,
            end_date=end,
            timezone=timezone,
        ),
        next_task=_next_task(db, user),
        stats=PracticeStats(
            submission_count=len(submissions),
            scored_submission_count=len(scored),
            average_score=round(sum(scores) / len(scores), 2) if scores else None,
            highest_score=max(scores) if scores else None,
            self_test_pass_rate=_self_test_rate(submissions),
            improvement_completed=completed,
            improvement_total=total,
            improvement_completion_rate=(
                round(completed / total, 4) if total else None
            ),
            pending_improvement_count=pending,
        ),
        recent_submissions=[_summary(item) for item in submissions[:5]],
    )


def code_trends(
    db: Session,
    user: User,
    days: int,
) -> CodeTrendsOut:
    start, end, timezone = _local_range(user, days)
    submissions = _submissions(db, user, start, end)
    scored = _scored(submissions)
    evaluations = _evaluation_map(db, submissions)
    completed, total, _pending = _improvement_stats(
        db, user, [item.id for item in submissions]
    )
    scores = [item.latest_score for item in scored if item.latest_score is not None]

    by_day: dict[date, list[CodeSubmission]] = defaultdict(list)
    for submission in submissions:
        by_day[_local_date(submission.created_at, user)].append(submission)

    points: list[CodeTrendPoint] = []
    for day in sorted(by_day):
        day_submissions = by_day[day]
        day_scored = _scored(day_submissions)
        day_scores = [
            item.latest_score
            for item in day_scored
            if item.latest_score is not None
        ]
        day_evaluations = [
            evaluations[item.current_evaluation_id]
            for item in day_scored
            if item.current_evaluation_id in evaluations
        ]
        points.append(
            CodeTrendPoint(
                date=day,
                submission_count=len(day_submissions),
                scored_submission_count=len(day_scored),
                average_score=(
                    round(sum(day_scores) / len(day_scores), 2)
                    if day_scores
                    else None
                ),
                highest_score=max(day_scores) if day_scores else None,
                self_test_pass_rate=_self_test_rate(day_submissions),
                average_dimensions=_dimension_averages(day_evaluations),
            )
        )

    return CodeTrendsOut(
        range=PracticeRange(
            days=days,
            start_date=start,
            end_date=end,
            timezone=timezone,
        ),
        submission_count=len(submissions),
        scored_submission_count=len(scored),
        average_score=round(sum(scores) / len(scores), 2) if scores else None,
        highest_score=max(scores) if scores else None,
        self_test_pass_rate=_self_test_rate(submissions),
        improvement_completed=completed,
        improvement_total=total,
        improvement_completion_rate=(
            round(completed / total, 4) if total else None
        ),
        points=points,
        recent_submissions=[_summary(item) for item in submissions[:5]],
    )
