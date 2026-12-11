"""Krug 206: 1-min svijeće s brojem trgovina (count) i taker-buy volumenom, PAXGUSDT i EURUSDT, 2020-09 → 2026-11.

Polako (~4 zahtjeva/s), po mjesecima, nastavlja gdje je stalo. PYTHONPATH=. python -m lab.of206_fetch PAXGUSDT EURUSDT
"""

import sys
import time
from pathlib import Path

import pandas as pd
import requests

OUT = Path(__file__).parent / "output" / "of206"


def fetch(sym: str, start: pd.Timestamp, end: pd.Timestamp) -> pd.DataFrame:
    t, stop = int(start.timestamp() * 1000), int(end.timestamp() * 1000)
    rows = []
    while t < stop:
        for attempt in range(6):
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
        rows += [[x[0], *map(float, (x[1], x[2], x[3], x[4], x[5], x[9], x[8]))] for x in k]
        t = k[-1][0] + 60_000
        time.sleep(0.25)
    df = pd.DataFrame(rows, columns=["t", "open", "high", "low", "close", "volume", "taker_buy", "count"])
    df.index = pd.to_datetime(df.pop("t"), unit="ms", utc=True)
    df.index.name = "ts"
    return df[~df.index.duplicated()]


def one(sym: str, month: str) -> None:
    m = pd.Period(month, freq="M")
    f = OUT / f"{sym}_{m}.pkl"
    if f.exists():
        return
    df = fetch(sym, m.start_time.tz_localize("UTC"), (m + 1).start_time.tz_localize("UTC"))
    df.to_pickle(f)
    print(sym, m, len(df), flush=True)


if __name__ == "__main__":
    OUT.mkdir(parents=True, exist_ok=True)
    if len(sys.argv) == 4 and sys.argv[1] == "one":
        one(sys.argv[2], sys.argv[3])
        sys.exit(0)
    for sym in sys.argv[1:]:
        for m in pd.period_range("2020-09", "2026-11", freq="M"):
            f = OUT / f"{sym}_{m}.pkl"
            if f.exists():
                continue
            a = m.start_time.tz_localize("UTC")
            b = (m + 1).start_time.tz_localize("UTC")
            df = fetch(sym, a, b)
            df.to_pickle(f)
            print(sym, m, len(df), flush=True)
    print("FETCH_DONE", flush=True)
