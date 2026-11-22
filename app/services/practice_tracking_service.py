from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.errors import AppError
from app.core.versioning import ensure_version, resolve_expected_version
from app.models.practice import (
    CodeEvaluation,
    CodeFollowup,
    CodeImprovement,
    CodeSubmission,
)
from app.models.user import User
from app.schemas.practice import (
    CodeFollowupOut,
    CodeImprovementOut,
    CodeImprovementUpdate,
    FollowupAnswer,
)


def _naive_utcnow() -> datetime:
    return datetime.now(UTC).replace(tzinfo=None)


def materialize_evaluation(
    db: Session,
    evaluation: CodeEvaluation,
    submission: CodeSubmission,
    output,
) -> None:
    """Create persisted improvement/followup rows for one accepted review."""
    existing = db.scalar(
        select(func.count())
        .select_from(CodeImprovement)
        .where(CodeImprovement.evaluation_id == evaluation.id)
    )
    if existing:
        return

    for index, item in enumerate(output.improvements, start=1):
        db.add(
            CodeImprovement(
                user_id=evaluation.user_id,
                evaluation_id=evaluation.id,
                submission_id=submission.id,
                order_no=index,
                title=item.title,
                action=item.action,
                how=item.how,
                verify=item.verify,
                evidence_json=[
                    evidence.model_dump(mode="json")
                    for evidence in item.evidence
                ],
                status="open",
                version=1,
            )
        )

    for index, item in enumerate(output.followups, start=1):
        db.add(
            CodeFollowup(
                user_id=evaluation.user_id,
                evaluation_id=evaluation.id,
                submission_id=submission.id,
                order_no=index,
                question=item.question,
                context=item.context,
                version=1,
            )
        )


def improvement_out(
    db: Session,
    improvement: CodeImprovement,
) -> CodeImprovementOut:
    evaluation = db.get(CodeEvaluation, improvement.evaluation_id)
    submission = db.get(CodeSubmission, improvement.submission_id)
    if evaluation is None or submission is None:
        raise AppError("IMPROVEMENT_NOT_FOUND", "改进项不存在", status_code=404)
    return CodeImprovementOut(
        id=improvement.id,
        evaluation_id=improvement.evaluation_id,
        submission_id=improvement.submission_id,
        sequence_no=evaluation.sequence_no,
        problem_title=submission.problem_title,
        submission_created_at=submission.created_at,
        order_no=improvement.order_no,
        title=improvement.title,
        action=improvement.action,
        how=improvement.how,
        verify=improvement.verify,
        evidence=list(improvement.evidence_json or []),
        status=improvement.status,
        linked_submission_id=improvement.linked_submission_id,
        version=improvement.version,
        completed_at=improvement.completed_at,
        created_at=improvement.created_at,
        updated_at=improvement.updated_at,
    )


def list_improvements(
    db: Session,
    user: User,
    *,
    status: str,
    limit: int,
    offset: int,
) -> tuple[list[CodeImprovementOut], int]:
    conditions = [
        CodeImprovement.user_id == user.id,
        CodeEvaluation.is_current.is_(True),
    ]
    if status != "all":
        conditions.append(CodeImprovement.status == status)
    base = (
        select(CodeImprovement)
        .join(
            CodeEvaluation,
            CodeEvaluation.id == CodeImprovement.evaluation_id,
        )
        .where(*conditions)
    )
    total = int(
        db.scalar(
            select(func.count())
            .select_from(CodeImprovement)
            .join(
                CodeEvaluation,
                CodeEvaluation.id == CodeImprovement.evaluation_id,
            )
            .where(*conditions)
        )
        or 0
    )
    improvements = list(
        db.scalars(
            base.order_by(
                CodeImprovement.updated_at.desc(),
                CodeImprovement.id.desc(),
            )
            .offset(offset)
            .limit(limit)
        )
    )
    return [improvement_out(db, item) for item in improvements], total


