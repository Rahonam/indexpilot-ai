"""Core LLM provider interfaces, presets, and SSRF protection."""

from __future__ import annotations

import ipaddress
import json
import os
import re
from abc import ABC, abstractmethod
from typing import Any, Literal
from urllib.parse import urlparse

from pydantic import BaseModel, Field

ProviderType = Literal["offline", "ollama", "openai_compatible", "gemini", "anthropic"]


PROVIDER_PRESETS: dict[ProviderType, dict[str, Any]] = {
    "offline": {
        "id": "offline",
        "label": "No AI",
        "description": "Deterministic local rule router and template summaries — zero API calls.",
        "default_base_url": "",
        "default_model": "deterministic",
        "requires_api_key": False,
        "supports_custom_url": False,
        "is_local": True,
    },
    "ollama": {
        "id": "ollama",
        "label": "Ollama (Local / Self-Hosted)",
        "description": "Keep portfolio data on your own machine or VPC via Ollama.",
        "default_base_url": "http://localhost:11434/v1",
        "default_model": "llama3.2",
        "requires_api_key": False,
        "supports_custom_url": True,
        "is_local": True,
    },
    "openai_compatible": {
        "id": "openai_compatible",
        "label": "OpenAI / Compatible API",
        "description": "Works with OpenAI, vLLM, LM Studio, Groq, Together, and OpenRouter.",
        "default_base_url": "https://api.openai.com/v1",
        "default_model": "gpt-4o-mini",
        "requires_api_key": True,
        "supports_custom_url": True,
        "is_local": False,
    },
    "gemini": {
        "id": "gemini",
        "label": "Google Gemini",
        "description": "Google Gemini REST API using your own API key.",
        "default_base_url": "https://generativelanguage.googleapis.com/v1beta",
        "default_model": "gemini-2.5-flash",
        "requires_api_key": True,
        "supports_custom_url": False,
        "is_local": False,
    },
    "anthropic": {
        "id": "anthropic",
        "label": "Anthropic Claude",
        "description": "Anthropic Messages API using your own API key.",
        "default_base_url": "https://api.anthropic.com/v1",
        "default_model": "claude-3-5-sonnet-latest",
        "requires_api_key": True,
        "supports_custom_url": False,
        "is_local": False,
    },
}


_BLOCKED_HOSTNAMES = {
    "metadata.google.internal",
    "metadata.azure.internal",
    "metadata",
}

_LOCALHOST_HOSTNAMES = {"localhost", "127.0.0.1", "::1"}

_ALWAYS_BLOCKED_NETS = [
    ipaddress.ip_network("169.254.0.0/16"),  # Cloud metadata / link-local IPv4
    ipaddress.ip_network("100.100.100.200/32"),  # Alibaba metadata
    ipaddress.ip_network("fe80::/10"),  # IPv6 link-local
]

_PRIVATE_LAN_NETS = [
    ipaddress.ip_network("10.0.0.0/8"),
    ipaddress.ip_network("172.16.0.0/12"),
    ipaddress.ip_network("192.168.0.0/16"),
    ipaddress.ip_network("fc00::/7"),
]


class LLMConfigError(ValueError):
    """Raised when an AI provider configuration fails validation or SSRF checks."""


def validate_base_url(url: str, *, allow_private: bool | None = None) -> str:
    """Validate an AI provider endpoint URL and block SSRF targets."""
    cleaned = url.strip().rstrip("/")
    if not cleaned:
        raise LLMConfigError("Endpoint URL cannot be empty.")

    parsed = urlparse(cleaned)
    if parsed.scheme not in {"http", "https"}:
        raise LLMConfigError("Endpoint URL must use http:// or https://.")
    if not parsed.hostname:
        raise LLMConfigError("Endpoint URL is missing a valid hostname.")
    if parsed.username or parsed.password:
        raise LLMConfigError("Endpoint URL must not contain embedded credentials.")

    host = parsed.hostname.lower()
    if host in _BLOCKED_HOSTNAMES:
        raise LLMConfigError(f"Blocked metadata endpoint host: '{host}'.")

    # Localhost is always allowed for local Ollama / LM Studio development
    if host in _LOCALHOST_HOSTNAMES:
        return cleaned

    allow_lan = (
        allow_private
        if allow_private is not None
        else os.getenv("AI_ALLOW_PRIVATE_URLS", "").lower() in {"1", "true", "yes"}
    )

    try:
        ip = ipaddress.ip_address(host)
    except ValueError:
        # Domain name — allowed (DNS resolution happens at HTTP client level)
        return cleaned

    for net in _ALWAYS_BLOCKED_NETS:
        if ip in net:
            raise LLMConfigError(f"Blocked link-local or metadata address: '{host}'.")

    if not allow_lan:
        for net in _PRIVATE_LAN_NETS:
            if ip in net:
                raise LLMConfigError(
                    f"Private network host '{host}' is disabled. "
                    "Set AI_ALLOW_PRIVATE_URLS=true to connect to internal VPC hosts."
                )

    return cleaned


def extract_json_object(raw_text: str) -> dict[str, Any]:
    """Parse JSON safely, stripping optional markdown code fences."""
    text = raw_text.strip()
    fence_match = re.search(r"```(?:json)?\s*([\s\S]*?)```", text, flags=re.IGNORECASE)
    if fence_match:
        text = fence_match.group(1).strip()
    parsed = json.loads(text)
    if not isinstance(parsed, dict):
        raise TypeError("Expected a JSON object from the model.")
    return parsed


class LLMConfig(BaseModel):
    provider: ProviderType = "offline"
    base_url: str = ""
    model: str = "deterministic"
    api_key: str | None = Field(default=None, repr=False)
    timeout_s: float = Field(default=15.0, ge=1.0, le=120.0)

    def display_label(self) -> str:
        preset = PROVIDER_PRESETS[self.provider]
        if self.provider == "offline":
            return "No AI"
        short = preset["label"].split(" (")[0]
        return f"{short} · {self.model}" if self.model else short


class LLMConfigPublic(BaseModel):
    """Masked config returned to clients — never exposes raw API keys."""

    provider: ProviderType
    base_url: str
    model: str
    has_api_key: bool
    source: Literal["session", "env", "offline"]
    display_label: str


class LLMTestResult(BaseModel):
    ok: bool
    provider: ProviderType
    model: str
    latency_ms: float | None = None
    models: list[str] = Field(default_factory=list)
    message: str


class LLMProvider(ABC):
    def __init__(self, config: LLMConfig) -> None:
        self.config = config

    @abstractmethod
    async def complete_text(self, system_prompt: str, user_prompt: str) -> str:
        """Generate a plain-text completion."""

    @abstractmethod
    async def complete_json(self, system_prompt: str, user_prompt: str) -> dict[str, Any]:
        """Generate and parse a JSON object completion."""

    @abstractmethod
    async def test_connection(self) -> LLMTestResult:
        """Verify reachability and optionally return available model IDs."""
