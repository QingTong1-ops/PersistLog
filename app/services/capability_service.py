from __future__ import annotations

import hashlib
import logging
from datetime import UTC, datetime
from decimal import Decimal
from uuid import uuid4

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.errors import AppError
from app.models.capability import (
    CapabilityAssessment,
    CapabilityDefinition,
    CapabilityEvidence,
    CapabilitySnapshot,
    JobCapabilityRequirement,
)
from app.models.planning import TaskOccurrence
from app.models.practice import CodeEvaluation, CodeSubmission
from app.models.profile import JobTarget
from app.models.quiz import QuizAnswer, QuizFollowup, QuizQuestion
from app.models.route import Route, Task
from app.models.user import User
from app.schemas.capability import (
    CapabilityBoardOut,
    CapabilityDetailOut,
    CapabilityEvidenceListOut,
    CapabilityEvidenceOut,
    CapabilityItemOut,
    EvidenceSourceOut,
    IntegrationLinkOut,
    RecalculateOut,
    SelfAssessmentRequest,
)

logger = logging.getLogger(__name__)

RULE_VERSION = "capability-v1"
HALF_LIFE_DAYS = 30
MIN_EVIDENCE = 3
MIN_CONFIDENCE = 0.5
BASE_WEIGHTS = {
    "code_review": 1.0,
    "engineering_task": 1.0,
    "quiz_answer": 0.8,
    "external_assessment": 0.6,
    "self_assessment": 0.3,
}
SOURCE_LABELS = {
    "code_review": "代码评审",
    "quiz_answer": "每日提问",
    "engineering_task": "工程任务",
    "self_assessment": "自评",
    "external_assessment": "外部测评",
}
DEFAULT_CAPABILITIES = [
    ("algorithms", "算法"),
    ("data_structures", "数据结构"),
    ("computer_networks", "计算机网络"),
    ("operating_systems", "操作系统"),
    ("databases", "数据库"),
    ("language_fundamentals", "语言基础"),
    ("system_design", "系统设计"),
    ("engineering", "工程化"),
    ("project_expression", "项目表达"),
    ("resume_expression", "简历表达"),
    ("interview_communication", "面试沟通"),
]
ENTRY_LINKS = [
    IntegrationLinkOut(
        key="leetcode",
        name="力扣",
        url="https://leetcode.cn",
        description="外部题库入口，不携带账号或学习数据",
    ),
    IntegrationLinkOut(
        key="nowcoder",
        name="牛客",
        url="https://www.nowcoder.com",
        description="外部题库/面经入口，不携带账号或学习数据",
    ),
    IntegrationLinkOut(
        key="interview",
        name="面试鸭",
        url="https://www.mianshiya.com",
        description="外部面试题入口，不携带账号或学习数据",
    ),
]


def _now() -> datetime:
    return datetime.now(UTC).replace(tzinfo=None)


def _definitions(db: Session) -> list[CapabilityDefinition]:
    rows = list(
        db.scalars(
            select(CapabilityDefinition)
            .where(CapabilityDefinition.status == "active")
            .order_by(CapabilityDefinition.sort_order)
        )
    )
    if rows:
        return rows
    # Migration seeds these; this is a safe fallback for an unseeded test DB.
    return [
        CapabilityDefinition(
            code=code,
            name=name,
            description=None,
            sort_order=index,
            status="active",
            rule_version=RULE_VERSION,
        )
        for index, (code, name) in enumerate(DEFAULT_CAPABILITIES, start=1)
    ]


def _definition_map(db: Session) -> dict[str, CapabilityDefinition]:
    return {item.code: item for item in _definitions(db)}


def normalize_capability_code(db: Session, value: str | None) -> str | None:
    """Map a canonical code or human-readable capability name to a code.

    AI-generated route tasks and quiz questions may carry the Chinese display
    name (for example ``系统设计``) instead of the canonical code
    (``system_design``). Evidence for an unknown value is silently ignored by
    ``record_evidence``, so normalize at every write boundary instead of
    dropping usable evidence.
    """

    if value is None:
        return None
    raw = str(value).strip()
    if not raw:
        return None
    definitions = _definition_map(db)
    if raw in definitions:
        return raw
    lowered = raw.lower().replace("-", "_").replace(" ", "_")
    if lowered in definitions:
        return lowered
    for code, definition in definitions.items():
        if definition.name == raw:
            return code
    return None


