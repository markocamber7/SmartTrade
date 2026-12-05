"""B — Opening Range Breakout, M5. Specification: docs/EXPERIMENTS.md round 35.

OR_HIGH/OR_LOW = max high / min low of the first `or_minutes` of the regular session (exchange time zone, DST
aware); the day is skipped if the opening range is incomplete. On the close of an M5 bar after the range:
LONG if close > OR_HIGH and previous close <= OR_HIGH and volume > SMA(volume, 20) (only where real volume exists)
and OR_SIZE > 0 and the bar closes before the session end and no position. SHORT mirrored at OR_LOW.
SL = the opposite side of the range, TP = Entry + 2 x (Entry - SL). Skip if |Entry - SL| > 2 x ATR(14).
At most one filled trade per day; everything still open is closed at the session end.
"""

from __future__ import annotations

from typing import Any

import numpy as np
import pandas as pd

from lab.spec5 import common as C

NAME = "orb"


def calculate_indicators(
    df: pd.DataFrame, p: dict[str, Any], cfg: dict[str, Any], instrument: str = ""
) -> pd.DataFrame:
    ind = C.add_session(C.prepare(df), cfg["sessions"][instrument.split("_")[0]])
    h, low, c = ind["high"].to_numpy(), ind["low"].to_numpy(), ind["close"].to_numpy()
    ind["atr"] = C.atr(h, low, c, int(p["atr_period"]))
    vol = ind["volume"].to_numpy() if "volume" in ind else np.zeros(len(ind))
    ind["vol"] = vol
    ind["vol_sma"] = C.sma(vol, int(p["vol_sma"]))
    ind["prev_close"] = np.concatenate([[np.nan], c[:-1]])
    bar_s = int(ind["close_time_s"].iat[0] - ind["open_s"].iat[0]) if len(ind) else 300
    or_end = ind["s_start"].to_numpy() + int(p["or_minutes"]) * 60
    sid, o_s = ind["sid"].to_numpy(), ind["open_s"].to_numpy()
    in_or = (sid >= 0) & (o_s < or_end)
    g = pd.DataFrame(
        {"sid": sid[in_or], "h": h[in_or], "l": low[in_or], "o": o_s[in_or], "st": ind["s_start"].to_numpy()[in_or]}
    )
    agg = g.groupby("sid").agg(h=("h", "max"), l=("l", "min"), n=("h", "size"), first=("o", "min"), st=("st", "first"))
    need = int(p["or_minutes"]) * 60 // bar_s
    agg = agg[(agg["n"] == need) & (agg["first"] == agg["st"])]  # complete opening range only
    after = (sid >= 0) & (o_s >= or_end)
    ind["or_high"] = np.where(after, pd.Series(sid).map(agg["h"]).to_numpy(), np.nan)
    ind["or_low"] = np.where(after, pd.Series(sid).map(agg["l"]).to_numpy(), np.nan)
    ind["use_volume"] = float(C.use_volume(df, str(p["volume_filter"])))
    return C.add_common(ind, cfg)


def calculate_stop_loss(direction: int, or_high: float, or_low: float) -> float:
    return or_low if direction > 0 else or_high


def calculate_take_profit(entry: float, sl: float, direction: int, p: dict[str, Any]) -> float:
    return entry + direction * float(p["rr"]) * abs(entry - sl)


def calculate_position_size(
    equity: float, entry: float, sl: float, contract: dict[str, float], cfg: dict[str, Any]
) -> float:
    return C.position_size(equity, float(cfg["common"]["risk_pct"]), entry, sl, contract)


def generate_signal(ind: C.Arr, i: int, state: dict[str, Any], p: dict[str, Any]) -> C.Signal | None:
    if state.get("open") or i < 1:
        return None
    day = int(ind["sid"][i])
    if day < 0 or state["day_trades"].get(day, 0) >= int(p["max_trades_per_day"]):
        return None
    orh, orl, c, pc = ind["or_high"][i], ind["or_low"][i], ind["close"][i], ind["prev_close"][i]
    a, v, vs = ind["atr"][i], ind["vol"][i], ind["vol_sma"][i]
    if not np.all(np.isfinite([orh, orl, c, pc, a])) or orh - orl <= 0:
        return None
    if int(ind["close_time_s"][i]) >= int(ind["s_end"][i]):
        return None
    use_vol = bool(ind["use_volume"][i])
    vol_ok = (not use_vol) or (np.isfinite(vs) and v > vs)
    d = 0
    if c > orh and pc <= orh and vol_ok:
        d = 1
    elif c < orl and pc >= orl and vol_ok:
        d = -1
    if d == 0:
        return None
    lvl = "OR_HIGH" if d > 0 else "OR_LOW"
    why = f"close {c:.5g} probio {lvl} {(orh if d > 0 else orl):.5g} (prethodni close {pc:.5g})" + (
        f", volumen {v:.4g} > SMA {vs:.4g}" if use_vol else ", bez volumena (nema podataka)"
    )
    sl = calculate_stop_loss(d, float(orh), float(orl))
    sig = C.Signal(
        state["instrument"],
        int(ind["close_time_s"][i]),
        NAME,
        d,
        float(c),
        sl,
        calculate_take_profit(float(c), sl, d, p),
        float(a),
        {
            "or_high": float(orh),
            "or_low": float(orl),
            "or_size": float(orh - orl),
            "atr": float(a),
            "volume": float(v),
            "vol_sma": float(vs) if np.isfinite(vs) else float("nan"),
            "volume_filter": float(use_vol),
            "sid": float(day),
            "adx": float(ind["adx_regime"][i]),
        },
        why,
        i,
    )
    return C.tag_signal(sig, ind, i, state["cfg"])


def on_fill(sig: C.Signal, entry: float, ind: C.Arr, i: int, p: dict[str, Any]) -> tuple[float, float | None] | str:
    if int(ind["sid"][i]) != int(sig.indicators["sid"]):
        return "ulaz izvan sesije"
    sl = sig.sl_est
    if sig.direction * (entry - sl) <= 0:
        return "ulaz iza SL-a"
    if abs(entry - sl) > float(p["max_sl_atr"]) * sig.atr:
        return "SL > 2×ATR"
    return sl, calculate_take_profit(entry, sl, sig.direction, p)


def manage_open_position(pos: C.Position, ind: C.Arr, i: int, p: dict[str, Any], phase: str) -> C.Exit | None:
    return C.session_exit(pos, ind, i, phase)


def backtest(df: pd.DataFrame, instrument: str, p: dict[str, Any], cfg: dict[str, Any]) -> dict[str, Any]:
    import sys

    return C.run_engine(calculate_indicators(df, p, cfg, instrument), sys.modules[__name__], instrument, p, cfg)  # type: ignore[arg-type]
