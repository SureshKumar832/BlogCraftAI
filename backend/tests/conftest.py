"""Pytest configuration and shared fixtures with isolated test database and mock Groq service."""

from __future__ import annotations

import os
from collections.abc import Generator
from typing import Any

# Configure isolated test environment BEFORE importing app modules
os.environ["ENVIRONMENT"] = "test"
os.environ["DATABASE_URL"] = "sqlite:///./test_blogcraft.db"
os.environ["JWT_SECRET_KEY"] = "test-secret-key-for-automated-pytest-suite-123456"
os.environ["GROQ_API_KEY"] = "test-fake-key"
os.environ["GENERATION_EXECUTOR"] = "inline"

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import get_settings
from app.core.rate_limit import rate_limiter
from app.db.session import Base, get_db
from app.main import create_app
from app.models import User, UserSettings
from app.schemas.agent import (
    BlogOutline,
    ContentBrief,
    FAQItem,
    LinkSuggestion,
    OutlineSection,
    QualityReport,
    ResearchFact,
    SectionResearchPack,
    SEOMetadata,
)
from app.services.llm_service import LLMResponse, TokenUsageTracker
from app.services.model_registry import model_registry
from app.services.token_manager import TokenBudgetManager

get_settings.cache_clear()

TEST_ENGINE = create_engine(
    "sqlite:///./test_blogcraft.db",
    connect_args={"check_same_thread": False},
)
TestSessionLocal = sessionmaker(bind=TEST_ENGINE, autoflush=False, autocommit=False, expire_on_commit=False)


