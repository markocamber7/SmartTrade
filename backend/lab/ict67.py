"""Round 67: higher-timeframe ICT models mechanised (IPDA, market maker, weekly profile, London close, PO3).

Pre-registered in docs/EXPERIMENTS.md. PYTHONPATH=. python -m lab.ict67
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from lab import survivor51 as S
from lab.ict64 import HD, YEARS, _ny
from lab.orb49 import stats

OUT = Path(__file__).resolve().parent / "output" / "ict67"
ALPHA = 0.01
CRYPTO_COST = 0.0018


def sim(o, h, lo, c, f: int, fill: float, side: int, stop: float, target: float, ex: int, limit: bool, cost: float):
    """Exit price from bar f (inclusive) to ex (exclusive); stop first; on a limit fill bar only the stop counts."""
    risk = (fill - stop) * side
    if risk <= 0 or ex <= f:
        return None
    hh, ll = h[f:ex], lo[f:ex]
    hit_s = (ll <= stop) if side > 0 else (hh >= stop)
    hit_t = (hh >= target) if side > 0 else (ll <= target)
    if limit:
        hit_t = hit_t.copy()
        hit_t[0] = False
    ks = int(np.argmax(hit_s)) if hit_s.any() else 10**9
    kt = int(np.argmax(hit_t)) if hit_t.any() else 10**9
    if ks <= kt and ks < 10**9:
        px = stop
    elif kt < 10**9:
        px = target
    else:
        px = c[ex - 1]
    gross = (px - fill) * side
    return (gross - cost) / risk, gross / risk


def both(o, h, lo, c, f, fill, side, stop, target, ex, limit, cost, rng, base) -> list[dict[str, Any]]:
    r = sim(o, h, lo, c, f, fill, side, stop, target, ex, limit, cost)
    if r is None:
        return []
    rs = 1 if rng.random() < 0.5 else -1
    cr = sim(o, h, lo, c, f, fill, rs, fill - rs * abs(fill - stop), fill + rs * abs(target - fill), ex, limit, cost)
    return [base | {"r": r[0], "gross_r": r[1], "ctrl_r": cr[0] if cr else np.nan}]


# ---------------------------------------------------------------- daily models (crypto, survivorship-free)
def _swing_highs(h: np.ndarray) -> np.ndarray:
    sh = np.zeros(len(h), bool)
    sh[2:-2] = (h[2:-2] > h[1:-3]) & (h[2:-2] > h[:-4]) & (h[2:-2] >= h[3:-1]) & (h[2:-2] >= h[4:])
    return sh


def daily_models(sym: str, d: pd.DataFrame, member: pd.Series | None, cost_frac: float, rng) -> list[dict[str, Any]]:
    o, h, lo, c = (d[k].to_numpy() for k in ("open", "high", "low", "close"))
    n = len(c)
    rows: list[dict[str, Any]] = []
    sh, sl = _swing_highs(h), _swing_highs(-lo)
    days = d.index
    for t in range(61, n - 1):
        if member is not None and not bool(member.get(days[t], False)):
            continue
        h60, l60 = h[t - 60 : t].max(), lo[t - 60 : t].min()
        eq = (h60 + l60) / 2
        h20, l20 = h[t - 20 : t].max(), lo[t - 20 : t].min()
        f, fill = t + 1, o[t + 1]
        cost = cost_frac * fill
        base = {"inst": sym, "day": days[t]}
        # 67A IPDA reversal
        if lo[t] < l20 < c[t] < eq:
            for name, tgt in (("A1_eq", eq), ("A2_range", h60)):
                if tgt > fill:
                    rows += both(
                        o, h, lo, c, f, fill, 1, lo[t], tgt, min(n, f + 20), False, cost, rng, base | {"model": name}
                    )
        if h[t] > h20 > c[t] > eq:
            for name, tgt in (("A1_eq", eq), ("A2_range", l60)):
                if tgt < fill:
                    rows += both(
                        o, h, lo, c, f, fill, -1, h[t], tgt, min(n, f + 20), False, cost, rng, base | {"model": name}
                    )
        # 67B market maker buy / sell model
        for side in (1, -1):
            if (c[t] - eq) * side >= 0:
                continue
            s_day = None
            for s in range(max(20, t - 9), t + 1):
                l20s = lo[s - 20 : s].min() if side > 0 else h[s - 20 : s].max()
                if (lo[s] < l20s) if side > 0 else (h[s] > l20s):
                    s_day = s
            if s_day is None:
                continue
            piv = sh if side > 0 else sl
            known = [k for k in range(s_day - 20, t - 1) if piv[k] and k + 2 <= t - 1]
            if not known:
                continue
            lvl = h[known[-1]] if side > 0 else lo[known[-1]]
            if not ((c[t] > lvl >= c[t - 1]) if side > 0 else (c[t] < lvl <= c[t - 1])):
                continue
            stop = lo[s_day : t + 1].min() if side > 0 else h[s_day : t + 1].max()
            tgt = h60 if side > 0 else l60
            if (tgt - fill) * side > 0:
                rows += both(
                    o, h, lo, c, f, fill, side, stop, tgt, min(n, f + 30), False, cost, rng, base | {"model": "B_mm"}
                )
    return rows


# ---------------------------------------------------------------- intraday models (HistData)
def intraday_models(inst: str, m1: pd.DataFrame, cost: float, rng) -> list[dict[str, Any]]:
    loc = _ny(m1)
    o, h, lo, c = (loc[k].to_numpy() for k in ("open", "high", "low", "close"))
    tm = (loc.index.hour * 60 + loc.index.minute).to_numpy()
    dates = loc.index.date
    did = pd.factorize(dates)[0]
    ud = pd.Index(pd.unique(dates))
    nd = did.max() + 1
    st = np.searchsorted(did, np.arange(nd))
    en = np.r_[st[1:], len(did)]
    dh = np.array([h[st[k] : en[k]].max() for k in range(nd)])
    dl = np.array([lo[st[k] : en[k]].min() for k in range(nd)])
    dc = np.array([c[en[k] - 1] for k in range(nd)])
    adr = pd.Series(dh - dl).rolling(5).mean().shift(1).to_numpy()
    sma = pd.Series(dc).rolling(20).mean().to_numpy()
    wd = pd.DatetimeIndex(ud).dayofweek
    week = pd.DatetimeIndex(ud).to_period("W-SUN")
    rows: list[dict[str, Any]] = []
    # weekly context
    wk = pd.DataFrame({"week": week, "h": dh, "l": dl, "c": dc, "wd": wd})
    wagg = wk.groupby("week").agg(h=("h", "max"), l=("l", "min"), c=("c", "last"))
    wagg["sma"] = wagg.c.rolling(10).mean()
    wagg["bias"] = np.sign(wagg.c - wagg.sma).shift(1)
    wagg["ph"], wagg["pl"] = wagg.h.shift(1), wagg.l.shift(1)
    for k in range(6, nd):
        s, e = st[k], en[k]
        if e - s < 300 or np.isnan(adr[k]):
            continue
        day = pd.Timestamp(ud[k])
        t = tm[s:e]
        k0 = np.where(t == 0)[0]
        mo = o[s + k0[0]] if len(k0) else np.nan
        base = {"inst": inst, "day": day}
        # 67D London close retracement
        i10 = np.where(t == 600)[0]
        if len(i10) and not np.isnan(mo):
            a = s + i10[0]
            hi, lw = h[s:a].max(), lo[s:a].min()
            up, dn = hi - mo, mo - lw
            ex = s + int(np.searchsorted(t, 720))
            if max(up, dn) >= adr[k]:
                if up >= dn:
                    rows += (
                        both(
                            o,
                            h,
                            lo,
                            c,
                            a,
                            o[a],
                            -1,
                            hi + 0.25 * adr[k],
                            (mo + hi) / 2,
                            ex,
                            False,
                            cost,
                            rng,
                            base | {"model": "D_london_close"},
                        )
                        if (mo + hi) / 2 < o[a]
                        else []
                    )
                else:
                    rows += (
                        both(
                            o,
                            h,
                            lo,
                            c,
                            a,
                            o[a],
                            1,
                            lw - 0.25 * adr[k],
                            (mo + lw) / 2,
                            ex,
                            False,
                            cost,
                            rng,
                            base | {"model": "D_london_close"},
                        )
                        if (mo + lw) / 2 > o[a]
                        else []
                    )
        # 67E Power of 3 with ADR stop
        if not np.isnan(mo) and not np.isnan(sma[k - 1]):
            side = 1 if dc[k - 1] > sma[k - 1] else -1
            px = mo - side * 0.25 * adr[k]
            stop = mo - side * 0.75 * adr[k]
            tgt = dh[k - 1] if side > 0 else dl[k - 1]
            risk = abs(px - stop)
            if (tgt - px) * side >= risk:
                win = np.where((t < 660) & (np.arange(len(t)) >= (k0[0] if len(k0) else 0)))[0]
                touch = (lo[s:e][win] <= px) if side > 0 else (h[s:e][win] >= px)
                if touch.any():
                    f = s + int(win[np.argmax(touch)])
                    fill = min(o[f], px) if side > 0 else max(o[f], px)
                    ex = s + int(np.searchsorted(t, 960))
                    rows += both(o, h, lo, c, f, fill, side, stop, tgt, ex, True, cost, rng, base | {"model": "E_po3"})
    # 67C weekly profile on M15 closes
    m15 = loc.resample("15min", label="left", closed="left").agg({"open": "first", "close": "last"}).dropna()
    m15_close = m15.close
    for wkp, g in wk.groupby("week"):
        if wkp not in wagg.index:
            continue
        wrow = wagg.loc[wkp]
        if np.isnan(wrow.bias) or wrow.bias == 0 or np.isnan(wrow.ph):
            continue
        side = int(wrow.bias)
        mon = g[g.wd == 0]
        if mon.empty:
            continue
        mk = int(mon.index[0])
        mlvl = dl[mk] if side > 0 else dh[mk]
        kd = [int(x) for x in g.index if g.wd[x] in (1, 2)]
        if not kd:
            continue
        s, e = st[kd[0]], en[kd[-1]]
        broke = np.where((lo[s:e] < mlvl) if side > 0 else (h[s:e] > mlvl))[0]
        if not len(broke):
            continue
        b0 = s + int(broke[0])
        t_b0 = loc.index[b0]
        wed_end = pd.Timestamp(ud[kd[-1]]).tz_localize(loc.index.tz) + pd.Timedelta(hours=16)
        seg = m15_close[(m15_close.index > t_b0.floor("15min")) & (m15_close.index < wed_end)]
        ok = seg[(seg > mlvl) if side > 0 else (seg < mlvl)]
        if ok.empty:
            continue
        t_entry = ok.index[0] + pd.Timedelta(minutes=15)
        f = int(np.searchsorted(loc.index, t_entry))
        if f >= len(o):
            continue
        fill = o[f]
        stop = lo[b0:f].min() if side > 0 else h[b0:f].max()
        tgt = wrow.ph if side > 0 else wrow.pl
        risk = (fill - stop) * side
        if risk <= 0 or (tgt - fill) * side < risk:
            continue
        fri = [int(x) for x in g.index if g.wd[x] == 4]
        last = fri[0] if fri else int(g.index[-1])
        fri_end = pd.Timestamp(ud[last]).tz_localize(loc.index.tz) + pd.Timedelta(hours=16)
        ex = int(np.searchsorted(loc.index, fri_end))
        rows += both(
            o,
            h,
            lo,
            c,
            f,
            fill,
            side,
            stop,
            tgt,
            ex,
            False,
            cost,
            rng,
            {"inst": inst, "day": pd.Timestamp(ud[kd[0]]), "model": "C_weekly"},
        )
    return rows


def evaluate(df: pd.DataFrame, years: tuple[tuple[int, int], int, tuple[int, int]], n_min: int) -> dict[str, Any]:
    y = df.day.dt.year
    (a, b), v, (c1, c2) = years
    tr, va, te = (stats(df[m].r.to_numpy()) for m in ((y >= a) & (y <= b), y == v, (y >= c1) & (y <= c2)))
    ok = bool(
        tr.get("mean_r", -1) > 0
        and va.get("mean_r", -1) > 0
        and te.get("n", 0) >= n_min
        and te["mean_r"] > 0
        and te["p"] < ALPHA
        and (te["without_top5"] or -1) > 0
    )
    suspect = bool(te.get("n") and ((te["pf"] or 0) > 2 or te["win"] > 0.7))
    return {
        "train": tr,
        "validation": va,
        "test": te,
        "gross_mean_r": float(df.gross_r.mean()) if len(df) else None,
        "ctrl_mean_r": float(df.ctrl_r.mean()) if len(df) else None,
        "passes": ok and not suspect,
        "suspect": suspect,
    }


def run() -> dict[str, Any]:
    from engine.costs import COSTS
    from engine.data import load_m1

    rng = np.random.default_rng(67)
    data = {f.stem: pd.read_pickle(f) for f in sorted((S.OUT / "d").glob("*.pkl"))}
    uni = S.universe(data)
    crows: list[dict[str, Any]] = []
    for sym, d in data.items():
        d = d[d.index >= pd.Timestamp("2017-06-01", tz="UTC")]
        if len(d) < 100 or sym not in uni.columns:
            continue
        crows += daily_models(sym, d, uni[sym], CRYPTO_COST, rng)
    cd = pd.DataFrame(crows)
    cd = cd[cd.day >= pd.Timestamp("2018-01-01", tz="UTC")]
    dsplit = ((2018, 2022), 2023, (2024, 2026))
    res: dict[str, Any] = {"round": 67, "alpha": ALPHA}
    y = cd.day.dt.year
    a1 = stats(cd[(cd.model == "A1_eq") & (y <= 2022)].r.to_numpy())
    a2 = stats(cd[(cd.model == "A2_range") & (y <= 2022)].r.to_numpy())
    pick = "A1_eq" if a1["mean_r"] >= a2["mean_r"] else "A2_range"
    res["A_ipda"] = {"train_A1": a1, "train_A2": a2, "pick": pick} | evaluate(cd[cd.model == pick], dsplit, 50)
    res["B_market_maker"] = evaluate(cd[cd.model == "B_mm"], dsplit, 50)
    # HistData daily display + intraday models
    hrows: list[dict[str, Any]] = []
    disp: list[dict[str, Any]] = []
    for k, v in HD.items():
        m1 = load_m1(v, YEARS)
        hrows += intraday_models(k, m1, COSTS[k].round_trip, rng)
        loc = _ny(m1)
        dd = loc.resample("1D").agg({"open": "first", "high": "max", "low": "min", "close": "last"}).dropna()
        dd = dd[dd.index.dayofweek < 5]
        disp += daily_models(k, dd, None, 0.0, rng)
    hd = pd.DataFrame(hrows)
    isplit = ((2022, 2023), 2024, (2025, 2025))
    for name, key in (
        ("C_weekly_profile", "C_weekly"),
        ("D_london_close", "D_london_close"),
        ("E_power_of_3", "E_po3"),
    ):
        res[name] = evaluate(hd[hd.model == key], isplit, 100)
    dp = pd.DataFrame(disp)
    res["histdata_daily_display_no_cost"] = (
        {m: stats(g.gross_r.to_numpy()) for m, g in dp.groupby("model")} if len(dp) else {}
    )
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "report.json").write_text(json.dumps(res, indent=2, default=str))
    return res


if __name__ == "__main__":
    r = run()
    for k, v in r.items():
        if isinstance(v, dict) and "test" in v:
            print(
                k,
                "train",
                v["train"].get("n"),
                round(v["train"].get("mean_r", 0), 3),
                "val",
                v["validation"].get("n"),
                round(v["validation"].get("mean_r", 0), 3),
                "test",
                json.dumps(v["test"]),
                "gross",
                v["gross_mean_r"],
                "ctrl",
                v["ctrl_mean_r"],
                "PASS" if v["passes"] else "",
            )
    print(json.dumps(r.get("histdata_daily_display_no_cost"), default=str))
