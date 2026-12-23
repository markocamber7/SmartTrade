"""Krug 25 — Kvantitativne financije (pre-registered in docs/EXPERIMENTS.md).

    PYTHONPATH=. python -m lab.quant
writes lab/output/quant_report.json (read by the app's "Kvantitativne financije" screen).
"""

from __future__ import annotations

import itertools
import json
import math
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from engine import orderflow as OF
from engine import pairs as PR
from engine import quant as Q
from engine.costs import CRYPTO_COST
from engine.stats import benjamini_hochberg

REPO = Path(__file__).resolve().parents[2]
RAW = REPO / "data" / "raw"
OUT = Path(__file__).resolve().parent / "output" / "quant_report.json"

# FRED daily FX: name -> (file, invert) so that the series is quoted like the market pair
FX = {
    "EURUSD": ("DEXUSEU", False),
    "GBPUSD": ("DEXUSUK", False),
    "AUDUSD": ("DEXUSAL", False),
    "NZDUSD": ("DEXUSNZ", False),
    "USDCHF": ("DEXSZUS", False),
    "USDJPY": ("DEXJPUS", False),
    "USDCAD": ("DEXCAUS", False),
    "USDNOK": ("DEXNOUS", False),
    "USDSEK": ("DEXSDUS", False),
}
OTHER = {"NASDAQ": "NASDAQCOM", "NIKKEI": "NIKKEI225", "WTI": "DCOILWTICO", "BRENT": "DCOILBRENTEU"}
FX_COST = 0.0002  # 2 bp per leg round trip (daily FX)
CRYPTO_RT = CRYPTO_COST.round_trip


def _fred(name: str) -> pd.Series:
    df = pd.read_csv(RAW / "trend" / f"{name}.csv")
    s = pd.to_numeric(df["close"], errors="coerce")
    s.index = pd.to_datetime(df["date"])
    return np.log(s.dropna()[lambda x: x > 0])


def fx_daily(since: str = "2010-01-01") -> dict[str, pd.Series]:
    return {k: _fred(f)[lambda s, since=since: s.index >= since] for k, (f, _inv) in FX.items()}


def crypto_daily() -> dict[str, pd.Series]:
    out = {}
    for d in ("crypto_d", "crypto_d2"):
        for p in sorted((RAW / d).glob("*_D.csv")):
            df = pd.read_csv(p)
            s = np.log(df["close"].astype(float))
            s.index = pd.to_datetime(df["open_time"], unit="ms")
            out[p.name.replace("_D.csv", "")] = s[~s.index.duplicated()]
    return out


def align(a: pd.Series, b: pd.Series) -> tuple[np.ndarray, np.ndarray, pd.DatetimeIndex]:
    j = pd.concat([a, b], axis=1, join="inner").dropna()
    return j.iloc[:, 0].to_numpy(), j.iloc[:, 1].to_numpy(), j.index


def pairs_universe(series: dict[str, pd.Series], cost: float, min_obs: int = 500) -> list[dict]:
    rows = []
    for a, b in itertools.combinations(sorted(series), 2):
        y, x, idx = align(series[a], series[b])
        if len(y) < min_obs:
            continue
        r = PR.analyse(y, x, cost, cost)
        if not r.get("ok"):
            continue
        rows.append(
            {
                "pair": f"{a}/{b}",
                "from": str(idx[0].date()),
                "to": str(idx[-1].date()),
                **{
                    k: r[k]
                    for k in ("verdict", "passed", "reasons", "warnings", "oos", "hold_estimate_days", "suspicious")
                },
                "eg_train": r["tests"]["cointegration"]["stat"],
                "eg_p": r["tests"]["cointegration"]["p"],
                "eg_oos_p": r["tests"]["cointegration"]["oos_p"],
                "corr": r["tests"]["correlation"]["returns"],
                "half_life": r["tests"]["half_life"]["train_days"],
            }
        )
    return rows


def random_walk_control(n_pairs: int = 200, n: int = 1500, seed: int = 7) -> dict:
    rng = np.random.default_rng(seed)
    coint = passed = 0
    for _ in range(n_pairs):
        y = np.cumsum(rng.normal(0, 0.006, n))
        x = np.cumsum(rng.normal(0, 0.006, n))
        r = PR.analyse(y, x, FX_COST, FX_COST)
        coint += r["tests"]["cointegration"]["stat"] < PR.EG_CV["5%"]
        passed += r["passed"]
    return {
        "pairs": n_pairs,
        "false_coint_share": round(coint / n_pairs, 3),
        "false_pass_share": round(passed / n_pairs, 3),
    }


