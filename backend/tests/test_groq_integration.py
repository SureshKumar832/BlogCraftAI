"""Optional live Groq integration tests.

Run manually with a real key:
    GROQ_API_KEY=gsk_... pytest -m integration
"""

from __future__ import annotations

import os

import pytest

from app.agents.outline_generator import OutlineGeneratorAgent
from app.agents.topic_analyzer import TopicAnalyzerAgent
from app.services.llm_service import GroqLLMService


@pytest.mark.integration
@pytest.mark.asyncio
@pytest.mark.skipif(not os.getenv("RUN_LIVE_GROQ_TESTS"), reason="Set RUN_LIVE_GROQ_TESTS=1 to call Groq API")
async def test_live_groq_topic_and_outline_generation() -> None:
    api_key = os.getenv("GROQ_API_KEY", "")
    assert api_key, "GROQ_API_KEY is required for integration tests."
    llm = GroqLLMService(api_key=api_key)

    brief = await TopicAnalyzerAgent(llm).analyze(
        topic="Python Asyncio Best Practices",
        audience="Intermediate Python developers",
        purpose="Educational",
        tone="Practical and concise",
        complexity="Intermediate",
        category="Python",
        word_count_target=1000,
        keywords=["python asyncio", "async await"],
    )
    assert brief.primary_keyword

    outline = await OutlineGeneratorAgent(llm).generate(brief=brief, word_count_target=1000)
    assert len(outline.sections) >= 3
