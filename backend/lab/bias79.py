"""Round 79: 11 HTF biases and all their pairs x all ICT entries, fixed 2R (pre-registered in docs/EXPERIMENTS.md).

PYTHONPATH=. python -m lab.bias79
"""

from __future__ import annotations

import itertools
import json
import math
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from lab import ict66 as Z
from lab.ict64 import HD, YEARS
from lab.ict68 import bars
from lab.ict69 import day_biases
from lab.ict70 import Htf
from lab.orb49 import stats

OUT = Path(__file__).resolve().parent / "output" / "bias79"
FRAMES = {"m5": ("5min", 5), "m15": ("15min", 15), "h1": ("1h", 60)}
BASE = ("sma20", "pdclose", "weekly", "ipda", "crt_d", "crt_w", "crt_h4", "irl_h4", "irl_d", "smt_d", "judas")
PAIRS = [f"{a}+{b}" for a, b in itertools.combinations(BASE, 2)]
BIASES = ("none", *BASE, *PAIRS)
PEER = {"EURUSD": "GBPUSD", "GBPUSD": "EURUSD", "US500": "US100", "US100": "US500"}
LONDON = (120, 300)


def crt(h: np.ndarray, lo: np.ndarray, c: np.ndarray) -> np.ndarray:
    """CRT after candle k: swept the prior high, closed back below -> -1; mirror -> +1."""
    out = np.zeros(len(c), int)
    up = (h[1:] > h[:-1]) & (c[1:] < h[:-1])
    dn = (lo[1:] < lo[:-1]) & (c[1:] > lo[:-1])
    out[1:] = np.where(up & ~dn, -1, np.where(dn & ~up, 1, 0))
    return out


def daily(b: pd.DataFrame) -> pd.DataFrame:
    """Daily OHLC by NY calendar date (input bars in NY time)."""
    d = b.groupby(b.index.date).agg({"open": "first", "high": "max", "low": "min", "close": "last"})
    d.index = pd.Index(d.index)
    return d


def day_level(inst: str, dd: dict[str, pd.DataFrame], h1: Z.Mkt) -> pd.DataFrame:
    """Per date: biases known at the previous day's close."""
    d = dd[inst]
    db = day_biases(h1)
    out = pd.DataFrame(index=pd.Index(h1.days))
    for k in ("sma20", "pdclose", "weekly", "ipda"):
        out[k] = db[k]
    h, lo, c = (d[k].to_numpy() for k in ("high", "low", "close"))
    out["crt_d"] = pd.Series(np.r_[0, crt(h, lo, c)[:-1]], index=d.index).reindex(out.index).fillna(0).to_numpy()
    wk = pd.PeriodIndex(pd.DatetimeIndex(d.index), freq="W-SUN")
    w = d.groupby(wk).agg({"high": "max", "low": "min", "close": "last"})
    wc = pd.Series(crt(*(w[k].to_numpy() for k in ("high", "low", "close"))), index=w.index).shift(1).fillna(0)
    out["crt_w"] = wc.reindex(pd.PeriodIndex(pd.DatetimeIndex(out.index), freq="W-SUN")).fillna(0).to_numpy()
    smt = np.zeros(len(d), int)
    if inst in PEER:
        p = dd[PEER[inst]].reindex(d.index)
        ll = (lo[1:] < lo[:-1]) & ~(p.low.to_numpy()[1:] < p.low.to_numpy()[:-1])
        hh = (h[1:] > h[:-1]) & ~(p.high.to_numpy()[1:] > p.high.to_numpy()[:-1])
        smt[1:] = np.where(ll & ~hh, 1, np.where(hh & ~ll, -1, 0))
    out["smt_d"] = pd.Series(np.r_[0, smt[:-1]], index=d.index).reindex(out.index).fillna(0).to_numpy()
    return out.astype(int)


