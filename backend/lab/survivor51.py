"""Round 51: attack on the crypto daily trend rule (pre-registered in docs/EXPERIMENTS.md).

Point-in-time universe from ALL Binance USDT spot pairs, delisted ones included (survivorship-free), parameter
plateau and the opposite rule as a control. The rule itself is unchanged (engine `cvd_trend`, price-only, trail).

    PYTHONPATH=. python -m lab.survivor51
"""

from __future__ import annotations

import json
import time
import urllib.parse
import urllib.request
from dataclasses import replace
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from engine.costs import CRYPTO_COST
from engine.data import Bars
from engine.simulator import simulate
from engine.stats import p_value_positive_mean, summarize
from engine.strategies import families as F
from engine.strategies.context import Context
from engine.strategies.registry import StrategyConfig, apply_filters, finalize

OUT = Path(__file__).resolve().parent / "output" / "survivor51"
API = "https://data-api.binance.vision/api/v3"
STABLE = {
    "USDC",
    "BUSD",
    "TUSD",
    "PAX",
    "USDP",
    "DAI",
    "FDUSD",
    "USDS",
    "SUSD",
    "UST",
    "USTC",
    "EUR",
    "GBP",
    "AUD",
    "TRY",
    "BRL",
    "RUB",
    "BIDR",
    "IDRT",
    "NGN",
    "UAH",
    "ZAR",
    "PLN",
    "RON",
    "ARS",
    "JPY",
    "BKRW",
    "EURI",
    "AEUR",
    "USDE",
    "XUSD",
    "BFUSD",
    "USD1",
    "PAXG",
    "WBTC",
    "WBETH",
    "BETH",
    "USDSB",
    "VAI",
    "USDT",
}
LEVER = ("UP", "DOWN", "BULL", "BEAR")
TOP = 50
LOOKBACKS = [20, 40, 60, 90, 120, 180]
START, END = pd.Timestamp("2018-01-01", tz="UTC"), pd.Timestamp("2026-12-01", tz="UTC")


def _get(url: str) -> Any:
    for k in range(5):
        try:
            with urllib.request.urlopen(url, timeout=60) as r:  # noqa: S310 — fixed https host
                return json.loads(r.read())
        except Exception:  # noqa: BLE001 — retry transient network errors
            time.sleep(3 * (k + 1))
    raise RuntimeError(url)


def symbols() -> list[str]:
    info = _get(f"{API}/exchangeInfo?permissions=SPOT")
    out = []
    for s in info["symbols"]:
        base = s["baseAsset"]
        if s["quoteAsset"] != "USDT" or base in STABLE or base.endswith(LEVER):
            continue
        out.append(s["symbol"])
    return sorted(out)


def daily(sym: str) -> pd.DataFrame | None:
    f = OUT / "d" / f"{sym}.pkl"
    if f.exists():
        return pd.read_pickle(f)
    rows: list[list] = []
    t = int(START.timestamp() * 1000) - 200 * 86_400_000
    stop = int(END.timestamp() * 1000)
    while t < stop:
        part = _get(f"{API}/klines?symbol={urllib.parse.quote(sym)}&interval=1d&limit=1000&startTime={t}")
        if not part:
            break
        rows += part
        t = part[-1][0] + 86_400_000
        time.sleep(0.1)
    if not rows:
        return None
    df = pd.DataFrame(
        {
            "open": [float(k[1]) for k in rows],
            "high": [float(k[2]) for k in rows],
            "low": [float(k[3]) for k in rows],
            "close": [float(k[4]) for k in rows],
            "qvol": [float(k[7]) for k in rows],
        },
        index=pd.to_datetime([k[0] for k in rows], unit="ms", utc=True),
    )
    df = df[~df.index.duplicated()].sort_index()
    df = df[df.index < END]
    f.parent.mkdir(parents=True, exist_ok=True)
    df.to_pickle(f)
    return df


def universe(data: dict[str, pd.DataFrame]) -> pd.DataFrame:
    """Boolean day × symbol: top-50 by trailing 30-day mean quote volume (known that day) with ≥ 120 days history."""
    qv = pd.DataFrame({s: d["qvol"] for s, d in data.items()}).sort_index()
    avg = qv.rolling(30, min_periods=30).mean()
    hist = qv.notna().cumsum() >= 120
    avg = avg.where(hist)
    rank = avg.rank(axis=1, ascending=False)
    return rank <= TOP


