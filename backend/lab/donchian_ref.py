"""Round 45: Donchian breakout + ATR trailing stop, reproduced from the public repo Tttiiimmm-code/trading-bot.

Independent re-implementation of its trend strategy (ict_bot/strategy/trend_strategy.py) and bar loop
(backtest/engine.py + execution/paper.py), then a walk-forward test on the user's own instruments.
Pre-registered in docs/EXPERIMENTS.md (round 45). Signals only; nothing here places orders.

    PYTHONPATH=. python -m lab.donchian_ref crypto      # 45A-D: 10 crypto markets, reference rules, portfolio
    PYTHONPATH=. python -m lab.donchian_ref verify REF.json   # 45B: trade-by-trade match with the reference engine
    PYTHONPATH=. python -m lab.donchian_ref mine        # 45E: EURUSD, GBPUSD, XAUUSD, NAS100, US500 walk-forward
"""

from __future__ import annotations

import itertools
import json
import math
import sys
from dataclasses import asdict, dataclass, replace
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from engine.stats import p_value_positive_mean

OUT = Path(__file__).resolve().parent / "output" / "donchian_ref"
CRYPTO = ["BTC", "ETH", "LTC", "XRP", "ADA", "LINK", "BCH", "SOL", "DOGE", "AVAX"]
PUBLISHED = {"n": 4053, "mean_r": 0.169, "t": 5.68, "cagr": 0.345, "max_dd": -0.351, "sharpe": 1.29}
REPO_COMMIT = pd.Timestamp("2026-09-18", tz="UTC")
END = pd.Timestamp("2026-12-01", tz="UTC")
# my instruments: name -> (HistData symbol, cost table key, swap per night as a fraction of notional)
MINE = {
    "EURUSD": ("EURUSD", "EURUSD", 0.0001),
    "GBPUSD": ("GBPUSD", "GBPUSD", 0.0001),
    "XAUUSD": ("XAUUSD", "XAUUSD", 0.0002),
    "NAS100": ("NSXUSD", "US100", 0.0002),
    "US500": ("SPXUSD", "US500", 0.0002),
}
NO_DATA = {"USDJPY": "HistData USDJPY nije preuzet", "US30": "nema besplatnih podataka za US30"}
YEARS = [2022, 2023, 2024, 2025]
TF_HOURS = {"H1": 1, "H4": 4, "D": 24}


@dataclass(frozen=True)
class Cfg:
    entry_period: int = 20
    atr_period: int = 14
    stop_mult: float = 2.0
    trail_mult: float = 3.0
    regime: int = 100
    allow_long: bool = True
    allow_short: bool = True
    expiry: int = 2  # bars a pending limit at the signal close may wait for a fill


@dataclass(frozen=True)
class Fees:
    """Crypto (reference): percent fees. CFD/FX: round-trip cost in price units + swap per night (fraction)."""

    maker_pct: float = 0.02
    taker_pct: float = 0.05
    slip_pct: float = 0.02
    cfd_key: str | None = None
    swap_night: float = 0.0


# ------------------------------------------------------------------ indicators (as in the reference)
def indicators(df: pd.DataFrame, cfg: Cfg) -> dict[str, np.ndarray]:
    h, lo, c = (df[k].to_numpy(float) for k in ("high", "low", "close"))
    n = len(c)
    prev = np.r_[c[0], c[:-1]]
    tr = np.maximum.reduce([h - lo, np.abs(h - prev), np.abs(lo - prev)])
    atr = pd.Series(tr).rolling(cfg.atr_period, min_periods=1).mean().to_numpy()
    up, dn = np.full(n, np.nan), np.full(n, np.nan)
    p = cfg.entry_period
    if n > p:
        up[p:] = pd.Series(h).rolling(p).max().to_numpy()[p - 1 : -1]  # the p bars before each bar
        dn[p:] = pd.Series(lo).rolling(p).min().to_numpy()[p - 1 : -1]
    reg = pd.Series(c).rolling(cfg.regime).mean().to_numpy() if cfg.regime else np.full(n, np.nan)
    return {"up": up, "dn": dn, "atr": atr, "reg": reg}


