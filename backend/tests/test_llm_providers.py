"""Tests for Phase 4 BYOM provider layer, SSRF guardrails, key masking, and executive commentary."""

from __future__ import annotations

import json
from unittest.mock import AsyncMock, patch

import httpx
import pytest
from fastapi.testclient import TestClient

from app.agent import generate_executive_commentary, route_analyst_prompt
from app.llm.anthropic import AnthropicProvider
from app.llm.base import LLMConfig, LLMConfigError, extract_json_object, validate_base_url
from app.llm.gemini import GeminiProvider
from app.llm.openai_compatible import OpenAICompatibleProvider
from app.llm.registry import llm_registry
from app.main import app

client = TestClient(app)


@pytest.fixture(autouse=True)
def _clean_registry():
    llm_registry.clear()
    yield
    llm_registry.clear()


def _parse_sse(body: str) -> list[dict]:
    return [
        json.loads(block[len("data: ") :])
        for block in body.strip().split("\n\n")
        if block.startswith("data: ")
    ]


def test_ssrf_guardrails_allow_localhost_and_block_metadata_and_private_lan():
    assert validate_base_url("http://localhost:11434/v1/") == "http://localhost:11434/v1"
    assert validate_base_url("http://127.0.0.1:1234/v1") == "http://127.0.0.1:1234/v1"
    assert validate_base_url("https://api.openai.com/v1") == "https://api.openai.com/v1"

    with pytest.raises(LLMConfigError, match="http:// or https://"):
        validate_base_url("file:///etc/passwd")

    with pytest.raises(LLMConfigError, match="metadata"):
        validate_base_url("http://169.254.169.254/latest/meta-data/")

    with pytest.raises(LLMConfigError, match="metadata"):
        validate_base_url("http://metadata.google.internal/computeMetadata/v1")

    with pytest.raises(LLMConfigError, match="embedded credentials"):
        validate_base_url("https://user:secret@api.openai.com/v1")

    with pytest.raises(LLMConfigError, match="Private network"):
        validate_base_url("http://10.0.0.5:11434/v1", allow_private=False)

    assert (
        validate_base_url("http://10.0.0.5:11434/v1", allow_private=True)
        == "http://10.0.0.5:11434/v1"
    )


def test_extract_json_object_handles_markdown_fences():
    raw = '```json\n{"function": "auto_trim_to_cap", "args": {}, "explanation": "ok"}\n```'
    parsed = extract_json_object(raw)
    assert parsed["function"] == "auto_trim_to_cap"


def test_ai_config_endpoints_mask_api_key_and_reject_ssrf():
    presets_res = client.get("/api/ai/presets")
    assert presets_res.status_code == 200
    ids = {p["id"] for p in presets_res.json()}
    assert ids == {"offline", "ollama", "openai_compatible", "gemini", "anthropic"}

    bad_res = client.post(
        "/api/ai/config",
        json={"provider": "openai_compatible", "base_url": "http://169.254.169.254/v1"},
    )
    assert bad_res.status_code == 400

    save_res = client.post(
        "/api/ai/config",
        json={
            "provider": "openai_compatible",
            "base_url": "https://api.openai.com/v1",
            "model": "gpt-4o-mini",
            "api_key": "sk-super-secret-value",
        },
    )
    assert save_res.status_code == 200
    body = save_res.json()
    assert body["has_api_key"] is True
    assert "api_key" not in body
    assert "sk-super-secret-value" not in save_res.text

    # Keep existing key when updating model only
    upd_res = client.post(
        "/api/ai/config",
        json={
            "provider": "openai_compatible",
            "base_url": "https://api.openai.com/v1",
            "model": "gpt-4.1-mini",
            "keep_existing_key": True,
        },
    )
    assert upd_res.status_code == 200
    assert upd_res.json()["model"] == "gpt-4.1-mini"
    assert upd_res.json()["has_api_key"] is True

    del_res = client.delete("/api/ai/config")
    assert del_res.status_code == 200
    assert del_res.json()["provider"] == "offline"


