"""Download daily history for the trend module (FRED CSV without a key, Binance public klines) into data/raw/trend.

    python scripts/fetch_trend_data.py

Respects the sources: one request per series, a short pause between requests, no scraping.
"""

from __future__ import annotations

import csv
import io
import json
import sys
import time
import urllib.request
from datetime import UTC, datetime
from pathlib import Path

OUT = Path(__file__).resolve().parents[1] / "data" / "raw" / "trend"
FRED = {  # id -> (name, asset class)
    "DEXUSEU": ("EUR/USD", "fx"), "DEXUSUK": ("GBP/USD", "fx"), "DEXJPUS": ("USD/JPY", "fx"),
    "DEXSZUS": ("USD/CHF", "fx"), "DEXCAUS": ("USD/CAD", "fx"), "DEXUSAL": ("AUD/USD", "fx"),
    "DEXUSNZ": ("NZD/USD", "fx"), "DEXSDUS": ("USD/SEK", "fx"), "DEXNOUS": ("USD/NOK", "fx"),
    "NASDAQCOM": ("Nasdaq Composite", "equity"), "NIKKEI225": ("Nikkei 225", "equity"),
    "DCOILWTICO": ("WTI nafta", "energy"), "DCOILBRENTEU": ("Brent nafta", "energy"),
    "DHHNGSP": ("Prirodni plin", "energy"), "DGS10": ("US 10g prinos", "rate"), "DGS2": ("US 2g prinos", "rate"),
}
BINANCE = {"BTCUSDT": "Bitcoin", "ETHUSDT": "Ethereum"}
UA = {"User-Agent": "SmartTrade/0.1 (student project; daily data)"}


def get(url: str) -> bytes:
    req = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(req, timeout=60) as r:
        return r.read()


def fetch_fred(sid: str) -> int:
    raw = get(f"https://fred.stlouisfed.org/graph/fredgraph.csv?id={sid}").decode()
    rows = [(d, v) for d, v in csv.reader(io.StringIO(raw)) if d != "observation_date" and v not in (".", "")]
    with open(OUT / f"{sid}.csv", "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["date", "close"])
        w.writerows(rows)
    return len(rows)


def fetch_binance(sym: str) -> int:
    rows, start = [], 1500000000000
    while True:
        url = f"https://data-api.binance.vision/api/v3/klines?symbol={sym}&interval=1d&limit=1000&startTime={start}"
        part = json.loads(get(url))
        if not part:
            break
        rows += part
        start = part[-1][0] + 86400000
        if len(part) < 1000:
            break
        time.sleep(0.5)
    with open(OUT / f"{sym}.csv", "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["date", "close"])
        for k in rows:
            w.writerow([datetime.fromtimestamp(k[0] / 1000, UTC).date().isoformat(), k[4]])
    return len(rows)


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    for sid in FRED:
        try:
            print(sid, fetch_fred(sid))
        except Exception as exc:  # noqa: BLE001
            print(sid, "FAILED", exc, file=sys.stderr)
        time.sleep(1.0)
    for sym in BINANCE:
        try:
            print(sym, fetch_binance(sym))
        except Exception as exc:  # noqa: BLE001
            print(sym, "FAILED", exc, file=sys.stderr)
    for extra in ("DTB3",):  # 3-month T-bill (cash rate for bond excess returns)
        print(extra, fetch_fred(extra))


if __name__ == "__main__":
    main()
