"""Portfolio of the three strategies that passed backtests (round 94): crypto trend, funding carry, RSI(2) NDX.

Read-only aggregation: the three paper bots run on their own schedules; this view combines their forward results
with the round-94 backtest expectation (1/3 capital each). Signals and paper only, no orders. NEPOTVRĐENO.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

REPORT = Path(__file__).resolve().parents[2] / "lab" / "output" / "combo94" / "report.json"
TREND_RISK_PCT = 0.25  # same as crypto_trend.RISK_PCT: 1 R = 0.25 % of the trend sleeve
NAMES = {
    "crypto_trend": "Kripto dnevni trend (krug 51)",
    "carry": "Funding carry BTC/ETH (krug 59)",
    "rsi2_ndx": "RSI(2) indeksi (krug 81)",
    "portfolio": "Portfelj 1/3 svakoj",
}
DISCLAIMER = (
    "Informativno, nije financijski savjet. NEPOTVRĐENO: brojke su backtest strategija izabranih nakon ~90 krugova, "
    "realno očekivanje je niže. Nema automatskih naloga; samo signali i papirnato praćenje."
)


def backtest() -> dict[str, Any] | None:
    if not REPORT.exists():
        return None
    r = json.loads(REPORT.read_text())
    rows = [
        {
            "key": k,
            "name": NAMES.get(k, k),
            **{
                f: s.get(f)
                for f in ("annual_pct", "sharpe", "max_dd_pct", "worst_month_pct", "pos_months_pct", "years_pct")
            },
        }
        for k, s in r["stats"].items()
    ]
    return {"period": r["period"], "rows": rows, "corr": r["corr"]}


def combine(trend: dict[str, Any], carry: dict[str, Any], rsi: dict[str, Any]) -> dict[str, Any]:
    """Forward result per sleeve in % of that sleeve, and the equal-weight portfolio sum (simple, no compounding)."""
    t_pct = (trend.get("total_r") or 0.0) * TREND_RISK_PCT if trend.get("n") else None
    c_pct = carry.get("sum_pct") if carry.get("n") else None
    r_pct = rsi.get("sum_pct") if rsi.get("n") else None
    sleeves = [
        {
            "key": "crypto_trend",
            "name": NAMES["crypto_trend"],
            "n": trend.get("n", 0),
            "since": trend.get("since"),
            "sum_pct": t_pct,
        },
        {"key": "carry", "name": NAMES["carry"], "n": carry.get("n", 0), "since": None, "sum_pct": c_pct},
        {
            "key": "rsi2_ndx",
            "name": NAMES["rsi2_ndx"],
            "n": rsi.get("n", 0),
            "since": rsi.get("since"),
            "sum_pct": r_pct,
        },
    ]
    known = [s["sum_pct"] for s in sleeves if s["sum_pct"] is not None]
    n = sum(int(s["n"] or 0) for s in sleeves)
    total = sum(known) / 3 if known else None
    if n == 0:
        text = "Još nema zatvorenih papirnatih tradeova ni u jednoj strategiji."
    elif n < 30:
        text = f"{n} zatvorenih tradeova ukupno: premalo za zaključak (slučajnost, ne dokaz)."
    else:
        text = "Usporedi s backtestom: forward ispod 0 nakon 30+ tradeova znači da očekivanje ne vrijedi uživo."
    return {"sleeves": sleeves, "n": n, "portfolio_sum_pct": total, "text": text}


def view() -> dict[str, Any]:
    from app.services import crypto_trend, funding_carry, rsi2_index

    trend = crypto_trend.paper_view()
    carry = funding_carry.view().get("paper", {})
    rv = rsi2_index.view()
    rsi = {**rv.get("summary", {}), "since": rv.get("forward_start")}
    return {
        "round": 94,
        "allocation": "1/3 kapitala svakoj strategiji, mjesečni rebalans; kripto trend 0,25 % rizika po tradeu",
        "backtest": backtest(),
        "forward": combine(trend, carry, rsi),
        "disclaimer": DISCLAIMER,
    }
