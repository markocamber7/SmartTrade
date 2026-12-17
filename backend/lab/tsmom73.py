"""Round 73: time-series momentum and FX carry on FRED daily data, post-publication test.

Pre-registered in docs/EXPERIMENTS.md. Data: FRED CSV files (fredgraph.csv?id=...) in a directory given as argv[1].

PYTHONPATH=. python -m lab.tsmom73 <fred_dir>
"""

from __future__ import annotations

import json
import math
import sys
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

OUT = Path(__file__).resolve().parent / "output" / "tsmom73"
# asset -> (series, invert to get USD value of the asset)
FX = {
    "EUR": ("DEXUSEU", False),
    "GBP": ("DEXUSUK", False),
    "JPY": ("DEXJPUS", True),
    "CHF": ("DEXSZUS", True),
    "CAD": ("DEXCAUS", True),
    "AUD": ("DEXUSAL", False),
    "NZD": ("DEXUSNZ", False),
    "SEK": ("DEXSDUS", True),
    "NOK": ("DEXNOUS", True),
}
OTHER = {"NASDAQ": "NASDAQCOM", "WTI": "DCOILWTICO"}
RATES = {
    "USD": "IR3TIB01USM156N",
    "EUR": "IR3TIB01EZM156N",
    "GBP": "IR3TIB01GBM156N",
    "JPY": "IR3TIB01JPM156N",
    "CHF": "IR3TIB01CHM156N",
    "CAD": "IR3TIB01CAM156N",
    "AUD": "IR3TIB01AUM156N",
    "NZD": "IR3TIB01NZM156N",
    "SEK": "IR3TIB01SEM156N",
    "NOK": "IR3TIB01NOM156N",
}
COST = {**dict.fromkeys(FX, 0.0002), "NASDAQ": 0.0005, "WTI": 0.0005}
TARGET_VOL = 0.10
TRAIN_END = "2012-12-31"
TEST = ("2013-01-01", "2025-12-31")
ALPHA = 0.05 / 3


def _read(d: Path, sid: str) -> pd.Series:
    df = pd.read_csv(d / f"{sid}.csv")
    s = pd.to_numeric(df.iloc[:, 1], errors="coerce")
    s.index = pd.to_datetime(df.iloc[:, 0])
    return s.dropna()


def load(d: Path) -> tuple[dict[str, pd.Series], pd.DataFrame]:
    px: dict[str, pd.Series] = {}
    for a, (sid, inv) in FX.items():
        s = _read(d, sid)
        px[a] = 1 / s if inv else s
    for a, sid in OTHER.items():
        s = _read(d, sid)
        px[a] = s[s > 0]
    rates = pd.DataFrame({k: _read(d, v) for k, v in RATES.items()})
    return px, rates


def monthly_panel(px: dict[str, pd.Series]) -> dict[str, pd.DataFrame]:
    """Per asset at each month end: signals, ex-ante vol and next month's return."""
    out = {}
    for a, p in px.items():
        r = p.pct_change()
        vol = np.sqrt(252 * (r**2).ewm(com=60, min_periods=60).mean())
        me = p.groupby(p.index.to_period("M")).tail(1).index
        f = pd.DataFrame(index=me)
        f["vol"] = vol.reindex(me)
        for L in (21, 63, 252):
            f[f"s{L}"] = np.sign(p.reindex(me) / p.shift(L).reindex(me) - 1)
        f["next_ret"] = p.reindex(me).shift(-1) / p.reindex(me) - 1
        f.index = f.index.to_period("M")
        out[a] = f
    return out


def portfolio(
    panel: dict[str, pd.DataFrame], sig: dict[str, pd.Series], carry: dict[str, pd.Series] | None = None
) -> pd.Series:
    rets = {}
    for a, f in panel.items():
        if a not in sig:
            continue
        w = (sig[a] * TARGET_VOL / f["vol"]).clip(-5, 5)
        gross = w * f["next_ret"]
        if carry is not None:
            gross = gross + w * carry[a].reindex(f.index)
        turn = (w - w.shift(1).fillna(0)).abs()
        rets[a] = (gross - turn * COST[a]).where(w.notna() & f["next_ret"].notna())
    df = pd.DataFrame(rets)
    return df.mean(axis=1, skipna=True).dropna()


