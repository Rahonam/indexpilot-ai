"""Pydantic v2 domain models for IndexPilot AI."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field


class Constituent(BaseModel):
    ticker: str
    name: str
    sector: str
    weight: float = Field(..., ge=0.0, le=100.0, description="Portfolio weight in percent (0-100)")
    price: float = Field(..., gt=0.0, description="Price in index currency")
    float_shares_mn: float = Field(..., gt=0.0, description="Free-float shares in millions")
    market_cap_cr: float = Field(..., gt=0.0, description="Total market cap in INR Crore")
    free_float_mcap_cr: float = Field(..., gt=0.0, description="Free-float market cap in INR Crore")


class CandidateStock(BaseModel):
    ticker: str
    name: str
    sector: str
    price: float = Field(..., gt=0.0)
    float_shares_mn: float = Field(..., gt=0.0)
    market_cap_cr: float = Field(..., gt=0.0)
    free_float_mcap_cr: float = Field(..., gt=0.0)


class MethodologyRules(BaseModel):
    name: str = "Custom Methodology"
    max_stock_weight: float = Field(10.0, gt=0.0, le=100.0)
    max_sector_weight: float = Field(25.0, gt=0.0, le=100.0)
    min_market_cap_cr: float = Field(0.0, ge=0.0)
    rebalance_frequency: str = "Quarterly"
    add_buffer_pct: float = Field(15.0, ge=0.0, le=50.0)


class IndexBasket(BaseModel):
    id: str
    name: str
    description: str
    currency: str = "INR"
    as_of_date: str
    index_level: float = Field(..., gt=0.0)
    divisor: float = Field(..., gt=0.0)
    total_free_float_mcap_cr: float = Field(..., gt=0.0)
    methodology: MethodologyRules
    constituents: list[Constituent]
    candidate_pool: list[CandidateStock] = Field(default_factory=list)


class IndexSummary(BaseModel):
    id: str
    name: str
    description: str
    currency: str
    as_of_date: str
    index_level: float
    divisor: float
    constituent_count: int
    methodology: MethodologyRules


# --- Capping / Compliance models ---


CheckStatus = Literal["pass", "warn", "breach"]


class ComplianceCheckItem(BaseModel):
    id: str
    category: Literal["single_stock_cap", "sector_cap", "market_cap_floor", "weight_sum"]
    subject: str
    status: CheckStatus
    actual_value: float
    limit_value: float
    unit: str
    message: str
    remediation_action: str | None = None


class ComplianceAuditResult(BaseModel):
    index_id: str
    methodology_name: str
    overall_status: CheckStatus
    breach_count: int
    warn_count: int
    pass_count: int
    total_weight_pct: float
    checks: list[ComplianceCheckItem]


class AutoTrimRequest(BaseModel):
    max_stock_weight: float | None = Field(None, gt=0.0, le=100.0)
    max_sector_weight: float | None = Field(None, gt=0.0, le=100.0)


class CappingResult(BaseModel):
    index_id: str
    max_stock_weight: float
    max_sector_weight: float
    iterations: int
    converged: bool
    one_way_turnover_pct: float
    breaches_before: int
    breaches_after: int
    total_weight_after_pct: float
    adjusted_constituents: list[Constituent]
    audit_after: ComplianceAuditResult


# --- Rebalance Diff models ---


DiffAction = Literal["ADD", "DROP", "INCREASE", "DECREASE", "UNCHANGED"]


class RebalanceSimulationRequest(BaseModel):
    min_market_cap_cr: float | None = Field(None, ge=0.0)
    add_buffer_pct: float | None = Field(None, ge=0.0, le=50.0)
    excluded_sectors: list[str] = Field(default_factory=list)
    max_stock_weight: float | None = Field(None, gt=0.0, le=100.0)
    max_sector_weight: float | None = Field(None, gt=0.0, le=100.0)
    include_candidates: bool = True
    apply_capping: bool = True


class RebalanceDiffRow(BaseModel):
    ticker: str
    name: str
    sector: str
    status: DiffAction
    current_weight: float
    proposed_weight: float
    weight_delta_pct: float
    weight_delta_bps: float
    market_cap_cr: float


class RebalanceDiffResult(BaseModel):
    index_id: str
    additions_count: int
    deletions_count: int
    modified_count: int
    unchanged_count: int
    one_way_turnover_pct: float
    current_constituent_count: int
    proposed_constituent_count: int
    excluded_sectors: list[str]
    min_market_cap_cr: float
    rows: list[RebalanceDiffRow]


# --- Corporate Action & Divisor models ---


CorporateActionType = Literal["stock_split", "bonus_issue", "special_dividend", "merger"]


class CorporateActionEvent(BaseModel):
    id: str
    index_id: str
    type: CorporateActionType
    title: str
    description: str
    effective_date: str
    ticker: str
    ratio_new: float | None = None
    ratio_old: float | None = None
    dividend_per_share: float | None = None
    target_ticker: str | None = None
    replacement_share_ratio: float | None = None


class ConstituentAdjustment(BaseModel):
    ticker: str
    action: Literal["adjusted", "removed", "unchanged"]
    price_before: float
    price_after: float | None
    float_shares_mn_before: float
    float_shares_mn_after: float | None
    ff_mcap_cr_before: float
    ff_mcap_cr_after: float
    weight_before_pct: float
    weight_after_pct: float


class DivisorAdjustmentResult(BaseModel):
    action_id: str
    index_id: str
    action_type: CorporateActionType
    title: str
    index_level_before: float
    index_level_after: float
    continuity_delta: float
    total_ff_mcap_before_cr: float
    total_ff_mcap_after_cr: float
    mcap_change_cr: float
    divisor_before: float
    divisor_after: float
    divisor_change_pct: float
    summary: str
    affected_constituents: list[ConstituentAdjustment]


# --- Risk & Concentration models ---


class ReturnPoint(BaseModel):
    date: str
    return_pct: float


class EquityCurvePoint(BaseModel):
    date: str
    level: float
    drawdown_pct: float


class SectorWeight(BaseModel):
    sector: str
    weight_pct: float
    constituent_count: int


class RiskMetricsResult(BaseModel):
    index_id: str
    constituent_count: int
    hhi_score: float = Field(..., description="Herfindahl-Hirschman Index (0-10,000 scale)")
    concentration_label: Literal["Diversified", "Moderate", "Concentrated"]
    effective_n: float = Field(..., description="Effective number of equal-weighted stocks (10000 / HHI)")
    top_5_weight_pct: float
    top_10_weight_pct: float
    sector_breakdown: list[SectorWeight]
    cumulative_return_pct: float | None = None
    annualized_return_pct: float | None = None
    annualized_volatility_pct: float | None = None
    return_to_vol_ratio: float | None = None
    max_drawdown_pct: float | None = None
    peak_date: str | None = None
    trough_date: str | None = None
    equity_curve: list[EquityCurvePoint] = Field(default_factory=list)
