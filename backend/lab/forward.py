"""Forward test: locked strategies run on fresh data every day; journal of every trade since FORWARD_START.

    python -m lab.forward [--out ../forward]

Deterministic: each run recomputes the whole forward period from the data, with the same engine code as the backtest
(no hand edits possible). FX needs OANDA_API_KEY (practice account, read-only); crypto uses Binance public data.
Nothing is ever traded.
"""

from __future__ import annotations

import argparse
import json
import os
import time
from datetime import UTC, datetime
from pathlib import Path

import httpx
import numpy as np
import pandas as pd

from engine.costs import CRYPTO_COST, cost_for
from engine.data import Bars, resample
from engine.simulator import simulate
from engine.stats import summarize
from engine.strategies.context import Context
from engine.strategies.registry import StrategyConfig, generate_signals

FORWARD_START = pd.Timestamp("2026-12-01", tz="UTC")  # fixed when the strategies below were locked
WARMUP_DAYS = 420  # weekly SMA50 needs ~1 year of history
TFS = ["M5", "M15", "H1", "H4", "D", "W"]

_REFS = json.loads((Path(__file__).resolve().parent / "output" / "forward_backtest_refs.json").read_text())
_TP_NAME = {"rr2": "TP 1:2", "rr3": "TP 1:3", "liq": "TP HTF likvidnost"}

# All combinations of Marko's strategy (entry TF x take profit x sweep rule), locked on 2026-12-01.
STRATEGIES: dict[str, dict] = {
    key: {
        "name": (
            f"Markova v2 · {key.split('_')[1].upper()} · {_TP_NAME[key.split('_')[2]]}"
            + (" · sweep zatvori natrag" if key.endswith("_cb") else " · sweep wick")
            if key.startswith("fx_")
            else f"Markova v3.2 čisti · {ref['params']['tf']} · "
            + ("TP prvi liquidity" if ref["params"].get("tp") == "first" else "TP 1:2")
            + (" · SMT" if ref["params"].get("smt") else " · bez SMT")
        ),
        "market": "fx",
        "cfg": StrategyConfig(ref.get("family", "ict_marko"), ref["params"]),
        "backtest_mean_r": ref["mean_r"],
    }
    for key, ref in _REFS.items()
}
STRATEGIES["crypto_trend_42"] = {
    "name": "Kripto dnevni trend (22 coina)",
    "market": "crypto_d",
    "cfg": StrategyConfig("cvd_trend", dict(be=False, cvd=False, exit="trail", n=60, tf="D")),
    "backtest_mean_r": 0.122,
}
CRYPTO_D = [
    "BTC",
    "ETH",
    "BNB",
    "SOL",
    "XRP",
    "ADA",
    "DOGE",
    "TRX",
    "LINK",
    "AVAX",
    "DOT",
    "LTC",
    "BCH",
    "XLM",
    "ATOM",
    "ETC",
    "FIL",
    "NEAR",
    "UNI",
    "AAVE",
    "ICP",
    "HBAR",
]
CRYPTO_D += [
    "ALGO",
    "VET",
    "EGLD",
    "THETA",
    "XTZ",
    "NEO",
    "IOTA",
    "ZEC",
    "DASH",
    "KAVA",
    "RUNE",
    "LDO",
    "IMX",
    "GRT",
    "SAND",
    "MANA",
    "AXS",
    "CRV",
    "COMP",
    "SNX",
]  # round 19 set
STRATEGIES["crypto_trend_d"] = {
    "name": "Kripto dnevni trend (BTC, ETH)",
    "market": "crypto",
    "cfg": StrategyConfig("cvd_trend", dict(be=False, cvd=False, exit="trail", n=60, tf="D")),
    "backtest_mean_r": 0.703,
}
UA = {"User-Agent": "SmartTrade-forward-test/0.1"}


# ------------------------------------------------------------------ data
def binance_m5(sym: str, start: pd.Timestamp, client: httpx.Client) -> pd.DataFrame:
    rows, t = [], int(start.timestamp() * 1000)
    while True:
        r = client.get(
            "https://data-api.binance.vision/api/v3/klines",
            params={"symbol": sym, "interval": "5m", "limit": 1000, "startTime": t},
        )
        r.raise_for_status()
        part = r.json()
        if not part:
            break
        rows += part
        t = part[-1][0] + 300000
        if len(part) < 1000:
            break
        time.sleep(0.1)
    now_ms = int(datetime.now(UTC).timestamp() * 1000)
    rows = [k for k in rows if k[6] < now_ms]  # closed candles only
    df = pd.DataFrame(
        {
            "open": [float(k[1]) for k in rows],
            "high": [float(k[2]) for k in rows],
            "low": [float(k[3]) for k in rows],
            "close": [float(k[4]) for k in rows],
            "volume": [float(k[5]) for k in rows],
            "buy_volume": [float(k[9]) for k in rows],
        },
        index=pd.to_datetime([k[0] for k in rows], unit="ms", utc=True),
    )
    for c in ("open", "high", "low", "close"):
        df[c] = np.log(df[c])  # same convention as lab.crypto (proportional costs)
    return df[df["volume"] > 0]


