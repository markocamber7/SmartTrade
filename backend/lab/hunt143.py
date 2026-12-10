"""Krugovi 143/144: lov s vanjskim uvjetima (indeksi + indeks volatilnosti; forex + VIX, carry, NASDAQ).

PYTHONPATH=. python -m lab.hunt143 <scratchpad> indeksi|forex [n_ideja]
"""

from __future__ import annotations

import json
import random
import sys
from collections import Counter
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from engine.stats import benjamini_hochberg
from lab import hunt139 as L
from lab import tsmom73 as T
from lab.hunt138 import CLASSES, MINS, Hunt, _close_only
from lab.rsi81 import read

O = Path(__file__).parent / "output"
OUT = O / "hunt143"
CLASSES["indeksi_x"] = {"cost": 0.0003, "swap": 0.0002, "split": ("2012-01-01", "2019-01-01", "2026-12-01")}
X = {
    "x_above": {"n": (5, 100)},
    "x_below": {"n": (5, 100)},
    "x_z_high": {"n": (20, 250), "z": (0.5, 3.0)},
    "x_z_low": {"n": (20, 250), "z": (0.5, 3.0)},
}
FXONLY = {"carry": {}, "eq_mom": {"n": (5, 120)}}
DESCR = {
    "x_above": "{x} iznad SMA{n}",
    "x_below": "{x} ispod SMA{n}",
    "x_z_high": "{x} z-vrijednost ({n}) iznad {z}",
    "x_z_low": "{x} z-vrijednost ({n}) ispod -{z}",
    "carry": "u smjeru carryja (razlika kamata)",
    "eq_mom": "NASDAQ rast zadnjih {n} dana > 0",
}


def grammar(cls: str) -> dict[str, dict]:
    return {**L.GRAMMAR, **X, **(FXONLY if cls == "forex" else {})}


def validate(idea: dict[str, Any], g: dict) -> dict[str, Any]:
    clean = []
    for c in idea["entry"]:
        cc: dict[str, Any] = {"kind": c["kind"]}
        for p, (lo, hi) in g[c["kind"]].items():
            v = min(hi, max(lo, float(c[p])))
            cc[p] = int(round(v)) if p in L.INT else round(v, 2)
        if cc["kind"] == "ema_trend" and cc["fast"] >= cc["slow"]:
            cc["fast"] = cc["slow"] - 1
        clean.append(cc)
    base = L.validate({**idea, "entry": [e for e in idea["entry"] if e["kind"] in L.GRAMMAR]})
    return {**base, "entry": clean}


def describe(idea: dict[str, Any], xname: str) -> str:
    parts = [
        DESCR[c["kind"]].format(**c, x=xname) if c["kind"] in DESCR else L.describe({**idea, "entry": [c]})
        for c in idea["entry"]
    ]
    parts = [p.split(": ", 1)[1].split("; stop")[0] if p.startswith(("LONG", "SHORT")) else p for p in parts]
    side = {"long": "LONG", "short": "SHORT (zrcalno od)", "both": "LONG i SHORT (zrcalno)"}[idea["direction"]]
    tgt = f"cilj {idea['target_r']} R" if idea["target_r"] else "bez cilja"
    return f"{side}: " + " i ".join(parts) + f"; stop {idea['stop_atr']} ATR, {tgt}, max {idea['max_bars']} dana"


def cond(df: pd.DataFrame, c: dict[str, Any], s: int) -> np.ndarray:
    k = c["kind"]
    if k in L.GRAMMAR:
        return L.cond(df, c, s)
    if k == "carry":
        return (df["carry"].to_numpy() * s) > 0
    if k == "eq_mom":
        eq = df["eq"]
        return (eq / eq.shift(c["n"]) - 1 > 0).to_numpy()
    x = df["x"]
    if k in ("x_above", "x_below"):
        m = x.rolling(c["n"]).mean()
        return ((x > m) if k == "x_above" else (x < m)).to_numpy()
    z = (x - x.rolling(c["n"]).mean()) / x.rolling(c["n"]).std()
    return ((z > c["z"]) if k == "x_z_high" else (z < -c["z"])).to_numpy()


def signals(df: pd.DataFrame, idea: dict[str, Any]) -> np.ndarray:
    out = np.zeros(len(df), int)
    for s in {"long": [1], "short": [-1], "both": [1, -1]}[idea["direction"]]:
        ok = np.ones(len(df), bool)
        for c in idea["entry"]:
            ok &= np.nan_to_num(cond(df, c, s), nan=0).astype(bool)
        out[ok & (out == 0)] = s
    return out


def make_neighbours(g: dict):
    def neighbours(idea: dict[str, Any]) -> list[dict[str, Any]]:
        out = []
        for f in (0.8, 1.2):
            for i, c in enumerate(idea["entry"]):
                for p, v in c.items():
                    if p == "kind" or p in L.CATEG:
                        continue
                    nb = {**idea, "entry": [dict(x) for x in idea["entry"]]}
                    nb["entry"][i][p] = v * f
                    out.append(validate(nb, g))
            for p in ("stop_atr", "target_r", "max_bars"):
                if p == "target_r" and not idea["target_r"]:
                    continue
                out.append(validate({**idea, p: idea[p] * f}, g))
        seen, uniq = {json.dumps(idea, sort_keys=True)}, []
        for nb in out:
            k = json.dumps(nb, sort_keys=True)
            if k not in seen:
                seen.add(k)
                uniq.append(nb)
        return uniq

    return neighbours


