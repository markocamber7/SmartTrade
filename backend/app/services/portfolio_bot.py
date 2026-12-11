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


# Realistic expectation: carry earned ~0 in 2025-2026 (rounds 59/108), so it is counted at 0 % a year.
REALISTIC_ANNUAL = {"crypto_trend": None, "carry": 0.0, "rsi2_ndx": None}
SCALES = (1.0, 1.5, 2.0)


def plan(stats: dict[str, dict[str, Any]] | None) -> dict[str, Any] | None:
    """Expected yearly result per 1 unit of capital for 1/3 allocation, at the backtest and a realistic estimate.

    Scaled exposure k multiplies return and drawdown linearly (approximation; leverage costs are ignored).
    """
    if not stats:
        return None
    keys = ("crypto_trend", "carry", "rsi2_ndx")
    if any(k not in stats or stats[k].get("annual_pct") is None for k in keys):
        return None
    bt = {k: float(stats[k]["annual_pct"]) for k in keys}
    real = {k: bt[k] if REALISTIC_ANNUAL[k] is None else REALISTIC_ANNUAL[k] for k in keys}
    port_bt = float(stats["portfolio"]["annual_pct"]) if "portfolio" in stats else sum(bt.values()) / 3
    port_real = sum(real.values()) / 3
    dd = float(stats["portfolio"]["max_dd_pct"]) if "portfolio" in stats else None
    return {
        "weights": {k: 1 / 3 for k in keys},
        "sleeves": [{"key": k, "name": NAMES[k], "backtest_pct": bt[k], "realistic_pct": real[k]} for k in keys],
        "scales": [
            {
                "k": k,
                "backtest_pct": port_bt * k,
                "realistic_pct": port_real * k,
                "max_dd_pct": None if dd is None else dd * k,
            }
            for k in SCALES
        ],
        "note": "Realno = carry računat kao 0 % (2025. +0,8 %, 2026. −0,1 %). Poluga k množi i prinos i pad; "
        "povijesni najveći pad nije najgori mogući.",
    }


def today(trend: dict[str, Any], carry_state: dict[str, Any], rsi: dict[str, Any], dvol: dict[str, Any]) -> list:
    """One list of what each strategy says right now (paper; the user decides)."""
    out: list[dict[str, Any]] = []
    for m in rsi.get("markets", []):
        if m.get("status") != "ok":
            continue
        name = m.get("name") or m.get("symbol")
        if m.get("pending_entry"):
            act, tone = f"KUPI na zatvaranju (signal {m['pending_entry'].get('signal_date')})", "buy"
        elif m.get("open") and m.get("exit_signal"):
            act, tone = "ZATVORI na zatvaranju (iznad SMA5)", "sell"
        elif m.get("open"):
            act, tone = f"DRŽI (ulaz {m['open'].get('entry_date')})", "hold"
        else:
            act, tone = "bez pozicije", "none"
        out.append({"strategy": NAMES["rsi2_ndx"], "market": name, "action": act, "tone": tone})
    for coin, c in (carry_state.get("coins") or {}).items():
        on = bool(c.get("on"))
        a7 = c.get("apy7")
        detail = "" if a7 is None else f" · funding 7d {a7 * 100:.1f} %/god."
        out.append(
            {
                "strategy": NAMES["carry"],
                "market": coin,
                "action": ("OTVORENO: spot long + perp short" if on else "bez pozicije") + detail,
                "tone": "hold" if on else "none",
            }
        )
    for m in dvol.get("markets", []):
        if m.get("status") != "ok":
            continue
        op = m.get("open")
        out.append(
            {
                "strategy": "DVOL stretch (krug 101, slab dokaz)",
                "market": m.get("symbol"),
                "action": f"DRŽI (ulaz {op.get('entry_date')})" if op else "bez pozicije",
                "tone": "hold" if op else "none",
            }
        )
    n_open = int(trend.get("open") or 0)
    out.append(
        {
            "strategy": NAMES["crypto_trend"],
            "market": "top 50 kripto",
            "action": f"{n_open} otvorenih papirnatih pozicija (detalji u panelu Kripto trend)"
            if n_open
            else "bez otvorenih pozicija",
            "tone": "hold" if n_open else "none",
        }
    )
    return out


def view() -> dict[str, Any]:
    from app.services import crypto_trend, dvol_stretch, funding_carry, rsi2_index

    trend = crypto_trend.paper_view()
    fc = funding_carry.view()
    carry = fc.get("paper", {})
    rv = rsi2_index.view()
    rsi = {**rv.get("summary", {}), "since": rv.get("forward_start")}
    report = json.loads(REPORT.read_text()) if REPORT.exists() else None
    return {
        "today": today(trend, fc.get("state", {}), rv, dvol_stretch.view()),
        "plan": plan(report.get("stats") if report else None),
        "round": 94,
        "allocation": "1/3 kapitala svakoj strategiji, mjesečni rebalans; kripto trend 0,25 % rizika po tradeu",
        "backtest": backtest(),
        "forward": combine(trend, carry, rsi),
        "disclaimer": DISCLAIMER,
    }
