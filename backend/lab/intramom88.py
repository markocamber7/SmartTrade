"""Round 88: published intraday momentum on indices (Zarattini/Aziz/Barbon 2024 "Beat the Market"; Gao 2018).

Pre-registered in docs/EXPERIMENTS.md. PYTHONPATH=. python -m lab.intramom88
"""

from __future__ import annotations

import json
import math
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

OUT = Path(__file__).resolve().parent / "output" / "intramom88"
NY = "America/New_York"
OPEN, CLOSE = 570, 959  # 09:30 bar ... 15:59 bar (minutes after midnight, bar start)
CHECKS = list(range(600, 931, 30))  # 10:00 ... 15:30
LOOKBACK = 14
PUB = pd.Timestamp("2024-06-01")


def grid(m1: pd.DataFrame) -> dict[str, Any]:
    x = m1.tz_convert(NY)
    mins = x.index.hour * 60 + x.index.minute
    x = x[(mins >= OPEN) & (mins <= CLOSE)].copy()
    x["d"] = x.index.tz_localize(None).normalize()
    x["m"] = x.index.hour * 60 + x.index.minute - OPEN
    cols = {k: x.pivot_table(index="d", columns="m", values=k) for k in ("open", "high", "low", "close")}
    full = cols["close"].notna().sum(axis=1) >= 370
    out = {k: v[full].reindex(columns=range(CLOSE - OPEN + 1)).ffill(axis=1) for k, v in cols.items()}
    out["days"] = out["close"].index
    return out


def daily_stats(r: np.ndarray, all_days: np.ndarray) -> dict[str, Any]:
    n = len(r)
    if n < 2:
        return {"n": n}
    sd = r.std(ddof=1)
    p = 0.5 * math.erfc((r.mean() / (sd / math.sqrt(n))) / math.sqrt(2)) if sd > 0 else 1.0
    top = np.sort(r)[:-5]
    sa = all_days.std(ddof=1)
    return {
        "n": n,
        "mean_pct": float(r.mean()),
        "p": float(p),
        "win": float((r > 0).mean()),
        "pf": float(r[r > 0].sum() / -r[r < 0].sum()) if (r < 0).any() else None,
        "sum_pct": float(r.sum()),
        "without_top5": float(top.mean()) if len(top) else None,
        "sharpe_ann": float(all_days.mean() / sa * math.sqrt(252)) if sa > 0 else None,
    }


def zarattini(g: dict[str, Any], cost: float) -> pd.DataFrame:
    o, h, lo, c = (g[k].to_numpy() for k in ("open", "high", "low", "close"))
    days = g["days"]
    op = o[:, 0]
    prev_close = np.r_[np.nan, c[:-1, -1]]
    move = np.abs(c / op[:, None] - 1)
    tp = (h + lo + c) / 3
    vwap = np.cumsum(tp, axis=1) / np.arange(1, tp.shape[1] + 1)
    rows = []
    for d in range(LOOKBACK, len(days)):
        if (days[d] - days[d - LOOKBACK]).days > 30 or np.isnan(prev_close[d]):
            continue
        sig = move[d - LOOKBACK : d].mean(axis=0)
        ub = max(op[d], prev_close[d]) * (1 + sig)
        lb = min(op[d], prev_close[d]) * (1 - sig)
        pos, entry, gross, costs, n_tr = 0, 0.0, 0.0, 0.0, 0
        for t in CHECKS:
            k = t - OPEN - 1  # close of the bar ending at HH:00 / HH:30
            px = c[d, k]
            new = pos
            if pos == 0:
                new = 1 if px > ub[k] else -1 if px < lb[k] else 0
            elif pos == 1:
                new = -1 if px < lb[k] else 0 if px < max(ub[k], vwap[d, k]) else 1
            else:
                new = 1 if px > ub[k] else 0 if px > min(lb[k], vwap[d, k]) else -1
            if new != pos:
                if pos:
                    gross += (px - entry) * pos
                    costs += cost / 2
                if new:
                    entry = px
                    costs += cost / 2
                    n_tr += 1
                pos = new
        if pos:
            gross += (c[d, -1] - entry) * pos
            costs += cost / 2
        rows.append(
            {
                "day": days[d],
                "trades": n_tr,
                "net_pct": (gross - costs) / op[d] * 100,
                "gross_pct": gross / op[d] * 100,
                "cost_pct": costs / op[d] * 100,
            }
        )
    return pd.DataFrame(rows)


