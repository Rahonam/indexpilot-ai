"""AG-UI + A2UI v1.0 streaming workflows for initial review & bi-directional actions."""

from __future__ import annotations

import asyncio
import copy
import uuid
from collections.abc import AsyncIterator
from datetime import UTC, datetime
from typing import Any, Literal

from pydantic import BaseModel, Field

from app.a2ui_validator import (
    build_create_surface,
    build_update_components,
    build_update_data_model,
)
from app.agent import generate_executive_commentary, route_analyst_prompt
from app.agui_emitter import AGUIEventEmitter, compute_json_patch
from app.data_loader import get_corporate_action, load_corporate_actions, load_returns_dataset
from app.engine.capping import audit_index_compliance, auto_trim_to_cap
from app.engine.divisor import apply_corporate_action
from app.engine.rebalance import calculate_rebalance_diff
from app.engine.risk import calculate_risk_metrics
from app.models import (
    ComplianceAuditResult,
    IndexBasket,
    RebalanceSimulationRequest,
    RiskMetricsResult,
)
from app.session_store import (
    GovernanceSession,
    PendingApproval,
    compute_basket_hash,
    session_store,
)

SURFACE_ID = "indexpilot-workbench"

ActionFunctionName = Literal[
    "auto_trim_to_cap",
    "simulate_rebalance",
    "preview_corporate_action",
    "apply_corporate_action",
    "submit_approval_decision",
    "generate_commentary",
    "run_prompt",
    "reset_session",
]


class AgentStreamRequest(BaseModel):
    index_id: str = Field("apex-india-largecap-30", description="Target index basket ID")
    prompt: str = Field(
        "Run quarterly governance audit and concentration risk check",
        description="Natural-language analyst request",
    )
    thread_id: str | None = None
    stream_delay_ms: int = Field(
        120,
        ge=0,
        le=2000,
        description="Optional pacing delay between tool steps so live streaming is observable",
    )


class AgentActionRequest(BaseModel):
    thread_id: str
    surface_id: str = SURFACE_ID
    index_id: str = "apex-india-largecap-30"
    function: ActionFunctionName
    args: dict[str, Any] = Field(default_factory=dict)
    stream_delay_ms: int = Field(40, ge=0, le=1000)


async def _pause(delay_ms: int) -> None:
    if delay_ms > 0:
        await asyncio.sleep(delay_ms / 1000.0)


def _initial_steps() -> list[dict[str, str]]:
    return [
        {"id": "load", "label": "Loading Index Basket", "status": "running"},
        {"id": "audit", "label": "Auditing Methodology Caps", "status": "pending"},
        {"id": "risk", "label": "Computing Concentration & Drawdown", "status": "pending"},
        {"id": "render", "label": "Preparing Review Dashboard", "status": "pending"},
    ]


def _set_step(steps: list[dict[str, str]], step_id: str, status: str) -> list[dict[str, str]]:
    return [
        {**step, "status": status} if step["id"] == step_id else dict(step)
        for step in steps
    ]


def _build_metrics(
    basket: IndexBasket,
    audit: ComplianceAuditResult,
    risk: RiskMetricsResult,
) -> list[dict[str, str]]:
    return [
        {
            "label": "Index Level",
            "value": f"{basket.index_level:,.2f}",
            "sublabel": f"Divisor {basket.divisor:.4f}",
            "tone": "neutral",
        },
        {
            "label": "Constituents",
            "value": str(len(basket.constituents)),
            "sublabel": f"Effective N: {risk.effective_n:.1f}",
            "tone": "neutral",
        },
        {
            "label": "HHI Score",
            "value": f"{risk.hhi_score:,.0f}",
            "sublabel": risk.concentration_label,
            "tone": "breach"
            if risk.concentration_label == "Concentrated"
            else ("warn" if risk.concentration_label == "Moderate" else "pass"),
        },
        {
            "label": "Top-5 Share",
            "value": f"{risk.top_5_weight_pct:.1f}%",
            "sublabel": f"Top-10: {risk.top_10_weight_pct:.1f}%",
            "tone": "warn" if risk.top_5_weight_pct > 45 else "neutral",
        },
        {
            "label": "Max Drawdown",
            "value": f"{risk.max_drawdown_pct:.2f}%"
            if risk.max_drawdown_pct is not None
            else "—",
            "sublabel": f"Ann. Vol: {risk.annualized_volatility_pct:.1f}%"
            if risk.annualized_volatility_pct is not None
            else "Cached 52w returns",
            "tone": "breach" if (risk.max_drawdown_pct or 0) < -15 else "neutral",
        },
        {
            "label": "Audit Breaches",
            "value": str(audit.breach_count),
            "sublabel": f"{audit.warn_count} warn · {audit.pass_count} pass",
            "tone": "breach" if audit.breach_count > 0 else "pass",
        },
    ]