def _base_weight(source_type: str) -> float:
    return BASE_WEIGHTS.get(source_type, 0.5)


def _clamp_score(score: int | float) -> int:
    return max(0, min(100, int(round(score))))


def record_evidence(
    db: Session,
    *,
    user_id: str,
    capability_code: str,
    source_type: str,
    source_id: str,
    source_version: str,
    summary: str,
    score: int | float,
    occurred_at: datetime | None = None,
    source_json: dict | None = None,
) -> CapabilityEvidence | None:
    normalized = normalize_capability_code(db, capability_code)
    if normalized is None:
        logger.warning("ignore evidence for unknown capability %s", capability_code)
        return None
    capability_code = normalized
    existing = db.scalar(
        select(CapabilityEvidence).where(
            CapabilityEvidence.user_id == user_id,
            CapabilityEvidence.capability_code == capability_code,
            CapabilityEvidence.source_type == source_type,
            CapabilityEvidence.source_id == source_id,
            CapabilityEvidence.source_version == source_version,
        )
    )
    if existing is not None:
        return existing
    evidence = CapabilityEvidence(
        user_id=user_id,
        capability_code=capability_code,
        source_type=source_type,
        source_id=source_id,
        source_version=str(source_version)[:64],
        summary=summary[:500],
        score=_clamp_score(score),
        base_weight=Decimal(str(_base_weight(source_type))),
        occurred_at=(occurred_at or _now()).replace(tzinfo=None),
        valid=True,
        source_json=source_json,
    )
    db.add(evidence)
    db.flush()
    return evidence


def _codes_for_submission(db: Session, submission: CodeSubmission) -> list[str]:
    codes = [
        normalized
        for code in (submission.capability_codes_json or [])
        if str(code).strip()
        and (normalized := normalize_capability_code(db, str(code)))
    ]
    if codes:
        return codes
    if submission.task_id:
        task = db.get(Task, submission.task_id)
        if task is not None and task.capability_tags_json:
            codes = [
                normalized
                for code in task.capability_tags_json
                if str(code).strip()
                and (normalized := normalize_capability_code(db, str(code)))
            ]
    return codes or ["engineering"]


def record_code_evidence(
    db: Session,
    submission: CodeSubmission,
    evaluation: CodeEvaluation,
) -> None:
    if evaluation.score is None:
        return
    for code in _codes_for_submission(db, submission):
        record_evidence(
            db,
            user_id=submission.user_id,
            capability_code=code,
            source_type="code_review",
            source_id=evaluation.id,
            source_version=evaluation.id,
            summary=f"代码评审「{submission.problem_title}」得分 {evaluation.score}",
            score=evaluation.score,
            occurred_at=evaluation.finished_at or _now(),
            source_json={
                "submission_id": submission.id,
                "evaluation_id": evaluation.id,
                "problem_title": submission.problem_title,
                "score": evaluation.score,
                "summary": evaluation.summary,
            },
        )


def record_quiz_evidence(
    db: Session,
    answer: QuizAnswer,
    question: QuizQuestion,
) -> None:
    if answer.score is None or not question.capability_code:
        return
    record_evidence(
        db,
        user_id=answer.user_id,
        capability_code=question.capability_code,
        source_type="quiz_answer",
        source_id=answer.id,
        source_version=str(answer.version),
        summary=f"每日提问「{question.question_text[:80]}」得分 {answer.score}",
        score=answer.score,
        occurred_at=answer.updated_at or _now(),
        source_json={
            "question_id": question.id,
            "question_text": question.question_text,
            "knowledge_point": question.knowledge_point,
            "score": answer.score,
        },
    )


