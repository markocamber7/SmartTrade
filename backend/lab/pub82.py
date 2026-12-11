"""Round 82: six published rules, post-publication only (pre-registered in docs/EXPERIMENTS.md).

PYTHONPATH=. python -m lab.pub82 <fred81_dir> <fred73_dir>
"""

from __future__ import annotations

import json
import math
import sys
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from lab import tsmom73 as T
from lab.orb49 import stats
from lab.rsi81 import read, rsi2
from lab.rsi81 import trades as rsi81_trades

OUT = Path(__file__).resolve().parent / "output" / "pub82"
ALPHA = 0.05 / 6
COST, SWAP = 0.0003, 0.0002
POST = {"A1": "2009-01-01", "A2": "2009-01-01", "A3": "2009-01-01", "A4": "2009-01-01", "A5": "2009-01-01"}
SPX_FROM = "2017-10-01"
UNSCHEDULED = {
    "2001-09-11", "2001-09-12", "2001-09-13", "2001-09-14", "2004-06-11", "2007-01-02",
    "2012-10-29", "2012-10-30", "2018-12-05", "2025-01-09",
}  # fmt: skip
CPI = {
    "USD": ("CPIAUCSL", "M"),
    "EUR": ("CP0000EZ19M086NEST", "M"),
    "GBP": ("GBRCPIALLMINMEI", "M"),
    "JPY": ("JPNCPIALLMINMEI", "M"),
    "CHF": ("CHECPIALLMINMEI", "M"),
    "CAD": ("CANCPIALLMINMEI", "M"),
    "AUD": ("AUSCPIALLQINMEI", "Q"),
    "NZD": ("NZLCPIALLQINMEI", "Q"),
    "SEK": ("SWECPIALLMINMEI", "M"),
    "NOK": ("NORCPIALLMINMEI", "M"),
}


# ---------------------------------------------------------------- generic close-to-close simulator
def simulate(c: pd.Series, entry: np.ndarray, exit_: np.ndarray, lag: int = 0) -> pd.DataFrame:
    """Signal on close i -> enter on close i+lag; exit on the first close j > entry with exit_[j]."""
    px, t = c.to_numpy(), c.index
    out, i, n = [], 0, len(px)
    while i < n - lag - 1:
        if not entry[i]:
            i += 1
            continue
        e = i + lag
        j = e + 1
        while j < n and not exit_[j]:
            j += 1
        if j >= n:
            break
        out.append(_row(t, px, i, e, j))
        i = j + 1
    return pd.DataFrame(out)


def _row(t: pd.DatetimeIndex, px: np.ndarray, i: int, e: int, j: int) -> dict[str, Any]:
    gross = px[j] / px[e] - 1
    return {"t_sig": t[i], "e": e, "j": j, "days": j - e, "gross": gross,
            "net": gross - COST - SWAP * (t[j] - t[e]).days}  # fmt: skip


def fixed(c: pd.Series, pairs: list[tuple[int, int]]) -> pd.DataFrame:
    px, t = c.to_numpy(), c.index
    return pd.DataFrame([_row(t, px, e, e, j) for e, j in pairs if 0 <= e < j < len(px)])


# ---------------------------------------------------------------- rules
def a1(c: pd.Series, thr: float = 35) -> tuple[np.ndarray, np.ndarray]:
    r = rsi2(c)
    up = c > c.rolling(200).mean()
    return (up & (r + r.shift(1) < thr)).to_numpy(), (r > 65).to_numpy()


def a2(c: pd.Series, w: int = 7) -> tuple[np.ndarray, np.ndarray]:
    up = c > c.rolling(200).mean()
    return (up & (c <= c.rolling(w).min())).to_numpy(), (c >= c.rolling(w).max()).to_numpy()


def a3(c: pd.Series, vix: pd.Series, s: float = 0.05) -> tuple[np.ndarray, np.ndarray]:
    v = vix.reindex(c.index).ffill(limit=3)
    st = (v >= v.rolling(10).mean() * (1 + s)).astype(int)
    run = st.groupby((st != st.shift()).cumsum()).cumsum() * st
    up = c > c.rolling(200).mean()
    return (up & (run >= 3)).to_numpy(), (rsi2(c) > 65).to_numpy()


def holidays(raw: pd.Series) -> set[pd.Timestamp]:
    """Weekdays FRED lists without a value, minus unscheduled closures."""
    miss = raw.index[raw.isna() & (raw.index.dayofweek < 5)]
    return {d for d in miss if str(d.date()) not in UNSCHEDULED}


def a4_pairs(c: pd.Series, hol: set[pd.Timestamp]) -> list[tuple[int, int]]:
    t = c.index
    pairs = []
    for k in range(1, len(t) - 1):
        nxt = t[k] + pd.Timedelta(days=1)
        while nxt.dayofweek >= 5:
            nxt += pd.Timedelta(days=1)
        if nxt in hol:
            pairs.append((k - 1, k))
    return pairs


