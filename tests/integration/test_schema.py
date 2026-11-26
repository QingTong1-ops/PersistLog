from __future__ import annotations

import pymysql
import pytest
from app.core.config import get_settings
from sqlalchemy.engine import make_url

EXPECTED_TABLES = {
    "users",
    "refresh_tokens",
    "user_profiles",
    "user_consents",
    "job_targets",
    "files",
    "ai_runs",
    "routes",
    "route_versions",
    "route_stages",
    "route_weeks",
    "tasks",
    "task_dependencies",
    "recurring_rules",
    "daily_plans",
    "task_occurrences",
    "daily_plan_items",
    "import_batches",
    "import_items",
    "import_issues",
    "notification_channels",
    "notification_templates",
    "notification_preferences",
    "notification_outbox",
    "jobs",
    "audit_logs",
    "idempotency_records",
    "code_drafts",
    "code_submissions",
    "code_evaluations",
    "code_improvements",
    "code_followups",
    "route_generation_requests",
    "route_diagnoses",
    "route_drafts",
    "route_draft_versions",
    "route_draft_adjustments",
    "quiz_sessions",
    "quiz_questions",
    "quiz_answers",
    "quiz_followups",
    "mistakes",
    "knowledge_points",
    "mistake_knowledge_points",
    "review_settings",
    "review_sessions",
    "review_session_items",
    "review_attempts",
    "capability_definitions",
    "job_capability_requirements",
    "capability_evidence",
    "capability_assessments",
    "capability_snapshots",
}


def test_phase1_schema_tables_exist() -> None:
    settings = get_settings()
    if not settings.test_database_url:
        pytest.skip("TEST_DATABASE_URL is not configured")

    url = make_url(settings.test_database_url)
    connection = pymysql.connect(
        host=url.host or "127.0.0.1",
        port=url.port or 3306,
        user=url.username or "root",
        password=url.password or "",
        database=url.database,
        charset="utf8mb4",
    )
    try:
        with connection.cursor() as cursor:
            cursor.execute("SHOW TABLES")
            tables = {row[0] for row in cursor.fetchall()}
    finally:
        connection.close()

    missing = EXPECTED_TABLES - tables
    assert not missing, f"missing tables: {sorted(missing)}"


