"""REST API schemas for blog projects, generation pipeline, editing, and exports."""

from __future__ import annotations

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

from app.schemas.agent import BlogOutline, ContentBrief, QualityReport, SEOMetadata


class BlogCreateRequest(BaseModel):
    topic: str = Field(min_length=3, max_length=400)
    audience: str = Field(default="General tech-savvy readers", min_length=2, max_length=300)
    purpose: str = Field(default="Educational", min_length=2, max_length=160)
    tone: str = Field(default="Professional and conversational", min_length=2, max_length=160)
    category: str = Field(default="Technology", min_length=2, max_length=120)
    complexity: Literal["Beginner", "Intermediate", "Advanced", "Expert"] = "Intermediate"
    word_count_target: int = Field(default=1500, ge=400, le=6000)
    keywords: list[str] = Field(default_factory=list, max_length=20)
    special_instructions: str = Field(default="", max_length=4000)
    enable_web_research: bool = False
    include_faq: bool = True


class BlogUpdateRequest(BaseModel):
    title: str | None = Field(default=None, max_length=300)
    slug: str | None = Field(default=None, max_length=160)
    meta_description: str | None = Field(default=None, max_length=400)
    final_content: str | None = None
    keywords: list[str] | None = Field(default=None, max_length=20)
    tone: str | None = Field(default=None, max_length=160)
    audience: str | None = Field(default=None, max_length=300)
    special_instructions: str | None = Field(default=None, max_length=4000)
    change_note: str | None = Field(default=None, max_length=255)


class ApproveOutlineRequest(BaseModel):
    outline: BlogOutline


class BlogSectionResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    section_index: int
    heading: str
    level: int
    objective: str
    target_words: int
    content: str
    summary: str
    status: str
    revision_count: int
    updated_at: datetime


class BlogResearchResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    source_name: str
    source_url: str | None
    source_type: str
    chunk_index: int
    summary: str
    is_verified: bool
    metadata_json: dict[str, Any]
    created_at: datetime


class BlogVersionResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    version_number: int
    title: str
    change_note: str
    created_at: datetime


class BlogSummaryResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    title: str
    slug: str
    topic: str
    category: str
    tone: str
    complexity: str
    word_count_target: int
    word_count: int
    reading_time_minutes: int
    status: str
    outline_approved: bool
    created_at: datetime
    updated_at: datetime


class BlogDetailResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    user_id: str
    title: str
    slug: str
    meta_description: str
    topic: str
    audience: str
    tone: str
    purpose: str
    category: str
    complexity: str
    word_count_target: int
    keywords: list[str]
    special_instructions: str
    enable_web_research: bool
    include_faq: bool
    content_brief: dict[str, Any] | None
    outline: dict[str, Any] | None
    final_content: str
    seo_data: dict[str, Any] | None
    quality_report: dict[str, Any] | None
    word_count: int
    reading_time_minutes: int
    status: str
    outline_approved: bool
    sections: list[BlogSectionResponse] = Field(default_factory=list)
    research_chunks: list[BlogResearchResponse] = Field(default_factory=list)
    versions: list[BlogVersionResponse] = Field(default_factory=list)
    created_at: datetime
    updated_at: datetime


class PaginatedBlogsResponse(BaseModel):
    items: list[BlogSummaryResponse]
    total: int
    page: int
    page_size: int
    total_pages: int


class GenerationStatusResponse(BaseModel):
    task_id: str | None
    blog_id: str
    status: str
    current_stage: str
    current_section_index: int | None
    current_section_heading: str | None
    completed_sections: int
    total_sections: int
    progress_percent: int
    status_message: str
    error_message: str | None
    retry_count: int
    revision_attempt: int
    cancel_requested: bool
    model_used: str
    token_usage: dict[str, Any] = Field(default_factory=dict)
    stage_log: list[dict[str, Any]] = Field(default_factory=list)
    sections: list[BlogSectionResponse] = Field(default_factory=list)
    started_at: datetime | None
    completed_at: datetime | None
    updated_at: datetime | None


class GenerateOutlineResponse(BaseModel):
    blog_id: str
    content_brief: ContentBrief
    outline: BlogOutline
    status: str


class RegenerateSectionRequest(BaseModel):
    section_index: int = Field(ge=0)
    instructions: str = Field(default="", max_length=1500)


class ImproveContentRequest(BaseModel):
    selected_text: str = Field(min_length=5, max_length=12000)
    action: Literal["improve", "change_tone", "expand", "shorten", "fix_grammar", "add_example"] = "improve"
    tone: str | None = Field(default=None, max_length=120)
    instructions: str = Field(default="", max_length=1000)


class ImproveContentResponse(BaseModel):
    original_text: str
    improved_text: str
    action: str


class OptimizeSEOResponse(BaseModel):
    blog_id: str
    seo_data: SEOMetadata
    title: str
    slug: str
    meta_description: str
