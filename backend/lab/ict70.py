"""Round 70: Marko's HTF bias (H4/D FVG, inversion, IRL -> ERL) x all ICT entries (2664 configs).

Pre-registered in docs/EXPERIMENTS.md.

PYTHONPATH=. python -m lab.ict70
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from lab import ict66 as Z
from lab.ict64 import HD, YEARS
from lab.ict68 import bars
from lab.orb49 import stats

OUT = Path(__file__).resolve().parent / "output" / "ict70"
LTF = {"m5": ("5min", 5), "m15": ("15min", 15)}
HTF = {"h4": "4h", "d": "1D"}
BIASES = ("fvg_last", "ifvg", "marko")
ZONES = ("any", "zone")
ENTRIES = (*Z.ENTRIES, "cisd")
SESSIONS = {"london": [(120, 300)], "ny_am": [(420, 600)], "kz": [(120, 300), (420, 600)], "all": [(120, 960)]}
TARGETS = ("1r", "2r", "liq")
RR = {"1r": 1.0, "2r": 2.0}
PRIMARY = ("h4", "marko", "zone", "m5", "cisd", "kz", "1r")


class Htf:
    """Bias states and zones from closed HTF candles. Index k = state after candle k closed."""

    def __init__(self, b: pd.DataFrame, freq: str):
        o, h, lo, c = (b[k].to_numpy() for k in ("open", "high", "low", "close"))
        n = len(c)
        self.close_t = (b.index + pd.Timedelta(freq)).asi8
        self.bias = {k: np.zeros(n, int) for k in BIASES}
        zones: list[list[float]] = []  # [dir, bot, top, k_start, k_end]
        active_fvg: list[dict[str, Any]] = []  # un-inverted FVGs
        swings_h: list[int] = []
        swings_l: list[int] = []
        st = {k: {"dir": 0, "erl": np.nan, "fvg": None} for k in BIASES}
        for k in range(n):
            if k >= 4:
                j = k - 2
                if h[j] > max(h[j - 1], h[j - 2]) and h[j] >= max(h[j + 1], h[j + 2]):
                    swings_h.append(j)
                if lo[j] < min(lo[j - 1], lo[j - 2]) and lo[j] <= min(lo[j + 1], lo[j + 2]):
                    swings_l.append(j)
            # ERL touched during candle k -> bias off (known at close of k)
            for s in st.values():
                if s["dir"] > 0 and h[k] >= s["erl"] or s["dir"] < 0 and lo[k] <= s["erl"]:
                    s["dir"], s["fvg"] = 0, None
            # zone invalidation by body close back through
            for z in zones:
                if z[4] == np.inf and (c[k] < z[1] if z[0] > 0 else c[k] > z[2]):
                    z[4] = k
            events: list[tuple[str, int, Any]] = []
            keep = []
            for f in active_fvg:
                inv = c[k] < f["bot"] if f["dir"] > 0 else c[k] > f["top"]
                if inv:
                    events.append(("inv", -f["dir"], f))
                    zones.append([-f["dir"], f["bot"], f["top"], k, np.inf])
                else:
                    keep.append(f)
            active_fvg = keep[-20:]
            if k >= 2:
                if lo[k] > h[k - 2]:
                    f = {"dir": 1, "bot": h[k - 2], "top": lo[k]}
                elif h[k] < lo[k - 2]:
                    f = {"dir": -1, "bot": h[k], "top": lo[k - 2]}
                else:
                    f = None
                if f is not None:
                    active_fvg.append(f)
                    zones.append([f["dir"], f["bot"], f["top"], k, np.inf])
                    events.append(("fvg", f["dir"], f))
            # fvg_last loses its FVG when that FVG is inverted
            for ev in events:
                if ev[0] == "inv" and st["fvg_last"]["fvg"] is ev[2]:
                    st["fvg_last"]["dir"], st["fvg_last"]["fvg"] = 0, None
            for name in BIASES:
                cand = [
                    e for e in events if (name == "fvg_last" and e[0] == "fvg") or (name == "ifvg" and e[0] == "inv")
                ]
                if name == "marko":
                    fv = [e for e in events if e[0] == "fvg"]
                    cand = fv if fv else events
                if not cand:
                    continue
                kind, d, f = cand[-1]
                erl = self._erl(d, c[k], k, h, lo, swings_h, swings_l)
                if np.isnan(erl):
                    st[name] = {"dir": 0, "erl": np.nan, "fvg": None}
                else:
                    st[name] = {"dir": d, "erl": erl, "fvg": f if kind == "fvg" else None}
            for name in BIASES:
                self.bias[name][k] = st[name]["dir"]
        self.zones = np.array(zones, float) if zones else np.zeros((0, 5))

    @staticmethod
    def _erl(d: int, px: float, k: int, h: np.ndarray, lo: np.ndarray, sh: list[int], sl: list[int]) -> float:
        best = np.nan
        for j in (sh if d > 0 else sl)[-120:]:
            lvl = h[j] if d > 0 else lo[j]
            if (lvl - px) * d <= 0:
                continue
            seg = h[j + 1 : k + 1].max() if d > 0 else lo[j + 1 : k + 1].min()
            if (seg - lvl) * d >= 0:  # already taken
                continue
            if np.isnan(best) or (lvl - best) * d < 0:
                best = lvl
        return best

    def state_at(self, t_close: np.ndarray) -> np.ndarray:
        """Index of the last HTF candle closed at or before each time (-1 if none)."""
        return np.searchsorted(self.close_t, t_close, side="right") - 1


def cisd_signals(m: Z.Mkt) -> list[dict[str, Any]]:
    h, lo, c = m.h, m.l, m.c
    out: list[dict[str, Any]] = []
    n = len(c)
    for j in range(1, n - 1):
        for side in (1, -1):
            swept = (lo[j] < lo[j - 1] and c[j] > lo[j - 1]) if side > 0 else (h[j] > h[j - 1] and c[j] < h[j - 1])
            if not swept:
                continue
            lvl = h[j - 1] if side > 0 else lo[j - 1]
            for i in range(j, min(n, j + 7)):
                if m.day_id[i] != m.day_id[j]:
                    break
                if (c[i] > lvl) if side > 0 else (c[i] < lvl):
                    stop = lo[j : i + 1].min() if side > 0 else h[j : i + 1].max()
                    if (lvl - stop) * side > 0:
                        out.append(
                            {
                                "i": i,
                                "side": side,
                                "entry": "cisd",
                                "px": float(lvl),
                                "stop": float(stop),
                                "limit": True,
                            }
                        )
                    break
    return out


def market_trades(
    inst: str, ltf: str, m1: pd.DataFrame, htfs: dict[str, Htf], cost: float, rng: np.random.Generator
) -> pd.DataFrame:
    freq, mins = LTF[ltf]
    b = bars(m1, freq)
    m = Z.Mkt(b)
    t_close = (b.index + pd.Timedelta(minutes=mins)).asi8
    sigs = Z._signals(m) + cisd_signals(m)
    sh_hist, sl_hist = np.where(m.sh)[0] + 2, np.where(m.sl)[0] + 2
    sh_idx, sl_idx = np.where(m.sh)[0], np.where(m.sl)[0]
    kk = {name: H.state_at(t_close) for name, H in htfs.items()}
    rows: list[dict[str, Any]] = []
    for s in sigs:
        i, side = s["i"], s["side"]
        risk = abs(s["px"] - s["stop"])
        if risk <= 0:
            continue
        ctx: dict[str, bool] = {}
        any_bias = False
        for hn, H in htfs.items():
            k = kk[hn][i]
            for bn in BIASES:
                ok = k >= 0 and H.bias[bn][k] == side
                ctx[f"{hn}_{bn}"] = bool(ok)
                any_bias |= ok
            z = H.zones
            if len(z) and k >= 0:
                act = (z[:, 0] == side) & (z[:, 3] <= k) & (z[:, 4] > k) & (z[:, 1] <= s["px"]) & (z[:, 2] >= s["px"])
                ctx[f"{hn}_zone"] = bool(act.any())
            else:
                ctx[f"{hn}_zone"] = False
        if not any_bias:
            continue
        known_sh = sh_idx[sh_hist <= i]
        known_sl = sl_idx[sl_hist <= i]
        for tname in TARGETS:
            if tname in RR:
                tgt = s["px"] + side * RR[tname] * risk
            else:
                tgt = Z._liq_target(m, i, side, s["px"], risk, known_sh, known_sl)
                if np.isnan(tgt):
                    continue
            res = Z._sim(m, s, tgt, side, s["stop"], cost)
            if res is None:
                continue
            r, g, f, fill = res
            rs = 1 if rng.random() < 0.5 else -1
            cr = Z._sim(
                m, s, fill + rs * abs(tgt - fill), rs, fill - rs * abs(fill - s["stop"]), cost, forced=(f, fill)
            )
            rows.append(
                {
                    "inst": inst,
                    "ltf": ltf,
                    "day": pd.Timestamp(m.days[m.day_id[i]]),
                    "t_sig": int(m.tm[i]),
                    "fill_i": f,
                    "side": side,
                    "entry": s["entry"],
                    "target": tname,
                    "r": r,
                    "gross_r": g,
                    "ctrl_r": cr[0] if cr else np.nan,
                    **ctx,
                }
            )
    return pd.DataFrame(rows)


Cfg = tuple[str, str, str, str, str, str, str]


def configs() -> list[Cfg]:
    out: list[Cfg] = []
    for hn in HTF:
        for bn in BIASES:
            for zn in ZONES:
                for lt in LTF:
                    for t in TARGETS:
                        out += [(hn, bn, zn, lt, e, s, t) for e in ENTRIES for s in SESSIONS]
                        out.append((hn, bn, zn, lt, "sb", "sb", t))
    return out


def select(df: pd.DataFrame, cfg: Cfg) -> pd.DataFrame:
    hn, bn, zn, lt, e, s, t = cfg
    x = df[(df.ltf == lt) & (df.entry == e) & (df.target == t) & df[f"{hn}_{bn}"]]
    if zn == "zone":
        x = x[x[f"{hn}_zone"]]
    if s != "sb":
        ok = np.zeros(len(x), bool)
        for lo, hi in SESSIONS[s]:
            ok |= ((x.t_sig >= lo) & (x.t_sig < hi)).to_numpy()
        x = x[ok]
    return x.sort_values("fill_i").drop_duplicates(["inst", "day"], keep="first")


def run() -> dict[str, Any]:
    from engine.costs import COSTS
    from engine.data import load_m1

    rng = np.random.default_rng(70)
    parts = []
    for k, v in HD.items():
        m1 = load_m1(v, YEARS)
        htfs = {hn: Htf(bars(m1, f), f) for hn, f in HTF.items()}
        for lt in LTF:
            p = market_trades(k, lt, m1, htfs, COSTS[k].round_trip, rng)
            parts.append(p)
            print(
                k,
                lt,
                len(p),
                {hn: {bn: float((H.bias[bn] != 0).mean()) for bn in BIASES} for hn, H in htfs.items()},
                flush=True,
            )
        del m1
    df = pd.concat(parts, ignore_index=True)
    del parts
    df["year"] = df.day.dt.year
    # primary: Marko's procedure as written
    px = select(df, PRIMARY)
    prim = {
        "cfg": "|".join(PRIMARY),
        "all": stats(px.r.to_numpy()),
        "all_ctrl": float(px.ctrl_r.mean()) if len(px) else None,
        "all_gross": float(px.gross_r.mean()) if len(px) else None,
        "by_year": {int(y): stats(g.r.to_numpy()) for y, g in px.groupby("year")},
        "by_inst": {i: stats(g.r.to_numpy()) for i, g in px.groupby("inst")},
    }
    a = prim["all"]
    prim["passes"] = bool(
        a.get("n", 0) >= 100
        and a["mean_r"] > 0
        and a["p"] < 0.05
        and (a["without_top5"] or -1) > 0
        and a["mean_r"] > (prim["all_ctrl"] or 0)
        and prim["by_year"].get(2025, {}).get("mean_r", -1) > 0
    )
    cfgs = configs()
    table: list[dict[str, Any]] = []
    for cfg in cfgs:
        x = select(df, cfg)
        tr = x[x.year <= 2023]
        table.append(
            {
                "cfg": "|".join(cfg),
                "train": stats(tr.r.to_numpy()),
                "train_gross": float(tr.gross_r.mean()) if len(tr) else None,
                "train_ctrl": float(tr.ctrl_r.mean()) if len(tr) else None,
            }
        )
    p = np.array(
        [t["train"].get("p", 1.0) if t["train"].get("n", 0) >= 100 and t["train"]["mean_r"] > 0 else 1.0 for t in table]
    )
    ok = Z.bh(p, 0.10)
    surv: list[dict[str, Any]] = []
    for idx, t in enumerate(table):
        t["train_bh_pass"] = bool(ok[idx] and p[idx] < 1.0)
        if t["train_bh_pass"]:
            x = select(df, cfgs[idx])
            va = stats(x[x.year == 2024].r.to_numpy())
            t["validation_2024"] = va
            if va.get("n", 0) >= 50 and va["mean_r"] > 0 and va["p"] < 0.05:
                t["_i"] = idx
                surv.append(t)
    k = len(surv)
    for t in surv:
        x = select(df, cfgs[t.pop("_i")])
        y = x[x.year == 2025]
        te = stats(y.r.to_numpy())
        t["test_2025"] = te
        t["test_ctrl"] = float(y.ctrl_r.mean()) if len(y) else None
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
    ranked = sorted(n100, key=lambda t: t["train"]["mean_r"], reverse=True)
    by_bias = {}
    for hn in HTF:
        for bn in BIASES:
            for zn in ZONES:
                x = df[(df.target == "1r") & df[f"{hn}_{bn}"]]
                if zn == "zone":
                    x = x[x[f"{hn}_zone"]]
                tr = x[x.year <= 2023]
                by_bias[f"{hn}|{bn}|{zn}"] = {
                    "n_train": len(tr),
                    "train_net": float(tr.r.mean()) if len(tr) else None,
                    "train_gross": float(tr.gross_r.mean()) if len(tr) else None,
                    "train_ctrl": float(tr.ctrl_r.mean()) if len(tr) else None,
                }
    res = {
        "round": 70,
        "primary": prim,
        "n_configs": len(table),
        "n_configs_train_n100": len(n100),
        "n_configs_train_positive": int(sum(t["train"]["mean_r"] > 0 for t in n100)),
        "n_train_bh_pass": int(sum(t["train_bh_pass"] for t in table)),
        "n_val_survivors": k,
        "passes": [t["cfg"] for t in surv if t.get("passes")],
        "survivors": surv,
        "by_bias_1r_all_signals": by_bias,
        "top10_train_info": ranked[:10],
    }
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "report.json").write_text(json.dumps(res, indent=2, default=str))
    (OUT / "table.json").write_text(json.dumps(table, indent=1, default=str))
    return res


if __name__ == "__main__":
    r = run()
    print(json.dumps({k: v for k, v in r.items() if k not in ("survivors", "top10_train_info")}, indent=1, default=str))
    for t in r["top10_train_info"]:
        print(t["cfg"], json.dumps(t["train"]))
