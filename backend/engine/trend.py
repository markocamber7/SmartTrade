"""Time-series momentum (Moskowitz, Ooi & Pedersen 2012), implemented exactly as pre-registered in docs/EXPERIMENTS.md.

Same code for the backtest and for the live signals in the app.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pandas as pd

RAW = Path(__file__).resolve().parents[2] / "data" / "raw" / "trend"

MARKETS: dict[str, tuple[str, str]] = {  # file id -> (display name, class)
    "DEXUSEU": ("EUR/USD", "fx"),
    "DEXUSUK": ("GBP/USD", "fx"),
    "DEXJPUS": ("USD/JPY", "fx"),
    "DEXSZUS": ("USD/CHF", "fx"),
    "DEXCAUS": ("USD/CAD", "fx"),
    "DEXUSAL": ("AUD/USD", "fx"),
    "DEXUSNZ": ("NZD/USD", "fx"),
    "DEXSDUS": ("USD/SEK", "fx"),
    "DEXNOUS": ("USD/NOK", "fx"),
    "NASDAQCOM": ("Nasdaq Composite", "equity"),
    "NIKKEI225": ("Nikkei 225", "equity"),
    "DCOILWTICO": ("WTI nafta", "energy"),
    "DCOILBRENTEU": ("Brent nafta", "energy"),
    "DHHNGSP": ("Prirodni plin (Henry Hub)", "energy"),
    "DGS10": ("US obveznica 10 g.", "bond"),
    "DGS2": ("US obveznica 2 g.", "bond"),
    "BTCUSDT": ("Bitcoin", "crypto"),
    "ETHUSDT": ("Ethereum", "crypto"),
}
COST_BP = {"fx": 2.0, "equity": 5.0, "bond": 3.0, "energy": 10.0, "crypto": 15.0}
DURATION = {"DGS10": 8.0, "DGS2": 1.9}
TARGET_VOL = 0.40  # per asset, as in MOP 2012
LOOKBACK_M = 12
EWMA_COM = 60
ANN = 261


def load_closes(raw: Path = RAW) -> dict[str, pd.Series]:
    out = {}
    for mid in list(MARKETS) + ["DTB3"]:
        p = raw / f"{mid}.csv"
        if p.exists():
            s = pd.read_csv(p, parse_dates=["date"], index_col="date")["close"].astype(float)
            out[mid] = s[~s.index.duplicated()].sort_index()
    return out


def daily_returns(closes: dict[str, pd.Series]) -> pd.DataFrame:
    """Daily returns per market. Bonds: synthetic excess return from yields; others: price returns."""
    cash = closes.get("DTB3")
    rets = {}
    for mid, s in closes.items():
        if mid == "DTB3" or mid not in MARKETS:
            continue
        if MARKETS[mid][1] == "bond":
            y = s / 100.0
            r = y.shift(1) / 252 - DURATION[mid] * y.diff()
            if cash is not None:
                r = r - (cash.reindex(r.index).ffill() / 100.0) / 252
        else:
            prev = s.shift(1)
            r = (s - prev) / prev
            r[(s <= 0) | (prev <= 0)] = 0.0  # WTI traded below zero in April 2020: no meaningful return
        rets[mid] = r.dropna()
    return pd.DataFrame(rets).sort_index()


def ex_ante_vol(rets: pd.DataFrame) -> pd.DataFrame:
    """EWMA annualised volatility known at the close of each day (centre of mass 60 days)."""
    var = (rets**2).ewm(com=EWMA_COM, min_periods=60).mean()
    return np.sqrt(var * ANN)


def monthly_positions(rets: pd.DataFrame) -> pd.DataFrame:
    """Position (notional as fraction of capital) per market, decided at each month end with data up to that day."""
    vol = ex_ante_vol(rets)
    month_end = rets.groupby(rets.index.to_period("M")).apply(lambda x: x.index.max())
    me = pd.DatetimeIndex(month_end.values)
    cum = (1 + rets.fillna(0)).cumprod()
    level = cum.reindex(me)
    past = level / level.shift(LOOKBACK_M) - 1
    # require a real 12-month history for the asset (not filled zeros)
    first = rets.apply(lambda c: c.first_valid_index())
    for c in past.columns:
        past.loc[past.index < first[c] + pd.DateOffset(months=LOOKBACK_M), c] = np.nan
    sig = np.sign(past)
    pos = sig * (TARGET_VOL / vol.reindex(me))
    return pos.replace([np.inf, -np.inf], np.nan)


@dataclass
class TrendResult:
    daily: pd.Series  # portfolio daily return (net)
    monthly: pd.Series
    positions: pd.DataFrame
    n_markets: pd.Series


def backtest(rets: pd.DataFrame, costs: bool = True) -> TrendResult:
    pos_m = monthly_positions(rets)
    # position decided at month end t applies from the next trading day
    pos_d = pos_m.reindex(rets.index, method="ffill").shift(1)
    contrib = pos_d * rets
    n = pos_d.notna().sum(axis=1)
    gross = contrib.sum(axis=1) / n.replace(0, np.nan)
    if costs:
        cls = {c: MARKETS[c][1] for c in rets.columns}
        bp = pd.Series({c: COST_BP[cls[c]] for c in rets.columns}) / 1e4
        turnover = pos_m.fillna(0).diff().abs()
        turnover.iloc[0] = pos_m.fillna(0).iloc[0].abs()
        cost_m = (turnover * bp).sum(axis=1) / pos_m.notna().sum(axis=1).replace(0, np.nan)
        cost_d = pd.Series(0.0, index=rets.index)
        nxt = rets.index.searchsorted(cost_m.index, side="right")
        for i, c in zip(nxt, cost_m.fillna(0).values, strict=True):
            if i < len(cost_d):
                cost_d.iloc[i] += c
        gross = gross - cost_d
    daily = gross.dropna()
    monthly = (1 + daily).groupby(daily.index.to_period("M")).prod() - 1
    return TrendResult(daily, monthly, pos_m, n)


def buy_and_hold(rets: pd.DataFrame) -> pd.Series:
    """Equal-risk long-only benchmark with the same volatility scaling (monthly)."""
    vol = ex_ante_vol(rets)
    w = (TARGET_VOL / vol).shift(1)
    contrib = w * rets
    n = w.notna().sum(axis=1)
    d = (contrib.sum(axis=1) / n.replace(0, np.nan)).dropna()
    return (1 + d).groupby(d.index.to_period("M")).prod() - 1


def stats(monthly: pd.Series, target_vol: float = 0.10, seed: int = 3) -> dict:
    m = monthly.dropna()
    if len(m) < 12:
        return {"months": len(m)}
    ann_ret, ann_vol = float(m.mean() * 12), float(m.std(ddof=1) * np.sqrt(12))
    sharpe = ann_ret / ann_vol if ann_vol else float("nan")
    t = float(m.mean() / (m.std(ddof=1) / np.sqrt(len(m))))
    from math import erfc, sqrt

    p = 0.5 * erfc(t / sqrt(2))
    rng = np.random.default_rng(seed)
    a = m.to_numpy()
    bs = [
        np.mean(s) / np.std(s, ddof=1) * np.sqrt(12) for s in (a[rng.integers(0, len(a), len(a))] for _ in range(3000))
    ]
    scale = target_vol / ann_vol if ann_vol else 0
    eq = (1 + m * scale).cumprod()
    dd = float((1 - eq / eq.cummax()).max())
    years = len(m) / 12
    return {
        "months": len(m),
        "start": str(m.index[0]),
        "end": str(m.index[-1]),
        "ann_return_raw": ann_ret,
        "ann_vol_raw": ann_vol,
        "sharpe": sharpe,
        "sharpe_ci": [float(np.quantile(bs, 0.025)), float(np.quantile(bs, 0.975))],
        "t": t,
        "p": p,
        "win_months": float((m > 0).mean()),
        f"cagr_at_{int(target_vol * 100)}vol": float(eq.iloc[-1] ** (1 / years) - 1),
        "max_dd_at_target": dd,
        "growth_of_10000": float(10000 * eq.iloc[-1]),
    }


def current_signals(rets: pd.DataFrame, portfolio_vol: float = 0.10) -> list[dict]:
    """Latest month-end decision per market, scaled so the whole portfolio targets ``portfolio_vol``."""
    pos = monthly_positions(rets)
    last = pos.dropna(how="all").iloc[-1]
    hist = backtest(rets, costs=False).monthly
    scale = portfolio_vol / float(hist.std(ddof=1) * np.sqrt(12)) if len(hist) > 24 else 0.25
    n = int(last.notna().sum())
    out = []
    cum = (1 + rets.fillna(0)).cumprod()
    for mid, w in last.items():
        if np.isnan(w):
            continue
        r12 = float(cum[mid].iloc[-1] / cum[mid].asof(pos.index[-1] - pd.DateOffset(months=12)) - 1)
        out.append(
            {
                "market": mid,
                "name": MARKETS[mid][0],
                "asset_class": MARKETS[mid][1],
                "direction": "long" if w > 0 else "short",
                "weight": float(w / n * scale),
                "past_12m": r12,
                "decided_at": str(pos.index[-1].date()),
            }
        )
    return sorted(out, key=lambda x: -abs(x["weight"]))
