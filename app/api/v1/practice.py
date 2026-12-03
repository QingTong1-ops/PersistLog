from __future__ import annotations

import json
from typing import Annotated

from fastapi import APIRouter, Header, Query, status
from fastapi.responses import StreamingResponse

from app.api.deps import CurrentUser, DbSession, PaginationDep
from app.core.errors import AppError
from app.schemas.pagination import Page
from app.schemas.practice import (
    ALLOWED_LANGUAGES,
    CodeEvaluationOut,
    CodeEvaluationSummary,
    CodeFollowupOut,
    CodeImprovementOut,
    CodeImprovementUpdate,
    EvaluationStart,
    FollowupAnswer,
    PracticeContextOut,
    PracticeDraftCreate,
    PracticeDraftOut,
    PracticeDraftSubmit,
    PracticeDraftSummary,
    PracticeDraftUpdate,
    PracticeOverviewOut,
    PracticeSubmissionCreate,
    PracticeSubmissionOut,
    PracticeSubmissionSummary,
)
from app.services import (
    code_review_service,
    practice_service,
    practice_stats_service,
    practice_tracking_service,
)
from app.services.ai_events import stream_job_events

router = APIRouter(prefix="/practice", tags=["practice"])


@router.get("/context", response_model=PracticeContextOut)
def get_context(
    user: CurrentUser,
    db: DbSession,
    task_id: Annotated[str | None, Query()] = None,
    occurrence_id: Annotated[str | None, Query()] = None,
) -> PracticeContextOut:
    return practice_service.get_context(db, user, task_id, occurrence_id)


@router.get("/overview", response_model=PracticeOverviewOut)
def get_overview(
    user: CurrentUser,
    db: DbSession,
    days: Annotated[int, Query(ge=1, le=90)] = 30,
) -> PracticeOverviewOut:
    return practice_stats_service.overview(db, user, days)


@router.get("/drafts", response_model=Page[PracticeDraftSummary])
def list_drafts(
    user: CurrentUser,
    db: DbSession,
    page: PaginationDep,
    task_id: Annotated[str | None, Query()] = None,
) -> Page[PracticeDraftSummary]:
    items, total = practice_service.list_drafts(
        db,
        user,
        limit=page.limit,
        offset=page.offset,
        task_id=task_id,
    )
    return Page(
        items=items,
        total=total,
        limit=page.limit,
        offset=page.offset,
    )


@router.post(
    "/drafts",
    response_model=PracticeDraftOut,
    status_code=status.HTTP_201_CREATED,
)
def create_draft(
    user: CurrentUser,
    db: DbSession,
    payload: PracticeDraftCreate,
) -> PracticeDraftOut:
    return practice_service.create_draft(db, user, payload)


@router.get("/drafts/{draft_id}", response_model=PracticeDraftOut)
def get_draft(
    user: CurrentUser,
    db: DbSession,
    draft_id: str,
) -> PracticeDraftOut:
    return practice_service.get_draft(db, user, draft_id)


@router.patch("/drafts/{draft_id}", response_model=PracticeDraftOut)
def update_draft(
    user: CurrentUser,
    db: DbSession,
    draft_id: str,
    payload: PracticeDraftUpdate,
    if_match: Annotated[str | None, Header(alias="If-Match")] = None,
) -> PracticeDraftOut:
    return practice_service.update_draft(
        db,
        user,
        draft_id,
        payload,
        if_match=if_match,
    )


@router.delete("/drafts/{draft_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_draft(
    user: CurrentUser,
    db: DbSession,
    draft_id: str,
    version: Annotated[int, Query(ge=1)],
    if_match: Annotated[str | None, Header(alias="If-Match")] = None,
) -> None:
    practice_service.delete_draft(
        db,
        user,
        draft_id,
        version=version,
        if_match=if_match,
    )


@router.post(
    "/drafts/{draft_id}/submit",
    response_model=PracticeSubmissionOut,
    status_code=status.HTTP_201_CREATED,
)
def submit_draft(
    user: CurrentUser,
    db: DbSession,
    draft_id: str,
    payload: PracticeDraftSubmit,
    if_match: Annotated[str | None, Header(alias="If-Match")] = None,
) -> PracticeSubmissionOut:
    return practice_service.submit_draft(
        db,
        user,
        draft_id,
        payload,
        if_match=if_match,
    )


@router.get("/submissions", response_model=Page[PracticeSubmissionSummary])
def list_submissions(
    user: CurrentUser,
    db: DbSession,
    page: PaginationDep,
    task_id: Annotated[str | None, Query()] = None,
    language: Annotated[str | None, Query()] = None,
    review_status: Annotated[str | None, Query()] = None,
    exclude_id: Annotated[str | None, Query()] = None,
    sort: Annotated[str, Query(pattern="^(created_at_desc|created_at_asc)$")] = (
        "created_at_desc"
    ),
) -> Page[PracticeSubmissionSummary]:
    if language is not None and language not in ALLOWED_LANGUAGES:
        raise AppError("INVALID_LANGUAGE", "不支持的语言", status_code=422)
    if review_status is not None and review_status not in {
        "all",
        "pending",
        "processing",
        "reviewed",
        "not_evaluated",
        "failed",
        "needs_review",
    }:
        raise AppError("INVALID_REVIEW_STATUS", "不支持的评审状态", status_code=422)
    items, total = practice_service.list_submissions(
        db,
        user,
        limit=page.limit,
        offset=page.offset,
        task_id=task_id,
        language=language,
        review_status=review_status,
        exclude_id=exclude_id,
        sort=sort,
    )
    return Page(
        items=items,
        total=total,
        limit=page.limit,
        offset=page.offset,
    )


