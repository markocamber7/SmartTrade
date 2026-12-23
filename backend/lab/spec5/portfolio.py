"""Execution priority when several strategies signal on the same instrument (spec section 3B), in this order:
1 existing position, 2 correlation with open positions, 3 total portfolio risk, 4 duplicate signal, 5 reject if a
limit would be exceeded. No preference for the historically most profitable strategy. Not used to combine results
in round 35 (each strategy is evaluated alone)."""

from __future__ import annotations

from typing import Any


def check_new_order(
    order: dict[str, Any],
    open_positions: list[dict[str, Any]],
    corr: dict[tuple[str, str], float],
    pending: list[dict[str, Any]],
    limits: dict[str, Any],
) -> tuple[bool, list[str]]:
    """order/positions: {strategy, instrument, direction (+1/-1), risk_pct}. Returns (accepted, reasons)."""
    reasons: list[str] = []
    # 1. existing position of the same strategy on the instrument (one per strategy and instrument)
    for p in open_positions:
        if p["instrument"] == order["instrument"] and p["strategy"] == order["strategy"]:
            reasons.append("1: strategija već ima poziciju na instrumentu")
    # 2. correlation with other open positions (same effective direction)
    for p in open_positions:
        if p["instrument"] == order["instrument"]:
            continue
        rho = corr.get((order["instrument"], p["instrument"]), corr.get((p["instrument"], order["instrument"])))
        if (
            rho is not None
            and abs(rho) > float(limits["max_corr"])
            and (rho > 0) == (p["direction"] == order["direction"])
        ):
            reasons.append(f"2: korelacija {rho:+.2f} s otvorenom pozicijom {p['instrument']}")
    # 3. total portfolio risk
    total = sum(float(p["risk_pct"]) for p in open_positions) + float(order["risk_pct"])
    if total > float(limits["max_total_risk_pct"]) + 1e-12:
        reasons.append(f"3: ukupni rizik {total:.2f} % > {limits['max_total_risk_pct']} %")
    # 4. duplicate: another strategy already signalled the same instrument and direction in this batch
    for q in pending:
        if q is not order and q["instrument"] == order["instrument"] and q["direction"] == order["direction"]:
            reasons.append(f"4: duplikat signala ({q['strategy']})")
            break
    # 5. reject if any limit is exceeded
    return (not reasons), reasons
