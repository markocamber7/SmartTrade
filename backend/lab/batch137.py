"""Krug 137: šest novih hipoteza (indeksi, forex, kripto, zlato); predregistrirano u docs/EXPERIMENTS.md.

PYTHONPATH=. python -m lab.batch137 <scratchpad>
"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from engine.stats import benjamini_hochberg, p_value_positive_mean
from lab import tsmom73 as T
from lab.fxmom98 import MARKUP, TC, monthly_excess
from lab.pub82 import cpi_monthly
from lab.rsi81 import read
from lab.tsmomalt136 import EXCL
from lab.volman122 import boot_p
from lab.xsmom90 import load as load_crypto

OUT = Path(__file__).parent / "output" / "batch137"
RNG = np.random.default_rng(137)


def sharpe(x, k: float) -> float:
    x = np.asarray(x, dtype=float)
    return float(x.mean() / x.std() * np.sqrt(k)) if x.std() > 0 else 0.0


def halves(x: pd.Series) -> list[float]:
    h = len(x) // 2
    return [float(x.iloc[:h].mean()), float(x.iloc[h:].mean())]


def wo_top5(x) -> float:
    return float(np.sort(np.asarray(x))[:-5].mean())


# ------------------------------------------------------------------ H1 Turnaround Tuesday
def tt(c: pd.Series, lo: str) -> pd.Series:
    c = c.dropna()
    out = {}
    for i in range(1, len(c) - 1):
        t, nx = c.index[i], c.index[i + 1]
        if t < pd.Timestamp(lo) or t.weekday() != 0 or nx.weekday() != 1:
            continue
        if c.iloc[i] < c.iloc[i - 1]:
            out[nx] = c.iloc[i + 1] / c.iloc[i] - 1 - 0.0003 - 0.0002
    return pd.Series(out)


def h1(sp: Path) -> dict[str, Any]:
    ndx = read(sp / "fred81", "NASDAQ100")
    spx = read(sp / "fred81", "SP500")
    x = tt(ndx, "2009-01-01")
    c = ndx.loc["2009-01-01":].dropna()
    day = (c.pct_change() - 0.0005).dropna().to_numpy()
    ctrl = [RNG.choice(day, len(x), replace=False).mean() for _ in range(1000)]
    spx_x = tt(spx, "2017-01-01")
    res = {
        "n": len(x),
        "mean_pct": x.mean() * 100,
        "p": p_value_positive_mean(x.to_numpy()),
        "win": float((x > 0).mean()),
        "halves": halves(x),
        "wo_top5": wo_top5(x),
        "ctrl_p95": float(np.percentile(ctrl, 95)),
        "spx_mean_pct": spx_x.mean() * 100,
        "spx_n": len(spx_x),
    }
    res["checks"] = {
        "n>=100": res["n"] >= 100,
        "mean>0": x.mean() > 0,
        "halves>0": min(res["halves"]) > 0,
        "wo_top5>0": res["wo_top5"] > 0,
        "above_ctrl": x.mean() > res["ctrl_p95"],
        "spx>0": spx_x.mean() > 0,
    }
    return res


# ------------------------------------------------------------------ H2 FX weekly cross-sectional reversal
def fx_weekly(sp: Path) -> pd.DataFrame:
    px, rates = T.load(sp / "fred73")
    w = pd.DataFrame({a: px[a] for a in T.FX}).resample("W-FRI").last()
    r = rates.resample("W-FRI").last().ffill() / 100
    spot = w.pct_change()
    carry = pd.DataFrame({a: (r[a] - r["USD"]).shift(1) / 52 for a in T.FX}).reindex(spot.index).ffill()
    return (spot + carry).loc["2012-06-01":"2026-11-30"]


def xs_rev(x: pd.DataFrame, perm: bool = False) -> pd.Series:
    out, prev = {}, pd.Series(0.0, index=x.columns)
    for i in range(1, len(x) - 1):
        f = x.iloc[i].dropna()
        if len(f) < 6:
            continue
        order = pd.Index(RNG.permutation(f.index.to_numpy())) if perm else f.sort_values().index
        w = pd.Series(0.0, index=x.columns)
        w[order[:3]], w[order[-3:]] = 1 / 3, -1 / 3
        out[x.index[i + 1]] = float((w * x.iloc[i + 1].fillna(0)).sum()) - TC * float((w - prev).abs().sum())
        prev = w
    return pd.Series(out)


def h2(sp: Path) -> dict[str, Any]:
    x = fx_weekly(sp)
    s = xs_rev(x).loc["2013-01-01":]
    ctrl = [xs_rev(x, True).loc["2013-01-01":].mean() for _ in range(200)]
    res = {
        "weeks": len(s),
        "mean_pct": s.mean() * 100,
        "p": p_value_positive_mean(s.to_numpy()),
        "sharpe": sharpe(s, 52),
        "halves": halves(s),
        "wo_top5": wo_top5(s),
        "ctrl_p95": float(np.percentile(ctrl, 95)),
    }
    res["checks"] = {
        "mean>0": s.mean() > 0,
        "sharpe>0.3": res["sharpe"] > 0.3,
        "halves>0": min(res["halves"]) > 0,
        "wo_top5>0": res["wo_top5"] > 0,
        "above_ctrl": s.mean() > res["ctrl_p95"],
    }
    return res


# ------------------------------------------------------------------ H3 FX carry + momentum + value
def rank_w(s: pd.DataFrame) -> pd.DataFrame:
    r = s.rank(axis=1)
    w = r.sub(r.mean(axis=1), axis=0)
    return w.div(w.abs().sum(axis=1) / 2, axis=0)


def h3(sp: Path) -> dict[str, Any]:
    x = monthly_excess(sp / "fred73")  # per-month total excess return, PeriodIndex
    px, rates = T.load(sp / "fred73")
    rm = rates.resample("MS").last().ffill()
    rm.index = rm.index.to_period("M")
    carry = pd.DataFrame({a: rm[a] - rm["USD"] for a in T.FX}).reindex(x.index)
    mom = (1 + x).rolling(12).apply(np.prod, raw=True) - 1
    cpi = cpi_monthly(sp / "fred81")
    me = pd.DataFrame({a: px[a].groupby(px[a].index.to_period("M")).last() for a in T.FX}).reindex(x.index)
    rer = np.log(me * cpi.reindex(x.index)[list(T.FX)].to_numpy() / cpi["USD"].reindex(x.index).to_numpy()[:, None])
    val = -(rer - rer.shift(60))

    def run(perm: bool) -> pd.Series:
        ws = []
        for sig in (carry, mom, val):
            s = sig.copy()
            if perm:
                s = s.apply(lambda row: pd.Series(RNG.permutation(row.to_numpy()), index=row.index), axis=1)
            ws.append(rank_w(s))
        avail = sum(w.notna().astype(int) for w in ws)
        W = sum(w.fillna(0) for w in ws).div(avail.replace(0, np.nan))
        W = W.where(avail == 3)
        out, prev = {}, pd.Series(0.0, index=x.columns)
        for i in range(len(x) - 1):
            w = W.iloc[i]
            if w.isna().any():
                continue
            nxt = x.iloc[i + 1].fillna(0)
            out[x.index[i + 1]] = (
                float((w * nxt).sum()) - TC * float((w - prev).abs().sum()) - MARKUP / 12 * float(w.abs().sum())
            )
            prev = w
        s = pd.Series(out)
        s.index = s.index.to_timestamp()
        return s

    full = run(False)
    test, train = full.loc["2013-01-01":"2025-03-31"], full.loc[:"2012-12-31"]
    ctrl = [sharpe(run(True).loc["2013-01-01":"2025-03-31"], 12) for _ in range(200)]
    yrs = test.groupby(test.index.year).sum()
    res = {
        "months": len(test),
        "mean_pct": test.mean() * 100,
        "p": p_value_positive_mean(test.to_numpy()),
        "sharpe": sharpe(test, 12),
        "train_sharpe": sharpe(train, 12),
        "train_months": len(train),
        "years_pos": int((yrs > 0).sum()),
        "years": len(yrs),
        "wo_top5": wo_top5(test),
        "ctrl_sharpe_p95": float(np.percentile(ctrl, 95)),
    }
    res["checks"] = {
        "mean>0": test.mean() > 0,
        "sharpe>0.3": res["sharpe"] > 0.3,
        "train>0": res["train_sharpe"] > 0,
        "years>=7": res["years_pos"] >= 7,
        "wo_top5>0": res["wo_top5"] > 0,
        "above_ctrl": res["sharpe"] > res["ctrl_sharpe_p95"],
    }
    return res


# ------------------------------------------------------------------ crypto helpers
def crypto() -> tuple[pd.DataFrame, pd.DataFrame]:
    close, uni = load_crypto()
    return close, uni


def h4(close: pd.DataFrame, uni: pd.DataFrame) -> dict[str, Any]:
    btc = close["BTCUSDT"]
    days = [d for d in close.index if pd.Timestamp("2019-01-01", tz="UTC") <= d < pd.Timestamp("2026-11-30", tz="UTC")]
    rows = []
    for t in days:
        nx = t + pd.Timedelta(days=1)
        elig = uni.loc[t] & close.loc[t].notna()
        names = [s for s in elig[elig].index if s not in EXCL]
        if len(names) < 10 or nx not in close.index:
            continue
        r = (close.loc[nx, names] / close.loc[t, names] - 1).fillna(0.0)
        rows.append({"t": nx, "sig": bool(btc.loc[t] > btc.loc[t - pd.Timedelta(days=1)]), "r": float(r.mean())})
    df = pd.DataFrame(rows).set_index("t")

    def strat(pos: np.ndarray) -> pd.Series:
        turn = np.abs(np.diff(np.concatenate([[0.0], pos])))
        return pd.Series(pos * df["r"].to_numpy() - 0.0009 * turn, index=df.index)

    s = strat(df["sig"].to_numpy().astype(float))
    frac = df["sig"].mean()
    ctrl = [strat((RNG.random(len(df)) < frac).astype(float)).mean() for _ in range(500)]
    yrs = s.groupby(s.index.year).sum()
    res = {
        "days": len(s),
        "mean_pct": s.mean() * 100,
        "p": p_value_positive_mean(s.to_numpy()),
        "sharpe": sharpe(s, 365),
        "sharpe_basket": sharpe(df["r"], 365),
        "halves": halves(s),
        "years": {int(k): v * 100 for k, v in yrs.items()},
        "wo_top5": wo_top5(s),
        "ctrl_p95": float(np.percentile(ctrl, 95)),
        "exposure": float(frac),
    }
    res["checks"] = {
        "mean>0": s.mean() > 0,
        "sharpe>basket": res["sharpe"] > res["sharpe_basket"],
        "halves>0": min(res["halves"]) > 0,
        "years>=5": int((yrs > 0).sum()) >= 5,
        "wo_top5>0": res["wo_top5"] > 0,
        "above_ctrl": s.mean() > res["ctrl_p95"],
    }
    return res


def managed(c: pd.Series) -> pd.DataFrame:
    r = c.pct_change()
    var = r.rolling(30).var()
    med = var.expanding(min_periods=365).median()
    w = (med / var).clip(upper=2).shift(1)  # known at close t, held over day t+1
    turn = w.diff().abs()
    vm = w * r - 0.0009 * turn - 0.10 / 365 * (w - 1).clip(lower=0)
    df = pd.DataFrame({"vm": vm, "bh": r}).loc["2019-01-01":"2026-11-30"].dropna()
    return df


def h5(close: pd.DataFrame) -> dict[str, Any]:
    per = {s: managed(close[s].dropna()) for s in ("BTCUSDT", "ETHUSDT")}
    vm = pd.concat({s: d["vm"] for s, d in per.items()}, axis=1).dropna().mean(axis=1)
    bh = pd.concat({s: d["bh"] for s, d in per.items()}, axis=1).dropna().mean(axis=1)
    p = boot_p(vm.to_numpy(), bh.to_numpy(), block=30)
    h = len(vm) // 2
    res = {
        "days": len(vm),
        "sharpe_vm": sharpe(vm, 365),
        "sharpe_bh": sharpe(bh, 365),
        "p": p,
        "coins": {s: sharpe(d["vm"], 365) - sharpe(d["bh"], 365) for s, d in per.items()},
        "halves": [
            sharpe(vm.iloc[:h], 365) - sharpe(bh.iloc[:h], 365),
            sharpe(vm.iloc[h:], 365) - sharpe(bh.iloc[h:], 365),
        ],
    }
    res["checks"] = {
        "diff>0": res["sharpe_vm"] > res["sharpe_bh"],
        "coins>0": min(res["coins"].values()) > 0,
        "halves>0": min(res["halves"]) > 0,
    }
    return res


# ------------------------------------------------------------------ H6 gold vs real yields
def h6(sp: Path) -> dict[str, Any]:
    k = json.loads((Path(__file__).parent / "output" / "cot115" / "PAXGUSDT_1d.json").read_text())
    g = pd.Series([float(x[4]) for x in k], index=pd.to_datetime([x[0] for x in k], unit="ms")).sort_index()
    ry = read(sp / "fred137", "DFII10")
    sig = (ry - ry.shift(20) < 0).reindex(g.index, method="ffill")  # FRED close of day t vs Binance close at 24:00
    r = g.pct_change().shift(-1)  # next day
    df = pd.DataFrame({"sig": sig, "r": r}).loc["2020-09-01":"2026-11-30"].dropna()
    pos = df["sig"].astype(float).to_numpy()

    def strat(p: np.ndarray) -> pd.Series:
        return pd.Series(p * df["r"].to_numpy() - 0.0005 * np.abs(np.diff(np.concatenate([[0.0], p]))), index=df.index)

    s = strat(pos)
    ctrl = [strat((RNG.random(len(df)) < pos.mean()).astype(float)).mean() for _ in range(500)]
    res = {
        "days": len(s),
        "mean_pct": s.mean() * 100,
        "p": p_value_positive_mean(s.to_numpy()),
        "sharpe": sharpe(s, 365),
        "sharpe_bh": sharpe(df["r"], 365),
        "halves": halves(s),
        "wo_top5": wo_top5(s),
        "ctrl_p95": float(np.percentile(ctrl, 95)),
        "exposure": float(pos.mean()),
    }
    res["checks"] = {
        "mean>0": s.mean() > 0,
        "sharpe>bh": res["sharpe"] > res["sharpe_bh"],
        "halves>0": min(res["halves"]) > 0,
        "wo_top5>0": res["wo_top5"] > 0,
        "above_ctrl": s.mean() > res["ctrl_p95"],
    }
    return res


def main(scratch: str) -> None:
    sp = Path(scratch)
    close, uni = crypto()
    rep = {"H1": h1(sp), "H2": h2(sp), "H3": h3(sp), "H4": h4(close, uni), "H5": h5(close), "H6": h6(sp)}
    keys = list(rep)
    mask, adj = benjamini_hochberg(np.array([rep[k]["p"] for k in keys]), 0.05)
    for k, m, a in zip(keys, mask, adj, strict=True):
        rep[k]["bh_pass"], rep[k]["p_adj"] = bool(m), float(a)
        rep[k]["pass"] = bool(m) and all(bool(v) for v in rep[k]["checks"].values())
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "report.json").write_text(json.dumps(rep, indent=1, default=float))
    print(json.dumps(rep, indent=1, default=float))


if __name__ == "__main__":
    main(sys.argv[1])
