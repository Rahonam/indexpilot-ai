"""Rebalance what-if simulator and diff calculator."""

from __future__ import annotations

from app.engine.capping import redistribute_weights
from app.models import (
    DiffAction,
    IndexBasket,
    RebalanceDiffResult,
    RebalanceDiffRow,
    RebalanceSimulationRequest,
)


def calculate_rebalance_diff(
    index: IndexBasket,
    request: RebalanceSimulationRequest | None = None,
) -> RebalanceDiffResult:
    """Compare current constituents against a rule-filtered proposed basket.

    One-way turnover follows the institutional standard:
        turnover = 0.5 * sum(|proposed_weight - current_weight|)
    """
    req = request or RebalanceSimulationRequest()
    min_mcap = (
        req.min_market_cap_cr
        if req.min_market_cap_cr is not None
        else index.methodology.min_market_cap_cr
    )
    add_buffer = (
        req.add_buffer_pct
        if req.add_buffer_pct is not None
        else index.methodology.add_buffer_pct
    )
    max_stock_cap = (
        req.max_stock_weight
        if req.max_stock_weight is not None
        else index.methodology.max_stock_weight
    )
    max_sector_cap = (
        req.max_sector_weight
        if req.max_sector_weight is not None
        else index.methodology.max_sector_weight
    )
    excluded_norm = {s.strip().lower() for s in req.excluded_sectors if s.strip()}

    # Hysteresis buffer: existing constituents survive down to min_mcap * (1 - buffer)
    retention_floor = min_mcap * (1.0 - add_buffer / 100.0)

    current_map = {c.ticker: c for c in index.constituents}
    meta_map: dict[str, tuple[str, str, float, float]] = {}
    # ticker -> (name, sector, market_cap_cr, free_float_mcap_cr)

    proposed_pool: dict[str, float] = {}
    proposed_sectors: dict[str, str] = {}

    for c in index.constituents:
        meta_map[c.ticker] = (c.name, c.sector, c.market_cap_cr, c.free_float_mcap_cr)
        if c.sector.lower() in excluded_norm:
            continue
        if c.market_cap_cr < retention_floor:
            continue
        proposed_pool[c.ticker] = c.free_float_mcap_cr
        proposed_sectors[c.ticker] = c.sector

    if req.include_candidates:
        for cand in index.candidate_pool:
            if cand.ticker in current_map:
                continue
            meta_map[cand.ticker] = (
                cand.name,
                cand.sector,
                cand.market_cap_cr,
                cand.free_float_mcap_cr,
            )
            if cand.sector.lower() in excluded_norm:
                continue
            if cand.market_cap_cr < min_mcap:
                continue
            proposed_pool[cand.ticker] = cand.free_float_mcap_cr
            proposed_sectors[cand.ticker] = cand.sector

    if not proposed_pool:
        raise ValueError("Rebalance filters eliminated every constituent.")

    # Normalize proposed weights by free-float market cap
    total_ff = sum(proposed_pool.values())
    raw_proposed_weights = {t: (ff / total_ff) * 100.0 for t, ff in proposed_pool.items()}

    if req.apply_capping:
        proposed_weights, _, _ = redistribute_weights(
            raw_proposed_weights,
            proposed_sectors,
            max_stock_weight=max_stock_cap,
            max_sector_weight=max_sector_cap,
        )
    else:
        proposed_weights = {t: round(w, 4) for t, w in raw_proposed_weights.items()}

    all_tickers = sorted(set(current_map.keys()) | set(proposed_weights.keys()))
    rows: list[RebalanceDiffRow] = []
    additions = deletions = modified = unchanged = 0
    abs_delta_sum = 0.0

    for ticker in all_tickers:
        name, sector, mcap, _ = meta_map[ticker]
        cur_w = round(current_map[ticker].weight, 4) if ticker in current_map else 0.0
        prop_w = round(proposed_weights.get(ticker, 0.0), 4)
        delta_pct = round(prop_w - cur_w, 4)
        delta_bps = round(delta_pct * 100.0, 1)
        abs_delta_sum += abs(delta_pct)

        status: DiffAction
        if ticker not in current_map and prop_w > 0:
            status = "ADD"
            additions += 1
        elif ticker in current_map and prop_w == 0:
            status = "DROP"
            deletions += 1
        elif abs(delta_bps) < 0.5:
            status = "UNCHANGED"
            unchanged += 1
        elif delta_pct > 0:
            status = "INCREASE"
            modified += 1
        else:
            status = "DECREASE"
            modified += 1

        rows.append(
            RebalanceDiffRow(
                ticker=ticker,
                name=name,
                sector=sector,
                status=status,
                current_weight=cur_w,
                proposed_weight=prop_w,
                weight_delta_pct=delta_pct,
                weight_delta_bps=delta_bps,
                market_cap_cr=mcap,
            )
        )

    # Sort: ADD & DROP first, then largest absolute delta
    priority = {"ADD": 0, "DROP": 1, "INCREASE": 2, "DECREASE": 3, "UNCHANGED": 4}
    rows.sort(key=lambda r: (priority[r.status], -abs(r.weight_delta_bps), r.ticker))

    return RebalanceDiffResult(
        index_id=index.id,
        additions_count=additions,
        deletions_count=deletions,
        modified_count=modified,
        unchanged_count=unchanged,
        one_way_turnover_pct=round(0.5 * abs_delta_sum, 4),
        current_constituent_count=len(current_map),
        proposed_constituent_count=len(proposed_weights),
        excluded_sectors=req.excluded_sectors,
        min_market_cap_cr=min_mcap,
        rows=rows,
    )
