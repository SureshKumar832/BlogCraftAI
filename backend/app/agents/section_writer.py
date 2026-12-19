"""Agent 4: Section Writing Agent — drafts each section independently using rolling context."""

from __future__ import annotations

import logging
import re

from app.prompts.templates import SECTION_SUMMARY_SYSTEM, SECTION_WRITER_SYSTEM
from app.schemas.agent import BlogContext, OutlineSection, SectionDraft, SectionResearchPack
from app.services.llm_service import GroqLLMService
from app.utils.text import count_words

logger = logging.getLogger(__name__)


class SectionWriterAgent:
    """Writes and summarizes one blog section at a time to stay safely inside token limits."""

    def __init__(self, llm: GroqLLMService) -> None:
        self.llm = llm

    async def write_section(
        self,
        context: BlogContext,
        section: OutlineSection,
        research_pack: SectionResearchPack | None = None,
        revision_feedback: str = "",
        previous_draft: str = "",
    ) -> SectionDraft:
        heading_prefix = "##" if section.level <= 2 else "###"
        expected_heading = f"{heading_prefix} {section.heading}"

        research_block = ""
        if research_pack and (research_pack.facts or research_pack.examples_to_use or research_pack.summary_text):
            lines = []
            if research_pack.summary_text:
                lines.append(research_pack.summary_text)
            for fact in research_pack.facts[:8]:
                tag = "[Verified Source]" if fact.is_verified else "[General Knowledge]"
                src = f" ({fact.source_name}: {fact.source_url})" if fact.source_url else f" ({fact.source_name})"
                lines.append(f"- {tag} {fact.claim}{src}")
            if research_pack.examples_to_use:
                lines.append("Suggested Examples: " + "; ".join(research_pack.examples_to_use[:4]))
            research_block = "\n".join(lines)

        local_ctx = context.model_copy(
            update={
                "current_section_objective": section.objective,
                "relevant_facts": (
                    [f"{f.claim} ({f.source_name})" for f in research_pack.facts[:6]] if research_pack else []
                ),
            }
        )

        prompt_parts = [
            "=== COMPACT BLOG CONTEXT ===",
            local_ctx.to_compact_prompt_block(),
            "",
            "=== SECTION TO WRITE ===",
            f"Exact Heading Line: {expected_heading}",
            f"Objective: {section.objective}",
            f"Target Word Count: ~{section.target_words} words",
        ]
        if section.key_points:
            prompt_parts.append("Key Points to Cover:\n" + "\n".join(f"- {kp}" for kp in section.key_points))
        if section.subheadings:
            prompt_parts.append("Helpful H3 Subheadings:\n" + "\n".join(f"- {sh}" for sh in section.subheadings))
        if section.include_elements:
            prompt_parts.append("Recommended Elements: " + ", ".join(section.include_elements))
        if research_block:
            prompt_parts.append("\n=== SECTION RESEARCH NOTES ===\n" + research_block)
        if revision_feedback.strip():
            prompt_parts.append("\n=== REVISION INSTRUCTIONS ===\n" + revision_feedback.strip())
            if previous_draft.strip():
                trimmed_prev = self.llm.budget_manager.truncate_to_token_budget(previous_draft, max_tokens=1500)
                prompt_parts.append("\n=== PREVIOUS DRAFT TO IMPROVE ===\n" + trimmed_prev)

        prompt_parts.append(
            f"\nWrite the complete Markdown for `{expected_heading}` now. Start directly with `{expected_heading}`."
        )

        # Calibrate output token budget generously relative to target word count
        est_output_tokens = min(
            self.llm.model_config.max_output_tokens,
            max(600, int(section.target_words * 2.1) + 250),
        )
        response = await self.llm.generate_text(
            system_prompt=SECTION_WRITER_SYSTEM,
            user_prompt="\n".join(prompt_parts),
            max_output_tokens=est_output_tokens,
        )

        content = response.content.strip()
        if not content.lstrip().startswith("#"):
            content = f"{expected_heading}\n\n{content}"

        compact_summary = await self.summarize_section(section.heading, content)
        return SectionDraft(
            section_index=section.section_index,
            heading=section.heading,
            markdown_content=content,
            compact_summary=compact_summary,
            word_count=count_words(content),
        )

    @staticmethod
    def _extractive_fallback_summary(heading: str, content: str) -> str:
        """Compact non-LLM fallback so an already-drafted section is never lost on summary failure."""
        body_lines = [ln.strip() for ln in content.splitlines() if ln.strip() and not ln.strip().startswith("#") and not ln.strip().startswith("```")]
        plain = re.sub(r"[*_`>]+", "", " ".join(body_lines))
        sentences = re.split(r"(?<=[.!?])\s+", plain)
        excerpt = " ".join(sentences[:2]).strip()
        if len(excerpt) > 260:
            excerpt = excerpt[:257].rsplit(" ", 1)[0] + "..."
        return f"{heading}: {excerpt}" if excerpt else heading

    async def summarize_section(self, heading: str, content: str) -> str:
        """Create a compact summary of a completed section for rolling context memory."""
        trimmed = self.llm.budget_manager.truncate_to_token_budget(content, max_tokens=1400)
        try:
            resp = await self.llm.generate_text(
                system_prompt=SECTION_SUMMARY_SYSTEM,
                user_prompt=f"Section Heading: {heading}\n\nContent:\n{trimmed}",
                max_output_tokens=300,
                temperature=0.2,
            )
            summary = resp.content.strip()
            if summary:
                return summary
        except Exception as exc:
            logger.warning("Section summary LLM call failed for '%s'; using extractive fallback: %s", heading, exc)
        return self._extractive_fallback_summary(heading, content)
