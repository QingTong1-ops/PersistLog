"""p3 daily quiz and mistakes

Revision ID: 0007_p3_quiz
Revises: 0006_p3_route_generation
Create Date: 2026-11-22
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import mysql

revision: str = "0007_p3_quiz"
down_revision: str | None = "0006_p3_route_generation"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "quiz_sessions",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("user_id", sa.String(length=36), nullable=False),
        sa.Column("session_date", sa.Date(), nullable=False),
        sa.Column("sequence_no", sa.Integer(), nullable=False, server_default=sa.text("1")),
        sa.Column("status", sa.String(length=32), nullable=False, server_default="queued"),
        sa.Column("question_count", sa.Integer(), nullable=False, server_default=sa.text("0")),
        sa.Column("current_question_id", sa.String(length=36), nullable=True),
        sa.Column("timezone", sa.String(length=64), nullable=False),
        sa.Column(
            "time_limit_seconds",
            sa.Integer(),
            nullable=False,
            server_default=sa.text("600"),
        ),
        sa.Column("started_at", mysql.DATETIME(fsp=3), nullable=True),
        sa.Column("completed_at", mysql.DATETIME(fsp=3), nullable=True),
        sa.Column("paused_at", mysql.DATETIME(fsp=3), nullable=True),
        sa.Column("elapsed_seconds", sa.Integer(), nullable=False, server_default=sa.text("0")),
        sa.Column("context_json", sa.JSON(), nullable=True),
        sa.Column("source_summary_json", sa.JSON(), nullable=True),
        sa.Column("job_id", sa.String(length=36), nullable=True),
        sa.Column("error_code", sa.String(length=64), nullable=True),
        sa.Column("error_detail", sa.Text(), nullable=True),
        sa.Column("created_at", mysql.DATETIME(fsp=3), server_default=sa.text("CURRENT_TIMESTAMP(3)"), nullable=False),
        sa.Column("updated_at", mysql.DATETIME(fsp=3), server_default=sa.text("CURRENT_TIMESTAMP(3)"), nullable=False),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], name="fk_quiz_sessions_user_id_users", ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["job_id"], ["jobs.id"], name="fk_quiz_sessions_job_id_jobs", ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id", name="pk_quiz_sessions"),
        sa.UniqueConstraint("user_id", "session_date", "sequence_no", name="uk_quiz_session_day_sequence"),
    )
    op.create_index("idx_quiz_sessions_user_date", "quiz_sessions", ["user_id", "session_date"], unique=False)

    op.create_table(
        "quiz_questions",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("session_id", sa.String(length=36), nullable=False),
        sa.Column("user_id", sa.String(length=36), nullable=False),
        sa.Column("order_no", sa.Integer(), nullable=False),
        sa.Column("question_type", sa.String(length=32), nullable=False),
        sa.Column("question_text", sa.Text(), nullable=False),
        sa.Column("hint", sa.Text(), nullable=True),
        sa.Column("source_type", sa.String(length=32), nullable=False),
        sa.Column("source_id", sa.String(length=36), nullable=True),
        sa.Column("capability_code", sa.String(length=100), nullable=True),
        sa.Column("knowledge_point", sa.String(length=200), nullable=True),
        sa.Column("status", sa.String(length=16), nullable=False, server_default="pending"),
        sa.Column("created_at", mysql.DATETIME(fsp=3), server_default=sa.text("CURRENT_TIMESTAMP(3)"), nullable=False),
        sa.Column("updated_at", mysql.DATETIME(fsp=3), server_default=sa.text("CURRENT_TIMESTAMP(3)"), nullable=False),
        sa.ForeignKeyConstraint(["session_id"], ["quiz_sessions.id"], name="fk_quiz_questions_session_id_sessions", ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], name="fk_quiz_questions_user_id_users", ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id", name="pk_quiz_questions"),
        sa.UniqueConstraint("session_id", "order_no", name="uk_quiz_question_order"),
    )
    op.create_index("idx_quiz_questions_user_session", "quiz_questions", ["user_id", "session_id"], unique=False)

    op.create_table(
        "quiz_answers",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("question_id", sa.String(length=36), nullable=False),
        sa.Column("session_id", sa.String(length=36), nullable=False),
        sa.Column("user_id", sa.String(length=36), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False, server_default=sa.text("1")),
        sa.Column("status", sa.String(length=16), nullable=False, server_default="draft"),
        sa.Column("answer_text", sa.Text(), nullable=False),
        sa.Column("elapsed_seconds", sa.Integer(), nullable=True),
        sa.Column("submitted_at", mysql.DATETIME(fsp=3), nullable=True),
        sa.Column("feedback_status", sa.String(length=32), nullable=False, server_default="not_started"),
        sa.Column("score", sa.Integer(), nullable=True),
        sa.Column("dimensions_json", sa.JSON(), nullable=True),
        sa.Column("feedback_json", sa.JSON(), nullable=True),
        sa.Column("mistake_id", sa.String(length=36), nullable=True),
        sa.Column("job_id", sa.String(length=36), nullable=True),
        sa.Column("ai_run_id", sa.String(length=36), nullable=True),
        sa.Column("error_code", sa.String(length=64), nullable=True),
        sa.Column("error_detail", sa.Text(), nullable=True),
        sa.Column("created_at", mysql.DATETIME(fsp=3), server_default=sa.text("CURRENT_TIMESTAMP(3)"), nullable=False),
        sa.Column("updated_at", mysql.DATETIME(fsp=3), server_default=sa.text("CURRENT_TIMESTAMP(3)"), nullable=False),
        sa.ForeignKeyConstraint(["question_id"], ["quiz_questions.id"], name="fk_quiz_answers_question_id_questions", ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["session_id"], ["quiz_sessions.id"], name="fk_quiz_answers_session_id_sessions", ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], name="fk_quiz_answers_user_id_users", ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["job_id"], ["jobs.id"], name="fk_quiz_answers_job_id_jobs", ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["ai_run_id"], ["ai_runs.id"], name="fk_quiz_answers_ai_run_id_ai_runs", ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id", name="pk_quiz_answers"),
        sa.UniqueConstraint("question_id", name="uk_quiz_answer_question"),
    )
    op.create_index("idx_quiz_answers_user_created", "quiz_answers", ["user_id", "created_at"], unique=False)

    op.create_table(
        "quiz_followups",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("answer_id", sa.String(length=36), nullable=False),
        sa.Column("session_id", sa.String(length=36), nullable=False),
        sa.Column("user_id", sa.String(length=36), nullable=False),
        sa.Column("order_no", sa.Integer(), nullable=False),
        sa.Column("question_text", sa.Text(), nullable=False),
        sa.Column("context", sa.Text(), nullable=True),
        sa.Column("answer_text", sa.Text(), nullable=True),
        sa.Column("status", sa.String(length=16), nullable=False, server_default="pending"),
        sa.Column("feedback_status", sa.String(length=32), nullable=False, server_default="not_started"),
        sa.Column("score", sa.Integer(), nullable=True),
        sa.Column("feedback_json", sa.JSON(), nullable=True),
        sa.Column("mistake_id", sa.String(length=36), nullable=True),
        sa.Column("job_id", sa.String(length=36), nullable=True),
        sa.Column("ai_run_id", sa.String(length=36), nullable=True),
        sa.Column("error_code", sa.String(length=64), nullable=True),
        sa.Column("error_detail", sa.Text(), nullable=True),
        sa.Column("created_at", mysql.DATETIME(fsp=3), server_default=sa.text("CURRENT_TIMESTAMP(3)"), nullable=False),
        sa.Column("updated_at", mysql.DATETIME(fsp=3), server_default=sa.text("CURRENT_TIMESTAMP(3)"), nullable=False),
        sa.ForeignKeyConstraint(["answer_id"], ["quiz_answers.id"], name="fk_quiz_followups_answer_id_answers", ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["session_id"], ["quiz_sessions.id"], name="fk_quiz_followups_session_id_sessions", ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], name="fk_quiz_followups_user_id_users", ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["job_id"], ["jobs.id"], name="fk_quiz_followups_job_id_jobs", ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["ai_run_id"], ["ai_runs.id"], name="fk_quiz_followups_ai_run_id_ai_runs", ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id", name="pk_quiz_followups"),
        sa.UniqueConstraint("answer_id", "order_no", name="uk_quiz_followup_order"),
    )
    op.create_index("idx_quiz_followups_user_created", "quiz_followups", ["user_id", "created_at"], unique=False)

    op.create_table(
        "mistakes",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("user_id", sa.String(length=36), nullable=False),
        sa.Column("source_type", sa.String(length=32), nullable=False),
        sa.Column("source_id", sa.String(length=36), nullable=False),
        sa.Column("question_text", sa.Text(), nullable=False),
        sa.Column("question_type", sa.String(length=32), nullable=False),
        sa.Column("knowledge_point", sa.String(length=200), nullable=True),
        sa.Column("original_answer", sa.Text(), nullable=False),
        sa.Column("reference_points_json", sa.JSON(), nullable=True),
        sa.Column("feedback_json", sa.JSON(), nullable=True),
        sa.Column("mistake_type", sa.String(length=32), nullable=False, server_default="low_score"),
        sa.Column("status", sa.String(length=16), nullable=False, server_default="new"),
        sa.Column("created_at", mysql.DATETIME(fsp=3), server_default=sa.text("CURRENT_TIMESTAMP(3)"), nullable=False),
        sa.Column("updated_at", mysql.DATETIME(fsp=3), server_default=sa.text("CURRENT_TIMESTAMP(3)"), nullable=False),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], name="fk_mistakes_user_id_users", ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id", name="pk_mistakes"),
        sa.UniqueConstraint("user_id", "source_type", "source_id", name="uk_mistake_source"),
    )
    op.create_index("idx_mistakes_user_status", "mistakes", ["user_id", "status", "created_at"], unique=False)


def downgrade() -> None:
    op.drop_table("mistakes")
    op.drop_table("quiz_followups")
    op.drop_table("quiz_answers")
    op.drop_table("quiz_questions")
    op.drop_table("quiz_sessions")
