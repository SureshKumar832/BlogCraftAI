"""Agent 1: Topic Analyzer — converts user requirements into a structured ContentBrief."""

from __future__ import annotations

from app.prompts.templates import TOPIC_ANALYZER_SYSTEM
from app.schemas.agent import ContentBrief
from app.services.llm_service import GroqLLMService


class TopicAnalyzerAgent:
    """Analyzes topic, audience, purpose, keywords, and produces a validated ContentBrief."""

    def __init__(self, llm: GroqLLMService) -> None:
        self.llm = llm

    async def analyze(
        self,
        topic: str,
        audience: str,
        purpose: str,
        tone: str,
        complexity: str,
        category: str,
        word_count_target: int,
        keywords: list[str],
        special_instructions: str = "",
        research_overview: str = "",
    ) -> ContentBrief:
        keyword_line = ", ".join(keywords) if keywords else "(none supplied — derive relevant natural keywords)"
        parts = [
            f"Topic: {topic}",
            f"Category: {category}",
            f"Target Audience: {audience}",
            f"Blog Purpose: {purpose}",
            f"Writing Tone: {tone}",
            f"Content Complexity: {complexity}",
            f"Desired Word Count: {word_count_target}",
            f"User-supplied Keywords: {keyword_line}",
        ]
        if special_instructions.strip():
            parts.append(f"Special Instructions: {special_instructions.strip()}")
        if research_overview.strip():
            parts.append(f"Available Reference Summary:\n{research_overview.strip()}")

        user_prompt = "\n".join(parts)
        return await self.llm.generate_structured(
            system_prompt=TOPIC_ANALYZER_SYSTEM,
            user_prompt=user_prompt,
            response_model=ContentBrief,
            max_output_tokens=1200,
        )