def record_quiz_followup_evidence(
    db: Session,
    followup: QuizFollowup,
    question: QuizQuestion,
    score: int,
) -> None:
    if not question.capability_code:
        return
    record_evidence(
        db,
        user_id=followup.user_id,
        capability_code=question.capability_code,
        source_type="quiz_answer",
        source_id=followup.id,
        source_version="1",
        summary=f"每日提问追问「{followup.question_text[:80]}」得分 {score}",
        score=score,
        occurred_at=followup.updated_at or _now(),
        source_json={
            "question_id": question.id,
            "followup_id": followup.id,
            "question_text": followup.question_text,
            "score": score,
        },
    )


def record_engineering_evidence(
    db: Session,
    occurrence: TaskOccurrence,
    task: Task,
    note: str,
) -> None:
    codes = [
        normalized
        for code in (task.capability_tags_json or [])
        if str(code).strip()
        and (normalized := normalize_capability_code(db, str(code)))
    ] or ["engineering"]
    for code in codes:
        record_evidence(
            db,
            user_id=occurrence.user_id,
            capability_code=code,
            source_type="engineering_task",
            source_id=occurrence.id,
            source_version=occurrence.id,
            summary=f"工程任务「{task.title}」已完成：{note[:200]}",
            score=80,
            occurred_at=occurrence.completed_at or _now(),
            source_json={
                "occurrence_id": occurrence.id,
                "task_id": task.id,
                "title": task.title,
                "note": note[:500],
            },
        )


def _route_context(
    db: Session,
    user: User,
    route_id: str | None,
) -> tuple[Route | None, JobTarget | None]:
    route = None
    if route_id:
        route = db.scalar(
            select(Route).where(
                Route.id == route_id,
                Route.user_id == user.id,
            )
        )
        if route is None:
            raise AppError("ROUTE_NOT_FOUND", "路线不存在", status_code=404)
    else:
        route = db.scalar(
            select(Route)
            .where(Route.user_id == user.id, Route.status == "active")
            .order_by(Route.updated_at.desc())
        )
    target = None
    if route is not None:
        target = db.scalar(
            select(JobTarget).where(
                JobTarget.id == route.job_target_id,
                JobTarget.user_id == user.id,
            )
        )
    if target is None:
        target = db.scalar(
            select(JobTarget)
            .where(JobTarget.user_id == user.id, JobTarget.status == "active")
            .order_by(JobTarget.is_primary.desc(), JobTarget.created_at)
        )
    return route, target


def _ensure_requirements(
    db: Session,
    user: User,
    route: Route | None,
    target: JobTarget | None,
    definitions: list[CapabilityDefinition],
) -> dict[str, tuple[float, int]]:
    if target is None:
        equal = 1 / len(definitions)
        return {
            item.code: (equal, 3)
            for item in definitions
        }
    rows = list(
        db.scalars(
            select(JobCapabilityRequirement).where(
                JobCapabilityRequirement.user_id == user.id,
                JobCapabilityRequirement.job_target_id == target.id,
            )
        )
    )
    if not rows:
        counts: dict[str, int] = {}
        if route is not None:
            tasks = list(
                db.scalars(
                    select(Task).where(
                        Task.route_id == route.id,
                        Task.deleted_at.is_(None),
                    )
                )
            )
            for task in tasks:
                for code in task.capability_tags_json or []:
                    if code in {item.code for item in definitions}:
                        counts[str(code)] = counts.get(str(code), 0) + 1
        total = sum(counts.values())
        for item in definitions:
            weight = (counts.get(item.code, 0) / total) if total else 1 / len(definitions)
            db.add(
                JobCapabilityRequirement(
                    user_id=user.id,
                    job_target_id=target.id,
                    route_id=route.id if route else None,
                    route_version=route.current_version if route else None,
                    capability_code=item.code,
                    weight=Decimal(str(round(weight, 4))),
                    target_level=3,
                )
            )
        db.flush()
        rows = list(
            db.scalars(
                select(JobCapabilityRequirement).where(
                    JobCapabilityRequirement.user_id == user.id,
                    JobCapabilityRequirement.job_target_id == target.id,
                )
            )
        )
    return {
        row.capability_code: (float(row.weight), row.target_level)
        for row in rows
    }


