"""Round 89: Zarattini noise-area intraday momentum on BTC/ETH (UTC day sessions, real VWAP).

Pre-registered in docs/EXPERIMENTS.md. PYTHONPATH=. python -m lab.zcrypto89
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from lab.intramom88 import daily_stats
from lab.vp84 import SYMS, load

OUT = Path(__file__).resolve().parent / "output" / "zcrypto89"
COST = 0.0018
LOOKBACK = 14
VARIANTS = {"Z30": list(range(30, 1411, 30)), "Z60": list(range(60, 1381, 60))}


def grid(m1: pd.DataFrame) -> dict[str, Any]:
    x = m1.copy()
    x["d"] = x.index.tz_localize(None).normalize()
    x["m"] = x.index.hour * 60 + x.index.minute
    x["pv"] = (x.high + x.low + x.close) / 3 * x.volume
    out = {k: x.pivot_table(index="d", columns="m", values=k) for k in ("open", "close", "pv", "volume")}
    full = out["close"].notna().sum(axis=1) >= 1400
    out = {k: v[full].reindex(columns=range(1440)) for k, v in out.items()}
    out["close"] = out["close"].ffill(axis=1)
    out["open"] = out["open"].bfill(axis=1)
    out["pv"] = out["pv"].fillna(0)
    out["volume"] = out["volume"].fillna(0)
    out["days"] = out["close"].index
    return out


def run_z(g: dict[str, Any], checks: list[int], sym: str) -> pd.DataFrame:
    c = g["close"].to_numpy()
    op = g["open"].to_numpy()[:, 0]
    days = g["days"]
    prev_close = np.r_[np.nan, c[:-1, -1]]
    move = np.abs(c / op[:, None] - 1)
    vw = np.cumsum(g["pv"].to_numpy(), axis=1) / np.maximum(np.cumsum(g["volume"].to_numpy(), axis=1), 1e-12)
    rows = []
    for d in range(LOOKBACK, len(days)):
        if (days[d] - days[d - LOOKBACK]).days > 20 or (days[d] - days[d - 1]).days != 1:
            continue
        sig = move[d - LOOKBACK : d].mean(axis=0)
        ub = max(op[d], prev_close[d]) * (1 + sig)
        lb = min(op[d], prev_close[d]) * (1 - sig)
        pos, entry, gross, costs, n_tr = 0, 0.0, 0.0, 0.0, 0
        for t in checks:
            k = t - 1
            px = c[d, k]
            if pos == 0:
                new = 1 if px > ub[k] else -1 if px < lb[k] else 0
            elif pos == 1:
                new = -1 if px < lb[k] else 0 if px < max(ub[k], vw[d, k]) else 1
            else:
                new = 1 if px > ub[k] else 0 if px > min(lb[k], vw[d, k]) else -1
            if new != pos:
                if pos:
                    gross += (px / entry - 1) * pos
                    costs += COST / 2
                if new:
                    entry = px
                    costs += COST / 2
                    n_tr += 1
                pos = new
        if pos:
            gross += (c[d, -1] / entry - 1) * pos
            costs += COST / 2
        rows.append(
            {
                "sym": sym,
                "day": days[d],
                "trades": n_tr,
                "net_pct": (gross - costs) * 100,
                "gross_pct": gross * 100,
                "cost_pct": costs * 100,
            }
        )
    return pd.DataFrame(rows)


def evaluate(df: pd.DataFrame, rng, n_perm: int = 1000) -> dict[str, Any]:
    tr = df[df.trades > 0]
    r = tr.net_pct.to_numpy()
    yr = pd.DatetimeIndex(tr.day).year
    yall = pd.DatetimeIndex(df.day).year
    st = daily_stats(r, df.net_pct.to_numpy())
    sign = rng.choice([-1, 1], size=(n_perm, len(tr)))
    ctrl = (sign * tr.gross_pct.to_numpy() - tr.cost_pct.to_numpy()).mean(axis=1)
    row = {
        "all": st,
        "gross": daily_stats(tr.gross_pct.to_numpy(), df.gross_pct.to_numpy()),
        "h1": daily_stats(tr[yr <= 2024].net_pct.to_numpy(), df[yall <= 2024].net_pct.to_numpy()),
        "h2": daily_stats(tr[yr >= 2025].net_pct.to_numpy(), df[yall >= 2025].net_pct.to_numpy()),
        "by_sym": {
            s: daily_stats(tr[tr.sym == s].net_pct.to_numpy(), df[df.sym == s].net_pct.to_numpy()) for s in SYMS
        },
        "by_year": {int(y): float(tr[yr == y].net_pct.sum()) for y in sorted(set(yr))},
        "trades_per_day": float(tr.trades.mean()),
        "control_p95": float(np.percentile(ctrl, 95)),
    }
    row["pass"] = bool(
        st.get("n", 0) >= 100
        and st["mean_pct"] > 0
        and st["p"] < 0.025
        and (st["sharpe_ann"] or 0) > 0.5
        and row["h1"]["mean_pct"] > 0
        and row["h2"]["mean_pct"] > 0
        and all(v["mean_pct"] > 0 for v in row["by_sym"].values())
        and (st["without_top5"] or -1) > 0
        and st["mean_pct"] > row["control_p95"]
    )
    return row


def run() -> dict[str, Any]:
    OUT.mkdir(parents=True, exist_ok=True)
    rng = np.random.default_rng(89)
    grids = {s: grid(load(s)) for s in SYMS}
    res: dict[str, Any] = {"round": 89}
    for name, checks in VARIANTS.items():
        df = pd.concat([run_z(grids[s], checks, s) for s in SYMS], ignore_index=True)
        res[name] = evaluate(df, rng)
        df.to_csv(OUT / f"{name}.csv", index=False)
    (OUT / "report.json").write_text(json.dumps(res, indent=1, default=str))
    return res


if __name__ == "__main__":
    print(json.dumps(run(), indent=1, default=str)[:3000])
