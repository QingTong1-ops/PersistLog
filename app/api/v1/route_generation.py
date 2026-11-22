from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Query, status

from app.api.deps import CurrentUser, DbSession
from app.schemas.route_generation import (
    PreviewRequest,
    RouteConfirmOut,
    RouteConfirmRequest,
    RouteDraftAdjustmentOut,
    RouteDraftOut,
    RouteDraftVersionSummary,
    RouteGenerationCreateResponse,
    RouteGenerationInput,
    RouteGenerationOut,
    RouteValidateOut,
    StageAdjustRequest,
    StageLockRequest,
)
from app.services import route_generation_service

router = APIRouter(prefix="/routes", tags=["route-generation"])


@router.post(
    "/generate",
    response_model=RouteGenerationCreateResponse,
    status_code=status.HTTP_202_ACCEPTED,
)
def create_generation(
    user: CurrentUser,
    db: DbSession,
    payload: RouteGenerationInput,
) -> RouteGenerationCreateResponse:
    return route_generation_service.create_generation(db, user, payload)


@router.get(
    "/generations/{request_id}",
    response_model=RouteGenerationOut,
)
def get_generation(
    user: CurrentUser,
    db: DbSession,
    request_id: str,
) -> RouteGenerationOut:
    return route_generation_service.get_generation(db, user, request_id)


@router.post(
    "/generations/{request_id}/retry",
    response_model=RouteGenerationCreateResponse,
    status_code=status.HTTP_202_ACCEPTED,
)
def retry_generation(
    user: CurrentUser,
    db: DbSession,
    request_id: str,
) -> RouteGenerationCreateResponse:
    return route_generation_service.retry_generation(db, user, request_id)


@router.get("/drafts/{draft_id}", response_model=RouteDraftOut)
def get_draft(
    user: CurrentUser,
    db: DbSession,
    draft_id: str,
) -> RouteDraftOut:
    return route_generation_service.get_draft(db, user, draft_id)


@router.get(
    "/drafts/{draft_id}/versions",
    response_model=list[RouteDraftVersionSummary],
)
def list_versions(
    user: CurrentUser,
    db: DbSession,
    draft_id: str,
) -> list[RouteDraftVersionSummary]:
    return route_generation_service.list_versions(db, user, draft_id)


@router.post("/drafts/{draft_id}/preview", response_model=RouteDraftOut)
def preview_draft(
    user: CurrentUser,
    db: DbSession,
    draft_id: str,
    payload: PreviewRequest,
) -> RouteDraftOut:
    return route_generation_service.preview_draft(db, user, draft_id, payload)


@router.patch(
    "/drafts/{draft_id}/stages/{stage_id}/lock",
    response_model=RouteDraftOut,
)
def lock_stage(
    user: CurrentUser,
    db: DbSession,
    draft_id: str,
    stage_id: str,
    payload: StageLockRequest,
) -> RouteDraftOut:
    return route_generation_service.lock_stage(
        db, user, draft_id, stage_id, payload
    )


@router.post(
    "/drafts/{draft_id}/stages/{stage_id}/adjust",
    response_model=RouteDraftAdjustmentOut,
)
def adjust_stage(
    user: CurrentUser,
    db: DbSession,
    draft_id: str,
    stage_id: str,
    payload: StageAdjustRequest,
) -> RouteDraftAdjustmentOut:
    return route_generation_service.adjust_stage(
        db, user, draft_id, stage_id, payload
    )


@router.get("/drafts/{draft_id}/validate", response_model=RouteValidateOut)
def validate_draft(
    user: CurrentUser,
    db: DbSession,
    draft_id: str,
    version: Annotated[int, Query(ge=1)],
) -> RouteValidateOut:
    return route_generation_service.validate_draft(db, user, draft_id, version)


@router.post(
    "/drafts/{draft_id}/confirm",
    response_model=RouteConfirmOut,
    status_code=status.HTTP_201_CREATED,
)
def confirm_draft(
    user: CurrentUser,
    db: DbSession,
    draft_id: str,
    payload: RouteConfirmRequest,
) -> RouteConfirmOut:
    return route_generation_service.confirm_draft(
        db, user, draft_id, payload.version
    )
