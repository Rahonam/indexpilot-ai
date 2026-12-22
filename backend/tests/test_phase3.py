"""Tests for Phase 3 bi-directional actions, HITL approvals, NL routing, and memo export."""

from __future__ import annotations

import json

from fastapi.testclient import TestClient

from app.a2ui_validator import A2UI_MIME_TYPE, validate_a2ui_message
from app.agent import route_prompt_deterministic
from app.main import app

client = TestClient(app)


def _parse_sse(body: str) -> list[dict]:
    return [
        json.loads(block[len("data: ") :])
        for block in body.strip().split("\n\n")
        if block.startswith("data: ")
    ]


def test_deterministic_prompt_router():
    i1 = route_prompt_deterministic("Exclude IT sector and compare turnover", "apex-india-largecap-30")
    assert i1.function == "simulate_rebalance"
    assert i1.args["excluded_sectors"] == ["IT Services"]

    i2 = route_prompt_deterministic("Trim cap breaches to stock cap 9%", "apex-india-largecap-30")
    assert i2.function == "auto_trim_to_cap"
    assert i2.args["max_stock_weight"] == 9.0

    i3 = route_prompt_deterministic("Preview Reliance stock split", "apex-india-largecap-30")
    assert i3.function == "preview_corporate_action"
    assert i3.args["action_id"] == "ca-reliance-split-2for1"


def test_full_hero_flow_auto_trim_approve_and_export_memo():
    thread_id = "test-hero-flow-001"

    # 1. Start initial governance review
    init_res = client.post(
        "/api/agent/stream",
        json={
            "index_id": "apex-india-largecap-30",
            "thread_id": thread_id,
            "stream_delay_ms": 0,
        },
    )
    assert init_res.status_code == 200
    init_events = _parse_sse(init_res.text)
    assert init_events[-1]["type"] == "RUN_FINISHED"
    assert init_events[-1]["result"]["breach_count"] >= 2

    # 2. Trigger bi-directional auto_trim_to_cap action
    trim_res = client.post(
        "/api/agent/action",
        json={
            "thread_id": thread_id,
            "index_id": "apex-india-largecap-30",
            "function": "auto_trim_to_cap",
            "args": {},
            "stream_delay_ms": 0,
        },
    )
    assert trim_res.status_code == 200
    trim_events = _parse_sse(trim_res.text)
    assert trim_events[0]["type"] == "RUN_STARTED"
    assert trim_events[-1]["type"] == "RUN_FINISHED"
    assert trim_events[-1]["result"]["result"]["breaches_after"] == 0
    assert any(e["type"] == "STATE_DELTA" for e in trim_events)

    for e in trim_events:
        if e["type"] == "CUSTOM" and e.get("name") == A2UI_MIME_TYPE:
            validate_a2ui_message(e["value"])

    # 3. Record Human-in-the-Loop approval with reviewer note
    approve_res = client.post(
        "/api/agent/action",
        json={
            "thread_id": thread_id,
            "index_id": "apex-india-largecap-30",
            "function": "submit_approval_decision",
            "args": {"decision": "APPROVED", "reviewer_note": "Cleared for Q4 committee"},
            "stream_delay_ms": 0,
        },
    )
    assert approve_res.status_code == 200
    approve_events = _parse_sse(approve_res.text)
    assert approve_events[-1]["type"] == "RUN_FINISHED"
    entry = approve_events[-1]["result"]["result"]
    assert entry["decision"] == "APPROVED"
    assert entry["reviewer_note"] == "Cleared for Q4 committee"
    assert len(entry["before_hash"]) == 12
    assert len(entry["after_hash"]) == 12
    assert entry["before_hash"] != entry["after_hash"]

    # 4. Export committee memo as JSON and Markdown
    memo_json = client.get(f"/api/sessions/{thread_id}/memo?format=json")
    assert memo_json.status_code == 200
    payload = memo_json.json()
    assert payload["compliance_summary"]["breaches_remaining"] == 0
    assert len(payload["approval_log"]) == 1

    memo_md = client.get(f"/api/sessions/{thread_id}/memo?format=md")
    assert memo_md.status_code == 200
    assert "Index Committee Review Pack" in memo_md.text
    assert "Cleared for Q4 committee" in memo_md.text


def test_corporate_action_preview_apply_and_reset():
    thread_id = "test-ca-flow-001"
    client.post(
        "/api/agent/stream",
        json={
            "index_id": "apex-india-largecap-30",
            "thread_id": thread_id,
            "stream_delay_ms": 0,
        },
    )

    prev_res = client.post(
        "/api/agent/action",
        json={
            "thread_id": thread_id,
            "index_id": "apex-india-largecap-30",
            "function": "preview_corporate_action",
            "args": {"action_id": "ca-icici-kotak-merger"},
            "stream_delay_ms": 0,
        },
    )
    assert prev_res.status_code == 200
    prev_events = _parse_sse(prev_res.text)
    assert prev_events[-1]["result"]["result"]["continuity_delta"] < 1e-6

    apply_res = client.post(
        "/api/agent/action",
        json={
            "thread_id": thread_id,
            "index_id": "apex-india-largecap-30",
            "function": "apply_corporate_action",
            "args": {"action_id": "ca-icici-kotak-merger"},
            "stream_delay_ms": 0,
        },
    )
    assert apply_res.status_code == 200
    assert _parse_sse(apply_res.text)[-1]["type"] == "RUN_FINISHED"

    # Re-applying the same action fails cleanly with RUN_ERROR
    dup_res = client.post(
        "/api/agent/action",
        json={
            "thread_id": thread_id,
            "index_id": "apex-india-largecap-30",
            "function": "apply_corporate_action",
            "args": {"action_id": "ca-icici-kotak-merger"},
            "stream_delay_ms": 0,
        },
    )
    assert _parse_sse(dup_res.text)[-1]["type"] == "RUN_ERROR"

    # Reset restores baseline
    reset_res = client.post(
        "/api/agent/action",
        json={
            "thread_id": thread_id,
            "index_id": "apex-india-largecap-30",
            "function": "reset_session",
            "args": {},
            "stream_delay_ms": 0,
        },
    )
    assert _parse_sse(reset_res.text)[-1]["type"] == "RUN_FINISHED"


def test_run_prompt_action_excludes_sector():
    thread_id = "test-prompt-001"
    res = client.post(
        "/api/agent/action",
        json={
            "thread_id": thread_id,
            "index_id": "apex-india-largecap-30",
            "function": "run_prompt",
            "args": {"prompt": "Exclude IT sector and compare turnover"},
            "stream_delay_ms": 0,
        },
    )
    assert res.status_code == 200
    events = _parse_sse(res.text)
    assert events[-1]["type"] == "RUN_FINISHED"
    assert events[-1]["result"]["function"] == "simulate_rebalance"
    assert events[-1]["result"]["result"]["deletions_count"] >= 4