def signal_at(ind: dict[str, np.ndarray], c: np.ndarray, i: int, cfg: Cfg) -> tuple[int, float, float] | None:
    """(side, stop, trail distance) when bar i's close breaks the channel, else None. Uses bars <= i only."""
    if i + 1 < max(cfg.entry_period, 10, cfg.atr_period, cfg.regime) + 2:
        return None
    up, dn, a, px = ind["up"][i], ind["dn"][i], ind["atr"][i], c[i]
    if math.isnan(up) or math.isnan(dn) or a <= 0:
        return None
    side = 1 if px > up else -1 if px < dn else 0
    if side == 0 or (side > 0 and not cfg.allow_long) or (side < 0 and not cfg.allow_short):
        return None
    if (
        cfg.regime
        and not math.isnan(ind["reg"][i])
        and (side > 0 and px < ind["reg"][i] or side < 0 and px > ind["reg"][i])
    ):
        return None
    return side, px - side * cfg.stop_mult * a, cfg.trail_mult * a


# ------------------------------------------------------------------ bar loop (as in the reference)
def backtest(
    df: pd.DataFrame, cfg: Cfg, fees: Fees = Fees(), state: dict[str, Any] | None = None
) -> list[dict[str, Any]]:
    """Trades with net R (pnl per unit / initial stop distance) and r_ref (the reference's R on a compounding
    1 % account, used only to match its numbers). Stop is checked before a pending entry fills; the trail moves on
    the close after the bar was checked; a stop fills at the stop level (plus slippage)."""
    o, h, lo, c = (df[k].to_numpy(float) for k in ("open", "high", "low", "close"))
    idx = df.index
    ind = indicators(df, cfg)
    trades: list[dict[str, Any]] = []
    pos: dict[str, Any] | None = None
    pend: dict[str, Any] | None = None
    bal = 10_000.0
    for i in range(len(c)):
        if pos is not None:
            d = pos["side"]
            if (lo[i] <= pos["stop"]) if d > 0 else (h[i] >= pos["stop"]):
                px = pos["stop"]
                if fees.cfd_key is None:
                    px = px - d * px * fees.slip_pct / 100
                trades.append(_close(pos, px, i, idx, fees))
                bal += trades[-1]["_pnl_ref"]
                pos = None
            else:
                ref = c[i]
                pos["stop"] = max(pos["stop"], ref - pos["trail"]) if d > 0 else min(pos["stop"], ref + pos["trail"])
        if pend is not None:
            filled = lo[i] <= pend["entry"] <= h[i]
            if filled:
                amount = bal * 0.01 / abs(pend["entry"] - pend["stop"])
                fee_in = amount * pend["entry"] * fees.maker_pct / 100 if fees.cfd_key is None else 0.0
                bal -= fee_in
                eq_open = bal + (c[i] - pend["entry"]) * amount * pend["side"]
                pos = {
                    **pend,
                    "i": i,
                    "amount": amount,
                    "fee_in": fee_in,
                    "eq_open": eq_open,
                    "risk": abs(pend["entry"] - pend["stop"]),
                }
            if filled or i - pend["at"] >= cfg.expiry:
                pend = None
        if pend is None and pos is None:
            s = signal_at(ind, c, i, cfg)
            if s is not None:
                pend = {"side": s[0], "entry": c[i], "stop": s[1], "trail": s[2], "at": i, "atr": ind["atr"][i]}
    if state is not None:  # what is open or waiting after the last closed bar (live paper tracking)
        state["position"] = (
            None
            if pos is None
            else {
                "side": "long" if pos["side"] > 0 else "short",
                "entry": float(pos["entry"]),
                "stop": float(pos["stop"]),
                "trail": float(pos["trail"]),
                "atr": float(pos["atr"]),
                "open": str(idx[pos["i"]]),
                "signal": str(idx[pos["at"]]),
                "initial_stop": float(pos["entry"] - pos["side"] * pos["risk"]),
            }
        )
        state["pending"] = (
            None
            if pend is None
            else {
                "side": "long" if pend["side"] > 0 else "short",
                "entry": float(pend["entry"]),
                "stop": float(pend["stop"]),
                "trail": float(pend["trail"]),
                "atr": float(pend["atr"]),
                "signal": str(idx[pend["at"]]),
                "expires_after_bars": int(cfg.expiry - (len(c) - 1 - pend["at"])),
            }
        )
        i = len(c) - 1
        state["last"] = {
            "time": str(idx[i]),
            "close": float(c[i]),
            "atr": float(ind["atr"][i]),
            "upper": float(ind["up"][i]),
            "lower": float(ind["dn"][i]),
            "regime": None if not cfg.regime or math.isnan(ind["reg"][i]) else float(ind["reg"][i]),
        }
    return [{k: v for k, v in t.items() if not k.startswith("_")} for t in trades]


