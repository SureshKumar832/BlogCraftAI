"""Agent 2: Blog Outline Generator — builds a logical, non-redundant BlogOutline."""

from __future__ import annotations

from app.prompts.templates import OUTLINE_GENERATOR_SYSTEM
from app.schemas.agent import BlogOutline, ContentBrief
from app.services.llm_service import GroqLLMService
from app.utils.text import slugify


class OutlineGeneratorAgent:
    """Generates a validated, word-count-calibrated BlogOutline before writing begins."""

    def __init__(self, llm: GroqLLMService) -> None:
        self.llm = llm

    async def generate(
        self,
        brief: ContentBrief,
        word_count_target: int,
        include_faq: bool = True,
        special_instructions: str = "",
    ) -> BlogOutline:
        # Guide section count naturally from desired article length
        if word_count_target <= 800:
            suggested_sections = "4-5 sections (intro, 2-3 body, conclusion)"
        elif word_count_target <= 1500:
            suggested_sections = "6-7 sections (intro, 4-5 body, conclusion)"
        elif word_count_target <= 2500:
            suggested_sections = "7-9 sections (intro, 5-7 body, conclusion)"
        else:
            suggested_sections = "9-12 sections (intro, 7-10 body, conclusion)"

        faq_note = (
            "Include 3-5 realistic FAQ questions in faq_questions."
            if include_faq
            else "Leave faq_questions empty."
        )
        prompt = (
            f"Content Brief:\n{brief.model_dump_json(indent=2)}\n\n"
            f"Target Total Word Count: {word_count_target}\n"
            f"Recommended Section Count: {suggested_sections}\n"
            f"FAQ Requirement: {faq_note}\n"
        )
        if special_instructions.strip():
            prompt += f"Special Instructions: {special_instructions.strip()}\n"

        outline = await self.llm.generate_structured(
            system_prompt=OUTLINE_GENERATOR_SYSTEM,
            user_prompt=prompt,
            response_model=BlogOutline,
            max_output_tokens=1800,
        )

        # Normalize sequential section indices and clean slug
        outline.slug = slugify(outline.slug or outline.title)
        for idx, section in enumerate(outline.sections):
            section.section_index = idx
        outline.estimated_total_words = sum(s.target_words for s in outline.sections)
        return outline