def binance_d(sym: str, start: pd.Timestamp, client: httpx.Client) -> pd.DataFrame:
    r = client.get(
        "https://data-api.binance.vision/api/v3/klines",
        params={"symbol": sym, "interval": "1d", "limit": 1000, "startTime": int(start.timestamp() * 1000)},
    )
    r.raise_for_status()
    now_ms = int(datetime.now(UTC).timestamp() * 1000)
    rows = [k for k in r.json() if k[6] < now_ms]
    return pd.DataFrame(
        {c: np.log([float(k[i]) for k in rows]) for c, i in (("open", 1), ("high", 2), ("low", 3), ("close", 4))},
        index=pd.to_datetime([k[0] for k in rows], unit="ms", utc=True),
    )


def oanda_m5(sym: str, start: pd.Timestamp, key: str, client: httpx.Client) -> pd.DataFrame:
    inst = f"{sym[:3]}_{sym[3:]}"
    rows, t = [], start
    base = (
        "https://api-fxpractice.oanda.com"
        if os.environ.get("OANDA_ACCOUNT_ENV", "practice") == "practice"
        else "https://api-fxtrade.oanda.com"
    )
    while True:
        r = client.get(
            f"{base}/v3/instruments/{inst}/candles",
            headers={"Authorization": f"Bearer {key}"},
            params={"granularity": "M5", "price": "B", "from": t.isoformat(), "count": 5000},
        )
        r.raise_for_status()
        cs = [c for c in r.json().get("candles", []) if c.get("complete")]
        if not cs:
            break
        rows += cs
        last = pd.Timestamp(cs[-1]["time"].replace("Z", "")[:19], tz="UTC")
        if len(cs) < 4999 or last <= t:
            break
        t = last + pd.Timedelta(minutes=5)
        time.sleep(0.1)
    idx = pd.to_datetime([c["time"].replace("Z", "")[:19] for c in rows], utc=True)
    df = pd.DataFrame({k: [float(c["bid"][k[0]]) for c in rows] for k in ("open", "high", "low", "close")}, index=idx)
    return df[~df.index.duplicated()]


def contexts(frames: dict[str, pd.DataFrame], market: str) -> dict[str, Context]:
    if market == "crypto_d":
        out = {}
        for sym, d in frames.items():
            d = d.assign(close_time=d.index + pd.Timedelta(days=1))
            out[sym] = Context({"D": Bars.from_frame(d, sym, "D")}, CRYPTO_COST)
        return out
    ctxs = {}
    for sym, m5 in frames.items():
        bars = {}
        now = m5.index[-1] + pd.Timedelta(minutes=5)  # close of the newest closed M5 bar
        for tf in TFS:
            df = m5.assign(close_time=m5.index + pd.Timedelta(minutes=5)) if tf == "M5" else resample(m5, tf)
            df = df[df["close_time"] <= now]  # only fully closed bars (today's D / this week's W are dropped)
            bars[tf] = Bars.from_frame(df, sym, tf)
        ctxs[sym] = Context(bars, CRYPTO_COST if market == "crypto" else cost_for(sym))
    syms = list(ctxs)
    if len(syms) == 2:
        ctxs[syms[0]].peer, ctxs[syms[1]].peer = ctxs[syms[1]], ctxs[syms[0]]
    return ctxs


# ------------------------------------------------------------------ run
def price(v: float, market: str) -> float:
    return float(np.exp(v)) if market.startswith("crypto") else float(v)


def journal_for(key: str, spec: dict, ctxs: dict[str, Context]) -> list[dict]:
    cfg, market = spec["cfg"], spec["market"]
    out = []
    for sym, ctx in ctxs.items():
        b = ctx.bars[cfg.entry_tf]
        _, outcomes = simulate(b, generate_signals(ctx, cfg), ctx.cost)
        for o in outcomes:
            s = o.signal
            if s is None or pd.Timestamp(int(b.t[s.i]), unit="s", tz="UTC") < FORWARD_START:
                continue
            row = {
                "strategy": key,
                "symbol": sym,
                "direction": "long" if s.direction > 0 else "short",
                "signal_time": pd.Timestamp(int(b.ct[s.i]), unit="s", tz="UTC").isoformat(),
                "status": o.status,
                "entry": price(s.entry, market),
                "stop": price(s.stop, market),
                "target": price(s.target, market) if s.target is not None else None,
            }
            if o.trade is not None:
                row.update(
                    r=round(o.trade.r, 4),
                    exit_reason=o.trade.exit_reason,
                    exit_time=pd.Timestamp(int(b.ct[o.trade.exit_i]), unit="s", tz="UTC").isoformat(),
                )
            out.append(row)
    return out


