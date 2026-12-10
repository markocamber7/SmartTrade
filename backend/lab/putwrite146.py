"""Krug 146: prodaja 30-dnevnog ATM puta na zlatu (PAXG/GVZ) i EUR/USD (EVZ), model kruga 145."""

from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

from lab.orb49 import stats
from lab.putwrite145 import cycles, sharpe
from lab.rsi81 import read
from lab.vrp127 import paxg

OUT = Path(__file__).parent / "output" / "putwrite146"


def judge(px: pd.Series, iv: pd.Series, name: str) -> dict:
    d = pd.DataFrame(cycles(px, iv, name, 0.93, 0.0010)).sort_values("t")
    r = d["net"].to_numpy()
    s = stats(r)
    h = len(r) // 2
    yrs = d.groupby(d.t.dt.year)["net"].mean()
    rob = pd.DataFrame(cycles(px, iv, name, 0.90, 0.0015))["net"].mean()
    s.update(
        halves=[float(r[:h].mean()), float(r[h:].mean())],
        years_pos=f"{int((yrs > 0).sum())}/{len(yrs)}",
        without_top3=float(np.sort(r)[:-3].mean()),
        worst=float(r.min()),
        sharpe=sharpe(r),
        sharpe_bh=sharpe(d["bh"].to_numpy()),
        bh_mean=float(d["bh"].mean()),
        robust_mean=float(rob),
    )
    s["checks"] = {
        "n>=40": s["n"] >= 40,
        "mean>0": s["mean_r"] > 0,
        "p<0.025": s["p"] < 0.025,
        "halves>0": min(s["halves"]) > 0,
        "years60": float((yrs > 0).mean()) >= 0.6,
        "no_top3>0": s["without_top3"] > 0,
        "sharpe>bh": s["sharpe"] > s["sharpe_bh"],
        "robust>0": rob > 0,
    }
    s["pass"] = all(s["checks"].values())
    return s


def main(scratch: str) -> None:
    sp = Path(scratch)
    rep = {
        "zlato": judge(paxg(), read(sp / "fred102", "GVZCLS"), "GOLD"),
        "eurusd": judge(read(sp / "fred73", "DEXUSEU"), read(sp / "fred102", "EVZCLS"), "EUR"),
    }
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "report.json").write_text(json.dumps(rep, indent=1, default=float))
    print(json.dumps(rep, indent=1, default=float))


if __name__ == "__main__":
    main(sys.argv[1])