def _close(pos: dict[str, Any], px: float, i: int, idx: pd.DatetimeIndex, fees: Fees) -> dict[str, Any]:
    d, e, amt = pos["side"], pos["entry"], pos["amount"]
    gross = (px - e) * d
    if fees.cfd_key is None:
        fee_out = amt * px * fees.taker_pct / 100
        cost_unit = (pos["fee_in"] + fee_out) / amt
    else:
        from lab.spec5.common import cost_price

        nights = max(0, (idx[i].normalize() - idx[pos["i"]].normalize()).days)
        cost_unit = cost_price(fees.cfd_key, e) + fees.swap_night * e * nights
        fee_out = 0.0
    net_unit = gross - cost_unit
    pnl_ref = net_unit * amt
    return {
        "side": "long" if d > 0 else "short",
        "signal": str(idx[pos["at"]]),
        "open": str(idx[pos["i"]]),
        "close": str(idx[i]),
        "entry": float(e),
        "exit": float(px),
        "atr": float(pos["atr"]),
        "r": float(net_unit / pos["risk"]),
        "r_ref": float(pnl_ref / (pos["eq_open"] * 0.01)),
        "cost_r": float(cost_unit / pos["risk"]),
        "bars": int(i - pos["i"]),
        "_pnl_ref": pnl_ref + pos["fee_in"],  # balance change at the exit (the entry fee was paid at the entry)
    }


