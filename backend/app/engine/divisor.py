"""Corporate action index divisor adjustment engine.

Maintains strict index-level continuity across corporate actions:
    index_level = sum(price * float_shares_mn / 10) / divisor
    divisor_after = total_ff_mcap_after / index_level_before
"""

from __future__ import annotations

from app.models import (
    ConstituentAdjustment,
    CorporateActionEvent,
    DivisorAdjustmentResult,
    IndexBasket,
)


def _ff_mcap_cr(price: float, float_shares_mn: float) -> float:
    return (price * float_shares_mn) / 10.0


def apply_corporate_action(
    index: IndexBasket,
    action: CorporateActionEvent,
) -> DivisorAdjustmentResult:
    """Compute divisor adjustment and before/after constituent states for a corporate action."""
    by_ticker = {c.ticker: c for c in index.constituents}
    if action.ticker not in by_ticker:
        raise ValueError(
            f"Corporate action ticker '{action.ticker}' is not in index '{index.id}'."
        )

    total_mcap_before = sum(_ff_mcap_cr(c.price, c.float_shares_mn) for c in index.constituents)
    divisor_before = total_mcap_before / index.index_level
    index_level_before = total_mcap_before / divisor_before

    # Track post-action (price, shares, ff_mcap, action_flag)
    after_state: dict[str, tuple[float | None, float | None, float, str]] = {
        c.ticker: (
            c.price,
            c.float_shares_mn,
            _ff_mcap_cr(c.price, c.float_shares_mn),
            "unchanged",
        )
        for c in index.constituents
    }

    target = by_ticker[action.ticker]

    if action.type == "stock_split":
        ratio_new = action.ratio_new or 0.0
        ratio_old = action.ratio_old or 0.0
        if ratio_new <= 0 or ratio_old <= 0:
            raise ValueError("stock_split requires positive ratio_new and ratio_old.")
        factor = ratio_new / ratio_old
        new_price = target.price / factor
        new_shares = target.float_shares_mn * factor
        after_state[target.ticker] = (
            new_price,
            new_shares,
            _ff_mcap_cr(new_price, new_shares),
            "adjusted",
        )
        summary = (
            f"{target.ticker} split {ratio_new:g}-for-{ratio_old:g}: price adjusts "
            f"₹{target.price:,.2f} → ₹{new_price:,.2f} and float shares scale "
            f"{target.float_shares_mn:,.2f}M → {new_shares:,.2f}M. Divisor unchanged."
        )

    elif action.type == "bonus_issue":
        ratio_new = action.ratio_new or 0.0
        ratio_old = action.ratio_old or 0.0
        if ratio_new <= 0 or ratio_old <= 0:
            raise ValueError("bonus_issue requires positive ratio_new and ratio_old.")
        factor = (ratio_old + ratio_new) / ratio_old
        new_price = target.price / factor
        new_shares = target.float_shares_mn * factor
        after_state[target.ticker] = (
            new_price,
            new_shares,
            _ff_mcap_cr(new_price, new_shares),
            "adjusted",
        )
        summary = (
            f"{target.ticker} {ratio_new:g}-for-{ratio_old:g} bonus issue: price adjusts "
            f"₹{target.price:,.2f} → ₹{new_price:,.2f} and float shares scale "
            f"{target.float_shares_mn:,.2f}M → {new_shares:,.2f}M. Divisor unchanged."
        )

    elif action.type == "special_dividend":
        div = action.dividend_per_share or 0.0
        if div <= 0 or div >= target.price:
            raise ValueError("special_dividend must be positive and less than share price.")
        new_price = target.price - div
        new_ff_mcap = _ff_mcap_cr(new_price, target.float_shares_mn)
        after_state[target.ticker] = (
            new_price,
            target.float_shares_mn,
            new_ff_mcap,
            "adjusted",
        )
        summary = (
            f"{target.ticker} special dividend ₹{div:,.2f}/sh reduces ex-date price "
            f"₹{target.price:,.2f} → ₹{new_price:,.2f}; divisor adjusts downward to keep "
            f"index level continuous at {index_level_before:,.2f}."
        )

    elif action.type == "merger":
        if not action.target_ticker or action.target_ticker not in by_ticker:
            raise ValueError(
                f"Merger target_ticker '{action.target_ticker}' is not in index '{index.id}'."
            )
        if action.target_ticker == action.ticker:
            raise ValueError("Merger acquirer and target tickers must differ.")
        ratio = action.replacement_share_ratio if action.replacement_share_ratio is not None else 1.0
        if ratio < 0:
            raise ValueError("replacement_share_ratio cannot be negative.")

        victim = by_ticker[action.target_ticker]
        victim_mcap = _ff_mcap_cr(victim.price, victim.float_shares_mn)
        issued_mcap = victim_mcap * ratio
        issued_shares = (issued_mcap * 10.0) / target.price

        new_acq_shares = target.float_shares_mn + issued_shares
        new_acq_mcap = _ff_mcap_cr(target.price, new_acq_shares)

        after_state[target.ticker] = (target.price, new_acq_shares, new_acq_mcap, "adjusted")
        after_state[victim.ticker] = (None, None, 0.0, "removed")
        summary = (
            f"{target.ticker} absorbs {victim.ticker} at {ratio:.0%} float share-swap ratio: "
            f"{victim.ticker} removed and {issued_shares:,.2f}M shares added to {target.ticker}. "
            f"Divisor adjusts to preserve index continuity at {index_level_before:,.2f}."
        )

    else:
        raise ValueError(f"Unsupported corporate action type: {action.type}")

    total_mcap_after = sum(item[2] for item in after_state.values())
    divisor_after = total_mcap_after / index_level_before
    index_level_after = total_mcap_after / divisor_after
    divisor_change_pct = ((divisor_after - divisor_before) / divisor_before) * 100.0

    affected: list[ConstituentAdjustment] = []
    for c in index.constituents:
        p_after, s_after, ff_after, flag = after_state[c.ticker]
        if flag != "unchanged":
            ff_before = _ff_mcap_cr(c.price, c.float_shares_mn)
            affected.append(
                ConstituentAdjustment(
                    ticker=c.ticker,
                    action=flag,  # type: ignore[arg-type]
                    price_before=round(c.price, 2),
                    price_after=round(p_after, 2) if p_after is not None else None,
                    float_shares_mn_before=round(c.float_shares_mn, 4),
                    float_shares_mn_after=round(s_after, 4) if s_after is not None else None,
                    ff_mcap_cr_before=round(ff_before, 2),
                    ff_mcap_cr_after=round(ff_after, 2),
                    weight_before_pct=round((ff_before / total_mcap_before) * 100.0, 4),
                    weight_after_pct=round((ff_after / total_mcap_after) * 100.0, 4),
                )
            )

    return DivisorAdjustmentResult(
        action_id=action.id,
        index_id=index.id,
        action_type=action.type,
        title=action.title,
        index_level_before=round(index_level_before, 4),
        index_level_after=round(index_level_after, 4),
        continuity_delta=round(abs(index_level_after - index_level_before), 10),
        total_ff_mcap_before_cr=round(total_mcap_before, 2),
        total_ff_mcap_after_cr=round(total_mcap_after, 2),
        mcap_change_cr=round(total_mcap_after - total_mcap_before, 2),
        divisor_before=round(divisor_before, 6),
        divisor_after=round(divisor_after, 6),
        divisor_change_pct=round(divisor_change_pct, 4),
        summary=summary,
        affected_constituents=affected,
    )
