"""Anthropic Claude Messages API adapter."""

from __future__ import annotations

import time
from typing import Any

import httpx

from app.llm.base import LLMConfig, LLMProvider, LLMTestResult, extract_json_object

ANTHROPIC_VERSION = "2023-06-01"


class AnthropicProvider(LLMProvider):
    def __init__(self, config: LLMConfig) -> None:
        super().__init__(config)

    def _headers(self) -> dict[str, str]:
        if not self.config.api_key:
            raise ValueError("Anthropic requires an API key.")
        return {
            "Content-Type": "application/json",
            "x-api-key": self.config.api_key,
            "anthropic-version": ANTHROPIC_VERSION,
        }

    async def complete_text(self, system_prompt: str, user_prompt: str) -> str:
        url = f"{self.config.base_url.rstrip('/')}/messages"
        payload = {
            "model": self.config.model,
            "max_tokens": 768,
            "temperature": 0.2,
            "system": system_prompt,
            "messages": [{"role": "user", "content": user_prompt}],
        }
        async with httpx.AsyncClient(timeout=self.config.timeout_s) as client:
            resp = await client.post(url, headers=self._headers(), json=payload)
            resp.raise_for_status()
            data = resp.json()
        blocks = data.get("content", [])
        text_parts = [str(b.get("text", "")) for b in blocks if b.get("type") == "text"]
        return "\n".join(text_parts).strip()

    async def complete_json(self, system_prompt: str, user_prompt: str) -> dict[str, Any]:
        raw = await self.complete_text(
            f"{system_prompt}\nRespond strictly with one valid JSON object.",
            user_prompt,
        )
        return extract_json_object(raw)

    async def test_connection(self) -> LLMTestResult:
        if not self.config.api_key:
            return LLMTestResult(
                ok=False,
                provider=self.config.provider,
                model=self.config.model,
                message="API key is required for Anthropic Claude.",
            )
        start = time.perf_counter()
        url = f"{self.config.base_url.rstrip('/')}/models"
        try:
            async with httpx.AsyncClient(timeout=min(self.config.timeout_s, 8.0)) as client:
                resp = await client.get(url, headers=self._headers())
                resp.raise_for_status()
                data = resp.json()
            latency_ms = round((time.perf_counter() - start) * 1000.0, 1)
            models = [
                str(m.get("id"))
                for m in data.get("data", [])
                if isinstance(m.get("id"), str) and m.get("id")
            ]
            return LLMTestResult(
                ok=True,
                provider=self.config.provider,
                model=self.config.model,
                latency_ms=latency_ms,
                models=models[:25],
                message=f"Connected to Anthropic ({latency_ms} ms)",
            )
        except httpx.HTTPStatusError as exc:
            return LLMTestResult(
                ok=False,
                provider=self.config.provider,
                model=self.config.model,
                message=f"Anthropic returned HTTP {exc.response.status_code}. Check your API key.",
            )
        except httpx.HTTPError as exc:
            return LLMTestResult(
                ok=False,
                provider=self.config.provider,
                model=self.config.model,
                message=f"Could not reach Anthropic API: {exc}",
            )
