"""Round 50: two TikTok videos (pre-registered in docs/EXPERIMENTS.md).

A1 crypto cross-sectional momentum, A2 pairs trading (distance method) on 42 coins; B IV-wall reversals on
US500 / NAS100 with VIX / VXN from FRED.

    PYTHONPATH=. python -m lab.videos50
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from engine.stats import p_value_positive_mean

OUT = Path(__file__).resolve().parent / "output" / "videos50"
NY = "America/New_York"
COST = 0.0018
ALPHA = 0.05 / 4
TEST_START = pd.Timestamp("2019-01-01", tz="UTC")
TEST_END = pd.Timestamp("2026-12-01", tz="UTC")


def stats(r: np.ndarray, min_n: int = 50) -> dict[str, Any]:
    if len(r) == 0:
        return {"n": 0, "passes": False}
    half = len(r) // 2
    top = np.sort(r)[:-5] if len(r) > 5 else r[:0]
    pos, neg = r[r > 0].sum(), -r[r < 0].sum()
    pf = float(pos / neg) if neg > 0 else None
    p = p_value_positive_mean(r)
    win = float((r > 0).mean())
    ok = (
        len(r) >= min_n
        and r.mean() > 0
        and p < ALPHA
        and r[:half].mean() > 0
        and r[half:].mean() > 0
        and len(top) > 0
        and top.mean() > 0
    )
    sus = (pf or 0) > 2 or win > 0.7
    return {
        "n": int(len(r)),
        "mean": float(r.mean()),
        "p": float(p),
        "win": win,
        "pf": pf,
        "half1": float(r[:half].mean()),
        "half2": float(r[half:].mean()),
        "without_top5": float(top.mean()) if len(top) else None,
        "total": float(r.sum()),
        "passes": bool(ok and not sus),
        "suspicious": bool(ok and sus),
    }


# ------------------------------------------------------------------ video A: crypto cross-section
def crypto_daily() -> pd.DataFrame:
    from app.services.catalog import CRYPTO_TREND_EXTRA
    from lab import hunt as H

    OUT.mkdir(parents=True, exist_ok=True)
    f = OUT / "crypto_daily.pkl"
    if f.exists():
        return pd.read_pickle(f)
    cols = {}
    for c in ["BTC", "ETH", *CRYPTO_TREND_EXTRA]:
        try:
            df = H.fetch(f"{c}USDT", "D", pd.Timestamp("2017-08-01", tz="UTC"), TEST_END)
        except Exception as e:  # noqa: BLE001 — a coin without data is left out and listed
            print("no data", c, repr(e)[:80])
            continue
        cols[c] = df["close"]
    px = pd.DataFrame(cols).sort_index()
    px.to_pickle(f)
    return px


def xs_momentum(px: pd.DataFrame) -> tuple[pd.DataFrame, dict[str, Any]]:
    wk = px.resample("W-MON", label="left", closed="left").first()  # Monday open ≈ Sunday close
    ret = wk.pct_change(fill_method=None)
    look = wk / wk.shift(3) - 1
    rows = []
    prev_l: set[str] = set()
    prev_s: set[str] = set()
    for i in range(3, len(wk) - 1):
        t = wk.index[i]
        sc = look.iloc[i].dropna()
        nxt = ret.iloc[i + 1]
        sc = sc[nxt.reindex(sc.index).notna()]
        if len(sc) < 10:
            continue
        q = max(1, len(sc) // 5)
        longs, shorts = set(sc.nlargest(q).index), set(sc.nsmallest(q).index)
        gross = nxt[list(longs)].mean() - nxt[list(shorts)].mean()
        turn = (len(longs - prev_l) + len(prev_l - longs)) / (2 * q) + (len(shorts - prev_s) + len(prev_s - shorts)) / (
            2 * q
        )
        net = gross - turn * COST
        rows.append(
            {
                "week": t,
                "gross": gross,
                "net": net,
                "long_only_gross": nxt[list(longs)].mean() - nxt[sc.index].mean(),
                "n_coins": len(sc),
            }
        )
        prev_l, prev_s = longs, shorts
    w = pd.DataFrame(rows)
    test = w[(w.week >= TEST_START) & (w.week < TEST_END)]
    st = stats(test.net.to_numpy(), min_n=100)
    st.update(
        {
            "gross_mean": float(test.gross.mean()),
            "ann_net": float((1 + test.net).prod() ** (52 / len(test)) - 1),
            "years": {str(y): float((1 + g.net).prod() - 1) for y, g in test.groupby(test.week.dt.year)},
        }
    )
    return w, st


def pairs(px: pd.DataFrame) -> tuple[pd.DataFrame, dict[str, Any]]:
    trades = []
    starts = pd.date_range("2018-01-01", "2026-06-01", freq="6MS", tz="UTC")
    for f0 in starts:
        f1 = f0 + pd.DateOffset(months=12)
        t1 = f1 + pd.DateOffset(months=6)
        if f1 >= TEST_END:
            break
        form = px[(px.index >= f0) & (px.index < f1)].dropna(axis=1)
        trade = px[(px.index >= f1) & (px.index < min(t1, TEST_END))][form.columns]
        if form.shape[1] < 5 or len(trade) < 20:
            continue
        norm = form / form.iloc[0]
        cols = list(norm.columns)
        ssd = []
        for a in range(len(cols)):
            for b in range(a + 1, len(cols)):
                ssd.append((float(((norm[cols[a]] - norm[cols[b]]) ** 2).sum()), cols[a], cols[b]))
        for _, a, b in sorted(ssd)[:5]:
            sd = float((norm[a] - norm[b]).std())
            na, nb = trade[a] / form[a].iloc[-1] * norm[a].iloc[-1], trade[b] / form[b].iloc[-1] * norm[b].iloc[-1]
            spread = (na - nb).to_numpy()
            pa, pb = trade[a].to_numpy(), trade[b].to_numpy()
            pos, i0 = 0, 0
            for i in range(len(spread)):
                if not (np.isfinite(spread[i]) and np.isfinite(pa[i]) and np.isfinite(pb[i])):
                    continue
                last = i == len(spread) - 1
                if pos == 0 and abs(spread[i]) > 2 * sd and not last:
                    pos, i0 = (-1 if spread[i] > 0 else 1), i  # spread high → short a, long b
                elif pos != 0 and (np.sign(spread[i]) != np.sign(spread[i0]) or last):
                    r = pos * (pa[i] / pa[i0] - 1) - pos * (pb[i] / pb[i0] - 1)
                    trades.append(
                        {
                            "open": trade.index[i0],
                            "close": trade.index[i],
                            "pair": f"{a}/{b}",
                            "gross": r,
                            "net": r - 2 * COST,
                        }
                    )
                    pos = 0
    t = pd.DataFrame(trades).sort_values("close")
    test = t[(t.open >= TEST_START)]
    st = stats(test.net.to_numpy())
    st["gross_mean"] = float(test.gross.mean())
    return t, st


# ------------------------------------------------------------------ video B: IV walls
def iv_walls(hd: str, key: str, vol_id: str) -> dict[str, Any]:
    from engine.costs import COSTS
    from engine.data import load_m1
    from lab.tsmom48 import fred

    m1 = load_m1(hd, [2022, 2023, 2024, 2025])
    m1.index = m1.index.tz_convert(NY)
    vix = fred(vol_id)
    cost = COSTS[key].round_trip
    rows, inside, days_n = [], 0, 0
    prev_close = None
    for day, d in m1.groupby(m1.index.date):
        rth = d.between_time("09:30", "15:59")
        close16 = d.between_time("15:55", "15:59")
        if len(rth) < 300 or prev_close is None:
            prev_close = float(close16["close"].iloc[-1]) if len(close16) else prev_close
            continue
        v = vix[vix.index < pd.Timestamp(day)]
        if not len(v):
            continue
        sig1 = prev_close * v.iloc[-1] / 100 / np.sqrt(252)
        up, dn = prev_close + 1.645 * sig1, prev_close - 1.645 * sig1
        days_n += 1
        inside += int(rth["high"].max() <= up and rth["low"].min() >= dn)
        h, lo, c = rth["high"].to_numpy(), rth["low"].to_numpy(), rth["close"].to_numpy()
        k = next((i for i in range(len(rth)) if h[i] >= up or lo[i] <= dn), None)
        if k is not None and not (h[k] >= up and lo[k] <= dn):
            s = -1 if h[k] >= up else 1
            entry = up if s < 0 else dn
            stop = entry - s * 0.25 * sig1
            risk = 0.25 * sig1
            for tp_name, tp in (("1R", entry + s * risk), ("prev_close", prev_close)):
                px, why = c[-1], "16:00"
                for i in range(k, len(rth)):
                    if (lo[i] <= stop) if s > 0 else (h[i] >= stop):
                        px, why = stop, "SL"
                        break
                    if i > k and ((h[i] >= tp) if s > 0 else (lo[i] <= tp)):
                        px, why = tp, "TP"
                        break
                rows.append(
                    {
                        "day": pd.Timestamp(day),
                        "tp": tp_name,
                        "side": s,
                        "r": ((px - entry) * s - cost) / risk,
                        "gross_r": (px - entry) * s / risk,
                        "why": why,
                    }
                )
        prev_close = float(close16["close"].iloc[-1]) if len(close16) else float(rth["close"].iloc[-1])
    t = pd.DataFrame(rows)
    t["year"] = t.day.dt.year
    tr = t[t.year <= 2023]
    pick = max(("1R", "prev_close"), key=lambda x: tr[tr.tp == x].r.mean())
    sel = t[t.tp == pick]
    val, test = sel[sel.year == 2024], sel[sel.year == 2025]
    out = {
        "picked_tp": pick,
        "train": {x: stats(tr[tr.tp == x].r.to_numpy()) for x in ("1R", "prev_close")},
        "validation_2024": stats(val.r.to_numpy()),
        "test_2025": stats(test.r.to_numpy()),
        "test_gross_mean_r": float(test.gross_r.mean()) if len(test) else None,
        "share_days_inside_walls": inside / days_n if days_n else None,
        "days": days_n,
    }
    out["passes"] = bool(out["test_2025"]["passes"] and out["validation_2024"].get("mean", -1) > 0)
    return out


def run() -> dict[str, Any]:
    px = crypto_daily()
    _, mom = xs_momentum(px)
    _, pr = pairs(px)
    res: dict[str, Any] = {
        "round": 50,
        "alpha": ALPHA,
        "coins": list(px.columns),
        "A1 kripto momentum (3 tj., long/short petine)": mom,
        "A2 pairs trading (Gatev, 5 parova, 2σ)": pr,
        "B IV zid US500 (VIX)": iv_walls("SPXUSD", "US500", "VIXCLS"),
        "B IV zid NAS100 (VXN)": iv_walls("NSXUSD", "US100", "VXNCLS"),
        "no_data": {
            "Market making (Avellaneda-Stoikov)": "treba knjiga naloga i tickovi; ispune na svijećama bi bile izmišljene",
            "AI prediktor": "autor videa sam kaže da nakon troškova gubi od momentuma",
            "Market maker ceiling/floor (GEX)": "treba podatke o opcijama (plaćeno)",
            "Dionice": "nema besplatnih dnevnih podataka za stotine dionica",
        },
    }
    res["passed"] = [k for k, v in res.items() if isinstance(v, dict) and v.get("passes")]
    for k, v in res.items():
        if isinstance(v, dict) and k != "no_data":
            print(k, json.dumps(v, default=str)[:700], flush=True)
    (OUT / "report.json").write_text(json.dumps(res, default=str, indent=1))
    return res


if __name__ == "__main__":
    print("prošlo:", run()["passed"] or "ništa")