class MockGroqLLMService:
    """Deterministic in-memory mock implementing the GroqLLMService interface."""

    def __init__(self, fail_on_section_heading: str | None = None, low_score_once: bool = False) -> None:
        self.api_key = "mock"
        self.model_config = model_registry.get("llama-3.3-70b-versatile")
        self.temperature = 0.5
        self.usage_tracker = TokenUsageTracker()
        self.budget_manager = TokenBudgetManager(
            model_id=self.model_config.id,
            max_context_tokens=self.model_config.max_context_tokens,
            max_output_tokens=self.model_config.max_output_tokens,
        )
        self.fail_on_section_heading = fail_on_section_heading
        self._failed_once = False
        self.low_score_once = low_score_once
        self._review_count = 0
        self.calls: list[dict[str, Any]] = []

    async def generate_text(
        self,
        system_prompt: str,
        user_prompt: str,
        max_output_tokens: int | None = None,
        temperature: float | None = None,
        json_mode: bool = False,
    ) -> LLMResponse:
        self.calls.append({"type": "text", "system": system_prompt[:60], "prompt": user_prompt[:120]})
        self.usage_tracker.add(100, 120)

        if (
            self.fail_on_section_heading
            and not self._failed_once
            and f"Exact Heading Line: ## {self.fail_on_section_heading}" in user_prompt
        ):
            self._failed_once = True
            raise RuntimeError("Simulated transient upstream failure")

        if "Summarize the main points covered" in system_prompt:
            return LLMResponse(
                content="Covered core definitions, practical trade-offs, and a concrete example.",
                model=self.model_config.id,
                prompt_tokens=60,
                completion_tokens=20,
            )
        if "Map-Reduce" in system_prompt:
            return LLMResponse(
                content="- Fact extracted faithfully with original source preserved.",
                model=self.model_config.id,
                prompt_tokens=80,
                completion_tokens=25,
            )
        if "Consolidate these" in user_prompt:
            return LLMResponse(
                content="- Merged verified facts from multiple research chunks.",
                model=self.model_config.id,
                prompt_tokens=90,
                completion_tokens=30,
            )
        if "smoothing the seam" in system_prompt:
            return LLMResponse(
                content="Building on those fundamentals, let's examine how this works in production.",
                model=self.model_config.id,
                prompt_tokens=50,
                completion_tokens=18,
            )
        if "Exact Heading Line:" in user_prompt:
            heading_line = next(
                (line.split("Exact Heading Line:", 1)[1].strip() for line in user_prompt.splitlines() if "Exact Heading Line:" in line),
                "## Section",
            )
            return LLMResponse(
                content=(
                    f"{heading_line}\n\n"
                    "This section provides practical, concrete guidance tailored to engineers. "
                    "Rather than relying on abstract theory, consider how each architectural boundary "
                    "prevents cascading failures and keeps token budgets predictable.\n\n"
                    "```python\n"
                    "def check_budget(used: int, limit: int) -> bool:\n"
                    "    return used <= limit\n"
                    "```\n\n"
                    "Teams adopting this pattern see cleaner observability and safer deployments."
                ),
                model=self.model_config.id,
                prompt_tokens=180,
                completion_tokens=160,
            )

        return LLMResponse(
            content="Polished passage with improved clarity and concrete phrasing.",
            model=self.model_config.id,
            prompt_tokens=50,
            completion_tokens=20,
        )

    async def generate_structured(
        self,
        system_prompt: str,
        user_prompt: str,
        response_model: type[Any],
        max_output_tokens: int | None = None,
        temperature: float | None = None,
        repair_attempts: int = 2,
    ) -> Any:
        self.calls.append({"type": "structured", "model": response_model.__name__})
        self.usage_tracker.add(120, 140)

        if response_model is ContentBrief:
            return ContentBrief(
                topic="Agentic AI Engineering",
                audience="Software engineers",
                purpose="Educational",
                tone="Professional and conversational",
                complexity="Intermediate",
                primary_keyword="Agentic AI",
                secondary_keywords=["LLM orchestration", "tool calling", "context management"],
                content_brief="A practical guide to designing reliable agentic AI systems.",
                key_takeaways=["Design explicit state", "Budget tokens dynamically"],
                sections_required=["Introduction", "Core Architecture", "Conclusion"],
                terminology_glossary=["Agent", "Orchestrator", "Token Budget"],
            )
        if response_model is BlogOutline:
            return BlogOutline(
                title="Building Reliable Agentic AI Systems",
                slug="building-reliable-agentic-ai-systems",
                meta_description="Learn how to architect reliable, context-safe agentic AI pipelines in production with Python and Groq.",
                estimated_total_words=1000,
                hook_idea="Open with why naive single-prompt loops break at scale.",
                sections=[
                    OutlineSection(
                        section_index=0,
                        heading="Why Naive AI Loops Break",
                        level=2,
                        objective="Introduce common production failure modes.",
                        key_points=["Context overflow", "Unbounded retries"],
                        target_words=250,
                        include_elements=["example"],
                    ),
                    OutlineSection(
                        section_index=1,
                        heading="Core Architecture Pattern",
                        level=2,
                        objective="Walk through modular orchestration and state persistence.",
                        key_points=["Checkpoints", "Rolling context"],
                        target_words=450,
                        include_elements=["code_snippet"],
                    ),
                    OutlineSection(
                        section_index=2,
                        heading="Practical Takeaways",
                        level=2,
                        objective="Summarize actionable implementation steps.",
                        key_points=["Budget before calling", "Validate structured JSON"],
                        target_words=300,
                        include_elements=["checklist"],
                    ),
                ],
                faq_questions=["What is Agentic AI?", "How do you avoid context overflow?"],
            )
        if response_model is SectionResearchPack:
            return SectionResearchPack(
                section_index=0,
                heading="Section",
                facts=[
                    ResearchFact(
                        claim="Explicit token budgeting prevents silent truncation.",
                        source_name="General Knowledge",
                        source_url=None,
                        is_verified=False,
                    )
                ],
                key_concepts=["Token budgeting"],
                examples_to_use=["Pre-flight check function"],
                gaps_identified=[],
                summary_text="Focus on practical reliability trade-offs.",
                contains_verified_sources=False,
            )
        if response_model is QualityReport:
            self._review_count += 1
            if self.low_score_once and self._review_count == 1:
                return QualityReport(
                    overall_score=62,
                    passed=False,
                    approximate_word_count=200,
                    target_word_count=1000,
                    sections_to_revise=[1],
                    summary="Section 1 needs stronger concrete detail.",
                )
            return QualityReport(
                overall_score=88,
                passed=True,
                structure_score=90,
                relevance_score=89,
                readability_score=87,
                originality_score=86,
                factual_caution_score=90,
                approximate_word_count=900,
                target_word_count=1000,
                strengths=["Clear headings", "Practical code snippet"],
                issues=[],
                missing_sections=[],
                sections_to_revise=[],
                summary="Well-structured, concise, and aligned with the brief.",
            )
        if response_model is SEOMetadata:
            return SEOMetadata(
                optimized_title="Building Reliable Agentic AI Systems in Production",
                slug="building-reliable-agentic-ai-production",
                meta_description="Master context-safe agentic AI architecture with practical state management, retries, and SEO workflows in Python.",
                primary_keyword="Agentic AI",
                secondary_keywords=["LLM orchestration", "tool calling"],
                related_terms=["token budget", "structured outputs"],
                heading_suggestions=["Use action verbs in H2 headings"],
                missing_subtopics=["Observability and tracing"],
                readability_score=86,
                keyword_density_notes="Natural keyword usage throughout headings and body.",
                suggested_links=[
                    LinkSuggestion(
                        anchor_text="FastAPI background tasks",
                        suggested_target="/docs/fastapi-background-workers",
                        link_type="internal",
                        rationale="Connects pipeline architecture to deployment guides.",
                    ),
                    LinkSuggestion(
                        anchor_text="Groq model documentation",
                        suggested_target="https://console.groq.com/docs/models",
                        link_type="external",
                        rationale="Authoritative reference for model context windows.",
                    ),
                ],
                faqs=[
                    FAQItem(
                        question="What is Agentic AI?",
                        answer="Agentic AI combines LLMs with structured orchestration, tools, and persistent state to complete multi-step workflows reliably.",
                    )
                ],
            )
        raise AssertionError(f"Unexpected structured response model: {response_model}")


@pytest.fixture(autouse=True)
def reset_db() -> Generator[None, None, None]:
    rate_limiter.reset()
    Base.metadata.drop_all(bind=TEST_ENGINE)
    Base.metadata.create_all(bind=TEST_ENGINE)
    yield
    Base.metadata.drop_all(bind=TEST_ENGINE)


@pytest.fixture
def db_session() -> Generator[Session, None, None]:
    session = TestSessionLocal()
    try:
        yield session
    finally:
        session.close()


@pytest.fixture
def client() -> Generator[TestClient, None, None]:
    app = create_app()

    def _override_get_db() -> Generator[Session, None, None]:
        db = TestSessionLocal()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = _override_get_db
    with TestClient(app) as tc:
        yield tc


@pytest.fixture
def mock_llm() -> MockGroqLLMService:
    return MockGroqLLMService()


def register_and_login(client: TestClient, email: str = "alice@example.com", name: str = "Alice") -> tuple[str, dict]:
    resp = client.post(
        "/api/auth/register",
        json={"name": name, "email": email, "password": "Password123!"},
    )
    assert resp.status_code == 201, resp.text
    data = resp.json()
    return data["access_token"], data["user"]
