"""Committee Memo & Audit Trail exporter (Markdown and JSON)."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

from app.engine.capping import audit_index_compliance
from app.engine.risk import calculate_risk_metrics
from app.session_store import GovernanceSession, compute_basket_hash


def build_committee_memo_json(session: GovernanceSession) -> dict[str, Any]:
    basket = session.working_basket
    audit = audit_index_compliance(basket.id, basket.constituents, basket.methodology)
    risk = calculate_risk_metrics(basket.id, basket.constituents)
    current_hash = compute_basket_hash(basket)
    baseline_hash = compute_basket_hash(session.baseline_basket)

    return {
        "generated_at": datetime.now(UTC).isoformat(),
        "thread_id": session.thread_id,
        "index_id": basket.id,
        "index_name": basket.name,
        "as_of_date": basket.as_of_date,
        "methodology": basket.methodology.model_dump(),
        "index_level": round(basket.index_level, 2),
        "divisor": round(basket.divisor, 6),
        "baseline_hash": baseline_hash,
        "current_hash": current_hash,
        "compliance_summary": {
            "overall_status": audit.overall_status,
            "breaches_initial": session.breaches_initial,
            "breaches_remaining": audit.breach_count,
            "warnings": audit.warn_count,
            "passes": audit.pass_count,
            "total_weight_pct": audit.total_weight_pct,
        },
        "concentration_summary": {
            "hhi_score": risk.hhi_score,
            "concentration_label": risk.concentration_label,
            "effective_n": risk.effective_n,
            "top_5_weight_pct": risk.top_5_weight_pct,
            "top_10_weight_pct": risk.top_10_weight_pct,
        },
        "turnover_pct": (
            session.last_rebalance.one_way_turnover_pct
            if session.last_rebalance
            else 0.0
        ),
        "applied_corporate_actions": session.applied_corporate_actions,
        "executive_commentary": session.executive_commentary,
        "approval_log": [e.to_dict() for e in session.approval_log],
        "final_constituents": [
            {
                "ticker": c.ticker,
                "name": c.name,
                "sector": c.sector,
                "weight": round(c.weight, 4),
                "price": round(c.price, 2),
                "market_cap_cr": round(c.market_cap_cr, 2),
            }
            for c in sorted(basket.constituents, key=lambda x: x.weight, reverse=True)
        ],
    }


def build_committee_memo_markdown(session: GovernanceSession) -> str:
    data = build_committee_memo_json(session)
    lines = [
        f"# Index Committee Review Pack — {data['index_name']}",
        "",
        f"- **Generated:** {data['generated_at']}",
        f"- **As-of Date:** {data['as_of_date']}",
        (
            f"- **Methodology:** {data['methodology']['name']} "
            f"(Stock Cap: {data['methodology']['max_stock_weight']}%, "
            f"Sector Cap: {data['methodology']['max_sector_weight']}%)"
        ),
        f"- **Index Level:** {data['index_level']:,.2f} · **Divisor:** {data['divisor']:.6f}",
        f"- **Integrity Hashes:** `{data['baseline_hash']}` → `{data['current_hash']}`",
        "",
        "## Compliance & Concentration Summary",
        "",
        "| Metric | Value |",
        "| :--- | :--- |",
        f"| Overall Status | {data['compliance_summary']['overall_status'].upper()} |",
        f"| Breaches (Initial → Remaining) | {data['compliance_summary']['breaches_initial']} → {data['compliance_summary']['breaches_remaining']} |",
        f"| Total Weight | {data['compliance_summary']['total_weight_pct']:.2f}% |",
        f"| HHI Score | {data['concentration_summary']['hhi_score']:.2f} ({data['concentration_summary']['concentration_label']}) |",
        f"| Effective N | {data['concentration_summary']['effective_n']:.2f} |",
        f"| Top-5 / Top-10 Share | {data['concentration_summary']['top_5_weight_pct']:.2f}% / {data['concentration_summary']['top_10_weight_pct']:.2f}% |",
        f"| Last One-Way Turnover | {data['turnover_pct']:.2f}% |",
        "",
    ]

    if data.get("executive_commentary"):
        comm = data["executive_commentary"]
        label = (
            f"AI-drafted ({comm['source_label']})"
            if comm.get("is_ai_drafted")
            else comm.get("source_label", "Summary")
        )
        lines.extend(
            [
                f"## Executive Commentary ({label})",
                "",
                comm["text"],
                "",
                "_Note: Verify all figures against the audit and constituent tables below._",
                "",
            ]
        )

    lines.extend(
        [
            "## Approval & Governance Audit Trail",
            "",
        ]
    )

    if data["approval_log"]:
        lines.extend(
            [
                "| Timestamp (UTC) | Decision | Action | Summary | Note | Hash Transition |",
                "| :--- | :--- | :--- | :--- | :--- | :--- |",
            ]
        )
        for entry in data["approval_log"]:
            note = entry["reviewer_note"] or "—"
            lines.append(
                f"| {entry['timestamp']} | **{entry['decision']}** | `{entry['action_type']}` "
                f"| {entry['summary']} | {note} | `{entry['before_hash']}` → `{entry['after_hash']}` |"
            )
    else:
        lines.append("_No approvals or modifications recorded in this session yet._")

    lines.extend(
        [
            "",
            "## Final Constituent Weights",
            "",
            "| Ticker | Name | Sector | Weight (%) | Price |",
            "| :--- | :--- | :--- | ---: | ---: |",
        ]
    )
    for c in data["final_constituents"]:
        lines.append(
            f"| {c['ticker']} | {c['name']} | {c['sector']} | {c['weight']:.2f}% | ₹{c['price']:,.2f} |"
        )

    lines.append("")
    return "\n".join(lines)
