"""SQLAlchemy ORM models for BlogCraft AI."""

from __future__ import annotations

import uuid
from datetime import datetime, timezone
from typing import Any

from sqlalchemy import (
    JSON,
    Boolean,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.session import Base


def _new_uuid() -> str:
    return str(uuid.uuid4())


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


class User(Base):
    """Registered platform user."""

    __tablename__ = "users"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_new_uuid)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    email: Mapped[str] = mapped_column(String(255), unique=True, index=True, nullable=False)
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow, onupdate=_utcnow, nullable=False
    )

    settings: Mapped["UserSettings | None"] = relationship(
        back_populates="user", uselist=False, cascade="all, delete-orphan"
    )
    blogs: Mapped[list["BlogProject"]] = relationship(
        back_populates="user", cascade="all, delete-orphan"
    )


class UserSettings(Base):
    """Per-user default writing preferences and permitted model choice."""

    __tablename__ = "user_settings"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_new_uuid)
    user_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="CASCADE"), unique=True, nullable=False
    )
    preferred_model: Mapped[str | None] = mapped_column(String(120), nullable=True)
    default_audience: Mapped[str] = mapped_column(String(200), default="General tech-savvy readers")
    default_tone: Mapped[str] = mapped_column(String(120), default="Professional and conversational")
    default_purpose: Mapped[str] = mapped_column(String(120), default="Educational")
    default_complexity: Mapped[str] = mapped_column(String(60), default="Intermediate")
    default_word_count: Mapped[int] = mapped_column(Integer, default=1500)
    default_instructions: Mapped[str] = mapped_column(Text, default="")
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow, onupdate=_utcnow, nullable=False
    )

    user: Mapped["User"] = relationship(back_populates="settings")


class BlogProject(Base):
    """Top-level blog project holding requirements, plan, metadata, and final output."""

    __tablename__ = "blog_projects"
    __table_args__ = (
        Index("ix_blog_projects_user_status", "user_id", "status"),
        Index("ix_blog_projects_user_updated", "user_id", "updated_at"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_new_uuid)
    user_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False
    )

    # User input requirements
    title: Mapped[str] = mapped_column(String(300), default="", nullable=False)
    slug: Mapped[str] = mapped_column(String(160), default="", nullable=False)
    meta_description: Mapped[str] = mapped_column(String(400), default="", nullable=False)
    topic: Mapped[str] = mapped_column(String(400), nullable=False)
    audience: Mapped[str] = mapped_column(String(300), default="General audience", nullable=False)
    tone: Mapped[str] = mapped_column(String(160), default="Professional and conversational", nullable=False)
    purpose: Mapped[str] = mapped_column(String(160), default="Educational", nullable=False)
    category: Mapped[str] = mapped_column(String(120), default="Technology", nullable=False)
    complexity: Mapped[str] = mapped_column(String(60), default="Intermediate", nullable=False)
    word_count_target: Mapped[int] = mapped_column(Integer, default=1500, nullable=False)
    keywords: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)
    special_instructions: Mapped[str] = mapped_column(Text, default="", nullable=False)
    enable_web_research: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    include_faq: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)

    # Agent outputs
    content_brief: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)
    outline: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)
    final_content: Mapped[str] = mapped_column(Text, default="", nullable=False)
    seo_data: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)
    quality_report: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)
    word_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    reading_time_minutes: Mapped[int] = mapped_column(Integer, default=1, nullable=False)

    # Lifecycle status: draft | outline_pending | outline_ready | generating | completed | failed | cancelled
    status: Mapped[str] = mapped_column(String(40), default="draft", index=True, nullable=False)
    outline_approved: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)

    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow, onupdate=_utcnow, nullable=False
    )

    user: Mapped["User"] = relationship(back_populates="blogs")
    sections: Mapped[list["BlogSection"]] = relationship(
        back_populates="blog",
        cascade="all, delete-orphan",
        order_by="BlogSection.section_index",
    )
    research_chunks: Mapped[list["BlogResearch"]] = relationship(
        back_populates="blog",
        cascade="all, delete-orphan",
        order_by="BlogResearch.chunk_index",
    )
    versions: Mapped[list["BlogVersion"]] = relationship(
        back_populates="blog",
        cascade="all, delete-orphan",
        order_by="BlogVersion.version_number.desc()",
    )
    tasks: Mapped[list["GenerationTask"]] = relationship(
        back_populates="blog",
        cascade="all, delete-orphan",
        order_by="GenerationTask.created_at.desc()",
    )


