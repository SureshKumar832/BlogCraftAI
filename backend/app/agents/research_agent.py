"""Agent 3: Research and Knowledge Preparation Agent with hierarchical Map-Reduce summarization."""

from __future__ import annotations

import logging
from typing import Any

from app.prompts.templates import (
    CHUNK_SUMMARIZER_SYSTEM,
    REDUCE_SUMMARIZER_SYSTEM,
    RESEARCH_PACK_SYSTEM,
)
from app.schemas.agent import BlogOutline, ContentBrief, OutlineSection, SectionResearchPack
from app.services.llm_service import GroqLLMService
from app.services.search_provider import WebSearchService
from app.utils.text import wrap_untrusted_data

logger = logging.getLogger(__name__)


class ResearchAgent:
    """Prepares section-aligned research using Map-Reduce summarization and optional web search."""

    def __init__(
        self,
        llm: GroqLLMService,
        search_service: WebSearchService | None = None,
    ) -> None:
        self.llm = llm
        self.search_service = search_service or WebSearchService()

    async def summarize_chunk(self, source_name: str, chunk_text: str, source_url: str | None = None) -> str:
        """Map step: compress a single reference chunk while preserving facts and attribution."""
        wrapped = wrap_untrusted_data(source_name, chunk_text)
        source_label = f"{source_name} ({source_url})" if source_url else source_name
        user_prompt = (
            f"Source: {source_label}\n"
            f"Extract concise factual bullets, definitions, stats, and examples.\n\n{wrapped}"
        )
        resp = await self.llm.generate_text(
            system_prompt=CHUNK_SUMMARIZER_SYSTEM,
            user_prompt=user_prompt,
            max_output_tokens=700,
            temperature=0.2,
        )
        return resp.content.strip()

    async def hierarchical_summarize(self, summaries: list[str], topic: str) -> str:
        """Reduce step: recursively merge summaries until they fit comfortably inside a safe budget."""
        cleaned = [s.strip() for s in summaries if s and s.strip()]
        if not cleaned:
            return ""
        if len(cleaned) == 1:
            return cleaned[0]

        budget_mgr = self.llm.budget_manager
        max_group_tokens = max(
            800,
            min(
                4000,
                budget_mgr.calculate_budget(REDUCE_SUMMARIZER_SYSTEM, "", reserved_output_tokens=700).available_input_tokens // 2,
            ),
        )

        current_level = cleaned
        round_num = 0
        max_rounds = 4

        while len(current_level) > 1 and round_num < max_rounds:
            round_num += 1
            groups: list[list[str]] = []
            current_group: list[str] = []
            group_tokens = 0
            for item in current_level:
                t = budget_mgr.estimate_tokens(item)
                if current_group and group_tokens + t > max_group_tokens:
                    groups.append(current_group)
                    current_group = [item]
                    group_tokens = t
                else:
                    current_group.append(item)
                    group_tokens += t
            if current_group:
                groups.append(current_group)

            next_level: list[str] = []
            for idx, group in enumerate(groups):
                combined = "\n\n---\n\n".join(group)
                prompt = (
                    f"Topic Focus: {topic}\n"
                    f"Consolidate these {len(group)} summary notes (batch {idx + 1}/{len(groups)}) "
                    f"without losing distinct facts or source references:\n\n"
                    f"{wrap_untrusted_data('summary_batch', combined)}"
                )
                resp = await self.llm.generate_text(
                    system_prompt=REDUCE_SUMMARIZER_SYSTEM,
                    user_prompt=prompt,
                    max_output_tokens=700,
                    temperature=0.2,
                )
                next_level.append(resp.content.strip())
            current_level = next_level

        return "\n\n".join(current_level)

    async def run_web_research(self, brief: ContentBrief, outline: BlogOutline) -> list[dict[str, Any]]:
        """Run optional configured web search, preserving real source URLs (never fabricated)."""
        if not self.search_service.is_enabled:
            return []

        queries = [f"{brief.topic} {brief.primary_keyword}"]
        for section in outline.sections[1:-1][:3]:
            queries.append(f"{brief.primary_keyword} {section.heading}")

        seen_urls: set[str] = set()
        results: list[dict[str, Any]] = []
        for q in queries:
            hits = await self.search_service.search(q, max_results=3)
            for hit in hits:
                if hit.url in seen_urls:
                    continue
                seen_urls.add(hit.url)
                results.append(
                    {
                        "source_name": hit.title[:240],
                        "source_url": hit.url,
                        "source_type": "web_search",
                        "content": hit.snippet,
                        "is_verified": True,
                        "metadata_json": {"provider": hit.provider, "query": q},
                    }
                )
        return results

    async def prepare_section_pack(
        self,
        brief: ContentBrief,
        section: OutlineSection,
        research_summaries: list[dict[str, Any]],
    ) -> SectionResearchPack:
        """Select and structure only the research relevant to one planned section."""
        if research_summaries:
            # Simple lexical scoring keeps only the most relevant chunks within token budget
            keywords = set(
                w.lower()
                for w in (section.heading + " " + section.objective + " " + " ".join(section.key_points)).split()
                if len(w) > 3
            )
            scored = []
            for item in research_summaries:
                text_l = (item.get("summary") or item.get("content") or "").lower()
                overlap = sum(1 for kw in keywords if kw in text_l)
                scored.append((overlap, item))
            scored.sort(key=lambda pair: pair[0], reverse=True)
            selected = [pair[1] for pair in scored[:5]]

            notes_blocks = []
            for item in selected:
                src = item.get("source_name", "Reference")
                url = item.get("source_url")
                verified = bool(item.get("is_verified"))
                body = item.get("summary") or item.get("content") or ""
                header = f"Source: {src} | URL: {url or 'none'} | Verified: {verified}"
                notes_blocks.append(f"{header}\n{wrap_untrusted_data(src, body)}")
            notes_text = "\n\n---\n\n".join(notes_blocks)
        else:
            notes_text = (
                "No external search results or uploaded reference documents were supplied. "
                "Provide foundational general-knowledge guidance ONLY and mark is_verified=false "
                "with source_name='General Knowledge' and source_url=null."
            )

        prompt = (
            f"Blog Topic: {brief.topic}\n"
            f"Audience: {brief.audience}\n"
            f"Section Index: {section.section_index}\n"
            f"Section Heading: {section.heading}\n"
            f"Section Objective: {section.objective}\n"
            f"Key Points: {', '.join(section.key_points)}\n\n"
            f"Available Research Material:\n{notes_text}"
        )

        pack = await self.llm.generate_structured(
            system_prompt=RESEARCH_PACK_SYSTEM,
            user_prompt=prompt,
            response_model=SectionResearchPack,
            max_output_tokens=900,
        )
        pack.section_index = section.section_index
        pack.heading = section.heading
        pack.contains_verified_sources = any(f.is_verified for f in pack.facts)
        return pack
