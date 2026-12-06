"""Round 40: news bot. Three slow rules on daily bars after US releases and on news tone (GDELT).

Pre-registered in docs/EXPERIMENTS.md (Krug 40). Signals only, never orders.

    PYTHONPATH=. python -m lab.news_bot tone     # download GDELT daily tone (slow, polite: one request / 20 s)
    PYTHONPATH=. python -m lab.news_bot run      # evaluate the 6 rules, write lab/output/news_bot/report.json
"""

from __future__ import annotations

import json
import sys
import time
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from engine.stats import p_value_positive_mean

OUT = Path(__file__).resolve().parent / "output" / "news_bot"
CRYPTO_COST = 0.0018
HOLDS = (1, 5)
Z_TONE = 1.5
ALPHA = 0.05 / 6
TONE_QUERIES = {"bitcoin": ["BTCUSDT"], "ethereum": ["ETHUSDT"], '"gold price"': ["PAXGUSDT", "XAUUSD"]}
BINANCE = ["BTCUSDT", "ETHUSDT", "PAXGUSDT"]
HISTDATA = ["EURUSD", "GBPUSD", "XAUUSD"]
USD_EVENTS = {"cpi", "core_cpi", "ppi", "nfp", "retail", "pce", "jolts"}
ALL_EVENTS = USD_EVENTS | {"gdp", "fomc_sep"}
LAG_MONTHS = {"jolts": 2}
UA = {"User-Agent": "SmartTrade-research/1.0"}


# ------------------------------------------------------------------ data
def daily(sym: str, cache: Path = OUT) -> pd.DataFrame:
    f = cache / f"{sym}_D.pkl"
    if f.exists():
        return pd.read_pickle(f)
    if sym in BINANCE:
        from lab.hunt import fetch

        df = fetch(sym, "D", pd.Timestamp("2017-01-01", tz="UTC"))
    else:
        from engine.data import available_years, load_m1, resample

        df = resample(load_m1(sym, available_years(sym)), "D")
    df = df[["open", "high", "low", "close"]].dropna()
    df.index = pd.DatetimeIndex(df.index).tz_convert("UTC") if df.index.tz else df.index.tz_localize("UTC")
    df.index = df.index.normalize()
    df = df[~df.index.duplicated(keep="last")]
    cache.mkdir(parents=True, exist_ok=True)
    df.to_pickle(f)
    return df


def cost(sym: str, price: float) -> float:
    """Round trip as a fraction of price."""
    if sym in BINANCE:
        return CRYPTO_COST
    from lab.spec5.common import cost_price

    return cost_price(sym, price) / price


def gdelt_tone(query: str, start: str, end: str) -> list[tuple[str, float]]:
    url = "https://api.gdeltproject.org/api/v2/doc/doc?" + urllib.parse.urlencode(
        {"query": query, "mode": "timelinetone", "format": "json", "startdatetime": start, "enddatetime": end}
    )
    with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=120) as r:
        body = r.read().decode()
    if not body.startswith("{"):
        raise RuntimeError(body[:80])
    data = json.loads(body)["timeline"][0]["data"]
    return [(d["date"][:8], float(d["value"])) for d in data]


def download_tone(years: range = range(2017, 2027), pause: float = 20.0) -> None:
    """Resumable; respects GDELT's limit (one request per 5 s, here one per 20 s, longer after a refusal)."""
    f = OUT / "tone.json"
    have: dict[str, dict[str, float]] = json.loads(f.read_text()) if f.exists() else {}
    OUT.mkdir(parents=True, exist_ok=True)
    for q in TONE_QUERIES:
        for y in years:
            key = f"{q}|{y}"
            if key in have.get("_done", {}):
                continue
            end = f"{y}1231235959" if y < 2026 else "20261130235959"
            for attempt in range(6):
                time.sleep(pause * (1 + 2 * attempt))
                try:
                    rows = gdelt_tone(q, f"{y}0101000000", end)
                    break
                except Exception as exc:  # noqa: BLE001 - rate limit or network: wait longer
                    print("retry", key, repr(exc)[:80], flush=True)
            else:
                print("skip", key, flush=True)
                continue
            have.setdefault(q, {}).update({d: v for d, v in rows})
            have.setdefault("_done", {})[key] = len(rows)
            f.write_text(json.dumps(have))
            print(key, len(rows), flush=True)


def load_tone() -> dict[str, pd.Series]:
    f = OUT / "tone.json"
    if not f.exists():
        return {}
    raw = json.loads(f.read_text())
    out = {}
    for q in TONE_QUERIES:
        if q in raw:
            s = pd.Series(raw[q], dtype=float)
            s.index = pd.to_datetime(s.index, format="%Y%m%d", utc=True)
            out[q] = s.sort_index()
    return out


def calendar() -> dict[str, Any]:
    from lab.fundamental import load_dates

    return load_dates()


# ------------------------------------------------------------------ signals
def transform(vals: pd.Series, how: str) -> pd.Series:
    return vals.pct_change() * 100 if how == "pct_mom" else vals.diff()