def _evidence_values(
    db: Session,
    user: User,
    capability_code: str,
    computed_at: datetime,
) -> list[tuple[CapabilityEvidence, float, float, float]]:
    rows = list(
        db.scalars(
            select(CapabilityEvidence).where(
                CapabilityEvidence.user_id == user.id,
                CapabilityEvidence.capability_code == capability_code,
                CapabilityEvidence.valid.is_(True),
            )
        )
    )
    values = []
    for evidence in rows:
        age_days = max(
            0.0,
            (computed_at - evidence.occurred_at).total_seconds() / 86400,
        )
        decay = 0.5 ** (age_days / HALF_LIFE_DAYS)
        effective = float(evidence.base_weight) * decay
        values.append((evidence, age_days, decay, effective))
    return values


def _hash_inputs(items: list[tuple[CapabilityEvidence, float, float, float]]) -> str:
    raw = "|".join(
        f"{item[0].id}:{item[0].source_version}:{item[3]:.4f}" for item in items
    )
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def _next_action(item: CapabilityItemOut) -> str:
    if not item.assessed:
        return "补充至少 3 条有效证据（代码评审、回答或工程任务）"
    if item.score is not None and item.score < 60:
        return "优先补强该能力，安排基础题和项目追问"
    if item.weight >= 0.15:
        return "保持练习频率，补充近期证据避免衰减"
    return "维持当前节奏即可"


def compute_board(
    db: Session,
    user: User,
    *,
    route_id: str | None = None,
    persist: bool = True,
) -> CapabilityBoardOut:
    definitions = _definitions(db)
    route, target = _route_context(db, user, route_id)
    requirements = _ensure_requirements(db, user, route, target, definitions)
    computed_at = _now()
    items: list[CapabilityItemOut] = []
    assessments: list[CapabilityAssessment] = []
    total_weight = 0.0
    assessed_weight = 0.0
    evidence_count = 0
    all_evidence_count = 0
    for definition in definitions:
        weight, target_level = requirements.get(
            definition.code, (1 / len(definitions), 3)
        )
        values = _evidence_values(
            db, user, definition.code, computed_at
        )
        count = len(values)
        all_evidence_count += count
        confidence = min(1.0, count / 5)
        if count:
            denominator = sum(item[3] for item in values)
            score = (
                sum(item[0].score * item[3] for item in values) / denominator
                if denominator > 0
                else None
            )
        else:
            score = None
        assessed = count >= MIN_EVIDENCE and confidence >= MIN_CONFIDENCE
        reason = None
        if not assessed:
            if count == 0:
                reason = "暂无有效证据，未评估"
            elif count < MIN_EVIDENCE:
                reason = f"有效证据不足（{count}/{MIN_EVIDENCE}）"
            else:
                reason = f"置信度不足（{confidence:.2f}/{MIN_CONFIDENCE}）"
        else:
            evidence_count += count
        if weight > 0:
            total_weight += weight
            if assessed:
                assessed_weight += weight
        assessment = CapabilityAssessment(
            user_id=user.id,
            capability_code=definition.code,
            route_id=route.id if route else None,
            job_target_id=target.id if target else None,
            score=Decimal(str(round(score, 2))) if score is not None and assessed else None,
            confidence=Decimal(str(round(confidence, 3))),
            evidence_count=count,
            effective_evidence_count=count,
            assessed=assessed,
            reason=reason,
            rule_version=RULE_VERSION,
            inputs_hash=_hash_inputs(values),
            computed_at=computed_at,
        )
        db.add(assessment)
        assessments.append(assessment)
        item = CapabilityItemOut(
            code=definition.code,
            name=definition.name,
            description=definition.description,
            weight=round(weight, 4),
            target_level=target_level,
            score=round(score, 2) if score is not None and assessed else None,
            assessed=assessed,
            confidence=round(confidence, 3),
            evidence_count=count,
            effective_evidence_count=count,
            reason=reason,
        )
        item.next_action = _next_action(item)
        items.append(item)
    snapshot = CapabilitySnapshot(
        user_id=user.id,
        route_id=route.id if route else None,
        job_target_id=target.id if target else None,
        route_version=route.current_version if route else None,
        readiness=Decimal(str(round(sum(
            (item.score or 0) * item.weight
            for item in items
            if item.assessed and item.score is not None
        ) / assessed_weight, 2))) if assessed_weight > 0 else None,
        coverage=Decimal(str(round(assessed_weight / total_weight, 4))) if total_weight > 0 else Decimal("0"),
        assessed_count=sum(1 for item in items if item.assessed),
        total_count=len(items),
        evidence_count=evidence_count,
        all_evidence_count=all_evidence_count,
        rule_version=RULE_VERSION,
        computed_at=computed_at,
        snapshot_json={"capabilities": [item.model_dump() for item in items]},
    )
    db.add(snapshot)
    db.flush()
    readiness = (
        round(
            sum(
                (item.score or 0) * item.weight
                for item in items
                if item.assessed and item.score is not None
            )
            / assessed_weight,
            2,
        )
        if assessed_weight > 0
        else None
    )
    coverage = round(assessed_weight / total_weight, 4) if total_weight > 0 else 0.0
    board = CapabilityBoardOut(
        route_id=route.id if route else None,
        route_version=route.current_version if route else None,
        job_target_id=target.id if target else None,
        job_target_title=target.title if target else None,
        readiness=readiness,
        coverage=coverage,
        assessed_count=sum(1 for item in items if item.assessed),
        total_count=len(items),
        evidence_count=evidence_count,
        all_evidence_count=all_evidence_count,
        last_evaluated_at=computed_at,
        rule_version=RULE_VERSION,
        low_confidence=coverage < 0.5,
        computed_at=computed_at,
        capabilities=items,
    )
    if persist:
        db.commit()
    return board


