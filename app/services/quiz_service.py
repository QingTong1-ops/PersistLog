from __future__ import annotations

import copy
import logging
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session
from sqlalchemy.orm.attributes import flag_modified

from app.ai.harness import AIGateway
from app.ai.tasks.quiz import (
    build_quiz_feedback_spec,
    build_quiz_generation_spec,
    get_quiz_provider,
)
from app.core.errors import AppError
from app.models.profile import JobTarget, UserProfile
from app.models.quiz import (
    Mistake,
    QuizAnswer,
    QuizFollowup,
    QuizQuestion,
    QuizSession,
)
from app.models.review import KnowledgePoint, MistakeKnowledgePoint
from app.models.route import Task
from app.models.route_generation import RouteGenerationRequest
from app.models.system import Job
from app.models.user import User
from app.schemas.quiz import (
    FollowupAnswerRequest,
    QuizAnswerOut,
    QuizFeedbackData,
    QuizFeedbackOut,
    QuizFollowupOut,
    QuizProgress,
    QuizQuestionOut,
    QuizSessionOut,
    SubmitAnswerRequest,
    TimerAction,
)
from app.services import capability_service, consent_service, planning_service

logger = logging.getLogger(__name__)

QUIZ_QUESTION_COUNT = 4
QUIZ_TIME_LIMIT_SECONDS = 600
QUIZ_MISTAKE_THRESHOLD = 60
QUIZ_GENERATION_STALE_AFTER = timedelta(minutes=15)
SCORE_WEIGHTS = {
    "accuracy": 0.35,
    "completeness": 0.25,
    "depth": 0.20,
    "structure": 0.20,
}


def _now() -> datetime:
    return datetime.now(UTC).replace(tzinfo=None)


def _job_steps() -> list[dict]:
    return [
        {"order": 1, "name": "准备上下文", "status": "pending"},
        {"order": 2, "name": "生成今日问题", "status": "pending"},
        {"order": 3, "name": "保存题目", "status": "pending"},
    ]


def _feedback_steps() -> list[dict]:
    return [
        {"order": 1, "name": "读取题目与回答", "status": "pending"},
        {"order": 2, "name": "AI 评审", "status": "pending"},
        {"order": 3, "name": "计算分数与错题", "status": "pending"},
        {"order": 4, "name": "保存反馈", "status": "pending"},
    ]


def _set_step(
    job: Job,
    order: int,
    status: str,
    *,
    stage: str,
    progress: str,
    detail: str | None = None,
) -> None:
    steps = copy.deepcopy(list(job.steps_json or _job_steps()))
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


def _session_or_404(db: Session, user: User, session_id: str) -> QuizSession:
    session = db.scalar(
        select(QuizSession).where(
            QuizSession.id == session_id,
            QuizSession.user_id == user.id,
        )
    )
    if session is None:
        raise AppError("QUIZ_SESSION_NOT_FOUND", "提问会话不存在", status_code=404)
    return session


def _question_or_404(
    db: Session, session: QuizSession, question_id: str
) -> QuizQuestion:
    question = db.scalar(
        select(QuizQuestion).where(
            QuizQuestion.id == question_id,
            QuizQuestion.session_id == session.id,
            QuizQuestion.user_id == session.user_id,
        )
    )
    if question is None:
        raise AppError("QUIZ_QUESTION_NOT_FOUND", "题目不存在", status_code=404)
    return question


def _answer_for_question(
    db: Session, question: QuizQuestion
) -> QuizAnswer | None:
    return db.scalar(
        select(QuizAnswer).where(QuizAnswer.question_id == question.id)
    )


def _followups_for_answer(
    db: Session, answer: QuizAnswer
) -> list[QuizFollowup]:
    return list(
        db.scalars(
            select(QuizFollowup)
            .where(QuizFollowup.answer_id == answer.id)
            .order_by(QuizFollowup.order_no)
        )
    )


def _feedback_out(answer: QuizAnswer) -> QuizFeedbackOut | None:
    if not answer.feedback_json:
        return None
    return QuizFeedbackOut.model_validate(answer.feedback_json)


def _answer_out(db: Session, answer: QuizAnswer) -> QuizAnswerOut:
    return QuizAnswerOut(
        id=answer.id,
        question_id=answer.question_id,
        version=answer.version,
        status=answer.status,
        answer_text=answer.answer_text,
        elapsed_seconds=answer.elapsed_seconds,
        submitted_at=answer.submitted_at,
        feedback_status=answer.feedback_status,
        score=answer.score,
        feedback=_feedback_out(answer),
        followups=[
            _followup_out(item) for item in _followups_for_answer(db, answer)
        ],
        mistake_id=answer.mistake_id,
        error_code=answer.error_code,
        created_at=answer.created_at,
        updated_at=answer.updated_at,
    )


