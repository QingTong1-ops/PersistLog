# ruff: noqa: E402
import os
from pathlib import Path

os.environ["APP_ENV"] = "test"
# Tests must never call a real model or the real WeCom webhook.
os.environ["AI_PROVIDER"] = "stub"
os.environ["AI_API_KEY"] = ""
os.environ["NOTIFICATION_PROVIDER"] = "logging"
# Keep test uploads out of the developer's local storage directory. The
# directory lives under the workspace root so the sandbox can write to it.
_test_storage = Path(__file__).resolve().parents[1] / "storage_test"
_test_storage.mkdir(exist_ok=True)
os.environ["STORAGE_DIR"] = str(_test_storage)

import pytest
from app.core.db import SessionLocal, engine
from app.core.rate_limit import reset_rate_limits
from app.main import app
from fastapi.testclient import TestClient
from sqlalchemy import text


@pytest.fixture()
def clean_db():
    """Remove account data before and after each API test."""
    reset_rate_limits()
    _clean_account_tables()
    yield
    _clean_account_tables()
    reset_rate_limits()


def _clean_account_tables() -> None:
    with engine.begin() as connection:
        connection.execute(text("SET FOREIGN_KEY_CHECKS=0"))
        for table in (
            "capability_evidence",
            "capability_assessments",
            "capability_snapshots",
            "job_capability_requirements",
            "review_attempts",
            "review_session_items",
            "review_sessions",
            "review_settings",
            "mistake_knowledge_points",
            "knowledge_points",
            "mistakes",
            "quiz_followups",
            "quiz_answers",
            "quiz_questions",
            "quiz_sessions",
            "code_improvements",
            "code_followups",
            "code_evaluations",
            "code_submissions",
            "code_drafts",
            "daily_plan_items",
            "task_occurrences",
            "daily_plans",
            "import_issues",
            "import_items",
            "import_batches",
            "task_dependencies",
            "route_draft_adjustments",
            "route_draft_versions",
            "route_drafts",
            "route_diagnoses",
            "route_generation_requests",
            "tasks",
            "route_weeks",
            "route_stages",
            "route_versions",
            "routes",
            "files",
            "ai_runs",
            "jobs",
            "notification_outbox",
            "notification_preferences",
            "notification_channels",
            "audit_logs",
            "idempotency_records",
            "user_consents",
            "refresh_tokens",
            "job_targets",
            "user_profiles",
            "users",
        ):
            connection.execute(text(f"DELETE FROM {table}"))
        connection.execute(text("SET FOREIGN_KEY_CHECKS=1"))


@pytest.fixture()
def client(clean_db):
    with TestClient(app) as test_client:
        yield test_client


@pytest.fixture()
def db(clean_db):
    session = SessionLocal()
    try:
        yield session
    finally:
        session.close()
