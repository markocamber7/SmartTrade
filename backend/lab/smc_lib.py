"""Round 37D: CHoCH entries from the open-source `smartmoneyconcepts` library (pip, v0.0.27), tested without look-ahead.

The library computes swings with a centred window and then filters/forces swings using the whole series, so a single
call on the full history sees the future. Here it is called at every bar on the trailing WINDOW bars only, swings in
the last SWING bars (not yet confirmable, incl. the forced last-bar swing) are removed, and a signal is taken only when
the library reports a CHoCH whose breaking candle is the current bar. Pre-registered in docs/EXPERIMENTS.md (Krug 37).

    PYTHONPATH=backend <ml-venv>/bin/python -m lab.smc_lib
"""

from __future__ import annotations

import contextlib
import io
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

from engine.stats import p_value_positive_mean
from lab.spec5.common import cost_price

SWING = 10
WINDOW = 300
TP_R = 2.0
MAX_HOLD = 48
ALPHA = 0.05 / 4
OUT = Path(__file__).resolve().parent / "output" / "ai_tools"


def h1(symbol: str) -> pd.DataFrame:
    f = OUT / f"smc_{symbol}_H1.pkl"
    if f.exists():
        return pd.read_pickle(f)
    if symbol.endswith("USDT"):
        from lab.ai_tools import binance_h1

        df = binance_h1(symbol, pd.Timestamp("2022-01-01", tz="UTC"), pd.Timestamp("2026-01-01", tz="UTC"))
    else:
        from engine.data import load_m1, resample

        df = resample(load_m1(symbol, [2022, 2023, 2024, 2025]), "H1")
    df = df[["open", "high", "low", "close"]].dropna()
    OUT.mkdir(parents=True, exist_ok=True)
    df.to_pickle(f)
    return df


def signals(df: pd.DataFrame) -> list[tuple[int, int, float]]:
    """(bar index of the breaking candle, direction, stop level) — causal."""
    from smartmoneyconcepts import smc

    out = []
    o = df.reset_index(drop=True)
    for t in range(WINDOW, len(o)):
        w = o.iloc[t - WINDOW + 1 : t + 1].reset_index(drop=True)
        with contextlib.redirect_stdout(io.StringIO()):
            sw = smc.swing_highs_lows(w, swing_length=SWING)
        sw.loc[len(w) - SWING :, ["HighLow", "Level"]] = np.nan  # unconfirmed / forced swings
        if sw["HighLow"].notna().sum() < 4:
            continue
        with contextlib.redirect_stdout(io.StringIO()):
            bc = smc.bos_choch(w, sw, close_break=True)
        hit = bc[(bc["CHOCH"].fillna(0) != 0) & (bc["BrokenIndex"] == len(w) - 1)]
        if hit.empty:
            continue
        d = int(np.sign(hit["CHOCH"].iloc[-1]))
        lv = sw.dropna()
        opp = lv[lv["HighLow"] == (-1 if d > 0 else 1)]
        if opp.empty:
            continue
        out.append((t, d, float(opp["Level"].iloc[-1])))
    return out


def trades(df: pd.DataFrame, sym: str, sigs: list[tuple[int, int, float]]) -> list[dict]:
    o, h, lo, c = (df[k].to_numpy() for k in ("open", "high", "low", "close"))
    res, free_at = [], 0
    for t, d, sl in sigs:
        e = t + 1
        if e >= len(df) or e < free_at:
            continue
        entry = o[e]
        risk = (entry - sl) * d
        if risk <= 0:
            continue
        tp = entry + d * TP_R * risk
        exit_px, exit_i = c[min(e + MAX_HOLD - 1, len(df) - 1)], min(e + MAX_HOLD - 1, len(df) - 1)
        for i in range(e, min(e + MAX_HOLD, len(df))):
            stop_hit = lo[i] <= sl if d > 0 else h[i] >= sl
            tp_hit = h[i] >= tp if d > 0 else lo[i] <= tp
            if stop_hit:  # SL first when both are inside the bar; gap through the stop fills at the open
                exit_px = min(sl, o[i]) if d > 0 else max(sl, o[i])
                exit_i = i
                break
            if tp_hit:
                exit_px, exit_i = tp, i
                break
        gross = (exit_px - entry) * d
        net_r = (gross - cost_price(sym, entry)) / risk
        res.append({"t": int(df.index[t].timestamp()), "dir": d, "net_r": float(net_r)})
        free_at = exit_i + 1
    return res


def run() -> dict:
    out: dict = {"markets": {}}
    oos_all = []
    for sym in ["EURUSD", "GBPUSD", "BTCUSDT", "ETHUSDT"]:
        df = h1(sym)
        tr = trades(df, sym, signals(df))
        cut = df.index[int(len(df) * 0.7)].timestamp()
        ins = np.array([x["net_r"] for x in tr if x["t"] < cut])
        oos = np.array([x["net_r"] for x in tr if x["t"] >= cut])
        oos_all += list(oos)
        out["markets"][sym] = {
            "n_in": len(ins),
            "mean_in": float(ins.mean()) if len(ins) else None,
            "n_oos": len(oos),
            "mean_oos": float(oos.mean()) if len(oos) else None,
        }
        print(sym, out["markets"][sym], flush=True)
    r = np.array(oos_all)
    p = p_value_positive_mean(r) if len(r) >= 2 else 1.0
    out["oos"] = {"n": len(r), "mean_r": float(r.mean()) if len(r) else None, "p": p, "win": float((r > 0).mean())}
    out["passes"] = bool(len(r) >= 30 and r.mean() > 0 and p < ALPHA)
    (OUT / "smc_report.json").write_text(json.dumps(out, indent=1))
    print(json.dumps(out, indent=1))
    return out


if __name__ == "__main__":
    run() if len(sys.argv) < 2 else None