# ------------------------------------------------------------------ metrics
def metrics(trades: list[dict[str, Any]], risk: float = 0.01) -> dict[str, Any]:
    """Per-trade and equity metrics at a fixed fraction of equity risked per trade (sequential, no overlap)."""
    if not trades:
        return {"n": 0}
    t = pd.DataFrame(trades).sort_values("close")
    r = t["r"].to_numpy()
    n = len(r)
    win, loss = r[r > 0], r[r <= 0]
    eq = np.cumprod(1 + risk * r)
    peak = np.maximum.accumulate(np.r_[1.0, eq])[1:]
    dd = float((eq / peak - 1).min())
    close = pd.to_datetime(t["close"])
    days = max(1.0, (close.iloc[-1] - pd.to_datetime(t["open"]).iloc[0]).days)
    cagr = float(eq[-1] ** (365.25 / days) - 1) if eq[-1] > 0 else -1.0
    monthly = pd.Series(risk * r, index=close.values).groupby(close.dt.to_period("M").values).sum()
    mstd = monthly.std()
    down = monthly[monthly < 0].std()
    top5 = np.sort(r)[:-5] if n > 5 else np.array([])
    rng = np.random.default_rng(45)
    mc_total = np.array([rng.choice(r, n).sum() for _ in range(2000)])
    mc_dd = []
    for _ in range(500):
        e = np.cumprod(1 + risk * rng.permutation(r))
        mc_dd.append(float((e / np.maximum.accumulate(np.r_[1.0, e])[1:] - 1).min()))
    return {
        "n": n,
        "net_r": float(r.sum()),
        "mean_r": float(r.mean()),
        "p": float(p_value_positive_mean(r)) if n >= 2 else None,
        "t": float(r.mean() / (r.std(ddof=1) / math.sqrt(n))) if n > 2 and r.std() > 0 else None,
        "pf": float(win.sum() / -loss.sum()) if loss.sum() < 0 else None,
        "win": float((r > 0).mean()),
        "avg_rr": float(win.mean() / -loss.mean()) if len(win) and len(loss) and loss.mean() < 0 else None,
        "expectancy_r": float(r.mean()),
        "net_pct": float(eq[-1] - 1),
        "cagr": cagr,
        "max_dd": dd,
        "recovery": float((eq[-1] - 1) / -dd) if dd < 0 else None,
        "sharpe": float(monthly.mean() / mstd * math.sqrt(12)) if len(monthly) > 2 and mstd > 0 else None,
        "sortino": float(monthly.mean() / down * math.sqrt(12)) if len(monthly) > 2 and down and down > 0 else None,
        "months_positive": float((monthly > 0).mean()),
        "without_top5_mean_r": float(top5.mean()) if len(top5) else None,
        "mc_total_r_p05": float(np.percentile(mc_total, 5)),
        "mc_dd_p05": float(np.percentile(mc_dd, 5)),
        "years": {
            str(k): {"n": int(len(v)), "r": round(float(v.sum()), 2)} for k, v in t.groupby(close.dt.year.values)["r"]
        },
        "months": {str(k): round(float(v), 4) for k, v in monthly.items()},
        "long": {
            "n": int((t.side == "long").sum()),
            "mean_r": float(t[t.side == "long"].r.mean()) if (t.side == "long").any() else None,
        },
        "short": {
            "n": int((t.side == "short").sum()),
            "mean_r": float(t[t.side == "short"].r.mean()) if (t.side == "short").any() else None,
        },
    }


def portfolio(trades: list[dict[str, Any]], risk: float = 0.005, max_open: int = 5) -> dict[str, Any]:
    """One shared account: risk a fraction of current (closed) equity per trade, at most max_open at once."""
    ev = sorted(
        [(pd.Timestamp(t["open"]), 1, k) for k, t in enumerate(trades)]
        + [(pd.Timestamp(t["close"]), 0, k) for k, t in enumerate(trades)],
        key=lambda x: (x[0], x[1]),
    )
    eq, taken = 1.0, 0
    opened: dict[int, float] = {}
    curve: list[tuple[pd.Timestamp, float]] = []
    for ts, kind, k in ev:
        if kind == 1:
            if len(opened) < max_open:
                opened[k] = eq * risk
                taken += 1
        elif k in opened:
            eq += trades[k]["r"] * opened.pop(k)
            curve.append((ts, eq))
    s = pd.Series([v for _, v in curve], index=pd.DatetimeIndex([t for t, _ in curve])).groupby(level=0).last()
    daily = s.resample("D").last().ffill()
    ret = daily.pct_change().dropna()
    years = (daily.index[-1] - daily.index[0]).days / 365.25
    dd = float((daily / daily.cummax() - 1).min())
    yearly = daily.resample("YE").last().pct_change()
    yearly.iloc[0] = daily.resample("YE").last().iloc[0] - 1
    return {
        "trades_taken": taken,
        "cagr": float(daily.iloc[-1] ** (1 / years) - 1),
        "max_dd": dd,
        "sharpe": float(ret.mean() / ret.std() * math.sqrt(365)) if ret.std() > 0 else None,
        "years": {str(k.year): round(float(v), 4) for k, v in yearly.items()},
        "note": "kapital na zatvorenim tradeovima (bez dnevnog vrednovanja otvorenih pozicija)",
    }


