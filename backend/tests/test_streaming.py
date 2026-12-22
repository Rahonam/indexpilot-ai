"""Tests for A2UI v1.0 validator, AG-UI JSON Patch emitter, and SSE streaming endpoint."""

from __future__ import annotations

import json

import pytest
from fastapi.testclient import TestClient

from app.a2ui_validator import (
    A2UI_MIME_TYPE,
    A2UIValidationError,
    build_create_surface,
    build_safe_fallback_update,
    build_update_components,
    build_update_data_model,
    validate_a2ui_message,
)
from app.agui_emitter import compute_json_patch
from app.main import app

client = TestClient(app)


def _parse_sse_events(body: str) -> list[dict]:
    events = []
    for block in body.strip().split("\n\n"):
        if not block.startswith("data: "):
            continue
        events.append(json.loads(block[len("data: ") :]))
    return events


def test_catalog_endpoint_serves_v1_schema():
    res = client.get("/api/catalog")
    assert res.status_code == 200
    data = res.json()
    assert data["version"] == "1.0"
    assert data["mimeType"] == A2UI_MIME_TYPE
    assert "ComplianceChecklist" in data["allowedComponents"]
    assert "RiskMetricStrip" in data["allowedComponents"]


def test_a2ui_validator_accepts_valid_envelopes():
    create_msg = build_create_surface(
        "test-surface",
        root_component_id="root",
        components=[{"id": "root", "component": "SurfaceGrid", "children": []}],
        data_model={"steps": []},
    )
    assert create_msg["version"] == "1.0"

    upd_msg = build_update_data_model(
        "test-surface",
        [{"path": "/deprecated", "value": None}],
    )
    assert upd_msg["updates"][0]["value"] is None


def test_a2ui_validator_rejects_unknown_component_and_bad_version():
    with pytest.raises(A2UIValidationError):
        build_update_components(
            "test-surface",
            [{"id": "evil", "component": "ArbitraryScriptTag", "props": {}}],
        )

    with pytest.raises(A2UIValidationError):
        validate_a2ui_message(
            {"version": "0.9", "type": "deleteSurface", "surfaceId": "s1"}
        )


def test_safe_fallback_surface_is_schema_valid():
    fallback = build_safe_fallback_update("s1", "fb-1", "Blocked unknown component")
    assert fallback["type"] == "updateComponents"
    assert fallback["components"][0]["component"] == "MetricCard"


def test_compute_json_patch_add_replace_remove():
    before = {"a": 1, "b": 2, "nested": {"x": "old"}}
    after = {"a": 1, "c": 3, "nested": {"x": "new"}}
    ops = compute_json_patch(before, after)

    assert {"op": "remove", "path": "/b"} in ops
    assert {"op": "add", "path": "/c", "value": 3} in ops
    assert {"op": "replace", "path": "/nested/x", "value": "new"} in ops


def test_agent_stream_emits_ordered_agui_and_valid_a2ui_events():
    res = client.post(
        "/api/agent/stream",
        json={"index_id": "apex-india-largecap-30", "stream_delay_ms": 0},
    )
    assert res.status_code == 200
    assert "text/event-stream" in res.headers["content-type"]

    events = _parse_sse_events(res.text)
    assert len(events) >= 15
    assert events[0]["type"] == "RUN_STARTED"
    assert events[-1]["type"] == "RUN_FINISHED"

    types = [e["type"] for e in events]
    assert "STATE_SNAPSHOT" in types
    assert "STATE_DELTA" in types
    assert types.count("TOOL_CALL_START") == types.count("TOOL_CALL_END") == 3
    assert types.count("TOOL_CALL_RESULT") == 3

    a2ui_events = [
        e for e in events if e["type"] == "CUSTOM" and e.get("name") == A2UI_MIME_TYPE
    ]
    assert len(a2ui_events) >= 4
    assert a2ui_events[0]["value"]["type"] == "createSurface"

    for evt in a2ui_events:
        validate_a2ui_message(evt["value"])

    # Ensure both ComplianceChecklist and AllocationChart arrived
    emitted_components = {
        comp["component"]
        for evt in a2ui_events
        for comp in evt["value"].get("components", [])
    }
    assert {
        "StepProgress",
        "RiskMetricStrip",
        "ComplianceChecklist",
        "AllocationChart",
    }.issubset(emitted_components)


def test_agent_stream_unknown_index_emits_run_error():
    res = client.post(
        "/api/agent/stream",
        json={"index_id": "missing-index", "stream_delay_ms": 0},
    )
    assert res.status_code == 200
    events = _parse_sse_events(res.text)
    assert events[0]["type"] == "RUN_STARTED"
    assert events[-1]["type"] == "RUN_ERROR"
