"""IndexPilot AI — FastAPI backend (Phase 1: Deterministic Quant Engine)."""

from __future__ import annotations

from typing import Any

from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, PlainTextResponse, StreamingResponse
from pydantic import BaseModel

from app.a2ui_validator import load_catalog_schema
from app.data_loader import (
    get_corporate_action,
    get_index,
    load_corporate_actions,
    load_indices,
    load_returns_dataset,
)
from app.engine.capping import audit_index_compliance, auto_trim_to_cap
from app.engine.divisor import apply_corporate_action
from app.engine.rebalance import calculate_rebalance_diff
from app.engine.risk import calculate_risk_metrics
from app.llm.base import (
    PROVIDER_PRESETS,
    LLMConfigError,
    LLMConfigPublic,
    LLMTestResult,
    ProviderType,
)
from app.llm.registry import llm_registry, normalize_config
from app.memo_exporter import build_committee_memo_json, build_committee_memo_markdown
from app.models import (
    AutoTrimRequest,
    CappingResult,
    ComplianceAuditResult,
    CorporateActionEvent,
    DivisorAdjustmentResult,
    IndexBasket,
    IndexSummary,
    RebalanceDiffResult,
    RebalanceSimulationRequest,
    RiskMetricsResult,
)
from app.session_store import session_store
from app.stream_builder import (
    AgentActionRequest,
    AgentStreamRequest,
    stream_agent_action,
    stream_governance_audit,
)

