"""D — Mean reversion: Bollinger(20, 2) + RSI(14) + ADX(14), M15. Specification: docs/EXPERIMENTS.md round 35.

LONG on a bar close when Close < Lower band and RSI < 30 and ADX < 20 and no position; SHORT when Close > Upper
band and RSI > 70 and ADX < 20. SL = Entry -/+ 1.5 x ATR(14); TP = Middle band of the signal bar, fixed. Skip if
the TP is already reached at the fill or |TP - Entry| <= the round-trip cost. Close at market after 32 held bars.
"""

from __future__ import annotations

from typing import Any

import numpy as np
import pandas as pd

from lab.spec5 import common as C

NAME = "meanrev"


def calculate_indicators(
    df: pd.DataFrame, p: dict[str, Any], cfg: dict[str, Any], instrument: str = ""
) -> pd.DataFrame:
    ind = C.prepare(df)
    h, low, c = ind["high"].to_numpy(), ind["low"].to_numpy(), ind["close"].to_numpy()
    mid, up, lo = C.bollinger(c, int(p["bb_period"]), float(p["bb_k"]))
    ind["bb_mid"], ind["bb_up"], ind["bb_low"] = mid, up, lo
    ind["rsi"] = C.rsi(c, int(p["rsi_period"]))
    ind["adx"] = C.adx(h, low, c, int(p["adx_period"]))
    ind["atr"] = C.atr(h, low, c, int(p["atr_period"]))
    return C.add_common(ind, cfg)


def calculate_stop_loss(entry: float, direction: int, atr: float, p: dict[str, Any]) -> float:
    return entry - direction * float(p["sl_atr"]) * atr


def calculate_take_profit(middle_at_signal: float) -> float:
    return middle_at_signal


def calculate_position_size(
    equity: float, entry: float, sl: float, contract: dict[str, float], cfg: dict[str, Any]
) -> float:
    return C.position_size(equity, float(cfg["common"]["risk_pct"]), entry, sl, contract)


def generate_signal(ind: C.Arr, i: int, state: dict[str, Any], p: dict[str, Any]) -> C.Signal | None:
    if state.get("open"):
        return None
    c, lo, up, mid = ind["close"][i], ind["bb_low"][i], ind["bb_up"][i], ind["bb_mid"][i]
    r, ax, a = ind["rsi"][i], ind["adx"][i], ind["atr"][i]
    if not np.all(np.isfinite([c, lo, up, mid, r, ax, a])) or a <= 0 or ax >= float(p["adx_max"]):
        return None
    d = 0
    if c < lo and r < float(p["rsi_low"]):
        d = 1
    elif c > up and r > float(p["rsi_high"]):
        d = -1
    if d == 0:
        return None
    why = (
        f"close {c:.5g} < donja traka {lo:.5g}, RSI {r:.1f} < {p['rsi_low']}"
        if d > 0
        else f"close {c:.5g} > gornja traka {up:.5g}, RSI {r:.1f} > {p['rsi_high']}"
    ) + f", ADX {ax:.1f} < {p['adx_max']}"
    sig = C.Signal(
        state["instrument"],
        int(ind["close_time_s"][i]),
        NAME,
        d,
        float(c),
        calculate_stop_loss(float(c), d, float(a), p),
        calculate_take_profit(float(mid)),
        float(a),
        {
            "bb_mid": float(mid),
            "bb_up": float(up),
            "bb_low": float(lo),
            "rsi": float(r),
            "adx": float(ax),
            "atr": float(a),
        },
        why,
        i,
    )
    return C.tag_signal(sig, ind, i, state["cfg"])


def on_fill(sig: C.Signal, entry: float, ind: C.Arr, i: int, p: dict[str, Any]) -> tuple[float, float | None] | str:
    tp = float(sig.tp_est) if sig.tp_est is not None else float("nan")
    room = sig.direction * (tp - entry)
    if room <= 0:
        return "TP već dosegnut"
    if room <= C.cost_price(sig.instrument, entry, float(p.get("_cost_mult", 1.0))):
        return "TP bliže od troška"
    return calculate_stop_loss(entry, sig.direction, sig.atr, p), tp


def manage_open_position(pos: C.Position, ind: C.Arr, i: int, p: dict[str, Any], phase: str) -> C.Exit | None:
    if phase == "open" and i - pos.entry_idx >= int(p["max_bars"]):
        return C.Exit(float(ind["open"][i]), f"vrijeme ({p['max_bars']} svijeća)", "open")
    return None


def backtest(df: pd.DataFrame, instrument: str, p: dict[str, Any], cfg: dict[str, Any]) -> dict[str, Any]:
    import sys

    p = dict(p, _cost_mult=float(cfg["common"].get("cost_multiplier", 1.0)))
    return C.run_engine(calculate_indicators(df, p, cfg, instrument), sys.modules[__name__], instrument, p, cfg)  # type: ignore[arg-type]
