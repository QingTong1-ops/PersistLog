from __future__ import annotations

from datetime import date
from typing import Annotated

from fastapi import APIRouter, Query

from app.api.deps import CurrentUser, DbSession
from app.schemas.review import (
    MistakeListOut,
    MistakeOut,
    ReviewAttemptOut,
    ReviewDraftRequest,
    ReviewItemOut,
    ReviewOverviewOut,
    ReviewPreviewOut,
    ReviewPreviewRequest,
    ReviewResetRequest,
    ReviewResultOut,
    ReviewResultRequest,
    ReviewSessionOut,
    ReviewSettingsOut,
    ReviewSettingsUpdate,
    ReviewStartRequest,
)
from app.services import review_service

router = APIRouter(tags=["review"])


@router.get("/reviews/settings", response_model=ReviewSettingsOut)
def get_settings(user: CurrentUser, db: DbSession) -> ReviewSettingsOut:
    return review_service.get_settings(db, user)


@router.put("/reviews/settings", response_model=ReviewSettingsOut)
def save_settings(
    user: CurrentUser,
    db: DbSession,
    payload: ReviewSettingsUpdate,
) -> ReviewSettingsOut:
    return review_service.save_settings(db, user, payload)


@router.post("/reviews/settings/preview", response_model=ReviewPreviewOut)
def preview_settings(
    user: CurrentUser,
    db: DbSession,
    payload: ReviewPreviewRequest,
) -> ReviewPreviewOut:
    return review_service.preview_settings(db, user, payload)


@router.post("/reviews/settings/reset", response_model=ReviewSettingsOut)
def reset_settings(
    user: CurrentUser,
    db: DbSession,
    payload: ReviewResetRequest,
) -> ReviewSettingsOut:
    update = ReviewSettingsUpdate(
        intervals=review_service.DEFAULT_INTERVALS,
        daily_limit=review_service.DEFAULT_DAILY_LIMIT,
        capacity_percent=review_service.DEFAULT_CAPACITY_PERCENT,
        due_priority=review_service.DEFAULT_DUE_PRIORITY,
        version=payload.version,
    )
    return review_service.save_settings(db, user, update, reset=True)


@router.get("/reviews/overview", response_model=ReviewOverviewOut)
def overview(
    user: CurrentUser,
    db: DbSession,
    on_date: Annotated[date | None, Query(alias="date")] = None,
) -> ReviewOverviewOut:
    return review_service.overview(db, user, on_date)


@router.post("/reviews/sessions", response_model=ReviewSessionOut)
def start_session(
    user: CurrentUser,
    db: DbSession,
    payload: ReviewStartRequest,
    on_date: Annotated[date | None, Query(alias="date")] = None,
) -> ReviewSessionOut:
    return review_service.start_session(db, user, payload, on_date)


@router.get("/reviews/sessions/{session_id}", response_model=ReviewSessionOut)
def get_session(
    user: CurrentUser,
    db: DbSession,
    session_id: str,
) -> ReviewSessionOut:
    return review_service.get_session(db, user, session_id)


@router.post("/reviews/sessions/{session_id}/end", response_model=ReviewSessionOut)
def end_session(
    user: CurrentUser,
    db: DbSession,
    session_id: str,
) -> ReviewSessionOut:
    return review_service.end_session(db, user, session_id)


@router.put(
    "/reviews/sessions/{session_id}/items/{item_id}/draft",
    response_model=ReviewItemOut,
)
def draft_answer(
    user: CurrentUser,
    db: DbSession,
    session_id: str,
    item_id: str,
    payload: ReviewDraftRequest,
) -> ReviewItemOut:
    return review_service.draft_answer(db, user, session_id, item_id, payload)


@router.post(
    "/reviews/sessions/{session_id}/items/{item_id}/reveal",
    response_model=ReviewItemOut,
)
def reveal_item(
    user: CurrentUser,
    db: DbSession,
    session_id: str,
    item_id: str,
) -> ReviewItemOut:
    return review_service.reveal_item(db, user, session_id, item_id)


@router.post(
    "/reviews/sessions/{session_id}/items/{item_id}/result",
    response_model=ReviewResultOut,
)
def submit_result(
    user: CurrentUser,
    db: DbSession,
    session_id: str,
    item_id: str,
    payload: ReviewResultRequest,
) -> ReviewResultOut:
    return review_service.submit_result(db, user, session_id, item_id, payload)


@router.get("/mistakes", response_model=MistakeListOut)
def list_mistakes(
    user: CurrentUser,
    db: DbSession,
    knowledge_point_id: str | None = None,
    question_type: str | None = None,
    state: str | None = None,
    due: str | None = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    offset: Annotated[int, Query(ge=0)] = 0,
    on_date: Annotated[date | None, Query(alias="date")] = None,
) -> MistakeListOut:
    items, total = review_service.list_mistakes(
        db,
        user,
        knowledge_point_id=knowledge_point_id,
        question_type=question_type,
        state=state,
        due=due,
        limit=limit,
        offset=offset,
        on_date=on_date,
    )
    return MistakeListOut(
        items=items,
        total=total,
        limit=limit,
        offset=offset,
    )


@router.get("/mistakes/{mistake_id}", response_model=MistakeOut)
def get_mistake(
    user: CurrentUser,
    db: DbSession,
    mistake_id: str,
) -> MistakeOut:
    return review_service.get_mistake(db, user, mistake_id)


@router.get(
    "/mistakes/{mistake_id}/history",
    response_model=list[ReviewAttemptOut],
)
def mistake_history(
    user: CurrentUser,
    db: DbSession,
    mistake_id: str,
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> list[ReviewAttemptOut]:
    return review_service.mistake_history(
        db, user, mistake_id, limit=limit, offset=offset
    )
