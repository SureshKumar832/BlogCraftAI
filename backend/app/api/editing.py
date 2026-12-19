"""AI-assisted editing endpoints: regenerate section, improve selection, optimize SEO."""

from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.api.deps import ensure_groq_available, get_owned_blog
from app.agents.final_output import FinalOutputGenerator
from app.agents.section_writer import SectionWriterAgent
from app.agents.seo_optimizer import SEOOptimizerAgent
from app.core.exceptions import AppError, NotFoundError
from app.db.session import get_db
from app.models import BlogProject, BlogResearch, BlogSection, BlogVersion, UserSettings
from app.prompts.templates import EDITOR_IMPROVE_SYSTEM
from app.schemas.agent import BlogContext, BlogOutline, ContentBrief
from app.schemas.blog import (
    BlogDetailResponse,
    ImproveContentRequest,
    ImproveContentResponse,
    OptimizeSEOResponse,
    RegenerateSectionRequest,
)
from app.services.llm_service import GroqLLMService
from app.utils.text import count_words, estimate_reading_time, slugify

router = APIRouter(prefix="/api/blogs/{blog_id}", tags=["Editing"])


def _get_user_llm(db: Session, user_id: str) -> GroqLLMService:
    user_settings = db.query(UserSettings).filter(UserSettings.user_id == user_id).first()
    return GroqLLMService(model_id=user_settings.preferred_model if user_settings else None)


@router.post("/regenerate-section", response_model=BlogDetailResponse)
async def regenerate_section(
    payload: RegenerateSectionRequest,
    blog: BlogProject = Depends(get_owned_blog),
    db: Session = Depends(get_db),
) -> BlogDetailResponse:
    """Regenerate a single section in place and refresh the assembled blog post."""
    ensure_groq_available()
    section_row = (
        db.query(BlogSection)
        .filter(
            BlogSection.blog_id == blog.id,
            BlogSection.section_index == payload.section_index,
        )
        .first()
    )
    if section_row is None:
        raise NotFoundError(f"Section {payload.section_index} not found.")
    if not blog.outline:
        raise AppError("Blog outline is required to regenerate a section.", status_code=400)

    outline = BlogOutline.model_validate(blog.outline)
    sec_spec = next((s for s in outline.sections if s.section_index == payload.section_index), None)
    if sec_spec is None:
        raise NotFoundError("Section specification missing from outline.")

    all_sections = (
        db.query(BlogSection)
        .filter(BlogSection.blog_id == blog.id)
        .order_by(BlogSection.section_index)
        .all()
    )
    brief = ContentBrief.model_validate(blog.content_brief) if blog.content_brief else None

    context = BlogContext(
        blog_id=blog.id,
        topic=blog.topic,
        audience=blog.audience,
        purpose=blog.purpose,
        tone=blog.tone,
        complexity=blog.complexity,
        word_count_target=blog.word_count_target,
        primary_keyword=brief.primary_keyword if brief else (blog.keywords[0] if blog.keywords else blog.topic),
        secondary_keywords=brief.secondary_keywords if brief else blog.keywords[1:],
        special_instructions=blog.special_instructions or "",
        global_terminology=brief.terminology_glossary if brief else [],
        brief_summary=brief.content_brief[:600] if brief else "",
        outline_headings=[s.heading for s in outline.sections],
        previous_section_summaries=[
            r.summary for r in all_sections if r.section_index < payload.section_index and r.summary
        ],
    )

    llm = _get_user_llm(db, blog.user_id)
    writer = SectionWriterAgent(llm)
    draft = await writer.write_section(
        context=context,
        section=sec_spec,
        revision_feedback=payload.instructions or "Produce a fresher, sharper, more engaging version of this section.",
        previous_draft=section_row.content,
    )

    section_row.content = draft.markdown_content
    section_row.summary = draft.compact_summary
    section_row.revision_count += 1
    section_row.status = "completed"
    db.add(section_row)
    db.commit()

    # Reassemble main article body cleanly while keeping title & sections ordered
    body = "\n\n".join(r.content.strip() for r in all_sections if r.content.strip())
    verified_sources = [
        {"name": r.source_name, "url": r.source_url}
        for r in db.query(BlogResearch).filter(BlogResearch.blog_id == blog.id, BlogResearch.is_verified.is_(True)).all()
        if r.source_url
    ]
    from app.schemas.agent import SEOMetadata

    seo_obj = SEOMetadata.model_validate(blog.seo_data) if blog.seo_data else None
    final_md = FinalOutputGenerator().assemble_final_markdown(
        title=blog.title or outline.title,
        body_markdown=body,
        seo_data=seo_obj,
        include_faq=blog.include_faq,
        verified_sources=verified_sources,
    )
    blog.final_content = final_md
    blog.word_count = count_words(final_md)
    blog.reading_time_minutes = estimate_reading_time(final_md)

    latest = (
        db.query(BlogVersion)
        .filter(BlogVersion.blog_id == blog.id)
        .order_by(BlogVersion.version_number.desc())
        .first()
    )
    db.add(
        BlogVersion(
            blog_id=blog.id,
            version_number=(latest.version_number + 1) if latest else 1,
            title=blog.title,
            content=final_md,
            metadata_json={"regenerated_section": payload.section_index},
            change_note=f"Regenerated section: {section_row.heading}"[:250],
        )
    )
    db.add(blog)
    db.commit()
    db.refresh(blog)
    return BlogDetailResponse.model_validate(blog)


