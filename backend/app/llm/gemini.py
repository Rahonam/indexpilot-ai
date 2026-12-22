"""Google Gemini REST API adapter."""

from __future__ import annotations

import time
from typing import Any

import httpx

from app.llm.base import LLMConfig, LLMProvider, LLMTestResult, extract_json_object


class GeminiProvider(LLMProvider):
    def __init__(self, config: LLMConfig) -> None:
        super().__init__(config)

    def _ensure_key(self) -> str:
        if not self.config.api_key:
            raise ValueError("Gemini requires an API key.")
        return self.config.api_key

    async def complete_text(self, system_prompt: str, user_prompt: str) -> str:
        api_key = self._ensure_key()
        url = f"{self.config.base_url.rstrip('/')}/models/{self.config.model}:generateContent"
        payload = {
            "system_instruction": {"parts": [{"text": system_prompt}]},
            "contents": [{"role": "user", "parts": [{"text": user_prompt}]}],
            "generationConfig": {"temperature": 0.2},
        }
        async with httpx.AsyncClient(timeout=self.config.timeout_s) as client:
            resp = await client.post(url, params={"key": api_key}, json=payload)
            resp.raise_for_status()
            data = resp.json()
        return str(data["candidates"][0]["content"]["parts"][0]["text"]).strip()

    async def complete_json(self, system_prompt: str, user_prompt: str) -> dict[str, Any]:
        api_key = self._ensure_key()
        url = f"{self.config.base_url.rstrip('/')}/models/{self.config.model}:generateContent"
        payload = {
            "system_instruction": {"parts": [{"text": system_prompt}]},
            "contents": [{"role": "user", "parts": [{"text": user_prompt}]}],
            "generationConfig": {
                "temperature": 0.0,
                "responseMimeType": "application/json",
            },
        }
        async with httpx.AsyncClient(timeout=self.config.timeout_s) as client:
            resp = await client.post(url, params={"key": api_key}, json=payload)
            resp.raise_for_status()
            data = resp.json()
        raw_text = str(data["candidates"][0]["content"]["parts"][0]["text"])
        return extract_json_object(raw_text)

    async def test_connection(self) -> LLMTestResult:
        if not self.config.api_key:
            return LLMTestResult(
                ok=False,
                provider=self.config.provider,
                model=self.config.model,
                message="API key is required for Google Gemini.",
            )
        start = time.perf_counter()
        url = f"{self.config.base_url.rstrip('/')}/models"
        try:
            async with httpx.AsyncClient(timeout=min(self.config.timeout_s, 8.0)) as client:
                resp = await client.get(url, params={"key": self.config.api_key})
                resp.raise_for_status()
                data = resp.json()
            latency_ms = round((time.perf_counter() - start) * 1000.0, 1)
            models = [
                m["name"].removeprefix("models/")
                for m in data.get("models", [])
                if "generateContent" in m.get("supportedGenerationMethods", [])
                and isinstance(m.get("name"), str)
            ]
            return LLMTestResult(
                ok=True,
                provider=self.config.provider,
                model=self.config.model,
                latency_ms=latency_ms,
                models=sorted(set(models))[:25],
                message=f"Connected to Gemini ({latency_ms} ms)",
            )
        except httpx.HTTPStatusError as exc:
            return LLMTestResult(
                ok=False,
                provider=self.config.provider,
                model=self.config.model,
                message=f"Gemini returned HTTP {exc.response.status_code}. Check your API key.",
            )
        except httpx.HTTPError as exc:
            return LLMTestResult(
                ok=False,
                provider=self.config.provider,
                model=self.config.model,
                message=f"Could not reach Gemini API: {exc}",
            )
