"""Reusable token budget manager for context-window-safe LLM orchestration."""

from __future__ import annotations

import logging
import math
import re
from dataclasses import dataclass
from typing import Sequence

logger = logging.getLogger(__name__)

# Optional tiktoken dependency for accurate BPE counting
try:
    import tiktoken  # type: ignore
except ImportError:  # pragma: no cover
    tiktoken = None


@dataclass(frozen=True)
class BudgetAllocation:
    """Calculated token allocation before an LLM request."""

    model_context_limit: int
    reserved_output_tokens: int
    system_prompt_tokens: int
    safety_margin_tokens: int
    available_input_tokens: int
    estimated_input_tokens: int

    @property
    def fits(self) -> bool:
        """True if estimated input fits within the safe input budget."""
        return self.estimated_input_tokens <= self.available_input_tokens

    @property
    def overflow_tokens(self) -> int:
        """Number of tokens exceeding the available budget (0 if fits)."""
        return max(0, self.estimated_input_tokens - self.available_input_tokens)


class TokenBudgetManager:
    """Estimates tokens, enforces safe budgets, and chunks text along natural boundaries."""

    def __init__(
        self,
        model_id: str,
        max_context_tokens: int,
        max_output_tokens: int,
        safety_margin_ratio: float = 0.08,
        min_safety_margin_tokens: int = 256,
    ) -> None:
        self.model_id = model_id
        self.max_context_tokens = max(512, max_context_tokens)
        self.max_output_tokens = max(128, min(max_output_tokens, self.max_context_tokens // 2))
        self.safety_margin_ratio = safety_margin_ratio
        self.min_safety_margin_tokens = min_safety_margin_tokens
        self._encoding = self._load_encoding(model_id)

    @staticmethod
    def _load_encoding(model_id: str):
        if tiktoken is None:
            return None
        encoding_name = "o200k_base" if "gpt-oss" in model_id.lower() or "4o" in model_id.lower() else "cl100k_base"
        try:
            return tiktoken.get_encoding(encoding_name)
        except Exception as exc:  # pragma: no cover
            logger.debug("Falling back to conservative token estimator (%s)", exc)
            return None

    def estimate_tokens(self, text: str) -> int:
        """Estimate tokens for a string using tiktoken when available, else conservative heuristic.

        Note: Non-OpenAI tokenizers (e.g. Llama) can tokenize symbols/code slightly differently
        from cl100k_base, so we apply a modest +12% conservatism multiplier.
        """
        if not text:
            return 0
        if self._encoding is not None:
            base = len(self._encoding.encode(text, disallowed_special=()))
            return math.ceil(base * 1.12)

        # Conservative fallback that accounts for words, punctuation, and code symbols
        words = len(text.split())
        char_est = math.ceil(len(text) / 3.2)
        word_est = math.ceil(words * 1.45)
        return max(char_est, word_est)

    def estimate_messages_tokens(self, messages: Sequence[dict[str, str]]) -> int:
        """Estimate total tokens across a list of chat messages including framing overhead."""
        total = 6  # assistant reply priming overhead
        for msg in messages:
            total += 4  # per-message role/delimiter overhead
            total += self.estimate_tokens(msg.get("role", ""))
            total += self.estimate_tokens(msg.get("content", ""))
        return total

    def calculate_budget(
        self,
        system_prompt: str,
        user_prompt: str,
        reserved_output_tokens: int | None = None,
        extra_context_tokens: int = 0,
    ) -> BudgetAllocation:
        """Calculate safe remaining input token budget before calling the model."""
        output_reserve = min(
            reserved_output_tokens or min(2048, self.max_output_tokens),
            self.max_output_tokens,
        )
        system_tokens = self.estimate_tokens(system_prompt) + 12
        safety_margin = max(
            self.min_safety_margin_tokens,
            math.ceil(self.max_context_tokens * self.safety_margin_ratio),
        )
        available = max(
            0,
            self.max_context_tokens - output_reserve - system_tokens - safety_margin - extra_context_tokens,
        )
        user_tokens = self.estimate_tokens(user_prompt) + 8

        return BudgetAllocation(
            model_context_limit=self.max_context_tokens,
            reserved_output_tokens=output_reserve,
            system_prompt_tokens=system_tokens,
            safety_margin_tokens=safety_margin,
            available_input_tokens=available,
            estimated_input_tokens=user_tokens,
        )

    def truncate_to_token_budget(self, text: str, max_tokens: int, suffix: str = "\n\n[...trimmed for context budget...]") -> str:
        """Trim text cleanly along paragraph or sentence boundaries to fit within max_tokens."""
        if max_tokens <= 0:
            return ""
        if self.estimate_tokens(text) <= max_tokens:
            return text

        suffix_tokens = self.estimate_tokens(suffix)
        target = max(16, max_tokens - suffix_tokens)

        paragraphs = re.split(r"\n{2,}", text)
        kept: list[str] = []
        used = 0
        for para in paragraphs:
            p_tokens = self.estimate_tokens(para)
            if used + p_tokens + 2 <= target:
                kept.append(para)
                used += p_tokens + 2
            else:
                break

        if kept:
            return "\n\n".join(kept).rstrip() + suffix

        # Single oversized paragraph: trim by binary search on characters
        lo, hi = 0, len(text)
        while lo < hi:
            mid = (lo + hi + 1) // 2
            if self.estimate_tokens(text[:mid]) <= target:
                lo = mid
            else:
                hi = mid - 1
        trimmed = text[:lo].rsplit(" ", 1)[0] or text[:lo]
        return trimmed.rstrip() + suffix

    def chunk_text(
        self,
        text: str,
        max_chunk_tokens: int,
        overlap_tokens: int = 120,
    ) -> list[str]:
        """Split text into coherent chunks preserving heading and paragraph boundaries."""
        if not text or not text.strip():
            return []
        max_chunk_tokens = max(128, max_chunk_tokens)
        overlap_tokens = max(0, min(overlap_tokens, max_chunk_tokens // 4))

        if self.estimate_tokens(text) <= max_chunk_tokens:
            return [text.strip()]

        # Prefer splitting on markdown headings first, then blank lines
        heading_blocks = re.split(r"(?m)(?=^#{1,4}\s+)", text)
        segments: list[str] = []
        for block in heading_blocks:
            block = block.strip()
            if not block:
                continue
            if self.estimate_tokens(block) <= max_chunk_tokens:
                segments.append(block)
            else:
                # Split large heading block by paragraphs
                for para in re.split(r"\n{2,}", block):
                    para = para.strip()
                    if not para:
                        continue
                    if self.estimate_tokens(para) <= max_chunk_tokens:
                        segments.append(para)
                    else:
                        # Split huge paragraph by sentences / hard slices
                        sentences = re.split(r"(?<=[.!?])\s+", para)
                        for sent in sentences:
                            sent = sent.strip()
                            if not sent:
                                continue
                            if self.estimate_tokens(sent) <= max_chunk_tokens:
                                segments.append(sent)
                            else:
                                # Hard slice by estimated character width
                                chars_per_chunk = max(200, int(max_chunk_tokens * 2.6))
                                for i in range(0, len(sent), chars_per_chunk):
                                    part = sent[i : i + chars_per_chunk].strip()
                                    if part:
                                        segments.append(part)

        chunks: list[str] = []
        current_parts: list[str] = []
        current_tokens = 0

        for seg in segments:
            seg_tokens = self.estimate_tokens(seg)
            if current_parts and current_tokens + seg_tokens + 2 > max_chunk_tokens:
                chunks.append("\n\n".join(current_parts).strip())
                # Keep trailing overlap parts for cross-chunk continuity
                overlap_parts: list[str] = []
                overlap_used = 0
                for prev in reversed(current_parts):
                    pt = self.estimate_tokens(prev)
                    if overlap_used + pt <= overlap_tokens:
                        overlap_parts.insert(0, prev)
                        overlap_used += pt
                    else:
                        break
                current_parts = overlap_parts
                current_tokens = overlap_used

            current_parts.append(seg)
            current_tokens += seg_tokens + 2

        if current_parts:
            chunks.append("\n\n".join(current_parts).strip())

        return chunks
