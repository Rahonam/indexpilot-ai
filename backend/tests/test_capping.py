"""Unit tests for capping auditor and iterative redistribution engine."""

from collections import defaultdict

import pytest

from app.data_loader import get_index
from app.engine.capping import audit_index_compliance, auto_trim_to_cap, redistribute_weights


def test_apex_detects_single_stock_and_sector_breaches():
    idx = get_index("apex-india-largecap-30")
    audit = audit_index_compliance(idx.id, idx.constituents, idx.methodology)

    assert audit.overall_status == "breach"
    assert audit.breach_count >= 2
    categories = {c.category for c in audit.checks if c.status == "breach"}
    assert "single_stock_cap" in categories
    assert "sector_cap" in categories


def test_balanced_dividend_has_zero_breaches():
    idx = get_index("balanced-dividend-12")
    audit = audit_index_compliance(idx.id, idx.constituents, idx.methodology)

    assert audit.breach_count == 0
    assert abs(audit.total_weight_pct - 100.0) < 1e-4


@pytest.mark.parametrize("index_id", ["apex-india-largecap-30", "thematic-tech-15"])
def test_auto_trim_converges_and_clears_all_breaches(index_id: str):
    idx = get_index(index_id)
    result = auto_trim_to_cap(idx.id, idx.constituents, idx.methodology)

    assert result.converged is True
    assert result.breaches_before >= 2
    assert result.breaches_after == 0
    assert abs(sum(c.weight for c in result.adjusted_constituents) - 100.0) < 1e-3

    # Verify individual stock and sector caps strictly hold
    sector_totals: dict[str, float] = defaultdict(float)
    for c in result.adjusted_constituents:
        assert c.weight <= idx.methodology.max_stock_weight + 1e-4
        sector_totals[c.sector] += c.weight
    for total in sector_totals.values():
        assert total <= idx.methodology.max_sector_weight + 1e-4

    assert result.one_way_turnover_pct > 0


def test_auto_trim_on_compliant_basket_has_near_zero_turnover():
    idx = get_index("balanced-dividend-12")
    result = auto_trim_to_cap(idx.id, idx.constituents, idx.methodology)

    assert result.converged is True
    assert result.breaches_before == 0
    assert result.breaches_after == 0
    assert result.one_way_turnover_pct < 0.01


def test_infeasible_single_stock_cap_raises():
    with pytest.raises(ValueError, match="Infeasible single-stock cap"):
        redistribute_weights(
            raw_weights={"A": 40.0, "B": 35.0, "C": 25.0},
            sectors={"A": "S1", "B": "S2", "C": "S3"},
            max_stock_weight=30.0,
            max_sector_weight=50.0,
        )


def test_infeasible_combined_sector_cap_raises():
    with pytest.raises(ValueError, match="Infeasible combined cap"):
        redistribute_weights(
            raw_weights={"A": 50.0, "B": 30.0, "C": 20.0},
            sectors={"A": "Tech", "B": "Tech", "C": "Finance"},
            max_stock_weight=60.0,
            max_sector_weight=45.0,
        )
