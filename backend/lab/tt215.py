"""Krug 215: Turnaround Tuesday on 6 indices (OANDA daily, NY rollover), 2005-2026.

PYTHONPATH=. python -m lab.tt215
"""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd

from lab.ibs208 import COST, IDX, MID, SWAP, A, B, daily, p1

O = Path(__file__).parent / "output"


def main() -> None:
    rng = np.random.default_rng(215)
    rows, ctrl_pool, ov = [], [], 0
    for s in IDX:
        d = daily(s)
        wd = d["close_time"].dt.tz_convert("America/New_York").dt.weekday.to_numpy()
        c, h, lo = d["close"].to_numpy(), d["high"].to_numpy(), d["low"].to_numpy()
        ok = (d.index >= A) & (d.index < B)
        one = np.full(len(c), np.nan)
        nights = np.array([(d.index[i + 1] - d.index[i]).days for i in range(len(c) - 1)] + [1])
        one[:-1] = c[1:] / c[:-1] - 1 - COST - SWAP * nights[:-1]
        ctrl_pool.append(one[ok & np.isfinite(one)])
        for i in range(1, len(c) - 1):
            if ok[i] and wd[i] == 0 and wd[i - 1] == 4 and wd[i + 1] == 1 and c[i] < c[i - 1]:
                rows.append((d.index[i], s, one[i]))
                ov += (c[i] - lo[i]) / (h[i] - lo[i]) < 0.2
    df = pd.DataFrame(rows, columns=["ts", "sym", "r"]).set_index("ts")
    r = df["r"].to_numpy()
    pool = np.concatenate(ctrl_pool)
    ctrl = [float(rng.choice(pool, size=len(r)).mean()) for _ in range(1000)]
    per = {k: round(float(v * 100), 4) for k, v in df.groupby("sym")["r"].mean().items()}
    res = {
        "n": len(r), "mean_pct": round(float(r.mean() * 100), 4), "p": round(p1(r), 6),
        "win": round(float((r > 0).mean()), 3),
        "h1_pct": round(float(df[df.index < MID]["r"].mean() * 100), 4),
        "h2_pct": round(float(df[df.index >= MID]["r"].mean() * 100), 4),
        "po_indeksu_pct": per, "ctrl_p95_pct": round(float(np.percentile(ctrl, 95) * 100), 4),
        "preklapanje_ibs": round(ov / len(r), 3),
        "god_pct_po_indeksu_1x": round(float(r.sum() / 6 / ((B - A).days / 365.25) * 100), 2),
    }
    res["prolaz"] = bool(
        res["n"] >= 300 and res["mean_pct"] > 0 and res["p"] < 0.05 and res["h1_pct"] > 0 and res["h2_pct"] > 0
        and sum(v > 0 for v in per.values()) >= 4 and res["mean_pct"] > res["ctrl_p95_pct"]
    )
    print(json.dumps(res, indent=1))
    (O / "tt215.json").write_text(json.dumps(res, indent=1))


if __name__ == "__main__":
    main()
