"""Krug 212: turn-of-month (6 indices, daily) and overnight drift (US indices, H1), OANDA 2005-2026.

PYTHONPATH=. python -m lab.tom212
"""

from __future__ import annotations

import json
import math
from pathlib import Path

import numpy as np
import pandas as pd

from engine.data import resample

O = Path(__file__).parent / "output"
IDX = ["SPX500USD", "NAS100USD", "US30USD", "DE30EUR", "UK100GBP", "JP225USD"]
US = ["SPX500USD", "NAS100USD", "US30USD"]
COST, SWAP = 0.0003, 0.0002
A, MID, B = (pd.Timestamp(x, tz="UTC") for x in ("2005-01-01", "2016-01-01", "2026-12-01"))


def h1(sym: str) -> pd.DataFrame:
    return pd.read_pickle(O / "hunt205" / f"{sym}_H1.pkl")


def p1(x: np.ndarray) -> float:
    z = x.mean() / (x.std(ddof=1) / math.sqrt(len(x)))
    return 0.5 * math.erfc(z / math.sqrt(2))


def tom(sym: str) -> tuple[list, pd.DataFrame]:
    d = resample(h1(sym), "D").dropna(subset=["open", "close"])
    d = d[d["high"] > d["low"]]
    day = d["close_time"].dt.tz_convert("America/New_York").dt.date
    per = pd.PeriodIndex(pd.to_datetime(day), freq="M")
    pos = np.arange(len(d))
    out = []
    months = pd.Series(pos, index=per).groupby(level=0)
    keys = list(months.groups.keys())
    for m0, m1 in zip(keys[:-1], keys[1:], strict=True):
        a, b = months.get_group(m0).to_numpy(), months.get_group(m1).to_numpy()
        if len(a) < 3 or len(b) < 3 or m1 != m0 + 1:
            continue
        i, j = a[-2], b[2]
        ts = d.index[i]
        nights = (d.index[j] - d.index[i]).days
        out.append((ts, d["close"].iloc[j] / d["close"].iloc[i] - 1 - COST - SWAP * nights, j - i, sym))
    return out, d


def overnight(sym: str) -> tuple[list, pd.DataFrame]:
    h = h1(sym)
    ny = h.index.tz_convert("America/New_York")
    hh = pd.Series(np.arange(len(h)), index=ny)
    ent = hh[(ny.hour == 16) & (ny.weekday < 5)]
    ext = hh[(ny.hour == 9) & (ny.weekday < 5)]
    ext_dates = pd.Series(ext.to_numpy(), index=ext.index.normalize())
    o = h["open"].to_numpy()
    out = []
    for t, i in ent.items():
        nxt = t.normalize() + pd.offsets.BDay(1)
        if nxt not in ext_dates.index:
            continue
        j = int(ext_dates.loc[nxt]) if np.ndim(ext_dates.loc[nxt]) == 0 else int(ext_dates.loc[nxt].iloc[0])
        nights = (nxt - t.normalize()).days
        out.append((h.index[i], o[j] / o[i] - 1 - COST - SWAP * nights, j - i, sym))
    return out, h


def control(frames: dict, trs: list, price: str, rng: np.random.Generator) -> float:
    by = {}
    for t in trs:
        by.setdefault(t[3], []).append(t[2])
    rs, ws = [], []
    for s, holds in by.items():
        df = frames[s]
        px = df[price].to_numpy()
        idx = np.flatnonzero((df.index >= A) & (df.index < B))
        idx = idx[idx < len(px) - max(holds) - 1]
        st = rng.choice(idx, size=len(holds))
        k = np.array(holds)
        nights = (df.index[st + k] - df.index[st]).days.to_numpy()
        r = px[st + k] / px[st] - 1 - COST - SWAP * nights
        rs.append(r.mean())
        ws.append(len(holds))
    return float(np.average(rs, weights=ws))


def evaluate(gen, syms: list[str], nmin: int, price: str, rng: np.random.Generator) -> dict:
    trs, frames = [], {}
    for s in syms:
        t, df = gen(s)
        frames[s] = df
        trs += [x for x in t if A <= x[0] < B]
    r = np.array([x[1] for x in trs])
    per = {s: round(float(np.mean([x[1] for x in trs if x[3] == s]) * 100), 4) for s in syms}
    ctrl = [control(frames, trs, price, rng) for _ in range(1000)]
    years = (B - A).days / 365.25
    row = {
        "n": len(r), "mean_pct": round(float(r.mean() * 100), 4), "p": round(p1(r), 6),
        "win": round(float((r > 0).mean()), 3),
        "h1_pct": round(float(np.mean([x[1] for x in trs if x[0] < MID]) * 100), 4),
        "h2_pct": round(float(np.mean([x[1] for x in trs if x[0] >= MID]) * 100), 4),
        "po_instrumentu_pct": per, "ctrl_p95_pct": round(float(np.percentile(ctrl, 95) * 100), 4),
        "god_pct_po_instrumentu_1x": round(float(r.sum() / len(syms) / years * 100), 2),
    }
    row["prolaz"] = bool(
        row["n"] >= nmin and row["mean_pct"] > 0 and row["p"] < 0.025 and row["h1_pct"] > 0 and row["h2_pct"] > 0
        and sum(v > 0 for v in per.values()) >= math.ceil(2 * len(syms) / 3) and row["mean_pct"] > row["ctrl_p95_pct"]
    )
    return row


def main() -> None:
    rng = np.random.default_rng(212)
    res = {"TOM": evaluate(tom, IDX, 100, "close", rng), "ON": evaluate(overnight, US, 1000, "open", rng)}
    for k, v in res.items():
        print(k, json.dumps(v), flush=True)
    (O / "tom212.json").write_text(json.dumps(res, indent=1))


if __name__ == "__main__":
    main()
