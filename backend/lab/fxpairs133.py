"""Krug 133: z-score povratak omjera srodnih valuta (AUD/NZD, CAD/NOK, SEK/NOK)."""

import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

from lab.orb49 import stats
from lab.rsi81 import read
from lab.tsmom73 import FX

OUT = Path(__file__).parent / "output" / "fxpairs133"
PAIRS = (("AUD", "NZD"), ("CAD", "NOK"), ("SEK", "NOK"))
COST = 0.0006


def usd(sp: Path, cur: str) -> pd.Series:
    sid, inv = FX[cur]
    s = read(sp / "fred73", sid)
    return 1 / s if inv else s


def trades(ratio: pd.Series, name: str) -> list[dict]:
    lr = np.log(ratio)
    z = ((lr - lr.rolling(60).mean()) / lr.rolling(60).std()).to_numpy()
    px = ratio.to_numpy()
    t = ratio.index
    out, i = [], 61
    while i < len(px) - 2:
        if abs(z[i]) >= 2:
            side = -1 if z[i] > 0 else 1
            e = i + 1
            j = e
            while j < min(e + 20, len(px) - 1):
                if (side == -1 and z[j] <= 0) or (side == 1 and z[j] >= 0):
                    break
                j += 1
            x = min(j + 1, len(px) - 1) if j < e + 20 else j
            out.append({"pair": name, "t": t[e], "net": (side * (px[x] / px[e] - 1) - COST) * 100})
            i = x + 1
        else:
            i += 1
    return out


def main(scratch: str) -> None:
    sp = Path(scratch)
    rows = []
    for a, b in PAIRS:
        ratio = (usd(sp, a) / usd(sp, b)).dropna()
        rows += [r for r in trades(ratio, f"{a}{b}") if r["t"] >= pd.Timestamp("2013-01-01")]
    d = pd.DataFrame(rows).sort_values("t")
    d = d[d.t <= "2026-11-30"]
    r = d["net"].to_numpy()
    s = stats(r)
    h = len(r) // 2
    yrs = d.groupby(d.t.dt.year)["net"].mean()
    s.update(
        pairs={k: round(float(v), 4) for k, v in d.groupby("pair")["net"].mean().items()},
        n_by=d.pair.value_counts().to_dict(),
        halves=[round(float(r[:h].mean()), 4), round(float(r[h:].mean()), 4)],
        years_pos=f"{int((yrs > 0).sum())}/{len(yrs)}",
    )
    s["checks"] = {
        "n>=60": s["n"] >= 60,
        "mean>0": s["mean_r"] > 0,
        "p<0.05": s["p"] < 0.05,
        "pairs>0": all(v > 0 for v in s["pairs"].values()),
        "halves>0": min(s["halves"]) > 0,
        "years60": float((yrs > 0).mean()) >= 0.6,
        "no_top5>0": (s["without_top5"] or -1) > 0,
    }
    s["checks"] = {k: bool(v) for k, v in s["checks"].items()}
    s["pass"] = all(s["checks"].values())
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "report.json").write_text(json.dumps(s, indent=1, default=str))
    print(json.dumps(s, indent=1, default=str))


if __name__ == "__main__":
    main(sys.argv[1])