class IntraBias:
    """Biases that change during the day: crt_h4, irl_h4, irl_d, judas."""

    def __init__(self, h4b: pd.DataFrame, db: pd.DataFrame):
        self.h4 = Htf(h4b, "4h")
        self.d = Htf(db, "1D")
        self.h4_close = (h4b.index + pd.Timedelta("4h")).asi8
        self.crt4 = crt(*(h4b[k].to_numpy() for k in ("high", "low", "close")))

    def at(self, m: Z.Mkt, t_close: np.ndarray, i: np.ndarray) -> dict[str, np.ndarray]:
        k4 = self.h4.state_at(t_close[i])
        kd = self.d.state_at(t_close[i])
        kc = np.searchsorted(self.h4_close, t_close[i], side="right") - 1
        out = {
            "irl_h4": np.where(k4 >= 0, self.h4.bias["marko"][np.maximum(k4, 0)], 0),
            "irl_d": np.where(kd >= 0, self.d.bias["marko"][np.maximum(kd, 0)], 0),
            "crt_h4": np.where(kc >= 0, self.crt4[np.maximum(kc, 0)], 0),
        }
        # judas: London (02-05 NY) took the Asia high but not the low -> short; mirror -> long; known from 05:00
        jd = np.zeros(len(m.day_start), int)
        for d in range(len(m.day_start)):
            s, e = m.day_start[d], m.day_end[d]
            w = (m.tm[s:e] >= LONDON[0]) & (m.tm[s:e] < LONDON[1])
            ah, al = m.asia_h[s], m.asia_l[s]
            if not w.any() or np.isnan(ah):
                continue
            up, dn = m.h[s:e][w].max() > ah, m.l[s:e][w].min() < al
            jd[d] = -1 if up and not dn else 1 if dn and not up else 0
        out["judas"] = np.where(m.tm[i] >= LONDON[1], jd[m.day_id[i]], 0)
        return out


def market(inst: str, bb: dict[str, pd.DataFrame], dd: dict[str, pd.DataFrame], cost: float, rng) -> tuple:
    h1 = Z.Mkt(bb["h1"])
    dl = day_level(inst, dd, h1)
    ib = IntraBias(bb["h4"], bb["d"])
    rows: list[pd.DataFrame] = []
    for tf, (_, mins) in FRAMES.items():
        b = bb[tf]
        m = h1 if tf == "h1" else Z.Mkt(b)
        t_close = (b.index + pd.Timedelta(minutes=mins)).asi8
        recs: list[dict[str, Any]] = []
        for s in Z._signals(m):
            i, side = s["i"], s["side"]
            risk = abs(s["px"] - s["stop"])
            if risk <= 0:
                continue
            res = Z._sim(m, s, s["px"] + side * 2.0 * risk, side, s["stop"], cost)
            if res is None:
                continue
            r, g, f, fill = res
            rs = 1 if rng.random() < 0.5 else -1
            cr = Z._sim(
                m,
                s,
                fill + rs * 2.0 * abs(fill - s["stop"]),
                rs,
                fill - rs * abs(fill - s["stop"]),
                cost,
                forced=(f, fill),
            )
            recs.append(
                {
                    "i": i,
                    "side": side,
                    "entry": s["entry"],
                    "fill_i": f,
                    "r": r,
                    "gross_r": g,
                    "ctrl_r": cr[0] if cr else np.nan,
                }
            )
        x = pd.DataFrame(recs)
        if x.empty:
            continue
        ii = x.i.to_numpy()
        day = pd.Index(m.days)[m.day_id[ii]]
        x["inst"], x["tf"], x["day"], x["t_sig"] = inst, tf, day, m.tm[ii]
        lv = dl.reindex(day)
        intra = ib.at(m, t_close, ii)
        for k in BASE:
            v = intra[k] if k in intra else lv[k].fillna(0).to_numpy()
            x["b_" + k] = v == x.side.to_numpy()
        rows.append(x.drop(columns="i"))
    # phase 1: bias state at 07:00 NY vs direction from the 07:00 price to the day's close
    hit = phase1(h1, bb["h1"], dl, ib)
    return pd.concat(rows, ignore_index=True), hit