def _followup_out(followup: QuizFollowup) -> QuizFollowupOut:
    return QuizFollowupOut(
        id=followup.id,
        answer_id=followup.answer_id,
        order_no=followup.order_no,
        question_text=followup.question_text,
        context=followup.context,
        answer_text=followup.answer_text,
        status=followup.status,
        feedback_status=followup.feedback_status,
        score=followup.score,
        feedback=(
            QuizFeedbackOut.model_validate(followup.feedback_json)
            if followup.feedback_json
            else None
        ),
        mistake_id=followup.mistake_id,
        error_code=followup.error_code,
        created_at=followup.created_at,
        updated_at=followup.updated_at,
    )


def _elapsed(session: QuizSession) -> int:
    elapsed = session.elapsed_seconds
    if session.started_at is not None and session.paused_at is None:
        elapsed += max(0, int((_now() - session.started_at).total_seconds()))
    return elapsed


def _session_out(db: Session, session: QuizSession) -> QuizSessionOut:
    questions = list(
        db.scalars(
            select(QuizQuestion)
            .where(QuizQuestion.session_id == session.id)
            .order_by(QuizQuestion.order_no)
        )
    )
    answers = {
        item.question_id: item
        for item in db.scalars(
            select(QuizAnswer).where(QuizAnswer.session_id == session.id)
        )
    }
    answered = sum(
        1 for item in answers.values() if item.status == "submitted"
    )
    current = next(
        (
            question.id
            for question in questions
            if question.id not in answers
            or answers[question.id].status != "submitted"
        ),
        None,
    )
    elapsed = _elapsed(session)
    completed = (
        session.status == "completed"
        or (bool(questions) and answered == len(questions))
    )
    return QuizSessionOut(
        id=session.id,
        session_date=session.session_date,
        sequence_no=session.sequence_no,
        status=session.status,
        question_count=session.question_count,
        timezone=session.timezone,
        time_limit_seconds=session.time_limit_seconds,
        elapsed_seconds=elapsed,
        remaining_seconds=max(0, session.time_limit_seconds - elapsed),
        started_at=session.started_at,
        completed_at=session.completed_at,
        paused_at=session.paused_at,
        is_paused=session.paused_at is not None,
        context=dict(session.context_json or {}),
        source_summary=dict(session.source_summary_json or {}),
        progress=QuizProgress(
            answered=answered,
            total=len(questions),
            current_question_id=current,
            completed=completed,
        ),
        questions=[
            QuizQuestionOut(
                id=question.id,
                order_no=question.order_no,
                question_type=question.question_type,
                question_text=question.question_text,
                hint=question.hint,
                source_type=question.source_type,
                source_id=question.source_id,
                capability_code=question.capability_code,
                knowledge_point=question.knowledge_point,
                status=question.status,
                answer=(
                    _answer_out(db, answers[question.id])
                    if question.id in answers
                    else None
                ),
            )
            for question in questions
        ],
        error_code=session.error_code,
        error_detail=session.error_detail,
        created_at=session.created_at,
        updated_at=session.updated_at,
    )


def _build_context(
    db: Session, user: User, session_date: date
) -> tuple[dict, dict, dict]:
    tasks = list(
        db.scalars(
            select(Task)
            .where(
                Task.user_id == user.id,
                Task.planned_date == session_date,
                Task.status == "active",
                Task.deleted_at.is_(None),
            )
            .order_by(Task.priority, Task.id)
            .limit(20)
        )
    )
    mistakes = list(
        db.scalars(
            select(Mistake)
            .where(Mistake.user_id == user.id)
            .order_by(Mistake.created_at.desc())
            .limit(10)
        )
    )
    targets = list(
        db.scalars(
            select(JobTarget)
            .where(JobTarget.user_id == user.id, JobTarget.status == "active")
            .order_by(JobTarget.is_primary.desc(), JobTarget.created_at)
            .limit(3)
        )
    )
    profile = db.get(UserProfile, user.id)
    resume_requests = list(
        db.scalars(
            select(RouteGenerationRequest)
            .where(RouteGenerationRequest.user_id == user.id)
            .order_by(RouteGenerationRequest.created_at.desc())
            .limit(3)
        )
    )
    resume_context = []
    for request in resume_requests:
        data = request.input_json or {}
        if data.get("resume_summary") or data.get("project_summary"):
            resume_context.append(
                {
                    "request_id": request.id,
                    "resume_summary": data.get("resume_summary"),
                    "project_summary": data.get("project_summary"),
                }
            )
    capability_codes = sorted(
        {
            normalized
            for task in tasks
            for code in (task.capability_tags_json or [])
            if code
            and (
                normalized := capability_service.normalize_capability_code(
                    db, code
                )
            )
        }
    )
    context = {
        "session_date": session_date.isoformat(),
        "today_tasks": [
            {
                "id": task.id,
                "title": task.title,
                "task_type": task.task_type,
                "deliverable": task.deliverable,
                "capability_tags": list(task.capability_tags_json or []),
            }
            for task in tasks
        ],
        "mistakes": [
            {
                "id": item.id,
                "question_text": item.question_text,
                "knowledge_point": item.knowledge_point,
            }
            for item in mistakes
        ],
        "job_targets": [{"id": item.id, "title": item.title} for item in targets],
        "profile": (
            {
                "user_id": user.id,
                "bio": profile.bio,
                "tech_stack": list(profile.tech_stack_json or []),
            }
            if profile
            else None
        ),
        "resume_project": resume_context,
        "capability_codes": capability_codes,
    }
    allowed = {
        "today_task": [item.id for item in tasks],
        "mistake": [item.id for item in mistakes],
        "job_target": [item.id for item in targets],
        "profile": [user.id] if profile else [],
        "resume_project": [item["request_id"] for item in resume_context],
        "capability": capability_codes,
    }
    summary = {
        "today_task": len(tasks),
        "mistake": len(mistakes),
        "job_target": len(targets),
        "profile": 1 if profile else 0,
        "resume_project": len(resume_context),
        "capability": len(capability_codes),
    }
    return context, allowed, summary


