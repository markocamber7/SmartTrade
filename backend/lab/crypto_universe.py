"""Round 14: the locked crypto daily trend rule (round 7) on 20 coins never used before (pure out-of-sample)."""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd

from engine.costs import CRYPTO_COST
from engine.data import Bars
from engine.simulator import simulate
from engine.stats import p_value_positive_mean, summarize
from engine.strategies.context import Context
from engine.strategies.registry import StrategyConfig, generate_signals

RAW = Path(__file__).resolve().parents[2] / "data" / "raw" / "crypto_d"
CFG = StrategyConfig("cvd_trend", dict(be=False, cvd=False, exit="trail", n=60, tf="D"))


def run(raw: Path = RAW, out_name: str = "round14_crypto_universe.json") -> dict:
    per_coin: dict = {}
    allr: list[float] = []
    years: dict[int, list[float]] = {}
    first: pd.Timestamp | None = None
    last: pd.Timestamp | None = None
    for f in sorted(raw.glob("*_D.csv")):
        sym = f.name.split("_")[0]
        df = pd.read_csv(f)
        df.index = pd.to_datetime(df["open_time"], unit="ms", utc=True)
        d = pd.DataFrame({c: np.log(df[c].astype(float)) for c in ("open", "high", "low", "close")}, index=df.index)
        d["close_time"] = d.index + pd.Timedelta(days=1)
        b = Bars.from_frame(d, sym, "D")
        trades, _ = simulate(b, generate_signals(Context({"D": b}, CRYPTO_COST), CFG), CRYPTO_COST)
        r = [t.r for t in trades]
        per_coin[sym] = summarize(np.array(r), with_ci=False)
        allr += r
        for t in trades:
            y = pd.Timestamp(int(b.t[t.signal.i]), unit="s").year
            years.setdefault(y, []).append(t.r)
        first = min(first or df.index[0], df.index[0])
        last = max(last or df.index[-1], df.index[-1])
    a = np.array(allr)
    assert first is not None and last is not None
    weeks = (last - first).days / 7
    out = {
        "pooled": summarize(a),
        "p": p_value_positive_mean(a),
        "trades_per_week": len(a) / weeks,
        "avg_win": float(a[a > 0].mean()),
        "avg_loss": float(a[a <= 0].mean()),
        "coins_positive": sum(1 for v in per_coin.values() if (v["mean_r"] or 0) > 0),
        "coins": len(per_coin),
        "per_coin": per_coin,
        "per_year": {int(y): summarize(np.array(v), with_ci=False) for y, v in sorted(years.items())},
        "passes": bool(len(a) >= 200 and a.mean() > 0 and p_value_positive_mean(a) < 0.05),
    }
    (Path(__file__).resolve().parent / "output" / out_name).write_text(json.dumps(out, indent=1))
    return out


if __name__ == "__main__":
    import sys

    o = run(Path(sys.argv[1]), sys.argv[2]) if len(sys.argv) > 2 else run()
    ps = o["pooled"]
    print(
        f"n={ps['n']} win={ps['win'] * 100:.1f}% Ø={ps['mean_r']:+.3f}R CI={ps['ci']} p={o['p']:.4f} "
        f"tradeova/tjedan={o['trades_per_week']:.2f} avgW={o['avg_win']:+.2f} avgL={o['avg_loss']:+.2f} "
        f"pozitivnih coinova {o['coins_positive']}/{o['coins']} PROLAZ={o['passes']}"
    )
    for y, v in o["per_year"].items():
        print(f"  {y}: n={v['n']} win={v['win'] * 100:.0f}% Ø={v['mean_r']:+.2f}R")
