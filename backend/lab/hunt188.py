"""Krugovi 188–189: H4 lov s price action gramatikom (inside bar, engulfing, pin bar, IBS, rastezanje od SMA, sat
svijeće, najuža svijeća, gap, Bollinger) uz gramatiku 139; zlato i forex_h4, BH kumulativno kao serija 178–185.

PYTHONPATH=. python -m lab.hunt188 <188|189> <zlato|forex_h4> [n_ideja]
"""

from __future__ import annotations

import json
import random
import sys
from collections import Counter
from multiprocessing import Pool
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from engine.stats import benjamini_hochberg
from lab import hunt as H
from lab import hunt139 as L
from lab.hunt138 import MINS, Hunt
from lab.hunt140 import data
from lab.hunt_series import BASE
from lab.hunt_series import OUT as SERIES

O = Path(__file__).parent / "output"
OUT = O / "hunt188"
PA = {
    "inside_bar": {},
    "engulf": {},
    "pin": {"w": (0.5, 0.8)},
    "ibs": {"t": (0.1, 0.4)},
    "stretch": {"n": (10, 100), "k": (1.0, 4.0)},
    "hour": {"h": (0, 5)},
    "nr": {"n": (4, 10)},
    "gap": {"g": (0.1, 1.0)},
    "bb": {"n": (10, 50), "k": (1.5, 3.0)},
}
G = {**L.GRAMMAR, **PA}
INT = L.INT | {"h", "n"}
CATEG = {"d", "h"}
DESCR = {
    "inside_bar": "unutarnja svijeća (inside bar)",
    "engulf": "bikovska svijeća koja guta prethodnu",
    "pin": "pin bar (donji fitilj ≥ {w} raspona, zatvaranje u gornjoj polovici)",
    "ibs": "zatvaranje u donjih {t} raspona svijeće (IBS)",
    "stretch": "zatvaranje ≥ {k} ATR ispod SMA{n}",
    "hour": "svijeća koja počinje u {hh}:00 UTC",
    "nr": "najuža svijeća zadnjih {n}",
    "gap": "otvaranje ≥ {g} ATR ispod prethodnog zatvaranja",
    "bb": "zatvaranje ispod donje Bollinger trake ({n}, {k})",
}


def validate(idea: dict[str, Any]) -> dict[str, Any]:
    clean = []
    for c in idea["entry"]:
        cc: dict[str, Any] = {"kind": c["kind"]}
        for p, (lo, hi) in G[c["kind"]].items():
            v = min(hi, max(lo, float(c[p])))
            cc[p] = int(round(v)) if p in INT else round(v, 2)
        if cc["kind"] == "ema_trend" and cc["fast"] >= cc["slow"]:
            cc["fast"] = cc["slow"] - 1
        clean.append(cc)
    base = L.validate({**idea, "entry": [e for e in idea["entry"] if e["kind"] in L.GRAMMAR]})
    return {**base, "timeframe": "H4", "entry": clean}


def describe(idea: dict[str, Any]) -> str:
    parts = []
    for c in idea["entry"]:
        if c["kind"] in PA:
            parts.append(DESCR[c["kind"]].format(**c, hh=4 * int(c.get("h", 0))))
        else:
            t = L.describe({**idea, "entry": [c]})
            parts.append(t.split(": ", 1)[1].split("; stop")[0])
    side = {"long": "LONG", "short": "SHORT (zrcalno od)", "both": "LONG i SHORT (zrcalno)"}[idea["direction"]]
    tgt = f"cilj {idea['target_r']} R" if idea["target_r"] else "bez cilja"
    return f"{side}: " + " i ".join(parts) + f"; stop {idea['stop_atr']} ATR, {tgt}, max {idea['max_bars']} svijeća"


def cond(df: pd.DataFrame, c: dict[str, Any], s: int) -> np.ndarray:
    k = c["kind"]
    if k in L.GRAMMAR:
        return L.cond(df, c, s)
    o, h, lo, cl = df["open"], df["high"], df["low"], df["close"]
    rng = (h - lo).replace(0, np.nan)
    if k == "inside_bar":
        return ((h < h.shift()) & (lo > lo.shift())).to_numpy()
    if k == "engulf":
        if s > 0:
            return ((cl > o) & (cl.shift() < o.shift()) & (cl > o.shift()) & (o < cl.shift())).to_numpy()
        return ((cl < o) & (cl.shift() > o.shift()) & (cl < o.shift()) & (o > cl.shift())).to_numpy()
    if k == "pin":
        body_lo, body_hi = np.minimum(o, cl), np.maximum(o, cl)
        if s > 0:
            return (((body_lo - lo) / rng >= c["w"]) & ((cl - lo) / rng > 0.5)).to_numpy()
        return (((h - body_hi) / rng >= c["w"]) & ((h - cl) / rng > 0.5)).to_numpy()
    if k == "ibs":
        ibs = (cl - lo) / rng
        return ((ibs < c["t"]) if s > 0 else (ibs > 1 - c["t"])).to_numpy()
    a = pd.Series(H.atr(h.to_numpy(), lo.to_numpy(), cl.to_numpy()), index=df.index)
    if k == "stretch":
        d = (cl - cl.rolling(c["n"]).mean()) / a
        return ((d <= -c["k"]) if s > 0 else (d >= c["k"])).to_numpy()
    if k == "hour":
        return (pd.DatetimeIndex(df.index).hour == 4 * c["h"]).astype(bool)
    if k == "nr":
        return (rng == rng.rolling(c["n"]).min()).to_numpy()
    if k == "gap":
        g = (o - cl.shift()) / a.shift()
        return ((g <= -c["g"]) if s > 0 else (g >= c["g"])).to_numpy()
    m, sd = cl.rolling(c["n"]).mean(), cl.rolling(c["n"]).std()
    return ((cl < m - c["k"] * sd) if s > 0 else (cl > m + c["k"] * sd)).to_numpy()