def _enqueue_generation(db: Session, session: QuizSession, job: Job) -> None:
    from app.worker.celery_app import celery_app

    if celery_app.conf.task_always_eager:
        process_generation(db, session.id, job.id)
        return
    from app.worker.tasks import quiz_tasks

    try:
        quiz_tasks.process_quiz_generation_task.delay(job.id, session.id)
    except Exception:  # noqa: BLE001
        logger.warning("quiz broker unavailable, processing inline", exc_info=True)
        process_generation(db, session.id, job.id)


def get_or_create_today(
    db: Session,
    user: User,
    on_date: date | None = None,
    *,
    restart: bool = False,
) -> QuizSessionOut:
    session_date = on_date or planning_service.logical_today(db, user)
    existing = db.scalar(
        select(QuizSession)
        .where(
            QuizSession.user_id == user.id,
            QuizSession.session_date == session_date,
        )
        .order_by(QuizSession.sequence_no.desc())
    )
    if existing is not None and not restart:
        return _session_out(db, existing)
    sequence_no = existing.sequence_no + 1 if existing is not None else 1

    consent_service.require_consent(db, user, "ai_quiz_feedback")
    context, _allowed, summary = _build_context(db, user, session_date)
    session = QuizSession(
        user_id=user.id,
        session_date=session_date,
        sequence_no=sequence_no,
        status="queued",
        question_count=0,
        timezone=user.timezone,
        time_limit_seconds=QUIZ_TIME_LIMIT_SECONDS,
        context_json=context,
        source_summary_json=summary,
    )
    db.add(session)
    db.flush()
    job = Job(
        user_id=user.id,
        job_type="quiz_generation",
        status="queued",
        stage="queued",
        steps_json=_job_steps(),
        progress=Decimal("0.05"),
        attempt=1,
        max_attempts=2,
        retryable=True,
        result_ref=f"quiz_session:{session.id}",
    )
    db.add(job)
    db.flush()
    session.job_id = job.id
    db.commit()
    db.refresh(session)
    db.refresh(job)
    _enqueue_generation(db, session, job)
    db.refresh(session)
    return _session_out(db, session)


def get_session(db: Session, user: User, session_id: str) -> QuizSessionOut:
    return _session_out(db, _session_or_404(db, user, session_id))


def retry_generation(
    db: Session,
    user: User,
    session_id: str,
) -> QuizSessionOut:
    session = _session_or_404(db, user, session_id)
    if session.status == "generating":
        if session.updated_at > _now() - QUIZ_GENERATION_STALE_AFTER:
            raise AppError(
                "QUIZ_GENERATION_IN_PROGRESS",
                "题目仍在生成中",
                status_code=409,
                retryable=True,
            )
        if session.job_id:
            stale_job = db.get(Job, session.job_id)
            if stale_job is not None:
                stale_job.status = "failed"
                stale_job.retryable = True
                stale_job.error_json = {
                    "code": "QUIZ_GENERATION_TIMEOUT",
                    "message": "题目生成超过 15 分钟未完成",
                }
        session.status = "failed"
        session.error_code = "QUIZ_GENERATION_TIMEOUT"
        session.error_detail = "题目生成超过 15 分钟未完成，已允许重试"
        db.commit()
        db.refresh(session)
    if session.status != "failed":
        raise AppError(
            "QUIZ_NOT_RETRYABLE",
            "当前提问会话不可重试",
            status_code=409,
        )
    consent_service.require_consent(db, user, "ai_quiz_feedback")
    job = Job(
        user_id=user.id,
        job_type="quiz_generation",
        status="queued",
        stage="queued",
        steps_json=_job_steps(),
        progress=Decimal("0.05"),
        attempt=1,
        max_attempts=2,
        retryable=True,
        result_ref=f"quiz_session:{session.id}",
    )
    db.add(job)
    db.flush()
    session.job_id = job.id
    session.status = "queued"
    session.error_code = None
    session.error_detail = None
    db.commit()
    db.refresh(session)
    _enqueue_generation(db, session, job)
    db.refresh(session)
    return _session_out(db, session)