def surprise_days(cal: dict[str, Any]) -> dict[pd.Timestamp, float]:
    """Release day (UTC date) -> summed normalised PROXY surprise (> 0 = stronger USD). Causal: past values only."""
    out: dict[pd.Timestamp, float] = {}
    for k, ev in cal["events"].items():
        if k not in USD_EVENTS or not ev.get("series") or ev["series"] not in cal["series"]:
            continue
        s = pd.Series({pd.Timestamp(d): v for d, v in cal["series"][ev["series"]]}).sort_index()
        x = transform(s, ev["transform"]).dropna()
        for t in ev["times"]:
            ts = pd.Timestamp(t)
            ref = (ts.tz_convert(None).to_period("M") - LAG_MONTHS.get(k, 1)).to_timestamp()
            if ref not in x.index:
                continue
            i = x.index.get_loc(ref)
            if i < 12:
                continue
            past = x.iloc[i - 12 : i]
            sd = float(past.std())
            if sd <= 0:
                continue
            z = (float(x.iloc[i]) - float(past.iloc[-3:].mean())) / sd
            if k == "core_cpi":
                z *= 0.5  # same release as CPI: counted once in total
            day = ts.normalize()
            out[day] = out.get(day, 0.0) + z * (0.5 if k == "cpi" else 1.0)
    return out


def event_days(cal: dict[str, Any]) -> list[pd.Timestamp]:
    days = {pd.Timestamp(t).normalize() for k, ev in cal["events"].items() if k in ALL_EVENTS for t in ev["times"]}
    return sorted(days)


def tone_signals(tone: pd.Series) -> dict[pd.Timestamp, int]:
    m = tone.shift(1).rolling(30).mean()
    s = tone.shift(1).rolling(30).std()
    z = (tone - m) / s
    return {d: (1 if v > Z_TONE else -1) for d, v in z.items() if np.isfinite(v) and abs(v) > Z_TONE}


def trades(df: pd.DataFrame, sym: str, sig: dict[pd.Timestamp, int], hold: int) -> list[dict[str, Any]]:
    """Enter at the close of the signal day, exit at the close `hold` days later. One position at a time."""
    idx = df.index
    c = df["close"].to_numpy()
    out, free = [], 0
    for day in sorted(sig):
        if day not in idx:
            continue
        i = idx.get_loc(day)
        j = i + hold
        if i < free or j >= len(idx):
            continue
        d = sig[day]
        ret = d * (c[j] / c[i] - 1) - cost(sym, c[i])
        out.append({"symbol": sym, "day": day.isoformat()[:10], "dir": d, "net": float(ret)})
        free = j
    return out


def rule_signals(rule: str, df: pd.DataFrame, sym: str, cal: dict[str, Any], tone: dict[str, pd.Series]) -> dict:
    if rule == "A":
        return {d: (-1 if z > 0 else 1) for d, z in surprise_days(cal).items() if z != 0}
    if rule == "B":
        c = df["close"]
        out = {}
        for d in event_days(cal):
            if d in c.index:
                i = c.index.get_loc(d)
                if i > 0 and c.iloc[i] != c.iloc[i - 1]:
                    out[d] = 1 if c.iloc[i] > c.iloc[i - 1] else -1
        return out
    q = next((q for q, syms in TONE_QUERIES.items() if sym in syms), None)
    if q is None or q not in tone:
        return {}
    return tone_signals(tone[q])


def summary(rows: list[dict[str, Any]]) -> dict[str, Any]:
    x = np.array([r["net"] for r in sorted(rows, key=lambda r: r["day"])], float)
    if not len(x):
        return {"n": 0}
    h = len(x) // 2
    gain, loss = x[x > 0].sum(), -x[x < 0].sum()
    return {
        "n": len(x),
        "mean_pct": float(x.mean() * 100),
        "half1_pct": float(x[:h].mean() * 100) if h else None,
        "half2_pct": float(x[h:].mean() * 100) if len(x) - h else None,
        "p": p_value_positive_mean(x),
        "win": float((x > 0).mean()),
        "pf": float(gain / loss) if loss > 0 else None,
    }


def passes(s: dict[str, Any]) -> bool:
    return bool(
        s.get("n", 0) >= 30
        and s["mean_pct"] > 0
        and (s["half1_pct"] or 0) > 0
        and (s["half2_pct"] or 0) > 0
        and s["p"] < ALPHA
    )


RULES = {
    "A": "Iznenađenje u objavi (PROXY) → protiv USD-a ako je slabo, s USD-om ako je jako",
    "B": "Smjer reakcije na dan objave → nastavak",
    "C": "Ton vijesti (GDELT) |z| > 1,5 → u smjeru tona",
}


def run() -> dict[str, Any]:
    cal = calendar()
    tone = load_tone()
    data = {s: daily(s) for s in BINANCE + HISTDATA}
    rep: dict[str, Any] = {"rules": {}, "alpha": ALPHA, "tone_queries": list(tone)}
    for rule, text in RULES.items():
        for hold in HOLDS:
            rows: list[dict[str, Any]] = []
            per: dict[str, Any] = {}
            for sym, df in data.items():
                tr = trades(df, sym, rule_signals(rule, df, sym, cal, tone), hold)
                rows += tr
                per[sym] = summary(tr)
            s = summary(rows)
            suspicious = (s.get("pf") or 0) > 2 or (s.get("win") or 0) > 0.7
            rep["rules"][f"{rule}{hold}"] = {
                "text": f"{text}, drži {hold} d",
                "pooled": s,
                "markets": per,
                "passes": passes(s) and not suspicious,
                "suspicious": suspicious,
            }
            print(rule, hold, json.dumps(s), flush=True)
    rep["any_pass"] = any(r["passes"] for r in rep["rules"].values())
    (OUT / "report.json").write_text(json.dumps(rep, indent=1))
    return rep


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else "run"
    download_tone() if cmd == "tone" else run()
