"""p3 mistakes, knowledge points and spaced review

Revision ID: 0008_p3_review
Revises: 0007_p3_quiz
Create Date: 2026-11-22
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import mysql

revision: str = "0008_p3_review"
down_revision: str | None = "0007_p3_quiz"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "mistakes",
        sa.Column("stage", sa.Integer(), nullable=False, server_default=sa.text("0")),
    )
    op.add_column(
        "mistakes",
        sa.Column(
            "state", sa.String(length=16), nullable=False, server_default="learning"
        ),
    )
    op.add_column(
        "mistakes", sa.Column("next_due_date", sa.Date(), nullable=True)
    )
    op.add_column(
        "mistakes", sa.Column("last_reviewed_at", mysql.DATETIME(fsp=3), nullable=True)
    )
    op.add_column(
        "mistakes",
        sa.Column(
            "review_count", sa.Integer(), nullable=False, server_default=sa.text("0")
        ),
    )
    op.add_column(
        "mistakes",
        sa.Column(
            "correct_count", sa.Integer(), nullable=False, server_default=sa.text("0")
        ),
    )
    op.add_column(
        "mistakes",
        sa.Column(
            "interval_version", sa.Integer(), nullable=False, server_default=sa.text("1")
        ),
    )
    op.add_column(
        "mistakes",
        sa.Column(
            "estimated_minutes", sa.Integer(), nullable=False, server_default=sa.text("5")
        ),
    )
    op.execute(
        "UPDATE mistakes SET next_due_date = DATE_ADD(DATE(created_at), INTERVAL 1 DAY) "
        "WHERE next_due_date IS NULL"
    )
    op.create_index(
        "idx_mistakes_user_due",
        "mistakes",
        ["user_id", "state", "next_due_date"],
        unique=False,
    )

    op.create_table(
        "knowledge_points",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("user_id", sa.String(length=36), nullable=False),
        sa.Column("name", sa.String(length=200), nullable=False),
        sa.Column("normalized_name", sa.String(length=200), nullable=False),
        sa.Column("status", sa.String(length=16), nullable=False, server_default="active"),
        sa.Column("created_at", mysql.DATETIME(fsp=3), server_default=sa.text("CURRENT_TIMESTAMP(3)"), nullable=False),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], name="fk_knowledge_points_user_id_users", ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id", name="pk_knowledge_points"),
        sa.UniqueConstraint("user_id", "normalized_name", name="uk_knowledge_user_name"),
    )
    op.create_index("idx_knowledge_points_user", "knowledge_points", ["user_id"], unique=False)

    op.create_table(
        "review_settings",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("user_id", sa.String(length=36), nullable=False),
        sa.Column("intervals_json", sa.JSON(), nullable=False),
        sa.Column("daily_limit", sa.Integer(), nullable=False, server_default=sa.text("10")),
        sa.Column("capacity_percent", sa.Integer(), nullable=False, server_default=sa.text("35")),
        sa.Column("due_priority", sa.String(length=16), nullable=False, server_default="due_first"),
        sa.Column("version", sa.Integer(), nullable=False, server_default=sa.text("1")),
        sa.Column("is_default", sa.Boolean(), nullable=False, server_default=sa.text("1")),
        sa.Column("created_at", mysql.DATETIME(fsp=3), server_default=sa.text("CURRENT_TIMESTAMP(3)"), nullable=False),
        sa.Column("updated_at", mysql.DATETIME(fsp=3), server_default=sa.text("CURRENT_TIMESTAMP(3)"), nullable=False),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], name="fk_review_settings_user_id_users", ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id", name="pk_review_settings"),
        sa.UniqueConstraint("user_id", name="uk_review_settings_user"),
    )

    op.create_table(
        "mistake_knowledge_points",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("mistake_id", sa.String(length=36), nullable=False),
        sa.Column("knowledge_point_id", sa.String(length=36), nullable=False),
        sa.ForeignKeyConstraint(["mistake_id"], ["mistakes.id"], name="fk_mkp_mistake_id_mistakes", ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["knowledge_point_id"], ["knowledge_points.id"], name="fk_mkp_knowledge_point_id_points", ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id", name="pk_mistake_knowledge_points"),
        sa.UniqueConstraint("mistake_id", "knowledge_point_id", name="uk_mistake_knowledge"),
    )

    op.create_table(
        "review_sessions",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("user_id", sa.String(length=36), nullable=False),
        sa.Column("session_date", sa.Date(), nullable=False),
        sa.Column("status", sa.String(length=16), nullable=False, server_default="active"),
        sa.Column("filter_json", sa.JSON(), nullable=True),
        sa.Column("quota_json", sa.JSON(), nullable=True),
        sa.Column("settings_version", sa.Integer(), nullable=False),
        sa.Column("selected_count", sa.Integer(), nullable=False, server_default=sa.text("0")),
        sa.Column("completed_count", sa.Integer(), nullable=False, server_default=sa.text("0")),
        sa.Column("started_at", mysql.DATETIME(fsp=3), server_default=sa.text("CURRENT_TIMESTAMP(3)"), nullable=False),
        sa.Column("completed_at", mysql.DATETIME(fsp=3), nullable=True),
        sa.Column("created_at", mysql.DATETIME(fsp=3), server_default=sa.text("CURRENT_TIMESTAMP(3)"), nullable=False),
        sa.Column("updated_at", mysql.DATETIME(fsp=3), server_default=sa.text("CURRENT_TIMESTAMP(3)"), nullable=False),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], name="fk_review_sessions_user_id_users", ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id", name="pk_review_sessions"),
    )
    op.create_index("idx_review_sessions_user_date", "review_sessions", ["user_id", "session_date"], unique=False)

    op.create_table(
        "review_session_items",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("session_id", sa.String(length=36), nullable=False),
        sa.Column("mistake_id", sa.String(length=36), nullable=False),
        sa.Column("order_no", sa.Integer(), nullable=False),
        sa.Column("status", sa.String(length=16), nullable=False, server_default="pending"),
        sa.Column("selected_due_date", sa.Date(), nullable=True),
        sa.Column("quota_reason", sa.String(length=500), nullable=True),
        sa.Column("revealed_at", mysql.DATETIME(fsp=3), nullable=True),
        sa.Column("answer_text", sa.Text(), nullable=True),
        sa.Column("answer_version", sa.Integer(), nullable=False, server_default=sa.text("0")),
        sa.Column("draft_saved_at", mysql.DATETIME(fsp=3), nullable=True),
        sa.Column("task_id", sa.String(length=36), nullable=True),
        sa.Column("task_occurrence_id", sa.String(length=36), nullable=True),
        sa.Column("review_attempt_id", sa.String(length=36), nullable=True),
        sa.Column("created_at", mysql.DATETIME(fsp=3), server_default=sa.text("CURRENT_TIMESTAMP(3)"), nullable=False),
        sa.Column("updated_at", mysql.DATETIME(fsp=3), server_default=sa.text("CURRENT_TIMESTAMP(3)"), nullable=False),
        sa.ForeignKeyConstraint(["session_id"], ["review_sessions.id"], name="fk_review_items_session_id_sessions", ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["mistake_id"], ["mistakes.id"], name="fk_review_items_mistake_id_mistakes", ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["task_id"], ["tasks.id"], name="fk_review_items_task_id_tasks", ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["task_occurrence_id"], ["task_occurrences.id"], name="fk_review_items_occurrence_id_occurrences", ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id", name="pk_review_session_items"),
        sa.UniqueConstraint("session_id", "mistake_id", name="uk_review_session_mistake"),
        sa.UniqueConstraint("session_id", "order_no", name="uk_review_item_order"),
    )

    op.create_table(
        "review_attempts",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("user_id", sa.String(length=36), nullable=False),
        sa.Column("mistake_id", sa.String(length=36), nullable=False),
        sa.Column("session_id", sa.String(length=36), nullable=False),
        sa.Column("item_id", sa.String(length=36), nullable=False),
        sa.Column("result", sa.String(length=16), nullable=False),
        sa.Column("old_stage", sa.Integer(), nullable=False),
        sa.Column("new_stage", sa.Integer(), nullable=False),
        sa.Column("old_due_date", sa.Date(), nullable=True),
        sa.Column("new_due_date", sa.Date(), nullable=True),
        sa.Column("settings_version", sa.Integer(), nullable=False),
        sa.Column("timezone", sa.String(length=64), nullable=False),
        sa.Column("scheduled_reason", sa.String(length=500), nullable=False),
        sa.Column("answer_text", sa.Text(), nullable=True),
        sa.Column("created_at", mysql.DATETIME(fsp=3), server_default=sa.text("CURRENT_TIMESTAMP(3)"), nullable=False),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], name="fk_review_attempts_user_id_users", ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["mistake_id"], ["mistakes.id"], name="fk_review_attempts_mistake_id_mistakes", ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["session_id"], ["review_sessions.id"], name="fk_review_attempts_session_id_sessions", ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["item_id"], ["review_session_items.id"], name="fk_review_attempts_item_id_items", ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id", name="pk_review_attempts"),
    )
    op.create_index("idx_review_attempts_user_created", "review_attempts", ["user_id", "created_at"], unique=False)
    op.create_index("idx_review_attempts_mistake", "review_attempts", ["mistake_id", "created_at"], unique=False)


def downgrade() -> None:
    op.drop_table("review_attempts")
    op.drop_table("review_session_items")
    op.drop_table("review_sessions")
    op.drop_table("mistake_knowledge_points")
    op.drop_table("review_settings")
    op.drop_table("knowledge_points")
    op.drop_index("idx_mistakes_user_due", table_name="mistakes")
    op.drop_column("mistakes", "estimated_minutes")
    op.drop_column("mistakes", "interval_version")
    op.drop_column("mistakes", "correct_count")
    op.drop_column("mistakes", "review_count")
    op.drop_column("mistakes", "last_reviewed_at")
    op.drop_column("mistakes", "next_due_date")
    op.drop_column("mistakes", "state")
    op.drop_column("mistakes", "stage")
