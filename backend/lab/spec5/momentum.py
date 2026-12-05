"""C — Intraday momentum, M15. Specification: docs/EXPERIMENTS.md round 35.

SESSION_RETURN = (Close - SessionOpen) / SessionOpen (SessionOpen = open of the first bar of the regular session;
the day is skipped if that bar is missing). LONG on a bar close when SESSION_RETURN > threshold and Close > highest
high of the previous `lookback` bars and volume > SMA(volume, 20) (only where real volume exists) and the bar closes
at least 30 minutes before the session end and no position. SHORT mirrored. SL = Entry -/+ 1.5 x ATR(14),
TP = Entry + 2 x (Entry - SL). One trade per day, everything closed at the session end.
"""

from __future__ import annotations

from typing import Any

import numpy as np
import pandas as pd

from lab.spec5 import common as C

NAME = "momentum"


def calculate_indicators(
    df: pd.DataFrame, p: dict[str, Any], cfg: dict[str, Any], instrument: str = ""
) -> pd.DataFrame:
    ind = C.add_session(C.prepare(df), cfg["sessions"][instrument.split("_")[0]])
    h, low, c, o = (ind[k].to_numpy() for k in ("high", "low", "close", "open"))
    ind["atr"] = C.atr(h, low, c, int(p["atr_period"]))
    vol = ind["volume"].to_numpy() if "volume" in ind else np.zeros(len(ind))
    ind["vol"] = vol
    ind["vol_sma"] = C.sma(vol, int(p["vol_sma"]))
    sid, o_s, st = ind["sid"].to_numpy(), ind["open_s"].to_numpy(), ind["s_start"].to_numpy()
    first = (sid >= 0) & (o_s == st)
    opens = pd.Series(o[first], index=sid[first])
    opens = opens[~opens.index.duplicated()]
    sopen = np.where(sid >= 0, pd.Series(sid).map(opens).to_numpy(), np.nan)
    ind["session_open"] = sopen
    ind["session_return"] = (c - sopen) / sopen
    n = int(p["lookback"])
    ind["hh_prev"] = C.highest_prev(h, n)
    ind["ll_prev"] = C.lowest_prev(low, n)
    ind["use_volume"] = float(C.use_volume(df, str(p["volume_filter"])))
    return C.add_common(ind, cfg)


def calculate_stop_loss(entry: float, direction: int, atr: float, p: dict[str, Any]) -> float:
    return entry - direction * float(p["sl_atr"]) * atr


def calculate_take_profit(entry: float, sl: float, direction: int, p: dict[str, Any]) -> float:
    return entry + direction * float(p["rr"]) * abs(entry - sl)


def calculate_position_size(
    equity: float, entry: float, sl: float, contract: dict[str, float], cfg: dict[str, Any]
) -> float:
    return C.position_size(equity, float(cfg["common"]["risk_pct"]), entry, sl, contract)


def generate_signal(ind: C.Arr, i: int, state: dict[str, Any], p: dict[str, Any]) -> C.Signal | None:
    if state.get("open"):
        return None
    day = int(ind["sid"][i])
    if day < 0 or state["day_trades"].get(day, 0) >= int(p["max_trades_per_day"]):
        return None
    sr, c, a = ind["session_return"][i], ind["close"][i], ind["atr"][i]
    hh, ll, v, vs = ind["hh_prev"][i], ind["ll_prev"][i], ind["vol"][i], ind["vol_sma"][i]
    if not np.all(np.isfinite([sr, c, a, hh, ll])) or a <= 0:
        return None
    if int(ind["close_time_s"][i]) >= int(ind["s_end"][i]) - int(p["no_entry_last_min"]) * 60:
        return None
    use_vol = bool(ind["use_volume"][i])
    vol_ok = (not use_vol) or (np.isfinite(vs) and v > vs)
    thr = float(p["threshold"])
    d = 0
    if sr > thr and c > hh and vol_ok:
        d = 1
    elif sr < -thr and c < ll and vol_ok:
        d = -1
    if d == 0:
        return None
    gt, side = (">", "max") if d > 0 else ("<", "min")
    why = f"povrat sesije {sr * 100:+.3f} % ({gt} {d * thr * 100:+.2f} %), close {c:.5g} {gt} {side}"
    why += f" {p['lookback']} svijeće"
    why += f" {(hh if d > 0 else ll):.5g}"
    why += f", volumen {v:.4g} > SMA {vs:.4g}" if use_vol else ", bez volumena (nema podataka)"
    sl = calculate_stop_loss(float(c), d, float(a), p)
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
            "session_open": float(ind["session_open"][i]),
            "session_return": float(sr),
            "hh_prev": float(hh),
            "ll_prev": float(ll),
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
    sl = calculate_stop_loss(entry, sig.direction, sig.atr, p)
    return sl, calculate_take_profit(entry, sl, sig.direction, p)


def manage_open_position(pos: C.Position, ind: C.Arr, i: int, p: dict[str, Any], phase: str) -> C.Exit | None:
    return C.session_exit(pos, ind, i, phase)


def backtest(df: pd.DataFrame, instrument: str, p: dict[str, Any], cfg: dict[str, Any]) -> dict[str, Any]:
    import sys

    return C.run_engine(calculate_indicators(df, p, cfg, instrument), sys.modules[__name__], instrument, p, cfg)  # type: ignore[arg-type]