def _build_state_snapshot(session: GovernanceSession, steps: list[dict[str, str]]) -> dict[str, Any]:
    basket = session.working_basket
    audit = audit_index_compliance(basket.id, basket.constituents, basket.methodology)
    periods_per_year, all_series = load_returns_dataset()
    risk = calculate_risk_metrics(
        index_id=basket.id,
        constituents=basket.constituents,
        returns=all_series.get(basket.id),
        periods_per_year=periods_per_year,
        starting_level=basket.index_level,
    )
    available_sectors = sorted({c.sector for c in session.baseline_basket.constituents})
    actions_for_index = [
        a.model_dump()
        for a in load_corporate_actions().values()
        if a.index_id == basket.id
    ]
    rebalance = session.last_rebalance or calculate_rebalance_diff(
        session.baseline_basket,
        RebalanceSimulationRequest(
            max_stock_weight=basket.methodology.max_stock_weight,
            max_sector_weight=basket.methodology.max_sector_weight,
            min_market_cap_cr=basket.methodology.min_market_cap_cr,
            add_buffer_pct=basket.methodology.add_buffer_pct,
            excluded_sectors=session.excluded_sectors,
            include_candidates=True,
            apply_capping=True,
        ),
    )
    session.last_rebalance = rebalance

    divisor_preview_dump = (
        session.last_divisor_preview.model_dump() if session.last_divisor_preview else None
    )
    pending_dump = session.pending_approval.to_dict() if session.pending_approval else None

    return {
        "threadId": session.thread_id,
        "indexId": basket.id,
        "indexName": basket.name,
        "asOfDate": basket.as_of_date,
        "currency": basket.currency,
        "indexLevel": basket.index_level,
        "divisor": basket.divisor,
        "basketHash": compute_basket_hash(basket),
        "baselineHash": compute_basket_hash(session.baseline_basket),
        "methodology": basket.methodology.model_dump(),
        "excludedSectors": list(session.excluded_sectors),
        "availableSectors": available_sectors,
        "steps": steps,
        "audit": audit.model_dump(),
        "risk": risk.model_dump(),
        "metrics": _build_metrics(basket, audit, risk),
        "sectorBreakdown": risk.model_dump()["sector_breakdown"],
        "topConstituents": [
            {"ticker": c.ticker, "sector": c.sector, "weight": c.weight}
            for c in sorted(basket.constituents, key=lambda x: x.weight, reverse=True)[:10]
        ],
        "maxSectorWeight": basket.methodology.max_sector_weight,
        "maxStockWeight": basket.methodology.max_stock_weight,
        "rebalance": rebalance.model_dump(),
        "corporateActions": actions_for_index,
        "appliedCorporateActions": list(session.applied_corporate_actions),
        "divisorPreview": divisor_preview_dump,
        "approvalState": {
            "threadId": session.thread_id,
            "indexName": basket.name,
            "currentHash": compute_basket_hash(basket),
            "pending": pending_dump,
            "log": [entry.to_dict() for entry in session.approval_log],
            "executiveCommentary": session.executive_commentary,
        },
        "assistantNote": session.last_assistant_note,
    }


