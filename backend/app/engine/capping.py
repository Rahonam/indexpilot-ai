"""Methodology capping auditor and iterative pro-rata weight redistribution engine."""

from __future__ import annotations

from collections import defaultdict

from app.models import (
    CappingResult,
    CheckStatus,
    ComplianceAuditResult,
    ComplianceCheckItem,
    Constituent,
    MethodologyRules,
)

TOLERANCE = 1e-6


def audit_index_compliance(
    index_id: str,
    constituents: list[Constituent],
    rules: MethodologyRules,
) -> ComplianceAuditResult:
    """Audit constituents against single-stock cap, sector cap, market-cap floor, and weight sum."""
    checks: list[ComplianceCheckItem] = []

    total_weight = sum(c.weight for c in constituents)
    weight_sum_diff = abs(total_weight - 100.0)
    checks.append(
        ComplianceCheckItem(
            id="check-weight-sum",
            category="weight_sum",
            subject="Portfolio Total Weight",
            status="pass" if weight_sum_diff <= 0.05 else "breach",
            actual_value=round(total_weight, 4),
            limit_value=100.0,
            unit="%",
            message=(
                f"Total weight sums to {total_weight:.2f}%."
                if weight_sum_diff <= 0.05
                else f"Total weight {total_weight:.2f}% deviates from 100.00%."
            ),
            remediation_action=None if weight_sum_diff <= 0.05 else "auto_trim_to_cap",
        )
    )

    # Single-stock weight cap checks (flag breaches & near-cap warnings within 0.5%)
    for c in sorted(constituents, key=lambda x: x.weight, reverse=True):
        if c.weight > rules.max_stock_weight + 1e-4:
            checks.append(
                ComplianceCheckItem(
                    id=f"check-stock-{c.ticker}",
                    category="single_stock_cap",
                    subject=f"{c.ticker} ({c.name})",
                    status="breach",
                    actual_value=round(c.weight, 4),
                    limit_value=rules.max_stock_weight,
                    unit="%",
                    message=(
                        f"{c.ticker} at {c.weight:.2f}% exceeds "
                        f"{rules.max_stock_weight:.2f}% single-stock cap "
                        f"(+{c.weight - rules.max_stock_weight:.2f}%)."
                    ),
                    remediation_action="auto_trim_to_cap",
                )
            )
        elif c.weight >= rules.max_stock_weight - 0.5:
            checks.append(
                ComplianceCheckItem(
                    id=f"check-stock-{c.ticker}",
                    category="single_stock_cap",
                    subject=f"{c.ticker} ({c.name})",
                    status="warn",
                    actual_value=round(c.weight, 4),
                    limit_value=rules.max_stock_weight,
                    unit="%",
                    message=(
                        f"{c.ticker} at {c.weight:.2f}% is within 0.50% of the "
                        f"{rules.max_stock_weight:.2f}% single-stock cap."
                    ),
                )
            )

    # Sector cap checks
    sector_weights: dict[str, float] = defaultdict(float)
    for c in constituents:
        sector_weights[c.sector] += c.weight

    for sector, weight in sorted(sector_weights.items(), key=lambda kv: kv[1], reverse=True):
        slug = sector.lower().replace(" ", "-").replace("&", "and")
        if weight > rules.max_sector_weight + 1e-4:
            checks.append(
                ComplianceCheckItem(
                    id=f"check-sector-{slug}",
                    category="sector_cap",
                    subject=f"Sector: {sector}",
                    status="breach",
                    actual_value=round(weight, 4),
                    limit_value=rules.max_sector_weight,
                    unit="%",
                    message=(
                        f"{sector} sector at {weight:.2f}% exceeds "
                        f"{rules.max_sector_weight:.2f}% sector cap "
                        f"(+{weight - rules.max_sector_weight:.2f}%)."
                    ),
                    remediation_action="auto_trim_to_cap",
                )
            )
        elif weight >= rules.max_sector_weight - 1.5:
            checks.append(
                ComplianceCheckItem(
                    id=f"check-sector-{slug}",
                    category="sector_cap",
                    subject=f"Sector: {sector}",
                    status="warn",
                    actual_value=round(weight, 4),
                    limit_value=rules.max_sector_weight,
                    unit="%",
                    message=(
                        f"{sector} sector at {weight:.2f}% is approaching the "
                        f"{rules.max_sector_weight:.2f}% sector cap."
                    ),
                )
            )

    # Market-cap floor checks (warn if below threshold so analyst decides on rebalance drop)
    if rules.min_market_cap_cr > 0:
        for c in sorted(constituents, key=lambda x: x.market_cap_cr):
            if c.market_cap_cr < rules.min_market_cap_cr:
                checks.append(
                    ComplianceCheckItem(
                        id=f"check-mcap-{c.ticker}",
                        category="market_cap_floor",
                        subject=f"{c.ticker} Market Cap",
                        status="warn",
                        actual_value=round(c.market_cap_cr, 2),
                        limit_value=rules.min_market_cap_cr,
                        unit="INR Cr",
                        message=(
                            f"{c.ticker} market cap (₹{c.market_cap_cr:,.0f} Cr) is below "
                            f"methodology floor (₹{rules.min_market_cap_cr:,.0f} Cr)."
                        ),
                        remediation_action="simulate_rebalance",
                    )
                )

    breach_count = sum(1 for item in checks if item.status == "breach")
    warn_count = sum(1 for item in checks if item.status == "warn")
    pass_count = sum(1 for item in checks if item.status == "pass")

    overall_status: CheckStatus = "pass"
    if breach_count > 0:
        overall_status = "breach"
    elif warn_count > 0:
        overall_status = "warn"

    return ComplianceAuditResult(
        index_id=index_id,
        methodology_name=rules.name,
        overall_status=overall_status,
        breach_count=breach_count,
        warn_count=warn_count,
        pass_count=pass_count,
        total_weight_pct=round(total_weight, 4),
        checks=checks,
    )


