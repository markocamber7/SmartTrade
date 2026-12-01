"""Gold (Binance PAXGUSDT, gold-backed token, M5 with volume) — same split and costs as lab.crypto, no SMT peer."""

from __future__ import annotations

import pickle
from collections import defaultdict

import pandas as pd

from engine.costs import CRYPTO_COST
from engine.data import Bars, resample
from engine.simulator import simulate
from engine.strategies.context import Context
from engine.strategies.registry import generate_signals
from lab import crypto as C
from lab.experiments import ROUND15_GOLD


def build() -> dict[str, Context]:
    m5 = C.load_m5("PAXGUSDT", C.TEST_START)
    bars = {}
    for tf in C.TFS:
        df = resample(m5, tf) if tf != "M5" else m5.assign(close_time=m5.index + pd.Timedelta(minutes=5))
        bars[tf] = Bars.from_frame(df, "PAXGUSDT", tf)
    return {"PAXGUSDT": Context(bars, CRYPTO_COST)}


def main() -> None:
    ctxs = build()
    res = {}
    for cfg in ROUND15_GOLD:
        per: dict = defaultdict(list)
        ctx = ctxs["PAXGUSDT"]
        b = ctx.bars[cfg.entry_tf]
        for t in simulate(b, generate_signals(ctx, cfg), ctx.cost)[0]:
            per[C.period(int(b.t[t.signal.i]))].append(t.r)
        res[cfg.id] = {"PAXGUSDT": dict(per)}
    (C.CACHE / "gold_round16_r.pkl").write_bytes(pickle.dumps(res))
    print("gold round 16:", len(res), "configs")


if __name__ == "__main__":
    main()
