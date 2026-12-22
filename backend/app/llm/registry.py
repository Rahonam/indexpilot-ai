"""In-memory AI provider config registry (session override → env default → offline)."""

from __future__ import annotations

import os

from app.llm.anthropic import AnthropicProvider
from app.llm.base import (
    PROVIDER_PRESETS,
    LLMConfig,
    LLMConfigError,
    LLMConfigPublic,
    LLMProvider,
    LLMTestResult,
    ProviderType,
    validate_base_url,
)
from app.llm.gemini import GeminiProvider
from app.llm.openai_compatible import OpenAICompatibleProvider


def normalize_config(
    provider: ProviderType,
    base_url: str | None = None,
    model: str | None = None,
    api_key: str | None = None,
) -> LLMConfig:
    """Apply preset defaults and enforce SSRF validation for non-offline endpoints."""
    preset = PROVIDER_PRESETS[provider]
    eff_model = (model or "").strip() or str(preset["default_model"])
    eff_key = (api_key or "").strip() or None

    if provider == "offline":
        return LLMConfig(provider="offline", base_url="", model="deterministic", api_key=None)

    raw_url = (base_url or "").strip() or str(preset["default_base_url"])
    safe_url = validate_base_url(raw_url)
    return LLMConfig(
        provider=provider,
        base_url=safe_url,
        model=eff_model,
        api_key=eff_key,
    )


def load_env_config() -> LLMConfig | None:
    """Read default AI provider config from env vars (backwards-compatible with GEMINI_API_KEY)."""
    env_provider = os.getenv("AI_PROVIDER", "").strip().lower()
    if env_provider in PROVIDER_PRESETS:
        provider = env_provider  # type: ignore[assignment]
        return normalize_config(
            provider=provider,
            base_url=os.getenv("AI_BASE_URL"),
            model=os.getenv("AI_MODEL"),
            api_key=os.getenv("AI_API_KEY") or (
                os.getenv("GEMINI_API_KEY") if provider == "gemini" else None
            ),
        )

    gemini_key = os.getenv("GEMINI_API_KEY", "").strip()
    if gemini_key:
        return normalize_config(
            provider="gemini",
            model=os.getenv("GEMINI_MODEL") or "gemini-2.5-flash",
            api_key=gemini_key,
        )
    return None


def build_provider(config: LLMConfig) -> LLMProvider | None:
    if config.provider == "offline":
        return None
    if config.provider in {"ollama", "openai_compatible"}:
        return OpenAICompatibleProvider(config)
    if config.provider == "gemini":
        return GeminiProvider(config)
    if config.provider == "anthropic":
        return AnthropicProvider(config)
    raise LLMConfigError(f"Unsupported provider: {config.provider}")


class LLMConfigRegistry:
    """Thread-safe-enough in-memory registry for local/single-worker deployments.

    User-supplied API keys never touch disk, localStorage, logs, or memo exports.
    """

    def __init__(self) -> None:
        self._default_override: LLMConfig | None = None
        self._session_overrides: dict[str, LLMConfig] = {}

    def resolve(self, thread_id: str | None = None) -> tuple[LLMConfig, str]:
        if thread_id and thread_id in self._session_overrides:
            return self._session_overrides[thread_id], "session"
        if self._default_override is not None:
            return self._default_override, "session"
        env_cfg = load_env_config()
        if env_cfg is not None:
            return env_cfg, ("offline" if env_cfg.provider == "offline" else "env")
        return LLMConfig(provider="offline", base_url="", model="deterministic"), "offline"

    def get_public(self, thread_id: str | None = None) -> LLMConfigPublic:
        cfg, source = self.resolve(thread_id)
        return LLMConfigPublic(
            provider=cfg.provider,
            base_url=cfg.base_url,
            model=cfg.model,
            has_api_key=bool(cfg.api_key),
            source=source,  # type: ignore[arg-type]
            display_label=cfg.display_label(),
        )

    def set_config(
        self,
        config: LLMConfig,
        *,
        thread_id: str | None = None,
    ) -> LLMConfigPublic:
        if thread_id:
            self._session_overrides[thread_id] = config
        else:
            self._default_override = config
        return self.get_public(thread_id)

    def clear(self, thread_id: str | None = None) -> LLMConfigPublic:
        if thread_id:
            self._session_overrides.pop(thread_id, None)
        else:
            self._default_override = None
        return self.get_public(thread_id)

    async def test_config(self, config: LLMConfig) -> LLMTestResult:
        if config.provider == "offline":
            return LLMTestResult(
                ok=True,
                provider="offline",
                model="deterministic",
                latency_ms=0.0,
                models=["deterministic"],
                message="No AI mode is ready (deterministic rules, no external connection needed).",
            )
        provider = build_provider(config)
        assert provider is not None
        return await provider.test_connection()


llm_registry = LLMConfigRegistry()
