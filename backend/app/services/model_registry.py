"""Configurable Groq model registry with environment-based overrides."""

from __future__ import annotations

from dataclasses import dataclass

from app.core.config import get_settings


@dataclass(frozen=True)
class ModelConfig:
    """Technical capabilities and defaults for a Groq-hosted LLM."""

    id: str
    display_name: str
    max_context_tokens: int
    max_output_tokens: int
    preferred_temperature: float = 0.6
    enabled: bool = True
    description: str = ""
    # Recommended conservative ceiling per single agent call (keeps latency & cost predictable)
    default_call_output_tokens: int = 2048
    # Reasoning models (e.g. openai/gpt-oss-*) spend completion tokens on internal thinking
    is_reasoning: bool = False


# Specs aligned with Groq production model documentation (https://console.groq.com/docs/models).
# Never hardcode context windows inside agents; always query ModelRegistry.
_DEFAULT_MODELS: dict[str, ModelConfig] = {
    "llama-3.3-70b-versatile": ModelConfig(
        id="llama-3.3-70b-versatile",
        display_name="Llama 3.3 70B Versatile",
        max_context_tokens=131_072,
        max_output_tokens=32_768,
        preferred_temperature=0.6,
        enabled=True,
        description="High-quality long-form writing, nuanced tone, and strong structured reasoning.",
        default_call_output_tokens=2048,
        is_reasoning=False,
    ),
    "llama-3.1-8b-instant": ModelConfig(
        id="llama-3.1-8b-instant",
        display_name="Llama 3.1 8B Instant",
        max_context_tokens=131_072,
        max_output_tokens=8_192,  # Conservative cap for fast generation & TPM safety
        preferred_temperature=0.5,
        enabled=True,
        description="Ultra-fast model ideal for summarization, quick outlines, and rapid drafts.",
        default_call_output_tokens=1536,
        is_reasoning=False,
    ),
    "openai/gpt-oss-120b": ModelConfig(
        id="openai/gpt-oss-120b",
        display_name="GPT-OSS 120B",
        max_context_tokens=131_072,
        max_output_tokens=32_768,
        preferred_temperature=0.6,
        enabled=True,
        description="Flagship reasoning model for complex technical and analytical articles.",
        default_call_output_tokens=2048,
        is_reasoning=True,
    ),
    "openai/gpt-oss-20b": ModelConfig(
        id="openai/gpt-oss-20b",
        display_name="GPT-OSS 20B",
        max_context_tokens=131_072,
        max_output_tokens=16_384,
        preferred_temperature=0.55,
        enabled=True,
        description="Balanced speed and writing quality for everyday blog production.",
        default_call_output_tokens=1536,
        is_reasoning=True,
    ),
}

# Safe fallback for custom/newly released Groq models specified via GROQ_MODEL
_CONSERVATIVE_FALLBACK = ModelConfig(
    id="custom",
    display_name="Custom Groq Model",
    max_context_tokens=8_192,
    max_output_tokens=2_048,
    preferred_temperature=0.6,
    enabled=True,
    description="Custom model configured via environment variable using conservative limits.",
    default_call_output_tokens=1536,
)


class ModelRegistry:
    """Lookup and validation layer for configured Groq models."""

    def __init__(self, models: dict[str, ModelConfig] | None = None) -> None:
        self._models: dict[str, ModelConfig] = dict(models or _DEFAULT_MODELS)

    def get(self, model_id: str | None = None) -> ModelConfig:
        """Resolve a model config, applying environment variable overrides for the default model."""
        settings = get_settings()
        target_id = (model_id or settings.groq_model or "llama-3.3-70b-versatile").strip()
        base = self._models.get(target_id)
        if base is None:
            base = ModelConfig(
                id=target_id,
                display_name=target_id,
                max_context_tokens=_CONSERVATIVE_FALLBACK.max_context_tokens,
                max_output_tokens=_CONSERVATIVE_FALLBACK.max_output_tokens,
                preferred_temperature=settings.groq_temperature,
                enabled=True,
                description=_CONSERVATIVE_FALLBACK.description,
                default_call_output_tokens=_CONSERVATIVE_FALLBACK.default_call_output_tokens,
            )

        # Apply explicit env overrides when targeting the configured default model
        ctx_limit = base.max_context_tokens
        out_limit = base.max_output_tokens
        temp = base.preferred_temperature

        if target_id == settings.groq_model:
            if settings.groq_max_context_tokens > 0:
                ctx_limit = settings.groq_max_context_tokens
            if settings.groq_max_output_tokens > 0:
                out_limit = min(settings.groq_max_output_tokens, ctx_limit // 2)
            temp = settings.groq_temperature

        is_reasoning = base.is_reasoning or "gpt-oss" in target_id.lower() or "r1" in target_id.lower()
        return ModelConfig(
            id=base.id,
            display_name=base.display_name,
            max_context_tokens=ctx_limit,
            max_output_tokens=out_limit,
            preferred_temperature=temp,
            enabled=base.enabled,
            description=base.description,
            default_call_output_tokens=min(base.default_call_output_tokens, out_limit),
            is_reasoning=is_reasoning,
        )

    def list_enabled(self) -> list[ModelConfig]:
        """List enabled models, always including the env-configured default."""
        settings = get_settings()
        items = [m for m in self._models.values() if m.enabled]
        if all(m.id != settings.groq_model for m in items):
            items.insert(0, self.get(settings.groq_model))
        return items

    def is_valid_and_enabled(self, model_id: str) -> bool:
        """Check whether a user-selected model ID is permitted."""
        settings = get_settings()
        if model_id == settings.groq_model:
            return True
        cfg = self._models.get(model_id)
        return bool(cfg and cfg.enabled)


model_registry = ModelRegistry()
