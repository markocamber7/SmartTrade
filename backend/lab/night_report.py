"""Noćni pregled: svi prolazi lovova 138–148 + informativna kontrola u testu (premještanje signala, 300 ×).

PYTHONPATH=. python -m lab.night_report <scratchpad>
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

from lab import hunt as H
from lab import hunt139 as L
from lab.hunt138 import Hunt
from lab.hunt138 import data as data138

O = Path(__file__).parent / "output"
SOURCES = [  # (krug, klasa, json, gramatika)
    (138, "indeksi", O / "hunt138" / "indeksi.json", "138"),
    (138, "forex", O / "hunt138" / "forex.json", "138"),
    (138, "kripto", O / "hunt138" / "kripto.json", "138"),
    (139, "indeksi", O / "hunt139" / "indeksi.json", "139"),
    (139, "forex", O / "hunt139" / "forex.json", "139"),
    (139, "kripto", O / "hunt139" / "kripto.json", "139"),
    (140, "zlato", O / "hunt140" / "zlato.json", "139"),
    (140, "forex_h4", O / "hunt140" / "forex_h4.json", "139"),
    (141, "forex_em", O / "hunt141" / "forex_em.json", "139"),
    (142, "zlato_h1", O / "hunt140" / "zlato_h1.json", "139"),
    (142, "forex_h1", O / "hunt140" / "forex_h1.json", "139"),
    (150, "zlato", O / "hunt150" / "zlato.json", "139"),
    (150, "forex_h4", O / "hunt150" / "forex_h4.json", "139"),
    (147, "kripto_h4", O / "hunt147" / "kripto_h4.json", "139"),
    (148, "forex_w1", O / "hunt147" / "forex_w1.json", "139"),
    (148, "indeksi_w1", O / "hunt147" / "indeksi_w1.json", "139"),
    (157, "zlato", O / "hunt157" / "zlato.json", "139"),
    (157, "forex_h4", O / "hunt157" / "forex_h4.json", "139"),
    (175, "zlato", O / "hunt175" / "zlato.json", "139"),
    (175, "forex_h4", O / "hunt175" / "forex_h4.json", "139"),
    (156, "kripto_novi", O / "hunt156" / "kripto_novi.json", "139"),
    (162, "kripto_novi_h4", O / "hunt162" / "kripto_novi_h4.json", "139"),
    (163, "kripto_novi_h4", O / "hunt162" / "kripto_novi_h4_163.json", "139"),
]


def sets_for(cls: str, sp: Path) -> dict[str, pd.DataFrame]:
    if cls in ("indeksi", "forex", "kripto"):
        return data138(sp, cls)
    if cls in ("zlato", "forex_h4"):
        from lab.hunt140 import data

        return data(cls)
    if cls in ("zlato_h1", "forex_h1"):
        from lab.hunt142 import data as data142

        return data142(cls)
    if cls in ("kripto_h4", "forex_w1", "indeksi_w1"):
        from lab.hunt147 import data as data147

        return data147(sp, cls)
    if cls == "kripto_novi_h4":
        from lab.hunt162 import data as data162

        return data162()
    if cls == "kripto_novi":
        from lab.hunt156 import universe

        return universe()
    from lab.hunt138 import _close_only
    from lab.hunt141 import EM
    from lab.rsi81 import read

    return {k: _close_only(1 / read(sp / d, sid).loc["1995-01-01":]) for k, (d, sid) in EM.items()}


def control(h: Hunt, idea: dict, rng: np.random.Generator) -> dict:
    real, segs = [], []
    for df in h.sets.values():
        lo = max(0, int(np.searchsorted(df.index, h.split[1])) - 30)
        hi = int(np.searchsorted(df.index, h.split[2]))
        if hi - lo <= 31:
            continue
        seg = df.iloc[lo:hi]
        sig = h.sigfn(df, idea)[lo:hi].copy()
        sig[:30] = 0
        segs.append((seg, sig))
        real += [x for _, x in h.backtest(seg, idea, sig)]
    ctrl = []
    for _ in range(300):
        r = []
        for seg, sig in segs:
            r += [x for _, x in h.backtest(seg, idea, np.r_[sig[:30], rng.permutation(sig[30:])])]
        ctrl.append(np.mean(r) if r else 0.0)
    m = float(np.mean(real)) if real else 0.0
    return {
        "mean": m,
        "ctrl_mean": float(np.mean(ctrl)),
        "ctrl_p95": float(np.percentile(ctrl, 95)),
        "p": float((np.sum(np.array(ctrl) >= m) + 1) / 301),
    }


def main(scratch: str) -> None:
    sp = Path(scratch)
    rng = np.random.default_rng(2026)
    old = {}
    if (O / "night_report.json").exists():
        old = {
            (r["krug"], r["klasa"], r["id"]): r for r in json.loads((O / "night_report.json").read_text()) if "id" in r
        }
    out = []
    for rnd, cls, f, gram in SOURCES:
        if not f.exists():
            continue
        rows = json.loads(f.read_text())
        wins = [r for r in rows if r["result"]["verdict"] in ("prošao", "sumnja na grešku")]
        if not wins:
            out.append({"krug": rnd, "klasa": cls, "ideja": len(rows), "prolaza": 0})
            continue
        from lab.hunt140 import CLASSES as _  # noqa: F401  (registrira klase 140)
        from lab.hunt141 import CLASSES as __  # noqa: F401
        from lab.hunt142 import CLASSES as ___  # noqa: F401
        from lab.hunt147 import CLASSES as ____  # noqa: F401

        h = Hunt(cls, sets_for(cls, sp))
        if gram == "139":
            h.sigfn, h.nbfn = L.signals, L.neighbours
        for r in wins:
            prev = old.get((rnd, cls, r["id"]))
            c = prev["kontrola_test"] if prev and prev["pravilo"] == r["text"] else control(h, r["idea"], rng)
            out.append(
                {
                    "krug": rnd,
                    "klasa": cls,
                    "id": r["id"],
                    "pravilo": r["text"],
                    "presuda": r["result"]["verdict"],
                    "trening": r["result"]["train"],
                    "validacija": r["result"]["valid"],
                    "test": r["result"]["test"],
                    "kontrola_test": c,
                }
            )
            print(rnd, cls, r["id"], r["text"][:90], round(r["result"]["test"]["mean_r"], 3), c, flush=True)
        out.append({"krug": rnd, "klasa": cls, "ideja": len(rows), "prolaza": len(wins)})
    (O / "night_report.json").write_text(json.dumps(out, indent=1, default=float))


if __name__ == "__main__":
    _ = H
    main(sys.argv[1])
