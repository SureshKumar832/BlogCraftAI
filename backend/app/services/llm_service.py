"""Groq LLM client service with dynamic token budgeting, retries, and overflow recovery."""

from __future__ import annotations

import asyncio
import json
import logging
import random
import re
from dataclasses import dataclass, field
from typing import Any, TypeVar

from pydantic import BaseModel, ValidationError

from app.core.config import get_settings
from app.core.exceptions import ContextOverflowError, LLMConfigurationError, LLMServiceError
from app.services.model_registry import ModelConfig, model_registry
from app.services.token_manager import TokenBudgetManager
from app.utils.text import strip_json_fences

logger = logging.getLogger(__name__)

T = TypeVar("T", bound=BaseModel)


@dataclass
class TokenUsageTracker:
    """Accumulates prompt and completion tokens across a multi-agent generation run."""

    prompt_tokens: int = 0
    completion_tokens: int = 0
    calls: int = 0
    retries: int = 0
    overflow_recoveries: int = 0

    def add(self, prompt_tokens: int, completion_tokens: int) -> None:
        self.prompt_tokens += max(0, prompt_tokens)
        self.completion_tokens += max(0, completion_tokens)
        self.calls += 1

    def to_dict(self) -> dict[str, int]:
        return {
            "prompt_tokens": self.prompt_tokens,
            "completion_tokens": self.completion_tokens,
            "total_tokens": self.prompt_tokens + self.completion_tokens,
            "calls": self.calls,
            "retries": self.retries,
            "overflow_recoveries": self.overflow_recoveries,
        }


@dataclass
class LLMResponse:
    """Normalized LLM text completion response."""

    content: str
    model: str
    prompt_tokens: int = 0
    completion_tokens: int = 0
    finish_reason: str = "stop"
    raw: dict[str, Any] = field(default_factory=dict)


def _is_context_length_error(exc: Exception) -> bool:
    """Detect TRUE model context-window overflows (NOT TPM rate-limit errors)."""
    msg = str(exc).lower()
    # Groq reports per-minute TPM limits with 'tokens per minute' or 'rate_limit_exceeded' —
    # those require waiting/backoff, NOT blind context shrinking!
    if "tokens per minute" in msg or "(tpm)" in msg or "rate_limit" in msg:
        return False
    indicators = [
        "context length",
        "context_length_exceeded",
        "maximum context",
        "too many tokens",
        "prompt is too long",
        "reduce the length",
    ]
    return any(ind in msg for ind in indicators)


def _is_rate_limit_error(exc: Exception) -> bool:
    status_code = getattr(exc, "status_code", None)
    if status_code == 429:
        return True
    msg = str(exc).lower()
    return (
        "rate limit" in msg
        or "rate_limit" in msg
        or "tokens per minute" in msg
        or "request too large" in msg
        or "(tpm)" in msg
        or "429" in msg
    )


def _extract_retry_after_seconds(exc: Exception) -> float | None:
    """Parse Groq's 'Please try again in 4.32s' hint or HTTP Retry-After header."""
    resp = getattr(exc, "response", None)
    if resp is not None:
        headers = getattr(resp, "headers", None) or {}
        ra = headers.get("retry-after") or headers.get("Retry-After")
        if ra:
            try:
                return max(0.5, min(60.0, float(ra)))
            except ValueError:
                pass
    msg = str(exc)
    # Match e.g. 'try again in 1m12.5s' or 'try again in 6.42s' or 'try again in 800ms'
    m_min = re.search(r"try again in\s+(\d+)m([\d.]+)s", msg, re.IGNORECASE)
    if m_min:
        return min(60.0, int(m_min.group(1)) * 60.0 + float(m_min.group(2)))
    m_sec = re.search(r"try again in\s+([\d.]+)s", msg, re.IGNORECASE)
    if m_sec:
        return max(0.5, min(60.0, float(m_sec.group(1))))
    m_ms = re.search(r"try again in\s+([\d.]+)ms", msg, re.IGNORECASE)
    if m_ms:
        return max(0.5, min(60.0, float(m_ms.group(1)) / 1000.0))
    return None