@router.post("/improve-content", response_model=ImproveContentResponse)
async def improve_content(
    payload: ImproveContentRequest,
    blog: BlogProject = Depends(get_owned_blog),
    db: Session = Depends(get_db),
) -> ImproveContentResponse:
    """Apply an inline AI transformation to a user-selected paragraph or passage."""
    ensure_groq_available()
    action_prompts = {
        "improve": "Improve clarity, flow, specificity, and punchiness while keeping roughly the same length.",
        "change_tone": f"Rewrite this passage in a '{payload.tone or blog.tone}' tone.",
        "expand": "Expand this passage with richer practical detail and a concrete illustrative example.",
        "shorten": "Tighten and shorten this passage by 30-45% while preserving every core idea.",
        "fix_grammar": "Fix grammar, punctuation, and awkward phrasing with minimal stylistic change.",
        "add_example": "Keep the core explanation and add a crisp, realistic practical example.",
    }
    instruction = action_prompts[payload.action]
    if payload.instructions.strip():
        instruction += f"\nExtra user instruction: {payload.instructions.strip()}"

    llm = _get_user_llm(db, blog.user_id)
    resp = await llm.generate_text(
        system_prompt=EDITOR_IMPROVE_SYSTEM,
        user_prompt=(
            f"Blog Audience: {blog.audience}\n"
            f"Action: {instruction}\n\n"
            f"Passage to revise:\n{payload.selected_text}"
        ),
        max_output_tokens=min(2000, llm.model_config.max_output_tokens),
        temperature=0.5,
    )
    return ImproveContentResponse(
        original_text=payload.selected_text,
        improved_text=resp.content.strip(),
        action=payload.action,
    )


@router.post("/optimize-seo", response_model=OptimizeSEOResponse)
async def optimize_seo(
    blog: BlogProject = Depends(get_owned_blog),
    db: Session = Depends(get_db),
) -> OptimizeSEOResponse:
    """Run Agent 6 (SEO Optimizer) on the current blog content and save updated metadata."""
    ensure_groq_available()
    if not blog.final_content.strip():
        raise AppError("Blog content is empty. Generate or write content before optimizing SEO.", status_code=400)

    brief = (
        ContentBrief.model_validate(blog.content_brief)
        if blog.content_brief
        else ContentBrief(
            topic=blog.topic,
            audience=blog.audience,
            purpose=blog.purpose,
            tone=blog.tone,
            complexity=blog.complexity,
            primary_keyword=blog.keywords[0] if blog.keywords else blog.topic,
            secondary_keywords=blog.keywords[1:],
            content_brief=blog.topic,
        )
    )
    summaries = [s.summary for s in blog.sections if s.summary]

    llm = _get_user_llm(db, blog.user_id)
    seo_data = await SEOOptimizerAgent(llm).optimize(
        title=blog.title or blog.topic,
        article_markdown=blog.final_content,
        brief=brief,
        include_faq=blog.include_faq,
        section_summaries=summaries,
    )

    blog.title = seo_data.optimized_title.strip() or blog.title
    blog.slug = slugify(seo_data.slug or blog.title)
    blog.meta_description = seo_data.meta_description.strip()
    blog.seo_data = seo_data.model_dump()
    db.add(blog)
    db.commit()
    db.refresh(blog)

    return OptimizeSEOResponse(
        blog_id=blog.id,
        seo_data=seo_data,
        title=blog.title,
        slug=blog.slug,
        meta_description=blog.meta_description,
    )
