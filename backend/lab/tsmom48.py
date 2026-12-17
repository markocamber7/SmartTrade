"""Round 48: time-series momentum (Moskowitz, Ooi, Pedersen 2012) and FX carry on free FRED daily data, monthly,
test 2013-01 → 2026-11 only (pre-registered in docs/EXPERIMENTS.md).

    PYTHONPATH=. python -m lab.tsmom48
"""

from __future__ import annotations

import io
import json
import time
import urllib.request
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from engine.stats import p_value_positive_mean

OUT = Path(__file__).resolve().parent / "output" / "tsmom48"
FRED = "https://fred.stlouisfed.org/graph/fredgraph.csv?id={}"
# name -> (FRED id, invert (USD per foreign unit = 1/x), rate id or None, kind)
FX = {
    "EURUSD": ("DEXUSEU", False, "IR3TIB01EZM156N"),
    "GBPUSD": ("DEXUSUK", False, "IR3TIB01GBM156N"),
    "AUDUSD": ("DEXUSAL", False, "IR3TIB01AUM156N"),
    "USDJPY": ("DEXJPUS", True, "IR3TIB01JPM156N"),
    "USDCAD": ("DEXCAUS", True, "IR3TIB01CAM156N"),
    "USDCHF": ("DEXSZUS", True, "IR3TIB01CHM156N"),
}
OTHER = {"NASDAQ": ("NASDAQCOM", 0.0003), "US30 (DJIA)": ("DJIA", 0.0003), "WTI": ("DCOILWTICO", 0.0010)}
FX_COST = 0.0002
MARKUP = 0.01  # per year on |position|
START, END = "2013-01-01", "2026-12-01"
ALPHA = 0.025


def fred(sid: str) -> pd.Series:
    OUT.mkdir(parents=True, exist_ok=True)
    f = OUT / f"{sid}.csv"
    if not f.exists():
        with urllib.request.urlopen(FRED.format(sid), timeout=60) as r:  # noqa: S310 — fixed https host
            f.write_bytes(r.read())
        time.sleep(1)
    df = pd.read_csv(io.StringIO(f.read_text()), na_values=".")
    s = pd.Series(df.iloc[:, 1].to_numpy(float), index=pd.to_datetime(df.iloc[:, 0])).dropna()
    return s[~s.index.duplicated()].sort_index()


def instruments() -> tuple[pd.DataFrame, pd.DataFrame, dict[str, float]]:
    """Daily prices (USD value of the long leg) and annual rate differential / financing (as fraction)."""
    us_d = fred("DTB3") / 100
    px, rate, cost = {}, {}, {}
    for name, (sid, inv, rid) in FX.items():
        s = fred(sid)
        px[name] = 1 / s if inv else s
        foreign = (fred(rid) / 100).resample("D").ffill().reindex(s.index, method="ffill")
        rate[name] = foreign - us_d.reindex(s.index, method="ffill")
        cost[name] = FX_COST
    for name, (sid, c) in OTHER.items():
        s = fred(sid)
        px[name] = s
        rate[name] = -us_d.reindex(s.index, method="ffill")
        cost[name] = c
    p = pd.DataFrame(px).sort_index()
    r = pd.DataFrame(rate).reindex(p.index).ffill()
    return p, r, cost


