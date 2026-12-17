"""Download Binance spot M5 klines with taker-buy volume (order flow) into data/raw/crypto/<SYMBOL>_M5.csv.gz.

    python scripts/fetch_crypto_m5.py [BTCUSDT ETHUSDT]

Public market data endpoint, 1000 bars per request, paced well below Binance limits.
"""

from __future__ import annotations

import gzip
import json
import sys
import time
import urllib.request
from pathlib import Path

OUT = Path(__file__).resolve().parents[1] / "data" / "raw" / "crypto"
START_MS = 1567296000000  # 2019-09-01 UTC


def fetch(sym: str) -> int:
    path = OUT / f"{sym}_M5.csv.gz"
    start, n = START_MS, 0
    with gzip.open(path, "wt") as f:
        f.write("open_time,open,high,low,close,volume,buy_volume\n")
        while True:
            url = (f"https://data-api.binance.vision/api/v3/klines?symbol={sym}&interval=5m&limit=1000"
                   f"&startTime={start}")
            for attempt in range(5):
                try:
                    req = urllib.request.Request(url, headers={"User-Agent": "SmartTrade/0.1 (student project)"})
                    with urllib.request.urlopen(req, timeout=60) as r:
                        rows = json.loads(r.read())
                    break
                except Exception:  # noqa: BLE001
                    time.sleep(2 * (attempt + 1))
            else:
                raise RuntimeError(f"failed at {start}")
            if not rows:
                break
            for k in rows:
                f.write(f"{k[0]},{k[1]},{k[2]},{k[3]},{k[4]},{k[5]},{k[9]}\n")
            n += len(rows)
            start = rows[-1][0] + 300000
            if len(rows) < 1000:
                break
            time.sleep(0.12)
    return n


if __name__ == "__main__":
    OUT.mkdir(parents=True, exist_ok=True)
    for s in sys.argv[1:] or ["BTCUSDT", "ETHUSDT"]:
        print(s, fetch(s), flush=True)
