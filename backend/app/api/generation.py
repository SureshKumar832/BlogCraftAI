"""Generation pipeline endpoints: outline, approve, start, status, cancel, and resume."""

from __future__ import annotations

from fastapi import APIRouter, BackgroundTasks, Depends
from sqlalchemy.orm import Session

from app.api.deps import check_daily_generation_quota, ensure_groq_available, get_current_user, get_owned_blog
from app.core.exceptions import AppError, ConflictError
from app.db.session import get_db
from app.models import BlogProject, BlogSection, GenerationTask, User
from app.orchestration.pipeline import BlogPipelineOrchestrator, sync_outline_sections
from app.schemas.agent import BlogOutline
from app.schemas.blog import (
    ApproveOutlineRequest,
    BlogDetailResponse,
    BlogSectionResponse,
    GenerateOutlineResponse,
    GenerationStatusResponse,
)
from app.utils.text import slugify
from app.workers.executor import dispatch_generation_task, execute_generation_task_async

router = APIRouter(prefix="/api/blogs/{blog_id}", tags=["Generation"])

_ACTIVE_TASK_STATUSES = {"pending", "analyzing", "outlining", "researching", "writing", "reviewing"}


def _compute_progress(task: GenerationTask | None, sections: list[BlogSection]) -> int:
    """Compute honest, non-faked progress percentage strictly from real pipeline stages."""
    if task is None:
        return 0
    if task.status == "completed":
        return 100
    stage = task.current_stage
    total_sec = len(sections) or task.total_sections or 1
    done_sec = sum(1 for s in sections if s.status == "completed")

    if stage == "pending":
        return 0
    if stage == "analyzing":
        return 5
    if stage == "outlining":
        return 10
    if stage == "researching":
        return 15
    if stage == "writing":
        # Writing accounts for 15% -> 75% proportionally by completed sections
        return 15 + int((done_sec / total_sec) * 60)
    if stage == "reviewing":
        return 82
    if stage == "combining":
        return 90
    if stage == "optimizing":
        return 95
    if stage in {"failed", "cancelled"}:
        return min(95, 15 + int((done_sec / total_sec) * 60))
    return 0


def _build_status_response(blog: BlogProject, task: GenerationTask | None, sections: list[BlogSection]) -> GenerationStatusResponse:
    progress = _compute_progress(task, sections)
    if task is None:
        return GenerationStatusResponse(
            task_id=None,
            blog_id=blog.id,
            status=blog.status,
            current_stage=blog.status,
            current_section_index=None,
            current_section_heading=None,
            completed_sections=sum(1 for s in sections if s.status == "completed"),
            total_sections=len(sections),
            progress_percent=100 if blog.status == "completed" else 0,
            status_message="Ready to generate.",
            error_message=None,
            retry_count=0,
            revision_attempt=0,
            cancel_requested=False,
            model_used="",
            token_usage={},
            stage_log=[],
            sections=[BlogSectionResponse.model_validate(s) for s in sections],
            started_at=None,
            completed_at=None,
            updated_at=blog.updated_at,
        )

    return GenerationStatusResponse(
        task_id=task.id,
        blog_id=blog.id,
        status=task.status,
        current_stage=task.current_stage,
        current_section_index=task.current_section_index,
        current_section_heading=task.current_section_heading,
        completed_sections=sum(1 for s in sections if s.status == "completed"),
        total_sections=len(sections) or task.total_sections,
        progress_percent=progress,
        status_message=task.status_message,
        error_message=task.error_message,
        retry_count=task.retry_count,
        revision_attempt=task.revision_attempt,
        cancel_requested=task.cancel_requested,
        model_used=task.model_used,
        token_usage=task.token_usage_json or {},
        stage_log=task.stage_log or [],
        sections=[BlogSectionResponse.model_validate(s) for s in sections],
        started_at=task.started_at,
        completed_at=task.completed_at,
        updated_at=task.updated_at,
    )


@router.post("/generate-outline", response_model=GenerateOutlineResponse)
async def generate_outline(
    blog: BlogProject = Depends(get_owned_blog),
    db: Session = Depends(get_db),
) -> GenerateOutlineResponse:
    """Run Agents 1 & 2 (Topic Analyzer + Outline Generator) and persist the outline for review."""
    ensure_groq_available()
    orchestrator = BlogPipelineOrchestrator()
    brief, outline = await orchestrator.generate_outline_stage(db, blog)
    return GenerateOutlineResponse(
        blog_id=blog.id,
        content_brief=brief,
        outline=outline,
        status=blog.status,
    )


@router.post("/approve-outline", response_model=BlogDetailResponse)
async def approve_outline(
    payload: ApproveOutlineRequest,
    blog: BlogProject = Depends(get_owned_blog),
    db: Session = Depends(get_db),
) -> BlogDetailResponse:
    """Save user-edited outline, mark approved, and synchronize BlogSection rows."""
    outline: BlogOutline = payload.outline
    outline.slug = slugify(outline.slug or outline.title)
    for idx, section in enumerate(outline.sections):
        section.section_index = idx
    outline.estimated_total_words = sum(s.target_words for s in outline.sections)

    blog.outline = outline.model_dump()
    blog.title = outline.title
    blog.slug = outline.slug
    blog.meta_description = outline.meta_description
    blog.outline_approved = True
    blog.status = "outline_ready"
    db.add(blog)
    db.commit()
    db.refresh(blog)

    sync_outline_sections(db, blog, outline)
    db.refresh(blog)
    return BlogDetailResponse.model_validate(blog)