def process_generation(
    db: Session,
    session_id: str,
    job_id: str,
) -> None:
    session = db.scalar(
        select(QuizSession).where(QuizSession.id == session_id).with_for_update()
    )
    job = db.get(Job, job_id)
    if session is None or job is None or session.status != "queued":
        db.rollback()
        return
    user = db.get(User, session.user_id)
    if user is None:
        _fail_session(db, session, job, "USER_NOT_FOUND", "用户不存在")
        return
    session.status = "generating"
    job.status = "running"
    job.started_at = _now()
    _set_step(job, 1, "succeeded", stage="preparing", progress="0.20")
    _set_step(job, 2, "running", stage="generating", progress="0.50")
    db.commit()

    payload = {
        "context": session.context_json,
        "allowed_sources": {
            "today_task": [
                item.get("id")
                for item in (session.context_json or {}).get("today_tasks", [])
            ],
            "mistake": [
                item.get("id")
                for item in (session.context_json or {}).get("mistakes", [])
            ],
            "job_target": [
                item.get("id")
                for item in (session.context_json or {}).get("job_targets", [])
            ],
            "profile": [user.id]
            if (session.context_json or {}).get("profile")
            else [],
            "resume_project": [
                item.get("request_id")
                for item in (session.context_json or {}).get("resume_project", [])
            ],
            "capability": (session.context_json or {}).get("capability_codes", []),
        },
    }
    provider = get_quiz_provider()
    try:
        result = AIGateway(provider, db).run(
            build_quiz_generation_spec(),
            payload,
            user=user,
        )
    except AppError as exc:
        _fail_session(db, session, job, exc.code, exc.message)
        return
    except Exception as exc:  # noqa: BLE001
        logger.exception("quiz generation failed")
        _fail_session(
            db,
            session,
            job,
            "QUIZ_GENERATION_FAILED",
            type(exc).__name__,
        )
        return

    if result.needs_review:
        _fail_session(
            db,
            session,
            job,
            "AI_OUTPUT_NEEDS_REVIEW",
            "题目生成需要人工复核",
        )
        return

    for index, item in enumerate(result.data.questions, start=1):
        db.add(
            QuizQuestion(
                session_id=session.id,
                user_id=user.id,
                order_no=index,
                question_type=item.question_type,
                question_text=item.text,
                hint=item.hint,
                source_type=item.source_type,
                source_id=item.source_id,
                capability_code=capability_service.normalize_capability_code(
                    db, item.capability_code
                ),
                knowledge_point=item.knowledge_point,
                status="pending",
            )
        )
    session.status = "ready"
    session.question_count = len(result.data.questions)
    session.started_at = _now()
    session.current_question_id = None
    session.error_code = None
    session.error_detail = None
    session.source_summary_json = {
        **(session.source_summary_json or {}),
        "generated": {
            "total": len(result.data.questions),
            "by_source": {
                source: sum(
                    1
                    for item in result.data.questions
                    if item.source_type == source
                )
                for source in {item.source_type for item in result.data.questions}
            },
        },
    }
    job.status = "succeeded"
    job.finished_at = _now()
    job.retryable = False
    _set_step(job, 2, "succeeded", stage="saving", progress="0.85")
    _set_step(job, 3, "succeeded", stage="completed", progress="1.00")
    db.commit()


def _fail_session(
    db: Session,
    session: QuizSession,
    job: Job,
    code: str,
    message: str,
) -> None:
    session.status = "failed"
    session.error_code = code
    session.error_detail = message[:2000]
    job.status = "failed"
    job.retryable = True
    job.error_json = {"code": code, "message": message}
    job.finished_at = _now()
    steps = copy.deepcopy(list(job.steps_json or _job_steps()))
    for item in steps:
        if item.get("status") in {"pending", "running"}:
            item["status"] = "failed"
            item["detail"] = message[:300]
            break
    job.steps_json = steps
    flag_modified(job, "steps_json")
    db.commit()


def _ensure_ready(session: QuizSession) -> None:
    if session.status != "ready":
        raise AppError(
            "QUIZ_NOT_READY",
            "提问会话尚未就绪",
            status_code=409,
        )


def save_draft(
    db: Session,
    user: User,
    session_id: str,
    question_id: str,
    answer_text: str,
    version: int | None,
) -> QuizAnswerOut:
    session = _session_or_404(db, user, session_id)
    _ensure_ready(session)
    question = _question_or_404(db, session, question_id)
    text = answer_text.strip()
    if not text:
        raise AppError("EMPTY_QUIZ_ANSWER", "回答不能为空", status_code=422)
    answer = _answer_for_question(db, question)
    if answer is not None and answer.status == "submitted":
        raise AppError(
            "QUIZ_ANSWER_ALREADY_SUBMITTED",
            "题目已提交，不能修改草稿",
            status_code=409,
        )
    if answer is None:
        answer = QuizAnswer(
            question_id=question.id,
            session_id=session.id,
            user_id=user.id,
            version=1,
            status="draft",
            answer_text=text,
            feedback_status="not_started",
        )
        db.add(answer)
    else:
        if version is None or version != answer.version:
            raise AppError(
                "VERSION_CONFLICT",
                "回答版本已变化，请刷新后重试",
                status_code=409,
            )
        answer.answer_text = text
        answer.version += 1
    question.status = "draft"
    db.commit()
    db.refresh(answer)
    return _answer_out(db, answer)