def phase1(m: Z.Mkt, b: pd.DataFrame, dl: pd.DataFrame, ib: IntraBias) -> pd.DataFrame:
    i7 = np.where(m.tm == 420)[0]
    t_close = (b.index + pd.Timedelta(hours=1)).asi8
    d = m.day_id[i7]
    mv = np.sign(np.array([m.c[m.day_end[k] - 1] for k in d]) - m.o[i7])
    intra = ib.at(m, t_close, i7)
    days = pd.Index(m.days)[d]
    out = pd.DataFrame({"day": days, "move": mv})
    lv = dl.reindex(days)
    for k in BASE:
        out[k] = intra[k] if k in intra else lv[k].fillna(0).to_numpy()
    # judas at 07:00 uses intra (tm 420 >= 300)
    return out


def binom_p(k: int, n: int) -> float:
    """One-sided P(X >= k), X ~ Bin(n, 0.5), normal approximation with continuity correction."""
    if n == 0:
        return 1.0
    z = (k - 0.5 - n / 2) / math.sqrt(n / 4)
    return 0.5 * math.erfc(z / math.sqrt(2))


def bias_vec(df: pd.DataFrame, name: str) -> np.ndarray:
    if name == "none":
        return np.ones(len(df), bool)
    out = np.ones(len(df), bool)
    for p in name.split("+"):
        out &= df["b_" + p].to_numpy()
    return out


