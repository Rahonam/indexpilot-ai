"""Natural-language command router & executive commentary drafter.

Delegates to the active BYOM provider in `app.llm.registry` (Ollama,
OpenAI-compatible, Gemini, or Anthropic) with strict validation and automatic
deterministic offline fallback. All financial numbers are computed in Python.
"""

from __future__ import annotations

import json
import re
from datetime import UTC, datetime
from typing import Any, Literal

import httpx
from pydantic import BaseModel, Field

from app.data_loader import load_corporate_actions
from app.llm.registry import build_provider, llm_registry

SupportedFunction = Literal[
    "auto_trim_to_cap",
    "simulate_rebalance",
    "preview_corporate_action",
    "reset_session",
]


class RoutedToolIntent(BaseModel):
    function: SupportedFunction
    args: dict[str, Any] = Field(default_factory=dict)
    explanation: str
    source: str = "deterministic"


KNOWN_SECTORS = [
    "Financials",
    "IT Services",
    "Energy",
    "Consumer Staples",
    "Industrials",
    "Telecom",
    "Consumer Discretionary",
    "Healthcare",
    "Utilities",
    "Materials",
    "Software & SaaS",
    "Electronics Mfg",
    "Consumer Tech",
]


def route_prompt_deterministic(prompt: str, index_id: str) -> RoutedToolIntent:
    """Parse common analyst prompts deterministically into governed tool calls."""
    lower = prompt.strip().lower()

    if any(k in lower for k in ["reset", "restore baseline", "start over"]):
        return RoutedToolIntent(
            function="reset_session",
            args={},
            explanation="Restored baseline constituent weights and methodology limits.",
            source="deterministic",
        )

    if any(k in lower for k in ["split", "merger", "absorb", "dividend", "bonus", "divisor"]):
        actions = [a for a in load_corporate_actions().values() if a.index_id == index_id]
        chosen = None
        if "split" in lower:
            chosen = next((a for a in actions if a.type == "stock_split"), None)
        elif "merger" in lower or "absorb" in lower:
            chosen = next((a for a in actions if a.type == "merger"), None)
        elif "dividend" in lower:
            chosen = next((a for a in actions if a.type == "special_dividend"), None)
        elif "bonus" in lower:
            chosen = next((a for a in actions if a.type == "bonus_issue"), None)
        if chosen is None and actions:
            chosen = actions[0]
        if chosen:
            return RoutedToolIntent(
                function="preview_corporate_action",
                args={"action_id": chosen.id},
                explanation=f"Prepared divisor continuity preview for {chosen.title}.",
                source="deterministic",
            )

    stock_cap_match = re.search(
        r"(?:stock|single[- ]stock|constituent)\s+cap(?:\s+to|\s+at)?\s+(\d+(?:\.\d+)?)\s*%?",
        lower,
    )
    sector_cap_match = re.search(
        r"sector\s+cap(?:\s+to|\s+at)?\s+(\d+(?:\.\d+)?)\s*%?",
        lower,
    )
    mcap_match = re.search(
        r"(?:mcap|market[- ]cap|floor)(?:\s+of|\s+to|\s+at)?\s+₹?\s*(\d+(?:,\d+)*)\s*(?:cr|crore)?",
        lower,
    )

    if any(k in lower for k in ["trim", "cap breach", "fix breach", "auto-trim", "autotrim"]):
        args: dict[str, Any] = {}
        if stock_cap_match:
            args["max_stock_weight"] = float(stock_cap_match.group(1))
        if sector_cap_match:
            args["max_sector_weight"] = float(sector_cap_match.group(1))
        return RoutedToolIntent(
            function="auto_trim_to_cap",
            args=args,
            explanation="Trimmed breaching positions pro-rata back within methodology limits.",
            source="deterministic",
        )

    excluded: list[str] = []
    if any(k in lower for k in ["exclude", "remove", "drop", "without"]):
        for sector in KNOWN_SECTORS:
            sec_l = sector.lower()
            matched = (
                sec_l in lower
                or (sec_l == "it services" and bool(re.search(r"\bit\b", lower)))
                or (sec_l == "financials" and "financial" in lower)
                or (sec_l == "consumer staples" and "staple" in lower)
            )
            if matched:
                excluded.append(sector)

    args = {}
    if excluded:
        args["excluded_sectors"] = excluded
    if stock_cap_match:
        args["max_stock_weight"] = float(stock_cap_match.group(1))
    if sector_cap_match:
        args["max_sector_weight"] = float(sector_cap_match.group(1))
    if mcap_match:
        args["min_market_cap_cr"] = float(mcap_match.group(1).replace(",", ""))

    if args or any(k in lower for k in ["rebalance", "simulate", "turnover", "what-if", "what if"]):
        desc_parts = []
        if excluded:
            desc_parts.append(f"excluding {', '.join(excluded)}")
        if "max_stock_weight" in args:
            desc_parts.append(f"stock cap {args['max_stock_weight']}%")
        if "max_sector_weight" in args:
            desc_parts.append(f"sector cap {args['max_sector_weight']}%")
        if "min_market_cap_cr" in args:
            desc_parts.append(f"min mcap ₹{args['min_market_cap_cr']:,.0f} Cr")
        detail = f" ({'; '.join(desc_parts)})" if desc_parts else ""
        return RoutedToolIntent(
            function="simulate_rebalance",
            args=args,
            explanation=f"Simulated rebalance impact{detail}.",
            source="deterministic",
        )

    return RoutedToolIntent(
        function="simulate_rebalance",
        args={},
        explanation=(
            "Updated rebalance comparison for the current basket. "
            "Try asking to trim cap breaches, exclude IT sector, or preview a stock split."
        ),
        source="deterministic",
    )