class BlogSection(Base):
    """Individually generated and persisted section of a blog post."""

    __tablename__ = "blog_sections"
    __table_args__ = (
        UniqueConstraint("blog_id", "section_index", name="uq_blog_sections_blog_idx"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_new_uuid)
    blog_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("blog_projects.id", ondelete="CASCADE"), index=True, nullable=False
    )
    section_index: Mapped[int] = mapped_column(Integer, nullable=False)
    heading: Mapped[str] = mapped_column(String(300), nullable=False)
    level: Mapped[int] = mapped_column(Integer, default=2, nullable=False)
    objective: Mapped[str] = mapped_column(Text, default="", nullable=False)
    target_words: Mapped[int] = mapped_column(Integer, default=250, nullable=False)
    content: Mapped[str] = mapped_column(Text, default="", nullable=False)
    summary: Mapped[str] = mapped_column(Text, default="", nullable=False)
    # pending | generating | completed | failed | revising
    status: Mapped[str] = mapped_column(String(30), default="pending", nullable=False)
    revision_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow, onupdate=_utcnow, nullable=False
    )

    blog: Mapped["BlogProject"] = relationship(back_populates="sections")


class BlogResearch(Base):
    """Chunked and summarized reference material or verified external research."""

    __tablename__ = "blog_research"
    __table_args__ = (
        Index("ix_blog_research_blog_source", "blog_id", "source_name"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_new_uuid)
    blog_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("blog_projects.id", ondelete="CASCADE"), index=True, nullable=False
    )
    source_name: Mapped[str] = mapped_column(String(255), nullable=False)
    source_url: Mapped[str | None] = mapped_column(String(1000), nullable=True)
    # upload | web_search | model_knowledge
    source_type: Mapped[str] = mapped_column(String(40), default="upload", nullable=False)
    chunk_index: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    content: Mapped[str] = mapped_column(Text, nullable=False)
    summary: Mapped[str] = mapped_column(Text, default="", nullable=False)
    metadata_json: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    is_verified: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, nullable=False)

    blog: Mapped["BlogProject"] = relationship(back_populates="research_chunks")


class BlogVersion(Base):
    """Immutable snapshot created on completion and manual/AI edits."""

    __tablename__ = "blog_versions"
    __table_args__ = (
        UniqueConstraint("blog_id", "version_number", name="uq_blog_versions_blog_num"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_new_uuid)
    blog_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("blog_projects.id", ondelete="CASCADE"), index=True, nullable=False
    )
    version_number: Mapped[int] = mapped_column(Integer, nullable=False)
    title: Mapped[str] = mapped_column(String(300), default="", nullable=False)
    content: Mapped[str] = mapped_column(Text, default="", nullable=False)
    metadata_json: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    change_note: Mapped[str] = mapped_column(String(255), default="", nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, nullable=False)

    blog: Mapped["BlogProject"] = relationship(back_populates="versions")


class GenerationTask(Base):
    """Stateful, resumable blog-generation pipeline execution record."""

    __tablename__ = "generation_tasks"
    __table_args__ = (
        Index("ix_generation_tasks_status_created", "status", "created_at"),
        Index("ix_generation_tasks_user_created", "user_id", "created_at"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_new_uuid)
    blog_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("blog_projects.id", ondelete="CASCADE"), index=True, nullable=False
    )
    user_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False
    )

    # pending | analyzing | outlining | researching | writing | combining | optimizing | reviewing | completed | failed | cancelled
    status: Mapped[str] = mapped_column(String(30), default="pending", index=True, nullable=False)
    current_stage: Mapped[str] = mapped_column(String(40), default="pending", nullable=False)
    current_section_index: Mapped[int | None] = mapped_column(Integer, nullable=True)
    current_section_heading: Mapped[str | None] = mapped_column(String(300), nullable=True)
    completed_sections: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    total_sections: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    status_message: Mapped[str] = mapped_column(String(500), default="Queued for generation.", nullable=False)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    retry_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    revision_attempt: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    cancel_requested: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    model_used: Mapped[str] = mapped_column(String(120), default="", nullable=False)
    token_usage_json: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    stage_log: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list, nullable=False)
    locked_by: Mapped[str | None] = mapped_column(String(120), nullable=True)

    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow, onupdate=_utcnow, nullable=False
    )

    blog: Mapped["BlogProject"] = relationship(back_populates="tasks")