def gao(g: dict[str, Any], cost: float) -> pd.DataFrame:
    c = g["close"].to_numpy()
    days = g["days"]
    prev_close = np.r_[np.nan, c[:-1, -1]]
    r1 = c[:, 600 - OPEN - 1] / prev_close - 1
    e, x = c[:, 930 - OPEN - 1], c[:, -1]
    side = np.sign(r1)
    gross = side * (x - e)
    net = gross - np.where(side != 0, cost, 0)
    df = pd.DataFrame(
        {"day": days, "trades": (side != 0).astype(int), "net_pct": net / e * 100, "gross_pct": gross / e * 100}
    )
    df["cost_pct"] = df.gross_pct - df.net_pct
    return df.iloc[1:].dropna()


def evaluate(df: pd.DataFrame, rng, alpha: float = 0.025, n_perm: int = 1000) -> dict[str, Any]:
    traded = df[df.trades > 0]
    r = traded.net_pct.to_numpy()
    yr = pd.DatetimeIndex(traded.day).year
    st = daily_stats(r, df.net_pct.to_numpy())
    sign = rng.choice([-1, 1], size=(n_perm, len(traded)))
    ctrl = (sign * traded.gross_pct.to_numpy() - traded.cost_pct.to_numpy()).mean(axis=1)
    post = traded[traded.day >= PUB]
    row = {
        "all": st,
        "gross_mean_pct": float(traded.gross_pct.mean()),
        "h1": daily_stats(
            traded[yr <= 2023].net_pct.to_numpy(), df[pd.DatetimeIndex(df.day).year <= 2023].net_pct.to_numpy()
        ),
        "h2": daily_stats(
            traded[yr >= 2024].net_pct.to_numpy(), df[pd.DatetimeIndex(df.day).year >= 2024].net_pct.to_numpy()
        ),
        "post_pub": daily_stats(post.net_pct.to_numpy(), df[df.day >= PUB].net_pct.to_numpy()),
        "by_year": {int(y): float(traded[yr == y].net_pct.sum()) for y in sorted(set(yr))},
        "trades_per_day": float(traded.trades.mean()),
        "control_p95": float(np.percentile(ctrl, 95)),
    }
    row["pass"] = bool(
        st.get("n", 0) >= 100
        and st["mean_pct"] > 0
        and st["p"] < alpha
        and (st["sharpe_ann"] or 0) > 0.5
        and row["h1"].get("n", 0) > 1
        and row["h1"]["mean_pct"] > 0
        and row["h2"].get("n", 0) > 1
        and row["h2"]["mean_pct"] > 0
        and row["post_pub"].get("n", 0) > 1
        and row["post_pub"]["mean_pct"] > 0
        and (st["without_top5"] or -1) > 0
        and st["mean_pct"] > row["control_p95"]
    )
    return row


def run() -> dict[str, Any]:
    from engine.costs import COSTS
    from engine.data import load_m1

    OUT.mkdir(parents=True, exist_ok=True)
    rng = np.random.default_rng(88)
    yrs = [2022, 2023, 2024, 2025]
    res: dict[str, Any] = {"round": 88}
    for inst, hd in (("US500", "SPXUSD"), ("US100", "NSXUSD")):
        g = grid(load_m1(hd, yrs))
        cost = COSTS[inst].round_trip
        z, gg = zarattini(g, cost), gao(g, cost)
        res[f"Z|{inst}"] = evaluate(z, rng)
        res[f"G|{inst}"] = evaluate(gg, rng)
        res[f"Z|{inst}|zero_cost"] = daily_stats(z[z.trades > 0].gross_pct.to_numpy(), z.gross_pct.to_numpy())
        res[f"G|{inst}|zero_cost"] = daily_stats(gg[gg.trades > 0].gross_pct.to_numpy(), gg.gross_pct.to_numpy())
        z.to_csv(OUT / f"Z_{inst}.csv", index=False)
        gg.to_csv(OUT / f"G_{inst}.csv", index=False)
    for k in ("Z|US100", "G|US100"):
        res[k]["pass"] = None  # informative only
    (OUT / "report.json").write_text(json.dumps(res, indent=1, default=str))
    return res


if __name__ == "__main__":
    print(json.dumps(run(), indent=1, default=str)[:3000])
