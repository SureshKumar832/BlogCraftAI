"""Stateful, resumable multi-agent blog generation pipeline orchestrator."""

from __future__ import annotations

import logging
from datetime import datetime, timezone
from typing import Any

from sqlalchemy.orm import Session

from app.agents.blog_combiner import BlogCombinerAgent
from app.agents.final_output import FinalOutputGenerator
from app.agents.outline_generator import OutlineGeneratorAgent
from app.agents.quality_reviewer import QualityReviewerAgent
from app.agents.research_agent import ResearchAgent
from app.agents.section_writer import SectionWriterAgent
from app.agents.seo_optimizer import SEOOptimizerAgent
from app.agents.topic_analyzer import TopicAnalyzerAgent
from app.core.config import get_settings
from app.models import BlogProject, BlogResearch, BlogSection, GenerationTask, UserSettings
from app.schemas.agent import (
    BlogContext,
    BlogOutline,
    ContentBrief,
    OutlineSection,
    SectionResearchPack,
)
from app.services.llm_service import GroqLLMService, TokenUsageTracker
from app.services.search_provider import WebSearchService
from app.utils.text import slugify

logger = logging.getLogger(__name__)


class PipelineCancelledError(Exception):
    """Raised cleanly when a user cancels an active generation task."""


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


def sync_outline_sections(db: Session, blog: BlogProject, outline: BlogOutline) -> list[BlogSection]:
    """Ensure BlogSection rows match the approved outline while preserving completed sections when possible."""
    existing_by_idx = {
        sec.section_index: sec
        for sec in db.query(BlogSection).filter(BlogSection.blog_id == blog.id).all()
    }
    desired_indices = {s.section_index for s in outline.sections}

    # Remove sections no longer in outline
    for idx, sec in list(existing_by_idx.items()):
        if idx not in desired_indices:
            db.delete(sec)
            del existing_by_idx[idx]

    synced: list[BlogSection] = []
    for item in outline.sections:
        row = existing_by_idx.get(item.section_index)
        if row is None:
            row = BlogSection(
                blog_id=blog.id,
                section_index=item.section_index,
                heading=item.heading,
                level=item.level,
                objective=item.objective,
                target_words=item.target_words,
                status="pending",
            )
            db.add(row)
        else:
            # If heading changed significantly, mark pending so edited section is regenerated
            if row.heading.strip() != item.heading.strip():
                row.status = "pending"
                row.content = ""
                row.summary = ""
            row.heading = item.heading
            row.level = item.level
            row.objective = item.objective
            row.target_words = item.target_words
            db.add(row)
        synced.append(row)

    db.commit()
    return sorted(synced, key=lambda s: s.section_index)


