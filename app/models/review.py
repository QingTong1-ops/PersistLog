from __future__ import annotations

from datetime import date, datetime
from uuid import uuid4

from sqlalchemy import (
    JSON,
    Boolean,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base


def new_uuid() -> str:
    return str(uuid4())


class KnowledgePoint(Base):
    __tablename__ = "knowledge_points"
    __table_args__ = (
        UniqueConstraint("user_id", "normalized_name", name="uk_knowledge_user_name"),
        Index("idx_knowledge_points_user", "user_id"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    user_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    normalized_name: Mapped[str] = mapped_column(String(200), nullable=False)
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="active")
    created_at: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, server_default=func.now()
    )


class MistakeKnowledgePoint(Base):
    __tablename__ = "mistake_knowledge_points"
    __table_args__ = (
        UniqueConstraint(
            "mistake_id",
            "knowledge_point_id",
            name="uk_mistake_knowledge",
        ),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    mistake_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("mistakes.id", ondelete="CASCADE"), nullable=False
    )
    knowledge_point_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("knowledge_points.id", ondelete="CASCADE"),
        nullable=False,
    )


class ReviewSettings(Base):
    __tablename__ = "review_settings"
    __table_args__ = (
        UniqueConstraint("user_id", name="uk_review_settings_user"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    user_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    intervals_json: Mapped[list] = mapped_column(JSON, nullable=False)
    daily_limit: Mapped[int] = mapped_column(Integer, nullable=False, default=10)
    capacity_percent: Mapped[int] = mapped_column(Integer, nullable=False, default=35)
    due_priority: Mapped[str] = mapped_column(
        String(16), nullable=False, default="due_first"
    )
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    is_default: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, server_default=func.now(), onupdate=func.now()
    )


class ReviewSession(Base):
    __tablename__ = "review_sessions"
    __table_args__ = (
        Index("idx_review_sessions_user_date", "user_id", "session_date"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    user_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    session_date: Mapped[date] = mapped_column(Date, nullable=False)
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="active")
    filter_json: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    quota_json: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    settings_version: Mapped[int] = mapped_column(Integer, nullable=False)
    selected_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    completed_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    started_at: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, server_default=func.now()
    )
    completed_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, server_default=func.now(), onupdate=func.now()
    )


class ReviewSessionItem(Base):
    __tablename__ = "review_session_items"
    __table_args__ = (
        UniqueConstraint(
            "session_id",
            "mistake_id",
            name="uk_review_session_mistake",
        ),
        UniqueConstraint("session_id", "order_no", name="uk_review_item_order"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    session_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("review_sessions.id", ondelete="CASCADE"), nullable=False
    )
    mistake_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("mistakes.id", ondelete="CASCADE"), nullable=False
    )
    order_no: Mapped[int] = mapped_column(Integer, nullable=False)
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="pending")
    selected_due_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    quota_reason: Mapped[str | None] = mapped_column(String(500), nullable=True)
    revealed_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    answer_text: Mapped[str | None] = mapped_column(Text, nullable=True)
    answer_version: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    draft_saved_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    task_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("tasks.id", ondelete="SET NULL"), nullable=True
    )
    task_occurrence_id: Mapped[str | None] = mapped_column(
        String(36),
        ForeignKey("task_occurrences.id", ondelete="SET NULL"),
        nullable=True,
    )
    review_attempt_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, server_default=func.now(), onupdate=func.now()
    )


class ReviewAttempt(Base):
    __tablename__ = "review_attempts"
    __table_args__ = (
        Index("idx_review_attempts_user_created", "user_id", "created_at"),
        Index("idx_review_attempts_mistake", "mistake_id", "created_at"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    user_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    mistake_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("mistakes.id", ondelete="CASCADE"), nullable=False
    )
    session_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("review_sessions.id", ondelete="CASCADE"), nullable=False
    )
    item_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("review_session_items.id", ondelete="CASCADE"), nullable=False
    )
    result: Mapped[str] = mapped_column(String(16), nullable=False)
    old_stage: Mapped[int] = mapped_column(Integer, nullable=False)
    new_stage: Mapped[int] = mapped_column(Integer, nullable=False)
    old_due_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    new_due_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    settings_version: Mapped[int] = mapped_column(Integer, nullable=False)
    timezone: Mapped[str] = mapped_column(String(64), nullable=False)
    scheduled_reason: Mapped[str] = mapped_column(String(500), nullable=False)
    answer_text: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, server_default=func.now()
    )
