import numpy as np

from engine.data import Bars


def make_bars(ohlc, day=None, start=1_700_000_000, step=300, zg_hour=10.0, symbol="TEST"):
    a = np.asarray(ohlc, dtype=float)
    n = len(a)
    t = start + np.arange(n) * step
    return Bars(
        symbol=symbol,
        tf="M5",
        t=t.astype(np.int64),
        ct=(t + step).astype(np.int64),
        o=a[:, 0],
        h=a[:, 1],
        l=a[:, 2],
        c=a[:, 3],
        day=np.zeros(n, dtype=np.int64) if day is None else np.asarray(day, dtype=np.int64),
        zg_hour=np.full(n, zg_hour),
        ny_hour=np.full(n, zg_hour - 6),
    )


def mirror(bars: Bars, pivot: float = 200.0) -> Bars:
    return Bars(
        bars.symbol,
        bars.tf,
        bars.t,
        bars.ct,
        pivot - bars.o,
        pivot - bars.l,
        pivot - bars.h,
        pivot - bars.c,
        bars.day,
        bars.zg_hour,
        bars.ny_hour,
    )
