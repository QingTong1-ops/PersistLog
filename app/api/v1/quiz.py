from __future__ import annotations

from datetime import date
from typing import Annotated

from fastapi import APIRouter, Query

from app.api.deps import CurrentUser, DbSession
from app.schemas.quiz import (
    DraftAnswerRequest,
    FollowupAnswerRequest,
    QuizAnswerOut,
    QuizFollowupOut,
    QuizSessionOut,
    QuizTodayOut,
    SubmitAnswerRequest,
    TimerAction,
)
from app.services import quiz_service

router = APIRouter(prefix="/quizzes", tags=["quizzes"])


@router.get("/today", response_model=QuizTodayOut)
def get_today(
    user: CurrentUser,
    db: DbSession,
    on_date: Annotated[date | None, Query(alias="date")] = None,
) -> QuizTodayOut:
    return quiz_service.get_or_create_today(db, user, on_date)


@router.post("/today", response_model=QuizTodayOut)
def create_today(
    user: CurrentUser,
    db: DbSession,
    on_date: Annotated[date | None, Query(alias="date")] = None,
    restart: Annotated[bool, Query()] = False,
) -> QuizTodayOut:
    return quiz_service.get_or_create_today(
        db, user, on_date, restart=restart
    )


@router.get("/sessions/{session_id}", response_model=QuizSessionOut)
def get_session(
    user: CurrentUser,
    db: DbSession,
    session_id: str,
) -> QuizSessionOut:
    return quiz_service.get_session(db, user, session_id)


@router.post("/sessions/{session_id}/retry-generation", response_model=QuizSessionOut)
def retry_generation(
    user: CurrentUser,
    db: DbSession,
    session_id: str,
) -> QuizSessionOut:
    return quiz_service.retry_generation(db, user, session_id)


@router.put(
    "/sessions/{session_id}/questions/{question_id}/draft",
    response_model=QuizAnswerOut,
)
def save_draft(
    user: CurrentUser,
    db: DbSession,
    session_id: str,
    question_id: str,
    payload: DraftAnswerRequest,
) -> QuizAnswerOut:
    return quiz_service.save_draft(
        db,
        user,
        session_id,
        question_id,
        payload.answer_text,
        payload.version,
    )


@router.post(
    "/sessions/{session_id}/questions/{question_id}/submit",
    response_model=QuizAnswerOut,
)
def submit_answer(
    user: CurrentUser,
    db: DbSession,
    session_id: str,
    question_id: str,
    payload: SubmitAnswerRequest,
) -> QuizAnswerOut:
    return quiz_service.submit_answer(
        db, user, session_id, question_id, payload
    )


@router.get("/answers/{answer_id}", response_model=QuizAnswerOut)
def get_answer(
    user: CurrentUser,
    db: DbSession,
    answer_id: str,
) -> QuizAnswerOut:
    return quiz_service.get_answer(db, user, answer_id)


@router.post("/answers/{answer_id}/feedback/retry", response_model=QuizAnswerOut)
def retry_feedback(
    user: CurrentUser,
    db: DbSession,
    answer_id: str,
) -> QuizAnswerOut:
    return quiz_service.retry_feedback(db, user, answer_id)


@router.get(
    "/answers/{answer_id}/followups",
    response_model=list[QuizFollowupOut],
)
def list_followups(
    user: CurrentUser,
    db: DbSession,
    answer_id: str,
) -> list[QuizFollowupOut]:
    return quiz_service.list_followups(db, user, answer_id)


@router.post(
    "/followups/{followup_id}/answer",
    response_model=QuizFollowupOut,
)
def answer_followup(
    user: CurrentUser,
    db: DbSession,
    followup_id: str,
    payload: FollowupAnswerRequest,
) -> QuizFollowupOut:
    return quiz_service.answer_followup(db, user, followup_id, payload)


@router.post(
    "/followups/{followup_id}/feedback/retry",
    response_model=QuizFollowupOut,
)
def retry_followup_feedback(
    user: CurrentUser,
    db: DbSession,
    followup_id: str,
) -> QuizFollowupOut:
    return quiz_service.retry_followup_feedback(db, user, followup_id)


@router.post("/sessions/{session_id}/timer", response_model=QuizSessionOut)
def timer(
    user: CurrentUser,
    db: DbSession,
    session_id: str,
    payload: TimerAction,
) -> QuizSessionOut:
    return quiz_service.timer(db, user, session_id, payload)
