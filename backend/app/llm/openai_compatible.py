"""OpenAI-compatible REST adapter (OpenAI, Ollama /v1, vLLM, LM Studio, Groq, OpenRouter)."""

from __future__ import annotations

import time
from typing import Any

import httpx

from app.llm.base import LLMConfig, LLMProvider, LLMTestResult, extract_json_object


class OpenAICompatibleProvider(LLMProvider):
    def __init__(self, config: LLMConfig) -> None:
        super().__init__(config)

    def _headers(self) -> dict[str, str]:
        headers = {"Content-Type": "application/json"}
        if self.config.api_key:
            headers["Authorization"] = f"Bearer {self.config.api_key}"
        return headers

    async def complete_text(self, system_prompt: str, user_prompt: str) -> str:
        url = f"{self.config.base_url.rstrip('/')}/chat/completions"
        payload = {
            "model": self.config.model,
            "temperature": 0.2,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
        }
        async with httpx.AsyncClient(timeout=self.config.timeout_s) as client:
            resp = await client.post(url, headers=self._headers(), json=payload)
            resp.raise_for_status()
            data = resp.json()
        return str(data["choices"][0]["message"]["content"]).strip()

    async def complete_json(self, system_prompt: str, user_prompt: str) -> dict[str, Any]:
        url = f"{self.config.base_url.rstrip('/')}/chat/completions"
        payload: dict[str, Any] = {
            "model": self.config.model,
            "temperature": 0.0,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
            "response_format": {"type": "json_object"},
        }
        async with httpx.AsyncClient(timeout=self.config.timeout_s) as client:
            resp = await client.post(url, headers=self._headers(), json=payload)
            # Some local servers reject response_format; retry once cleanly without it
            if resp.status_code in {400, 422}:
                payload.pop("response_format", None)
                resp = await client.post(url, headers=self._headers(), json=payload)
            resp.raise_for_status()
            data = resp.json()
        raw_text = str(data["choices"][0]["message"]["content"])
        return extract_json_object(raw_text)

    async def _discover_models(self, client: httpx.AsyncClient) -> list[str]:
        base = self.config.base_url.rstrip("/")
        models: list[str] = []

        try:
            resp = await client.get(f"{base}/models", headers=self._headers())
            if resp.status_code == 200:
                data = resp.json()
                for item in data.get("data", []):
                    mid = item.get("id")
                    if isinstance(mid, str) and mid:
                        models.append(mid)
                if models:
                    return sorted(set(models))
        except (httpx.HTTPError, ValueError):
            pass

        # Fallback to native Ollama /api/tags when pointing at Ollama's /v1 URL
        if self.config.provider == "ollama":
            root = base.removesuffix("/v1")
            resp = await client.get(f"{root}/api/tags")
            resp.raise_for_status()
            data = resp.json()
            for item in data.get("models", []):
                name = item.get("name")
                if isinstance(name, str) and name:
                    models.append(name)
        return sorted(set(models))

    async def test_connection(self) -> LLMTestResult:
        start = time.perf_counter()
        try:
            async with httpx.AsyncClient(timeout=min(self.config.timeout_s, 8.0)) as client:
                models = await self._discover_models(client)
            latency_ms = round((time.perf_counter() - start) * 1000.0, 1)
            if not models and self.config.provider == "ollama":
                return LLMTestResult(
                    ok=True,
                    provider=self.config.provider,
                    model=self.config.model,
                    latency_ms=latency_ms,
                    models=[],
                    message="Connected to Ollama, but no local models were found. Pull one with `ollama pull llama3.2`.",
                )
            return LLMTestResult(
                ok=True,
                provider=self.config.provider,
                model=self.config.model,
                latency_ms=latency_ms,
                models=models[:30],
                message=(
                    f"Connected ({latency_ms} ms)"
                    + (f" · {len(models)} models available" if models else "")
                ),
            )
        except httpx.HTTPStatusError as exc:
            return LLMTestResult(
                ok=False,
                provider=self.config.provider,
                model=self.config.model,
                message=f"Endpoint returned HTTP {exc.response.status_code}. Check API key and base URL.",
            )
        except httpx.HTTPError as exc:
            return LLMTestResult(
                ok=False,
                provider=self.config.provider,
                model=self.config.model,
                message=f"Could not reach endpoint: {exc}",
            )