def update_improvement(
    db: Session,
    user: User,
    improvement_id: str,
    payload: CodeImprovementUpdate,
    *,
    if_match: str | None = None,
) -> CodeImprovementOut:
    improvement = db.scalar(
        select(CodeImprovement).where(
            CodeImprovement.id == improvement_id,
            CodeImprovement.user_id == user.id,
        )
    )
    if improvement is None:
        raise AppError("IMPROVEMENT_NOT_FOUND", "改进项不存在", status_code=404)
    expected = resolve_expected_version(if_match, payload.version)
    ensure_version(improvement.version, expected)

    linked_provided = "linked_submission_id" in payload.model_fields_set
    if linked_provided and payload.linked_submission_id is not None:
        if payload.status != "completed":
            raise AppError(
                "INVALID_IMPROVEMENT_STATE",
                "只有已完成的改进项可以关联后续提交",
                status_code=422,
            )
        linked = db.scalar(
            select(CodeSubmission).where(
                CodeSubmission.id == payload.linked_submission_id,
                CodeSubmission.user_id == user.id,
            )
        )
        if linked is None:
            raise AppError(
                "SUBMISSION_NOT_FOUND",
                "关联的后续提交不存在",
                status_code=404,
            )
        original = db.get(CodeSubmission, improvement.submission_id)
        if (
            original is None
            or linked.id == original.id
            or linked.created_at < original.created_at
        ):
            raise AppError(
                "INVALID_LINKED_SUBMISSION",
                "关联提交必须是原提交之后的提交",
                status_code=422,
            )

    improvement.status = payload.status
    if linked_provided:
        improvement.linked_submission_id = payload.linked_submission_id
    if payload.status == "completed":
        improvement.completed_at = _naive_utcnow()
    else:
        improvement.completed_at = None
        improvement.linked_submission_id = None
    improvement.version += 1
    db.commit()
    db.refresh(improvement)
    return improvement_out(db, improvement)


def _followup_out(
    db: Session,
    followup: CodeFollowup,
) -> CodeFollowupOut:
    evaluation = db.get(CodeEvaluation, followup.evaluation_id)
    submission = db.get(CodeSubmission, followup.submission_id)
    if evaluation is None or submission is None:
        raise AppError("FOLLOWUP_NOT_FOUND", "追问不存在", status_code=404)
    return CodeFollowupOut(
        id=followup.id,
        evaluation_id=followup.evaluation_id,
        submission_id=followup.submission_id,
        sequence_no=evaluation.sequence_no,
        problem_title=submission.problem_title,
        order_no=followup.order_no,
        question=followup.question,
        context=followup.context,
        answer=followup.answer,
        answered_at=followup.answered_at,
        version=followup.version,
        created_at=followup.created_at,
        updated_at=followup.updated_at,
    )


def list_followups(
    db: Session,
    user: User,
    evaluation_id: str,
) -> list[CodeFollowupOut]:
    evaluation = db.scalar(
        select(CodeEvaluation).where(
            CodeEvaluation.id == evaluation_id,
            CodeEvaluation.user_id == user.id,
        )
    )
    if evaluation is None:
        raise AppError("EVALUATION_NOT_FOUND", "评审不存在", status_code=404)
    followups = list(
        db.scalars(
            select(CodeFollowup)
            .where(
                CodeFollowup.evaluation_id == evaluation.id,
                CodeFollowup.user_id == user.id,
            )
            .order_by(CodeFollowup.order_no)
        )
    )
    return [_followup_out(db, item) for item in followups]


def answer_followup(
    db: Session,
    user: User,
    followup_id: str,
    payload: FollowupAnswer,
    *,
    if_match: str | None = None,
) -> CodeFollowupOut:
    followup = db.scalar(
        select(CodeFollowup).where(
            CodeFollowup.id == followup_id,
            CodeFollowup.user_id == user.id,
        )
    )
    if followup is None:
        raise AppError("FOLLOWUP_NOT_FOUND", "追问不存在", status_code=404)
    expected = resolve_expected_version(if_match, payload.version)
    ensure_version(followup.version, expected)
    answer = payload.answer.strip()
    if not answer:
        raise AppError("INVALID_FOLLOWUP_ANSWER", "回答不能为空", status_code=422)
    followup.answer = answer
    followup.answered_at = _naive_utcnow()
    followup.version += 1
    db.commit()
    db.refresh(followup)
    return _followup_out(db, followup)


def evaluation_tracking(
    db: Session,
    evaluation: CodeEvaluation,
) -> tuple[list[dict] | None, list[dict] | None]:
    improvements = list(
        db.scalars(
            select(CodeImprovement)
            .where(CodeImprovement.evaluation_id == evaluation.id)
            .order_by(CodeImprovement.order_no)
        )
    )
    followups = list(
        db.scalars(
            select(CodeFollowup)
            .where(CodeFollowup.evaluation_id == evaluation.id)
            .order_by(CodeFollowup.order_no)
        )
    )
    if not improvements and not followups:
        return None, None
    improvement_data = [
        _json_ready(improvement_out(db, item).model_dump(mode="python"))
        for item in improvements
    ]
    followup_data = [
        _json_ready(_followup_out(db, item).model_dump(mode="python"))
        for item in followups
    ]
    return improvement_data, followup_data


def _json_ready(value: Any) -> Any:
    if isinstance(value, datetime):
        return (
            value.replace(tzinfo=UTC)
            .isoformat(timespec="milliseconds")
            .replace("+00:00", "Z")
        )
    if isinstance(value, dict):
        return {key: _json_ready(item) for key, item in value.items()}
    if isinstance(value, list):
        return [_json_ready(item) for item in value]
    return value
