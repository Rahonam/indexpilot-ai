"""Concentration (HHI, top-N) and historical drawdown/volatility stress-test engine."""

from __future__ import annotations

import math
from collections import defaultdict
from typing import Literal

from app.models import (
    Constituent,
    EquityCurvePoint,
    ReturnPoint,
    RiskMetricsResult,
    SectorWeight,
)


def calculate_hhi(weights_pct: list[float]) -> float:
    """Calculate Herfindahl-Hirschman Index on the 0-10,000 scale using percentage weights."""
    return sum(w * w for w in weights_pct)


def classify_hhi(hhi: float) -> Literal["Diversified", "Moderate", "Concentrated"]:
    if hhi < 1000.0:
        return "Diversified"
    if hhi <= 1800.0:
        return "Moderate"
    return "Concentrated"


def calculate_drawdown_metrics(
    returns: list[ReturnPoint],
    periods_per_year: int = 52,
    starting_level: float = 100.0,
) -> tuple[float, float, float, float, float, str, str, list[EquityCurvePoint]]:
    """Compute cumulative/annualized return, volatility, Sharpe-like ratio, and max drawdown."""
    if not returns:
        raise ValueError("Return series must not be empty.")

    r_dec = [pt.return_pct / 100.0 for pt in returns]
    level = starting_level
    peak = starting_level
    peak_date = returns[0].date
    max_dd = 0.0
    max_dd_peak_date = returns[0].date
    max_dd_trough_date = returns[0].date
    curve: list[EquityCurvePoint] = []

    for pt, r in zip(returns, r_dec, strict=True):
        level *= 1.0 + r
        if level > peak:
            peak = level
            peak_date = pt.date
        dd = ((level - peak) / peak) * 100.0
        if dd < max_dd:
            max_dd = dd
            max_dd_peak_date = peak_date
            max_dd_trough_date = pt.date
        curve.append(
            EquityCurvePoint(
                date=pt.date,
                level=round(level, 2),
                drawdown_pct=round(dd, 4),
            )
        )

    n = len(r_dec)
    cumulative_return = ((level / starting_level) - 1.0) * 100.0
    annualized_return = (((level / starting_level) ** (periods_per_year / n)) - 1.0) * 100.0

    if n > 1:
        mean_r = sum(r_dec) / n
        variance = sum((x - mean_r) ** 2 for x in r_dec) / (n - 1)
        std_r = math.sqrt(variance)
    else:
        std_r = 0.0

    annualized_vol = std_r * math.sqrt(periods_per_year) * 100.0
    return_to_vol = (annualized_return / annualized_vol) if annualized_vol > 0 else 0.0

    return (
        round(cumulative_return, 4),
        round(annualized_return, 4),
        round(annualized_vol, 4),
        round(return_to_vol, 4),
        round(max_dd, 4),
        max_dd_peak_date,
        max_dd_trough_date,
        curve,
    )


def calculate_risk_metrics(
    index_id: str,
    constituents: list[Constituent],
    returns: list[ReturnPoint] | None = None,
    periods_per_year: int = 52,
    starting_level: float = 100.0,
) -> RiskMetricsResult:
    """Compute concentration metrics and optional historical return/drawdown statistics."""
    sorted_weights = sorted((c.weight for c in constituents), reverse=True)
    hhi = calculate_hhi(sorted_weights)
    effective_n = (10000.0 / hhi) if hhi > 0 else 0.0
    top_5 = sum(sorted_weights[:5])
    top_10 = sum(sorted_weights[:10])

    sector_totals: dict[str, float] = defaultdict(float)
    sector_counts: dict[str, int] = defaultdict(int)
    for c in constituents:
        sector_totals[c.sector] += c.weight
        sector_counts[c.sector] += 1

    sector_breakdown = [
        SectorWeight(
            sector=sec,
            weight_pct=round(wt, 4),
            constituent_count=sector_counts[sec],
        )
        for sec, wt in sorted(sector_totals.items(), key=lambda kv: kv[1], reverse=True)
    ]

    result = RiskMetricsResult(
        index_id=index_id,
        constituent_count=len(constituents),
        hhi_score=round(hhi, 2),
        concentration_label=classify_hhi(hhi),
        effective_n=round(effective_n, 2),
        top_5_weight_pct=round(top_5, 4),
        top_10_weight_pct=round(top_10, 4),
        sector_breakdown=sector_breakdown,
    )

    if returns:
        (
            cum_ret,
            ann_ret,
            ann_vol,
            ret_vol_ratio,
            max_dd,
            peak_dt,
            trough_dt,
            curve,
        ) = calculate_drawdown_metrics(
            returns,
            periods_per_year=periods_per_year,
            starting_level=starting_level,
        )
        result = result.model_copy(
            update={
                "cumulative_return_pct": cum_ret,
                "annualized_return_pct": ann_ret,
                "annualized_volatility_pct": ann_vol,
                "return_to_vol_ratio": ret_vol_ratio,
                "max_drawdown_pct": max_dd,
                "peak_date": peak_dt,
                "trough_date": trough_dt,
                "equity_curve": curve,
            }
        )

    return result