def get_board(
    db: Session,
    user: User,
    *,
    route_id: str | None = None,
) -> CapabilityBoardOut:
    return compute_board(db, user, route_id=route_id)


def get_detail(
    db: Session,
    user: User,
    code: str,
    *,
    route_id: str | None = None,
) -> CapabilityDetailOut:
    board = compute_board(db, user, route_id=route_id)
    item = next((item for item in board.capabilities if item.code == code), None)
    if item is None:
        raise AppError("CAPABILITY_NOT_FOUND", "能力不存在", status_code=404)
    return CapabilityDetailOut(
        code=item.code,
        name=item.name,
        description=item.description,
        weight=item.weight,
        target_level=item.target_level,
        score=item.score,
        assessed=item.assessed,
        confidence=item.confidence,
        evidence_count=item.evidence_count,
        reason=item.reason,
        next_action=item.next_action,
        rule_version=board.rule_version,
        computed_at=board.computed_at,
    )


def list_evidence(
    db: Session,
    user: User,
    code: str,
    *,
    source_type: str | None = None,
    valid: bool | None = None,
    limit: int = 20,
    offset: int = 0,
) -> CapabilityEvidenceListOut:
    query = select(CapabilityEvidence).where(
        CapabilityEvidence.user_id == user.id,
        CapabilityEvidence.capability_code == code,
    )
    count_query = select(func.count(CapabilityEvidence.id)).where(
        CapabilityEvidence.user_id == user.id,
        CapabilityEvidence.capability_code == code,
    )
    if source_type:
        query = query.where(CapabilityEvidence.source_type == source_type)
        count_query = count_query.where(
            CapabilityEvidence.source_type == source_type
        )
    if valid is not None:
        query = query.where(CapabilityEvidence.valid.is_(valid))
        count_query = count_query.where(CapabilityEvidence.valid.is_(valid))
    total = db.scalar(count_query) or 0
    rows = list(
        db.scalars(
            query.order_by(CapabilityEvidence.occurred_at.desc())
            .offset(offset)
            .limit(limit)
        )
    )
    now = _now()
    return CapabilityEvidenceListOut(
        items=[
            _evidence_out(item, now) for item in rows
        ],
        total=int(total),
        limit=limit,
        offset=offset,
    )


def evidence_out(evidence: CapabilityEvidence) -> CapabilityEvidenceOut:
    return _evidence_out(evidence, _now())


