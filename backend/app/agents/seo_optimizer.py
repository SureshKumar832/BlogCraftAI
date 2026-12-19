"""Agent 6: SEO Optimization Agent — refines metadata, keywords, FAQ, and link suggestions."""

from __future__ import annotations

from app.prompts.templates import SEO_OPTIMIZER_SYSTEM
from app.schemas.agent import ContentBrief, SEOMetadata
from app.services.llm_service import GroqLLMService
from app.utils.text import extract_headings, slugify


class SEOOptimizerAgent:
    """Optimizes SEO signals naturally without hurting readability or stuffing keywords."""

    def __init__(self, llm: GroqLLMService) -> None:
        self.llm = llm

    async def optimize(
        self,
        title: str,
        article_markdown: str,
        brief: ContentBrief,
        include_faq: bool = True,
        section_summaries: list[str] | None = None,
    ) -> SEOMetadata:
        headings = [f"{'#' * h['level']} {h['text']}" for h in extract_headings(article_markdown)]

        # Use compact representation if article is very large to protect context budget
        budget = self.llm.budget_manager.calculate_budget(
            SEO_OPTIMIZER_SYSTEM,
            "",
            reserved_output_tokens=1300,
        )
        max_article_tokens = max(1200, min(6000, budget.available_input_tokens // 2))
        if self.llm.budget_manager.estimate_tokens(article_markdown) <= max_article_tokens:
            article_view = article_markdown
        else:
            intro = self.llm.budget_manager.truncate_to_token_budget(article_markdown, max_tokens=max_article_tokens // 2)
            summary_block = "\n".join(f"- {s}" for s in (section_summaries or []))
            article_view = (
                f"{intro}\n\n"
                f"[Article continues — compact section summaries:]\n{summary_block}"
            )

        faq_note = (
            "Generate 3-5 genuinely helpful FAQs relevant to the article."
            if include_faq
            else "Return an empty faqs list."
        )
        prompt = (
            f"Current Title: {title}\n"
            f"Primary Keyword: {brief.primary_keyword}\n"
            f"Secondary Keywords: {', '.join(brief.secondary_keywords)}\n"
            f"Target Audience: {brief.audience}\n"
            f"Purpose: {brief.purpose}\n"
            f"Heading Outline:\n" + "\n".join(headings[:25]) + "\n\n"
            f"FAQ Instruction: {faq_note}\n\n"
            f"Article Content:\n{article_view}"
        )

        seo = await self.llm.generate_structured(
            system_prompt=SEO_OPTIMIZER_SYSTEM,
            user_prompt=prompt,
            response_model=SEOMetadata,
            max_output_tokens=1500,
        )
        seo.slug = slugify(seo.slug or seo.optimized_title or title)
        return seo
