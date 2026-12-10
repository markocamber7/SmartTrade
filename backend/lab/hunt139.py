"""Krug 139: noćni lov 2 — proširena gramatika, 3 000 dnevnih pravila po klasi; BH kumulativno s krugom 138.

PYTHONPATH=. python -m lab.hunt139 <scratchpad> <klasa> [n_ideja]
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
from lab import hunt as H
from lab.hunt138 import MINS, Hunt, data

OUT = Path(__file__).parent / "output" / "hunt139"
PREV = Path(__file__).parent / "output" / "hunt138"
NEW = {
    "down_days": {"n": (2, 6)},  # n uzastopnih nižih zatvaranja (zrcalno: viših)
    "near_low": {"n": (5, 60)},  # zatvaranje = najniže zatvaranje zadnjih n dana (zrcalno: najviše)
    "sma_above": {"n": (20, 250)},  # zatvaranje iznad SMA(n) (zrcalno: ispod)
    "weekday": {"d": (0, 4)},  # dan signala (0 = ponedjeljak)
}
OLD = ["breakout", "ema_trend", "rsi_below", "rsi_above", "momentum", "squeeze", "pullback"]
GRAMMAR = {**{k: H.CONDITIONS[k] for k in OLD}, **NEW}
INT = H.INT_PARAMS | {"n", "d"}
DESCR = {
    "down_days": "{n} uzastopna niža zatvaranja",
    "near_low": "zatvaranje najniže u zadnjih {n} dana",
    "sma_above": "zatvaranje iznad SMA{n}",
    "weekday": "dan {dname}",
}
CATEG = {"d"}


def validate(idea: dict[str, Any]) -> dict[str, Any]:
    clean = []
    for c in idea["entry"]:
        cc: dict[str, Any] = {"kind": c["kind"]}
        for p, (lo, hi) in GRAMMAR[c["kind"]].items():
            v = min(hi, max(lo, float(c[p])))
            cc[p] = int(round(v)) if p in INT else round(v, 2)
        if cc["kind"] == "ema_trend" and cc["fast"] >= cc["slow"]:
            cc["fast"] = cc["slow"] - 1
        clean.append(cc)
    return {
        "timeframe": "D",
        "direction": idea["direction"],
        "entry": clean,
        "stop_atr": round(min(4.0, max(1.0, float(idea["stop_atr"]))), 2),
        "target_r": 0.0 if not idea["target_r"] else round(min(5.0, max(1.0, float(idea["target_r"]))), 2),
        "max_bars": int(min(60, max(3, int(idea["max_bars"])))),
    }


def describe(idea: dict[str, Any]) -> str:
    parts = []
    for c in idea["entry"]:
        if c["kind"] in NEW:
            parts.append(DESCR[c["kind"]].format(**c, dname=H.DAYS[int(c.get("d", 0))]))
        else:
            parts.append(H.DESCR[c["kind"]].format(**c))
    side = {"long": "LONG", "short": "SHORT (zrcalno od)", "both": "LONG i SHORT (zrcalno)"}[idea["direction"]]
    tgt = f"cilj {idea['target_r']} R" if idea["target_r"] else "bez cilja"
    return f"{side}: " + " i ".join(parts) + f"; stop {idea['stop_atr']} ATR, {tgt}, max {idea['max_bars']} dana"


def cond(df: pd.DataFrame, c: dict[str, Any], s: int) -> np.ndarray:
    k = c["kind"]
    if k not in NEW:
        return np.nan_to_num(H.condition(df, c, s), nan=0).astype(bool)
    cl = df["close"]
    if k == "down_days":
        step = (cl.diff() * s < 0).astype(int)
        return (step.rolling(c["n"]).sum() == c["n"]).to_numpy()
    if k == "near_low":
        ref = cl.rolling(c["n"]).min() if s > 0 else cl.rolling(c["n"]).max()
        return (cl == ref).to_numpy() & cl.shift(c["n"] - 1).notna().to_numpy()
    if k == "sma_above":
        m = cl.rolling(c["n"]).mean()
        return ((cl > m) if s > 0 else (cl < m)).to_numpy()
    return (pd.DatetimeIndex(df.index).weekday == c["d"]).astype(bool)


def signals(df: pd.DataFrame, idea: dict[str, Any]) -> np.ndarray:
    out = np.zeros(len(df), int)
    for s in {"long": [1], "short": [-1], "both": [1, -1]}[idea["direction"]]:
        ok = np.ones(len(df), bool)
        for c in idea["entry"]:
            ok &= cond(df, c, s)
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
    kinds = rng.sample(list(GRAMMAR), rng.randint(1, 3))
    entry = [{"kind": k, **{p: rng.uniform(lo, hi) for p, (lo, hi) in GRAMMAR[k].items()}} for k in kinds]
    return validate(
        {
            "direction": rng.choice(["long", "short", "both"]),
            "entry": entry,
            "stop_atr": rng.uniform(1, 4),
            "target_r": rng.choice([0, 1.5, 2, 3]),
            "max_bars": rng.randint(3, 60),
        }
    )


def main(scratch: str, cls: str, n: int = 3000) -> None:
    hunt = Hunt(cls, data(Path(scratch), cls))
    hunt.sigfn, hunt.nbfn = signals, neighbours
    rng = random.Random(f"139-{cls}")
    OUT.mkdir(parents=True, exist_ok=True)
    f = OUT / f"{cls}.json"
    rows = json.loads(f.read_text()) if f.exists() else []
    ideas = [random_idea(rng) for _ in range(n)]
    for i in range(len(rows), n):
        rows.append({"id": i + 1, "idea": ideas[i], "text": describe(ideas[i]), "result": hunt.evaluate(ideas[i])})
        if (i + 1) % 25 == 0 or i + 1 == n:
            f.write_text(json.dumps(rows, default=float))
            print(cls, i + 1, sum(r["result"]["verdict"] == "do testa" for r in rows), flush=True)
    # BH kumulativno: sve ideje koje su stigle do testa u krugovima 138 i 139 za ovu klasu
    prev = json.loads((PREV / f"{cls}.json").read_text()) if (PREV / f"{cls}.json").exists() else []
    pool = [r for r in prev if "test" in r["result"]] + [r for r in rows if "test" in r["result"]]
    pv = np.array([r["result"]["test"]["p"] if (r["result"]["test"]["p"] is not None) else 1.0 for r in pool])
    mask = benjamini_hochberg(pv, 0.05)[0] if len(pv) else []
    keep = {id(r): bool(m) for r, m in zip(pool, mask, strict=True)}
    for r in rows:
        if "test" not in r["result"]:
            continue
        te = r["result"]["test"]
        ok = keep[id(r)] and te["n"] >= MINS[2] and (te["mean_r"] or 0) > 0
        sus = (te["pf"] or 0) > 2 or (te["win"] or 0) > 0.7
        r["result"]["verdict"] = ("sumnja na grešku" if sus else "prošao") if ok else "pao na testu"
    f.write_text(json.dumps(rows, default=float))
    print(cls, Counter(r["result"]["verdict"] for r in rows), "BH bazen", len(pool))


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2], int(sys.argv[3]) if len(sys.argv) > 3 else 3000)
