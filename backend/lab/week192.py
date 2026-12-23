"""Krug 192: „n tjedana zaredom pad → LONG“ na 9 NASDAQ US sektora (neviđeno u krugu 190), mehanika kruga 138.

PYTHONPATH=. python -m lab.week192 <scratchpad>  → lab/output/week192.json
"""

from __future__ import annotations

import json
import random
import sys
from pathlib import Path

import numpy as np
import pandas as pd

from engine.stats import p_value_positive_mean
from lab.hunt138 import _close_only, trade_list
from lab.rsi81 import read

O = Path(__file__).parent / "output"
SECT = ["10", "15", "20", "30", "35", "50", "55", "60", "65"]
COST, SWAP = 0.0003, 0.0002
A, B, MID = (
    pd.Timestamp("2012-01-01", tz="UTC"),
    pd.Timestamp("2026-12-01", tz="UTC"),
    pd.Timestamp("2019-01-01", tz="UTC"),
)
IDEA = {"stop_atr": 2.0, "target_r": 1.5, "max_bars": 30}


def sig(df: pd.DataFrame, n: int) -> np.ndarray:
    w = df["close"].resample("W-FRI").last().dropna()
    st = ((w.diff() < 0).astype(int).rolling(n).sum() == n).astype(float)
    st = st.where(st.diff() != 0)  # samo prvi tjedan kad niz dosegne n → jedan signal po nizu
    st.index = st.index + pd.Timedelta(days=3)  # poznato od ponedjeljka
    first = st[st == 1].index
    out = np.zeros(len(df), int)
    pos = df.index.searchsorted(first)
    out[pos[pos < len(df)]] = 1
    return out


def run(sets: dict, n: int, rand: random.Random | None = None) -> pd.DataFrame:
    rows = []
    for k, df in sets.items():
        s = sig(df, n)
        if rand is not None:
            idx = np.where((df.index >= A) & (df.index < B))[0][:-35]
            s = np.zeros(len(df), int)
            s[rand.sample(list(idx), int(sig(df, n)[(df.index >= A) & (df.index < B)].sum()))] = 1
        for t in trade_list(df, {**IDEA, "direction": "long"}, COST, SWAP, s):
            if A <= t["signal_ts"] < B:
                rows.append({"sec": k, "ts": t["signal_ts"], "r": t["net_r"]})
    return pd.DataFrame(rows)


def main(scratch: str) -> None:
    sp = Path(scratch) / "fred103"
    sets = {c: _close_only(read(sp, f"NASDAQNQUSB{c}").loc[:"2026-11-30"]) for c in SECT}
    res = {}
    for n in (3, 4):
        t = run(sets, n)
        m = t.groupby(t.ts.dt.tz_localize(None).dt.to_period("M")).r.sum()
        m = m.reindex(pd.period_range("2012-01", "2026-11", freq="M"), fill_value=0.0)
        rng = random.Random(192)
        ctrl = [run(sets, n, rng).r.mean() for _ in range(500)]
        pos, neg = t.r[t.r > 0].sum(), -t.r[t.r < 0].sum()
        res[f"n{n}"] = {
            "n": len(t),
            "mean_r": float(t.r.mean()),
            "win": float((t.r > 0).mean()),
            "pf": float(pos / neg),
            "p_month_sum": float(p_value_positive_mean(m.to_numpy())),
            "halves": [float(t[t.ts < MID].r.mean()), float(t[t.ts >= MID].r.mean())],
            "sectors_pos": int((t.groupby("sec").r.mean() > 0).sum()),
            "by_sector": {k: float(v) for k, v in t.groupby("sec").r.mean().items()},
            "ctrl_p95": float(np.percentile(ctrl, 95)),
            "ctrl_mean": float(np.mean(ctrl)),
        }
        r = res[f"n{n}"]
        r["prolaz"] = bool(
            r["n"] >= 100
            and r["mean_r"] > 0
            and r["p_month_sum"] < 0.05
            and min(r["halves"]) > 0
            and r["sectors_pos"] >= 6
            and r["mean_r"] > r["ctrl_p95"]
        )
        print(n, {k: v for k, v in r.items() if k != "by_sector"})
    (O / "week192.json").write_text(json.dumps(res, indent=1, default=float))


if __name__ == "__main__":
    main(sys.argv[1])
