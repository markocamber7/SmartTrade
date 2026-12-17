"""Round 66: ICT model zoo (174 configurations) on M5, pre-registered in docs/EXPERIMENTS.md.

PYTHONPATH=. python -m lab.ict66
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from lab.ict64 import HD, YEARS
from lab.orb49 import stats

OUT = Path(__file__).resolve().parent / "output" / "ict66"
NY = "America/New_York"
ENTRIES = ("fvg", "fvg_ce", "ote", "ob", "breaker", "unicorn", "ifvg", "turtle")
SESSIONS = {"london": (120, 300), "ny_am": (420, 600), "ny_pm": (810, 960), "all": (120, 960)}
BIASES = ("none", "sma20", "midnight")
TARGETS = ("2r", "liq")
SB_WINDOWS = ((180, 240), (600, 660), (840, 900))
EXPIRY = 12
EXIT_MIN = 960


def m5_bars(m1: pd.DataFrame) -> pd.DataFrame:
    loc = m1.copy()
    loc.index = loc.index.tz_convert(NY)
    b = (
        loc.resample("5min", label="left", closed="left")
        .agg({"open": "first", "high": "max", "low": "min", "close": "last"})
        .dropna()
    )
    return b


class Mkt:
    """Arrays and per-bar context for one market."""

    def __init__(self, b: pd.DataFrame):
        self.o, self.h, self.l, self.c = (b[k].to_numpy() for k in ("open", "high", "low", "close"))
        idx = b.index
        self.tm = (idx.hour * 60 + idx.minute).to_numpy()
        dates = idx.date
        self.day_id = pd.factorize(dates)[0]
        self.days = pd.Index(pd.unique(dates))
        n = len(b)
        # day boundaries
        self.day_start = np.zeros(self.day_id.max() + 1, dtype=int)
        self.day_end = np.zeros(self.day_id.max() + 1, dtype=int)
        for d in range(self.day_id.max() + 1):
            w = np.where(self.day_id == d)[0]
            self.day_start[d], self.day_end[d] = w[0], w[-1] + 1
        dh = pd.Series(self.h).groupby(self.day_id).max().to_numpy()
        dl = pd.Series(self.l).groupby(self.day_id).min().to_numpy()
        dc = pd.Series(self.c).groupby(self.day_id).last().to_numpy()
        self.pdh = np.r_[np.nan, dh[:-1]][self.day_id]
        self.pdl = np.r_[np.nan, dl[:-1]][self.day_id]
        sma = pd.Series(dc).rolling(20).mean().to_numpy()
        bias_d = np.where(np.isnan(sma), 0, np.sign(dc - sma))
        self.bias = np.r_[0, bias_d[:-1]][self.day_id]
        # midnight open and running high/low since midnight
        self.mo = np.full(n, np.nan)
        self.hi_mid = np.full(n, np.nan)
        self.lo_mid = np.full(n, np.nan)
        for d in range(len(self.day_start)):
            s, e = self.day_start[d], self.day_end[d]
            k0 = np.where(self.tm[s:e] == 0)[0]
            if len(k0):
                self.mo[s:e] = self.o[s + k0[0]]
            self.hi_mid[s:e] = np.maximum.accumulate(self.h[s:e])
            self.lo_mid[s:e] = np.minimum.accumulate(self.l[s:e])
        # Asia range of the previous evening (19:00-24:00 NY) applied to the next day
        asia_h = np.full(len(self.day_start), np.nan)
        asia_l = np.full(len(self.day_start), np.nan)
        for d in range(len(self.day_start)):
            s, e = self.day_start[d], self.day_end[d]
            m = self.tm[s:e] >= 19 * 60
            if m.any():
                asia_h[d], asia_l[d] = self.h[s:e][m].max(), self.l[s:e][m].min()
        self.asia_h = np.r_[np.nan, asia_h[:-1]][self.day_id]
        self.asia_l = np.r_[np.nan, asia_l[:-1]][self.day_id]
        # confirmed fractal swings (2 left, 2 right), known 2 bars later
        h, low = self.h, self.l
        sh = np.zeros(n, bool)
        sl = np.zeros(n, bool)
        sh[2:-2] = (h[2:-2] > h[1:-3]) & (h[2:-2] > h[:-4]) & (h[2:-2] >= h[3:-1]) & (h[2:-2] >= h[4:])
        sl[2:-2] = (low[2:-2] < low[1:-3]) & (low[2:-2] < low[:-4]) & (low[2:-2] <= low[3:-1]) & (low[2:-2] <= low[4:])
        self.sh, self.sl = sh, sl


def _signals(m: Mkt) -> list[dict[str, Any]]:
    """All entry signals: (bar index when known, side, entry type, limit or market price, stop)."""
    o, h, low, c, tm = m.o, m.h, m.l, m.c, m.tm
    n = len(c)
    out: list[dict[str, Any]] = []
    last_sh: list[int] = []  # indices of confirmed swing highs
    last_sl: list[int] = []
    armed: dict[int, dict[str, Any]] = {}
    pending_ifvg: list[dict[str, Any]] = []
    for i in range(4, n):
        j = i - 2  # swing at j becomes known at i
        if m.sh[j]:
            last_sh.append(j)
        if m.sl[j]:
            last_sl.append(j)
        # --- sweep -> MSS legs
        for side in (1, -1):
            pool = last_sl if side > 0 else last_sh
            ref_pool = last_sh if side > 0 else last_sl
            if pool:
                lvl_i = pool[-1]
                lvl = low[lvl_i] if side > 0 else h[lvl_i]
                swept = (low[i] < lvl) if side > 0 else (h[i] > lvl)
                if swept and side not in armed and ref_pool and m.day_id[lvl_i] == m.day_id[i]:
                    ref_i = ref_pool[-1]
                    armed[side] = {"k": i, "ref_i": ref_i, "ref": h[ref_i] if side > 0 else low[ref_i]}
                    pool.pop()
            a = armed.get(side)
            if a is None:
                continue
            if i - a["k"] > 24 or m.day_id[i] != m.day_id[a["k"]]:
                armed.pop(side)
                continue
            broke = (c[i] > a["ref"]) if side > 0 else (c[i] < a["ref"])
            if not broke:
                continue
            armed.pop(side)
            k = a["k"]
            seg = slice(k, i + 1)
            ext = low[seg].min() if side > 0 else h[seg].max()
            top = h[seg].max() if side > 0 else low[seg].min()
            stop = ext
            levels: dict[str, float] = {}
            # FVG inside the leg (first one)
            for q in range(k + 2, i + 1):
                if side > 0 and low[q] > h[q - 2]:
                    levels["fvg"], levels["fvg_ce"] = low[q], (low[q] + h[q - 2]) / 2
                    fz = (h[q - 2], low[q])
                    break
                if side < 0 and h[q] < low[q - 2]:
                    levels["fvg"], levels["fvg_ce"] = h[q], (h[q] + low[q - 2]) / 2
                    fz = (h[q], low[q - 2])
                    break
            else:
                fz = None
            levels["ote"] = top - side * 0.705 * abs(top - ext)
            for q in range(i, k - 1, -1):  # order block: last opposite candle before MSS
                if (c[q] < o[q]) if side > 0 else (c[q] > o[q]):
                    levels["ob"] = h[q] if side > 0 else low[q]
                    break
            bz = None
            for q in range(k, a["ref_i"] - 1, -1):  # breaker: last same-direction candle before the sweep leg
                if (c[q] > o[q]) if side > 0 else (c[q] < o[q]):
                    bz = (low[q], h[q])
                    if (h[q] < c[i]) if side > 0 else (low[q] > c[i]):
                        levels["breaker"] = h[q] if side > 0 else low[q]
                    break
            if bz is not None and fz is not None:
                lo_ov, hi_ov = max(bz[0], fz[0]), min(bz[1], fz[1])
                if lo_ov < hi_ov:
                    levels["unicorn"] = hi_ov if side > 0 else lo_ov
            for name, px in levels.items():
                if (px - stop) * side > 0 and (c[i] - px) * side >= 0:
                    out.append(
                        {"i": i, "side": side, "entry": name, "px": float(px), "stop": float(stop), "limit": True}
                    )
        # --- iFVG: opposite FVG closed through
        if i >= 2:
            if h[i] < low[i - 2]:  # bearish FVG -> candidate bullish inversion
                pending_ifvg.append({"i": i, "side": 1, "top": low[i - 2], "bot": h[i]})
            if low[i] > h[i - 2]:
                pending_ifvg.append({"i": i, "side": -1, "top": h[i - 2], "bot": low[i]})
        keep = []
        for p in pending_ifvg:
            if i - p["i"] > 24 or m.day_id[i] != m.day_id[p["i"]]:
                continue
            if i > p["i"] and ((c[i] > p["top"]) if p["side"] > 0 else (c[i] < p["bot"])):
                seg = slice(p["i"], i + 1)
                stop = low[seg].min() if p["side"] > 0 else h[seg].max()
                px = p["top"] if p["side"] > 0 else p["bot"]
                if (px - stop) * p["side"] > 0:
                    out.append(
                        {
                            "i": i,
                            "side": p["side"],
                            "entry": "ifvg",
                            "px": float(px),
                            "stop": float(stop),
                            "limit": True,
                        }
                    )
                continue
            keep.append(p)
        pending_ifvg = keep
        # --- turtle soup on PDH/PDL and Asia high/low
        for lv_hi, lv_lo in ((m.pdh[i], m.pdl[i]), (m.asia_h[i], m.asia_l[i])):
            if not np.isnan(lv_hi) and h[i] > lv_hi and c[i] < lv_hi and i + 1 < n:
                out.append(
                    {"i": i, "side": -1, "entry": "turtle", "px": float(o[i + 1]), "stop": float(h[i]), "limit": False}
                )
            if not np.isnan(lv_lo) and low[i] < lv_lo and c[i] > lv_lo and i + 1 < n:
                out.append(
                    {"i": i, "side": 1, "entry": "turtle", "px": float(o[i + 1]), "stop": float(low[i]), "limit": False}
                )
    # --- Silver Bullet M5
    for d in range(len(m.day_start)):
        s, e = m.day_start[d], m.day_end[d]
        for ws, we in SB_WINDOWS:
            for i in range(max(s + 2, s), e):
                if not (ws <= tm[i] < we):
                    continue
                side = 1 if low[i] > h[i - 2] else -1 if h[i] < low[i - 2] else 0
                if side == 0:
                    continue
                px = low[i] if side > 0 else h[i]
                lb = slice(max(s, i - 10), i + 1)
                stop = low[lb].min() if side > 0 else h[lb].max()
                if (px - stop) * side > 0:
                    out.append(
                        {
                            "i": i,
                            "side": side,
                            "entry": "sb",
                            "px": float(px),
                            "stop": float(stop),
                            "limit": True,
                            "sb_end": we,
                        }
                    )
                break
    return out


def _liq_target(
    m: Mkt, i: int, side: int, entry: float, risk: float, sh_hist: np.ndarray, sl_hist: np.ndarray
) -> float:
    cands = [m.pdh[i], m.asia_h[i], m.hi_mid[i]] if side > 0 else [m.pdl[i], m.asia_l[i], m.lo_mid[i]]
    pool = sh_hist if side > 0 else sl_hist
    prior = pool[pool < i - 1][-3:]
    cands += list((m.h if side > 0 else m.l)[prior])
    good = [x for x in cands if not np.isnan(x) and (x - entry) * side >= risk]
    if not good:
        return np.nan
    return float(min(good) if side > 0 else max(good))


def _sim(
    m: Mkt,
    sig: dict[str, Any],
    target: float,
    side: int,
    stop: float,
    cost: float,
    forced: tuple[int, float] | None = None,
) -> tuple[float, float, int, float] | None:
    i = sig["i"]
    d = m.day_id[i]
    end = m.day_end[d]
    lim_end = min(end, i + 1 + EXPIRY)
    if sig["entry"] == "sb":
        ws_end = sig["sb_end"]
        while lim_end > i + 1 and m.tm[lim_end - 1] >= ws_end:
            lim_end -= 1
    px = sig["px"]
    if forced is not None:
        f, fill = forced
    elif sig["limit"]:
        rng = np.arange(i + 1, lim_end)
        if not len(rng):
            return None
        touch = (m.l[rng] <= px) if sig["side"] > 0 else (m.h[rng] >= px)
        if not touch.any():
            return None
        f = int(rng[np.argmax(touch)])
        fill = min(m.o[f], px) if sig["side"] > 0 else max(m.o[f], px)
    else:
        f = i + 1
        if f >= end:
            return None
        fill = m.o[f]
    ex = int(np.searchsorted(m.tm[f:end], EXIT_MIN)) + f
    if ex <= f:
        return None
    # control may flip side: distances kept
    dist_s, dist_t = abs(fill - stop), abs(target - fill)
    if dist_s <= 0:
        return None
    st, tg = fill - side * dist_s, fill + side * dist_t
    hh, ll = m.h[f:ex], m.l[f:ex]
    hit_s = (ll <= st) if side > 0 else (hh >= st)
    hit_t = (hh >= tg) if side > 0 else (ll <= tg)
    hit_t[0] = False  # the fill bar's extreme may have printed before the fill: target only from the next bar
    ks = int(np.argmax(hit_s)) if hit_s.any() else 10**9
    kt = int(np.argmax(hit_t)) if hit_t.any() else 10**9
    if ks <= kt and ks < 10**9:
        px_out = st
    elif kt < 10**9:
        px_out = tg
    else:
        px_out = m.c[ex - 1]
    gross = (px_out - fill) * side
    return (gross - cost) / dist_s, gross / dist_s, f, float(fill)


def market_trades(inst: str, m1: pd.DataFrame, cost: float, rng: np.random.Generator) -> pd.DataFrame:
    m = Mkt(m5_bars(m1))
    sigs = _signals(m)
    sh_hist, sl_hist = np.where(m.sh)[0] + 2, np.where(m.sl)[0] + 2
    sh_idx, sl_idx = np.where(m.sh)[0], np.where(m.sl)[0]
    rows: list[dict[str, Any]] = []
    for s in sigs:
        i, side = s["i"], s["side"]
        risk = abs(s["px"] - s["stop"])
        if risk <= 0:
            continue
        # liquidity: use swings known before i (confirmation index = swing index + 2)
        known_sh = sh_idx[sh_hist <= i]
        known_sl = sl_idx[sl_hist <= i]
        for tname in TARGETS:
            if tname == "2r":
                tgt = s["px"] + side * 2 * risk
            else:
                tgt = _liq_target(m, i, side, s["px"], risk, known_sh, known_sl)
                if np.isnan(tgt):
                    continue
            res = _sim(m, s, tgt, side, s["stop"], cost)
            if res is None:
                continue
            r, g, f, fill = res
            rs = 1 if rng.random() < 0.5 else -1
            mirror_stop = fill - rs * abs(fill - s["stop"])
            mirror_tgt = fill + rs * abs(tgt - fill)
            cr = _sim(m, s, mirror_tgt, rs, mirror_stop, cost, forced=(f, fill))
            rows.append(
                {
                    "inst": inst,
                    "day": pd.Timestamp(m.days[m.day_id[i]]),
                    "t_sig": int(m.tm[i]),
                    "fill_i": f,
                    "side": side,
                    "entry": s["entry"],
                    "target": tname,
                    "bias_ok_sma": bool(m.bias[i] == side),
                    "bias_ok_mid": bool(not np.isnan(m.mo[i]) and (fill - m.mo[i]) * side < 0),
                    "r": r,
                    "gross_r": g,
                    "ctrl_r": cr[0] if cr else np.nan,
                }
            )
    return pd.DataFrame(rows)


def configs() -> list[tuple[str, str, str, str]]:
    out = [(e, s, b, t) for e in ENTRIES for s in SESSIONS for b in BIASES for t in TARGETS]
    out += [("sb", "sb", b, t) for b in BIASES for t in TARGETS]
    return out


def select(df: pd.DataFrame, cfg: tuple[str, str, str, str]) -> pd.DataFrame:
    e, s, b, t = cfg
    x = df[(df.entry == e) & (df.target == t)]
    if s != "sb":
        lo, hi = SESSIONS[s]
        x = x[(x.t_sig >= lo) & (x.t_sig < hi)]
    if b == "sma20":
        x = x[x.bias_ok_sma]
    elif b == "midnight":
        x = x[x.bias_ok_mid]
    return x.sort_values("fill_i").drop_duplicates(["inst", "day"], keep="first")


def bh(p: np.ndarray, q: float) -> np.ndarray:
    n = len(p)
    order = np.argsort(p)
    ok = np.zeros(n, bool)
    thr = q * (np.arange(1, n + 1) / n)
    passed = np.where(p[order] <= thr)[0]
    if len(passed):
        ok[order[: passed.max() + 1]] = True
    return ok


def run() -> dict[str, Any]:
    from engine.costs import COSTS
    from engine.data import load_m1

    rng = np.random.default_rng(66)
    df = pd.concat(
        [market_trades(k, load_m1(v, YEARS), COSTS[k].round_trip, rng) for k, v in HD.items()], ignore_index=True
    )
    df["year"] = df.day.dt.year
    table: list[dict[str, Any]] = []
    for cfg in configs():
        x = select(df, cfg)
        tr = x[x.year <= 2023]
        st = stats(tr.r.to_numpy())
        table.append(
            {
                "cfg": "|".join(cfg),
                "train": st,
                "train_gross": float(tr.gross_r.mean()) if len(tr) else None,
                "train_ctrl": float(tr.ctrl_r.mean()) if len(tr) else None,
            }
        )
    p = np.array(
        [t["train"].get("p", 1.0) if t["train"].get("n", 0) >= 100 and t["train"]["mean_r"] > 0 else 1.0 for t in table]
    )
    ok = bh(p, 0.10)
    surv: list[dict[str, Any]] = []
    for t, flag in zip(table, ok, strict=True):
        t["train_bh_pass"] = bool(flag and p[table.index(t)] < 1.0)
        if t["train_bh_pass"]:
            x = select(df, tuple(t["cfg"].split("|")))  # type: ignore[arg-type]
            va = stats(x[x.year == 2024].r.to_numpy())
            t["validation_2024"] = va
            if va.get("mean_r", -1) > 0 and va["p"] < 0.05:
                surv.append(t)
    k = len(surv)
    for t in surv:
        x = select(df, tuple(t["cfg"].split("|")))  # type: ignore[arg-type]
        te = stats(x[x.year == 2025].r.to_numpy())
        t["test_2025"] = te
        t["test_ctrl"] = float(x[x.year == 2025].ctrl_r.mean())
        suspect = bool(te.get("n") and ((te["pf"] or 0) > 2 or te["win"] > 0.7))
        t["passes"] = bool(
            te.get("n", 0) >= 100
            and te["mean_r"] > 0
            and te["p"] < 0.05 / k
            and (te["without_top5"] or -1) > 0
            and not suspect
        )
    ranked = sorted(
        table, key=lambda t: t["train"].get("mean_r", -9) if t["train"].get("n", 0) >= 100 else -9, reverse=True
    )
    by_entry = {
        e: {
            "all_years_net": stats(df[(df.entry == e)].r.to_numpy()),
            "gross_mean": float(df[df.entry == e].gross_r.mean()),
            "ctrl_mean": float(df[df.entry == e].ctrl_r.mean()),
        }
        for e in (*ENTRIES, "sb")
    }
    res = {
        "round": 66,
        "n_configs": len(table),
        "n_train_bh_pass": int(sum(t["train_bh_pass"] for t in table)),
        "n_val_survivors": k,
        "passes": [t["cfg"] for t in surv if t.get("passes")],
        "survivors": surv,
        "top10_train_info": ranked[:10],
        "by_entry_raw_all_signals": by_entry,
        "n_configs_train_positive": int(
            sum(t["train"].get("mean_r", -1) > 0 for t in table if t["train"].get("n", 0) >= 100)
        ),
        "n_configs_train_n100": int(sum(t["train"].get("n", 0) >= 100 for t in table)),
    }
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "report.json").write_text(json.dumps(res, indent=2, default=str))
    (OUT / "table.json").write_text(json.dumps(table, indent=1, default=str))
    df.to_pickle(OUT / "trades.pkl")
    return res


if __name__ == "__main__":
    r = run()
    print(json.dumps({k: v for k, v in r.items() if k not in ("survivors", "top10_train_info")}, indent=1, default=str))
    for t in r["top10_train_info"]:
        print(t["cfg"], json.dumps(t["train"]), t.get("validation_2024", {}).get("mean_r"))
