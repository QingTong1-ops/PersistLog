from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Query

from app.api.deps import CurrentUser, DbSession
from app.schemas.capability import (
    CapabilityBoardOut,
    CapabilityDetailOut,
    CapabilityEvidenceListOut,
    CapabilityEvidenceOut,
    EvidenceSourceOut,
    IntegrationLinkOut,
    RecalculateOut,
    RecalculateRequest,
    SelfAssessmentRequest,
)
from app.services import capability_service

router = APIRouter(tags=["capability"])


@router.get("/dashboard/capabilities", response_model=CapabilityBoardOut)
def dashboard_capabilities(
    user: CurrentUser,
    db: DbSession,
    route_id: str | None = None,
) -> CapabilityBoardOut:
    return capability_service.get_board(db, user, route_id=route_id)


@router.get("/capabilities", response_model=CapabilityBoardOut)
def capabilities(
    user: CurrentUser,
    db: DbSession,
    route_id: str | None = None,
) -> CapabilityBoardOut:
    return capability_service.get_board(db, user, route_id=route_id)


@router.get("/capabilities/{code}", response_model=CapabilityDetailOut)
def capability_detail(
    user: CurrentUser,
    db: DbSession,
    code: str,
    route_id: str | None = None,
) -> CapabilityDetailOut:
    return capability_service.get_detail(db, user, code, route_id=route_id)


@router.get(
    "/capabilities/{code}/evidence",
    response_model=CapabilityEvidenceListOut,
)
def capability_evidence(
    user: CurrentUser,
    db: DbSession,
    code: str,
    source_type: str | None = None,
    valid: bool | None = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> CapabilityEvidenceListOut:
    return capability_service.list_evidence(
        db,
        user,
        code,
        source_type=source_type,
        valid=valid,
        limit=limit,
        offset=offset,
    )


@router.get(
    "/capability-evidence/{evidence_id}/source",
    response_model=EvidenceSourceOut,
)
def evidence_source(
    user: CurrentUser,
    db: DbSession,
    evidence_id: str,
) -> EvidenceSourceOut:
    return capability_service.get_evidence_source(db, user, evidence_id)


@router.post(
    "/capabilities/self-assessments",
    response_model=CapabilityEvidenceOut,
)
def self_assessment(
    user: CurrentUser,
    db: DbSession,
    payload: SelfAssessmentRequest,
) -> CapabilityEvidenceOut:
    evidence = capability_service.add_self_assessment(db, user, payload)
    return capability_service.evidence_out(evidence)


@router.post("/capabilities/recalculate", response_model=RecalculateOut)
def recalculate(
    user: CurrentUser,
    db: DbSession,
    payload: RecalculateRequest,
) -> RecalculateOut:
    result, _board = capability_service.recalculate(
        db, user, route_id=payload.route_id
    )
    return result


@router.get("/integrations/entry-links", response_model=list[IntegrationLinkOut])
def entry_links() -> list[IntegrationLinkOut]:
    return capability_service.entry_links()
