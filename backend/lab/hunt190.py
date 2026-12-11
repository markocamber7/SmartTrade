"""Krugovi 190–191: dnevni lov s proširenom gramatikom za podatke samo sa zatvaranjem (indeksi, G10 forex):
pad od najvišeg (drawdown), z-vrijednost povrata, rastezanje od SMA u σ, dio mjeseca, tjedni niz; presuda po
mjesečnom zbroju R (kao krug 169).

PYTHONPATH=. python -m lab.hunt190 <scratchpad> <indeksi_cl|forex_cl> [n_ideja]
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
from lab import hunt139 as L
from lab.cluster_check import monthly_sum_p
from lab.hunt138 import CLASSES, MINS, Hunt, T, _close_only, trade_list
from lab.hunt138 import data as data138

O = Path(__file__).parent / "output"
OUT = O / "hunt190"
CLASSES["indeksi_cl"] = CLASSES["indeksi"]
CLASSES["forex_cl"] = {"cost": 0.0002, "swap": 0.0001, "split": ("2010-01-01", "2018-01-01", "2026-12-01")}
CL = {
    "drawdown": {"n": (20, 250), "d": (0.03, 0.25)},
    "ret_z": {"n": (1, 10), "w": (60, 250), "z": (1.0, 3.0)},
    "sma_z": {"n": (10, 100), "z": (1.0, 3.0)},
    "month_part": {"m": (0, 2)},
    "down_weeks": {"n": (2, 5)},
}
G = {**L.GRAMMAR, **CL}
INT = L.INT | {"n", "w", "m"}
CATEG = {"d", "m"}
DESCR = {
    "drawdown": "≥ {dp} % ispod najvišeg zatvaranja zadnjih {n} dana",
    "ret_z": "povrat {n} dana z-vrijednost (prozor {w}) ispod −{z}",
    "sma_z": "zatvaranje ≥ {z} σ ispod SMA{n}",
    "month_part": "{mp} mjeseca",
    "down_weeks": "{n} tjedna zaredom pad",
}
MP = ["prvih 10 dana", "sredina (11.–20.)", "zadnji dani (21.+)"]


def validate(idea: dict[str, Any]) -> dict[str, Any]:
    clean = []
    for c in idea["entry"]:
        cc: dict[str, Any] = {"kind": c["kind"]}
        for p, (lo, hi) in G[c["kind"]].items():
            v = min(hi, max(lo, float(c[p])))
            cc[p] = int(round(v)) if (p in INT and not (c["kind"] == "drawdown" and p == "d")) else round(v, 3)
        if cc["kind"] == "ema_trend" and cc["fast"] >= cc["slow"]:
            cc["fast"] = cc["slow"] - 1
        clean.append(cc)
    base = L.validate({**idea, "entry": [e for e in idea["entry"] if e["kind"] in L.GRAMMAR]})
    return {**base, "entry": clean}


def describe(idea: dict[str, Any]) -> str:
    parts = []
    for c in idea["entry"]:
        if c["kind"] in CL:
            parts.append(DESCR[c["kind"]].format(**c, dp=round(100 * c.get("d", 0), 1), mp=MP[int(c.get("m", 0))]))
        else:
            parts.append(L.describe({**idea, "entry": [c]}).split(": ", 1)[1].split("; stop")[0])
    side = {"long": "LONG", "short": "SHORT (zrcalno od)", "both": "LONG i SHORT (zrcalno)"}[idea["direction"]]
    tgt = f"cilj {idea['target_r']} R" if idea["target_r"] else "bez cilja"
    return f"{side}: " + " i ".join(parts) + f"; stop {idea['stop_atr']} ATR, {tgt}, max {idea['max_bars']} dana"


def cond(df: pd.DataFrame, c: dict[str, Any], s: int) -> np.ndarray:
    k = c["kind"]
    if k in L.GRAMMAR:
        return L.cond(df, c, s)
    cl = df["close"]
    if k == "drawdown":
        if s > 0:
            return (cl <= cl.rolling(c["n"]).max() * (1 - c["d"])).to_numpy()
        return (cl >= cl.rolling(c["n"]).min() * (1 + c["d"])).to_numpy()
    if k == "ret_z":
        r = np.log(cl).diff(c["n"])
        z = (r - r.rolling(c["w"]).mean()) / r.rolling(c["w"]).std()
        return ((z < -c["z"]) if s > 0 else (z > c["z"])).to_numpy()
    if k == "sma_z":
        m, sd = cl.rolling(c["n"]).mean(), cl.rolling(c["n"]).std()
        return ((cl < m - c["z"] * sd) if s > 0 else (cl > m + c["z"] * sd)).to_numpy()
    if k == "month_part":
        d = pd.DatetimeIndex(df.index).day
        return [(d <= 10), (d > 10) & (d <= 20), (d > 20)][c["m"]].astype(bool)
    w = cl.resample("W-FRI").last()
    st = (w.diff() * s < 0).astype(int).rolling(c["n"]).sum() == c["n"]
    st.index = st.index + pd.Timedelta(days=3)  # tjedan poznat tek nakon petka → od ponedjeljka
    return st.reindex(st.index.union(df.index)).ffill().reindex(df.index).fillna(False).astype(bool).to_numpy()


def signals(df: pd.DataFrame, idea: dict[str, Any]) -> np.ndarray:
    out = np.zeros(len(df), int)
    for s in {"long": [1], "short": [-1], "both": [1, -1]}[idea["direction"]]:
        ok = np.ones(len(df), bool)
        for c in idea["entry"]:
            ok &= np.nan_to_num(np.asarray(cond(df, c, s), dtype=float), nan=0).astype(bool)
        out[ok & (out == 0)] = s
    return out


def neighbours(idea: dict[str, Any]) -> list[dict[str, Any]]:
    out = []
    for f in (0.8, 1.2):
        for i, c in enumerate(idea["entry"]):
            for p, v in c.items():
                if p == "kind" or p in CATEG and c["kind"] != "drawdown":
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
    if not set(kinds) & set(CL):
        kinds[0] = rng.choice(list(CL))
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


def data(sp: Path, cls: str) -> dict[str, pd.DataFrame]:
    if cls == "indeksi_cl":
        return {k: v[v.index < pd.Timestamp("2026-12-01", tz="UTC")] for k, v in data138(sp, "indeksi").items()}
    px, _ = T.load(sp / "fred73")
    return {a: _close_only(px[a].loc["1990-01-01":"2026-11-30"]) for a in T.FX}


_H: Hunt | None = None


def _init(sp: str, cls: str) -> None:
    global _H
    _H = Hunt(cls, data(Path(sp), cls))
    _H.sigfn, _H.nbfn = signals, neighbours


def _eval(item: tuple[int, dict]) -> dict:
    i, idea = item
    assert _H is not None
    res = _H.evaluate(idea)
    if "test" in res:
        tr = []
        for df in _H.sets.values():
            for t in trade_list(df, idea, _H.cost, _H.swap, _H.sigfn(df, idea)):
                if _H.split[1] <= t["signal_ts"] < _H.split[2]:
                    tr.append((t["signal_ts"], t["net_r"]))
        res["test_month"] = {k: v for k, v in monthly_sum_p(tr, _H.split[1], _H.split[2]).items() if k != "monthly"}
    return {"id": i + 1, "idea": idea, "text": describe(idea), "result": res}


def main(sp: str, cls: str, n: int = 3000) -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    f = OUT / f"{cls}.json"
    rows = json.loads(f.read_text()) if f.exists() else []
    rng = random.Random(f"{'190' if cls == 'indeksi_cl' else '191'}-{cls}")
    ideas = [{**random_idea(rng), "timeframe": "D"} for _ in range(n)]
    todo = [(i, ideas[i]) for i in range(len(rows), n)]
    with Pool(4, initializer=_init, initargs=(sp, cls)) as pool:
        for r in pool.imap(_eval, todo, chunksize=2):
            rows.append(r)
            if len(rows) % 100 == 0 or len(rows) == n:
                f.write_text(json.dumps(rows, default=float))
    tested = [r for r in rows if "test" in r["result"]]
    pv = np.array([r["result"]["test_month"]["p_month_sum"] for r in tested])
    mask = benjamini_hochberg(pv, 0.05)[0] if len(pv) else []
    for r, m in zip(tested, mask, strict=True):
        te = r["result"]["test"]
        ok = bool(m) and te["n"] >= MINS[2] and (te["mean_r"] or 0) > 0
        sus = (te["pf"] or 0) > 2 or (te["win"] or 0) > 0.7
        r["result"]["verdict"] = ("sumnja na grešku" if sus else "prošao") if ok else "pao na testu"
    f.write_text(json.dumps(rows, default=float))
    print(cls, Counter(r["result"]["verdict"] for r in rows), "do testa", len(tested), flush=True)


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2], int(sys.argv[3]) if len(sys.argv) > 3 else 3000)