@router.post("/start-generation", response_model=GenerationStatusResponse)
async def start_generation(
    background_tasks: BackgroundTasks,
    blog: BlogProject = Depends(get_owned_blog),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> GenerationStatusResponse:
    """Start stateful background generation for an approved (or ready) blog outline."""
    ensure_groq_available()
    check_daily_generation_quota(current_user, db)

    active = (
        db.query(GenerationTask)
        .filter(
            GenerationTask.blog_id == blog.id,
            GenerationTask.status.in_(_ACTIVE_TASK_STATUSES),
        )
        .first()
    )
    if active is not None:
        raise ConflictError("A generation task is already running for this blog.")

    if blog.outline and not blog.outline_approved:
        blog.outline_approved = True

    sections = (
        db.query(BlogSection)
        .filter(BlogSection.blog_id == blog.id)
        .order_by(BlogSection.section_index)
        .all()
    )
    task = GenerationTask(
        blog_id=blog.id,
        user_id=current_user.id,
        status="pending",
        current_stage="pending",
        total_sections=len(sections),
        completed_sections=sum(1 for s in sections if s.status == "completed" and s.content.strip()),
        status_message="Queued for multi-agent generation.",
        token_usage_json={},
        stage_log=[],
    )
    blog.status = "generating"
    db.add(task)
    db.add(blog)
    db.commit()
    db.refresh(task)

    mode = dispatch_generation_task(task.id)
    if mode == "inline":
        background_tasks.add_task(execute_generation_task_async, task.id)

    return _build_status_response(blog, task, sections)


@router.get("/generation-status", response_model=GenerationStatusResponse)
async def get_generation_status(
    blog: BlogProject = Depends(get_owned_blog),
    db: Session = Depends(get_db),
) -> GenerationStatusResponse:
    """Poll real-time generation progress, section completions, logs, and token usage."""
    task = (
        db.query(GenerationTask)
        .filter(GenerationTask.blog_id == blog.id)
        .order_by(GenerationTask.created_at.desc())
        .first()
    )
    sections = (
        db.query(BlogSection)
        .filter(BlogSection.blog_id == blog.id)
        .order_by(BlogSection.section_index)
        .all()
    )
    return _build_status_response(blog, task, sections)


@router.post("/cancel-generation", response_model=GenerationStatusResponse)
async def cancel_generation(
    blog: BlogProject = Depends(get_owned_blog),
    db: Session = Depends(get_db),
) -> GenerationStatusResponse:
    """Request graceful cancellation of an active generation task."""
    task = (
        db.query(GenerationTask)
        .filter(GenerationTask.blog_id == blog.id)
        .order_by(GenerationTask.created_at.desc())
        .first()
    )
    if task is None:
        raise AppError("No generation task found for this blog.", status_code=404)

    if task.status in _ACTIVE_TASK_STATUSES:
        task.cancel_requested = True
        task.status_message = "Cancellation requested — pausing safely after the current step..."
        if task.status == "pending":
            task.status = "cancelled"
            task.current_stage = "cancelled"
            blog.status = "cancelled"
            db.add(blog)
        db.add(task)
        db.commit()
        db.refresh(task)

    sections = (
        db.query(BlogSection)
        .filter(BlogSection.blog_id == blog.id)
        .order_by(BlogSection.section_index)
        .all()
    )
    return _build_status_response(blog, task, sections)


@router.post("/resume-generation", response_model=GenerationStatusResponse)
async def resume_generation(
    background_tasks: BackgroundTasks,
    blog: BlogProject = Depends(get_owned_blog),
    db: Session = Depends(get_db),
) -> GenerationStatusResponse:
    """Resume a failed or cancelled generation task from the last completed section."""
    ensure_groq_available()
    task = (
        db.query(GenerationTask)
        .filter(GenerationTask.blog_id == blog.id)
        .order_by(GenerationTask.created_at.desc())
        .first()
    )
    if task is None:
        raise AppError("No generation task exists to resume.", status_code=404)
    if task.status in _ACTIVE_TASK_STATUSES:
        raise ConflictError("Task is already active.")
    if task.status == "completed":
        raise ConflictError("Task has already completed.")

    task.status = "pending"
    task.cancel_requested = False
    task.error_message = None
    task.retry_count += 1
    task.status_message = f"Resuming generation from last completed section (attempt #{task.retry_count})..."
    blog.status = "generating"
    db.add(task)
    db.add(blog)
    db.commit()
    db.refresh(task)

    mode = dispatch_generation_task(task.id)
    if mode == "inline":
        background_tasks.add_task(execute_generation_task_async, task.id)

    sections = (
        db.query(BlogSection)
        .filter(BlogSection.blog_id == blog.id)
        .order_by(BlogSection.section_index)
        .all()
    )
    return _build_status_response(blog, task, sections)