def random_idea(rng: random.Random, g: dict) -> dict[str, Any]:
    ext = [k for k in g if k not in L.GRAMMAR]
    kinds = rng.sample(list(g), rng.randint(1, 3))
    if not set(kinds) & set(ext):  # svaka ideja koristi barem jedan vanjski uvjet
        kinds[0] = rng.choice(ext)
    entry = [{"kind": k, **{p: rng.uniform(lo, hi) for p, (lo, hi) in g[k].items()}} for k in kinds]
    return validate(
        {
            "direction": rng.choice(["long", "short", "both"]),
            "entry": entry,
            "stop_atr": rng.uniform(1, 4),
            "target_r": rng.choice([0, 1.5, 2, 3]),
            "max_bars": rng.randint(3, 60),
        },
        g,
    )


def data(sp: Path, cls: str) -> dict[str, pd.DataFrame]:
    out = {}
    if cls == "indeksi":
        pairs = {
            "NDX": (("fred81", "NASDAQ100"), ("fred81", "VXNCLS")),
            "SPX": (("fred81", "SP500"), ("fred81", "VIXCLS")),
            "DJIA": (("fred102", "DJIA"), ("fred102", "VXDCLS")),
        }
        for k, ((d1, s1), (d2, s2)) in pairs.items():
            df = _close_only(read(sp / d1, s1).loc["2001-01-01":])
            x = read(sp / d2, s2)
            x.index = pd.DatetimeIndex(x.index).tz_localize("UTC")
            df["x"] = x.reindex(df.index).ffill()
            out[k] = df.dropna(subset=["x"])
        return out
    px, rates = T.load(sp / "fred73")
    vix = read(sp / "fred81", "VIXCLS")
    vix.index = pd.DatetimeIndex(vix.index).tz_localize("UTC")
    eq = read(sp / "fred73", "NASDAQCOM")
    eq.index = pd.DatetimeIndex(eq.index).tz_localize("UTC")
    rm = rates.copy()
    rm.index = pd.DatetimeIndex(rm.index).tz_localize("UTC") + pd.offsets.MonthBegin(1)  # poznato od idućeg mjeseca
    for a in T.FX:
        df = _close_only(px[a].loc["1990-01-01":])
        df["x"] = vix.reindex(df.index).ffill()
        df["eq"] = eq.reindex(df.index).ffill()
        df["carry"] = (rm[a] - rm["USD"]).reindex(df.index, method="ffill")
        out[a] = df.dropna(subset=["x", "eq"])
    return out


def main(scratch: str, cls: str, n: int = 2000) -> None:
    g = grammar(cls)
    hcls = "indeksi_x" if cls == "indeksi" else "forex"
    hunt = Hunt(hcls, data(Path(scratch), cls))
    hunt.sigfn, hunt.nbfn = signals, make_neighbours(g)
    xname = "VIX" if cls == "forex" else "indeks volatilnosti"
    rng = random.Random(f"14{'3' if cls == 'indeksi' else '4'}-{cls}")
    OUT.mkdir(parents=True, exist_ok=True)
    f = OUT / f"{cls}.json"
    rows = json.loads(f.read_text()) if f.exists() else []
    ideas = [random_idea(rng, g) for _ in range(n)]
    for i in range(len(rows), n):
        rows.append(
            {"id": i + 1, "idea": ideas[i], "text": describe(ideas[i], xname), "result": hunt.evaluate(ideas[i])}
        )
        if (i + 1) % 25 == 0 or i + 1 == n:
            f.write_text(json.dumps(rows, default=float))
            print(cls, i + 1, sum("test" in r["result"] for r in rows), flush=True)
    prev = []
    for p in (O / "hunt138" / f"{cls}.json", O / "hunt139" / f"{cls}.json"):
        prev += [r for r in json.loads(p.read_text()) if "test" in r["result"]] if p.exists() else []
    pool = prev + [r for r in rows if "test" in r["result"]]
    pv = np.array([r["result"]["test"]["p"] if r["result"]["test"]["p"] is not None else 1.0 for r in pool])
    keep = dict(zip([id(r) for r in pool], benjamini_hochberg(pv, 0.05)[0], strict=True)) if len(pv) else {}
    for r in rows:
        if "test" not in r["result"]:
            continue
        te = r["result"]["test"]
        ok = bool(keep[id(r)]) and te["n"] >= MINS[2] and (te["mean_r"] or 0) > 0
        sus = (te["pf"] or 0) > 2 or (te["win"] or 0) > 0.7
        r["result"]["verdict"] = ("sumnja na grešku" if sus else "prošao") if ok else "pao na testu"
    f.write_text(json.dumps(rows, default=float))
    print(cls, Counter(r["result"]["verdict"] for r in rows), "BH bazen", len(pool))


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2], int(sys.argv[3]) if len(sys.argv) > 3 else 2000)