def summary(x: pd.Series) -> dict[str, Any]:
    x = x.dropna()
    n = len(x)
    if n < 12:
        return {"n": n}
    m, sd = float(x.mean()), float(x.std(ddof=1))
    t = m / (sd / math.sqrt(n)) if sd > 0 else 0.0
    yrs = x.groupby(x.index.year).apply(lambda v: float((1 + v).prod() - 1))
    srt = np.sort(x.to_numpy())
    return {
        "n_months": n,
        "mean_monthly": m,
        "ann_return": float((1 + x).prod() ** (12 / n) - 1),
        "ann_vol": sd * math.sqrt(12),
        "sharpe": m / sd * math.sqrt(12) if sd > 0 else 0.0,
        "p_one_sided": float(0.5 * math.erfc(t / math.sqrt(2))),
        "years_pos": int((yrs > 0).sum()),
        "years": int(len(yrs)),
        "by_year": {int(k): round(v, 4) for k, v in yrs.items()},
        "without_top5_mean": float(srt[:-5].mean()),
        "max_dd": float(((1 + x).cumprod() / (1 + x).cumprod().cummax() - 1).min()),
    }


def run(d: Path) -> dict[str, Any]:
    px, rates = load(d)
    panel = monthly_panel(px)
    rm = rates.copy()
    rm.index = rm.index.to_period("M")
    # rate of month m-1 is the latest surely known at the end of month m
    diff = {a: (rm[a] - rm["USD"]).shift(1) / 100 for a in FX}
    carry_acc = {a: (rm[a] - rm["USD"]) / 100 / 12 for a in FX}  # accrued over the holding month
    carry_acc = {a: v.shift(-1) for a, v in carry_acc.items()}  # holding month m+1
    rules = {
        "R1_tsmom12": {a: f["s252"] for a, f in panel.items()},
        "R2_trend_ensemble": {a: (f["s21"] + f["s63"] + f["s252"]) / 3 for a, f in panel.items()},
        "R3_fx_carry": {a: np.sign(diff[a].reindex(panel[a].index)) / 1.0 for a in FX},
    }
    rng = np.random.default_rng(73)
    res: dict[str, Any] = {"round": 73, "alpha": ALPHA, "rules": {}}
    for name, sig in rules.items():
        carry = carry_acc if name == "R3_fx_carry" else None
        pr = portfolio(panel, sig, carry)
        tr = pr[pr.index.to_timestamp() <= TRAIN_END]
        te = pr[(pr.index.to_timestamp() >= TEST[0]) & (pr.index.to_timestamp() <= TEST[1])]
        # permutation control: random signs with the same availability
        perm_sh = []
        for _ in range(100):
            rs = {
                a: pd.Series(rng.choice([-1.0, 1.0], len(s)), index=s.index).where(s.notna() & (s != 0))
                for a, s in sig.items()
            }
            pp = portfolio(panel, rs, carry)
            pt = pp[(pp.index.to_timestamp() >= TEST[0]) & (pp.index.to_timestamp() <= TEST[1])]
            perm_sh.append(float(pt.mean() / pt.std(ddof=1) * math.sqrt(12)))
        st_tr, st_te = summary(tr), summary(te)
        p95 = float(np.percentile(perm_sh, 95))
        res["rules"][name] = {
            "train": st_tr,
            "test": st_te,
            "perm_sharpe_p95": p95,
            "passes": bool(
                st_te.get("mean_monthly", -1) > 0
                and st_te["p_one_sided"] < ALPHA
                and st_te["sharpe"] > 0.3
                and st_tr.get("mean_monthly", -1) > 0
                and st_te["years_pos"] >= 7
                and st_te["without_top5_mean"] > 0
                and st_te["sharpe"] > p95
            ),
            "per_asset_test_sharpe": {
                a: float(
                    (lambda z: z.mean() / z.std(ddof=1) * math.sqrt(12))(
                        portfolio({a: panel[a]}, {a: sig[a]}, carry).loc[TEST[0][:7] : TEST[1][:7]]
                    )
                )
                for a in sig
            },
        }
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "report.json").write_text(json.dumps(res, indent=2, default=str))
    return res


if __name__ == "__main__":
    r = run(Path(sys.argv[1]))
    for k, v in r["rules"].items():
        print(k, "PASS" if v["passes"] else "fail")
        for part in ("train", "test"):
            s = v[part]
            print(
                f"  {part}: n {s['n_months']} ann {s['ann_return']:.3f} vol {s['ann_vol']:.3f} "
                f"sharpe {s['sharpe']:.2f} p {s['p_one_sided']:.4f} yrs {s['years_pos']}/{s['years']} "
                f"wo5 {s['without_top5_mean']:.4f} dd {s['max_dd']:.3f}"
            )
        print(
            "  perm p95",
            round(v["perm_sharpe_p95"], 2),
            {a: round(x, 2) for a, x in v["per_asset_test_sharpe"].items()},
        )
        print("  test years", v["test"]["by_year"])