def test_common_foundation_columns_exist() -> None:
    settings = get_settings()
    if not settings.test_database_url:
        pytest.skip("TEST_DATABASE_URL is not configured")

    url = make_url(settings.test_database_url)
    connection = pymysql.connect(
        host=url.host or "127.0.0.1",
        port=url.port or 3306,
        user=url.username or "root",
        password=url.password or "",
        database=url.database,
        charset="utf8mb4",
    )
    try:
        with connection.cursor() as cursor:
            cursor.execute("SHOW COLUMNS FROM jobs")
            job_columns = {row[0] for row in cursor.fetchall()}
            cursor.execute("SHOW COLUMNS FROM ai_runs")
            ai_columns = {row[0] for row in cursor.fetchall()}
            cursor.execute("SHOW COLUMNS FROM idempotency_records")
            idempotency_columns = {row[0] for row in cursor.fetchall()}
            cursor.execute("SHOW COLUMNS FROM code_drafts")
            draft_columns = {row[0] for row in cursor.fetchall()}
            cursor.execute("SHOW COLUMNS FROM code_submissions")
            submission_columns = {row[0] for row in cursor.fetchall()}
            cursor.execute("SHOW COLUMNS FROM code_evaluations")
            evaluation_columns = {row[0] for row in cursor.fetchall()}
            cursor.execute("SHOW COLUMNS FROM code_improvements")
            improvement_columns = {row[0] for row in cursor.fetchall()}
            cursor.execute("SHOW COLUMNS FROM code_followups")
            followup_columns = {row[0] for row in cursor.fetchall()}
            cursor.execute("SHOW COLUMNS FROM route_generation_requests")
            generation_columns = {row[0] for row in cursor.fetchall()}
            cursor.execute("SHOW COLUMNS FROM route_diagnoses")
            diagnosis_columns = {row[0] for row in cursor.fetchall()}
            cursor.execute("SHOW COLUMNS FROM route_drafts")
            route_draft_columns = {row[0] for row in cursor.fetchall()}
            cursor.execute("SHOW COLUMNS FROM route_draft_versions")
            route_draft_version_columns = {row[0] for row in cursor.fetchall()}
            cursor.execute("SHOW COLUMNS FROM route_draft_adjustments")
            route_adjustment_columns = {row[0] for row in cursor.fetchall()}
            cursor.execute("SHOW COLUMNS FROM quiz_sessions")
            quiz_session_columns = {row[0] for row in cursor.fetchall()}
            cursor.execute("SHOW COLUMNS FROM quiz_questions")
            quiz_question_columns = {row[0] for row in cursor.fetchall()}
            cursor.execute("SHOW COLUMNS FROM quiz_answers")
            quiz_answer_columns = {row[0] for row in cursor.fetchall()}
            cursor.execute("SHOW COLUMNS FROM quiz_followups")
            quiz_followup_columns = {row[0] for row in cursor.fetchall()}
            cursor.execute("SHOW COLUMNS FROM mistakes")
            mistake_columns = {row[0] for row in cursor.fetchall()}
            cursor.execute("SHOW COLUMNS FROM knowledge_points")
            knowledge_columns = {row[0] for row in cursor.fetchall()}
            cursor.execute("SHOW COLUMNS FROM review_settings")
            review_settings_columns = {row[0] for row in cursor.fetchall()}
            cursor.execute("SHOW COLUMNS FROM review_sessions")
            review_session_columns = {row[0] for row in cursor.fetchall()}
            cursor.execute("SHOW COLUMNS FROM review_session_items")
            review_item_columns = {row[0] for row in cursor.fetchall()}
            cursor.execute("SHOW COLUMNS FROM review_attempts")
            review_attempt_columns = {row[0] for row in cursor.fetchall()}
            cursor.execute("SHOW COLUMNS FROM capability_definitions")
            capability_definition_columns = {row[0] for row in cursor.fetchall()}
            cursor.execute("SHOW COLUMNS FROM job_capability_requirements")
            job_capability_columns = {row[0] for row in cursor.fetchall()}
            cursor.execute("SHOW COLUMNS FROM capability_evidence")
            capability_evidence_columns = {row[0] for row in cursor.fetchall()}
            cursor.execute("SHOW COLUMNS FROM capability_assessments")
            capability_assessment_columns = {row[0] for row in cursor.fetchall()}
            cursor.execute("SHOW COLUMNS FROM capability_snapshots")
            capability_snapshot_columns = {row[0] for row in cursor.fetchall()}
    finally:
        connection.close()

    assert {
        "stage",
        "steps_json",
        "attempt",
        "max_attempts",
        "retryable",
        "result_version",
        "idempotency_key",
        "started_at",
        "finished_at",
    } <= job_columns
    assert {
        "schema_version",
        "consent_scope",
        "validation_json",
        "quality_score",
        "quality_json",
    } <= ai_columns
    assert {
        "idempotency_key",
        "request_hash",
        "status_code",
        "response_json",
        "state",
        "locked_until",
        "expires_at",
    } <= idempotency_columns
    assert {
        "code_text",
        "line_count",
        "code_hash",
        "self_test_json",
        "version",
        "status",
    } <= draft_columns
    assert {
        "draft_id",
        "source_submission_id",
        "code_text",
        "line_count",
        "code_hash",
        "consent_version",
        "status",
        "latest_evaluation_id",
        "current_evaluation_id",
        "evaluation_count",
        "review_status",
        "latest_score",
    } <= submission_columns
    assert {
        "submission_id",
        "sequence_no",
        "status",
        "is_current",
        "score",
        "level",
        "dimensions_json",
        "evidence_json",
        "rubric_version",
        "prompt_version",
        "ai_run_id",
        "job_id",
    } <= evaluation_columns
    assert {
        "evaluation_id",
        "submission_id",
        "order_no",
        "title",
        "action",
        "how",
        "verify",
        "evidence_json",
        "status",
        "linked_submission_id",
        "version",
        "completed_at",
    } <= improvement_columns
    assert {
        "evaluation_id",
        "submission_id",
        "order_no",
        "question",
        "context",
        "answer",
        "answered_at",
        "version",
    } <= followup_columns
    assert {
        "status",
        "input_json",
        "summary_json",
        "job_id",
        "diagnosis_id",
        "draft_id",
    } <= generation_columns
    assert {
        "request_id",
        "summary",
        "existing_strengths_json",
        "priority_gaps_json",
        "basis_json",
        "needs_more_info_json",
        "ai_run_id",
    } <= diagnosis_columns
    assert {
        "request_id",
        "job_target_id",
        "diagnosis_id",
        "current_version",
        "structure_json",
        "input_json",
        "capacity_json",
        "confirmed_route_id",
    } <= route_draft_columns
    assert {
        "draft_id",
        "version_no",
        "structure_json",
        "capacity_json",
        "adjustment_type",
    } <= route_draft_version_columns
    assert {
        "draft_id",
        "stage_id",
        "instruction",
        "status",
        "old_version",
        "new_version",
        "ai_run_id",
    } <= route_adjustment_columns
    assert {
        "session_date",
        "sequence_no",
        "status",
        "question_count",
        "time_limit_seconds",
        "context_json",
        "job_id",
    } <= quiz_session_columns
    assert {
        "session_id",
        "order_no",
        "question_type",
        "question_text",
        "source_type",
        "source_id",
        "capability_code",
        "knowledge_point",
    } <= quiz_question_columns
    assert {
        "question_id",
        "session_id",
        "version",
        "status",
        "answer_text",
        "feedback_status",
        "score",
        "dimensions_json",
        "feedback_json",
        "mistake_id",
        "job_id",
        "ai_run_id",
    } <= quiz_answer_columns
    assert {
        "answer_id",
        "order_no",
        "question_text",
        "answer_text",
        "status",
        "feedback_status",
        "score",
        "feedback_json",
        "mistake_id",
        "job_id",
    } <= quiz_followup_columns
    assert {
        "source_type",
        "source_id",
        "question_text",
        "question_type",
        "knowledge_point",
        "original_answer",
        "reference_points_json",
        "status",
        "stage",
        "state",
        "next_due_date",
        "review_count",
        "correct_count",
        "interval_version",
        "estimated_minutes",
    } <= mistake_columns
    assert {
        "user_id",
        "name",
        "normalized_name",
        "status",
    } <= knowledge_columns
    assert {
        "intervals_json",
        "daily_limit",
        "capacity_percent",
        "due_priority",
        "version",
        "is_default",
    } <= review_settings_columns
    assert {
        "session_date",
        "status",
        "filter_json",
        "quota_json",
        "settings_version",
        "selected_count",
        "completed_count",
    } <= review_session_columns
    assert {
        "session_id",
        "mistake_id",
        "order_no",
        "status",
        "selected_due_date",
        "revealed_at",
        "answer_text",
        "answer_version",
        "task_id",
        "task_occurrence_id",
        "review_attempt_id",
    } <= review_item_columns
    assert {
        "mistake_id",
        "session_id",
        "item_id",
        "result",
        "old_stage",
        "new_stage",
        "old_due_date",
        "new_due_date",
        "settings_version",
        "timezone",
        "scheduled_reason",
    } <= review_attempt_columns
    assert {"code", "name", "sort_order", "status", "rule_version"} <= capability_definition_columns
    assert {
        "job_target_id",
        "route_id",
        "route_version",
        "capability_code",
        "weight",
        "target_level",
    } <= job_capability_columns
    assert {
        "capability_code",
        "source_type",
        "source_id",
        "source_version",
        "score",
        "base_weight",
        "occurred_at",
        "valid",
        "source_json",
    } <= capability_evidence_columns
    assert {
        "capability_code",
        "route_id",
        "score",
        "confidence",
        "evidence_count",
        "assessed",
        "rule_version",
        "computed_at",
    } <= capability_assessment_columns
    assert {
        "route_id",
        "route_version",
        "readiness",
        "coverage",
        "assessed_count",
        "total_count",
        "evidence_count",
        "computed_at",
    } <= capability_snapshot_columns
