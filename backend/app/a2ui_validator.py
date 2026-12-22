"""A2UI v1.0 schema validator and message envelope builders.

Validates every outgoing UI payload strictly against `/shared/catalog.schema.json`
before it is emitted over the AG-UI SSE stream.
"""

from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path
from typing import Any

from jsonschema import Draft202012Validator

SCHEMA_PATH = Path(__file__).resolve().parents[2] / "shared" / "catalog.schema.json"
A2UI_VERSION = "1.0"
A2UI_MIME_TYPE = "application/a2ui+json"


@lru_cache(maxsize=1)
def load_catalog_schema() -> dict[str, Any]:
    with SCHEMA_PATH.open("r", encoding="utf-8") as f:
        return json.load(f)


@lru_cache(maxsize=1)
def get_validator() -> Draft202012Validator:
    schema = load_catalog_schema()
    return Draft202012Validator(schema)


def get_catalog_id() -> str:
    return str(load_catalog_schema()["catalogId"])


def get_allowed_components() -> set[str]:
    return set(load_catalog_schema()["allowedComponents"])


class A2UIValidationError(ValueError):
    """Raised when an outgoing A2UI v1.0 envelope violates the governed catalog schema."""


def validate_a2ui_message(message: dict[str, Any]) -> dict[str, Any]:
    """Validate an A2UI v1.0 message dict strictly against the shared JSON Schema."""
    validator = get_validator()
    errors = sorted(validator.iter_errors(message), key=lambda err: list(err.path))
    if errors:
        first = errors[0]
        loc = ".".join(str(p) for p in first.path) or "<root>"
        raise A2UIValidationError(f"Invalid A2UI v1.0 message at '{loc}': {first.message}")
    return message


def build_create_surface(
    surface_id: str,
    *,
    root_component_id: str | None = None,
    components: list[dict[str, Any]] | None = None,
    data_model: dict[str, Any] | None = None,
) -> dict[str, Any]:
    msg: dict[str, Any] = {
        "version": A2UI_VERSION,
        "type": "createSurface",
        "surfaceId": surface_id,
        "catalogId": get_catalog_id(),
    }
    if root_component_id is not None:
        msg["rootComponentId"] = root_component_id
    if components is not None:
        msg["components"] = components
    if data_model is not None:
        msg["dataModel"] = data_model
    return validate_a2ui_message(msg)


def build_update_components(
    surface_id: str,
    components: list[dict[str, Any]],
) -> dict[str, Any]:
    msg: dict[str, Any] = {
        "version": A2UI_VERSION,
        "type": "updateComponents",
        "surfaceId": surface_id,
        "components": components,
    }
    return validate_a2ui_message(msg)


def build_update_data_model(
    surface_id: str,
    updates: list[dict[str, Any]],
) -> dict[str, Any]:
    """Emit A2UI v1.0 JSON Pointer data updates (explicit null deletes keys)."""
    msg: dict[str, Any] = {
        "version": A2UI_VERSION,
        "type": "updateDataModel",
        "surfaceId": surface_id,
        "updates": updates,
    }
    return validate_a2ui_message(msg)


def build_delete_surface(surface_id: str) -> dict[str, Any]:
    msg: dict[str, Any] = {
        "version": A2UI_VERSION,
        "type": "deleteSurface",
        "surfaceId": surface_id,
    }
    return validate_a2ui_message(msg)


def build_safe_fallback_update(
    surface_id: str,
    component_id: str,
    error_message: str,
) -> dict[str, Any]:
    """Return a valid fallback MetricCard message if an upstream UI payload fails validation."""
    return build_update_components(
        surface_id,
        [
            {
                "id": component_id,
                "component": "MetricCard",
                "props": {
                    "label": "UI Validation Fallback",
                    "value": "Blocked",
                    "sublabel": error_message,
                    "tone": "warn",
                },
            }
        ],
    )