def submit_answer(
    db: Session,
    user: User,
    session_id: str,
    question_id: str,
    payload: SubmitAnswerRequest,
) -> QuizAnswerOut:
    session = _session_or_404(db, user, session_id)
    _ensure_ready(session)
    question = _question_or_404(db, session, question_id)
    answer = _answer_for_question(db, question)
    text = payload.answer_text.strip()
    if not text:
        raise AppError("EMPTY_QUIZ_ANSWER", "回答不能为空", status_code=422)
    if answer is not None and answer.status == "submitted":
        raise AppError(
            "QUIZ_ANSWER_ALREADY_SUBMITTED",
            "题目已提交，不能重复提交",
            status_code=409,
        )
    if answer is None:
        answer = QuizAnswer(
            question_id=question.id,
            session_id=session.id,
            user_id=user.id,
            version=1,
            status="submitted",
            answer_text=text,
            elapsed_seconds=payload.elapsed_seconds,
            submitted_at=_now(),
            feedback_status="queued",
        )
        db.add(answer)
    else:
        if payload.version is None or payload.version != answer.version:
            raise AppError(
                "VERSION_CONFLICT",
                "回答版本已变化，请刷新后重试",
                status_code=409,
            )
        answer.answer_text = text
        answer.elapsed_seconds = payload.elapsed_seconds
        answer.status = "submitted"
        answer.submitted_at = _now()
        answer.feedback_status = "queued"
    question.status = "answered"
    db.flush()

    job = Job(
        user_id=user.id,
        job_type="quiz_feedback",
        status="queued",
        stage="queued",
        steps_json=_feedback_steps(),
        progress=Decimal("0.05"),
        attempt=1,
        max_attempts=2,
        retryable=True,
        result_ref=f"quiz_answer:{answer.id}",
    )
    db.add(job)
    db.flush()
    answer.job_id = job.id
    db.flush()
    _refresh_session_progress(db, session)
    db.commit()
    db.refresh(answer)
    _enqueue_feedback(db, answer, job)
    db.refresh(answer)
    return _answer_out(db, answer)


def _refresh_session_progress(db: Session, session: QuizSession) -> None:
    questions = list(
        db.scalars(
            select(QuizQuestion)
            .where(QuizQuestion.session_id == session.id)
            .order_by(QuizQuestion.order_no)
        )
    )
    answers = {
        item.question_id: item
        for item in db.scalars(
            select(QuizAnswer).where(QuizAnswer.session_id == session.id)
        )
    }
    current = next(
        (
            question.id
            for question in questions
            if question.id not in answers or answers[question.id].status != "submitted"
        ),
        None,
    )
    session.current_question_id = current
    if questions and all(
        answers.get(question.id) and answers[question.id].status == "submitted"
        for question in questions
    ):
        session.status = "completed"
        session.completed_at = session.completed_at or _now()
        if session.started_at is not None and session.paused_at is None:
            session.elapsed_seconds += max(
                0, int((_now() - session.started_at).total_seconds())
            )
            session.started_at = None
    db.flush()


def _enqueue_feedback(db: Session, answer: QuizAnswer, job: Job) -> None:
    from app.worker.celery_app import celery_app

    if celery_app.conf.task_always_eager:
        process_answer_feedback(db, answer.id, job.id)
        return
    from app.worker.tasks import quiz_tasks

    try:
        quiz_tasks.process_quiz_feedback_task.delay(job.id, answer.id)
    except Exception:  # noqa: BLE001
        logger.warning("quiz feedback broker unavailable, processing inline", exc_info=True)
        process_answer_feedback(db, answer.id, job.id)


def _compute_score(data: QuizFeedbackData) -> int:
    scores = {
        "accuracy": data.dimensions.accuracy.score,
        "completeness": data.dimensions.completeness.score,
        "depth": data.dimensions.depth.score,
        "structure": data.dimensions.structure.score,
    }
    return round(sum(scores[name] * weight for name, weight in SCORE_WEIGHTS.items()))


def _feedback_json(data: QuizFeedbackData, score: int) -> dict:
    return {
        "score": score,
        "summary": data.summary,
        "dimensions": data.dimensions.model_dump(mode="json"),
        "strengths": list(data.strengths),
        "gaps": list(data.gaps),
        "reference_points": list(data.reference_points),
        "followups": list(data.followups),
    }