def a5_pairs(c: pd.Series, a: int = -2, b: int = 3) -> list[tuple[int, int]]:
    m = c.index.to_period("M")
    last = np.where(m[:-1] != m[1:])[0]  # last trading day of each month
    return [(L + a + 1, L + b) for L in last]


# ---------------------------------------------------------------- evaluation
def control(c: pd.Series, tr: pd.DataFrame, pool: np.ndarray, rng, n_perm: int = 1000) -> np.ndarray:
    px, t = c.to_numpy(), c.index
    hold = tr.days.to_numpy()
    out = np.empty(n_perm)
    for k in range(n_perm):
        e = pool[rng.integers(len(pool), size=len(hold))]
        j = np.minimum(e + hold, len(px) - 1)
        nights = (t[j] - t[e]).days.to_numpy()
        out[k] = np.mean(px[j] / px[e] - 1 - COST - SWAP * nights)
    return out


def summarize(tr: pd.DataFrame) -> dict[str, Any]:
    st = stats(tr.net.to_numpy())
    pct = {k: (v * 100 if k in ("mean_r", "total_r", "without_top5") and v is not None else v) for k, v in st.items()}
    h = len(tr) // 2
    pct["halves_pct"] = [float(tr.net.iloc[:h].mean() * 100), float(tr.net.iloc[h:].mean() * 100)] if h else None
    pct["gross_pct"] = float(tr.gross.mean() * 100) if len(tr) else None
    pct["avg_days"] = float(tr.days.mean()) if len(tr) else None
    return pct


def overlap(tr: pd.DataFrame, ref: pd.DataFrame, c: pd.Series) -> float | None:
    """Share of trades whose holding period overlaps a round-81 RSI(2) trade."""
    if tr.empty or ref.empty:
        return None
    pos = {d: k for k, d in enumerate(c.index)}
    busy = np.zeros(len(c), bool)
    for _, r in ref.iterrows():
        busy[pos[r.t_in] : pos[r.t_out] + 1] = True
    return float(np.mean([busy[e : j + 1].any() for e, j in zip(tr.e, tr.j, strict=True)]))


def index_rule(name: str, c: pd.Series, c_spx: pd.Series, vix: pd.Series, hol: set, rng) -> dict[str, Any]:
    lo = pd.Timestamp(POST[name])
    up_pool = lambda x: np.where((x > x.rolling(200).mean()).to_numpy())[0]  # noqa: E731

    def run(x: pd.Series, start: pd.Timestamp, param: Any = None, lag: int = 0) -> pd.DataFrame:
        if name == "A1":
            tr = simulate(x, *a1(x, param or 35), lag=lag)
        elif name == "A2":
            tr = simulate(x, *a2(x, param or 7), lag=lag)
        elif name == "A3":
            tr = simulate(x, *a3(x, vix, param or 0.05), lag=lag)
        elif name == "A4":
            tr = fixed(x, a4_pairs(x, hol))
        else:
            tr = fixed(x, a5_pairs(x, *(param or (-2, 3))))
        return tr[tr.t_sig >= start].reset_index(drop=True) if len(tr) else tr

    tr = run(c, lo)
    st = summarize(tr)
    pool = up_pool(c) if name in ("A1", "A2", "A3") else np.arange(len(c) - 10)
    pool = pool[pool >= c.index.searchsorted(lo)]
    pool = pool[pool < len(c) - 15]
    ctrl = control(c, tr, pool, rng) if len(tr) else None
    p95 = float(np.percentile(ctrl, 95)) if ctrl is not None else None
    plateau_params = {
        "A1": [25, 30, 35, 40, 45],
        "A2": [5, 6, 7, 8, 10],
        "A3": [0.03, 0.05, 0.07, 0.10],
        "A5": [(-1, 3), (-2, 3), (-2, 2), (-3, 3)],
    }.get(name)
    plateau = None
    plat_ok = True
    if plateau_params:
        plateau = {str(p): float(run(c, lo, p).net.mean() * 100) for p in plateau_params}
        need = 4 if len(plateau_params) == 5 else 3
        plat_ok = sum(v > 0 for v in plateau.values()) >= need
    lag_mean = None
    lag_ok = True
    if name in ("A1", "A2", "A3"):
        lg = run(c, lo, lag=1)
        lag_mean = float(lg.net.mean() * 100)
        lag_ok = lag_mean > 0
    spx = run(c_spx, pd.Timestamp(SPX_FROM))
    spx_st = summarize(spx)
    ref = rsi81_trades(c, 10, False)
    ok = bool(
        st.get("n", 0) >= 100
        and st["mean_r"] > 0
        and st["p"] < ALPHA
        and st["halves_pct"][0] > 0
        and st["halves_pct"][1] > 0
        and (st["without_top5"] or -1) > 0
        and p95 is not None
        and st["mean_r"] > p95 * 100
        and lag_ok
        and plat_ok
        and (spx_st.get("mean_r") or -1) > 0
    )
    yrs = tr.groupby(tr.t_sig.dt.year).net.agg(["count", "mean"]) if len(tr) else pd.DataFrame()
    return {
        "ndx": st,
        "control_mean_pct": float(ctrl.mean() * 100) if ctrl is not None else None,
        "control_p95_pct": p95 * 100 if p95 is not None else None,
        "lag1_mean_pct": lag_mean,
        "plateau_pct": plateau,
        "spx": spx_st,
        "overlap_with_rsi81": overlap(tr, ref, c),
        "suspect_check_needed": bool(st.get("n") and ((st["pf"] or 0) > 2 or st["win"] > 0.7)),
        "passes": ok,
        "by_year": {int(y): [int(r["count"]), round(r["mean"] * 100, 3)] for y, r in yrs.iterrows()},
    }