def _full_surface_updates(state: dict[str, Any]) -> list[dict[str, Any]]:
    return [
        {"path": "/steps", "value": state["steps"]},
        {"path": "/metrics", "value": state["metrics"]},
        {"path": "/audit", "value": state["audit"]},
        {"path": "/sectorBreakdown", "value": state["sectorBreakdown"]},
        {"path": "/topConstituents", "value": state["topConstituents"]},
        {"path": "/maxSectorWeight", "value": state["maxSectorWeight"]},
        {"path": "/maxStockWeight", "value": state["maxStockWeight"]},
        {"path": "/methodology", "value": state["methodology"]},
        {"path": "/excludedSectors", "value": state["excludedSectors"]},
        {"path": "/availableSectors", "value": state["availableSectors"]},
        {"path": "/rebalance", "value": state["rebalance"]},
        {"path": "/corporateActions", "value": state["corporateActions"]},
        {"path": "/appliedCorporateActions", "value": state["appliedCorporateActions"]},
        {"path": "/divisorPreview", "value": state["divisorPreview"]},
        {"path": "/approvalState", "value": state["approvalState"]},
        {"path": "/assistantNote", "value": state["assistantNote"]},
    ]


def _full_workbench_components(basket: IndexBasket) -> list[dict[str, Any]]:
    return [
        {
            "id": "workbench-root",
            "component": "SurfaceGrid",
            "children": [
                "step-progress",
                "risk-metric-strip",
                "approval-banner",
                "analysis-grid",
                "rebalance-grid",
                "divisor-card",
            ],
            "props": {"columns": 1, "gap": "lg"},
        },
        {
            "id": "risk-metric-strip",
            "component": "RiskMetricStrip",
            "props": {"metrics": {"@path": "/metrics"}},
        },
        {
            "id": "approval-banner",
            "component": "ApprovalBanner",
            "props": {
                "state": {"@path": "/approvalState"},
                "assistantNote": {"@path": "/assistantNote"},
            },
        },
        {
            "id": "analysis-grid",
            "component": "SurfaceGrid",
            "children": ["compliance-checklist", "allocation-chart"],
            "props": {"columns": 2, "gap": "lg"},
        },
        {
            "id": "compliance-checklist",
            "component": "ComplianceChecklist",
            "props": {
                "title": "Methodology & Capping Audit",
                "methodologyName": basket.methodology.name,
                "audit": {"@path": "/audit"},
            },
        },
        {
            "id": "allocation-chart",
            "component": "AllocationChart",
            "props": {
                "title": "Sector & Top-10 Concentration",
                "sectors": {"@path": "/sectorBreakdown"},
                "topConstituents": {"@path": "/topConstituents"},
                "maxSectorWeight": {"@path": "/maxSectorWeight"},
                "maxStockWeight": {"@path": "/maxStockWeight"},
            },
        },
        {
            "id": "rebalance-grid",
            "component": "SurfaceGrid",
            "children": ["methodology-sliders", "rebalance-diff-table"],
            "props": {"columns": 1, "gap": "lg"},
        },
        {
            "id": "methodology-sliders",
            "component": "MethodologySliderForm",
            "props": {
                "title": "Methodology Parameters & What-If Controls",
                "methodology": {"@path": "/methodology"},
                "availableSectors": {"@path": "/availableSectors"},
                "excludedSectors": {"@path": "/excludedSectors"},
            },
        },
        {
            "id": "rebalance-diff-table",
            "component": "RebalanceDiffTable",
            "props": {
                "title": "Rebalance Diff & Turnover Impact",
                "rebalance": {"@path": "/rebalance"},
            },
        },
        {
            "id": "divisor-card",
            "component": "DivisorAdjustmentCard",
            "props": {
                "title": "Corporate Action Divisor Preview",
                "actions": {"@path": "/corporateActions"},
                "appliedIds": {"@path": "/appliedCorporateActions"},
                "preview": {"@path": "/divisorPreview"},
            },
        },
    ]


