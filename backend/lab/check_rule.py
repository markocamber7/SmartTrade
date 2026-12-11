"""Ručna provjera prolaza (gramatika 139, H4, zlato ili forex_h4) — isto kao check175 za bilo koji krug.

PYTHONPATH=. python -m lab.check_rule <krug> <klasa> <json> <id>  → lab/output/check_rule/<krug>_<klasa>_<id>.json
Prolaz ručne provjere: mjesečni p < 0,05, pomaci +1/+2/+3 h svi > 0, ≥ 2/3 susjeda > 0, Ø iznad p95 nasumičnih ulaza.
"""

from __future__ import annotations

import json
import random
import sys
from pathlib import Path

import numpy as np
import pandas as pd

from lab import hunt as H
from lab import hunt139 as L
from lab.cluster_check import monthly_sum_p
from lab.hunt138 import trade_list
from lab.hunt140 import CLASSES, D, data

O = Path(__file__).parent / "output"
A, B = pd.Timestamp("2025-01-01", tz="UTC"), pd.Timestamp("2026-12-01", tz="UTC")


def bars(sym: str, offset: int) -> pd.DataFrame:
    h = pd.read_pickle(D / f"{sym}_H1.pkl")[["open", "high", "low", "close"]].astype(float)
    h = h[(h.index.weekday < 5) & (h.index < B)]
    g = h.resample("4h", offset=f"{offset}h", label="left", closed="left")
    d = pd.DataFrame(
        {"open": g["open"].first(), "high": g["high"].max(), "low": g["low"].min(), "close": g["close"].last()}
    )
    return d.dropna()


def run(rnd: int, cls: str, f: Path, rid: int, gram: str = "139") -> dict:
    if gram == "pa":
        from lab import hunt188 as G

        sigf, nbf = G.signals, G.neighbours
    else:
        sigf, nbf = L.signals, L.neighbours
    c = CLASSES[cls]
    r = next(x for x in json.loads(f.read_text()) if x["id"] == rid)
    idea = r["idea"]
    sets = {k: v for k, v in data(cls).items() if (v.index >= A).any()}

    def tt(frames: dict[str, pd.DataFrame], idea_: dict, sig: dict | None = None) -> list[dict]:
        out = []
        for k, df in frames.items():
            s = sigf(df, idea_) if sig is None else sig[k]
            out += [t for t in trade_list(df, idea_, c["cost"], c["swap"], s) if A <= t["signal_ts"] < B]
        return out

    base = tt(sets, idea)
    m = float(np.mean([t["net_r"] for t in base])) if base else 0.0
    out: dict = {
        "krug": rnd,
        "klasa": cls,
        "id": rid,
        "pravilo": r["text"],
        "test": H.stats([t["net_r"] for t in base]),
    }
    out["mjesecno"] = {
        k: v for k, v in monthly_sum_p([(t["signal_ts"], t["net_r"]) for t in base], A, B).items() if k != "monthly"
    }
    out["pomaci"] = {f"+{k}h": H.stats([t["net_r"] for t in tt({s: bars(s, k) for s in sets}, idea)]) for k in range(4)}
    nres = [H.stats([t["net_r"] for t in tt(sets, n)]) for n in nbf(idea)]
    out["susjedi"] = {"n": len(nres), "pozitivno": sum((x["mean_r"] or 0) > 0 for x in nres)}
    rng = random.Random(rnd * 100000 + rid)
    means = []
    for _ in range(500):
        sig = {}
        for k, df in sets.items():
            s0 = sigf(df, idea)
            cnt = int(((s0 != 0) & (df.index >= A) & (df.index < B)).sum())
            idx = np.where((df.index >= A) & (df.index < B))[0][:-12]
            s = np.zeros(len(df), dtype=int)
            pick = rng.sample(list(idx), min(cnt, len(idx)))
            s[pick] = [rng.choice([v for v in (1, -1) if (v in s0)] or [1]) for _ in pick]
            sig[k] = s
        tr = [t["net_r"] for t in tt(sets, idea, sig)]
        means.append(np.mean(tr) if tr else 0.0)
    out["nasumicno"] = {"p95": float(np.percentile(means, 95)), "p": float(np.mean(np.array(means) >= m))}
    sh = [out["pomaci"][f"+{k}h"]["mean_r"] or 0 for k in (1, 2, 3)]
    out["robusno_pomak"] = all(x > 0 for x in sh)
    out["prolaz"] = bool(
        out["mjesecno"]["p_month_sum"] < 0.05
        and out["robusno_pomak"]
        and out["susjedi"]["pozitivno"] >= 2 * out["susjedi"]["n"] / 3
        and m > out["nasumicno"]["p95"]
    )
    (O / "check_rule").mkdir(exist_ok=True)
    (O / "check_rule" / f"{rnd}_{cls}_{rid}.json").write_text(json.dumps(out, indent=1, default=float))
    return out


if __name__ == "__main__":
    res = run(int(sys.argv[1]), sys.argv[2], Path(sys.argv[3]), int(sys.argv[4]), *(sys.argv[5:6]))
    print(
        json.dumps(
            {k: res[k] for k in ("pravilo", "test", "mjesecno", "susjedi", "nasumicno", "robusno_pomak", "prolaz")},
            default=float,
        )
    )
