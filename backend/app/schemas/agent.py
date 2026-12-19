"""Pydantic v2 schemas for AI agent inputs, outputs, and rolling context state."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field


class ContentBrief(BaseModel):
    """Validated output from Agent 1: Topic Analyzer."""

    topic: str
    audience: str
    purpose: str
    tone: str
    complexity: str = "Intermediate"
    primary_keyword: str
    secondary_keywords: list[str] = Field(default_factory=list)
    search_intent: str = "Informational"
    angle: str = ""
    content_brief: str
    key_takeaways: list[str] = Field(default_factory=list)
    sections_required: list[str] = Field(default_factory=list)
    terminology_glossary: list[str] = Field(default_factory=list)


class OutlineSection(BaseModel):
    """A single planned section in a blog outline."""

    section_index: int = Field(ge=0)
    heading: str
    level: int = Field(default=2, ge=2, le=3)
    objective: str
    key_points: list[str] = Field(default_factory=list)
    target_words: int = Field(default=250, ge=50, le=1500)
    include_elements: list[str] = Field(
        default_factory=list,
        description="Suggested rich elements: example, code_snippet, table, comparison, checklist, faq",
    )
    subheadings: list[str] = Field(default_factory=list)


class BlogOutline(BaseModel):
    """Validated output from Agent 2: Blog Outline Generator."""

    title: str
    slug: str
    meta_description: str
    estimated_total_words: int = Field(ge=100)
    hook_idea: str = ""
    sections: list[OutlineSection] = Field(min_length=2)
    faq_questions: list[str] = Field(default_factory=list)


class ResearchFact(BaseModel):
    """A single grounded fact or concept extracted for a section."""

    claim: str
    source_name: str
    source_url: str | None = None
    is_verified: bool = False


class SectionResearchPack(BaseModel):
    """Prepared research context mapped to a specific outline section."""

    section_index: int
    heading: str
    facts: list[ResearchFact] = Field(default_factory=list)
    key_concepts: list[str] = Field(default_factory=list)
    examples_to_use: list[str] = Field(default_factory=list)
    gaps_identified: list[str] = Field(default_factory=list)
    summary_text: str = ""
    contains_verified_sources: bool = False


class SectionDraft(BaseModel):
    """Output from Agent 4: Section Writing Agent."""

    section_index: int
    heading: str
    markdown_content: str
    compact_summary: str
    word_count: int = 0


class LinkSuggestion(BaseModel):
    """Suggested internal or external link (always clearly labeled as a suggestion)."""

    anchor_text: str
    suggested_target: str
    link_type: Literal["internal", "external"]
    rationale: str


class FAQItem(BaseModel):
    """Question/answer entry for article FAQ."""

    question: str
    answer: str


class SEOMetadata(BaseModel):
    """Validated output from Agent 6: SEO Optimization Agent."""

    optimized_title: str
    slug: str
    meta_description: str
    primary_keyword: str
    secondary_keywords: list[str] = Field(default_factory=list)
    related_terms: list[str] = Field(default_factory=list)
    heading_suggestions: list[str] = Field(default_factory=list)
    missing_subtopics: list[str] = Field(default_factory=list)
    readability_score: int = Field(default=80, ge=0, le=100)
    keyword_density_notes: str = ""
    suggested_links: list[LinkSuggestion] = Field(default_factory=list)
    faqs: list[FAQItem] = Field(default_factory=list)


class QualityIssue(BaseModel):
    """Specific issue flagged by Agent 7: Quality Review Agent."""

    section_index: int | None = None
    severity: Literal["low", "medium", "high"] = "medium"
    category: str = "clarity"
    description: str
    suggested_fix: str = ""


class QualityReport(BaseModel):
    """Validated output from Agent 7: Quality Review Agent."""

    overall_score: int = Field(ge=0, le=100)
    passed: bool
    structure_score: int = Field(default=80, ge=0, le=100)
    relevance_score: int = Field(default=80, ge=0, le=100)
    readability_score: int = Field(default=80, ge=0, le=100)
    originality_score: int = Field(default=80, ge=0, le=100)
    factual_caution_score: int = Field(default=80, ge=0, le=100)
    approximate_word_count: int = 0
    target_word_count: int = 0
    strengths: list[str] = Field(default_factory=list)
    issues: list[QualityIssue] = Field(default_factory=list)
    missing_sections: list[str] = Field(default_factory=list)
    sections_to_revise: list[int] = Field(default_factory=list)
    summary: str = ""


class BlogContext(BaseModel):
    """Compact rolling context passed between agents without overflowing token limits."""

    blog_id: str
    topic: str
    audience: str
    purpose: str
    tone: str
    complexity: str
    word_count_target: int
    primary_keyword: str
    secondary_keywords: list[str] = Field(default_factory=list)
    special_instructions: str = ""
    global_terminology: list[str] = Field(default_factory=list)
    brief_summary: str = ""
    outline_headings: list[str] = Field(default_factory=list)
    previous_section_summaries: list[str] = Field(default_factory=list)
    current_section_objective: str = ""
    relevant_facts: list[str] = Field(default_factory=list)

    def to_compact_prompt_block(self, max_summaries: int = 8) -> str:
        """Render a concise, token-efficient textual snapshot for LLM prompts."""
        recent_summaries = self.previous_section_summaries[-max_summaries:]
        older_count = max(0, len(self.previous_section_summaries) - len(recent_summaries))
        summary_lines = []
        if older_count:
            summary_lines.append(f"- ({older_count} earlier section(s) already covered prior fundamentals.)")
        for idx, s in enumerate(recent_summaries, start=older_count + 1):
            summary_lines.append(f"- Section {idx}: {s}")

        parts = [
            f"Topic: {self.topic}",
            f"Audience: {self.audience} | Complexity: {self.complexity}",
            f"Purpose: {self.purpose} | Tone: {self.tone}",
            f"Primary Keyword: {self.primary_keyword}",
        ]
        if self.secondary_keywords:
            parts.append(f"Secondary Keywords: {', '.join(self.secondary_keywords[:8])}")
        if self.global_terminology:
            parts.append(f"Consistent Terminology: {', '.join(self.global_terminology[:10])}")
        if self.brief_summary:
            parts.append(f"Content Brief: {self.brief_summary}")
        if self.outline_headings:
            parts.append("Full Outline: " + " | ".join(self.outline_headings))
        if summary_lines:
            parts.append("Already Covered (do NOT repeat):\n" + "\n".join(summary_lines))
        if self.current_section_objective:
            parts.append(f"Current Section Objective: {self.current_section_objective}")
        if self.relevant_facts:
            parts.append("Relevant Facts/References:\n" + "\n".join(f"- {f}" for f in self.relevant_facts[:10]))
        if self.special_instructions:
            parts.append(f"Special Instructions: {self.special_instructions}")
        return "\n".join(parts)
