"""Round 72: search for a bias with real directional skill (17 candidates x 5 markets + pooled).

Pre-registered in docs/EXPERIMENTS.md. PYTHONPATH=. python -m lab.ict72
"""

from __future__ import annotations

import json
import math
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from lab import ict66 as Z
from lab import ict71 as D
from lab.ict64 import HD, YEARS


def _ttest(x: np.ndarray) -> tuple[float, float]:
    """t statistic and two-sided p (normal approximation; n >= 30 everywhere it is used)."""
    n = len(x)
    sd = float(np.std(x, ddof=1)) if n > 1 else 0.0
    if sd == 0:
        return 0.0, 1.0
    t = float(np.mean(x) / (sd / np.sqrt(n)))
    return t, float(math.erfc(abs(t) / math.sqrt(2)))


OUT = Path(__file__).resolve().parent / "output" / "ict72"
NY = "America/New_York"
# name -> window start (minutes after midnight NY)
WINDOW = {
    **{k: 0 for k in ("tsmom5", "tsmom20", "tsmom60", "tsmom120", "pd_dir", "pd_clv", "wtd", "pw_dir", "donch20")},
    "dphase_d": 0,
    "asia": 0,
    "london": 420,
    "overnight": 570,
    "first30": 600,
    "first60": 630,
    "mo_0830": 510,
    "mo_0930": 570,
}


def daily_table(inst: str, m1: pd.DataFrame) -> pd.DataFrame:
    ts = m1.index.tz_convert(NY).tz_localize(None)
    o, h, lo, c = (m1[k].to_numpy() for k in ("open", "high", "low", "close"))
    tsv = ts.as_unit("ns").asi8
    day = ts.normalize()
    dates = pd.DatetimeIndex(pd.unique(day))
    dates = dates[dates.dayofweek < 5]

    def px_at(mins: int, prev_day: bool = False) -> np.ndarray:
        base = dates - pd.Timedelta(days=1) if prev_day else dates
        tgt = (base + pd.Timedelta(minutes=mins)).as_unit("ns").asi8
        i = np.searchsorted(tsv, tgt)
        ok = (i < len(tsv)) & (np.minimum(i, len(tsv) - 1) >= 0)
        i = np.minimum(i, len(tsv) - 1)
        ok &= (tsv[i] - tgt) < 30 * 60 * 10**9
        return np.where(ok, o[i], np.nan)

    def close_before(mins: int, prev_day: bool = False) -> np.ndarray:
        base = dates - pd.Timedelta(days=1) if prev_day else dates
        tgt = (base + pd.Timedelta(minutes=mins)).as_unit("ns").asi8
        i = np.searchsorted(tsv, tgt) - 1
        ok = i >= 0
        i = np.maximum(i, 0)
        ok &= (tgt - tsv[i]) < 30 * 60 * 10**9
        return np.where(ok, c[i], np.nan)

    g = pd.DataFrame({"o": o, "h": h, "l": lo, "c": c}, index=day).groupby(level=0)
    dd = pd.DataFrame({"open": g.o.first(), "high": g.h.max(), "low": g.l.min(), "close": g.c.last()}).reindex(dates)
    out = pd.DataFrame(index=dates)
    out["inst"] = inst
    rng = dd.high - dd.low
    out["atr"] = rng.rolling(20).mean().shift(1)
    cl = dd.close
    for L in (5, 20, 60, 120):
        out[f"tsmom{L}"] = np.sign(cl.shift(1) - cl.shift(1 + L))
    out["pd_dir"] = np.sign(cl.shift(1) - dd.open.shift(1))
    out["pd_clv"] = np.sign(cl.shift(1) - ((dd.high + dd.low) / 2).shift(1))
    wk = (dates - pd.to_timedelta(dates.dayofweek, unit="D")).normalize()
    wopen = dd.open.groupby(wk).transform("first")
    first_of_week = pd.Series(wk, index=dates).ne(pd.Series(wk, index=dates).shift(1))
    out["wtd"] = np.where(first_of_week, 0, np.sign(cl.shift(1) - wopen))
    wser = dd.groupby(wk).agg({"open": "first", "close": "last"})
    pw = np.sign(wser.close - wser.open).shift(1)
    out["pw_dir"] = pw.reindex(wk).to_numpy()
    hi20, lo20 = dd.high.rolling(20).max().shift(1), dd.low.rolling(20).min().shift(1)
    ev = pd.Series(np.where(cl > hi20, 1, np.where(cl < lo20, -1, np.nan)), index=dates).ffill()
    out["donch20"] = ev.shift(1).fillna(0)
    # daily D-phase (loose definition from round 71), known at the day's open
    keys = D.cycle_keys(ts)
    L_ = D.Level(keys["d"], o, h, lo, c, False)
    dph = pd.Series(L_.dir, index=pd.DatetimeIndex(pd.to_datetime(L_.key)))
    out["dphase_d"] = dph.reindex(dates).fillna(0).to_numpy()
    p0000 = px_at(0)
    out["asia"] = np.sign(p0000 - px_at(18 * 60, prev_day=True))
    p0700 = px_at(420)
    out["london"] = np.sign(p0700 - p0000)
    p0930 = px_at(570)
    out["overnight"] = np.sign(p0930 - close_before(16 * 60, prev_day=True))
    p1000, p1030, p0830 = px_at(600), px_at(630), px_at(510)
    out["first30"] = np.sign(p1000 - p0930)
    out["first60"] = np.sign(p1030 - p0930)
    out["mo_0830"] = np.sign(p0830 - p0000)
    out["mo_0930"] = np.sign(p0930 - p0000)
    p1600 = close_before(16 * 60)
    starts = {0: p0000, 420: p0700, 570: p0930, 600: p1000, 630: p1030, 510: p0830}
    for w, p in starts.items():
        out[f"ret_{w}"] = (p1600 - p) / out.atr
        out[f"px_{w}"] = p
    out["year"] = dates.year
    return out


