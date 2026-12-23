"""Round 99: the round-51 crypto trend rule (cvd_trend price-only, n=60, trail, D) on FRED daily indices, oil and FX.

Close-only data (OHLC = close). Costs per round trip + swap per calendar night subtracted in R. Pre-registered.
PYTHONPATH=. python -m lab.trendx99 <fred73_dir> <fred92_dir> <fred81_dir>
"""

from __future__ import annotations

import json
import sys
from dataclasses import replace
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

import lab.survivor51 as S
from engine.costs import CostModel
from lab.orb49 import stats
from lab.tsmom73 import FX, _read

OUT = Path(__file__).resolve().parent / "output" / "trendx99"
MAIN = ("2013-01-01", "2026-12-01")
INFO = ("1986-01-01", "2013-01-01")


def markets(d73: Path, d92: Path, d81: Path) -> dict[str, tuple[pd.Series, float, float]]:
    out: dict[str, tuple[pd.Series, float, float]] = {}
    out["NDX"] = (_read(d81, "NASDAQ100"), 0.0003, 0.0002)
    out["NIKKEI"] = (_read(d92, "NIKKEI225"), 0.0003, 0.0002)
    wti = _read(d73, "DCOILWTICO")
    out["WTI"] = (wti[wti > 0], 0.0005, 0.0002)
    for a, (sid, inv) in FX.items():
        s = _read(d73, sid)
        out[a] = (1 / s if inv else s, 0.0002, 0.0001)
    return out


def trades(c: pd.Series, rt: float, swap: float, flip: bool = False) -> pd.DataFrame:
    c = c[c.index >= "1984-01-01"]
    lg = np.log(c)
    df = pd.DataFrame({"open": lg, "high": lg, "low": lg, "close": lg})
    df.index = pd.DatetimeIndex(df.index).tz_localize("UTC")
    df["close_time"] = df.index + pd.Timedelta(days=1)
    b = S.Bars.from_frame(df, "X", "D")
    cost = CostModel(spread=rt / 2, slippage=rt / 4, pip=1e-5)
    ctx = S.Context({"D": b}, cost)
    cfg = S.StrategyConfig("cvd_trend", dict(be=False, cvd=False, exit="trail", n=60, tf="D"))
    setups = S.F.detect_cvd_trend(ctx, cfg.params)
    if flip:
        setups = [replace(s, direction=-s.direction, stop=2 * s.entry - s.stop) for s in setups]
    sigs = S.apply_filters(ctx, cfg, S.finalize(ctx, cfg, setups))
    tr, _ = S.simulate(b, sigs, cost)
    rows = []
    for t in tr:
        risk = abs(t.entry_fill - t.signal.stop)
        if risk <= 0:
            continue
        t0 = pd.Timestamp(int(b.t[t.fill_i]), unit="s")
        t1 = pd.Timestamp(int(b.t[min(t.exit_i, len(b.t) - 1)]), unit="s")
        nights = max((t1 - t0).days, 0)
        rows.append({"t": t0, "r": float(t.r) - swap * nights / risk, "r_noswap": float(t.r), "nights": nights})
    return pd.DataFrame(rows)


def run(d73: Path, d92: Path, d81: Path) -> dict[str, Any]:
    OUT.mkdir(parents=True, exist_ok=True)
    res: dict[str, Any] = {"round": 99, "by_market": {}}
    pools: dict[str, list[pd.DataFrame]] = {"main": [], "info": [], "flip": []}
    for name, (c, rt, sw) in markets(d73, d92, d81).items():
        tr = trades(c, rt, sw)
        fl = trades(c, rt, sw, flip=True)
        m = tr[(tr.t >= MAIN[0]) & (tr.t < MAIN[1])].assign(m=name)
        i = tr[(tr.t >= INFO[0]) & (tr.t < INFO[1])].assign(m=name)
        f = fl[(fl.t >= MAIN[0]) & (fl.t < MAIN[1])]
        pools["main"].append(m)
        pools["info"].append(i)
        pools["flip"].append(f)
        res["by_market"][name] = {
            "main_n": len(m),
            "main_mean_r": float(m.r.mean()) if len(m) else None,
            "main_mean_r_noswap": float(m.r_noswap.mean()) if len(m) else None,
            "info_n": len(i),
            "info_mean_r": float(i.r.mean()) if len(i) else None,
            "avg_nights": float(tr.nights.mean()) if len(tr) else None,
        }
    main = pd.concat(pools["main"]).sort_values("t").reset_index(drop=True)
    info = pd.concat(pools["info"])
    flip = pd.concat(pools["flip"])
    st = stats(main.r.to_numpy())
    h = len(main) // 2
    halves = [float(main.r.iloc[:h].mean()), float(main.r.iloc[h:].mean())]
    pos = [v["main_mean_r"] for v in res["by_market"].values() if v["main_mean_r"] is not None]
    share = sum(x > 0 for x in pos) / len(pos)
    ok = bool(
        st["n"] >= 300
        and st["mean_r"] > 0
        and st["p"] < 0.01
        and share >= 0.6
        and min(halves) > 0
        and (st["without_top5"] or -1) > 0
        and flip.r.mean() < 0
    )
    res.update(
        main=st,
        main_noswap_mean_r=float(main.r_noswap.mean()),
        halves=halves,
        markets_positive_share=share,
        flip_mean_r=float(flip.r.mean()),
        info=stats(info.r.to_numpy()),
        by_year={int(y): [int(g.count()), round(float(g.mean()), 3)] for y, g in main.groupby(main.t.dt.year).r},
        passed=ok,
    )
    (OUT / "report.json").write_text(json.dumps(res, indent=1, default=str))
    return res


if __name__ == "__main__":
    r = run(Path(sys.argv[1]), Path(sys.argv[2]), Path(sys.argv[3]))
    print(json.dumps({k: v for k, v in r.items() if k != "by_market"}, default=str))
    for k, v in r["by_market"].items():
        print(k, json.dumps(v))
