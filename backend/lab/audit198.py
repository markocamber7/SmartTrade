"""Krug 198: engine audit — can our simulators see an edge that is really there, and do they invent one that is not?

1. Null: random-walk minutes (no edge), zero cost -> every strategy's mean gross R must be ~0.
2. Planted edge: the same random walk, but after every EMA signal price drifts in the signal's direction;
   the simulator must report a clearly positive R.
3. Same-bar ambiguity: on real PAXG, trades whose SL and TP both sit inside one bar are re-resolved with 1m data
   (which came first) to measure how much "SL first" costs.
4. ICT zoo (round 66 code) on the random walk: gross R and its random-direction control must both be ~0.

PYTHONPATH=. python -m lab.audit198
"""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd

from lab import ict66
from lab import tsb197 as S
from lab.of193 import minutes

OUT = Path(__file__).parent / "output" / "audit198.json"


def walk(n_days: int, seed: int, start_px: float = 2000.0, vol_day: float = 0.01) -> pd.DataFrame:
    rng = np.random.default_rng(seed)
    idx = pd.date_range("2021-01-04", periods=n_days * 1440, freq="1min", tz="UTC")
    idx = idx[idx.weekday < 5]
    sd = vol_day / np.sqrt(1440)
    lr = rng.normal(0, sd, (len(idx), 4))  # four sub-steps per minute for o/h/l/c
    path = start_px * np.exp(np.cumsum(lr.ravel())).reshape(-1, 4)
    o, c = path[:, 0], path[:, 3]
    return pd.DataFrame({"open": o, "high": path.max(axis=1), "low": path.min(axis=1), "close": c}, index=idx)


def mean_ci(r: list[float]) -> dict:
    a = np.array(r)
    if len(a) < 2:
        return {"n": len(a)}
    se = a.std(ddof=1) / np.sqrt(len(a))
    return {
        "n": len(a),
        "mean_r": round(float(a.mean()), 4),
        "ci95": [round(float(a.mean() - 2 * se), 4), round(float(a.mean() + 2 * se), 4)],
    }


def null_test(m: pd.DataFrame) -> dict:
    out = {}
    for name, fn in S.STRATS.items():
        b, sigs = fn(m)
        out[name] = mean_ci([r for _, r in S.simulate(b, sigs, 0.0, 2.0)])
    return out


def planted(m: pd.DataFrame, drift_atr: float = 1.0) -> dict:
    """Plant an edge: after every EMA cross signal, add a linear drift of drift_atr × ATR over the next 20 M15 bars."""
    b, sigs = S.s_ema(m)
    a = S.atr(b)
    add = np.zeros(len(m))
    pos = m.index.searchsorted(b.index)
    for t, d, _ in sigs:
        if t + 21 >= len(b):
            continue
        s0, s1 = pos[t + 1], pos[t + 21]
        ramp = np.linspace(0, d * drift_atr * a[t], s1 - s0)
        add[s0:s1] += ramp
        add[s1:] += d * drift_atr * a[t]
    m2 = m.copy()
    for k in ("open", "high", "low", "close"):
        m2[k] = m[k] + add
    b2, sigs2 = S.s_ema(m2)
    return {
        "signals_before": len(sigs),
        "signals_after": len(sigs2),
        "r": mean_ci([r for _, r in S.simulate(b2, sigs2, 0.0, 2.0)]),
    }


def ambiguity(m: pd.DataFrame) -> dict:
    out = {}
    for name in ("EMA", "ORB", "ST"):
        b, sigs = S.STRATS[name](m)
        o, h, lo, c = (b[k].to_numpy() for k in ("open", "high", "low", "close"))
        step = b.index[1] - b.index[0] if len(b) > 1 else pd.Timedelta("15min")
        both = flips = 0
        diff = []
        busy = -1
        for t, d, sl in sigs:
            if t <= busy or t >= len(c) - 1:
                continue
            entry = c[t]
            risk = abs(entry - sl)
            if risk <= 0 or (d > 0 and sl >= entry) or (d < 0 and sl <= entry):
                continue
            tp = entry + d * 2 * risk
            end = min(t + S.HOLD, len(c) - 1)
            busy = end
            for j in range(t + 1, end + 1):
                hit_sl = (d > 0 and lo[j] <= sl) or (d < 0 and h[j] >= sl)
                hit_tp = (d > 0 and h[j] >= tp) or (d < 0 and lo[j] <= tp)
                if hit_sl and hit_tp:
                    both += 1
                    mm = m.loc[b.index[j] : b.index[j] + step - pd.Timedelta("1min")]
                    for _, row in mm.iterrows():
                        s_ = (d > 0 and row.low <= sl) or (d < 0 and row.high >= sl)
                        t_ = (d > 0 and row.high >= tp) or (d < 0 and row.low <= tp)
                        if t_ and not s_:
                            flips += 1
                            diff.append(3.0)  # -1R became +2R
                            break
                        if s_:
                            break
                    busy = j
                    break
                if hit_sl or hit_tp:
                    busy = j
                    break
        n = sum(1 for _ in S.simulate(b, sigs, 0.0, 2.0))
        out[name] = {
            "trades": n,
            "sl_and_tp_same_bar": both,
            "tp_was_first_on_1m": flips,
            "r_bias_per_trade": round(sum(diff) / max(n, 1), 4),
        }
    return out


def ict_null(m: pd.DataFrame) -> dict:
    df = ict66.market_trades("RW", m, 0.0, np.random.default_rng(198))
    return {
        e: {
            "gross": mean_ci(df[df.entry == e].gross_r.dropna().tolist()),
            "ctrl": mean_ci(df[df.entry == e].ctrl_r.dropna().tolist()),
        }
        for e in (*ict66.ENTRIES, "sb")
    }


def main() -> None:
    rw = walk(700, 198)
    res = {"null_tsb197": null_test(rw)}
    print("null", json.dumps(res["null_tsb197"]), flush=True)
    res["planted_ema"] = planted(rw)
    print("planted", json.dumps(res["planted_ema"]), flush=True)
    res["ict66_null"] = ict_null(rw)
    print("ict_null", json.dumps(res["ict66_null"]), flush=True)
    res["ambiguity_paxg"] = ambiguity(minutes("PAXGUSDT").loc["2022-01-01":"2022-12-31"])
    print("ambiguity", json.dumps(res["ambiguity_paxg"]), flush=True)
    OUT.write_text(json.dumps(res, indent=1))
    print("AUDIT198_DONE", flush=True)


if __name__ == "__main__":
    main()
