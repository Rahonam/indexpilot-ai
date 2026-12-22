"""Unit tests for corporate-action index divisor continuity."""

import pytest

from app.data_loader import get_corporate_action, get_index
from app.engine.divisor import apply_corporate_action


@pytest.mark.parametrize(
    "action_id",
    [
        "ca-reliance-split-2for1",
        "ca-icici-kotak-merger",
        "ca-tcs-special-dividend",
        "ca-infy-bonus-1for1",
    ],
)
def test_all_corporate_actions_preserve_index_level_continuity(action_id: str):
    action = get_corporate_action(action_id)
    idx = get_index(action.index_id)
    result = apply_corporate_action(idx, action)

    assert result.continuity_delta < 1e-6
    assert abs(result.index_level_after - result.index_level_before) < 1e-4


def test_stock_split_leaves_divisor_unchanged():
    action = get_corporate_action("ca-reliance-split-2for1")
    idx = get_index(action.index_id)
    result = apply_corporate_action(idx, action)

    assert abs(result.divisor_after - result.divisor_before) < 1e-6
    assert abs(result.mcap_change_cr) < 1e-2
    adj = result.affected_constituents[0]
    assert adj.ticker == "RELIANCE"
    assert abs(adj.price_after - adj.price_before / 2.0) < 1e-2
    assert abs(adj.float_shares_mn_after - adj.float_shares_mn_before * 2.0) < 1e-2


def test_special_dividend_reduces_divisor():
    action = get_corporate_action("ca-tcs-special-dividend")
    idx = get_index(action.index_id)
    result = apply_corporate_action(idx, action)

    assert result.mcap_change_cr < 0
    assert result.divisor_after < result.divisor_before


def test_merger_removes_target_and_adjusts_divisor():
    action = get_corporate_action("ca-icici-kotak-merger")
    idx = get_index(action.index_id)
    result = apply_corporate_action(idx, action)

    by_ticker = {a.ticker: a for a in result.affected_constituents}
    assert by_ticker["KOTAKBANK"].action == "removed"
    assert by_ticker["KOTAKBANK"].ff_mcap_cr_after == 0.0
    assert by_ticker["ICICIBANK"].action == "adjusted"
    assert by_ticker["ICICIBANK"].float_shares_mn_after > by_ticker["ICICIBANK"].float_shares_mn_before
    # 85% replacement ratio means slight aggregate float drop -> divisor decreases slightly
    assert result.divisor_after < result.divisor_before
