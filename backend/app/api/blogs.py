"""Blog project CRUD and reference document upload endpoints."""

from __future__ import annotations

import math

from fastapi import APIRouter, Depends, File, Query, UploadFile, status
from sqlalchemy import or_
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, get_owned_blog
from app.core.exceptions import AppError, NotFoundError
from app.db.session import get_db
from app.models import BlogProject, BlogResearch, BlogVersion, User
from app.schemas.blog import (
    BlogCreateRequest,
    BlogDetailResponse,
    BlogResearchResponse,
    BlogSummaryResponse,
    BlogUpdateRequest,
    PaginatedBlogsResponse,
)
from app.services.document_processor import chunk_document, extract_text_from_bytes, validate_upload
from app.services.model_registry import model_registry
from app.services.token_manager import TokenBudgetManager
from app.utils.text import count_words, estimate_reading_time, slugify

router = APIRouter(prefix="/api/blogs", tags=["Blogs"])


@router.post("", response_model=BlogDetailResponse, status_code=status.HTTP_201_CREATED)
async def create_blog(
    payload: BlogCreateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> BlogDetailResponse:
    """Create a new blog project draft from user requirements."""
    cleaned_keywords = [k.strip() for k in payload.keywords if k.strip()]
    blog = BlogProject(
        user_id=current_user.id,
        title=payload.topic.strip(),
        slug=slugify(payload.topic),
        topic=payload.topic.strip(),
        audience=payload.audience.strip(),
        purpose=payload.purpose.strip(),
        tone=payload.tone.strip(),
        category=payload.category.strip(),
        complexity=payload.complexity,
        word_count_target=payload.word_count_target,
        keywords=cleaned_keywords,
        special_instructions=payload.special_instructions.strip(),
        enable_web_research=payload.enable_web_research,
        include_faq=payload.include_faq,
        status="draft",
    )
    db.add(blog)
    db.commit()
    db.refresh(blog)
    return BlogDetailResponse.model_validate(blog)


@router.get("", response_model=PaginatedBlogsResponse)
async def list_blogs(
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=12, ge=1, le=100),
    status_filter: str | None = Query(default=None, alias="status"),
    category: str | None = Query(default=None),
    search: str | None = Query(default=None, max_length=120),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> PaginatedBlogsResponse:
    """List authenticated user's blog projects with search, filtering, and pagination."""
    query = db.query(BlogProject).filter(BlogProject.user_id == current_user.id)

    if status_filter and status_filter != "all":
        query = query.filter(BlogProject.status == status_filter)
    if category and category != "all":
        query = query.filter(BlogProject.category == category)
    if search and search.strip():
        like = f"%{search.strip()}%"
        query = query.filter(
            or_(
                BlogProject.title.ilike(like),
                BlogProject.topic.ilike(like),
                BlogProject.category.ilike(like),
            )
        )

    total = query.count()
    items = (
        query.order_by(BlogProject.updated_at.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
        .all()
    )
    total_pages = max(1, math.ceil(total / page_size)) if total else 1
    return PaginatedBlogsResponse(
        items=[BlogSummaryResponse.model_validate(b) for b in items],
        total=total,
        page=page,
        page_size=page_size,
        total_pages=total_pages,
    )


@router.get("/{blog_id}", response_model=BlogDetailResponse)
async def get_blog(blog: BlogProject = Depends(get_owned_blog)) -> BlogDetailResponse:
    """Retrieve a full blog project including sections, research chunks, and version history."""
    return BlogDetailResponse.model_validate(blog)


@router.patch("/{blog_id}", response_model=BlogDetailResponse)
async def update_blog(
    payload: BlogUpdateRequest,
    blog: BlogProject = Depends(get_owned_blog),
    db: Session = Depends(get_db),
) -> BlogDetailResponse:
    """Update blog content or metadata and record a version snapshot when content changes."""
    content_changed = False

    if payload.title is not None:
        blog.title = payload.title.strip()
    if payload.slug is not None:
        blog.slug = slugify(payload.slug)
    if payload.meta_description is not None:
        blog.meta_description = payload.meta_description.strip()
    if payload.keywords is not None:
        blog.keywords = [k.strip() for k in payload.keywords if k.strip()]
    if payload.tone is not None:
        blog.tone = payload.tone.strip()
    if payload.audience is not None:
        blog.audience = payload.audience.strip()
    if payload.special_instructions is not None:
        blog.special_instructions = payload.special_instructions.strip()

    if payload.final_content is not None and payload.final_content != blog.final_content:
        blog.final_content = payload.final_content
        blog.word_count = count_words(payload.final_content)
        blog.reading_time_minutes = estimate_reading_time(payload.final_content)
        content_changed = True

    if content_changed:
        latest = (
            db.query(BlogVersion)
            .filter(BlogVersion.blog_id == blog.id)
            .order_by(BlogVersion.version_number.desc())
            .first()
        )
        next_num = (latest.version_number + 1) if latest else 1
        db.add(
            BlogVersion(
                blog_id=blog.id,
                version_number=next_num,
                title=blog.title,
                content=blog.final_content,
                metadata_json={
                    "slug": blog.slug,
                    "word_count": blog.word_count,
                    "reading_time_minutes": blog.reading_time_minutes,
                },
                change_note=payload.change_note or "Manual edit saved",
            )
        )

    db.add(blog)
    db.commit()
    db.refresh(blog)
    return BlogDetailResponse.model_validate(blog)


@router.delete("/{blog_id}")
async def delete_blog(
    blog: BlogProject = Depends(get_owned_blog),
    db: Session = Depends(get_db),
) -> dict:
    """Delete a blog project and all cascading sections, research, versions, and tasks."""
    db.delete(blog)
    db.commit()
    return {"success": True, "deleted_id": blog.id}


@router.post("/{blog_id}/research", response_model=list[BlogResearchResponse], status_code=status.HTTP_201_CREATED)
async def upload_research_document(
    file: UploadFile = File(...),
    blog: BlogProject = Depends(get_owned_blog),
    db: Session = Depends(get_db),
) -> list[BlogResearchResponse]:
    """Upload, sanitize, extract, and chunk a reference document (.txt, .md, .pdf, .docx)."""
    raw_bytes = await file.read()
    safe_name = validate_upload(file.filename or "reference.txt", raw_bytes)
    extracted = extract_text_from_bytes(safe_name, raw_bytes)
    if not extracted:
        raise AppError("No readable text could be extracted from the uploaded file.", status_code=400)

    model_cfg = model_registry.get()
    token_mgr = TokenBudgetManager(
        model_id=model_cfg.id,
        max_context_tokens=model_cfg.max_context_tokens,
        max_output_tokens=model_cfg.max_output_tokens,
    )
    chunks = chunk_document(extracted, token_mgr, max_chunk_tokens=1200, overlap_tokens=120)
    if len(chunks) > 60:
        raise AppError("Reference document is too large (exceeds 60 chunks). Please split or trim it.", status_code=413)

    existing_max = (
        db.query(BlogResearch.chunk_index)
        .filter(BlogResearch.blog_id == blog.id)
        .order_by(BlogResearch.chunk_index.desc())
        .first()
    )
    offset = (existing_max[0] + 1) if existing_max else 0

    created: list[BlogResearch] = []
    for item in chunks:
        row = BlogResearch(
            blog_id=blog.id,
            source_name=safe_name,
            source_url=None,
            source_type="upload",
            chunk_index=offset + item["chunk_index"],
            content=item["content"],
            summary="",
            metadata_json={"estimated_tokens": item["estimated_tokens"], "filename": safe_name},
            is_verified=True,
        )
        db.add(row)
        created.append(row)

    db.commit()
    for row in created:
        db.refresh(row)
    return [BlogResearchResponse.model_validate(r) for r in created]


@router.delete("/{blog_id}/research/{research_id}")
async def delete_research_chunk(
    research_id: str,
    blog: BlogProject = Depends(get_owned_blog),
    db: Session = Depends(get_db),
) -> dict:
    """Remove a specific uploaded research chunk from a blog project."""
    row = (
        db.query(BlogResearch)
        .filter(BlogResearch.id == research_id, BlogResearch.blog_id == blog.id)
        .first()
    )
    if row is None:
        raise NotFoundError("Research item not found.")
    db.delete(row)
    db.commit()
    return {"success": True, "deleted_id": research_id}
