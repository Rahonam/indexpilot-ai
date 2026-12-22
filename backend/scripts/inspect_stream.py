#!/usr/bin/env python3
"""Developer CLI tool to inspect raw AG-UI SSE events & A2UI v1.0 envelopes.

Keeps protocol observability crisp and terminal-accessible without adding
developer jargon to the end-user analyst UI.

Usage:
    backend/.venv/bin/python backend/scripts/inspect_stream.py
    backend/.venv/bin/python backend/scripts/inspect_stream.py --index thematic-tech-15 --raw
"""

from __future__ import annotations

import argparse
import json
import sys

import httpx


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Stream and inspect IndexPilot AI AG-UI SSE & A2UI v1.0 events."
    )
    parser.add_argument(
        "--url",
        default="http://localhost:8000/api/agent/stream",
        help="Target SSE endpoint URL",
    )
    parser.add_argument(
        "--index",
        default="apex-india-largecap-30",
        help="Index basket ID to stream",
    )
    parser.add_argument(
        "--delay-ms",
        type=int,
        default=120,
        help="Server pacing delay between tool calls (ms)",
    )
    parser.add_argument(
        "--raw",
        action="store_true",
        help="Print full JSON payload for every event",
    )
    args = parser.parse_args()

    payload = {
        "index_id": args.index,
        "stream_delay_ms": args.delay_ms,
    }

    print(f"Connecting to {args.url} (index={args.index})...\n")
    counts: dict[str, int] = {}
    a2ui_messages = 0

    try:
        with (
            httpx.Client(timeout=30.0) as client,
            client.stream("POST", args.url, json=payload) as resp,
        ):
            resp.raise_for_status()
            for line in resp.iter_lines():
                if not line.startswith("data: "):
                    continue
                event = json.loads(line[len("data: ") :])
                etype = str(event.get("type", "UNKNOWN"))
                counts[etype] = counts.get(etype, 0) + 1

                if args.raw:
                    print(json.dumps(event, indent=2))
                    print("-" * 60)
                    continue

                seq = str(event.get("eventId", "")).split("-")[-1]
                detail = ""
                if etype == "TOOL_CALL_START":
                    detail = str(event.get("toolCallName", ""))
                elif etype == "TOOL_CALL_RESULT":
                    detail = f"{event.get('toolCallName')} -> {json.dumps(event.get('content'))}"
                elif etype == "STATE_DELTA":
                    ops = event.get("delta", [])
                    detail = f"{len(ops)} RFC 6902 patch op(s)"
                elif etype == "CUSTOM":
                    val = event.get("value", {})
                    a2ui_messages += 1
                    comps = [c.get("component") for c in val.get("components", [])]
                    detail = (
                        f"{event.get('name')} v{val.get('version')} "
                        f"{val.get('type')} surface={val.get('surfaceId')}"
                        + (f" components={comps}" if comps else "")
                    )
                elif etype == "RUN_FINISHED":
                    detail = json.dumps(event.get("result", {}))
                elif etype == "RUN_ERROR":
                    detail = str(event.get("message", ""))

                print(f"[{seq:>3}] {etype:<18} {detail}")
    except httpx.HTTPError as exc:
        print(f"Error connecting to stream: {exc}", file=sys.stderr)
        return 1

    print("\nSummary:")
    for key, val in sorted(counts.items()):
        print(f"  {key:<18} {val}")
    print(f"  A2UI envelopes     {a2ui_messages}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