def _validate_feasibility(
    weights: dict[str, float],
    sectors: dict[str, str],
    max_stock_weight: float,
    max_sector_weight: float,
) -> None:
    if not weights:
        raise ValueError("Cannot cap an empty constituent list.")
    n = len(weights)
    if n * max_stock_weight + TOLERANCE < 100.0:
        raise ValueError(
            f"Infeasible single-stock cap: {n} constituents × {max_stock_weight:.2f}% "
            f"= {n * max_stock_weight:.2f}% < 100.00%."
        )
    sector_counts: dict[str, int] = defaultdict(int)
    for ticker in weights:
        sector_counts[sectors[ticker]] += 1
    max_feasible_total = sum(
        min(max_sector_weight, count * max_stock_weight)
        for count in sector_counts.values()
    )
    if max_feasible_total + TOLERANCE < 100.0:
        raise ValueError(
            f"Infeasible combined cap constraints: maximum achievable weight is "
            f"{max_feasible_total:.2f}% < 100.00%."
        )


def _redistribute_excess(
    weights: dict[str, float],
    sectors: dict[str, str],
    excess: float,
    max_stock_weight: float,
    max_sector_weight: float,
    blocked_sectors: set[str] | None = None,
) -> None:
    """Distribute `excess` weight pro-rata among stocks with both stock and sector headroom."""
    remaining = excess
    blocked = blocked_sectors or set()

    for _ in range(100):
        if remaining <= 1e-10:
            break

        sector_totals: dict[str, float] = defaultdict(float)
        for t, w in weights.items():
            sector_totals[sectors[t]] += w

        eligible: list[str] = []
        for t, w in weights.items():
            sec = sectors[t]
            if sec in blocked:
                continue
            stock_room = max_stock_weight - w
            sector_room = max_sector_weight - sector_totals[sec]
            if stock_room > 1e-10 and sector_room > 1e-10:
                eligible.append(t)

        if not eligible:
            break

        base_sum = sum(weights[t] for t in eligible)
        # Allocate proportionally to current weight (or equally if zero)
        raw_shares = (
            {t: remaining * (weights[t] / base_sum) for t in eligible}
            if base_sum > 0
            else {t: remaining / len(eligible) for t in eligible}
        )

        # Compute tentative sector additions to enforce sector headroom cleanly
        sector_add: dict[str, float] = defaultdict(float)
        for t, add in raw_shares.items():
            sector_add[sectors[t]] += min(add, max_stock_weight - weights[t])

        applied_total = 0.0
        for t in eligible:
            sec = sectors[t]
            stock_room = max(0.0, max_stock_weight - weights[t])
            sector_room = max(0.0, max_sector_weight - sector_totals[sec])
            proposed = min(raw_shares[t], stock_room)
            if sector_add[sec] > sector_room and sector_add[sec] > 0:
                proposed *= sector_room / sector_add[sec]
            weights[t] += proposed
            applied_total += proposed

        if applied_total <= 1e-12:
            break
        remaining -= applied_total


