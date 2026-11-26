from __future__ import annotations

from app.core.db import SessionLocal
from app.services import job_maintenance_service
from app.worker.celery_app import celery_app


@celery_app.task(name="app.worker.tasks.maintenance_tasks.reclaim_stale_jobs")
def reclaim_stale_jobs_task() -> int:
    db = SessionLocal()
    try:
        return len(job_maintenance_service.reclaim_stale_jobs(db))
    finally:
        db.close()
