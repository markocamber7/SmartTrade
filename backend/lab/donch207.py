"""Krug 207: Donchian A-H4 / A-D1 (round 35 spec, code unchanged) on OANDA H1 2005-2021 (HF bunqi, research only).

PYTHONPATH=. python -m lab.donch207   (needs lab/output/hunt205/<SYM>_H1.pkl from `lab.hunt205 prep`)
"""

from __future__ import annotations

import copy
import json
from pathlib import Path

import numpy as np
import pandas as pd

from engine.data import resample
from engine.stats import p_value_positive_mean
from lab.spec5 import common as C
from lab.spec5 import donchian

O = Path(__file__).parent / "output"
MAP = {"EURUSD": "EURUSD", "GBPUSD": "GBPUSD", "XAUUSD": "XAUUSD", "US500": "SPX500USD", "US100": "NAS100USD"}
CLS = {"forex": ["EURUSD", "GBPUSD"], "zlato": ["XAUUSD"], "indeksi": ["US500", "US100"]}
A, MID, B = (int(pd.Timestamp(x, tz="UTC").timestamp()) for x in ("2005-01-01", "2013-01-01", "2022-01-01"))


def stats(tr: list[dict], key: str = "net_r") -> dict:
    r = np.array([t[key] for t in tr])
    if len(r) == 0:
        return {"n": 0}
    h1 = r[[t["signal_time"] < MID for t in tr]]
    h2 = r[[t["signal_time"] >= MID for t in tr]]
    pos, neg = r[r > 0].sum(), -r[r < 0].sum()
    return {
        "n": len(r), "mean_r": round(float(r.mean()), 4), "p": round(float(p_value_positive_mean(r)), 5),
        "win": round(float((r > 0).mean()), 3), "pf": round(float(pos / neg), 2) if neg > 0 else None,
        "h1": round(float(h1.mean()), 4) if len(h1) else None, "h2": round(float(h2.mean()), 4) if len(h2) else None,
    }


def main() -> None:
    cfg = C.load_config()
    p = cfg["donchian"]
    cfg2 = copy.deepcopy(cfg)
    cfg2["common"]["cost_multiplier"] = 2.0
    res: dict = {}
    for tf in ("H4", "D"):
        tr1, tr2 = [], []
        for inst, sym in MAP.items():
            h1 = pd.read_pickle(O / "hunt205" / f"{sym}_H1.pkl")
            h1 = h1[h1.index < pd.Timestamp("2022-03-01", tz="UTC")]
            frame = donchian.calculate_indicators(resample(h1, tf).dropna(subset=["open", "close"]), p, cfg, inst)
            for c, out in ((cfg, tr1), (cfg2, tr2)):
                t = C.run_engine(frame, donchian, inst, p, c)["trades"]
                out += [x for x in t if A <= x["signal_time"] < B and x["exit_reason"] != "kraj podataka"]
        row = {"svi": stats(tr1), "svi_trosak_x2": stats(tr2)}
        for k, insts in CLS.items():
            row[k] = stats([t for t in tr1 if t["instrument"] in insts])
            row[k + "_x2"] = stats([t for t in tr2 if t["instrument"] in insts])
        row["po_instrumentu"] = {i: stats([t for t in tr1 if t["instrument"] == i]) for i in MAP}
        row["bruto"] = stats(tr1, "gross_r")

        def ok(s: dict, s2: dict, pmax: float) -> bool:
            return bool(s["n"] >= 30 and s["mean_r"] > 0 and s["p"] < pmax and s2["mean_r"] > 0
                        and (s["h1"] or 0) > 0 and (s["h2"] or 0) > 0)

        row["prolaz_svi"] = ok(row["svi"], row["svi_trosak_x2"], 0.025)
        for k in CLS:
            row[f"prolaz_{k}"] = ok(row[k], row[k + "_x2"], 0.05 / 6)
        res[f"A-{tf}"] = row
        print(tf, json.dumps({k: v for k, v in row.items() if k != "po_instrumentu"}), flush=True)
        print(tf, json.dumps(row["po_instrumentu"]), flush=True)
    (O / "donch207.json").write_text(json.dumps(res, indent=1))


if __name__ == "__main__":
    main()