async def stream_governance_audit(req: AgentStreamRequest) -> AsyncIterator[str]:
    """Stream the initial governance review and hydrate a live interactive session."""
    thread_id = req.thread_id or f"thread-{uuid.uuid4().hex[:8]}"
    emitter = AGUIEventEmitter(thread_id=thread_id)
    yield emitter.encode_sse(
        emitter.run_started(
            {
                "index_id": req.index_id,
                "prompt": req.prompt,
                "surfaceId": SURFACE_ID,
                "threadId": thread_id,
            }
        )
    )

    try:
        session = session_store.create_or_reset(thread_id, req.index_id)
    except KeyError as exc:
        yield emitter.encode_sse(emitter.run_error(str(exc), code="INDEX_NOT_FOUND"))
        return

    basket = session.working_basket

    # --- Tool 1: load_index_basket ---
    tc1 = f"{emitter.run_id}-tc-load"
    yield emitter.encode_sse(emitter.tool_call_start(tc1, "load_index_basket"))
    yield emitter.encode_sse(emitter.tool_call_args(tc1, {"index_id": basket.id}))
    await _pause(req.stream_delay_ms)

    steps = _initial_steps()
    yield emitter.encode_sse(emitter.tool_call_end(tc1))
    yield emitter.encode_sse(
        emitter.tool_call_result(
            tc1,
            "load_index_basket",
            {"index_id": basket.id, "constituent_count": len(basket.constituents)},
        )
    )

    initial_state = {
        "threadId": thread_id,
        "indexId": basket.id,
        "indexName": basket.name,
        "steps": steps,
    }
    yield emitter.encode_sse(emitter.state_snapshot(initial_state))

    yield emitter.encode_sse(
        emitter.a2ui_custom_event(
            build_create_surface(
                SURFACE_ID,
                root_component_id="workbench-root",
                components=[
                    {
                        "id": "workbench-root",
                        "component": "SurfaceGrid",
                        "children": ["step-progress"],
                        "props": {"columns": 1, "gap": "lg"},
                    },
                    {
                        "id": "step-progress",
                        "component": "StepProgress",
                        "props": {
                            "title": f"{basket.name} — Live Review Progress",
                            "subtitle": f"As of {basket.as_of_date} · Methodology: {basket.methodology.name}",
                            "steps": {"@path": "/steps"},
                        },
                    },
                ],
                data_model={"indexName": basket.name, "steps": steps},
            )
        )
    )

    # --- Tool 2: audit_methodology_rules ---
    prev_state = copy.deepcopy(initial_state)
    steps = _set_step(_set_step(steps, "load", "done"), "audit", "running")
    cur_state = {**prev_state, "steps": steps}
    yield emitter.encode_sse(emitter.state_delta(compute_json_patch(prev_state, cur_state)))
    yield emitter.encode_sse(
        emitter.a2ui_custom_event(
            build_update_data_model(SURFACE_ID, [{"path": "/steps", "value": steps}])
        )
    )

    tc2 = f"{emitter.run_id}-tc-audit"
    yield emitter.encode_sse(emitter.tool_call_start(tc2, "audit_methodology_rules"))
    yield emitter.encode_sse(
        emitter.tool_call_args(
            tc2,
            {
                "index_id": basket.id,
                "max_stock_weight": basket.methodology.max_stock_weight,
                "max_sector_weight": basket.methodology.max_sector_weight,
            },
        )
    )
    await _pause(req.stream_delay_ms)

    audit_result = audit_index_compliance(basket.id, basket.constituents, basket.methodology)
    session.breaches_initial = audit_result.breach_count

    yield emitter.encode_sse(emitter.tool_call_end(tc2))
    yield emitter.encode_sse(
        emitter.tool_call_result(
            tc2,
            "audit_methodology_rules",
            {
                "overall_status": audit_result.overall_status,
                "breach_count": audit_result.breach_count,
                "warn_count": audit_result.warn_count,
            },
        )
    )

    prev_state = copy.deepcopy(cur_state)
    steps = _set_step(_set_step(steps, "audit", "done"), "risk", "running")
    cur_state = {**prev_state, "steps": steps, "audit": audit_result.model_dump()}
    yield emitter.encode_sse(emitter.state_delta(compute_json_patch(prev_state, cur_state)))
    yield emitter.encode_sse(
        emitter.a2ui_custom_event(
            build_update_data_model(
                SURFACE_ID,
                [
                    {"path": "/steps", "value": steps},
                    {"path": "/audit", "value": audit_result.model_dump()},
                ],
            )
        )
    )
    yield emitter.encode_sse(
        emitter.a2ui_custom_event(
            build_update_components(
                SURFACE_ID,
                [
                    {
                        "id": "workbench-root",
                        "component": "SurfaceGrid",
                        "children": ["step-progress", "compliance-checklist"],
                        "props": {"columns": 1, "gap": "lg"},
                    },
                    {
                        "id": "compliance-checklist",
                        "component": "ComplianceChecklist",
                        "props": {
                            "title": "Methodology & Capping Audit",
                            "methodologyName": basket.methodology.name,
                            "audit": {"@path": "/audit"},
                        },
                    },
                ],
            )
        )
    )

    # --- Tool 3: compute_risk_concentration ---
    tc3 = f"{emitter.run_id}-tc-risk"
    yield emitter.encode_sse(emitter.tool_call_start(tc3, "compute_risk_concentration"))
    yield emitter.encode_sse(emitter.tool_call_args(tc3, {"index_id": basket.id}))
    await _pause(req.stream_delay_ms)

    steps = _set_step(_set_step(steps, "risk", "done"), "render", "done")
    full_state = _build_state_snapshot(session, steps)

    yield emitter.encode_sse(emitter.tool_call_end(tc3))
    yield emitter.encode_sse(
        emitter.tool_call_result(
            tc3,
            "compute_risk_concentration",
            {
                "hhi_score": full_state["risk"]["hhi_score"],
                "concentration_label": full_state["risk"]["concentration_label"],
            },
        )
    )

    yield emitter.encode_sse(emitter.state_delta(compute_json_patch(cur_state, full_state)))
    yield emitter.encode_sse(
        emitter.a2ui_custom_event(
            build_update_data_model(SURFACE_ID, _full_surface_updates(full_state))
        )
    )
    yield emitter.encode_sse(
        emitter.a2ui_custom_event(
            build_update_components(SURFACE_ID, _full_workbench_components(basket))
        )
    )

    yield emitter.encode_sse(
        emitter.run_finished(
            {
                "surfaceId": SURFACE_ID,
                "threadId": thread_id,
                "index_id": basket.id,
                "breach_count": audit_result.breach_count,
            }
        )
    )