async def route_analyst_prompt(
    prompt: str,
    index_id: str,
    thread_id: str | None = None,
) -> RoutedToolIntent:
    """Route a natural-language prompt via active BYOM provider or deterministic fallback."""
    cfg, _source = llm_registry.resolve(thread_id)
    provider = build_provider(cfg)
    if provider is None:
        return route_prompt_deterministic(prompt, index_id)

    system_instruction = (
        "You translate an index analyst request into ONE JSON object matching: "
        '{"function": "auto_trim_to_cap"|"simulate_rebalance"|"preview_corporate_action"|"reset_session", '
        '"args": object, "explanation": string}. '
        "Return ONLY valid JSON with no markdown fences."
    )
    user_prompt = f"Index ID: {index_id}\nRequest: {prompt}"

    try:
        parsed = await provider.complete_json(system_instruction, user_prompt)
        return RoutedToolIntent.model_validate({**parsed, "source": cfg.display_label()})
    except (httpx.HTTPError, KeyError, IndexError, json.JSONDecodeError, TypeError, ValueError):
        return route_prompt_deterministic(prompt, index_id)


def _build_deterministic_commentary(facts: dict[str, Any]) -> str:
    """Template executive summary strictly derived from computed Python metrics."""
    status = str(facts.get("overall_status", "pass")).upper()
    breaches_init = int(facts.get("breaches_initial", 0))
    breaches_now = int(facts.get("breaches_remaining", 0))
    warn_count = int(facts.get("warn_count", 0))
    hhi = float(facts.get("hhi_score", 0.0))
    conc_label = str(facts.get("concentration_label", "Diversified"))
    top5 = float(facts.get("top_5_weight_pct", 0.0))
    turnover = float(facts.get("one_way_turnover_pct", 0.0))
    applied_ca = facts.get("applied_corporate_actions") or []
    approvals = int(facts.get("approval_count", 0))

    bullets = [
        (
            f"- **Methodology Status ({status}):** {breaches_now} active breach(es) remain "
            f"(started with {breaches_init}), alongside {warn_count} advisory warning(s)."
        ),
        (
            f"- **Concentration Profile:** HHI stands at {hhi:,.0f} ({conc_label}) with "
            f"top-5 constituents representing {top5:.1f}% of index weight."
        ),
        (
            f"- **Implementation Turnover:** Current proposed rebalance implies "
            f"{turnover:.2f}% one-way turnover."
        ),
    ]
    if applied_ca:
        bullets.append(
            f"- **Corporate Actions Applied:** {len(applied_ca)} event(s) incorporated "
            "with divisor continuity verified."
        )
    if approvals:
        bullets.append(
            f"- **Governance Trail:** {approvals} timestamped decision(s) recorded "
            "with SHA-256 basket integrity hashes."
        )
    else:
        bullets.append(
            "- **Next Step:** Review any flagged breaches or simulations, then record "
            "committee sign-off before exporting the final pack."
        )
    return "\n".join(bullets)


async def generate_executive_commentary(
    facts: dict[str, Any],
    thread_id: str | None = None,
) -> dict[str, Any]:
    """Draft a concise committee summary from deterministic metrics."""
    cfg, _source = llm_registry.resolve(thread_id)
    provider = build_provider(cfg)
    generated_at = datetime.now(UTC).isoformat()

    if provider is None:
        return {
            "text": _build_deterministic_commentary(facts),
            "source_label": "Built-in Summary",
            "is_ai_drafted": False,
            "generated_at": generated_at,
        }

    system_prompt = (
        "You are an institutional index governance analyst drafting an executive summary "
        "for an Index Committee review pack. Write 4 concise markdown bullet points using "
        "ONLY the exact figures provided in the JSON facts below. Do not invent numbers, "
        "do not mention software protocols, and do not give investment advice."
    )
    user_prompt = f"Verified index review metrics:\n{json.dumps(facts, indent=2)}"

    try:
        text = await provider.complete_text(system_prompt, user_prompt)
        if not text:
            raise ValueError("Empty model response")
        return {
            "text": text,
            "source_label": cfg.display_label(),
            "is_ai_drafted": True,
            "generated_at": generated_at,
        }
    except (httpx.HTTPError, KeyError, IndexError, ValueError):
        return {
            "text": _build_deterministic_commentary(facts),
            "source_label": "Built-in Summary (fallback)",
            "is_ai_drafted": False,
            "generated_at": generated_at,
        }