def _evidence_out(
    evidence: CapabilityEvidence,
    now: datetime,
) -> CapabilityEvidenceOut:
    age_days = max(
        0.0, (now - evidence.occurred_at).total_seconds() / 86400
    )
    decay = 0.5 ** (age_days / HALF_LIFE_DAYS)
    return CapabilityEvidenceOut(
        id=evidence.id,
        capability_code=evidence.capability_code,
        source_type=evidence.source_type,
        source_id=evidence.source_id,
        source_version=evidence.source_version,
        summary=evidence.summary,
        score=evidence.score,
        base_weight=float(evidence.base_weight),
        age_days=round(age_days, 2),
        decay_factor=round(decay, 4),
        effective_weight=round(float(evidence.base_weight) * decay, 4),
        valid=evidence.valid,
        invalid_reason=evidence.invalid_reason,
        occurred_at=evidence.occurred_at,
    )


def get_evidence_source(
    db: Session,
    user: User,
    evidence_id: str,
) -> EvidenceSourceOut:
    evidence = db.scalar(
        select(CapabilityEvidence).where(
            CapabilityEvidence.id == evidence_id,
            CapabilityEvidence.user_id == user.id,
        )
    )
    if evidence is None:
        raise AppError("EVIDENCE_NOT_FOUND", "证据不存在", status_code=404)
    return EvidenceSourceOut(
        evidence_id=evidence.id,
        capability_code=evidence.capability_code,
        source_type=evidence.source_type,
        source_id=evidence.source_id,
        source_version=evidence.source_version,
        summary=evidence.summary,
        available=evidence.valid,
        reason=evidence.invalid_reason,
        content=dict(evidence.source_json or {}),
    )


def add_self_assessment(
    db: Session,
    user: User,
    payload: SelfAssessmentRequest,
) -> CapabilityEvidence:
    if payload.capability_code not in _definition_map(db):
        raise AppError("CAPABILITY_NOT_FOUND", "能力不存在", status_code=404)
    source_id = str(uuid4())
    note = (
        "外部测评（未经平台核验）"
        if payload.source_type == "external_assessment"
        else "用户自评（未经平台核验）"
    )
    evidence = record_evidence(
        db,
        user_id=user.id,
        capability_code=payload.capability_code,
        source_type=payload.source_type,
        source_id=source_id,
        source_version="1",
        summary=f"{note}：{payload.source_note[:300]}",
        score=payload.score,
        occurred_at=payload.occurred_at or _now(),
        source_json={
            "note": payload.source_note,
            "verified": False,
            "source_label": note,
        },
    )
    if evidence is None:
        raise AppError("CAPABILITY_NOT_FOUND", "能力不存在", status_code=404)
    db.commit()
    db.refresh(evidence)
    return evidence


def invalidate_source(
    db: Session,
    user: User,
    source_type: str,
    source_id: str,
    reason: str = "来源已撤回",
) -> int:
    rows = list(
        db.scalars(
            select(CapabilityEvidence).where(
                CapabilityEvidence.user_id == user.id,
                CapabilityEvidence.source_type == source_type,
                CapabilityEvidence.source_id == source_id,
                CapabilityEvidence.valid.is_(True),
            )
        )
    )
    for row in rows:
        row.valid = False
        row.invalid_reason = reason[:500]
    if rows:
        db.commit()
    return len(rows)


def recalculate(
    db: Session,
    user: User,
    route_id: str | None = None,
) -> tuple[RecalculateOut, CapabilityBoardOut]:
    board = compute_board(db, user, route_id=route_id)
    snapshot = db.scalar(
        select(CapabilitySnapshot)
        .where(CapabilitySnapshot.user_id == user.id)
        .order_by(CapabilitySnapshot.computed_at.desc())
    )
    if snapshot is None:
        raise AppError("SNAPSHOT_NOT_FOUND", "评估快照不存在", status_code=500)
    return (
        RecalculateOut(
            snapshot_id=snapshot.id,
            route_id=board.route_id,
            route_version=board.route_version,
            readiness=board.readiness,
            coverage=board.coverage,
            assessed_count=board.assessed_count,
            total_count=board.total_count,
            evidence_count=board.evidence_count,
            all_evidence_count=board.all_evidence_count,
            rule_version=board.rule_version,
            computed_at=board.computed_at,
        ),
        board,
    )


def entry_links() -> list[IntegrationLinkOut]:
    return list(ENTRY_LINKS)
