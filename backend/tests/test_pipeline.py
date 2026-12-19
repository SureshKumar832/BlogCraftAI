"""Tests for multi-agent pipeline orchestration, Map-Reduce research, revision loop, and resumption."""

from __future__ import annotations

import pytest
from sqlalchemy.orm import Session

from app.agents.research_agent import ResearchAgent
from app.core.security import hash_password
from app.models import BlogProject, BlogResearch, BlogSection, GenerationTask, User
from app.orchestration.pipeline import BlogPipelineOrchestrator
from tests.conftest import MockGroqLLMService


def _create_user_and_blog(db: Session, topic: str = "Agentic AI Systems") -> tuple[User, BlogProject]:
    user = User(name="Tester", email="tester@example.com", password_hash=hash_password("Password123!"))
    db.add(user)
    db.flush()
    blog = BlogProject(
        user_id=user.id,
        topic=topic,
        audience="Backend engineers",
        purpose="Educational",
        tone="Professional",
        category="AI",
        complexity="Intermediate",
        word_count_target=1000,
        keywords=["Agentic AI"],
    )
    db.add(blog)
    db.commit()
    db.refresh(blog)
    return user, blog


@pytest.mark.asyncio
async def test_hierarchical_map_reduce_summarization(mock_llm: MockGroqLLMService) -> None:
    from app.services.token_manager import TokenBudgetManager

    # Use a tight simulated context window so multi-round hierarchical reduction executes
    mock_llm.budget_manager = TokenBudgetManager(
        model_id=mock_llm.model_config.id,
        max_context_tokens=2048,
        max_output_tokens=700,
    )
    agent = ResearchAgent(mock_llm)
    summaries = [f"- Verified point {i}: " + ("important technical detail " * 80) for i in range(10)]
    merged = await agent.hierarchical_summarize(summaries, topic="Distributed Systems")
    assert merged.strip()
    assert mock_llm.usage_tracker.calls >= 2


@pytest.mark.asyncio
async def test_full_pipeline_with_targeted_revision_loop(db_session: Session) -> None:
    user, blog = _create_user_and_blog(db_session)
    db_session.add(
        BlogResearch(
            blog_id=blog.id,
            source_name="architecture-notes.md",
            source_type="upload",
            chunk_index=0,
            content="Explicit state machines prevent silent generation failures.",
            summary="",
            metadata_json={},
            is_verified=True,
        )
    )
    db_session.commit()

    mock = MockGroqLLMService(low_score_once=True)
    orchestrator = BlogPipelineOrchestrator(llm_service=mock)

    brief, outline = await orchestrator.generate_outline_stage(db_session, blog)
    assert brief.primary_keyword == "Agentic AI"
    assert len(outline.sections) == 3
    assert blog.status == "outline_ready"

    task = GenerationTask(blog_id=blog.id, user_id=user.id, status="pending", current_stage="pending")
    db_session.add(task)
    db_session.commit()

    await orchestrator.run_full_pipeline(db_session, task.id)
    db_session.refresh(task)
    db_session.refresh(blog)

    assert task.status == "completed"
    assert task.revision_attempt == 1
    assert blog.status == "completed"
    assert blog.final_content.startswith("# Building Reliable Agentic AI Systems")
    assert "## Frequently Asked Questions" in blog.final_content
    assert "Editorial Suggestions" in blog.final_content
    assert blog.quality_report is not None
    assert blog.quality_report["passed"] is True
    assert len(blog.versions) == 1

    # Section 1 was targeted and revised once
    sec1 = (
        db_session.query(BlogSection)
        .filter(BlogSection.blog_id == blog.id, BlogSection.section_index == 1)
        .first()
    )
    assert sec1 is not None and sec1.revision_count == 1


@pytest.mark.asyncio
async def test_pipeline_resumes_from_last_completed_section(db_session: Session) -> None:
    user, blog = _create_user_and_blog(db_session)
    # Fail once when writing the second section heading
    failing_mock = MockGroqLLMService(fail_on_section_heading="Core Architecture Pattern")
    orchestrator = BlogPipelineOrchestrator(llm_service=failing_mock)

    await orchestrator.generate_outline_stage(db_session, blog)
    task = GenerationTask(blog_id=blog.id, user_id=user.id, status="pending", current_stage="pending")
    db_session.add(task)
    db_session.commit()

    # First run fails partway through section 1 — section 0 MUST already be saved
    await orchestrator.run_full_pipeline(db_session, task.id)
    db_session.refresh(task)
    db_session.refresh(blog)
    assert task.status == "failed"

    sec0_after_fail = (
        db_session.query(BlogSection)
        .filter(BlogSection.blog_id == blog.id, BlogSection.section_index == 0)
        .first()
    )
    assert sec0_after_fail is not None and sec0_after_fail.status == "completed"
    original_sec0_content = sec0_after_fail.content

    # Resume with healthy mock: section 0 must NOT be regenerated, pipeline finishes cleanly
    healthy_mock = MockGroqLLMService()
    resume_orchestrator = BlogPipelineOrchestrator(llm_service=healthy_mock)
    await resume_orchestrator.run_full_pipeline(db_session, task.id)

    db_session.refresh(task)
    db_session.refresh(blog)
    db_session.refresh(sec0_after_fail)
    assert task.status == "completed"
    assert blog.status == "completed"
    assert sec0_after_fail.content == original_sec0_content
    # Ensure section 0 was skipped during resume
    assert not any("Why Naive AI Loops Break" in c.get("prompt", "") for c in healthy_mock.calls)