def monthly(p: pd.DataFrame, r: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    """Month-end prices, monthly excess returns (price change + carry) and ex-ante vol at each month end."""
    me = p.ffill().resample("ME").last()
    me[p.resample("ME").count() == 0] = np.nan
    rate_me = r.resample("ME").last()
    ex = me.pct_change(fill_method=None) + rate_me.shift(1) / 12
    daily = p.ffill().pct_change(fill_method=None)
    daily[p.isna()] = np.nan
    vol = daily.ewm(com=60, min_periods=60).std().resample("ME").last() * np.sqrt(261)
    return ex, vol, rate_me


def portfolio(pos: pd.DataFrame, ex: pd.DataFrame, cost: dict[str, float]) -> pd.DataFrame:
    """Net monthly return of the equal-weight portfolio of instrument positions set at the previous month end."""
    held = pos.shift(1)
    gross = (held * ex).mean(axis=1, skipna=True)
    turn = pos.diff().abs().fillna(pos.abs())
    tc = (turn * pd.Series(cost)).shift(1) + held.abs() * MARKUP / 12
    net = gross - tc.mean(axis=1, skipna=True).fillna(0)
    out = pd.DataFrame({"gross": gross, "net": net, "n_inst": held.notna().sum(axis=1)})
    return out[(out.index >= START) & (out.index < END) & (out.n_inst > 0)]


def stats(m: pd.DataFrame) -> dict[str, Any]:
    r = m["net"].to_numpy()
    half = len(r) // 2
    top = np.sort(r)[:-5]
    eq = np.cumprod(1 + r)
    dd = float((eq / np.maximum.accumulate(eq) - 1).min())
    pos, neg = r[r > 0].sum(), -r[r < 0].sum()
    p = p_value_positive_mean(r)
    pf = float(pos / neg) if neg > 0 else None
    ok = len(r) >= 100 and r.mean() > 0 and p < ALPHA and r[:half].mean() > 0 and r[half:].mean() > 0 and top.mean() > 0
    sus = (pf or 0) > 2 or (r > 0).mean() >= 0.7
    years = {str(y): float(np.prod(1 + g.net) - 1) for y, g in m.groupby(m.index.year)}
    return {
        "months": int(len(r)),
        "mean_pct": float(r.mean() * 100),
        "gross_mean_pct": float(m.gross.mean() * 100),
        "ann_return": float(np.prod(1 + r) ** (12 / len(r)) - 1),
        "ann_vol": float(r.std(ddof=1) * np.sqrt(12)),
        "sharpe": float(r.mean() / r.std(ddof=1) * np.sqrt(12)),
        "max_dd": dd,
        "p": float(p),
        "pf": pf,
        "months_positive": float((r > 0).mean()),
        "half1_pct": float(r[:half].mean() * 100),
        "half2_pct": float(r[half:].mean() * 100),
        "without_top5_pct": float(top.mean() * 100),
        "years": years,
        "from": str(m.index[0])[:7],
        "to": str(m.index[-1])[:7],
        "passes": bool(ok and not sus),
        "suspicious": bool(ok and sus),
    }


def tsmom_positions(ex: pd.DataFrame, vol: pd.DataFrame) -> pd.DataFrame:
    past = (1 + ex).rolling(12, min_periods=12).apply(np.prod, raw=True) - 1
    return np.sign(past) * (0.40 / vol)


def carry_positions(rate_me: pd.DataFrame) -> pd.DataFrame:
    fx = rate_me[list(FX)]
    rank = fx.rank(axis=1, ascending=False)
    pos = pd.DataFrame(0.0, index=fx.index, columns=fx.columns)
    pos[rank <= 2] = 1.0
    pos[rank >= 5] = -1.0
    pos[fx.isna()] = np.nan
    return pos


def run() -> dict[str, Any]:
    p, r, cost = instruments()
    ex, vol, rate_me = monthly(p, r)
    pos_t = tsmom_positions(ex, vol)
    pos_c = carry_positions(rate_me)
    t1, t2 = portfolio(pos_t, ex, cost), portfolio(pos_c, ex[list(FX)], cost)
    per_inst: dict[str, dict[str, Any]] = {}
    for c in ex.columns:
        one = portfolio(pos_t[[c]], ex[[c]], cost)
        if len(one) > 20:
            rr = one.net.to_numpy()
            per_inst[c] = {
                "months": len(rr),
                "mean_pct": float(rr.mean() * 100),
                "sharpe": float(rr.mean() / rr.std(ddof=1) * np.sqrt(12)),
                "from": str(one.index[0])[:7],
            }
    last = pos_t.iloc[-1].dropna()
    res: dict[str, Any] = {
        "round": 48,
        "alpha": ALPHA,
        "T1 TSMOM": {
            "paper": "Moskowitz, Ooi, Pedersen (JFE 2012)",
            **stats(t1),
            "per_instrument": per_inst,
            "current": {k: {"side": "long" if v > 0 else "short", "leverage": float(abs(v))} for k, v in last.items()},
            "as_of": str(pos_t.index[-1])[:10],
        },
        "T2 FX carry": {
            "paper": "Lustig, Roussanov, Verdelhan (RFS 2011); Koijen i dr. (JFE 2018)",
            **stats(t2),
            "current": {
                k: ("long" if v > 0 else "short" if v < 0 else "—") for k, v in pos_c.iloc[-1].dropna().items()
            },
        },
        "no_data": {
            "XAUUSD": "FRED više ne objavljuje cijenu zlata",
            "NAS100/US500 intraday": "nije potrebno (mjesečno)",
        },
        "note": "Pravila iz radova bez podešavanja, test samo 2013–2026. Informativno, nije financijski savjet.",
    }
    for k in ("T1 TSMOM", "T2 FX carry"):
        print(
            k,
            {
                a: (round(b, 4) if isinstance(b, float) else b)
                for a, b in res[k].items()
                if a not in ("years", "per_instrument", "current", "paper")
            },
        )
    print("per instrument", {k: round(v["mean_pct"], 3) for k, v in per_inst.items()})
    (OUT / "report.json").write_text(json.dumps(res, default=str, indent=1))
    return res


if __name__ == "__main__":
    run()
