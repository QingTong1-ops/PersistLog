from __future__ import annotations

from app.core.db import SessionLocal
from app.services import quiz_service
from app.worker.celery_app import celery_app


@celery_app.task(name="app.worker.tasks.quiz_tasks.process_quiz_generation")
def process_quiz_generation_task(job_id: str, session_id: str) -> None:
    db = SessionLocal()
    try:
        quiz_service.process_generation(db, session_id, job_id)
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


@celery_app.task(name="app.worker.tasks.quiz_tasks.process_quiz_feedback")
def process_quiz_feedback_task(job_id: str, answer_id: str) -> None:
    db = SessionLocal()
    try:
        quiz_service.process_answer_feedback(db, answer_id, job_id)
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


@celery_app.task(name="app.worker.tasks.quiz_tasks.process_quiz_followup_feedback")
def process_quiz_followup_feedback_task(job_id: str, followup_id: str) -> None:
    db = SessionLocal()
    try:
        quiz_service.process_followup_feedback(db, followup_id, job_id)
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()