def pairs_section() -> dict:
    fx = fx_daily()
    cr = crypto_daily()
    fx_rows = pairs_universe(fx, FX_COST)
    cr_rows = pairs_universe(cr, CRYPTO_RT)
    allrows = fx_rows + cr_rows
    pv = [r["oos"].get("p", 1.0) for r in allrows]
    rej, adj = benjamini_hochberg(pv) if pv else (np.zeros(0, bool), np.zeros(0))
    for r, a, j in zip(allrows, adj, rej, strict=True):
        r["p_fdr"] = round(float(a), 4)
        r["fdr_ok"] = bool(j)

    def top(rows: list[dict]) -> list[dict]:
        return sorted(rows, key=lambda r: (not r["passed"], r["eg_train"]))[:15]

    return {
        "fx": {
            "n": len(fx_rows),
            "coint_train": sum(r["eg_train"] < PR.EG_CV["5%"] for r in fx_rows),
            "passed": sum(r["passed"] for r in fx_rows),
            "top": top(fx_rows),
        },
        "crypto": {
            "n": len(cr_rows),
            "coint_train": sum(r["eg_train"] < PR.EG_CV["5%"] for r in cr_rows),
            "passed": sum(r["passed"] for r in cr_rows),
            "top": top(cr_rows),
        },
        "passed_fdr": [r["pair"] for r in allrows if r["passed"] and r["fdr_ok"]],
        "random_walk": random_walk_control(),
    }


def single_asset_section() -> dict:
    fx = fx_daily("2005-01-01")
    cr = crypto_daily()
    assets: dict[str, tuple[pd.Series, float]] = {k: (v, FX_COST) for k, v in fx.items()}
    for k in ("BTCUSDT", "ETHUSDT", "SOLUSDT", "BNBUSDT", "XRPUSDT"):
        if k in cr:
            assets[k] = (cr[k], CRYPTO_RT)
    for k, f in OTHER.items():
        assets[k] = (_fred(f)[lambda s: s.index >= "2005-01-01"], 0.001)
    out: dict[str, dict[str, Any]] = {}
    for k, (s, c) in assets.items():
        lp = s.to_numpy()
        out[k] = {
            "from": str(s.index[0].date()),
            "vr": [Q.variance_ratio(lp, q) for q in (2, 5, 10)],
            "acf": Q.autocorr(np.diff(lp), 5),
            "mean_reversion": Q.mean_reversion_backtest(lp, c),
            "ts_momentum": Q.ts_momentum(lp, c),
        }
    # BH-FDR over every single-asset mean-reversion OOS test (many assets = many chances for a lucky one)
    keys = [k for k in out if out[k]["mean_reversion"].get("ok")]
    pv = [out[k]["mean_reversion"]["oos"].get("p", 1.0) for k in keys]
    rej, adj = benjamini_hochberg(pv)
    for k, a, j in zip(keys, adj, rej, strict=True):
        mr = out[k]["mean_reversion"]
        mr["oos"]["p_fdr"] = round(float(a), 4)
        mr["passed"] = bool(j and mr["train"].get("mean_pct", 0) > 0 and mr["oos"]["n"] >= 30)
    return out


def xs_section() -> dict:
    cr = crypto_daily()
    df = pd.concat(cr, axis=1, sort=True)
    df = df[df.index >= "2020-01-01"]
    return Q.xs_momentum({k: df[k].to_numpy() for k in df.columns}, CRYPTO_RT)


def rv_section() -> dict:
    from engine.data import load_m1

    out = {}
    m1 = load_m1("EURUSD", [2022, 2023, 2024, 2025])
    lp = np.log(m1["close"].to_numpy())
    day = pd.factorize(np.asarray(m1.index.tz_convert("America/New_York").date))[0]
    ann = math.sqrt(252) * 100
    by = {}
    for label, every in (("1 min", 1), ("5 min", 5), ("30 min", 30)):
        rv = Q.realised_vol(lp, day, every)
        by[label] = round(float(np.sqrt(np.mean(rv)) * ann), 2)
    daily = m1["close"].groupby(m1.index.tz_convert("America/New_York").date).last()
    by["dnevno"] = round(float(np.std(np.diff(np.log(daily.to_numpy())), ddof=1) * ann), 2)
    rv5 = Q.realised_vol(lp, day, 5)
    out["EURUSD"] = {
        "annual_vol_pct_by_sampling": by,
        "har": Q.har_rv(rv5),
        "recent_rv30_pct": round(float(np.sqrt(rv5[-30:].mean()) * ann), 2),
    }
    from lab.crypto import load_m5

    for sym in ("BTCUSDT", "PAXGUSDT"):
        g = load_m5(sym, None)
        lp = g["close"].to_numpy()
        day = pd.factorize(np.asarray(g.index.date))[0]
        ann_c = math.sqrt(365) * 100
        rv5 = Q.realised_vol(lp, day, 1)
        out[sym] = {
            "annual_vol_pct_by_sampling": {
                "5 min": round(float(np.sqrt(np.mean(rv5)) * ann_c), 2),
                "1 h": round(float(np.sqrt(np.mean(Q.realised_vol(lp, day, 12))) * ann_c), 2),
            },
            "har": Q.har_rv(rv5),
            "recent_rv30_pct": round(float(np.sqrt(rv5[-30:].mean()) * ann_c), 2),
        }
    return out


