"""Round 71: Smart Money Balkan D-phase as defined in the webinar (HL -> HH, chain of cycles).

Pre-registered in docs/EXPERIMENTS.md. PYTHONPATH=. python -m lab.ict71
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from lab.ict64 import HD, YEARS
from lab.orb49 import stats

OUT = Path(__file__).resolve().parent / "output" / "ict71"
NY = "America/New_York"
N = 10
LEVELS = ("m", "w", "d", "q", "c90")
VARIANTS = {
    "V1_W_D_Q": (("w", "d"), "q"),
    "V2_D_Q_90": (("d", "q"), "c90"),
    "V3_M_W_D": (("m", "w"), "d"),
    "V4_M_W_D_Q_90": (("m", "w", "d", "q"), "c90"),
}
ALPHA = 0.05 / 8
DEFS = ("S", "L")


def cycle_keys(t: pd.DatetimeIndex) -> dict[str, np.ndarray]:
    """t: naive NY local times. Returns an int64 key per level (cycle start time)."""
    day = t.normalize()
    q = t.floor("6h")
    c90 = q + ((t - q) // pd.Timedelta(minutes=90)) * pd.Timedelta(minutes=90)
    week = day - pd.to_timedelta((t.dayofweek + 1) % 7, unit="D")  # week starts Sunday
    month = t.to_period("M").to_timestamp()
    return {k: v.as_unit("ns").asi8 for k, v in {"m": month, "w": week, "d": day, "q": q, "c90": c90}.items()}


class Level:
    def __init__(self, key: np.ndarray, o: np.ndarray, h: np.ndarray, lo: np.ndarray, c: np.ndarray, strict: bool):
        self.strict = strict
        brk = np.r_[0, np.where(np.diff(key) != 0)[0] + 1]
        self.start = brk
        self.end = np.r_[brk[1:], len(key)]
        self.key = key[brk]
        self.o = o[self.start]
        self.c = c[self.end - 1]
        self.h = np.maximum.reduceat(h, brk)
        self.l = np.minimum.reduceat(lo, brk)
        n = len(brk)
        self.dir = np.zeros(n, int)
        self.tgt = np.full(n, np.nan)
        self.inv = np.full(n, np.nan)
        for t in range(N + 1, n):
            r = self._dphase(t)
            if r is not None:
                self.dir[t], self.tgt[t], self.inv[t] = r

    def _dphase(self, t: int) -> tuple[int, float, float] | None:
        h, lo, o, c = self.h, self.l, self.o, self.c
        w0, w1 = t - N, t - 1  # window t-N .. t-2 is [w0, w1)
        out = None
        # bullish
        a = w0 + int(np.argmax(h[w0:w1]))
        p = w0 + int(np.argmin(lo[w0 : a + 1]))
        hh, pl, l1 = h[a], lo[p], lo[t - 1]
        mid1 = (h[t - 1] + lo[t - 1]) / 2
        if (
            p < a
            and pl < l1
            and (not self.strict or (l1 <= pl + 0.5 * (hh - pl) and c[t - 1] > mid1))
            and (a + 1 >= t - 1 or l1 <= lo[a + 1 : t - 1].min())
            and h[t - 1] < hh
            and l1 < o[t] < hh
        ):
            out = (1, hh, l1)
        # bearish
        a = w0 + int(np.argmin(lo[w0:w1]))
        p = w0 + int(np.argmax(h[w0 : a + 1]))
        ll, ph, h1 = lo[a], h[p], h[t - 1]
        if (
            p < a
            and ph > h1
            and (not self.strict or (h1 >= ph - 0.5 * (ph - ll) and c[t - 1] < mid1))
            and (a + 1 >= t - 1 or h1 >= h[a + 1 : t - 1].max())
            and lo[t - 1] > ll
            and h1 > o[t] > ll
        ):
            out = None if out is not None else (-1, ll, h1)
        return out


def market_trades(inst: str, m1: pd.DataFrame, cost: float, rng: np.random.Generator) -> pd.DataFrame:
    t = m1.index.tz_convert(NY).tz_localize(None)
    o, h, lo, c = (m1[k].to_numpy() for k in ("open", "high", "low", "close"))
    keys = cycle_keys(t)
    rows: list[dict[str, Any]] = []
    for dname in DEFS:
        lv = {k: Level(keys[k], o, h, lo, c, dname == "S") for k in LEVELS}
        rows += _trades(inst, dname, lv, o, h, lo, c, cost, rng)
    return pd.DataFrame(rows)


def _trades(
    inst: str,
    dname: str,
    lv: dict[str, Level],
    o: np.ndarray,
    h: np.ndarray,
    lo: np.ndarray,
    c: np.ndarray,
    cost: float,
    rng: np.random.Generator,
) -> list[dict[str, Any]]:
    # cycle index of each minute per level
    cid = {k: np.searchsorted(lv[k].start, np.arange(len(o)), side="right") - 1 for k in LEVELS}
    dlev = lv["d"]
    rows: list[dict[str, Any]] = []

    def valid(k: str, p: int, side: int) -> bool:
        L = lv[k]
        j = cid[k][p]
        if L.dir[j] != side:
            return False
        s = L.start[j]
        if p > s:
            hi, low = h[s:p].max(), lo[s:p].min()
            if side > 0 and (hi >= L.tgt[j] or low <= L.inv[j]):
                return False
            if side < 0 and (low <= L.tgt[j] or hi >= L.inv[j]):
                return False
        return True

    for vname, (chain, entry_lv) in VARIANTS.items():
        E = lv[entry_lv]
        done_days: set[int] = set()
        for j in range(len(E.start)):
            side = int(E.dir[j])
            if side == 0:
                continue
            p = int(E.start[j])
            dj = int(cid["d"][p])
            if dj in done_days:
                continue
            if not all(valid(k, p, side) for k in chain):
                continue
            if entry_lv != "d" and not valid("d", p, side):
                continue
            fill = o[p]
            ds, de = int(dlev.start[dj]), int(dlev.end[dj])
            stop = E.inv[j]
            if p > ds:  # not beyond the day's extreme so far
                stop = max(stop, lo[ds:p].min()) if side > 0 else min(stop, h[ds:p].max())
            tgt = dlev.tgt[dj]
            risk = (fill - stop) * side
            if risk <= 0 or (tgt - fill) * side < risk:
                continue
            done_days.add(dj)
            r, g = _sim(h, lo, c, p, de, fill, side, risk, (tgt - fill) * side, cost)
            rs = 1 if rng.random() < 0.5 else -1
            cr, _ = _sim(h, lo, c, p, de, fill, rs, risk, (tgt - fill) * side, cost)
            rows.append(
                {
                    "inst": inst,
                    "variant": f"{vname}_{dname}",
                    "day": pd.Timestamp(dlev.key[dj]),
                    "side": side,
                    "rr": (tgt - fill) * side / risk,
                    "r": r,
                    "gross_r": g,
                    "ctrl_r": cr,
                }
            )
    return rows


def _sim(
    h: np.ndarray,
    lo: np.ndarray,
    c: np.ndarray,
    p: int,
    end: int,
    fill: float,
    side: int,
    dist_s: float,
    dist_t: float,
    cost: float,
) -> tuple[float, float]:
    st, tg = fill - side * dist_s, fill + side * dist_t
    hh, ll = h[p:end], lo[p:end]
    hit_s = (ll <= st) if side > 0 else (hh >= st)
    hit_t = (hh >= tg) if side > 0 else (ll <= tg)
    hit_t[0] = False  # entry minute: only the stop
    ks = int(np.argmax(hit_s)) if hit_s.any() else 10**9
    kt = int(np.argmax(hit_t)) if hit_t.any() else 10**9
    if ks <= kt and ks < 10**9:
        out = st
    elif kt < 10**9:
        out = tg
    else:
        out = c[end - 1]
    gross = (out - fill) * side
    return (gross - cost) / dist_s, gross / dist_s


def run() -> dict[str, Any]:
    from engine.costs import COSTS
    from engine.data import load_m1

    rng = np.random.default_rng(71)
    df = pd.concat(
        [market_trades(k, load_m1(v, YEARS), COSTS[k].round_trip, rng) for k, v in HD.items()], ignore_index=True
    )
    df["year"] = df.day.dt.year
    res: dict[str, Any] = {"round": 71, "alpha": ALPHA, "variants": {}}
    for v in [f"{a}_{b}" for a in VARIANTS for b in DEFS]:
        x = df[df.variant == v]
        st = stats(x.r.to_numpy())
        h1 = stats(x[x.year <= 2023].r.to_numpy())
        h2 = stats(x[x.year >= 2024].r.to_numpy())
        ctrl = float(x.ctrl_r.mean()) if len(x) else None
        suspect = bool(st.get("n") and ((st["pf"] or 0) > 2 or st["win"] > 0.7))
        res["variants"][v] = {
            "all": st,
            "gross": float(x.gross_r.mean()) if len(x) else None,
            "ctrl": ctrl,
            "h2022_23": h1,
            "h2024_25": h2,
            "by_inst": {i: stats(g.r.to_numpy()) for i, g in x.groupby("inst")},
            "per_month": len(x) / 48,
            "median_rr": float(x.rr.median()) if len(x) else None,
            "passes": bool(
                st.get("n", 0) >= 100
                and st["mean_r"] > 0
                and st["p"] < ALPHA
                and h1.get("mean_r", -1) > 0
                and h2.get("mean_r", -1) > 0
                and (st["without_top5"] or -1) > 0
                and st["mean_r"] > (ctrl or 0)
                and not suspect
            ),
        }
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "report.json").write_text(json.dumps(res, indent=2, default=str))
    return res


if __name__ == "__main__":
    print(json.dumps(run(), indent=1, default=str))