def _create_mistake(
    db: Session,
    *,
    user_id: str,
    source_type: str,
    source_id: str,
    question_text: str,
    question_type: str,
    knowledge_point: str | None,
    original_answer: str,
    data: QuizFeedbackData,
    feedback: dict,
) -> str:
    existing = db.scalar(
        select(Mistake).where(
            Mistake.user_id == user_id,
            Mistake.source_type == source_type,
            Mistake.source_id == source_id,
        )
    )
    if existing is not None:
        return existing.id
    mistake = Mistake(
        user_id=user_id,
        source_type=source_type,
        source_id=source_id,
        question_text=question_text,
        question_type=question_type,
        knowledge_point=knowledge_point,
        original_answer=original_answer,
        reference_points_json=list(data.reference_points),
        feedback_json=feedback,
        mistake_type="low_score",
        status="new",
        stage=0,
        state="learning",
        next_due_date=_now().date() + timedelta(days=1),
        interval_version=1,
        estimated_minutes=5,
    )
    db.add(mistake)
    db.flush()
    if knowledge_point:
        normalized = " ".join(knowledge_point.strip().casefold().split())
        point = db.scalar(
            select(KnowledgePoint).where(
                KnowledgePoint.user_id == user_id,
                KnowledgePoint.normalized_name == normalized,
            )
        )
        if point is None:
            point = KnowledgePoint(
                user_id=user_id,
                name=knowledge_point.strip()[:200],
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
    return mistake.id


def process_answer_feedback(
    db: Session,
    answer_id: str,
    job_id: str,
) -> None:
    answer = db.scalar(
        select(QuizAnswer).where(QuizAnswer.id == answer_id).with_for_update()
    )
    job = db.get(Job, job_id)
    if answer is None or job is None or answer.feedback_status != "queued":
        db.rollback()
        return
    question = db.get(QuizQuestion, answer.question_id)
    user = db.get(User, answer.user_id)
    if question is None or user is None:
        answer.feedback_status = "failed"
        answer.error_code = "QUIZ_QUESTION_NOT_FOUND"
        db.commit()
        return
    if answer.status != "submitted":
        db.rollback()
        return
    answer.feedback_status = "running"
    job.status = "running"
    job.started_at = _now()
    _set_step(job, 1, "succeeded", stage="preparing", progress="0.15")
    _set_step(job, 2, "running", stage="reviewing", progress="0.50")
    db.commit()

    payload = {
        "question_text": question.question_text,
        "question_type": question.question_type,
        "hint": question.hint,
        "knowledge_point": question.knowledge_point,
        "answer_text": answer.answer_text,
        "is_followup": False,
    }
    provider = get_quiz_provider()
    try:
        result = AIGateway(provider, db).run(
            build_quiz_feedback_spec(),
            payload,
            user=user,
        )
    except AppError as exc:
        _fail_feedback(db, answer, job, exc.code, exc.message)
        return
    except Exception as exc:  # noqa: BLE001
        logger.exception("quiz answer feedback failed")
        _fail_feedback(db, answer, job, "QUIZ_FEEDBACK_FAILED", type(exc).__name__)
        return
    if result.needs_review:
        _fail_feedback(
            db,
            answer,
            job,
            "AI_OUTPUT_NEEDS_REVIEW",
            "反馈需要人工复核",
        )
        return

    data: QuizFeedbackData = result.data
    score = _compute_score(data)
    feedback = _feedback_json(data, score)
    answer.score = score
    answer.dimensions_json = data.dimensions.model_dump(mode="json")
    answer.feedback_json = feedback
    answer.feedback_status = "succeeded"
    answer.error_code = None
    answer.error_detail = None
    answer.ai_run_id = result.ai_run_id
    if score < QUIZ_MISTAKE_THRESHOLD or data.dimensions.accuracy.score < QUIZ_MISTAKE_THRESHOLD:
        answer.mistake_id = _create_mistake(
            db,
            user_id=answer.user_id,
            source_type="quiz_answer",
            source_id=answer.id,
            question_text=question.question_text,
            question_type=question.question_type,
            knowledge_point=question.knowledge_point,
            original_answer=answer.answer_text,
            data=data,
            feedback=feedback,
        )
    capability_service.record_quiz_evidence(db, answer, question)
    for index, text in enumerate(data.followups[:2], start=1):
        db.add(
            QuizFollowup(
                answer_id=answer.id,
                session_id=answer.session_id,
                user_id=answer.user_id,
                order_no=index,
                question_text=text,
                context=data.summary,
                status="pending",
                feedback_status="not_started",
            )
        )
    job.status = "succeeded"
    job.finished_at = _now()
    job.retryable = False
    _set_step(job, 2, "succeeded", stage="saving", progress="0.85")
    _set_step(job, 3, "succeeded", stage="completed", progress="1.00")
    _set_step(job, 4, "succeeded", stage="completed", progress="1.00")
    db.commit()


def _fail_feedback(
    db: Session,
    answer: QuizAnswer,
    job: Job,
    code: str,
    message: str,
) -> None:
    answer.feedback_status = "failed"
    answer.error_code = code
    answer.error_detail = message[:2000]
    job.status = "failed"
    job.error_json = {"code": code, "message": message}
    job.retryable = True
    job.finished_at = _now()
    steps = copy.deepcopy(list(job.steps_json or _feedback_steps()))
    for item in steps:
        if item.get("status") in {"pending", "running"}:
            item["status"] = "failed"
            item["detail"] = message[:300]
            break
    job.steps_json = steps
    flag_modified(job, "steps_json")
    db.commit()


def retry_feedback(
    db: Session,
    user: User,
    answer_id: str,
) -> QuizAnswerOut:
    answer = db.scalar(
        select(QuizAnswer).where(
            QuizAnswer.id == answer_id,
            QuizAnswer.user_id == user.id,
        )
    )
    if answer is None:
        raise AppError("QUIZ_ANSWER_NOT_FOUND", "回答不存在", status_code=404)
    if answer.feedback_status != "failed":
        raise AppError("QUIZ_FEEDBACK_NOT_RETRYABLE", "反馈不可重试", status_code=409)
    consent_service.require_consent(db, user, "ai_quiz_feedback")
    job = Job(
        user_id=user.id,
        job_type="quiz_feedback",
        status="queued",
        stage="queued",
        steps_json=_feedback_steps(),
        progress=Decimal("0.05"),
        attempt=1,
        max_attempts=2,
        retryable=True,
        result_ref=f"quiz_answer:{answer.id}",
    )
    db.add(job)
    db.flush()
    answer.job_id = job.id
    answer.feedback_status = "queued"
    answer.error_code = None
    answer.error_detail = None
    db.commit()
    db.refresh(answer)
    _enqueue_feedback(db, answer, job)
    db.refresh(answer)
    return _answer_out(db, answer)


def get_answer(db: Session, user: User, answer_id: str) -> QuizAnswerOut:
    answer = db.scalar(
        select(QuizAnswer).where(
            QuizAnswer.id == answer_id,
            QuizAnswer.user_id == user.id,
        )
    )
    if answer is None:
        raise AppError("QUIZ_ANSWER_NOT_FOUND", "回答不存在", status_code=404)
    return _answer_out(db, answer)


def list_followups(
    db: Session,
    user: User,
    answer_id: str,
) -> list[QuizFollowupOut]:
    answer = db.scalar(
        select(QuizAnswer).where(
            QuizAnswer.id == answer_id,
            QuizAnswer.user_id == user.id,
        )
    )
    if answer is None:
        raise AppError("QUIZ_ANSWER_NOT_FOUND", "回答不存在", status_code=404)
    return [_followup_out(item) for item in _followups_for_answer(db, answer)]


def answer_followup(
    db: Session,
    user: User,
    followup_id: str,
    payload: FollowupAnswerRequest,
) -> QuizFollowupOut:
    followup = db.scalar(
        select(QuizFollowup).where(
            QuizFollowup.id == followup_id,
            QuizFollowup.user_id == user.id,
        )
    )
    if followup is None:
        raise AppError("QUIZ_FOLLOWUP_NOT_FOUND", "追问不存在", status_code=404)
    if followup.status == "answered":
        raise AppError(
            "QUIZ_FOLLOWUP_ALREADY_ANSWERED",
            "追问已回答",
            status_code=409,
        )
    text = payload.answer_text.strip()
    if not text:
        raise AppError("EMPTY_QUIZ_ANSWER", "回答不能为空", status_code=422)
    followup.answer_text = text
    followup.status = "answered"
    followup.feedback_status = "queued"
    job = Job(
        user_id=user.id,
        job_type="quiz_followup_feedback",
        status="queued",
        stage="queued",
        steps_json=_feedback_steps(),
        progress=Decimal("0.05"),
        attempt=1,
        max_attempts=2,
        retryable=True,
        result_ref=f"quiz_followup:{followup.id}",
    )
    db.add(job)
    db.flush()
    followup.job_id = job.id
    db.commit()
    _enqueue_followup_feedback(db, followup, job)
    db.refresh(followup)
    return _followup_out(followup)


def retry_followup_feedback(
    db: Session,
    user: User,
    followup_id: str,
) -> QuizFollowupOut:
    followup = db.scalar(
        select(QuizFollowup).where(
            QuizFollowup.id == followup_id,
            QuizFollowup.user_id == user.id,
        )
    )
    if followup is None:
        raise AppError("QUIZ_FOLLOWUP_NOT_FOUND", "追问不存在", status_code=404)
    if followup.feedback_status != "failed":
        raise AppError("QUIZ_FEEDBACK_NOT_RETRYABLE", "反馈不可重试", status_code=409)
    consent_service.require_consent(db, user, "ai_quiz_feedback")
    job = Job(
        user_id=user.id,
        job_type="quiz_followup_feedback",
        status="queued",
        stage="queued",
        steps_json=_feedback_steps(),
        progress=Decimal("0.05"),
        attempt=1,
        max_attempts=2,
        retryable=True,
        result_ref=f"quiz_followup:{followup.id}",
    )
    db.add(job)
    db.flush()
    followup.job_id = job.id
    followup.feedback_status = "queued"
    followup.error_code = None
    followup.error_detail = None
    db.commit()
    db.refresh(followup)
    _enqueue_followup_feedback(db, followup, job)
    db.refresh(followup)
    return _followup_out(followup)


def _enqueue_followup_feedback(
    db: Session, followup: QuizFollowup, job: Job
) -> None:
    from app.worker.celery_app import celery_app

    if celery_app.conf.task_always_eager:
        process_followup_feedback(db, followup.id, job.id)
        return
    from app.worker.tasks import quiz_tasks

    try:
        quiz_tasks.process_quiz_followup_feedback_task.delay(job.id, followup.id)
    except Exception:  # noqa: BLE001
        logger.warning("quiz followup broker unavailable, processing inline", exc_info=True)
        process_followup_feedback(db, followup.id, job.id)


def process_followup_feedback(
    db: Session,
    followup_id: str,
    job_id: str,
) -> None:
    followup = db.scalar(
        select(QuizFollowup)
        .where(QuizFollowup.id == followup_id)
        .with_for_update()
    )
    job = db.get(Job, job_id)
    if followup is None or job is None or followup.feedback_status != "queued":
        db.rollback()
        return
    answer = db.get(QuizAnswer, followup.answer_id)
    user = db.get(User, followup.user_id)
    if answer is None or user is None:
        followup.feedback_status = "failed"
        followup.error_code = "QUIZ_ANSWER_NOT_FOUND"
        db.commit()
        return
    if followup.status != "answered":
        db.rollback()
        return
    followup.feedback_status = "running"
    job.status = "running"
    job.started_at = _now()
    _set_step(job, 1, "succeeded", stage="preparing", progress="0.15")
    _set_step(job, 2, "running", stage="reviewing", progress="0.50")
    db.commit()
    payload = {
        "question_text": followup.question_text,
        "question_type": "clarification",
        "context": followup.context,
        "answer_text": followup.answer_text or "",
        "is_followup": True,
    }
    provider = get_quiz_provider()
    try:
        result = AIGateway(provider, db).run(
            build_quiz_feedback_spec(),
            payload,
            user=user,
        )
    except AppError as exc:
        _fail_followup(db, followup, job, exc.code, exc.message)
        return
    except Exception as exc:  # noqa: BLE001
        logger.exception("quiz followup feedback failed")
        _fail_followup(
            db,
            followup,
            job,
            "QUIZ_FEEDBACK_FAILED",
            type(exc).__name__,
        )
        return
    if result.needs_review:
        _fail_followup(
            db, followup, job, "AI_OUTPUT_NEEDS_REVIEW", "反馈需要人工复核"
        )
        return
    data: QuizFeedbackData = result.data
    score = _compute_score(data)
    feedback = _feedback_json(data, score)
    followup.score = score
    followup.feedback_json = feedback
    followup.feedback_status = "succeeded"
    followup.ai_run_id = result.ai_run_id
    question = db.get(QuizQuestion, answer.question_id)
    if question is not None:
        capability_service.record_quiz_followup_evidence(
            db, followup, question, score
        )
    if score < QUIZ_MISTAKE_THRESHOLD or data.dimensions.accuracy.score < QUIZ_MISTAKE_THRESHOLD:
        followup.mistake_id = _create_mistake(
            db,
            user_id=followup.user_id,
            source_type="quiz_followup",
            source_id=followup.id,
            question_text=followup.question_text,
            question_type="clarification",
            knowledge_point=None,
            original_answer=followup.answer_text or "",
            data=data,
            feedback=feedback,
        )
    job.status = "succeeded"
    job.finished_at = _now()
    job.retryable = False
    _set_step(job, 2, "succeeded", stage="saving", progress="0.85")
    _set_step(job, 3, "succeeded", stage="completed", progress="1.00")
    _set_step(job, 4, "succeeded", stage="completed", progress="1.00")
    db.commit()


def _fail_followup(
    db: Session,
    followup: QuizFollowup,
    job: Job,
    code: str,
    message: str,
) -> None:
    followup.feedback_status = "failed"
    followup.error_code = code
    followup.error_detail = message[:2000]
    job.status = "failed"
    job.error_json = {"code": code, "message": message}
    job.retryable = True
    job.finished_at = _now()
    db.commit()


def timer(
    db: Session,
    user: User,
    session_id: str,
    payload: TimerAction,
) -> QuizSessionOut:
    session = _session_or_404(db, user, session_id)
    if session.status == "completed":
        raise AppError("QUIZ_SESSION_COMPLETED", "会话已完成", status_code=409)
    if payload.action == "pause":
        if session.paused_at is None:
            if session.started_at is not None:
                session.elapsed_seconds += max(
                    0, int((_now() - session.started_at).total_seconds())
                )
            session.started_at = None
            session.paused_at = _now()
    else:
        if session.paused_at is not None:
            session.paused_at = None
            session.started_at = _now()
    db.commit()
    db.refresh(session)
    return _session_out(db, session)