app = FastAPI(
    title="IndexPilot AI API",
    version="0.4.0",
    description=(
        "Deterministic Python quant engine plus A2UI v1.0 schema validation, "
        "AG-UI bi-directional SSE streaming, BYOM AI provider support (Ollama, OpenAI-compatible, "
        "Gemini, Anthropic), human-in-the-loop approvals, and committee memo export."
    ),
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:3000", "http://127.0.0.1:3000"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/health", tags=["System"])
def health_check() -> dict[str, str]:
    return {"status": "ok", "phase": "4", "service": "indexpilot-backend"}


class AIConfigUpdateRequest(BaseModel):
    provider: ProviderType
    base_url: str | None = None
    model: str | None = None
    api_key: str | None = None
    keep_existing_key: bool = False
    thread_id: str | None = None


@app.get("/api/ai/presets", tags=["AI Provider"])
def list_ai_presets() -> list[dict[str, Any]]:
    """Return preset metadata for supported local and cloud AI providers."""
    return list(PROVIDER_PRESETS.values())


@app.get("/api/ai/config", response_model=LLMConfigPublic, tags=["AI Provider"])
def get_ai_config(thread_id: str | None = None) -> LLMConfigPublic:
    """Return the active AI provider config with secrets masked."""
    return llm_registry.get_public(thread_id)


@app.post("/api/ai/config", response_model=LLMConfigPublic, tags=["AI Provider"])
def set_ai_config(body: AIConfigUpdateRequest) -> LLMConfigPublic:
    """Set an in-memory AI provider override (never persisted to disk or logs)."""
    api_key = body.api_key
    if not api_key and body.keep_existing_key:
        current, _ = llm_registry.resolve(body.thread_id)
        if current.provider == body.provider:
            api_key = current.api_key
    try:
        cfg = normalize_config(
            provider=body.provider,
            base_url=body.base_url,
            model=body.model,
            api_key=api_key,
        )
    except LLMConfigError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return llm_registry.set_config(cfg, thread_id=body.thread_id)


@app.delete("/api/ai/config", response_model=LLMConfigPublic, tags=["AI Provider"])
def reset_ai_config(thread_id: str | None = None) -> LLMConfigPublic:
    """Clear in-memory AI provider override and revert to env default or offline mode."""
    return llm_registry.clear(thread_id)


@app.post("/api/ai/test", response_model=LLMTestResult, tags=["AI Provider"])
async def test_ai_connection(body: AIConfigUpdateRequest | None = None) -> LLMTestResult:
    """Test reachability and discover available models for a draft or active AI provider."""
    if body is None:
        cfg, _ = llm_registry.resolve()
        return await llm_registry.test_config(cfg)

    api_key = body.api_key
    if not api_key and body.keep_existing_key:
        current, _ = llm_registry.resolve(body.thread_id)
        if current.provider == body.provider:
            api_key = current.api_key
    try:
        cfg = normalize_config(
            provider=body.provider,
            base_url=body.base_url,
            model=body.model,
            api_key=api_key,
        )
    except LLMConfigError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return await llm_registry.test_config(cfg)


@app.get("/api/catalog", tags=["Protocol"])
def get_catalog() -> dict[str, Any]:
    """Serve the single-source-of-truth A2UI v1.0 catalog JSON schema."""
    return load_catalog_schema()


@app.post("/api/agent/stream", tags=["Protocol"])
async def stream_agent(body: AgentStreamRequest) -> StreamingResponse:
    """Stream ordered AG-UI SSE events carrying validated A2UI v1.0 surfaces."""
    return StreamingResponse(
        stream_governance_audit(body),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )


@app.post("/api/agent/action", tags=["Protocol"])
async def dispatch_agent_action(body: AgentActionRequest) -> StreamingResponse:
    """Dispatch a bi-directional catalog action or analyst prompt over AG-UI SSE."""
    return StreamingResponse(
        stream_agent_action(body),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )


@app.get("/api/sessions/{thread_id}/memo", tags=["Governance"])
def export_committee_memo(
    thread_id: str,
    format: str = Query("md", pattern="^(md|json)$"),
):
    """Export the session's Committee Review Pack as downloadable Markdown or JSON."""
    try:
        session = session_store.get(thread_id)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc

    index_id = session.working_basket.id
    if format == "json":
        payload = build_committee_memo_json(session)
        return JSONResponse(
            content=payload,
            headers={
                "Content-Disposition": f'attachment; filename="{index_id}-committee-memo.json"'
            },
        )
    markdown = build_committee_memo_markdown(session)
    return PlainTextResponse(
        content=markdown,
        media_type="text/markdown; charset=utf-8",
        headers={
            "Content-Disposition": f'attachment; filename="{index_id}-committee-memo.md"'
        },
    )


@app.get("/api/indices", response_model=list[IndexSummary], tags=["Indices"])
def list_indices() -> list[IndexSummary]:
    indices = load_indices().values()
    return [
        IndexSummary(
            id=idx.id,
            name=idx.name,
            description=idx.description,
            currency=idx.currency,
            as_of_date=idx.as_of_date,
            index_level=idx.index_level,
            divisor=idx.divisor,
            constituent_count=len(idx.constituents),
            methodology=idx.methodology,
        )
        for idx in indices
    ]


@app.get("/api/indices/{index_id}", response_model=IndexBasket, tags=["Indices"])
def read_index(index_id: str) -> IndexBasket:
    try:
        return get_index(index_id)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@app.get("/api/indices/{index_id}/audit", response_model=ComplianceAuditResult, tags=["Capping"])
def audit_index(
    index_id: str,
    max_stock_weight: float | None = None,
    max_sector_weight: float | None = None,
) -> ComplianceAuditResult:
    try:
        idx = get_index(index_id)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc

    rules = idx.methodology.model_copy()
    if max_stock_weight is not None:
        rules.max_stock_weight = max_stock_weight
    if max_sector_weight is not None:
        rules.max_sector_weight = max_sector_weight
    return audit_index_compliance(idx.id, idx.constituents, rules)


@app.post("/api/indices/{index_id}/auto-trim", response_model=CappingResult, tags=["Capping"])
def trim_index(index_id: str, body: AutoTrimRequest | None = None) -> CappingResult:
    try:
        idx = get_index(index_id)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc

    req = body or AutoTrimRequest()
    try:
        return auto_trim_to_cap(
            index_id=idx.id,
            constituents=idx.constituents,
            rules=idx.methodology,
            max_stock_weight=req.max_stock_weight,
            max_sector_weight=req.max_sector_weight,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.post(
    "/api/indices/{index_id}/rebalance",
    response_model=RebalanceDiffResult,
    tags=["Rebalance"],
)
def simulate_rebalance(
    index_id: str,
    body: RebalanceSimulationRequest | None = None,
) -> RebalanceDiffResult:
    try:
        idx = get_index(index_id)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc

    try:
        return calculate_rebalance_diff(idx, body)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.get(
    "/api/corporate-actions",
    response_model=list[CorporateActionEvent],
    tags=["Corporate Actions"],
)
def list_corporate_actions(index_id: str | None = None) -> list[CorporateActionEvent]:
    actions = list(load_corporate_actions().values())
    if index_id:
        actions = [a for a in actions if a.index_id == index_id]
    return actions


@app.post(
    "/api/corporate-actions/{action_id}/preview",
    response_model=DivisorAdjustmentResult,
    tags=["Corporate Actions"],
)
def preview_corporate_action(action_id: str) -> DivisorAdjustmentResult:
    try:
        action = get_corporate_action(action_id)
        idx = get_index(action.index_id)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc

    try:
        return apply_corporate_action(idx, action)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.get("/api/indices/{index_id}/risk", response_model=RiskMetricsResult, tags=["Risk"])
def get_index_risk(index_id: str) -> RiskMetricsResult:
    try:
        idx = get_index(index_id)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc

    periods_per_year, all_series = load_returns_dataset()
    returns = all_series.get(idx.id)
    return calculate_risk_metrics(
        index_id=idx.id,
        constituents=idx.constituents,
        returns=returns,
        periods_per_year=periods_per_year,
        starting_level=idx.index_level,
    )