def run(out_dir: Path) -> dict:
    out_dir.mkdir(parents=True, exist_ok=True)
    start = FORWARD_START - pd.Timedelta(days=WARMUP_DAYS)
    client = httpx.Client(timeout=60, headers=UA)
    status: dict[str, str] = {}
    data: dict[str, dict[str, pd.DataFrame]] = {}
    try:
        data["crypto"] = {s: binance_m5(s, start, client) for s in ("BTCUSDT", "ETHUSDT")}
        status["crypto"] = "ok"
    except httpx.HTTPError as exc:
        status["crypto"] = f"nedostupno: {exc}"[:150]
    try:
        data["crypto_d"] = {f"{c}USDT": binance_d(f"{c}USDT", start, client) for c in CRYPTO_D}
        status["crypto_d"] = "ok"
    except httpx.HTTPError as exc:
        status["crypto_d"] = f"nedostupno: {exc}"[:150]
    key = os.environ.get("OANDA_API_KEY", "")
    if key:
        try:
            data["fx"] = {s: oanda_m5(s, start, key, client) for s in ("EURUSD", "GBPUSD")}
            status["fx"] = "ok"
        except httpx.HTTPError as exc:
            status["fx"] = f"nedostupno: {exc}"[:150]
    else:
        status["fx"] = "čeka OANDA_API_KEY (besplatni practice račun) — FX strategije se ne prate"
    journal: list[dict] = []
    summary = {}
    for key_, spec in STRATEGIES.items():
        if spec["market"] not in data:
            summary[key_] = {"name": spec["name"], "status": status[spec["market"]]}
            continue
        rows = journal_for(key_, spec, contexts(data[spec["market"]], spec["market"]))
        journal += rows
        closed = np.array([r["r"] for r in rows if "r" in r])
        st = summarize(closed) if len(closed) else {"n": 0}
        summary[key_] = {
            "name": spec["name"],
            "status": "ok",
            "closed": st,
            "open": sum(r["status"] == "open" for r in rows),
            "pending": sum(r["status"] == "pending" for r in rows),
            "sum_r": float(closed.sum()) if len(closed) else 0.0,
            "backtest_mean_r": spec["backtest_mean_r"],
        }
    last = {s: str(df.index[-1]) for m in data.values() for s, df in m.items() if len(df)}
    meta = {
        "forward_start": FORWARD_START.isoformat(),
        "updated_at": datetime.now(UTC).isoformat(),
        "data": status,
        "last_bar": last,
    }
    (out_dir / "journal.json").write_text(json.dumps({"meta": meta, "summary": summary, "trades": journal}, indent=1))
    (out_dir / "REPORT.md").write_text(report(meta, summary, journal))
    return {"meta": meta, "summary": summary}


def report(meta: dict, summary: dict, journal: list[dict]) -> str:
    L = [
        "# Forward test",
        "",
        f"Početak: **{meta['forward_start'][:10]}** · zadnje ažuriranje: {meta['updated_at'][:16]} UTC",
        "",
        "Pravila su zaključana prije početka; isti kod kao backtest; ništa se ne trguje.",
        "",
        "| Strategija | Zatvoreno | Win | Ø R | Σ R | Otvoreno | Backtest Ø R |",
        "|---|---|---|---|---|---|---|",
    ]
    for s in summary.values():
        if s.get("status") != "ok":
            L.append(f"| {s['name']} | — | — | — | — | — | {s.get('status', '')} |")
            continue
        c = s["closed"]
        win = f"{c['win'] * 100:.0f} %" if c.get("n") else "—"
        mr = f"{c['mean_r']:+.2f}" if c.get("n") else "—"
        L.append(
            f"| {s['name']} | {c.get('n', 0)} | {win} | {mr} | {s['sum_r']:+.2f} | {s['open']} | {s['backtest_mean_r']:+.2f} |"
        )
    L += [
        "",
        "Podaci: " + "; ".join(f"{k}: {v}" for k, v in meta["data"].items()),
        "",
        "Statistički smisleno tek nakon ~100 zatvorenih tradeova po strategiji.",
        "",
        "Informativno, nije financijski savjet.",
        "",
    ]
    L += [
        "## Zadnji tradeovi",
        "",
        "| Strategija | Simbol | Smjer | Signal | Status | R |",
        "|---|---|---|---|---|---|",
    ]
    for r in sorted(journal, key=lambda r: r["signal_time"], reverse=True)[:30]:
        L.append(
            f"| {r['strategy']} | {r['symbol']} | {r['direction']} | {r['signal_time'][:16]} | {r['status']} | "
            f"{r.get('r', '')} |"
        )
    return "\n".join(L) + "\n"


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=str(Path(__file__).resolve().parents[2] / "forward"))
    a = ap.parse_args()
    res = run(Path(a.out))
    print(json.dumps(res["meta"], indent=1))
    for k, v in res["summary"].items():
        print(k, v.get("status"), v.get("closed", {}).get("n"), v.get("open"), v.get("pending"))
