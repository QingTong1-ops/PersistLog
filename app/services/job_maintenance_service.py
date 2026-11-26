from __future__ import annotations

import copy
from datetime import UTC, datetime, timedelta
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session
from sqlalchemy.orm.attributes import flag_modified

from app.models.practice import CodeEvaluation
from app.models.quiz import QuizAnswer, QuizFollowup, QuizSession
from app.models.route_generation import RouteGenerationRequest
from app.models.system import Job

JOB_TIMEOUTS: dict[str, timedelta] = {
    "evaluation": timedelta(minutes=15),
    "route_generation": timedelta(minutes=15),
    "quiz_generation": timedelta(minutes=15),
    "quiz_feedback": timedelta(minutes=10),
    "quiz_followup_feedback": timedelta(minutes=10),
    "import_normalization": timedelta(minutes=30),
}
DEFAULT_TIMEOUT = timedelta(minutes=30)
QUEUED_TIMEOUT = timedelta(minutes=30)


def _now() -> datetime:
    return datetime.now(UTC).replace(tzinfo=None)


def _timeout(job: Job) -> timedelta:
    return JOB_TIMEOUTS.get(job.job_type, DEFAULT_TIMEOUT)


def _mark_job_failed(job: Job, now: datetime) -> None:
    job.status = "failed"
    job.retryable = True
    job.finished_at = now
    job.stage = "failed"
    job.progress = Decimal("1.00")
    job.error_json = {
        "code": "JOB_TIMEOUT",
        "message": f"任务超过 {int(_timeout(job).total_seconds() // 60)} 分钟未完成，已回收",
    }
    steps = copy.deepcopy(list(job.steps_json or []))
    for item in steps:
        if item.get("status") in {"pending", "running"}:
            item["status"] = "failed"
            item["detail"] = job.error_json["message"]
            break
    job.steps_json = steps
    flag_modified(job, "steps_json")


def _sync_domain(db: Session, job: Job) -> None:
    code = "JOB_TIMEOUT"
    message = job.error_json.get("message") if job.error_json else "任务超时"
    ref = job.result_ref or ""
    if ref.startswith("evaluation:"):
        evaluation = db.get(CodeEvaluation, ref.split(":", 1)[1])
        if evaluation is not None and evaluation.status in {"running", "queued"}:
            evaluation.status = "failed"
            evaluation.error_code = code
            evaluation.error_detail = str(message)[:2000]
    elif ref.startswith("route_generation:"):
        request = db.get(RouteGenerationRequest, ref.split(":", 1)[1])
        if request is not None and request.status in {"running", "queued"}:
            request.status = "failed"
            request.error_code = code
            request.error_detail = str(message)[:2000]
    elif ref.startswith("quiz_session:"):
        session = db.get(QuizSession, ref.split(":", 1)[1])
        if session is not None and session.status in {"queued", "generating"}:
            session.status = "failed"
            session.error_code = code
            session.error_detail = str(message)[:2000]
    elif ref.startswith("quiz_answer:"):
        answer = db.get(QuizAnswer, ref.split(":", 1)[1])
        if answer is not None and answer.feedback_status in {"queued", "running"}:
            answer.feedback_status = "failed"
            answer.error_code = code
            answer.error_detail = str(message)[:2000]
    elif ref.startswith("quiz_followup:"):
        followup = db.get(QuizFollowup, ref.split(":", 1)[1])
        if followup is not None and followup.feedback_status in {"queued", "running"}:
            followup.feedback_status = "failed"
            followup.error_code = code
            followup.error_detail = str(message)[:2000]


def reclaim_stale_jobs(
    db: Session,
    *,
    now: datetime | None = None,
    limit: int = 200,
) -> list[str]:
    now = now or _now()
    candidates = list(
        db.scalars(
            select(Job)
            .where(Job.status.in_(["queued", "running"]))
            .order_by(Job.created_at)
            .limit(limit)
        )
    )
    reclaimed: list[str] = []
    for job in candidates:
        if job.status == "running":
            started = job.started_at or job.updated_at or job.created_at
            stale = started < now - _timeout(job)
        else:
            stale = job.created_at < now - QUEUED_TIMEOUT
        if not stale:
            continue
        _mark_job_failed(job, now)
        _sync_domain(db, job)
        reclaimed.append(job.id)
    if reclaimed:
        db.commit()
    return reclaimed
