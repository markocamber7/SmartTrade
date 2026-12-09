"""Round 81: Connors RSI(2) mean reversion, post-publication (pre-registered in docs/EXPERIMENTS.md).

PYTHONPATH=. python -m lab.rsi81 <fred81_dir> <fred73_dir>
"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from lab.orb49 import stats
from lab.tsmom73 import FX

OUT = Path(__file__).resolve().parent / "output" / "rsi81"
POST = "2009-01-01"
ALPHA = 0.05 / 4
IDX_COST, IDX_SWAP = 0.0003, 0.0002
FX_COST, FX_SWAP = 0.0002, 0.0001


def read(d: Path, sid: str) -> pd.Series:
    df = pd.read_csv(d / f"{sid}.csv")
    s = pd.to_numeric(df.iloc[:, 1], errors="coerce")
    s.index = pd.to_datetime(df.iloc[:, 0])
    return s.dropna()


def rsi2(c: pd.Series) -> pd.Series:
    d = c.diff()
    up = d.clip(lower=0).ewm(alpha=0.5, adjust=False).mean()
    dn = (-d.clip(upper=0)).ewm(alpha=0.5, adjust=False).mean()
    return 100 - 100 / (1 + up / dn.replace(0, np.nan))


def trades(
    c: pd.Series, thr: float, sym: bool, lag: int = 0, cost=IDX_COST, swap=IDX_SWAP, cost_px: float | None = None
) -> pd.DataFrame:
    """Signal on close t; enter on close t+lag; exit on first close beyond SMA5 after entry."""
    c = c.dropna()
    r = rsi2(c).to_numpy()
    s200 = c.rolling(200).mean().to_numpy()
    s5 = c.rolling(5).mean().to_numpy()
    px, t = c.to_numpy(), c.index
    out = []
    i, n = 200, len(px)
    while i < n - lag - 1:
        side = 0
        if px[i] > s200[i] and r[i] < thr:
            side = 1
        elif sym and px[i] < s200[i] and r[i] > 100 - thr:
            side = -1
        if side == 0:
            i += 1
            continue
        e = i + lag
        j = e + 1
        while j < n and not ((px[j] - s5[j]) * side > 0):
            j += 1
        if j >= n:
            break
        nights = (t[j] - t[e]).days
        gross = side * (px[j] / px[e] - 1)
        c_rt = cost_px / px[e] if cost_px is not None else cost
        out.append(
            {
                "t_sig": t[i],
                "t_in": t[e],
                "t_out": t[j],
                "side": side,
                "days": j - e,
                "gross": gross,
                "net": gross - c_rt - swap * nights,
            }
        )
        i = j + 1
    return pd.DataFrame(out)


def control(c: pd.Series, tr: pd.DataFrame, sym: bool, rng, cost=IDX_COST, swap=IDX_SWAP, n_perm=1000) -> np.ndarray:
    """Mean net of random entries on days with the same trend filter and the same holding lengths."""
    c = c.dropna()
    px = c.to_numpy()
    s200 = c.rolling(200).mean().to_numpy()
    t = c.index
    up = np.where(px > s200)[0]
    dn = np.where(px < s200)[0]
    hold = tr.days.to_numpy()
    sides = tr.side.to_numpy()
    lo = np.searchsorted(t, tr.t_in.min())
    up, dn = up[up >= lo], dn[dn >= lo]
    out = np.empty(n_perm)
    for k in range(n_perm):
        vals = []
        for h, sd in zip(hold, sides, strict=True):
            pool = up if sd > 0 else dn
            e = pool[rng.integers(len(pool))]
            j = min(e + h, len(px) - 1)
            vals.append(sd * (px[j] / px[e] - 1) - cost - swap * (t[j] - t[e]).days)
        out[k] = np.mean(vals)
    return out


def evaluate(name: str, c: pd.Series, lo: str, min_n: int, sym: bool, rng, **kw) -> dict[str, Any]:
    c = c[c.index >= pd.Timestamp(lo) - pd.Timedelta(days=420)]  # warm-up for SMA200
    full = trades(c, 10, sym, **kw)
    full = full[full.t_sig >= lo].reset_index(drop=True)
    st = stats(full.net.to_numpy())
    half = len(full) // 2
    h1, h2 = full.net.iloc[:half].mean(), full.net.iloc[half:].mean()
    ctrl = control(c, full, sym, rng, kw.get("cost", IDX_COST), kw.get("swap", IDX_SWAP)) if len(full) else None
    lag = trades(c, 10, sym, lag=1, **kw)
    lag = lag[lag.t_sig >= lo]
    plateau = {}
    for thr in (5, 10, 15, 20, 25):
        x = trades(c, thr, sym, **kw)
        x = x[x.t_sig >= lo]
        plateau[thr] = float(x.net.mean()) if len(x) else None
    p95 = float(np.percentile(ctrl, 95)) if ctrl is not None else None
    suspect = bool(st.get("n") and ((st["pf"] or 0) > 2 or st["win"] > 0.7))
    ok = bool(
        st.get("n", 0) >= min_n
        and st["mean_r"] > 0
        and st["p"] < ALPHA
        and h1 > 0
        and h2 > 0
        and (st["without_top5"] or -1) > 0
        and p95 is not None
        and st["mean_r"] > p95
        and len(lag)
        and lag.net.mean() > 0
        and sum(v is not None and v > 0 for v in plateau.values()) >= 4
    )
    yrs = full.groupby(full.t_sig.dt.year).net.agg(["count", "mean", "sum"])
    return {
        "name": name,
        "stats_net_pct": {
            k: (v * 100 if k in ("mean_r", "total_r", "without_top5") and v is not None else v) for k, v in st.items()
        },
        "gross_mean_pct": float(full.gross.mean() * 100) if len(full) else None,
        "halves_pct": [float(h1 * 100), float(h2 * 100)],
        "control_mean_pct": float(ctrl.mean() * 100) if ctrl is not None else None,
        "control_p95_pct": p95 * 100 if p95 is not None else None,
        "lag1_mean_pct": float(lag.net.mean() * 100) if len(lag) else None,
        "plateau_pct": {k: (v * 100 if v is not None else None) for k, v in plateau.items()},
        "avg_days": float(full.days.mean()) if len(full) else None,
        "suspect_check_needed": suspect,
        "passes_criteria": ok,
        "by_year": {int(y): [int(r["count"]), round(r["mean"] * 100, 3)] for y, r in yrs.iterrows()},
    }


def hist_daily(sym: str) -> pd.Series:
    from engine.data import load_m1

    m1 = load_m1(sym, [2022, 2023, 2024, 2025])
    loc = m1.close.copy()
    loc.index = loc.index.tz_convert("America/New_York")
    loc = loc[(loc.index.hour * 60 + loc.index.minute) < 16 * 60]
    return loc.groupby(loc.index.date).last().rename(index=pd.Timestamp)


def run(d81: Path, d73: Path) -> dict[str, Any]:
    from engine.costs import COSTS

    rng = np.random.default_rng(81)
    res: dict[str, Any] = {"round": 81, "alpha": ALPHA}
    ndx = read(d81, "NASDAQ100")
    res["P1_ndx_post"] = evaluate("NASDAQ100 2009-2026", ndx, POST, 100, False, rng)
    pre = trades(ndx[ndx.index < POST], 10, False)
    res["P1_ndx_pre_info"] = {**stats(pre.net.to_numpy()), "mean_pct": float(pre.net.mean() * 100)}
    res["P2_spx"] = evaluate("SP500 2016-2026", read(d81, "SP500"), "2017-10-01", 50, False, rng)
    res["P2_djia_info"] = evaluate("DJIA 2016-2026", read(d81, "DJIA"), "2017-10-01", 50, False, rng)
    p3 = {}
    for k, hd in (("US500", "SPXUSD"), ("US100", "NSXUSD")):
        c = hist_daily(hd)
        x = trades(c, 10, False, cost_px=COSTS[k].round_trip)
        p3[k] = {
            **stats(x.net.to_numpy()),
            "mean_pct": float(x.net.mean() * 100) if len(x) else None,
            "gross_pct": float(x.gross.mean() * 100) if len(x) else None,
        }
    res["P3_cfd"] = p3
    # S1 FX pooled
    fx_tr = []
    for a, (sid, inv) in FX.items():
        s = read(d73, sid)
        s = 1 / s if inv else s
        s = s[s.index >= pd.Timestamp(POST) - pd.Timedelta(days=420)]
        x = trades(s, 10, True, cost=FX_COST, swap=FX_SWAP)
        x = x[x.t_sig >= POST]
        x["asset"] = a
        fx_tr.append(x)
    fx = pd.concat(fx_tr, ignore_index=True).sort_values("t_sig")
    st = stats(fx.net.to_numpy())
    half = len(fx) // 2
    res["S1_fx"] = {
        "stats_net_pct": {**st, "mean_pct": float(fx.net.mean() * 100)},
        "halves_pct": [float(fx.net.iloc[:half].mean() * 100), float(fx.net.iloc[half:].mean() * 100)],
        "by_asset_pct": {a: [int(len(g)), round(float(g.net.mean() * 100), 4)] for a, g in fx.groupby("asset")},
        "passes_criteria": bool(
            st["mean_r"] > 0
            and st["p"] < ALPHA
            and fx.net.iloc[:half].mean() > 0
            and fx.net.iloc[half:].mean() > 0
            and (st["without_top5"] or -1) > 0
        ),
    }
    xau = hist_daily("XAUUSD")
    res["S2_gold"] = evaluate(
        "XAUUSD 2022-2025", xau, "2022-10-20", 50, True, rng, cost_px=COSTS["XAUUSD"].round_trip, swap=IDX_SWAP
    )
    p1 = res["P1_ndx_post"]
    res["indices_work"] = bool(
        p1["passes_criteria"]
        and res["P2_spx"]["stats_net_pct"].get("mean_r", -1) > 0
        and all((v.get("mean_pct") or -1) > 0 for v in p3.values())
    )
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "report.json").write_text(json.dumps(res, indent=2, default=str))
    return res


if __name__ == "__main__":
    r = run(Path(sys.argv[1]), Path(sys.argv[2]))
    print(json.dumps(r, indent=1, default=str)[:6000])