def trades_for(sym: str, d: pd.DataFrame, n: int, flip: bool) -> list[dict[str, Any]]:
    lg = pd.DataFrame({c: np.log(d[c].clip(lower=1e-12)) for c in ("open", "high", "low", "close")}, index=d.index)
    lg["close_time"] = lg.index + pd.Timedelta(days=1)
    b = Bars.from_frame(lg, sym, "D")
    ctx = Context({"D": b}, CRYPTO_COST)
    cfg = StrategyConfig("cvd_trend", dict(be=False, cvd=False, exit="trail", n=n, tf="D"))
    setups = F.detect_cvd_trend(ctx, cfg.params)
    if flip:
        setups = [replace(s, direction=-s.direction, stop=2 * s.entry - s.stop) for s in setups]
    sigs = apply_filters(ctx, cfg, finalize(ctx, cfg, setups))
    tr, _ = simulate(b, sigs, CRYPTO_COST)
    return [
        {"sym": sym, "day": pd.Timestamp(int(b.t[t.signal.i]), unit="s", tz="UTC").normalize(), "r": float(t.r)}
        for t in tr
    ]


def evaluate(data: dict[str, pd.DataFrame], uni: pd.DataFrame, n: int, flip: bool = False) -> dict[str, Any]:
    rows = []
    for s, full in data.items():
        gap = full.index.to_series().diff() > pd.Timedelta(days=3)  # halts / reused tickers → separate segments
        for _, d in full.groupby(gap.cumsum()):
            if len(d) < n + 30:
                continue
            for t in trades_for(s, d, n, flip):
                if START <= t["day"] < END and t["day"] in uni.index and bool(uni.at[t["day"], s]):
                    rows.append(t)
    t = pd.DataFrame(rows).sort_values("day")
    r = t.r.to_numpy()
    top = np.sort(r)[:-5]
    years = {str(y): summarize(g.r.to_numpy(), with_ci=False) for y, g in t.groupby(t.day.dt.year)}
    return {
        "n": int(len(r)),
        "mean_r": float(r.mean()),
        "p": float(p_value_positive_mean(r)),
        "win": float((r > 0).mean()),
        "without_top5": float(top.mean()),
        "years": years,
        "years_positive": sum(1 for v in years.values() if (v["mean_r"] or 0) > 0),
        "coins_traded": int(t.sym.nunique()),
    }


def run() -> dict[str, Any]:
    syms = symbols()
    data = {}
    for i, s in enumerate(syms):
        d = daily(s)
        if d is not None and len(d) > 150:
            data[s] = d
        if i % 50 == 0:
            print("download", i, len(syms), flush=True)
    uni = universe(data)
    delisted = [s for s in data if data[s].index[-1] < END - pd.Timedelta(days=5)]
    a = evaluate(data, uni, 60)
    plateau = {str(n): evaluate(data, uni, n)["mean_r"] if n != 60 else a["mean_r"] for n in LOOKBACKS}
    c = evaluate(data, uni, 60, flip=True)
    ok_a = a["n"] >= 500 and a["mean_r"] > 0 and a["p"] < 0.01 and a["years_positive"] >= 6 and a["without_top5"] > 0
    ok_b = sum(v > 0 for v in plateau.values()) >= 5
    ok_c = c["mean_r"] < 0
    res = {
        "round": 51,
        "pairs_total": len(syms),
        "pairs_with_data": len(data),
        "delisted_in_sample": len(delisted),
        "delisted_examples": delisted[:30],
        "51A": a,
        "51B_plateau_mean_r": plateau,
        "51C_opposite": {k: c[k] for k in ("n", "mean_r", "p", "win")},
        "passes": {"A": bool(ok_a), "B": bool(ok_b), "C": bool(ok_c), "all": bool(ok_a and ok_b and ok_c)},
    }
    print(json.dumps({k: v for k, v in res.items() if k != "delisted_examples"}, default=str)[:3000])
    (OUT / "report.json").write_text(json.dumps(res, default=str, indent=1))
    return res


if __name__ == "__main__":
    run()