def hawkes_section() -> dict:
    from lab.crypto import load_m5

    out = {}
    for sym in ("BTCUSDT", "ETHUSDT", "PAXGUSDT"):
        g = load_m5(sym, None)
        g = g[g.index >= "2023-01-01"]
        r = np.diff(g["close"].to_numpy())
        sd = pd.Series(r).rolling(2016, min_periods=500).std().shift(1).to_numpy()
        hit = np.where(np.abs(r) > 4 * sd)[0]
        t_h = (g.index[1:][hit] - g.index[0]).total_seconds().to_numpy() / 3600
        horizon = (g.index[-1] - g.index[0]).total_seconds() / 3600
        out[sym] = Q.hawkes_oos(t_h, horizon)
        out[sym].pop("params", None)
    return out


def orderflow_section() -> dict:
    from lab.crypto import TRAIN, VAL, load_m5

    res: dict = {"rules": {}, "note": "2025+ je kripto test period koji je već otvoren — prikazan samo informativno"}
    pv, keys = [], []
    for sym in ("BTCUSDT", "ETHUSDT"):
        g = load_m5(sym, None)
        o, h, lo, c = (g[k].to_numpy() for k in ("open", "high", "low", "close"))
        sig = OF.signals(o, h, lo, c, g["volume"].to_numpy(), g["buy_volume"].to_numpy())
        ts = g.index
        for rule, lst in sig.items():
            for per, (a, b) in (("train", TRAIN), ("val", VAL), ("2025+", (VAL[1], ts[-1] + pd.Timedelta(days=1)))):
                sub = [(i, d) for i, d in lst if a <= ts[i] < b]
                r = OF.trade_returns(c, sub, CRYPTO_RT)
                n = len(r)
                t = r.mean() / (r.std(ddof=1) / math.sqrt(n)) if n > 2 and r.std(ddof=1) > 0 else 0.0
                p = 1 - Q.N01.cdf(t)
                cell = {
                    "n": n,
                    "mean_pct": round(float(r.mean() * 100), 4) if n else None,
                    "gross_pct": round(float((r.mean() + CRYPTO_RT) * 100), 4) if n else None,
                    "win": round(float((r > 0).mean()), 3) if n else None,
                    "p": round(p, 4),
                }
                res["rules"].setdefault(rule, {})[f"{sym}/{per}"] = cell
                if per != "2025+":
                    pv.append(p)
                    keys.append((rule, f"{sym}/{per}"))
    rej, adj = benjamini_hochberg(pv)
    for (rule, ck), a, j in zip(keys, adj, rej, strict=True):
        res["rules"][rule][ck]["p_fdr"] = round(float(a), 4)
        res["rules"][rule][ck]["fdr_ok"] = bool(j)
    res["verdicts"] = {
        rule: all(
            v["n"] >= 30 and (v["mean_pct"] or 0) > 0 and v.get("fdr_ok") for k, v in cells.items() if k[-5:] != "2025+"
        )
        for rule, cells in res["rules"].items()
    }
    return res


def dsr_section() -> dict:
    """Deflated Sharpe of the best configuration across everything the lab tested."""
    p = Path(__file__).resolve().parent / "output" / "eval_real_through23.json"
    if not p.exists():
        return {"ok": False}
    rows = json.loads(p.read_text())["rows"]
    srs = []
    for r in rows:
        pl = r["pooled"]
        ci = pl.get("ci") or [None, None]
        if pl["n"] >= 30 and ci[0] is not None and ci[0] == ci[0]:
            sd = (ci[1] - ci[0]) / (2 * 1.96) * math.sqrt(pl["n"])
            if sd > 0:
                srs.append((pl["mean_r"] / sd, pl["n"], r["label"], pl["mean_r"], pl["win"], pl.get("pf")))
    if not srs:
        return {"ok": False}
    sr_vals = np.array([s[0] for s in srs])
    best = max(srs, key=lambda s: s[0])
    n_trials = 2110  # cumulative configurations tested (docs/EXPERIMENTS.md)
    d = Q.deflated_sharpe(best[0], best[1], 0.0, 3.0, n_trials, float(sr_vals.std(ddof=1)))
    win, mean_r = best[4], best[3]
    payoff = (mean_r + (1 - win)) / win if win > 0 else 0  # average win in R given average loss of 1 R
    return {
        "ok": True,
        "best": best[2],
        "n": best[1],
        "sr_per_trade": round(best[0], 3),
        "configs_with_n30": len(srs),
        "dsr": d,
        "kelly_naive": round(Q.kelly(win, payoff), 3),
        "kelly_deflated": 0.0 if (d["dsr"] or 0) < 0.95 else None,
        "assumption": "skew 0, kurtosis 3 (normalni R povrati); N = 2110 kumulativnih konfiguracija",
    }


def main() -> None:
    rep: dict[str, Any] = {"generated_at": datetime.now(UTC).isoformat(timespec="seconds")}
    for name, fn in (
        ("pairs", pairs_section),
        ("single", single_asset_section),
        ("xs_momentum", xs_section),
        ("rv", rv_section),
        ("hawkes", hawkes_section),
        ("orderflow", orderflow_section),
        ("dsr", dsr_section),
    ):
        print(f"== {name}", flush=True)
        rep[name] = fn()
        print(json.dumps(rep[name], ensure_ascii=False)[:1500], flush=True)
    OUT.write_text(json.dumps(rep, ensure_ascii=False))


if __name__ == "__main__":
    main()