# ------------------------------------------------------------------ 45A-D crypto
def run_crypto() -> dict[str, Any]:
    from lab import hunt as H

    all_t: list[dict[str, Any]] = []
    per: dict[str, Any] = {}
    for m in CRYPTO:
        cache = OUT / f"{m}USDT_H4.pkl"
        if cache.exists():
            df = pd.read_pickle(cache)
        else:
            df = H.fetch(f"{m}USDT", "H4", pd.Timestamp("2017-08-01", tz="UTC"), END)
            OUT.mkdir(parents=True, exist_ok=True)
            df.to_pickle(cache)
        df = df[df.index < END]
        tr = backtest(df, Cfg())
        for t in tr:
            t["market"] = m
        all_t += tr
        per[m] = {
            "n": len(tr),
            "mean_r": float(np.mean([t["r"] for t in tr])),
            "mean_r_ref": float(np.mean([t["r_ref"] for t in tr])),
        }
    rr = np.array([t["r_ref"] for t in all_t])
    after = [t for t in all_t if pd.Timestamp(t["open"]) >= REPO_COMMIT]
    res = {
        "published": PUBLISHED,
        "reference_r": {
            "n": len(rr),
            "mean_r": float(rr.mean()),
            "t": float(rr.mean() / (rr.std(ddof=1) / math.sqrt(len(rr)))),
        },
        "metrics_1pct": metrics(all_t),
        "per_market": per,
        "portfolio_05pct_max5": portfolio(all_t),
        "after_publication": {"n": len(after), "mean_r": float(np.mean([t["r"] for t in after])) if after else None},
        "trades": all_t,
    }
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "crypto.json").write_text(json.dumps(res, default=str))
    return res


def verify(ref_path: str) -> dict[str, Any]:
    """45B: share of the reference engine's trades that my engine reproduces (same market, open, close)."""
    ref = json.loads(Path(ref_path).read_text())
    mine = json.loads((OUT / "crypto.json").read_text())["trades"]
    key = lambda m, o, c: (m, pd.Timestamp(o).isoformat(), pd.Timestamp(c).isoformat())  # noqa: E731
    a = {key(t["m"], t["open"], t["close"]) for t in ref}
    b = {key(t["market"], t["open"], t["close"]) for t in mine}
    out = {"reference": len(a), "mine": len(b), "same": len(a & b), "share": len(a & b) / max(1, len(a))}
    out["passes"] = out["share"] >= 0.99
    (OUT / "verify.json").write_text(json.dumps(out))
    return out


# ------------------------------------------------------------------ 45E my instruments
def load_mine(name: str, tf: str) -> pd.DataFrame:
    from engine.data import load_m1, resample

    m1 = load_m1(MINE[name][0], YEARS)
    return resample(m1, tf)[["open", "high", "low", "close"]].dropna()


GRID: dict[str, list[Any]] = {
    "tf": ["H1", "H4", "D"],
    "entry_period": [10, 20, 55],
    "stop_mult": [2.0, 3.0],
    "trail_mult": [2.0, 3.0, 4.0],
    "regime": [0, 100],
    "short": [True, False],
}


def grid_cfgs() -> list[tuple[str, Cfg]]:
    out = []
    for tf, p, s, tr, rg, sh in itertools.product(*GRID.values()):
        out.append((tf, Cfg(entry_period=p, stop_mult=s, trail_mult=tr, regime=rg, allow_short=sh)))
    return out


def _neighbours(tf: str, cfg: Cfg) -> list[tuple[str, Cfg]]:
    out = []
    for field, vals in (
        ("entry_period", GRID["entry_period"]),
        ("stop_mult", GRID["stop_mult"]),
        ("trail_mult", GRID["trail_mult"]),
    ):
        k = vals.index(getattr(cfg, field))
        for j in (k - 1, k + 1):
            if 0 <= j < len(vals):
                out.append((tf, replace(cfg, **{field: vals[j]})))
    return out