def redistribute_weights(
    raw_weights: dict[str, float],
    sectors: dict[str, str],
    max_stock_weight: float,
    max_sector_weight: float,
    max_iterations: int = 200,
) -> tuple[dict[str, float], int, bool]:
    """Iteratively enforce single-stock and sector caps while summing strictly to 100.00%."""
    _validate_feasibility(raw_weights, sectors, max_stock_weight, max_sector_weight)

    total = sum(raw_weights.values())
    if total <= 0:
        raise ValueError("Total constituent weight must be positive.")

    weights = {t: (w / total) * 100.0 for t, w in raw_weights.items()}
    converged = False
    iterations = 0

    for iteration in range(1, max_iterations + 1):
        iterations = iteration
        changed = False

        # Step 1: Single-stock cap
        stock_excess = 0.0
        for t, w in list(weights.items()):
            if w > max_stock_weight + TOLERANCE:
                stock_excess += w - max_stock_weight
                weights[t] = max_stock_weight
                changed = True
        if stock_excess > 0:
            _redistribute_excess(
                weights, sectors, stock_excess, max_stock_weight, max_sector_weight
            )

        # Step 2: Sector cap
        sector_totals: dict[str, float] = defaultdict(float)
        for t, w in weights.items():
            sector_totals[sectors[t]] += w

        over_sectors = {
            s for s, tot in sector_totals.items() if tot > max_sector_weight + TOLERANCE
        }
        if over_sectors:
            changed = True
            sector_excess = 0.0
            for sec in over_sectors:
                members = [t for t in weights if sectors[t] == sec]
                tot = sum(weights[t] for t in members)
                scale = max_sector_weight / tot
                for t in members:
                    weights[t] *= scale
                sector_excess += tot - max_sector_weight
            _redistribute_excess(
                weights,
                sectors,
                sector_excess,
                max_stock_weight,
                max_sector_weight,
                blocked_sectors=over_sectors,
            )

        # Step 3: Check total == 100.0 and caps hold
        cur_total = sum(weights.values())
        if abs(cur_total - 100.0) > TOLERANCE:
            gap = 100.0 - cur_total
            if gap > 0:
                _redistribute_excess(
                    weights, sectors, gap, max_stock_weight, max_sector_weight
                )
            else:
                # Scale down proportionally (only possible due to tiny float drift)
                scale = 100.0 / cur_total
                for t in weights:
                    weights[t] *= scale

        sector_totals = defaultdict(float)
        for t, w in weights.items():
            sector_totals[sectors[t]] += w

        stock_ok = all(w <= max_stock_weight + 1e-5 for w in weights.values())
        sector_ok = all(tot <= max_sector_weight + 1e-5 for tot in sector_totals.values())
        sum_ok = abs(sum(weights.values()) - 100.0) <= 1e-5

        if stock_ok and sector_ok and sum_ok and not changed:
            converged = True
            break

    # Final safe rounding to 4 decimals without violating either cap
    rounded = {t: round(w, 4) for t, w in weights.items()}
    residual = round(100.0 - sum(rounded.values()), 4)
    if abs(residual) > 0:
        sector_totals = defaultdict(float)
        for t, w in rounded.items():
            sector_totals[sectors[t]] += w
        for t in sorted(rounded, key=lambda x: rounded[x], reverse=(residual < 0)):
            sec = sectors[t]
            new_w = round(rounded[t] + residual, 4)
            new_sec = round(sector_totals[sec] + residual, 4)
            if 0.0 <= new_w <= max_stock_weight and new_sec <= max_sector_weight:
                rounded[t] = new_w
                break

    return rounded, iterations, converged


def auto_trim_to_cap(
    index_id: str,
    constituents: list[Constituent],
    rules: MethodologyRules,
    max_stock_weight: float | None = None,
    max_sector_weight: float | None = None,
) -> CappingResult:
    """Apply deterministic capping to an index basket and return before/after audit."""
    eff_stock_cap = max_stock_weight if max_stock_weight is not None else rules.max_stock_weight
    eff_sector_cap = max_sector_weight if max_sector_weight is not None else rules.max_sector_weight

    effective_rules = rules.model_copy(
        update={
            "max_stock_weight": eff_stock_cap,
            "max_sector_weight": eff_sector_cap,
        }
    )

    audit_before = audit_index_compliance(index_id, constituents, effective_rules)
    raw_weights = {c.ticker: c.weight for c in constituents}
    sectors = {c.ticker: c.sector for c in constituents}

    capped_weights, iterations, converged = redistribute_weights(
        raw_weights,
        sectors,
        max_stock_weight=eff_stock_cap,
        max_sector_weight=eff_sector_cap,
    )

    adjusted = [
        c.model_copy(update={"weight": capped_weights[c.ticker]})
        for c in constituents
    ]
    adjusted.sort(key=lambda c: c.weight, reverse=True)

    turnover = 0.5 * sum(abs(capped_weights[c.ticker] - c.weight) for c in constituents)
    audit_after = audit_index_compliance(index_id, adjusted, effective_rules)

    return CappingResult(
        index_id=index_id,
        max_stock_weight=eff_stock_cap,
        max_sector_weight=eff_sector_cap,
        iterations=iterations,
        converged=converged,
        one_way_turnover_pct=round(turnover, 4),
        breaches_before=audit_before.breach_count,
        breaches_after=audit_after.breach_count,
        total_weight_after_pct=round(sum(c.weight for c in adjusted), 4),
        adjusted_constituents=adjusted,
        audit_after=audit_after,
    )
