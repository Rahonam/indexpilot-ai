"""Unit tests for rebalance diff simulator and turnover calculations."""

import pytest

from app.data_loader import get_index
from app.engine.rebalance import calculate_rebalance_diff
from app.models import RebalanceSimulationRequest


def test_rebalance_excludes_sector_and_computes_turnover():
    idx = get_index("apex-india-largecap-30")
    result = calculate_rebalance_diff(
        idx,
        RebalanceSimulationRequest(excluded_sectors=["IT Services"], include_candidates=False),
    )

    dropped_tickers = {r.ticker for r in result.rows if r.status == "DROP"}
    assert {"INFY", "TCS", "HCLTECH", "WIPRO"}.issubset(dropped_tickers)

    prop_sum = sum(r.proposed_weight for r in result.rows)
    assert abs(prop_sum - 100.0) < 1e-2

    expected_turnover = 0.5 * sum(abs(r.proposed_weight - r.current_weight) for r in result.rows)
    assert abs(result.one_way_turnover_pct - expected_turnover) < 1e-2


def test_rebalance_adds_eligible_candidate_and_drops_small_constituent():
    idx = get_index("apex-india-largecap-30")
    result = calculate_rebalance_diff(
        idx,
        RebalanceSimulationRequest(
            min_market_cap_cr=150000.0,
            add_buffer_pct=15.0,
            include_candidates=True,
        ),
    )

    # TRENT (245k) & BEL (218k) pass 150k floor; INDUSINDBK (76.8k) does not
    added = {r.ticker for r in result.rows if r.status == "ADD"}
    assert "TRENT" in added
    assert "BEL" in added
    assert "INDUSINDBK" not in added

    # DRREDDY (105k) is below retention floor 150k * 0.85 = 127.5k
    dropped = {r.ticker for r in result.rows if r.status == "DROP"}
    assert "DRREDDY" in dropped


def test_rebalance_all_excluded_raises():
    idx = get_index("balanced-dividend-12")
    all_sectors = list({c.sector for c in idx.constituents})
    with pytest.raises(ValueError, match="eliminated every constituent"):
        calculate_rebalance_diff(
            idx,
            RebalanceSimulationRequest(excluded_sectors=all_sectors, include_candidates=False),
        )