@router.post(
    "/submissions",
    response_model=PracticeSubmissionOut,
    status_code=status.HTTP_201_CREATED,
)
def create_submission(
    user: CurrentUser,
    db: DbSession,
    payload: PracticeSubmissionCreate,
) -> PracticeSubmissionOut:
    return practice_service.create_submission(db, user, payload)


@router.post(
    "/submissions/{submission_id}/evaluations",
    response_model=EvaluationStart,
    status_code=status.HTTP_202_ACCEPTED,
)
def start_evaluation(
    user: CurrentUser,
    db: DbSession,
    submission_id: str,
) -> EvaluationStart:
    return code_review_service.start_evaluation(db, user, submission_id)


@router.get(
    "/submissions/{submission_id}/evaluations",
    response_model=Page[CodeEvaluationSummary],
)
def list_evaluations(
    user: CurrentUser,
    db: DbSession,
    submission_id: str,
    page: PaginationDep,
) -> Page[CodeEvaluationSummary]:
    items, total = code_review_service.list_evaluations(
        db,
        user,
        submission_id,
        limit=page.limit,
        offset=page.offset,
    )
    return Page(
        items=[code_review_service.evaluation_summary(item) for item in items],
        total=total,
        limit=page.limit,
        offset=page.offset,
    )


@router.get("/improvements", response_model=Page[CodeImprovementOut])
def list_improvements(
    user: CurrentUser,
    db: DbSession,
    page: PaginationDep,
    status: Annotated[str, Query(pattern="^(open|completed|all)$")] = "open",
) -> Page[CodeImprovementOut]:
    items, total = practice_tracking_service.list_improvements(
        db,
        user,
        status=status,
        limit=page.limit,
        offset=page.offset,
    )
    return Page(
        items=items,
        total=total,
        limit=page.limit,
        offset=page.offset,
    )


@router.patch("/improvements/{improvement_id}", response_model=CodeImprovementOut)
def update_improvement(
    user: CurrentUser,
    db: DbSession,
    improvement_id: str,
    payload: CodeImprovementUpdate,
    if_match: Annotated[str | None, Header(alias="If-Match")] = None,
) -> CodeImprovementOut:
    return practice_tracking_service.update_improvement(
        db,
        user,
        improvement_id,
        payload,
        if_match=if_match,
    )


@router.get(
    "/evaluations/{evaluation_id}/followups",
    response_model=list[CodeFollowupOut],
)
def list_followups(
    user: CurrentUser,
    db: DbSession,
    evaluation_id: str,
) -> list[CodeFollowupOut]:
    return practice_tracking_service.list_followups(db, user, evaluation_id)


@router.post(
    "/followups/{followup_id}/answer",
    response_model=CodeFollowupOut,
)
def answer_followup(
    user: CurrentUser,
    db: DbSession,
    followup_id: str,
    payload: FollowupAnswer,
    if_match: Annotated[str | None, Header(alias="If-Match")] = None,
) -> CodeFollowupOut:
    return practice_tracking_service.answer_followup(
        db,
        user,
        followup_id,
        payload,
        if_match=if_match,
    )


@router.get("/evaluations/{evaluation_id}", response_model=CodeEvaluationOut)
def get_evaluation(
    user: CurrentUser,
    db: DbSession,
    evaluation_id: str,
) -> CodeEvaluationOut:
    return code_review_service.get_evaluation(db, user, evaluation_id)


@router.get("/submissions/{submission_id}", response_model=PracticeSubmissionOut)
def get_submission(
    user: CurrentUser,
    db: DbSession,
    submission_id: str,
) -> PracticeSubmissionOut:
    return practice_service.get_submission(db, user, submission_id)


@router.post(
    "/submissions/{submission_id}/copy-to-draft",
    response_model=PracticeDraftOut,
    status_code=status.HTTP_201_CREATED,
)
def copy_submission_to_draft(
    user: CurrentUser,
    db: DbSession,
    submission_id: str,
) -> PracticeDraftOut:
    return practice_service.copy_submission_to_draft(db, user, submission_id)


def _sse(event: dict) -> str:
    return f"data: {json.dumps(event, ensure_ascii=False, default=str)}\n\n"


@router.get("/evaluations/{evaluation_id}/events")
def evaluation_events(
    user: CurrentUser,
    db: DbSession,
    evaluation_id: str,
) -> StreamingResponse:
    """Stream review job events for the current user.

    The browser reads this with fetch + Authorization and falls back to the
    existing detail polling if the stream cannot be opened.
    """

    evaluation = code_review_service.get_evaluation(db, user, evaluation_id)
    if not evaluation.job_id:
        raise AppError(
            "EVALUATION_EVENTS_UNAVAILABLE",
            "该评审没有可订阅的任务",
            status_code=404,
        )
    job_id = evaluation.job_id
    terminal = evaluation.status in {"succeeded", "not_evaluated", "needs_review", "failed"}

    async def events():
        yield _sse(
            {
                "type": "snapshot",
                "evaluation_id": evaluation.id,
                "status": evaluation.status,
                "process_steps": evaluation.process_steps,
                "model": evaluation.model,
                "prompt_version": evaluation.prompt_version,
                "rubric_version": evaluation.rubric_version,
            }
        )
        if terminal:
            yield _sse({"type": "done", "evaluation_id": evaluation.id, "status": evaluation.status})
            return
        async for event in stream_job_events(job_id):
            yield _sse(event)
            if event.get("type") == "done":
                return

    db.close()
    return StreamingResponse(
        events(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache, no-transform",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )
