from __future__ import annotations

from datetime import UTC, datetime, timedelta

from app.core.db import SessionLocal
from app.models.system import Job
from app.models.user import User
from app.services import job_maintenance_service
from sqlalchemy import select

from tests.api.test_auth import auth_header, register


def test_reclaim_stale_running_job(client) -> None:
    body = register(client, email="job-reclaim@example.com")
    db = SessionLocal()
    try:
        user = db.scalar(select(User).where(User.email == body["user"]["email"]))
        assert user is not None
        stale = Job(
            user_id=user.id,
            job_type="quiz_feedback",
            status="running",
            stage="reviewing",
            steps_json=[
                {"order": 1, "name": "准备", "status": "succeeded"},
                {"order": 2, "name": "反馈", "status": "running"},
            ],
            started_at=datetime.now(UTC).replace(tzinfo=None) - timedelta(minutes=20),
            result_ref="quiz_answer:not-found",
        )
        fresh = Job(
            user_id=user.id,
            job_type="quiz_feedback",
            status="running",
            started_at=datetime.now(UTC).replace(tzinfo=None) - timedelta(minutes=1),
        )
        db.add_all([stale, fresh])
        db.commit()
        stale_id = stale.id
        fresh_id = fresh.id
        reclaimed = job_maintenance_service.reclaim_stale_jobs(db)
        assert stale_id in reclaimed
        assert fresh_id not in reclaimed
        db.expire_all()
        assert db.get(Job, stale_id).status == "failed"
        assert db.get(Job, stale_id).error_json["code"] == "JOB_TIMEOUT"
        assert db.get(Job, fresh_id).status == "running"
        assert client.get(
            f"/api/v1/jobs/{stale_id}", headers=auth_header(body["access_token"])
        ).json()["status"] == "failed"
    finally:
        db.close()