# ---------------------------------------------------------------- A6 FX value
def cpi_monthly(d: Path) -> pd.DataFrame:
    out = {}
    for cur, (sid, _) in CPI.items():
        s = read(d, f"cpi_{sid}")
        m = s.resample("ME").last()
        last_obs = pd.Series(m.index, index=m.index).where(m.notna()).ffill()
        m = m.ffill()
        stale = (m.index.to_period("M") - last_obs.dt.to_period("M")).map(lambda x: x.n if pd.notna(x) else 99)
        m[stale > 12] = np.nan
        m.index = m.index.to_period("M")
        out[cur] = m.shift(2)  # published with a lag
    return pd.DataFrame(out)


def a6(d81: Path, d73: Path, rng) -> dict[str, Any]:
    px, rates = T.load(d73)
    fx = {a: p for a, p in px.items() if a in T.FX}
    panel = T.monthly_panel(fx)
    cpi = cpi_monthly(d81)
    me = {a: p.groupby(p.index.to_period("M")).last() for a, p in fx.items()}
    val = {}
    for a in fx:
        rer = np.log(me[a] * cpi[a].reindex(me[a].index) / cpi["USD"].reindex(me[a].index))
        val[a] = -(rer - rer.shift(60))
    V = pd.DataFrame(val)
    R = V.rank(axis=1)
    W = R.sub(R.mean(axis=1), axis=0)
    W = W.div(W.abs().sum(axis=1) / 2, axis=0)
    rm = rates.copy()
    rm.index = rm.index.to_period("M")
    carry = {a: ((rm[a] - rm["USD"]) / 100 / 12).shift(-1) for a in fx}

    def port(w: pd.DataFrame) -> pd.Series:
        sig = {a: w[a].reindex(panel[a].index) for a in fx}
        return T.portfolio(panel, sig, carry)

    def window(s: pd.Series, lo: str | None, hi: str) -> pd.Series:
        t = s.index.to_timestamp()
        return s[((t >= lo) if lo else True) & (t <= hi)]

    pr = port(W)
    tr, te = window(pr, None, T.TRAIN_END), window(pr, "2013-01-01", "2025-03-31")
    perm = []
    for _ in range(100):
        P = W.apply(
            lambda row: pd.Series(rng.permutation(row.dropna().to_numpy().copy()), index=row.dropna().index), axis=1
        )
        pt = window(port(P.reindex(columns=W.columns)), "2013-01-01", "2025-03-31")
        perm.append(float(pt.mean() / pt.std(ddof=1) * math.sqrt(12)))
    s_tr, s_te = T.summary(tr), T.summary(te)
    p95 = float(np.percentile(perm, 95))
    ok = bool(
        s_te.get("mean_monthly", -1) > 0
        and s_te["p_one_sided"] < ALPHA
        and s_te["sharpe"] > 0.3
        and s_tr.get("mean_monthly", -1) > 0
        and s_te["years_pos"] >= 7
        and s_te["without_top5_mean"] > 0
        and s_te["sharpe"] > p95
    )
    return {"train": s_tr, "test": s_te, "perm_sharpe_p95": p95, "passes": ok,
            "currencies_in_test": int(W.loc["2013-01":"2025-03"].notna().sum(axis=1).median())}  # fmt: skip


def run(d81: Path, d73: Path) -> dict[str, Any]:
    rng = np.random.default_rng(82)
    raw = pd.read_csv(d81 / "NASDAQ100.csv")
    raw = pd.Series(pd.to_numeric(raw.iloc[:, 1], errors="coerce").to_numpy(), index=pd.to_datetime(raw.iloc[:, 0]))
    hol = holidays(raw)
    ndx, spx, vix = read(d81, "NASDAQ100"), read(d81, "SP500"), read(d81, "VIXCLS")
    res: dict[str, Any] = {"round": 82, "alpha": ALPHA, "n_holidays": len(hol)}
    for name in ("A1", "A2", "A3", "A4", "A5"):
        res[name] = index_rule(name, ndx, spx, vix, hol, rng)
        print(name, json.dumps({k: res[name][k] for k in ("ndx", "passes")}, default=str)[:400], flush=True)
    res["A6"] = a6(d81, d73, rng)
    res["passes"] = [k for k in ("A1", "A2", "A3", "A4", "A5", "A6") if res[k]["passes"]]
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "report.json").write_text(json.dumps(res, indent=1, default=str))
    return res


if __name__ == "__main__":
    r = run(Path(sys.argv[1]), Path(sys.argv[2]))
    print("PASSES", r["passes"])