@pytest.mark.anyio
async def test_ollama_and_openai_compatible_adapters_mocked():
    cfg = LLMConfig(
        provider="ollama",
        base_url="http://localhost:11434/v1",
        model="llama3.2",
    )
    provider = OpenAICompatibleProvider(cfg)

    mock_chat = httpx.Response(
        200,
        json={
            "choices": [
                {
                    "message": {
                        "content": json.dumps(
                            {
                                "function": "auto_trim_to_cap",
                                "args": {},
                                "explanation": "Trimming via Ollama",
                            }
                        )
                    }
                }
            ]
        },
        request=httpx.Request("POST", "http://localhost:11434/v1/chat/completions"),
    )
    mock_models = httpx.Response(
        200,
        json={"data": [{"id": "llama3.2"}, {"id": "qwen2.5:7b"}]},
        request=httpx.Request("GET", "http://localhost:11434/v1/models"),
    )

    with patch("httpx.AsyncClient.post", new=AsyncMock(return_value=mock_chat)):
        res = await provider.complete_json("sys", "usr")
        assert res["function"] == "auto_trim_to_cap"

    with patch("httpx.AsyncClient.get", new=AsyncMock(return_value=mock_models)):
        test_res = await provider.test_connection()
        assert test_res.ok is True
        assert "llama3.2" in test_res.models


@pytest.mark.anyio
async def test_gemini_and_anthropic_adapters_mocked():
    gemini = GeminiProvider(
        LLMConfig(
            provider="gemini",
            base_url="https://generativelanguage.googleapis.com/v1beta",
            model="gemini-2.5-flash",
            api_key="test-key",
        )
    )
    g_resp = httpx.Response(
        200,
        json={"candidates": [{"content": {"parts": [{"text": "- Bullet 1\n- Bullet 2"}]}}]},
        request=httpx.Request("POST", "https://generativelanguage.googleapis.com/v1beta/models"),
    )
    with patch("httpx.AsyncClient.post", new=AsyncMock(return_value=g_resp)):
        text = await gemini.complete_text("sys", "usr")
        assert "Bullet 1" in text

    anthropic = AnthropicProvider(
        LLMConfig(
            provider="anthropic",
            base_url="https://api.anthropic.com/v1",
            model="claude-3-5-sonnet-latest",
            api_key="test-ant-key",
        )
    )
    a_resp = httpx.Response(
        200,
        json={
            "content": [
                {
                    "type": "text",
                    "text": '{"function":"simulate_rebalance","args":{},"explanation":"via claude"}',
                }
            ]
        },
        request=httpx.Request("POST", "https://api.anthropic.com/v1/messages"),
    )
    with patch("httpx.AsyncClient.post", new=AsyncMock(return_value=a_resp)):
        parsed = await anthropic.complete_json("sys", "usr")
        assert parsed["function"] == "simulate_rebalance"


@pytest.mark.anyio
async def test_malformed_model_output_falls_back_gracefully():
    llm_registry.set_config(
        LLMConfig(
            provider="ollama",
            base_url="http://localhost:11434/v1",
            model="llama3.2",
        )
    )
    bad_resp = httpx.Response(
        200,
        json={"choices": [{"message": {"content": "not valid json"}}]},
        request=httpx.Request("POST", "http://localhost:11434/v1/chat/completions"),
    )
    with patch("httpx.AsyncClient.post", new=AsyncMock(return_value=bad_resp)):
        intent = await route_analyst_prompt(
            "Exclude IT sector and compare turnover", "apex-india-largecap-30"
        )
        assert intent.function == "simulate_rebalance"
        assert intent.source == "deterministic"

    with patch("httpx.AsyncClient.post", new=AsyncMock(side_effect=httpx.ConnectError("down"))):
        summary = await generate_executive_commentary({"overall_status": "breach", "hhi_score": 650})
        assert summary["is_ai_drafted"] is False
        assert "fallback" in summary["source_label"].lower()


def test_generate_commentary_action_embeds_in_committee_memo():
    thread_id = "test-commentary-001"
    client.post(
        "/api/agent/stream",
        json={
            "index_id": "apex-india-largecap-30",
            "thread_id": thread_id,
            "stream_delay_ms": 0,
        },
    )

    action_res = client.post(
        "/api/agent/action",
        json={
            "thread_id": thread_id,
            "index_id": "apex-india-largecap-30",
            "function": "generate_commentary",
            "args": {},
            "stream_delay_ms": 0,
        },
    )
    assert action_res.status_code == 200
    events = _parse_sse(action_res.text)
    assert events[-1]["type"] == "RUN_FINISHED"
    commentary = events[-1]["result"]["result"]
    assert "HHI" in commentary["text"]

    memo_md = client.get(f"/api/sessions/{thread_id}/memo?format=md")
    assert memo_md.status_code == 200
    assert "Executive Commentary" in memo_md.text

    memo_json = client.get(f"/api/sessions/{thread_id}/memo?format=json")
    assert memo_json.status_code == 200
    assert memo_json.json()["executive_commentary"] is not None
    assert "api_key" not in memo_json.text
