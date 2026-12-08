"""Round 60: crypto cross-sectional momentum (Liu, Tsyvinski, Wu 2022), post-publication test.

Uses the cached survivorship-free daily data of round 51. See docs/EXPERIMENTS.md (Krug 60).
"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from engine.stats import p_value_positive_mean
from lab import survivor51 as S

OUT = Path(__file__).resolve().parent / "output" / "xsmom60"
TEST_START = pd.Timestamp("2023-01-02", tz="UTC")
LOOKBACK = 21
SIDE = 0.002
SHORT_FUND_DAY = 0.0003
ALPHA = 0.025


def load() -> tuple[pd.DataFrame, pd.DataFrame]:
    data = {}
    for f in sorted((S.OUT / "d").glob("*.pkl")):
        d = pd.read_pickle(f)
        if len(d) > 150:
            data[f.stem] = d
    close = pd.DataFrame({s: d["close"] for s, d in data.items()}).sort_index()
    return close, S.universe(data)


def weekly(close: pd.DataFrame, uni: pd.DataFrame) -> pd.DataFrame:
    mondays = close.index[close.index.dayofweek == 0]
    rows = []
    prev: dict[str, set[str]] = {"top": set(), "bot": set(), "all": set()}
    for a, b in zip(mondays[:-1], mondays[1:], strict=True):
        sig_day = a - pd.Timedelta(days=1)
        if sig_day not in close.index:
            continue
        members = uni.loc[sig_day]
        members = members[members].index
        past = close.loc[sig_day, members] / close.shift(LOOKBACK).loc[sig_day, members] - 1
        past = past.dropna()
        if len(past) < 20:
            continue
        q = max(1, len(past) // 5)
        ranked = past.sort_values()
        legs = {"top": set(ranked.index[-q:]), "bot": set(ranked.index[:q]), "all": set(past.index)}
        out: dict[str, Any] = {"week": a}
        for k, names in legs.items():
            rets = []
            for s in names:
                seg = close.loc[sig_day : b - pd.Timedelta(days=1), s].dropna()
                rets.append(float(seg.iloc[-1] / seg.iloc[0] - 1) if len(seg) >= 2 else 0.0)
            gross = float(np.mean(rets))
            turnover = len(names ^ prev[k]) / max(1, len(names))
            out[k] = gross - turnover * SIDE
            out[k + "_gross"] = gross
            out[k + "_cost"] = turnover * SIDE
        prev = legs
        rows.append(out)
    w = pd.DataFrame(rows).set_index("week")
    w["A"] = 0.5 * w["top"] - 0.5 * (w["bot_gross"] + w["bot_cost"]) - 0.5 * 7 * SHORT_FUND_DAY
    w["A_gross"] = 0.5 * w["top_gross"] - 0.5 * w["bot_gross"]
    w["B"] = w["top"] - w["all"]
    w["B_gross"] = w["top_gross"] - w["all_gross"]
    return w


def evaluate(x: pd.Series) -> dict[str, Any]:
    m = x.to_numpy()
    half = len(m) // 2
    years = x.groupby(x.index.year).mean()
    srt = np.sort(m)
    pv = float(p_value_positive_mean(m))
    h1, h2 = float(m[:half].mean()), float(m[half:].mean())
    res = {
        "weeks": len(m),
        "mean_week_pct": round(float(m.mean()) * 100, 3),
        "p": round(pv, 5),
        "h1_pct": round(h1 * 100, 3),
        "h2_pct": round(h2 * 100, 3),
        "years_pct": {str(k): round(float(v) * 100, 3) for k, v in years.items()},
        "no_top5_pct": round(float(srt[:-5].mean()) * 100, 3),
        "compound_pct": round(float(np.prod(1 + m) - 1) * 100, 1),
    }
    res["pass"] = bool(
        m.mean() > 0
        and pv < ALPHA
        and h1 > 0
        and h2 > 0
        and sum(v > 0 for v in years.values) >= 3
        and srt[:-5].mean() > 0
    )
    return res


def run() -> dict[str, Any]:
    close, uni = load()
    w = weekly(close, uni)
    test, pre = w[w.index >= TEST_START], w[w.index < TEST_START]
    res: dict[str, Any] = {"coins": close.shape[1]}
    for k in ("A", "B"):
        res[k] = evaluate(test[k])
        res[k + "_gross_info"] = evaluate(test[k + "_gross"])
        res[k + "_2018_2022_info"] = evaluate(pre[k]) if len(pre) > 10 else None
    res["long_only_top_info"] = evaluate(test["top"])
    res["equal_weight_universe_info"] = evaluate(test["all"])
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "report.json").write_text(json.dumps(res, indent=2, default=str))
    print(
        json.dumps(
            {
                k: (v if not isinstance(v, dict) else {kk: v[kk] for kk in v if kk != "years_pct"})
                for k, v in res.items()
            },
            default=str,
        )
    )
    return res


if __name__ == "__main__":
    run()
    sys.exit(0)
