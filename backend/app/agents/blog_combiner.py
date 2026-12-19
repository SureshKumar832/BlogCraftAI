"""Agent 5: Blog Combining Agent — assembles sections smoothly via seam-level refinement."""

from __future__ import annotations

import logging
import re

from app.prompts.templates import TRANSITION_POLISHER_SYSTEM
from app.services.llm_service import GroqLLMService

logger = logging.getLogger(__name__)


class BlogCombinerAgent:
    """Combines independently drafted sections without full-article single-call rewrites."""

    def __init__(self, llm: GroqLLMService) -> None:
        self.llm = llm

    @staticmethod
    def _split_heading_and_body(markdown_section: str) -> tuple[str, str]:
        lines = markdown_section.strip().splitlines()
        if lines and lines[0].lstrip().startswith("#"):
            heading = lines[0].strip()
            body = "\n".join(lines[1:]).strip()
            return heading, body
        return "", markdown_section.strip()

    @staticmethod
    def _tail_paragraphs(text: str, max_chars: int = 500) -> str:
        paras = [p.strip() for p in re.split(r"\n{2,}", text.strip()) if p.strip()]
        if not paras:
            return ""
        tail = paras[-1]
        return tail[-max_chars:]

    @staticmethod
    def _head_paragraph(text: str) -> tuple[str, str]:
        paras = re.split(r"\n{2,}", text.strip(), maxsplit=1)
        if not paras:
            return "", ""
        if len(paras) == 1:
            return paras[0].strip(), ""
        return paras[0].strip(), paras[1].strip()

    async def combine(
        self,
        title: str,
        sections_markdown: list[str],
        polish_transitions: bool = True,
    ) -> str:
        """Assemble sections into one cohesive article, polishing only boundary transitions.

        This avoids rewriting the entire article in a single LLM call, preventing silent
        truncation and preserving code blocks, lists, tables, and citations intact.
        """
        cleaned = [s.strip() for s in sections_markdown if s and s.strip()]
        if not cleaned:
            return f"# {title}\n"

        assembled: list[str] = [cleaned[0]]
        for idx in range(1, len(cleaned)):
            prev_text = assembled[-1]
            curr_text = cleaned[idx]

            if polish_transitions:
                curr_heading, curr_body = self._split_heading_and_body(curr_text)
                first_para, rest_body = self._head_paragraph(curr_body)
                # Skip polishing if opening paragraph is a code block, table, or list
                if first_para and not first_para.startswith(("```", "|", "-", "*", "1.")):
                    prev_tail = self._tail_paragraphs(prev_text)
                    try:
                        resp = await self.llm.generate_text(
                            system_prompt=TRANSITION_POLISHER_SYSTEM,
                            user_prompt=(
                                f"END OF PREVIOUS SECTION:\n{prev_tail}\n\n"
                                f"OPENING OF NEXT SECTION ({curr_heading}):\n{first_para}\n\n"
                                "Return only the polished opening paragraph:"
                            ),
                            max_output_tokens=500,
                            temperature=0.3,
                        )
                        polished_first = resp.content.strip()
                        if polished_first and len(polished_first) <= max(600, len(first_para) * 2):
                            rebuilt_body = f"{polished_first}\n\n{rest_body}".strip() if rest_body else polished_first
                            curr_text = f"{curr_heading}\n\n{rebuilt_body}".strip() if curr_heading else rebuilt_body
                    except Exception as exc:
                        logger.warning("Transition polish skipped for seam %d: %s", idx, exc)

            assembled.append(curr_text)

        article_body = "\n\n".join(assembled).strip()
        if not article_body.startswith("# "):
            return f"# {title.strip()}\n\n{article_body}"
        return article_body
