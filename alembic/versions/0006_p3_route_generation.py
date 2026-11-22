"""p3 route generation drafts

Revision ID: 0006_p3_route_generation
Revises: 0005_p2_tracking
Create Date: 2026-11-22
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import mysql

revision: str = "0006_p3_route_generation"
down_revision: str | None = "0005_p2_tracking"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "route_generation_requests",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("user_id", sa.String(length=36), nullable=False),
        sa.Column("job_target_id", sa.String(length=36), nullable=True),
        sa.Column(
            "status",
            sa.String(length=32),
            server_default="queued",
            nullable=False,
        ),
        sa.Column("input_json", sa.JSON(), nullable=False),
        sa.Column("summary_json", sa.JSON(), nullable=True),
        sa.Column("job_id", sa.String(length=36), nullable=True),
        sa.Column("diagnosis_id", sa.String(length=36), nullable=True),
        sa.Column("draft_id", sa.String(length=36), nullable=True),
        sa.Column("error_code", sa.String(length=64), nullable=True),
        sa.Column("error_detail", sa.Text(), nullable=True),
        sa.Column(
            "created_at",
            mysql.DATETIME(fsp=3),
            server_default=sa.text("CURRENT_TIMESTAMP(3)"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            mysql.DATETIME(fsp=3),
            server_default=sa.text("CURRENT_TIMESTAMP(3)"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name="fk_route_generation_user_id_users",
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["job_target_id"],
            ["job_targets.id"],
            name="fk_route_generation_job_target_id_targets",
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["job_id"],
            ["jobs.id"],
            name="fk_route_generation_job_id_jobs",
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_route_generation_requests"),
    )
    op.create_index(
        "idx_route_generation_user_created",
        "route_generation_requests",
        ["user_id", "created_at"],
        unique=False,
    )

    op.create_table(
        "route_diagnoses",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("user_id", sa.String(length=36), nullable=False),
        sa.Column("request_id", sa.String(length=36), nullable=False),
        sa.Column("summary", sa.Text(), nullable=True),
        sa.Column("existing_strengths_json", sa.JSON(), nullable=True),
        sa.Column("priority_gaps_json", sa.JSON(), nullable=True),
        sa.Column("resume_issues_json", sa.JSON(), nullable=True),
        sa.Column("project_issues_json", sa.JSON(), nullable=True),
        sa.Column("risks_json", sa.JSON(), nullable=True),
        sa.Column("recommendations_json", sa.JSON(), nullable=True),
        sa.Column("basis_json", sa.JSON(), nullable=True),
        sa.Column("needs_more_info_json", sa.JSON(), nullable=True),
        sa.Column("assumptions_json", sa.JSON(), nullable=True),
        sa.Column("warnings_json", sa.JSON(), nullable=True),
        sa.Column("model", sa.String(length=100), nullable=True),
        sa.Column("ai_run_id", sa.String(length=36), nullable=True),
        sa.Column(
            "created_at",
            mysql.DATETIME(fsp=3),
            server_default=sa.text("CURRENT_TIMESTAMP(3)"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name="fk_route_diagnoses_user_id_users",
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["request_id"],
            ["route_generation_requests.id"],
            name="fk_route_diagnoses_request_id_requests",
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["ai_run_id"],
            ["ai_runs.id"],
            name="fk_route_diagnoses_ai_run_id_ai_runs",
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_route_diagnoses"),
        sa.UniqueConstraint("request_id", name="uk_route_diagnosis_request"),
    )
    op.create_index(
        "idx_route_diagnoses_user_created",
        "route_diagnoses",
        ["user_id", "created_at"],
        unique=False,
    )

    op.create_table(
        "route_drafts",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("user_id", sa.String(length=36), nullable=False),
        sa.Column("request_id", sa.String(length=36), nullable=False),
        sa.Column("job_target_id", sa.String(length=36), nullable=True),
        sa.Column("diagnosis_id", sa.String(length=36), nullable=True),
        sa.Column("title", sa.String(length=200), nullable=False),
        sa.Column("summary", sa.Text(), nullable=True),
        sa.Column(
            "status",
            sa.String(length=32),
            server_default="draft",
            nullable=False,
        ),
        sa.Column(
            "current_version",
            sa.Integer(),
            server_default=sa.text("1"),
            nullable=False,
        ),
        sa.Column("structure_json", sa.JSON(), nullable=False),
        sa.Column("input_json", sa.JSON(), nullable=False),
        sa.Column("capacity_json", sa.JSON(), nullable=False),
        sa.Column("issues_json", sa.JSON(), nullable=True),
        sa.Column("confirmed_route_id", sa.String(length=36), nullable=True),
        sa.Column("confirmed_at", mysql.DATETIME(fsp=3), nullable=True),
        sa.Column(
            "created_at",
            mysql.DATETIME(fsp=3),
            server_default=sa.text("CURRENT_TIMESTAMP(3)"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            mysql.DATETIME(fsp=3),
            server_default=sa.text("CURRENT_TIMESTAMP(3)"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name="fk_route_drafts_user_id_users",
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["request_id"],
            ["route_generation_requests.id"],
            name="fk_route_drafts_request_id_requests",
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["job_target_id"],
            ["job_targets.id"],
            name="fk_route_drafts_job_target_id_targets",
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["confirmed_route_id"],
            ["routes.id"],
            name="fk_route_drafts_confirmed_route_id_routes",
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_route_drafts"),
        sa.UniqueConstraint("request_id", name="uk_route_draft_request"),
    )
    op.create_index(
        "idx_route_drafts_user_status",
        "route_drafts",
        ["user_id", "status", "updated_at"],
        unique=False,
    )

    op.create_table(
        "route_draft_versions",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("draft_id", sa.String(length=36), nullable=False),
        sa.Column("version_no", sa.Integer(), nullable=False),
        sa.Column("structure_json", sa.JSON(), nullable=False),
        sa.Column("input_json", sa.JSON(), nullable=False),
        sa.Column("capacity_json", sa.JSON(), nullable=False),
        sa.Column("issues_json", sa.JSON(), nullable=True),
        sa.Column(
            "adjustment_type",
            sa.String(length=32),
            server_default="generated",
            nullable=False,
        ),
        sa.Column("adjustment_summary", sa.Text(), nullable=True),
        sa.Column(
            "created_at",
            mysql.DATETIME(fsp=3),
            server_default=sa.text("CURRENT_TIMESTAMP(3)"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["draft_id"],
            ["route_drafts.id"],
            name="fk_route_draft_versions_draft_id_drafts",
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_route_draft_versions"),
        sa.UniqueConstraint(
            "draft_id",
            "version_no",
            name="uk_route_draft_version",
        ),
    )
    op.create_index(
        "idx_route_draft_versions_draft_created",
        "route_draft_versions",
        ["draft_id", "created_at"],
        unique=False,
    )

    op.create_table(
        "route_draft_adjustments",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("user_id", sa.String(length=36), nullable=False),
        sa.Column("draft_id", sa.String(length=36), nullable=False),
        sa.Column("stage_id", sa.String(length=36), nullable=False),
        sa.Column("instruction", sa.Text(), nullable=False),
        sa.Column(
            "status",
            sa.String(length=32),
            server_default="running",
            nullable=False,
        ),
        sa.Column("old_version", sa.Integer(), nullable=False),
        sa.Column("new_version", sa.Integer(), nullable=True),
        sa.Column("error_code", sa.String(length=64), nullable=True),
        sa.Column("error_detail", sa.Text(), nullable=True),
        sa.Column("ai_run_id", sa.String(length=36), nullable=True),
        sa.Column(
            "created_at",
            mysql.DATETIME(fsp=3),
            server_default=sa.text("CURRENT_TIMESTAMP(3)"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            mysql.DATETIME(fsp=3),
            server_default=sa.text("CURRENT_TIMESTAMP(3)"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name="fk_route_draft_adjustments_user_id_users",
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["draft_id"],
            ["route_drafts.id"],
            name="fk_route_draft_adjustments_draft_id_drafts",
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["ai_run_id"],
            ["ai_runs.id"],
            name="fk_route_draft_adjustments_ai_run_id_ai_runs",
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_route_draft_adjustments"),
    )
    op.create_index(
        "idx_route_draft_adjustments_user_created",
        "route_draft_adjustments",
        ["user_id", "created_at"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_table("route_draft_adjustments")
    op.drop_table("route_draft_versions")
    op.drop_table("route_drafts")
    op.drop_table("route_diagnoses")
    op.drop_table("route_generation_requests")