def signals(df: pd.DataFrame, idea: dict[str, Any]) -> np.ndarray:
    out = np.zeros(len(df), int)
    for s in {"long": [1], "short": [-1], "both": [1, -1]}[idea["direction"]]:
        ok = np.ones(len(df), bool)
        for c in idea["entry"]:
            ok &= np.nan_to_num(cond(df, c, s), nan=0).astype(bool)
        out[ok & (out == 0)] = s
    return out


def neighbours(idea: dict[str, Any]) -> list[dict[str, Any]]:
    out = []
    for f in (0.8, 1.2):
        for i, c in enumerate(idea["entry"]):
            for p, v in c.items():
                if p == "kind" or p in CATEG:
                    continue
                nb = {**idea, "entry": [dict(x) for x in idea["entry"]]}
                nb["entry"][i][p] = v * f
                out.append(validate(nb))
        for p in ("stop_atr", "target_r", "max_bars"):
            if p == "target_r" and not idea["target_r"]:
                continue
            out.append(validate({**idea, p: idea[p] * f}))
    seen, uniq = {json.dumps(idea, sort_keys=True)}, []
    for nb in out:
        k = json.dumps(nb, sort_keys=True)
        if k not in seen:
            seen.add(k)
            uniq.append(nb)
    return uniq


def random_idea(rng: random.Random) -> dict[str, Any]:
    kinds = rng.sample(list(G), rng.randint(1, 3))
    if not set(kinds) & set(PA):  # svaka ideja ima barem jedan price action uvjet
        kinds[0] = rng.choice(list(PA))
    entry = [{"kind": k, **{p: rng.uniform(lo, hi) for p, (lo, hi) in G[k].items()}} for k in kinds]
    return validate(
        {
            "direction": rng.choice(["long", "short", "both"]),
            "entry": entry,
            "stop_atr": rng.uniform(1, 4),
            "target_r": rng.choice([0, 1.5, 2, 3]),
            "max_bars": rng.randint(3, 60),
        }
    )


_H: Hunt | None = None


def _init(cls: str) -> None:
    global _H
    _H = Hunt(cls, data(cls))
    _H.sigfn, _H.nbfn = signals, neighbours


def _eval(item: tuple[int, dict]) -> dict:
    i, idea = item
    assert _H is not None
    return {"id": i + 1, "idea": idea, "text": describe(idea), "result": _H.evaluate(idea)}


def main(rnd: int, cls: str, n: int = 3000) -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    f = OUT / f"{rnd}_{cls}.json"
    rows = json.loads(f.read_text()) if f.exists() else []
    rng = random.Random(f"{rnd}-{cls}-pa")
    ideas = [random_idea(rng) for _ in range(n)]
    todo = [(i, ideas[i]) for i in range(len(rows), n)]
    with Pool(4, initializer=_init, initargs=(cls,)) as pool:
        for r in pool.imap(_eval, todo, chunksize=4):
            rows.append(r)
            if len(rows) % 100 == 0 or len(rows) == n:
                f.write_text(json.dumps(rows, default=float))
    prevs = BASE[cls] + sorted(SERIES.glob(f"*_{cls}.json"))
    old = [r for p in prevs for r in json.loads(p.read_text())]
    pool_ = [r for r in old if "test" in r["result"]] + [r for r in rows if "test" in r["result"]]
    pv = np.array([r["result"]["test"]["p"] if r["result"]["test"]["p"] is not None else 1.0 for r in pool_])
    keep = dict(zip([id(r) for r in pool_], benjamini_hochberg(pv, 0.05)[0], strict=True)) if len(pv) else {}
    for r in rows:
        if "test" not in r["result"]:
            continue
        te = r["result"]["test"]
        ok = bool(keep[id(r)]) and te["n"] >= MINS[2] and (te["mean_r"] or 0) > 0
        sus = (te["pf"] or 0) > 2 or (te["win"] or 0) > 0.7
        r["result"]["verdict"] = ("sumnja na grešku" if sus else "prošao") if ok else "pao na testu"
    f.write_text(json.dumps(rows, default=float))
    print(rnd, cls, Counter(r["result"]["verdict"] for r in rows), "BH bazen", len(pool_), flush=True)


if __name__ == "__main__":
    main(int(sys.argv[1]), sys.argv[2], int(sys.argv[3]) if len(sys.argv) > 3 else 3000)
