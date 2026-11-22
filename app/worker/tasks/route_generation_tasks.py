from __future__ import annotations

from app.core.db import SessionLocal
from app.services import route_generation_service
from app.worker.celery_app import celery_app


@celery_app.task(name="app.worker.tasks.route_generation_tasks.process_route_generation")
def process_route_generation_task(job_id: str, request_id: str) -> None:
    db = SessionLocal()
    try:
        route_generation_service.process_generation(db, request_id, job_id)
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()
