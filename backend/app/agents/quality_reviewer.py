"""Agent 7: Quality Review Agent — audits draft quality and flags specific sections for revision."""

from __future__ import annotations

from app.core.config import get_settings
from app.prompts.templates import QUALITY_REVIEWER_SYSTEM
from app.schemas.agent import BlogOutline, ContentBrief, QualityReport
from app.services.llm_service import GroqLLMService
from app.utils.text import count_words


class QualityReviewerAgent:
    """Reviews blog drafts against requirements using context-safe compact views."""

    def __init__(self, llm: GroqLLMService, score_threshold: int | None = None) -> None:
        self.llm = llm
        self.score_threshold = (
            score_threshold if score_threshold is not None else get_settings().quality_score_threshold
        )

    async def review(
        self,
        brief: ContentBrief,
        outline: BlogOutline,
        sections: list[dict],
        word_count_target: int,
    ) -> QualityReport:
        """Review completed sections against user goals, structure, repetition, and factual caution."""
        full_text = "\n\n".join(s.get("content", "") for s in sections)
        actual_words = count_words(full_text)

        budget = self.llm.budget_manager.calculate_budget(
            QUALITY_REVIEWER_SYSTEM, "", reserved_output_tokens=1200
        )
        max_content_tokens = max(1500, min(8000, budget.available_input_tokens // 2))

        if self.llm.budget_manager.estimate_tokens(full_text) <= max_content_tokens:
            draft_blocks = [
                f"[SECTION {s['section_index']}] {s['heading']}\n{s['content']}"
                for s in sections
            ]
            draft_view = "\n\n---\n\n".join(draft_blocks)
        else:
            # Recursive/compact fallback for very long articles: review summaries + excerpt per section
            per_section_budget = max(180, max_content_tokens // max(1, len(sections)))
            draft_blocks = []
            for s in sections:
                excerpt = self.llm.budget_manager.truncate_to_token_budget(
                    s.get("content", ""), max_tokens=per_section_budget
                )
                draft_blocks.append(
                    f"[SECTION {s['section_index']}] {s['heading']} (Summary: {s.get('summary', '')})\n{excerpt}"
                )
            draft_view = "\n\n---\n\n".join(draft_blocks)

        outline_summary = "\n".join(
            f"- [{sec.section_index}] {sec.heading} (~{sec.target_words}w): {sec.objective}"
            for sec in outline.sections
        )

        prompt = (
            f"Original Brief:\n{brief.model_dump_json(indent=2)}\n\n"
            f"Planned Outline:\n{outline_summary}\n\n"
            f"Target Word Count: {word_count_target}\n"
            f"Actual Word Count: {actual_words}\n"
            f"Pass Threshold: {self.score_threshold}/100\n\n"
            f"Draft Article Sections:\n{draft_view}"
        )

        report = await self.llm.generate_structured(
            system_prompt=QUALITY_REVIEWER_SYSTEM,
            user_prompt=prompt,
            response_model=QualityReport,
            max_output_tokens=1300,
        )
        report.approximate_word_count = actual_words
        report.target_word_count = word_count_target
        report.passed = report.overall_score >= self.score_threshold

        # Ensure flagged section indices are valid & unique
        valid_indices = {s["section_index"] for s in sections}
        inferred = {
            issue.section_index
            for issue in report.issues
            if issue.section_index is not None and issue.severity in {"medium", "high"}
        }
        merged = sorted((set(report.sections_to_revise) | inferred) & valid_indices)
        report.sections_to_revise = merged[:3]  # Keep revisions focused & bounded
        return report
