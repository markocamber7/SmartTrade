"""Krug 130: dionice/nafta (dan t) -> valute (podne t+1 do podne t+2)."""

import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

from lab.fx129 import verdict
from lab.rsi81 import read

OUT = Path(__file__).parent / "output" / "spill130"
T0, T1 = "2013-01", "2026-11"


def rule(sig_px: pd.Series, fx: pd.Series, cost: float, seed: int) -> dict:
    sig = np.sign(sig_px.pct_change())
    df = pd.DataFrame({"sig": sig, "fx": fx}).dropna(subset=["fx"])
    # FX return from noon t+1 to noon t+2 sits on row t+2 as pct_change; signal from close t
    r = df["fx"].pct_change()
    pos = df["sig"].shift(2)
    turn = pos.diff().abs().fillna(0)
    daily = (pos * r - cost * turn).dropna()
    port = (1 + daily).resample("ME").prod().sub(1).loc[T0:T1]
    rr = r.loc[daily.index]
    rng = np.random.default_rng(seed)
    ctrl = []
    for _ in range(1000):
        p = pd.Series(rng.choice([1.0, -1.0], len(rr)), index=rr.index)
        dd = p * rr - cost * p.diff().abs().fillna(0)
        ctrl.append((1 + dd).resample("ME").prod().sub(1).loc[T0:T1].mean())
    rep = verdict(port, np.array(ctrl))
    rep["days"] = int(len(daily.loc[T0:T1]))
    return rep


def main(scratch: str) -> None:
    sp = Path(scratch)
    ndx = read(sp / "fred81", "NASDAQ100")
    wti = read(sp / "fred73", "DCOILWTICO")
    aud = read(sp / "fred73", "DEXUSAL")
    jpy = read(sp / "fred73", "DEXJPUS")
    audjpy = (aud * jpy).dropna()
    cad = 1 / read(sp / "fred73", "DEXCAUS")
    wti = wti[wti > 5]
    rep = {"L1_ndx_audjpy": rule(ndx, audjpy, 0.0003, 130), "L2_wti_cad": rule(wti, cad, 0.0002, 1302)}
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "report.json").write_text(json.dumps(rep, indent=1))
    print(json.dumps(rep, indent=1))


if __name__ == "__main__":
    main(sys.argv[1])