def _is_retryable_error(exc: Exception) -> bool:
    if _is_rate_limit_error(exc):
        return True
    status_code = getattr(exc, "status_code", None)
    if status_code in {408, 429, 500, 502, 503, 504}:
        return True
    name = exc.__class__.__name__.lower()
    if any(k in name for k in ("timeout", "connection", "ratelimit", "internalserver", "apierror")):
        return True
    msg = str(exc).lower()
    return any(k in msg for k in ("timeout", "temporarily unavailable", "connection reset", "overloaded", "bad gateway"))


class GroqLLMService:
    """Production wrapper over the Groq Python SDK with context safety and structured output."""

    def __init__(
        self,
        api_key: str | None = None,
        model_id: str | None = None,
        temperature: float | None = None,
        timeout_seconds: float | None = None,
        max_retries: int | None = None,
        usage_tracker: TokenUsageTracker | None = None,
    ) -> None:
        settings = get_settings()
        self.api_key = api_key if api_key is not None else settings.groq_api_key
        self.model_config: ModelConfig = model_registry.get(model_id)
        self.temperature = temperature if temperature is not None else self.model_config.preferred_temperature
        self.timeout_seconds = timeout_seconds or settings.groq_timeout_seconds
        self.max_retries = max_retries if max_retries is not None else settings.groq_max_retries
        self.usage_tracker = usage_tracker or TokenUsageTracker()
        self.budget_manager = TokenBudgetManager(
            model_id=self.model_config.id,
            max_context_tokens=self.model_config.max_context_tokens,
            max_output_tokens=self.model_config.max_output_tokens,
        )
        self._client: Any = None

    def _get_client(self) -> Any:
        if not self.api_key or not self.api_key.strip():
            raise LLMConfigurationError(
                "GROQ_API_KEY is not configured. Add a valid Groq API key to your backend environment."
            )
        if self._client is None:
            from groq import AsyncGroq

            self._client = AsyncGroq(
                api_key=self.api_key,
                timeout=self.timeout_seconds,
                max_retries=0,  # Managed explicitly below with bounded backoff & overflow recovery
            )
        return self._client

    def for_model(self, model_id: str | None) -> "GroqLLMService":
        """Create a lightweight sibling service bound to another model sharing the usage tracker."""
        if not model_id or model_id == self.model_config.id:
            return self
        return GroqLLMService(
            api_key=self.api_key,
            model_id=model_id,
            timeout_seconds=self.timeout_seconds,
            max_retries=self.max_retries,
            usage_tracker=self.usage_tracker,
        )

    async def generate_text(
        self,
        system_prompt: str,
        user_prompt: str,
        max_output_tokens: int | None = None,
        temperature: float | None = None,
        json_mode: bool = False,
    ) -> LLMResponse:
        """Execute a Groq chat completion with dynamic budget checks, backoff, and overflow recovery."""
        client = self._get_client()
        output_tokens = min(
            max_output_tokens or self.model_config.default_call_output_tokens,
            self.model_config.max_output_tokens,
        )
        # Reasoning models (e.g. openai/gpt-oss-120b) consume completion tokens for
        # hidden chain-of-thought before emitting message.content. Reserve extra headroom
        # so short calls (summaries, transitions) never return an empty body.
        if self.model_config.is_reasoning:
            output_tokens = min(
                self.model_config.max_output_tokens,
                max(output_tokens + 768, 1024),
            )
        effective_temp = self.temperature if temperature is None else temperature

        working_user_prompt = user_prompt
        overflow_attempts = 0
        max_overflow_recoveries = 3
        empty_length_retries = 0

        # Pre-flight token budget check before ever hitting the API
        budget = self.budget_manager.calculate_budget(
            system_prompt=system_prompt,
            user_prompt=working_user_prompt,
            reserved_output_tokens=output_tokens,
        )
        if not budget.fits:
            logger.warning(
                "Pre-flight context trim on model=%s: estimated=%d > available=%d",
                self.model_config.id,
                budget.estimated_input_tokens,
                budget.available_input_tokens,
            )
            working_user_prompt = self.budget_manager.truncate_to_token_budget(
                working_user_prompt, max_tokens=budget.available_input_tokens
            )
            self.usage_tracker.overflow_recoveries += 1

        attempt = 0
        while True:
            try:
                kwargs: dict[str, Any] = {
                    "model": self.model_config.id,
                    "messages": [
                        {"role": "system", "content": system_prompt},
                        {"role": "user", "content": working_user_prompt},
                    ],
                    "temperature": effective_temp,
                    "max_tokens": output_tokens,
                }
                if self.model_config.is_reasoning:
                    kwargs["reasoning_effort"] = "low"
                if json_mode:
                    kwargs["response_format"] = {"type": "json_object"}

                completion = await client.chat.completions.create(**kwargs)
                choices = getattr(completion, "choices", None) or []
                if not choices:
                    raise LLMServiceError("Groq returned an empty choices list.")

                message = choices[0].message
                finish_reason = getattr(choices[0], "finish_reason", "stop") or "stop"
                content = (getattr(message, "content", None) or "").strip()

                usage = getattr(completion, "usage", None)
                p_tokens = int(getattr(usage, "prompt_tokens", 0) or 0)
                c_tokens = int(getattr(usage, "completion_tokens", 0) or 0)

                if not content:
                    if finish_reason == "length" and empty_length_retries < 2 and output_tokens < self.model_config.max_output_tokens:
                        empty_length_retries += 1
                        self.usage_tracker.retries += 1
                        new_tokens = min(self.model_config.max_output_tokens, max(output_tokens * 2, output_tokens + 1024))
                        logger.warning(
                            "Groq returned empty content with finish_reason=length on %s; "
                            "expanding max_tokens from %d to %d (retry %d/2).",
                            self.model_config.id,
                            output_tokens,
                            new_tokens,
                            empty_length_retries,
                        )
                        output_tokens = new_tokens
                        continue
                    raise LLMServiceError(
                        f"Groq returned an empty response body (model={self.model_config.id}, finish_reason={finish_reason})."
                    )

                self.usage_tracker.add(p_tokens, c_tokens)

                return LLMResponse(
                    content=content,
                    model=getattr(completion, "model", self.model_config.id),
                    prompt_tokens=p_tokens,
                    completion_tokens=c_tokens,
                    finish_reason=finish_reason,
                )

            except LLMConfigurationError:
                raise
            except Exception as exc:
                if _is_context_length_error(exc) and overflow_attempts < max_overflow_recoveries:
                    overflow_attempts += 1
                    self.usage_tracker.overflow_recoveries += 1
                    current_tokens = self.budget_manager.estimate_tokens(working_user_prompt)
                    shrunk_budget = max(256, int(current_tokens * 0.6))
                    logger.warning(
                        "Context overflow detected (attempt %d/%d). Shrinking prompt from ~%d to %d tokens.",
                        overflow_attempts,
                        max_overflow_recoveries,
                        current_tokens,
                        shrunk_budget,
                    )
                    working_user_prompt = self.budget_manager.truncate_to_token_budget(
                        working_user_prompt, max_tokens=shrunk_budget
                    )
                    continue

                if _is_context_length_error(exc):
                    raise ContextOverflowError(
                        "Request exceeded Groq model context limit even after automatic context reduction."
                    ) from exc

                if attempt < self.max_retries and (_is_retryable_error(exc) or isinstance(exc, LLMServiceError)):
                    attempt += 1
                    self.usage_tracker.retries += 1
                    retry_after = _extract_retry_after_seconds(exc) if _is_rate_limit_error(exc) else None
                    if retry_after is not None:
                        delay = min(45.0, retry_after + random.uniform(0.3, 1.0))
                    else:
                        base_delay = 2.5 if _is_rate_limit_error(exc) else 1.0
                        delay = min(30.0, base_delay * (2 ** (attempt - 1))) + random.uniform(0.1, 0.7)

                    # If Groq says a single request exceeded the entire per-minute TPM cap, shrink gently too
                    msg_l = str(exc).lower()
                    if "request too large" in msg_l and ("tokens per minute" in msg_l or "(tpm)" in msg_l):
                        current_tokens = self.budget_manager.estimate_tokens(working_user_prompt)
                        if current_tokens > 600:
                            shrunk = max(500, int(current_tokens * 0.65))
                            working_user_prompt = self.budget_manager.truncate_to_token_budget(
                                working_user_prompt, max_tokens=shrunk
                            )
                            self.usage_tracker.overflow_recoveries += 1
                        output_tokens = min(output_tokens, 2048)

                    logger.warning(
                        "Transient Groq error (attempt %d/%d), retrying in %.2fs: %s",
                        attempt,
                        self.max_retries,
                        delay,
                        exc,
                    )
                    await asyncio.sleep(delay)
                    continue

                logger.error("Groq request failed permanently: %s", exc)
                if isinstance(exc, LLMServiceError):
                    raise
                raise LLMServiceError(f"Groq API request failed: {exc}") from exc

    async def generate_structured(
        self,
        system_prompt: str,
        user_prompt: str,
        response_model: type[T],
        max_output_tokens: int | None = None,
        temperature: float | None = None,
        repair_attempts: int = 2,
    ) -> T:
        """Request JSON matching a Pydantic schema, with automatic validation and repair retry."""
        schema_json = json.dumps(response_model.model_json_schema(), indent=2)
        enriched_system = (
            f"{system_prompt}\n\n"
            "STRICT OUTPUT REQUIREMENT: Respond with ONLY a valid JSON object matching this exact schema. "
            "Do not wrap in markdown fences or include commentary outside the JSON.\n"
            f"JSON Schema:\n{schema_json}"
        )

        last_error: Exception | None = None
        prompt_to_send = user_prompt

        for attempt in range(repair_attempts + 1):
            use_json_mode = attempt == 0
            try:
                response = await self.generate_text(
                    system_prompt=enriched_system,
                    user_prompt=prompt_to_send,
                    max_output_tokens=max_output_tokens,
                    temperature=temperature if temperature is not None else min(0.4, self.temperature),
                    json_mode=use_json_mode,
                )
            except LLMServiceError as exc:
                # Some providers reject json_object mode if prompt word 'json' is absent or model doesn't support it
                if use_json_mode and "json" in str(exc).lower():
                    response = await self.generate_text(
                        system_prompt=enriched_system,
                        user_prompt=prompt_to_send,
                        max_output_tokens=max_output_tokens,
                        temperature=temperature if temperature is not None else min(0.4, self.temperature),
                        json_mode=False,
                    )
                else:
                    raise

            raw_json = strip_json_fences(response.content)
            try:
                parsed = json.loads(raw_json)
                return response_model.model_validate(parsed)
            except (json.JSONDecodeError, ValidationError) as exc:
                last_error = exc
                logger.warning(
                    "Structured output validation failed for %s (attempt %d/%d): %s",
                    response_model.__name__,
                    attempt + 1,
                    repair_attempts + 1,
                    exc,
                )
                prompt_to_send = (
                    f"{user_prompt}\n\n"
                    f"PREVIOUS INVALID OUTPUT ERROR:\n{str(exc)[:1000]}\n"
                    "Fix every schema error and return ONLY a valid JSON object."
                )

        raise LLMServiceError(
            f"Model failed to produce valid {response_model.__name__} JSON after retries: {last_error}"
        )
