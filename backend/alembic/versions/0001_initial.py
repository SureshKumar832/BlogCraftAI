"""Initial schema for BlogCraft AI.

Revision ID: 0001_initial
Revises:
Create Date: 2026-12-19 00:00:00.000000
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "0001_initial"
down_revision: Union[str, None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "users",
        sa.Column("id", sa.String(length=36), primary_key=True),
        sa.Column("name", sa.String(length=120), nullable=False),
        sa.Column("email", sa.String(length=255), nullable=False),
        sa.Column("password_hash", sa.String(length=255), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_users_email", "users", ["email"], unique=True)

    op.create_table(
        "user_settings",
        sa.Column("id", sa.String(length=36), primary_key=True),
        sa.Column("user_id", sa.String(length=36), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False, unique=True),
        sa.Column("preferred_model", sa.String(length=120), nullable=True),
        sa.Column("default_audience", sa.String(length=200), nullable=False, server_default="General tech-savvy readers"),
        sa.Column("default_tone", sa.String(length=120), nullable=False, server_default="Professional and conversational"),
        sa.Column("default_purpose", sa.String(length=120), nullable=False, server_default="Educational"),
        sa.Column("default_complexity", sa.String(length=60), nullable=False, server_default="Intermediate"),
        sa.Column("default_word_count", sa.Integer(), nullable=False, server_default="1500"),
        sa.Column("default_instructions", sa.Text(), nullable=False, server_default=""),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )

    op.create_table(
        "blog_projects",
        sa.Column("id", sa.String(length=36), primary_key=True),
        sa.Column("user_id", sa.String(length=36), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("title", sa.String(length=300), nullable=False, server_default=""),
        sa.Column("slug", sa.String(length=160), nullable=False, server_default=""),
        sa.Column("meta_description", sa.String(length=400), nullable=False, server_default=""),
        sa.Column("topic", sa.String(length=400), nullable=False),
        sa.Column("audience", sa.String(length=300), nullable=False),
        sa.Column("tone", sa.String(length=160), nullable=False),
        sa.Column("purpose", sa.String(length=160), nullable=False),
        sa.Column("category", sa.String(length=120), nullable=False),
        sa.Column("complexity", sa.String(length=60), nullable=False),
        sa.Column("word_count_target", sa.Integer(), nullable=False),
        sa.Column("keywords", sa.JSON(), nullable=False),
        sa.Column("special_instructions", sa.Text(), nullable=False, server_default=""),
        sa.Column("enable_web_research", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("include_faq", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("content_brief", sa.JSON(), nullable=True),
        sa.Column("outline", sa.JSON(), nullable=True),
        sa.Column("final_content", sa.Text(), nullable=False, server_default=""),
        sa.Column("seo_data", sa.JSON(), nullable=True),
        sa.Column("quality_report", sa.JSON(), nullable=True),
        sa.Column("word_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("reading_time_minutes", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("status", sa.String(length=40), nullable=False, server_default="draft"),
        sa.Column("outline_approved", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_blog_projects_user_id", "blog_projects", ["user_id"])
    op.create_index("ix_blog_projects_status", "blog_projects", ["status"])
    op.create_index("ix_blog_projects_user_status", "blog_projects", ["user_id", "status"])
    op.create_index("ix_blog_projects_user_updated", "blog_projects", ["user_id", "updated_at"])

    op.create_table(
        "blog_sections",
        sa.Column("id", sa.String(length=36), primary_key=True),
        sa.Column("blog_id", sa.String(length=36), sa.ForeignKey("blog_projects.id", ondelete="CASCADE"), nullable=False),
        sa.Column("section_index", sa.Integer(), nullable=False),
        sa.Column("heading", sa.String(length=300), nullable=False),
        sa.Column("level", sa.Integer(), nullable=False, server_default="2"),
        sa.Column("objective", sa.Text(), nullable=False, server_default=""),
        sa.Column("target_words", sa.Integer(), nullable=False, server_default="250"),
        sa.Column("content", sa.Text(), nullable=False, server_default=""),
        sa.Column("summary", sa.Text(), nullable=False, server_default=""),
        sa.Column("status", sa.String(length=30), nullable=False, server_default="pending"),
        sa.Column("revision_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("blog_id", "section_index", name="uq_blog_sections_blog_idx"),
    )
    op.create_index("ix_blog_sections_blog_id", "blog_sections", ["blog_id"])

    op.create_table(
        "blog_research",
        sa.Column("id", sa.String(length=36), primary_key=True),
        sa.Column("blog_id", sa.String(length=36), sa.ForeignKey("blog_projects.id", ondelete="CASCADE"), nullable=False),
        sa.Column("source_name", sa.String(length=255), nullable=False),
        sa.Column("source_url", sa.String(length=1000), nullable=True),
        sa.Column("source_type", sa.String(length=40), nullable=False, server_default="upload"),
        sa.Column("chunk_index", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("content", sa.Text(), nullable=False),
        sa.Column("summary", sa.Text(), nullable=False, server_default=""),
        sa.Column("metadata_json", sa.JSON(), nullable=False),
        sa.Column("is_verified", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_blog_research_blog_id", "blog_research", ["blog_id"])
    op.create_index("ix_blog_research_blog_source", "blog_research", ["blog_id", "source_name"])

    op.create_table(
        "blog_versions",
        sa.Column("id", sa.String(length=36), primary_key=True),
        sa.Column("blog_id", sa.String(length=36), sa.ForeignKey("blog_projects.id", ondelete="CASCADE"), nullable=False),
        sa.Column("version_number", sa.Integer(), nullable=False),
        sa.Column("title", sa.String(length=300), nullable=False, server_default=""),
        sa.Column("content", sa.Text(), nullable=False, server_default=""),
        sa.Column("metadata_json", sa.JSON(), nullable=False),
        sa.Column("change_note", sa.String(length=255), nullable=False, server_default=""),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("blog_id", "version_number", name="uq_blog_versions_blog_num"),
    )
    op.create_index("ix_blog_versions_blog_id", "blog_versions", ["blog_id"])

    op.create_table(
        "generation_tasks",
        sa.Column("id", sa.String(length=36), primary_key=True),
        sa.Column("blog_id", sa.String(length=36), sa.ForeignKey("blog_projects.id", ondelete="CASCADE"), nullable=False),
        sa.Column("user_id", sa.String(length=36), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("status", sa.String(length=30), nullable=False, server_default="pending"),
        sa.Column("current_stage", sa.String(length=40), nullable=False, server_default="pending"),
        sa.Column("current_section_index", sa.Integer(), nullable=True),
        sa.Column("current_section_heading", sa.String(length=300), nullable=True),
        sa.Column("completed_sections", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("total_sections", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("status_message", sa.String(length=500), nullable=False, server_default="Queued for generation."),
        sa.Column("error_message", sa.Text(), nullable=True),
        sa.Column("retry_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("revision_attempt", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("cancel_requested", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("model_used", sa.String(length=120), nullable=False, server_default=""),
        sa.Column("token_usage_json", sa.JSON(), nullable=False),
        sa.Column("stage_log", sa.JSON(), nullable=False),
        sa.Column("locked_by", sa.String(length=120), nullable=True),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_generation_tasks_blog_id", "generation_tasks", ["blog_id"])
    op.create_index("ix_generation_tasks_user_id", "generation_tasks", ["user_id"])
    op.create_index("ix_generation_tasks_status", "generation_tasks", ["status"])
    op.create_index("ix_generation_tasks_status_created", "generation_tasks", ["status", "created_at"])
    op.create_index("ix_generation_tasks_user_created", "generation_tasks", ["user_id", "created_at"])


def downgrade() -> None:
    op.drop_table("generation_tasks")
    op.drop_table("blog_versions")
    op.drop_table("blog_research")
    op.drop_table("blog_sections")
    op.drop_table("blog_projects")
    op.drop_table("user_settings")
    op.drop_table("users")
