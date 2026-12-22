"""AG-UI SSE event emitter and RFC 6902 JSON Patch STATE_DELTA helper."""

from __future__ import annotations

import json
import time
import uuid
from typing import Any

from app.a2ui_validator import A2UI_MIME_TYPE, validate_a2ui_message


def _escape_pointer_token(token: str) -> str:
    return token.replace("~", "~0").replace("/", "~1")


def compute_json_patch(
    before: Any,
    after: Any,
    prefix: str = "",
) -> list[dict[str, Any]]:
    """Compute minimal RFC 6902 JSON Patch operations (`add`, `replace`, `remove`)."""
    if before == after:
        return []

    ops: list[dict[str, Any]] = []
    if isinstance(before, dict) and isinstance(after, dict):
        for key in before:
            path = f"{prefix}/{_escape_pointer_token(str(key))}"
            if key not in after:
                ops.append({"op": "remove", "path": path})
            else:
                ops.extend(compute_json_patch(before[key], after[key], path))
        for key in after:
            if key not in before:
                path = f"{prefix}/{_escape_pointer_token(str(key))}"
                ops.append({"op": "add", "path": path, "value": after[key]})
        return ops

    # For lists or scalars, emit a clean atomic replace
    ops.append({"op": "replace", "path": prefix or "/", "value": after})
    return ops


class AGUIEventEmitter:
    """Produces strictly formatted AG-UI protocol events serialized as SSE frames."""

    def __init__(self, thread_id: str | None = None, run_id: str | None = None) -> None:
        self.thread_id = thread_id or f"thread-{uuid.uuid4().hex[:8]}"
        self.run_id = run_id or f"run-{uuid.uuid4().hex[:8]}"
        self._seq = 0

    def _base_event(self, event_type: str, **payload: Any) -> dict[str, Any]:
        self._seq += 1
        return {
            "eventId": f"{self.run_id}-{self._seq:03d}",
            "type": event_type,
            "timestamp": int(time.time() * 1000),
            "threadId": self.thread_id,
            "runId": self.run_id,
            **payload,
        }

    @staticmethod
    def encode_sse(event: dict[str, Any]) -> str:
        return f"data: {json.dumps(event, ensure_ascii=False)}\n\n"

    def run_started(self, input_summary: dict[str, Any] | None = None) -> dict[str, Any]:
        return self._base_event("RUN_STARTED", input=input_summary or {})

    def run_finished(self, result: dict[str, Any] | None = None) -> dict[str, Any]:
        return self._base_event("RUN_FINISHED", result=result or {})

    def run_error(self, message: str, code: str = "RUN_ERROR") -> dict[str, Any]:
        return self._base_event("RUN_ERROR", message=message, code=code)

    def tool_call_start(self, tool_call_id: str, tool_call_name: str) -> dict[str, Any]:
        return self._base_event(
            "TOOL_CALL_START",
            toolCallId=tool_call_id,
            toolCallName=tool_call_name,
        )

    def tool_call_args(self, tool_call_id: str, args: dict[str, Any]) -> dict[str, Any]:
        return self._base_event(
            "TOOL_CALL_ARGS",
            toolCallId=tool_call_id,
            delta=json.dumps(args, ensure_ascii=False),
        )

    def tool_call_end(self, tool_call_id: str) -> dict[str, Any]:
        return self._base_event("TOOL_CALL_END", toolCallId=tool_call_id)

    def tool_call_result(
        self,
        tool_call_id: str,
        tool_call_name: str,
        content: Any,
    ) -> dict[str, Any]:
        return self._base_event(
            "TOOL_CALL_RESULT",
            toolCallId=tool_call_id,
            toolCallName=tool_call_name,
            content=content,
        )

    def state_snapshot(self, snapshot: dict[str, Any]) -> dict[str, Any]:
        return self._base_event("STATE_SNAPSHOT", snapshot=snapshot)

    def state_delta(self, delta: list[dict[str, Any]]) -> dict[str, Any]:
        return self._base_event("STATE_DELTA", delta=delta)

    def a2ui_custom_event(self, message: dict[str, Any]) -> dict[str, Any]:
        """Validate an A2UI v1.0 envelope and wrap it inside an AG-UI CUSTOM event."""
        validated = validate_a2ui_message(message)
        return self._base_event(
            "CUSTOM",
            name=A2UI_MIME_TYPE,
            value=validated,
        )
