"""Krug 136: tjedni TSMOM (pravilo kruga 119 M1) na altcoinima, svemir bez pristranosti preživljavanja (krug 51)."""

from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

from engine.stats import p_value_positive_mean
from lab.xsmom90 import load

OUT = Path(__file__).parent / "output" / "tsmomalt136"
SIDE = 0.0009
START = pd.Timestamp("2019-01-06", tz="UTC")
END = pd.Timestamp("2026-11-29", tz="UTC")
EXCL = {"BTCUSDT", "ETHUSDT"}


def weeks(close: pd.DataFrame, uni: pd.DataFrame) -> list[dict]:
    rows = []
    for t in close.index:
        if t.dayofweek != 6 or not (START <= t <= END - pd.Timedelta(days=7)):
            continue
        c0, past = close.loc[t], close.loc[t - pd.Timedelta(days=7)]
        elig = uni.loc[t] & c0.notna() & past.notna()
        names = [s for s in elig[elig].index if s not in EXCL]
        if len(names) < 10:
            continue
        win = close.loc[t : t + pd.Timedelta(days=7), names]
        r = (win.ffill().iloc[-1] / win.iloc[0] - 1).fillna(0.0)
        mom = c0[names] / past[names] - 1
        rows.append({"t": t, "names": names, "r": r.to_numpy(), "sig": np.sign(mom.to_numpy())})
    return rows


def portfolio(rows: list[dict], pos_fn) -> pd.DataFrame:
    prev: dict[str, float] = {}
    out = []
    for w in rows:
        pos = pos_fn(w)
        n = len(w["names"])
        wt = {s: p / n for s, p in zip(w["names"], pos, strict=True) if p != 0}
        turn = sum(abs(wt.get(s, 0) - prev.get(s, 0)) for s in set(wt) | set(prev))
        gross = float(np.sum(pos * w["r"]) / n)
        out.append({"t": w["t"], "net": gross - SIDE * turn, "bench": float(w["r"].mean())})
        rr = dict(zip(w["names"], w["r"], strict=True))
        prev = {s: v * (1 + rr[s]) / (1 + gross) for s, v in wt.items()}
    return pd.DataFrame(out).set_index("t")


def sharpe(x: pd.Series) -> float:
    return float(x.mean() / x.std() * np.sqrt(52))


def main() -> None:
    close, uni = load()
    rows = weeks(close, uni)
    df = portfolio(rows, lambda w: (w["sig"] > 0).astype(float))
    ls = portfolio(rows, lambda w: w["sig"].astype(float))
    rng = np.random.default_rng(136)
    ctrl = []
    for _ in range(500):
        c = portfolio(rows, lambda w: (rng.random(len(w["names"])) < (w["sig"] > 0).mean()).astype(float))
        ctrl.append(c["net"].mean())
    x = df["net"]
    half = len(x) // 2
    yrs = x.groupby(x.index.year).sum()
    eq = (1 + x).cumprod()
    res = {
        "weeks": len(x),
        "mean_pct": x.mean() * 100,
        "p": p_value_positive_mean(x.to_numpy()),
        "sharpe": sharpe(x),
        "sharpe_bench": sharpe(df["bench"]),
        "halves": [x.iloc[:half].mean() * 100, x.iloc[half:].mean() * 100],
        "years": {int(k): v * 100 for k, v in yrs.items()},
        "wo_top5_pct": np.sort(x.to_numpy())[:-5].mean() * 100,
        "ctrl_p95_pct": float(np.percentile(ctrl, 95)) * 100,
        "ctrl_mean_pct": float(np.mean(ctrl)) * 100,
        "maxdd_pct": float((eq / eq.cummax() - 1).min()) * 100,
        "bench_maxdd_pct": float(((1 + df["bench"]).cumprod() / (1 + df["bench"]).cumprod().cummax() - 1).min()) * 100,
        "ls_mean_pct": ls["net"].mean() * 100,
        "ls_p": p_value_positive_mean(ls["net"].to_numpy()),
        "avg_names": float(np.mean([len(w["names"]) for w in rows])),
        "exposure": float(np.mean([(w["sig"] > 0).mean() for w in rows])),
    }
    chk = {
        "mean>0": res["mean_pct"] > 0,
        "p<0.05": res["p"] < 0.05,
        "sharpe>bench": res["sharpe"] > res["sharpe_bench"],
        "halves>0": all(h > 0 for h in res["halves"]),
        "years>=5": sum(v > 0 for v in res["years"].values()) >= 5,
        "wo_top5>0": res["wo_top5_pct"] > 0,
        "above_ctrl95": res["mean_pct"] > res["ctrl_p95_pct"],
    }
    res["checks"] = chk
    res["pass"] = all(chk.values())
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "report.json").write_text(json.dumps(res, indent=1, default=float))
    json.dump(res, sys.stdout, indent=1, default=float)


if __name__ == "__main__":
    main()