def _one_sided(x: np.ndarray, sign: int) -> float:
    if len(x) < 3:
        return 1.0
    t, p2 = _ttest(x)
    return float(p2 / 2 if np.sign(t) == sign else 1 - p2 / 2)


def run() -> dict[str, Any]:
    from engine.costs import COSTS
    from engine.data import load_m1

    tabs = []
    for k, v in HD.items():
        t = daily_table(k, load_m1(v, YEARS))
        t["cost_atr"] = COSTS[k].round_trip / t.atr
        tabs.append(t)
    allt = pd.concat(tabs)
    groups = [*HD, "pooled"]
    hyps: list[dict[str, Any]] = []
    for b, w in WINDOW.items():
        for gname in groups:
            x = allt if gname == "pooled" else allt[allt.inst == gname]
            y = (x[b] * x[f"ret_{w}"]).where(x[b] != 0)
            ok = y.notna() & np.isfinite(y)
            x, y = x[ok], y[ok]
            tr = y[x.year <= 2023].to_numpy()
            if len(tr) < 30:
                continue
            tt, p2 = _ttest(tr)
            hyps.append(
                {
                    "bias": b,
                    "market": gname,
                    "n_train": len(tr),
                    "train_mean_atr": float(tr.mean()),
                    "train_hit": float((tr > 0).mean()),
                    "p_train_2s": float(p2),
                    "_x": x,
                    "_y": y,
                }
            )
    p = np.array([h["p_train_2s"] for h in hyps])
    ok = Z.bh(p, 0.10)
    surv = []
    for hy, flag in zip(hyps, ok, strict=True):
        hy["train_bh_pass"] = bool(flag)
        if flag:
            s = int(np.sign(hy["train_mean_atr"]))
            va = hy["_y"][hy["_x"].year == 2024].to_numpy()
            hy["val_mean_atr"] = float(va.mean()) if len(va) else None
            hy["p_val"] = _one_sided(va, s)
            if len(va) and np.sign(va.mean()) == s and hy["p_val"] < 0.05:
                surv.append(hy)
    k = len(surv)
    for hy in surv:
        s = int(np.sign(hy["train_mean_atr"]))
        te_mask = hy["_x"].year == 2025
        te = hy["_y"][te_mask].to_numpy()
        hy["test_mean_atr"] = float(te.mean()) if len(te) else None
        hy["p_test"] = _one_sided(te, s)
        hy["passes"] = bool(len(te) >= 30 and np.sign(te.mean()) == s and hy["p_test"] < 0.05 / k)
        net = s * te - hy["_x"].cost_atr[te_mask].to_numpy()
        hy["test_net_trade_atr"] = float(net.mean()) if len(net) else None
    for hy in hyps:
        hy.pop("_x")
        hy.pop("_y")
    ranked = sorted(hyps, key=lambda h: h["p_train_2s"])
    res = {
        "round": 72,
        "n_hypotheses": len(hyps),
        "n_train_bh_pass": int(sum(h["train_bh_pass"] for h in hyps)),
        "n_val_survivors": k,
        "passes": [f"{h['bias']}|{h['market']}" for h in surv if h.get("passes")],
        "survivors": surv,
        "top15_train": ranked[:15],
        "pooled": [h for h in hyps if h["market"] == "pooled"],
    }
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "report.json").write_text(json.dumps(res, indent=2, default=str))
    return res


if __name__ == "__main__":
    r = run()
    print(json.dumps({k: v for k, v in r.items() if k not in ("top15_train", "pooled")}, indent=1, default=str))
    for h in r["top15_train"]:
        print(
            h["bias"],
            h["market"],
            h["n_train"],
            round(h["train_mean_atr"], 4),
            round(h["train_hit"], 3),
            round(h["p_train_2s"], 4),
            h["train_bh_pass"],
        )