def run() -> dict[str, Any]:
    from engine.costs import COSTS
    from engine.data import load_m1

    rng = np.random.default_rng(79)
    allb: dict[str, dict[str, pd.DataFrame]] = {}
    for k, v in HD.items():
        m1 = load_m1(v, YEARS)
        allb[k] = {tf: bars(m1, f) for tf, (f, _) in FRAMES.items()}
        allb[k]["h4"] = bars(m1, "4h")
        allb[k]["d"] = bars(m1, "1D")
        del m1
        print("loaded", k, flush=True)
    dd = {k: daily(v["h1"]) for k, v in allb.items()}
    parts, p1 = [], []
    for k in HD:
        x, h = market(k, allb[k], dd, COSTS[k].round_trip, rng)
        h["inst"] = k
        parts.append(x)
        p1.append(h)
        print(k, len(x), flush=True)
    df = pd.concat(parts, ignore_index=True)
    df["year"] = pd.to_datetime(df.day).dt.year
    ph = pd.concat(p1, ignore_index=True)
    ph["year"] = pd.to_datetime(ph.day).dt.year

    # ---- phase 1
    phase: dict[str, Any] = {}
    for name in BIASES[1:]:
        parts_ = name.split("+")
        v = ph[parts_[0]].to_numpy()
        for p in parts_[1:]:
            v = np.where(ph[p].to_numpy() == v, v, 0)
        res = {}
        for lab_, msk in (("train", ph.year <= 2023), ("val", ph.year == 2024), ("test", ph.year == 2025)):
            sel = msk.to_numpy() & (v != 0) & (ph.move.to_numpy() != 0)
            n = int(sel.sum())
            k_ = int((v[sel] == ph.move.to_numpy()[sel]).sum())
            res[lab_] = {"n": n, "hit": k_ / n if n else None, "p": binom_p(k_, n)}
        res["works"] = bool(
            res["train"]["n"]
            and res["train"]["hit"] > 0.5
            and res["train"]["p"] < 0.05 / (len(BIASES) - 1)
            and (res["val"]["hit"] or 0) > 0.5
            and (res["test"]["hit"] or 0) > 0.5
        )
        phase[name] = res

    # ---- phase 2
    groups = []
    for tf in FRAMES:
        for e in Z.ENTRIES:
            for s, (lo, hi) in Z.SESSIONS.items():
                groups.append((tf, e, s, lo, hi))
        groups.append((tf, "sb", "sb", None, None))
    table: list[dict[str, Any]] = []
    sel_cache: dict[tuple, pd.DataFrame] = {}
    for tf, e, s, lo, hi in groups:
        x = df[(df.tf == tf) & (df.entry == e)]
        if lo is not None:
            x = x[(x.t_sig >= lo) & (x.t_sig < hi)]
        sel_cache[(tf, e, s)] = x
        for b in BIASES:
            y = x[bias_vec(x, b)].sort_values("fill_i").drop_duplicates(["inst", "day"], keep="first")
            tr = y[y.year <= 2023]
            table.append(
                {
                    "cfg": f"{tf}|{e}|{s}|{b}",
                    "train": stats(tr.r.to_numpy()),
                    "train_gross": float(tr.gross_r.mean()) if len(tr) else None,
                }
            )
    p = np.array(
        [t["train"].get("p", 1.0) if t["train"].get("n", 0) >= 100 and t["train"]["mean_r"] > 0 else 1.0 for t in table]
    )
    ok = Z.bh(p, 0.10)

    def pick(cfg: str) -> pd.DataFrame:
        tf, e, s, b = cfg.split("|")
        x = sel_cache[(tf, e, s)]
        return x[bias_vec(x, b)].sort_values("fill_i").drop_duplicates(["inst", "day"], keep="first")

    surv = []
    for idx, t in enumerate(table):
        t["train_bh"] = bool(ok[idx] and p[idx] < 1.0)
        if t["train_bh"]:
            y = pick(t["cfg"])
            va = stats(y[y.year == 2024].r.to_numpy())
            t["val"] = va
            if va.get("n", 0) >= 50 and va["mean_r"] > 0 and va["p"] < 0.05:
                surv.append(t)
    k = len(surv)
    for t in surv:
        y = pick(t["cfg"])
        y = y[y.year == 2025]
        te = stats(y.r.to_numpy())
        t["test"], t["test_ctrl"] = te, float(y.ctrl_r.mean()) if len(y) else None
        suspect = bool(te.get("n") and ((te["pf"] or 0) > 2 or te["win"] > 0.7))
        t["passes"] = bool(
            te.get("n", 0) >= 50
            and te["mean_r"] > 0
            and te["p"] < 0.05 / k
            and (te["without_top5"] or -1) > 0
            and te["mean_r"] > (t["test_ctrl"] or 0)
            and not suspect
        )
    n100 = [t for t in table if t["train"].get("n", 0) >= 100]
    by_bias = {}
    for b in BIASES:
        rows = [t for t in n100 if t["cfg"].split("|")[3] == b]
        x = df[bias_vec(df, b)]
        tr = x[x.year <= 2023]
        by_bias[b] = {
            "n_cfg": len(rows),
            "pos_train": sum(t["train"]["mean_r"] > 0 for t in rows),
            "best_train": max((t["train"]["mean_r"] for t in rows), default=None),
            "signals_train": len(tr),
            "gross_train": float(tr.gross_r.mean()) if len(tr) else None,
            "net_train": float(tr.r.mean()) if len(tr) else None,
        }
    res = {
        "round": 79,
        "phase1": phase,
        "phase1_works": [b for b, v in phase.items() if v["works"]],
        "n_configs": len(table),
        "n_train_n100": len(n100),
        "n_train_positive": int(sum(t["train"]["mean_r"] > 0 for t in n100)),
        "n_train_bh": int(sum(t["train_bh"] for t in table)),
        "n_val_survivors": k,
        "survivors": surv,
        "passes": [t["cfg"] for t in surv if t.get("passes")],
        "by_bias": by_bias,
        "top15_train": sorted(n100, key=lambda t: -t["train"]["mean_r"])[:15],
    }
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "report.json").write_text(json.dumps(res, indent=1, default=str))
    (OUT / "table.json").write_text(json.dumps(table, default=str))
    return res


if __name__ == "__main__":
    r = run()
    print(
        json.dumps(
            {
                k: r[k]
                for k in (
                    "phase1_works",
                    "n_configs",
                    "n_train_n100",
                    "n_train_positive",
                    "n_train_bh",
                    "n_val_survivors",
                    "passes",
                )
            },
            default=str,
        )
    )