def _period(trades: list[dict[str, Any]], start: str, end: str) -> list[dict[str, Any]]:
    a, b = pd.Timestamp(start, tz="UTC"), pd.Timestamp(end, tz="UTC")
    return [t for t in trades if a <= pd.Timestamp(t["signal"]) < b]


def _score(tr: list[dict[str, Any]]) -> float:
    r = np.array([t["r"] for t in tr])
    return float(r.mean() / (r.std(ddof=1) / math.sqrt(len(r)))) if len(r) >= 30 and r.std() > 0 else -1e9


def _runner(data: dict[str, pd.DataFrame], fees: Fees):  # noqa: ANN202
    """Cached backtest for one instrument."""
    cache: dict[tuple[str, Cfg], list[dict[str, Any]]] = {}

    def run(tf: str, cfg: Cfg) -> list[dict[str, Any]]:
        if (tf, cfg) not in cache:
            cache[(tf, cfg)] = backtest(data[tf], cfg, fees)
        return cache[(tf, cfg)]

    return run


def run_mine() -> dict[str, Any]:
    res: dict[str, Any] = {"no_data": NO_DATA, "instruments": {}}
    for name, (_, key, swap) in MINE.items():
        fees = Fees(cfd_key=key, swap_night=swap)
        data = {tf: load_mine(name, tf) for tf in GRID["tf"]}
        run = _runner(data, fees)
        as_is = run("H4", Cfg())
        wf_oos: list[dict[str, Any]] = []
        picks: list[dict[str, Any]] = []
        for train_end, test_end in (("2024-01-01", "2025-01-01"), ("2025-01-01", "2026-01-01")):
            best, best_s = None, -1e9
            for tf, cfg in grid_cfgs():
                tr = _period(run(tf, cfg), "2022-01-01", train_end)
                s = _score(tr)
                if s <= best_s:
                    continue
                nbs = _neighbours(tf, cfg)
                pos = sum(
                    np.mean([t["r"] for t in _period(run(*nb), "2022-01-01", train_end)] or [-1]) > 0 for nb in nbs
                )
                if nbs and pos / len(nbs) >= 2 / 3:
                    best, best_s = (tf, cfg), s
            if best is None:
                picks.append({"train_end": train_end, "pick": None})
                continue
            test = _period(run(*best), train_end, test_end)
            wf_oos += test
            picks.append(
                {"train_end": train_end, "tf": best[0], "cfg": asdict(best[1]), "train_t": best_s, "test_n": len(test)}
            )
        m = metrics(wf_oos)
        ok = (
            m.get("n", 0) >= 30
            and (m.get("mean_r") or 0) > 0
            and (m.get("p") or 1) < 0.01
            and (m.get("without_top5_mean_r") or -1) > 0
            and m.get("mc_total_r_p05", -1) > 0
        )
        suspicious = (m.get("pf") or 0) > 2 or (m.get("win") or 0) > 0.7
        res["instruments"][name] = {
            "as_is_h4": metrics(as_is),
            "walk_forward": {"picks": picks, "oos": m},
            "passes": bool(ok and not suspicious),
            "suspicious": bool(ok and suspicious),
            "oos_trades": wf_oos,
        }
        print(
            name,
            "as-is",
            round(res["instruments"][name]["as_is_h4"].get("mean_r") or 0, 3),
            "WF-OOS",
            m.get("n"),
            m.get("mean_r"),
            m.get("p"),
            "pass",
            ok,
            flush=True,
        )
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "mine.json").write_text(json.dumps(res, default=str))
    return res


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else "crypto"
    if cmd == "crypto":
        r = run_crypto()
        print(json.dumps({k: v for k, v in r.items() if k not in ("trades",)}, default=str, indent=1)[:3000])
    elif cmd == "verify":
        print(verify(sys.argv[2]))
    elif cmd == "mine":
        run_mine()
