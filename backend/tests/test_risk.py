"""Unit tests for HHI concentration, top-N weights, volatility, and max drawdown."""

from app.data_loader import get_index, load_returns_dataset
from app.engine.risk import (
    calculate_drawdown_metrics,
    calculate_hhi,
    calculate_risk_metrics,
)
from app.models import ReturnPoint


def test_hhi_equal_weight_matches_theory():
    weights = [10.0] * 10
    hhi = calculate_hhi(weights)
    assert abs(hhi - 1000.0) < 1e-9


def test_drawdown_exact_on_synthetic_series():
    # +10% (110), -20% (88), -10% (79.2), +25% (99) -> peak=110, trough=79.2 -> DD=-28.0%
    returns = [
        ReturnPoint(date="2026-01-01", return_pct=10.0),
        ReturnPoint(date="2026-01-08", return_pct=-20.0),
        ReturnPoint(date="2026-01-15", return_pct=-10.0),
        ReturnPoint(date="2026-01-22", return_pct=25.0),
    ]
    cum_ret, _, ann_vol, _, max_dd, peak_dt, trough_dt, curve = calculate_drawdown_metrics(
        returns, periods_per_year=52, starting_level=100.0
    )
    assert abs(cum_ret - (-1.0)) < 1e-4
    assert abs(max_dd - (-28.0)) < 1e-4
    assert peak_dt == "2026-01-01"
    assert trough_dt == "2026-01-15"
    assert ann_vol > 0
    assert len(curve) == 4


def test_index_risk_metrics_with_cached_returns():
    idx = get_index("apex-india-largecap-30")
    periods_per_year, series_map = load_returns_dataset()
    result = calculate_risk_metrics(
        idx.id,
        idx.constituents,
        returns=series_map[idx.id],
        periods_per_year=periods_per_year,
        starting_level=idx.index_level,
    )

    assert result.top_10_weight_pct >= result.top_5_weight_pct
    assert result.effective_n > 1.0
    assert result.max_drawdown_pct is not None and result.max_drawdown_pct < 0
    assert result.annualized_volatility_pct is not None and result.annualized_volatility_pct > 0
    assert len(result.equity_curve) == 52
