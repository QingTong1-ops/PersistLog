"""p3 capability catalog, evidence and readiness

Revision ID: 0009_p3_capability
Revises: 0008_p3_review
Create Date: 2026-11-26
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import mysql

revision: str = "0009_p3_capability"
down_revision: str | None = "0008_p3_review"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

CAPABILITIES = [
    ("algorithms", "算法", "复杂度、算法选择与实现", 1),
    ("data_structures", "数据结构", "数组、链表、树、图与哈希", 2),
    ("computer_networks", "计算机网络", "协议、HTTP、TCP/IP 与网络排障", 3),
    ("operating_systems", "操作系统", "进程线程、内存、IO 与调度", 4),
    ("databases", "数据库", "SQL、索引、事务与存储设计", 5),
    ("language_fundamentals", "语言基础", "语言特性、并发与工程实践", 6),
    ("system_design", "系统设计", "容量、取舍、扩展性与可靠性", 7),
    ("engineering", "工程化", "代码质量、测试、CI 与交付", 8),
    ("project_expression", "项目表达", "STAR、取舍与结果表达", 9),
    ("resume_expression", "简历表达", "简历结构与成果量化", 10),
    ("interview_communication", "面试沟通", "澄清、追问应对与表达结构", 11),
]


def upgrade() -> None:
    definitions = op.create_table(
        "capability_definitions",
        sa.Column("code", sa.String(length=64), nullable=False),
        sa.Column("name", sa.String(length=100), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("sort_order", sa.Integer(), nullable=False, server_default=sa.text("0")),
        sa.Column("status", sa.String(length=16), nullable=False, server_default="active"),
        sa.Column("rule_version", sa.String(length=32), nullable=False, server_default="capability-v1"),
        sa.PrimaryKeyConstraint("code", name="pk_capability_definitions"),
    )
    op.bulk_insert(
        definitions,
        [
            {
                "code": code,
                "name": name,
                "description": description,
                "sort_order": order,
                "status": "active",
                "rule_version": "capability-v1",
            }
            for code, name, description, order in CAPABILITIES
        ],
    )

    op.create_table(
        "job_capability_requirements",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("user_id", sa.String(length=36), nullable=False),
        sa.Column("job_target_id", sa.String(length=36), nullable=False),
        sa.Column("route_id", sa.String(length=36), nullable=True),
        sa.Column("route_version", sa.Integer(), nullable=True),
        sa.Column("capability_code", sa.String(length=64), nullable=False),
        sa.Column("weight", sa.Numeric(6, 4), nullable=False),
        sa.Column("target_level", sa.Integer(), nullable=False, server_default=sa.text("3")),
        sa.Column("created_at", mysql.DATETIME(fsp=3), server_default=sa.text("CURRENT_TIMESTAMP(3)"), nullable=False),
        sa.Column("updated_at", mysql.DATETIME(fsp=3), server_default=sa.text("CURRENT_TIMESTAMP(3)"), nullable=False),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], name="fk_job_capability_user_id_users", ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["job_target_id"], ["job_targets.id"], name="fk_job_capability_target_id_targets", ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["route_id"], ["routes.id"], name="fk_job_capability_route_id_routes", ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["capability_code"], ["capability_definitions.code"], name="fk_job_capability_code_defs", ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id", name="pk_job_capability_requirements"),
        sa.UniqueConstraint("user_id", "job_target_id", "capability_code", name="uk_job_capability"),
    )
    op.create_index("idx_job_capability_target", "job_capability_requirements", ["job_target_id"], unique=False)

    op.create_table(
        "capability_evidence",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("user_id", sa.String(length=36), nullable=False),
        sa.Column("capability_code", sa.String(length=64), nullable=False),
        sa.Column("source_type", sa.String(length=32), nullable=False),
        sa.Column("source_id", sa.String(length=36), nullable=False),
        sa.Column("source_version", sa.String(length=64), nullable=False),
        sa.Column("summary", sa.String(length=500), nullable=False),
        sa.Column("score", sa.Integer(), nullable=False),
        sa.Column("base_weight", sa.Numeric(4, 2), nullable=False),
        sa.Column("occurred_at", mysql.DATETIME(fsp=3), nullable=False),
        sa.Column("valid", sa.Boolean(), nullable=False, server_default=sa.text("1")),
        sa.Column("invalid_reason", sa.String(length=500), nullable=True),
        sa.Column("source_json", sa.JSON(), nullable=True),
        sa.Column("created_at", mysql.DATETIME(fsp=3), server_default=sa.text("CURRENT_TIMESTAMP(3)"), nullable=False),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], name="fk_capability_evidence_user_id_users", ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["capability_code"], ["capability_definitions.code"], name="fk_capability_evidence_code_defs", ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id", name="pk_capability_evidence"),
        sa.UniqueConstraint(
            "user_id",
            "capability_code",
            "source_type",
            "source_id",
            "source_version",
            name="uk_capability_evidence_source",
        ),
    )
    op.create_index("idx_capability_evidence_user_cap", "capability_evidence", ["user_id", "capability_code"], unique=False)
    op.create_index("idx_capability_evidence_user_time", "capability_evidence", ["user_id", "occurred_at"], unique=False)

    op.create_table(
        "capability_assessments",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("user_id", sa.String(length=36), nullable=False),
        sa.Column("capability_code", sa.String(length=64), nullable=False),
        sa.Column("route_id", sa.String(length=36), nullable=True),
        sa.Column("job_target_id", sa.String(length=36), nullable=True),
        sa.Column("score", sa.Numeric(5, 2), nullable=True),
        sa.Column("confidence", sa.Numeric(4, 3), nullable=False),
        sa.Column("evidence_count", sa.Integer(), nullable=False),
        sa.Column("effective_evidence_count", sa.Integer(), nullable=False),
        sa.Column("assessed", sa.Boolean(), nullable=False),
        sa.Column("reason", sa.String(length=500), nullable=True),
        sa.Column("rule_version", sa.String(length=32), nullable=False),
        sa.Column("inputs_hash", sa.String(length=64), nullable=True),
        sa.Column("computed_at", mysql.DATETIME(fsp=3), nullable=False),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], name="fk_capability_assessments_user_id_users", ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["capability_code"], ["capability_definitions.code"], name="fk_capability_assessments_code_defs", ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["route_id"], ["routes.id"], name="fk_capability_assessments_route_id_routes", ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["job_target_id"], ["job_targets.id"], name="fk_capability_assessments_target_id_targets", ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id", name="pk_capability_assessments"),
    )
    op.create_index("idx_capability_assessments_user_time", "capability_assessments", ["user_id", "computed_at"], unique=False)

    op.create_table(
        "capability_snapshots",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("user_id", sa.String(length=36), nullable=False),
        sa.Column("route_id", sa.String(length=36), nullable=True),
        sa.Column("job_target_id", sa.String(length=36), nullable=True),
        sa.Column("route_version", sa.Integer(), nullable=True),
        sa.Column("readiness", sa.Numeric(5, 2), nullable=True),
        sa.Column("coverage", sa.Numeric(5, 4), nullable=False),
        sa.Column("assessed_count", sa.Integer(), nullable=False),
        sa.Column("total_count", sa.Integer(), nullable=False),
        sa.Column("evidence_count", sa.Integer(), nullable=False),
        sa.Column("all_evidence_count", sa.Integer(), nullable=False),
        sa.Column("rule_version", sa.String(length=32), nullable=False),
        sa.Column("computed_at", mysql.DATETIME(fsp=3), nullable=False),
        sa.Column("snapshot_json", sa.JSON(), nullable=True),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], name="fk_capability_snapshots_user_id_users", ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id", name="pk_capability_snapshots"),
    )
    op.create_index("idx_capability_snapshots_user_time", "capability_snapshots", ["user_id", "computed_at"], unique=False)


def downgrade() -> None:
    op.drop_table("capability_snapshots")
    op.drop_table("capability_assessments")
    op.drop_table("capability_evidence")
    op.drop_table("job_capability_requirements")
    op.drop_table("capability_definitions")
