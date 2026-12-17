"""A — Trend following, Donchian breakout (H1, H4, D1). Specification: docs/EXPERIMENTS.md round 35.

LONG on the close of bar t when ALL hold: EMA_fast[t] > EMA_slow[t], Close[t] > EMA_fast[t],
Close[t] > max(High[t-N ... t-1]), ATR[t] > 0, no open position. SHORT mirrored.
Exit: initial SL = Entry -/+ m x ATR_at_entry (ATR of the signal bar); trailing SL = HighestHighSinceEntry - m x
CurrentATR (short: LowestLowSinceEntry + m x ATR), moved only towards the price. No take-profit.
"""

from __future__ import annotations

from typing import Any

import numpy as np
import pandas as pd

from lab.spec5 import common as C

NAME = "donchian"


def calculate_indicators(
    df: pd.DataFrame, p: dict[str, Any], cfg: dict[str, Any], instrument: str = ""
) -> pd.DataFrame:
    ind = C.prepare(df)
    h, low, c = ind["high"].to_numpy(), ind["low"].to_numpy(), ind["close"].to_numpy()
    ind["ema_fast"] = C.ema(c, int(p["ema_fast"]))
    ind["ema_slow"] = C.ema(c, int(p["ema_slow"]))
    ind["atr"] = C.atr(h, low, c, int(p["atr_period"]))
    ind["dc_high"] = C.highest_prev(h, int(p["donchian"]))
    ind["dc_low"] = C.lowest_prev(low, int(p["donchian"]))
    return C.add_common(ind, cfg)


def calculate_stop_loss(entry: float, direction: int, atr_at_entry: float, p: dict[str, Any]) -> float:
    return entry - direction * float(p["atr_mult"]) * atr_at_entry


def calculate_take_profit(entry: float, sl: float, direction: int, p: dict[str, Any]) -> float | None:
    return None  # trend following: exit only by the (trailing) stop


def calculate_position_size(
    equity: float, entry: float, sl: float, contract: dict[str, float], cfg: dict[str, Any]
) -> float:
    return C.position_size(equity, float(cfg["common"]["risk_pct"]), entry, sl, contract)


def generate_signal(ind: C.Arr, i: int, state: dict[str, Any], p: dict[str, Any]) -> C.Signal | None:
    if state.get("open"):
        return None
    ef, es, c, a = ind["ema_fast"][i], ind["ema_slow"][i], ind["close"][i], ind["atr"][i]
    hi, lo = ind["dc_high"][i], ind["dc_low"][i]
    if not np.all(np.isfinite([ef, es, c, a, hi, lo])) or a <= 0:
        return None
    d = 0
    if ef > es and c > ef and c > hi:
        d, why = (
            1,
            f"EMA{p['ema_fast']} {ef:.5g} > EMA{p['ema_slow']} {es:.5g}, close {c:.5g} > EMA i > Donchian max {hi:.5g}",
        )
    elif ef < es and c < ef and c < lo:
        d, why = (
            -1,
            f"EMA{p['ema_fast']} {ef:.5g} < EMA{p['ema_slow']} {es:.5g}, close {c:.5g} < EMA i < Donchian min {lo:.5g}",
        )
    if d == 0:
        return None
    sig = C.Signal(
        state["instrument"],
        int(ind["close_time_s"][i]),
        NAME,
        d,
        float(c),
        calculate_stop_loss(float(c), d, float(a), p),
        None,
        float(a),
        {
            "ema_fast": float(ef),
            "ema_slow": float(es),
            "atr": float(a),
            "dc_high": float(hi),
            "dc_low": float(lo),
            "adx": float(ind["adx_regime"][i]),
        },
        why,
        i,
    )
    return C.tag_signal(sig, ind, i, state["cfg"])


def on_fill(sig: C.Signal, entry: float, ind: C.Arr, i: int, p: dict[str, Any]) -> tuple[float, float | None] | str:
    sl = calculate_stop_loss(entry, sig.direction, sig.atr, p)
    return sl, calculate_take_profit(entry, sl, sig.direction, p)


def manage_open_position(pos: C.Position, ind: C.Arr, i: int, p: dict[str, Any], phase: str) -> C.Exit | None:
    """At each bar close: trailing = HH since entry - m x current ATR (short mirrored); never loosened."""
    if phase != "close":
        return None
    a = float(ind["atr"][i])
    if not np.isfinite(a):
        return None
    m = float(p["atr_mult"])
    if pos.direction > 0:
        pos.sl = max(pos.sl, pos.hh - m * a)
    else:
        pos.sl = min(pos.sl, pos.ll + m * a)
    return None


def backtest(df: pd.DataFrame, instrument: str, p: dict[str, Any], cfg: dict[str, Any]) -> dict[str, Any]:
    import sys

    return C.run_engine(calculate_indicators(df, p, cfg, instrument), sys.modules[__name__], instrument, p, cfg)  # type: ignore[arg-type]