async def stream_agent_action(req: AgentActionRequest) -> AsyncIterator[str]:
    """Handle bi-directional UI actions and NL prompts via AG-UI SSE + STATE_DELTA."""
    emitter = AGUIEventEmitter(thread_id=req.thread_id)
    yield emitter.encode_sse(
        emitter.run_started(
            {
                "threadId": req.thread_id,
                "surfaceId": req.surface_id,
                "function": req.function,
                "args": req.args,
            }
        )
    )

    try:
        session = session_store.get_or_create(req.thread_id, req.index_id)
    except KeyError as exc:
        yield emitter.encode_sse(emitter.run_error(str(exc), code="INDEX_NOT_FOUND"))
        return

    steps_done = [
        {"id": "load", "label": "Loading Index Basket", "status": "done"},
        {"id": "audit", "label": "Auditing Methodology Caps", "status": "done"},
        {"id": "risk", "label": "Computing Concentration & Drawdown", "status": "done"},
        {"id": "render", "label": "Preparing Review Dashboard", "status": "done"},
    ]
    before_state = _build_state_snapshot(session, steps_done)

    fn_name = req.function
    fn_args = dict(req.args)
    session.last_assistant_note = ""

    # Optional NL prompt routing (Gemini if configured, else deterministic fallback)
    if fn_name == "run_prompt":
        prompt_text = str(fn_args.get("prompt", "")).strip()
        if not prompt_text:
            yield emitter.encode_sse(emitter.run_error("Prompt cannot be empty.", code="EMPTY_PROMPT"))
            return
        intent = await route_analyst_prompt(
            prompt_text,
            session.working_basket.id,
            thread_id=req.thread_id,
        )
        fn_name = intent.function
        fn_args = dict(intent.args)
        session.last_assistant_note = intent.explanation

    tc_id = f"{emitter.run_id}-tc-action"
    yield emitter.encode_sse(emitter.tool_call_start(tc_id, fn_name))
    yield emitter.encode_sse(emitter.tool_call_args(tc_id, fn_args))
    await _pause(req.stream_delay_ms)

    try:
        if fn_name == "auto_trim_to_cap":
            basket = session.working_basket
            before_hash = compute_basket_hash(basket)
            max_stock = (
                float(fn_args["max_stock_weight"])
                if fn_args.get("max_stock_weight") is not None
                else basket.methodology.max_stock_weight
            )
            max_sector = (
                float(fn_args["max_sector_weight"])
                if fn_args.get("max_sector_weight") is not None
                else basket.methodology.max_sector_weight
            )
            trim_result = auto_trim_to_cap(
                index_id=basket.id,
                constituents=basket.constituents,
                rules=basket.methodology,
                max_stock_weight=max_stock,
                max_sector_weight=max_sector,
            )
            basket.methodology.max_stock_weight = max_stock
            basket.methodology.max_sector_weight = max_sector
            basket.constituents = trim_result.adjusted_constituents
            after_hash = compute_basket_hash(basket)

            session.last_rebalance = calculate_rebalance_diff(
                session.baseline_basket,
                RebalanceSimulationRequest(
                    max_stock_weight=max_stock,
                    max_sector_weight=max_sector,
                    min_market_cap_cr=basket.methodology.min_market_cap_cr,
                    add_buffer_pct=basket.methodology.add_buffer_pct,
                    excluded_sectors=session.excluded_sectors,
                    include_candidates=False,
                    apply_capping=True,
                ),
            )
            summary = (
                f"Auto-trimmed {trim_result.breaches_before} breach(es) to "
                f"{trim_result.breaches_after} remaining "
                f"(stock cap {max_stock:.1f}%, sector cap {max_sector:.1f}%, "
                f"turnover {trim_result.one_way_turnover_pct:.2f}%)."
            )
            session.pending_approval = PendingApproval(
                id=session.next_entry_id("pend"),
                action_type="auto_trim_to_cap",
                title="Pending Committee Sign-Off: Weight Capping Applied",
                summary=summary,
                before_hash=before_hash,
                after_hash=after_hash,
                created_at=datetime.now(UTC).isoformat(),
            )
            if not session.last_assistant_note:
                session.last_assistant_note = summary
            tool_result = {
                "breaches_before": trim_result.breaches_before,
                "breaches_after": trim_result.breaches_after,
                "one_way_turnover_pct": trim_result.one_way_turnover_pct,
            }

        elif fn_name == "simulate_rebalance":
            basket = session.working_basket
            if fn_args.get("max_stock_weight") is not None:
                basket.methodology.max_stock_weight = float(fn_args["max_stock_weight"])
            if fn_args.get("max_sector_weight") is not None:
                basket.methodology.max_sector_weight = float(fn_args["max_sector_weight"])
            if fn_args.get("min_market_cap_cr") is not None:
                basket.methodology.min_market_cap_cr = float(fn_args["min_market_cap_cr"])
            if fn_args.get("add_buffer_pct") is not None:
                basket.methodology.add_buffer_pct = float(fn_args["add_buffer_pct"])
            if "excluded_sectors" in fn_args and fn_args["excluded_sectors"] is not None:
                session.excluded_sectors = [str(s) for s in fn_args["excluded_sectors"]]

            reb_req = RebalanceSimulationRequest(
                max_stock_weight=basket.methodology.max_stock_weight,
                max_sector_weight=basket.methodology.max_sector_weight,
                min_market_cap_cr=basket.methodology.min_market_cap_cr,
                add_buffer_pct=basket.methodology.add_buffer_pct,
                excluded_sectors=session.excluded_sectors,
                include_candidates=bool(fn_args.get("include_candidates", True)),
                apply_capping=bool(fn_args.get("apply_capping", True)),
            )
            rebalance = calculate_rebalance_diff(session.baseline_basket, reb_req)
            session.last_rebalance = rebalance
            if not session.last_assistant_note:
                session.last_assistant_note = (
                    f"Rebalance simulation complete: {rebalance.additions_count} additions, "
                    f"{rebalance.deletions_count} deletions, "
                    f"{rebalance.one_way_turnover_pct:.2f}% one-way turnover."
                )
            tool_result = {
                "additions_count": rebalance.additions_count,
                "deletions_count": rebalance.deletions_count,
                "one_way_turnover_pct": rebalance.one_way_turnover_pct,
            }

        elif fn_name == "preview_corporate_action":
            action_id = str(fn_args.get("action_id", ""))
            action = get_corporate_action(action_id)
            preview = apply_corporate_action(session.working_basket, action)
            session.last_corporate_action = action
            session.last_divisor_preview = preview
            if not session.last_assistant_note:
                session.last_assistant_note = preview.summary
            tool_result = {
                "action_id": action.id,
                "divisor_before": preview.divisor_before,
                "divisor_after": preview.divisor_after,
                "continuity_delta": preview.continuity_delta,
            }

        elif fn_name == "apply_corporate_action":
            action_id = str(
                fn_args.get("action_id")
                or (session.last_corporate_action.id if session.last_corporate_action else "")
            )
            action = get_corporate_action(action_id)
            if action.id in session.applied_corporate_actions:
                raise ValueError(f"Corporate action '{action.title}' has already been applied.")
            before_hash = compute_basket_hash(session.working_basket)
            preview = apply_corporate_action(session.working_basket, action)

            # Apply adjusted prices, float shares, and remove merged target
            adj_map = {a.ticker: a for a in preview.affected_constituents}
            new_constituents = []
            for c in session.working_basket.constituents:
                adj = adj_map.get(c.ticker)
                if adj and adj.action == "removed":
                    continue
                if adj and adj.action == "adjusted":
                    new_constituents.append(
                        c.model_copy(
                            update={
                                "price": adj.price_after or c.price,
                                "float_shares_mn": adj.float_shares_mn_after or c.float_shares_mn,
                                "free_float_mcap_cr": adj.ff_mcap_cr_after,
                                "weight": adj.weight_after_pct,
                            }
                        )
                    )
                else:
                    ff_mcap = (c.price * c.float_shares_mn) / 10.0
                    new_constituents.append(
                        c.model_copy(
                            update={
                                "free_float_mcap_cr": round(ff_mcap, 2),
                                "weight": round((ff_mcap / preview.total_ff_mcap_after_cr) * 100.0, 4),
                            }
                        )
                    )
            session.working_basket.constituents = new_constituents
            session.working_basket.divisor = preview.divisor_after
            session.working_basket.total_free_float_mcap_cr = preview.total_ff_mcap_after_cr
            session.applied_corporate_actions.append(action.id)
            session.last_divisor_preview = preview
            after_hash = compute_basket_hash(session.working_basket)

            session.pending_approval = PendingApproval(
                id=session.next_entry_id("pend"),
                action_type="apply_corporate_action",
                title=f"Pending Committee Sign-Off: {action.title}",
                summary=preview.summary,
                before_hash=before_hash,
                after_hash=after_hash,
                created_at=datetime.now(UTC).isoformat(),
            )
            session.last_assistant_note = f"Applied corporate action: {action.title}."
            tool_result = {
                "action_id": action.id,
                "divisor_after": preview.divisor_after,
            }

        elif fn_name == "submit_approval_decision":
            decision = str(fn_args.get("decision", "APPROVED")).upper()
            if decision not in {"APPROVED", "REJECTED"}:
                raise ValueError("Decision must be APPROVED or REJECTED.")
            note = str(fn_args.get("reviewer_note", ""))
            current_hash = compute_basket_hash(session.working_basket)

            if session.pending_approval:
                pend = session.pending_approval
                entry = session.record_log(
                    decision=decision,
                    action_type=pend.action_type,
                    summary=pend.summary,
                    reviewer_note=note,
                    before_hash=pend.before_hash,
                    after_hash=pend.after_hash,
                )
                session.pending_approval = None
            else:
                entry = session.record_log(
                    decision=decision,
                    action_type="committee_review",
                    summary=f"Basket review sign-off for {session.working_basket.name}.",
                    reviewer_note=note,
                    before_hash=compute_basket_hash(session.baseline_basket),
                    after_hash=current_hash,
                )

            session.last_assistant_note = f"Decision recorded: {entry.decision}."
            tool_result = entry.to_dict()

        elif fn_name == "generate_commentary":
            audit_now = audit_index_compliance(
                session.working_basket.id,
                session.working_basket.constituents,
                session.working_basket.methodology,
            )
            risk_now = calculate_risk_metrics(
                session.working_basket.id,
                session.working_basket.constituents,
            )
            facts = {
                "index_name": session.working_basket.name,
                "methodology": session.working_basket.methodology.name,
                "overall_status": audit_now.overall_status,
                "breaches_initial": session.breaches_initial,
                "breaches_remaining": audit_now.breach_count,
                "warn_count": audit_now.warn_count,
                "pass_count": audit_now.pass_count,
                "hhi_score": risk_now.hhi_score,
                "concentration_label": risk_now.concentration_label,
                "top_5_weight_pct": risk_now.top_5_weight_pct,
                "top_10_weight_pct": risk_now.top_10_weight_pct,
                "one_way_turnover_pct": (
                    session.last_rebalance.one_way_turnover_pct
                    if session.last_rebalance
                    else 0.0
                ),
                "applied_corporate_actions": session.applied_corporate_actions,
                "approval_count": len(session.approval_log),
            }
            commentary = await generate_executive_commentary(facts, thread_id=req.thread_id)
            session.executive_commentary = commentary
            session.last_assistant_note = f"Executive summary ready ({commentary['source_label']})."
            tool_result = commentary

        elif fn_name == "reset_session":
            session = session_store.create_or_reset(req.thread_id, req.index_id)
            session.breaches_initial = audit_index_compliance(
                session.working_basket.id,
                session.working_basket.constituents,
                session.working_basket.methodology,
            ).breach_count
            session.last_assistant_note = "Reset basket to baseline dataset."
            tool_result = {"index_id": req.index_id, "reset": True}

        else:
            raise ValueError(f"Unsupported action function: {fn_name}")

    except (KeyError, ValueError) as exc:
        yield emitter.encode_sse(emitter.tool_call_end(tc_id))
        yield emitter.encode_sse(emitter.run_error(str(exc), code="ACTION_FAILED"))
        return

    yield emitter.encode_sse(emitter.tool_call_end(tc_id))
    yield emitter.encode_sse(emitter.tool_call_result(tc_id, fn_name, tool_result))

    after_state = _build_state_snapshot(session, steps_done)
    yield emitter.encode_sse(emitter.state_delta(compute_json_patch(before_state, after_state)))
    yield emitter.encode_sse(
        emitter.a2ui_custom_event(
            build_update_data_model(req.surface_id, _full_surface_updates(after_state))
        )
    )
    yield emitter.encode_sse(
        emitter.run_finished(
            {
                "surfaceId": req.surface_id,
                "threadId": req.thread_id,
                "function": fn_name,
                "result": tool_result,
            }
        )
    )