class BlogPipelineOrchestrator:
    """Coordinates all 8 specialized agents with DB-persisted checkpointing and resumption."""

    def __init__(
        self,
        llm_service: GroqLLMService | None = None,
        search_service: WebSearchService | None = None,
    ) -> None:
        self._custom_llm = llm_service
        self._search_service = search_service or WebSearchService()

    def _resolve_llm(self, db: Session, user_id: str, usage_tracker: TokenUsageTracker) -> GroqLLMService:
        if self._custom_llm is not None:
            self._custom_llm.usage_tracker = usage_tracker
            return self._custom_llm
        user_settings = db.query(UserSettings).filter(UserSettings.user_id == user_id).first()
        preferred_model = user_settings.preferred_model if user_settings else None
        return GroqLLMService(model_id=preferred_model, usage_tracker=usage_tracker)

    @staticmethod
    def _append_log(task: GenerationTask, stage: str, message: str) -> None:
        logs = list(task.stage_log or [])
        logs.append({"timestamp": _now_iso(), "stage": stage, "message": message})
        # Cap log history defensively
        task.stage_log = logs[-80:]

    @staticmethod
    def _update_task(
        db: Session,
        task: GenerationTask,
        *,
        status: str | None = None,
        stage: str | None = None,
        message: str | None = None,
        current_section_index: int | None = None,
        current_section_heading: str | None = None,
        completed_sections: int | None = None,
        total_sections: int | None = None,
        usage_tracker: TokenUsageTracker | None = None,
        log_event: bool = True,
    ) -> None:
        if status is not None:
            task.status = status
        if stage is not None:
            task.current_stage = stage
        if message is not None:
            task.status_message = message[:500]
            if log_event:
                BlogPipelineOrchestrator._append_log(task, stage or task.current_stage, message)
        if current_section_index is not None or stage in {"combining", "optimizing", "reviewing", "completed"}:
            task.current_section_index = current_section_index
        if current_section_heading is not None or stage in {"combining", "optimizing", "reviewing", "completed"}:
            task.current_section_heading = current_section_heading
        if completed_sections is not None:
            task.completed_sections = completed_sections
        if total_sections is not None:
            task.total_sections = total_sections
        if usage_tracker is not None:
            task.token_usage_json = usage_tracker.to_dict()
        db.add(task)
        db.commit()
        db.refresh(task)

    @staticmethod
    def _check_cancelled(db: Session, task_id: str) -> None:
        fresh = db.query(GenerationTask.cancel_requested).filter(GenerationTask.id == task_id).first()
        if fresh and fresh[0]:
            raise PipelineCancelledError("Generation cancelled by user.")

    async def generate_outline_stage(self, db: Session, blog: BlogProject) -> tuple[ContentBrief, BlogOutline]:
        """Run Agents 1 & 2 (plus summarizing any uploaded research first) and save outline."""
        usage_tracker = TokenUsageTracker()
        llm = self._resolve_llm(db, blog.user_id, usage_tracker)

        research_rows = (
            db.query(BlogResearch)
            .filter(BlogResearch.blog_id == blog.id)
            .order_by(BlogResearch.chunk_index)
            .all()
        )
        research_agent = ResearchAgent(llm, self._search_service)

        # Map-Reduce summarize any unsummarized uploaded reference chunks
        if research_rows:
            chunk_summaries: list[str] = []
            for row in research_rows:
                if not row.summary:
                    row.summary = await research_agent.summarize_chunk(
                        row.source_name, row.content, row.source_url
                    )
                    db.add(row)
                chunk_summaries.append(row.summary)
            db.commit()
            research_overview = await research_agent.hierarchical_summarize(chunk_summaries, blog.topic)
        else:
            research_overview = ""

        # Agent 1: Topic Analyzer
        analyzer = TopicAnalyzerAgent(llm)
        brief = await analyzer.analyze(
            topic=blog.topic,
            audience=blog.audience,
            purpose=blog.purpose,
            tone=blog.tone,
            complexity=blog.complexity,
            category=blog.category,
            word_count_target=blog.word_count_target,
            keywords=blog.keywords or [],
            special_instructions=blog.special_instructions or "",
            research_overview=research_overview,
        )

        # Agent 2: Outline Generator
        outline_agent = OutlineGeneratorAgent(llm)
        outline = await outline_agent.generate(
            brief=brief,
            word_count_target=blog.word_count_target,
            include_faq=blog.include_faq,
            special_instructions=blog.special_instructions or "",
        )

        blog.content_brief = brief.model_dump()
        blog.outline = outline.model_dump()
        blog.title = outline.title
        blog.slug = slugify(outline.slug or outline.title)
        blog.meta_description = outline.meta_description
        blog.status = "outline_ready"
        blog.outline_approved = False
        db.add(blog)
        db.commit()
        db.refresh(blog)

        sync_outline_sections(db, blog, outline)
        return brief, outline

    async def run_full_pipeline(self, db: Session, task_id: str) -> None:
        """Execute (or resume) the stateful end-to-end blog generation pipeline."""
        settings = get_settings()
        task = db.query(GenerationTask).filter(GenerationTask.id == task_id).first()
        if task is None:
            logger.error("GenerationTask %s not found.", task_id)
            return

        blog = db.query(BlogProject).filter(BlogProject.id == task.blog_id).first()
        if blog is None:
            task.status = "failed"
            task.error_message = "Associated blog project no longer exists."
            db.commit()
            return

        # Rehydrate prior token usage when resuming
        prior_usage = task.token_usage_json or {}
        usage_tracker = TokenUsageTracker(
            prompt_tokens=int(prior_usage.get("prompt_tokens", 0)),
            completion_tokens=int(prior_usage.get("completion_tokens", 0)),
            calls=int(prior_usage.get("calls", 0)),
            retries=int(prior_usage.get("retries", 0)),
            overflow_recoveries=int(prior_usage.get("overflow_recoveries", 0)),
        )

        try:
            llm = self._resolve_llm(db, blog.user_id, usage_tracker)
            task.model_used = llm.model_config.id
            task.cancel_requested = False
            task.error_message = None
            if task.started_at is None:
                task.started_at = _utcnow()
            blog.status = "generating"
            db.add(blog)
            db.add(task)
            db.commit()

            # Stage 1: Analyzing (skip if brief already persisted)
            self._check_cancelled(db, task.id)
            if not blog.content_brief:
                self._update_task(
                    db, task, status="analyzing", stage="analyzing",
                    message="Analyzing topic, audience, intent, and target keywords...",
                    usage_tracker=usage_tracker,
                )
                brief = await TopicAnalyzerAgent(llm).analyze(
                    topic=blog.topic,
                    audience=blog.audience,
                    purpose=blog.purpose,
                    tone=blog.tone,
                    complexity=blog.complexity,
                    category=blog.category,
                    word_count_target=blog.word_count_target,
                    keywords=blog.keywords or [],
                    special_instructions=blog.special_instructions or "",
                )
                blog.content_brief = brief.model_dump()
                db.add(blog)
                db.commit()
            else:
                brief = ContentBrief.model_validate(blog.content_brief)

            # Stage 2: Outlining (skip if outline already persisted)
            self._check_cancelled(db, task.id)
            if not blog.outline:
                self._update_task(
                    db, task, status="outlining", stage="outlining",
                    message="Creating structured blog outline...",
                    usage_tracker=usage_tracker,
                )
                outline = await OutlineGeneratorAgent(llm).generate(
                    brief=brief,
                    word_count_target=blog.word_count_target,
                    include_faq=blog.include_faq,
                    special_instructions=blog.special_instructions or "",
                )
                blog.outline = outline.model_dump()
                blog.title = outline.title
                blog.slug = slugify(outline.slug or outline.title)
                blog.meta_description = outline.meta_description
                db.add(blog)
                db.commit()
            else:
                outline = BlogOutline.model_validate(blog.outline)

            section_rows = sync_outline_sections(db, blog, outline)
            total_sections = len(section_rows)
            already_completed = sum(1 for r in section_rows if r.status == "completed" and r.content.strip())
            self._update_task(
                db, task,
                completed_sections=already_completed,
                total_sections=total_sections,
                usage_tracker=usage_tracker,
                log_event=False,
            )

            # Stage 3: Research & Knowledge Preparation
            self._check_cancelled(db, task.id)
            self._update_task(
                db, task, status="researching", stage="researching",
                message="Preparing reference context and Map-Reduce summaries...",
                usage_tracker=usage_tracker,
            )
            research_agent = ResearchAgent(llm, self._search_service)

            research_rows = (
                db.query(BlogResearch)
                .filter(BlogResearch.blog_id == blog.id)
                .order_by(BlogResearch.chunk_index)
                .all()
            )
            for row in research_rows:
                self._check_cancelled(db, task.id)
                if not row.summary:
                    row.summary = await research_agent.summarize_chunk(
                        row.source_name, row.content, row.source_url
                    )
                    db.add(row)
                    db.commit()

            # Optional verified web search (only runs if enabled AND provider configured)
            has_web_rows = any(r.source_type == "web_search" for r in research_rows)
            if blog.enable_web_research and self._search_service.is_enabled and not has_web_rows:
                self._update_task(
                    db, task, status="researching", stage="researching",
                    message="Running configured external web research...",
                    usage_tracker=usage_tracker,
                )
                web_hits = await research_agent.run_web_research(brief, outline)
                base_idx = len(research_rows)
                for offset, hit in enumerate(web_hits):
                    summary = await research_agent.summarize_chunk(
                        hit["source_name"], hit["content"], hit["source_url"]
                    )
                    new_row = BlogResearch(
                        blog_id=blog.id,
                        source_name=hit["source_name"],
                        source_url=hit["source_url"],
                        source_type="web_search",
                        chunk_index=base_idx + offset,
                        content=hit["content"],
                        summary=summary,
                        metadata_json=hit["metadata_json"],
                        is_verified=True,
                    )
                    db.add(new_row)
                    research_rows.append(new_row)
                db.commit()

            research_dicts: list[dict[str, Any]] = [
                {
                    "source_name": r.source_name,
                    "source_url": r.source_url,
                    "source_type": r.source_type,
                    "summary": r.summary,
                    "content": r.content,
                    "is_verified": r.is_verified,
                }
                for r in research_rows
            ]

            # Build compact rolling BlogContext
            context = BlogContext(
                blog_id=blog.id,
                topic=blog.topic,
                audience=blog.audience,
                purpose=blog.purpose,
                tone=blog.tone,
                complexity=blog.complexity,
                word_count_target=blog.word_count_target,
                primary_keyword=brief.primary_keyword,
                secondary_keywords=brief.secondary_keywords,
                special_instructions=blog.special_instructions or "",
                global_terminology=brief.terminology_glossary,
                brief_summary=brief.content_brief[:600],
                outline_headings=[s.heading for s in outline.sections],
                previous_section_summaries=[],
            )

            # Stage 4: Section-by-Section Writing (RESUMABLE!)
            writer_agent = SectionWriterAgent(llm)
            outline_by_idx = {s.section_index: s for s in outline.sections}
            section_packs: dict[int, SectionResearchPack] = {}

            for row in section_rows:
                self._check_cancelled(db, task.id)

                # Resume: skip already-completed sections while preserving their summary in rolling context
                if row.status == "completed" and row.content.strip():
                    if row.summary:
                        context.previous_section_summaries.append(row.summary)
                    continue

                sec_spec: OutlineSection = outline_by_idx[row.section_index]
                row.status = "generating"
                db.add(row)
                db.commit()

                self._update_task(
                    db, task, status="writing", stage="writing",
                    message=f"Writing section {row.section_index + 1}/{total_sections}: {row.heading}",
                    current_section_index=row.section_index,
                    current_section_heading=row.heading,
                    completed_sections=sum(1 for r in section_rows if r.status == "completed"),
                    total_sections=total_sections,
                    usage_tracker=usage_tracker,
                )

                pack = await research_agent.prepare_section_pack(brief, sec_spec, research_dicts)
                section_packs[row.section_index] = pack

                draft = await writer_agent.write_section(
                    context=context,
                    section=sec_spec,
                    research_pack=pack,
                )

                row.content = draft.markdown_content
                row.summary = draft.compact_summary
                row.status = "completed"
                db.add(row)
                db.commit()

                context.previous_section_summaries.append(draft.compact_summary)
                completed_now = sum(1 for r in section_rows if r.status == "completed")
                self._update_task(
                    db, task, status="writing", stage="writing",
                    message=f"Completed section {completed_now}/{total_sections}: {row.heading}",
                    current_section_index=row.section_index,
                    current_section_heading=row.heading,
                    completed_sections=completed_now,
                    total_sections=total_sections,
                    usage_tracker=usage_tracker,
                )

            # Stage 5: Quality Review + Bounded Targeted Revision Loop
            reviewer_agent = QualityReviewerAgent(llm, score_threshold=settings.quality_score_threshold)
            quality_report = None
            max_revisions = settings.max_revision_attempts

            for attempt in range(max_revisions + 1):
                self._check_cancelled(db, task.id)
                self._update_task(
                    db, task, status="reviewing", stage="reviewing",
                    message=(
                        "Reviewing article quality, coherence, and completeness..."
                        if attempt == 0
                        else f"Re-reviewing after targeted revision round {attempt}..."
                    ),
                    usage_tracker=usage_tracker,
                )
                section_dicts = [
                    {
                        "section_index": r.section_index,
                        "heading": r.heading,
                        "content": r.content,
                        "summary": r.summary,
                    }
                    for r in section_rows
                ]
                quality_report = await reviewer_agent.review(
                    brief=brief,
                    outline=outline,
                    sections=section_dicts,
                    word_count_target=blog.word_count_target,
                )
                blog.quality_report = quality_report.model_dump()
                db.add(blog)
                db.commit()

                if quality_report.passed or not quality_report.sections_to_revise or attempt >= max_revisions:
                    break

                # Revise ONLY the problematic sections
                task.revision_attempt = attempt + 1
                db.add(task)
                db.commit()

                for rev_idx in quality_report.sections_to_revise:
                    self._check_cancelled(db, task.id)
                    target_row = next((r for r in section_rows if r.section_index == rev_idx), None)
                    if target_row is None:
                        continue
                    issues_for_sec = [
                        f"- [{iss.severity}] {iss.description} Fix: {iss.suggested_fix}"
                        for iss in quality_report.issues
                        if iss.section_index == rev_idx
                    ]
                    feedback = "\n".join(issues_for_sec) or quality_report.summary

                    self._update_task(
                        db, task, status="reviewing", stage="reviewing",
                        message=f"Revising section '{target_row.heading}' (round {attempt + 1}/{max_revisions})...",
                        current_section_index=rev_idx,
                        current_section_heading=target_row.heading,
                        usage_tracker=usage_tracker,
                    )
                    target_row.status = "revising"
                    db.add(target_row)
                    db.commit()

                    # Build rolling context using all OTHER sections' summaries
                    rev_context = context.model_copy(
                        update={
                            "previous_section_summaries": [
                                r.summary for r in section_rows if r.section_index < rev_idx and r.summary
                            ]
                        }
                    )
                    draft = await writer_agent.write_section(
                        context=rev_context,
                        section=outline_by_idx[rev_idx],
                        research_pack=section_packs.get(rev_idx),
                        revision_feedback=feedback,
                        previous_draft=target_row.content,
                    )
                    target_row.content = draft.markdown_content
                    target_row.summary = draft.compact_summary
                    target_row.revision_count += 1
                    target_row.status = "completed"
                    db.add(target_row)
                    db.commit()

            # Stage 6: Combine Sections (transition-level polishing only — never full-article rewrite)
            self._check_cancelled(db, task.id)
            self._update_task(
                db, task, status="writing", stage="combining",
                message="Assembling sections and smoothing transitions...",
                usage_tracker=usage_tracker,
            )
            combiner = BlogCombinerAgent(llm)
            combined_markdown = await combiner.combine(
                title=blog.title or outline.title,
                sections_markdown=[r.content for r in section_rows],
                polish_transitions=len(section_rows) > 1,
            )

            # Stage 7: SEO Optimization
            self._check_cancelled(db, task.id)
            self._update_task(
                db, task, status="reviewing", stage="optimizing",
                message="Optimizing SEO title, meta description, slug, FAQ, and link suggestions...",
                usage_tracker=usage_tracker,
            )
            seo_data = await SEOOptimizerAgent(llm).optimize(
                title=blog.title or outline.title,
                article_markdown=combined_markdown,
                brief=brief,
                include_faq=blog.include_faq,
                section_summaries=[r.summary for r in section_rows if r.summary],
            )

            # Stage 8: Final Output Generation & DB Persistence
            self._check_cancelled(db, task.id)
            verified_sources = [
                {"name": r.source_name, "url": r.source_url}
                for r in research_rows
                if r.is_verified and r.source_url
            ]
            final_gen = FinalOutputGenerator()
            final_markdown = final_gen.assemble_final_markdown(
                title=seo_data.optimized_title or blog.title or outline.title,
                body_markdown=combined_markdown,
                seo_data=seo_data,
                include_faq=blog.include_faq,
                verified_sources=verified_sources,
            )
            final_gen.persist_final_output(
                db=db,
                blog=blog,
                final_markdown=final_markdown,
                seo_data=seo_data,
                quality_report=quality_report,
                change_note="Generated by BlogCraft AI multi-agent pipeline",
            )

            task.completed_at = _utcnow()
            self._update_task(
                db, task, status="completed", stage="completed",
                message="Blog post generated, reviewed, SEO-optimized, and saved!",
                completed_sections=total_sections,
                total_sections=total_sections,
                usage_tracker=usage_tracker,
            )

        except PipelineCancelledError:
            logger.info("Generation task %s cancelled by user.", task_id)
            blog.status = "cancelled"
            task.status = "cancelled"
            task.current_stage = "cancelled"
            task.status_message = "Generation cancelled. Completed sections were preserved and can be resumed."
            self._append_log(task, "cancelled", task.status_message)
            task.token_usage_json = usage_tracker.to_dict()
            db.add(blog)
            db.add(task)
            db.commit()

        except Exception as exc:
            logger.exception("Generation task %s failed: %s", task_id, exc)
            # Mark any currently-generating section as failed so resume retries cleanly
            db.rollback()
            task = db.query(GenerationTask).filter(GenerationTask.id == task_id).first()
            blog = db.query(BlogProject).filter(BlogProject.id == task.blog_id).first() if task else None
            if task:
                db.query(BlogSection).filter(
                    BlogSection.blog_id == task.blog_id,
                    BlogSection.status.in_(["generating", "revising"]),
                ).update({"status": "failed"}, synchronize_session=False)
                task.status = "failed"
                task.error_message = str(exc)[:2000]
                task.status_message = "Generation paused due to an error. You can resume from the last completed section."
                self._append_log(task, "failed", f"Error: {str(exc)[:300]}")
                task.token_usage_json = usage_tracker.to_dict()
                db.add(task)
            if blog:
                blog.status = "failed"
                db.add(blog)
            db.commit()
