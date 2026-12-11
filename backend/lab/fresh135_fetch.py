"""Krug 135: skidanje svježih 1m svijeća (Binance EURUSDT, PAXGUSDT) za 2021 i 2026 (polako, ~4 zahtjeva/s)."""

import sys
import time
from pathlib import Path

import pandas as pd
import requests

OUT = Path(__file__).parent / "output" / "fresh135"
PERIODS = (("2021-01-01", "2022-01-01"), ("2026-01-01", "2026-12-01"))


def fetch(sym: str, start: str, end: str) -> pd.DataFrame:
    t = int(pd.Timestamp(start, tz="UTC").timestamp() * 1000)
    stop = int(pd.Timestamp(end, tz="UTC").timestamp() * 1000)
    rows = []
    while t < stop:
        for attempt in range(5):
            try:
                r = requests.get(
                    "https://data-api.binance.vision/api/v3/klines",
                    params={"symbol": sym, "interval": "1m", "startTime": t, "endTime": stop - 1, "limit": 1000},
                    timeout=60,
                )
                r.raise_for_status()
                k = r.json()
                break
            except requests.RequestException:
                time.sleep(5 * (attempt + 1))
        else:
            raise RuntimeError("fetch failed")
        if not k:
            break
        rows += [[x[0], float(x[1]), float(x[2]), float(x[3]), float(x[4]), float(x[5])] for x in k]
        t = k[-1][0] + 60_000
        time.sleep(0.25)
    df = pd.DataFrame(rows, columns=["t", "open", "high", "low", "close", "volume"])
    df.index = pd.to_datetime(df.pop("t"), unit="ms", utc=True)
    df.index.name = "ts"
    return df[~df.index.duplicated()]


if __name__ == "__main__":
    for sym in sys.argv[1:]:
        for a, b in PERIODS:
            f = OUT / f"{sym}_{a[:4]}.pkl"
            if f.exists():
                continue
            df = fetch(sym, a, b)
            df.to_pickle(f)
            print(sym, a, len(df), flush=True)
