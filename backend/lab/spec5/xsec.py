"""E — Cross-sectional momentum, D1. Specification: docs/EXPERIMENTS.md round 35 (code only in round 35: no
point-in-time universe of >= 30 instruments with delisted names exists in this project, so it is NOT backtested).

Score = 0.33 R3 + 0.33 R6 + 0.34 R12 with every return measured up to t-21 (skip the last month):
R_k = Close[t-21] / Close[t-21-k] - 1, k = 63, 126, 252. Weekly after the last session of the week: rank the
point-in-time universe, long the top 20 % (short the bottom 20 % only in a separate experiment and only where
shorting is allowed), equal weight, execute at the next open. Exit when a name leaves its quintile or the
universe, or when the portfolio risk limit is hit.
"""

from __future__ import annotations

import math
from typing import Any

import numpy as np
import pandas as pd

NAME = "xsec"


def calculate_indicators(closes: pd.DataFrame, p: dict[str, Any]) -> pd.DataFrame:
    """closes: dates x instruments (adjusted closes). Returns the momentum score per date and instrument."""
    skip = int(p["skip_days"])
    base = closes.shift(skip)
    score = pd.DataFrame(0.0, index=closes.index, columns=closes.columns)
    for k, w in zip(p["lookbacks"], p["weights"], strict=True):
        score = score + float(w) * (base / closes.shift(skip + int(k)) - 1.0)
    return score


def generate_signal(score_row: pd.Series, members: pd.Series, p: dict[str, Any]) -> dict[str, Any]:
    """Ranking on one rebalance date. members: bool per instrument (point-in-time universe)."""
    s = score_row[members.reindex(score_row.index).fillna(False).astype(bool)].dropna().sort_values(ascending=False)
    if len(s) < int(p["min_universe"]):
        return {"long": [], "short": [], "reason": f"univerzum {len(s)} < {p['min_universe']} — nema signala"}
    k = max(1, math.floor(len(s) * float(p["quantile"])))
    longs = list(s.index[:k])
    shorts = list(s.index[-k:]) if p.get("allow_short") else []
    return {"long": longs, "short": shorts, "reason": f"gornjih {k} od {len(s)} po momentum scoreu"}


def calculate_stop_loss(*_: Any) -> None:
    return None  # no per-position stop in the specification: exits by rebalancing / portfolio risk limit


def calculate_take_profit(*_: Any) -> None:
    return None


def calculate_position_size(
    equity: float, n_positions: int, price: float, min_lot: float = 0.0, lot_step: float = 0.0
) -> float:
    """Equal weight: equity / n positions / price, rounded down to the lot step; 0 below the minimum lot."""
    if n_positions <= 0 or price <= 0:
        return 0.0
    units = equity / n_positions / price
    if lot_step > 0:
        units = math.floor(units / lot_step + 1e-9) * lot_step
    return units if units >= min_lot else 0.0


def manage_open_position(
    held: dict[str, int], selection: dict[str, Any], members: pd.Series, risk_breached: bool = False
) -> dict[str, str]:
    """Exit reasons for currently held names {instrument: +1/-1}."""
    out: dict[str, str] = {}
    for sym, d in held.items():
        if risk_breached:
            out[sym] = "limit rizika portfelja"
        elif not bool(members.get(sym, False)):
            out[sym] = "izašao iz univerzuma"
        elif (d > 0 and sym not in selection["long"]) or (d < 0 and sym not in selection["short"]):
            out[sym] = "izašao iz kvintila"
    return out


def backtest(
    closes: pd.DataFrame, opens: pd.DataFrame, members: pd.DataFrame, p: dict[str, Any], cost_frac: float = 0.0
) -> dict[str, Any]:
    """Weekly rebalance on `rebalance_weekday`, fill at the next open. Returns trades (per name) and the weekly log."""
    score = calculate_indicators(closes, p)
    dates = closes.index
    held: dict[str, tuple[int, float, pd.Timestamp]] = {}
    trades: list[dict[str, Any]] = []
    log: list[dict[str, Any]] = []
    for j in range(len(dates) - 1):
        t = dates[j]
        if t.weekday() != int(p["rebalance_weekday"]):
            continue
        sel = generate_signal(score.iloc[j], members.iloc[j], p)
        nxt = dates[j + 1]
        exits = manage_open_position({k: v[0] for k, v in held.items()}, sel, members.iloc[j])
        for sym, why in exits.items():
            d, px, t0 = held.pop(sym)
            ex = float(opens.at[nxt, sym])
            gross = d * (ex / px - 1.0)
            trades.append(
                {
                    "instrument": sym,
                    "direction": "long" if d > 0 else "short",
                    "entry_time": t0,
                    "exit_time": nxt,
                    "entry": px,
                    "exit": ex,
                    "gross_ret": gross,
                    "net_ret": gross - cost_frac,
                    "exit_reason": why,
                }
            )
        for sym, d in [(s, 1) for s in sel["long"]] + [(s, -1) for s in sel["short"]]:
            if sym not in held and np.isfinite(opens.at[nxt, sym]):
                held[sym] = (d, float(opens.at[nxt, sym]), nxt)
        log.append({"date": t, "n_long": len(sel["long"]), "n_short": len(sel["short"]), "reason": sel["reason"]})
    return {"trades": trades, "log": log}
