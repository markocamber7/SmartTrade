"""Round 83: ICT zoo, ORB, CRT/IRL/Judas/SMT filters and Marko's procedure only on RSI(2) days, long only.

Pre-registered in docs/EXPERIMENTS.md. PYTHONPATH=. python -m lab.combo83 <fred81_dir>
"""

from __future__ import annotations

import json
import math
import sys
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from lab import bias79 as B
from lab import ict66 as Z
from lab import ict70 as M
from lab import orb77 as O
from lab.ict64 import YEARS
from lab.ict68 import bars
from lab.orb49 import stats
from lab.rsi81 import read
from lab.rsi81 import trades as rsi_trades

OUT = Path(__file__).resolve().parent / "output" / "combo83"
INST = {"US500": ("SPXUSD", "SP500"), "US100": ("NSXUSD", "NASDAQ100")}
EXTRA = ("", "crt_d", "crt_h4", "irl_h4", "judas", "smt_d")


def r2_days(c: pd.Series) -> set:
    """NY dates on which the round-81 rule holds a position: signal close < d <= exit close."""
    tr = rsi_trades(c, 10, False)
    idx = c.index
    out = set()
    for _, t in tr.iterrows():
        a, b = idx.searchsorted(t.t_in, side="right"), idx.searchsorted(t.t_out, side="right")
        out.update(d.date() for d in idx[a:b])
    return out


def _date(v) -> Any:  # noqa: ANN401
    return pd.Timestamp(v).date()


def diff_p(a: np.ndarray, b: np.ndarray) -> float:
    """One-sided p that mean(a) > mean(b), Welch normal approximation."""
    if len(a) < 2 or len(b) < 2:
        return 1.0
    se = math.sqrt(a.var(ddof=1) / len(a) + b.var(ddof=1) / len(b))
    if se == 0:
        return 1.0
    z = (a.mean() - b.mean()) / se
    return 0.5 * math.erfc(z / math.sqrt(2))


def first_per_day(x: pd.DataFrame, order: str = "fill_i") -> pd.DataFrame:
    return x.sort_values(order).drop_duplicates(["inst", "day"], keep="first")


def collect(d81: Path) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame, dict[str, set]]:
    from engine.costs import COSTS
    from engine.data import load_m1

    rng = np.random.default_rng(83)
    r2 = {k: r2_days(read(d81, fred)) for k, (_, fred) in INST.items()}
    allb, m1s = {}, {}
    for k, (hd, _) in INST.items():
        m1 = load_m1(hd, YEARS)
        m1s[k] = m1
        allb[k] = {tf: bars(m1, f) for tf, (f, _) in B.FRAMES.items()}
        allb[k]["h4"], allb[k]["d"] = bars(m1, "4h"), bars(m1, "1D")
    dd = {k: B.daily(v["h1"]) for k, v in allb.items()}
    ict, orb, mk = [], [], []
    for k in INST:
        cost = COSTS[k].round_trip
        x, _ = B.market(k, allb[k], dd, cost, rng)
        ict.append(x)
        o = O.trades(m1s[k], cost, k)
        orb.append(o[(o["stop"] == "opp") & (o.tgt == 2)])
        htfs = {hn: M.Htf(bars(m1s[k], f), f) for hn, f in M.HTF.items()}
        mk.append(M.market_trades(k, "m5", m1s[k], htfs, cost, rng))
        print(k, len(x), len(orb[-1]), len(mk[-1]), "R2 days", len(r2[k]), flush=True)
    out = []
    for df in (pd.concat(ict, ignore_index=True), pd.concat(orb, ignore_index=True), pd.concat(mk, ignore_index=True)):
        df["day"] = df["day"].map(_date)
        df["r2"] = [d in r2[i] for i, d in zip(df.inst, df.day, strict=True)]
        df["year"] = [d.year for d in df.day]
        out.append(df)
    return out[0], out[1], out[2], r2


def configs(ict: pd.DataFrame, orb: pd.DataFrame, mk: pd.DataFrame) -> list[tuple[str, pd.DataFrame, pd.DataFrame]]:
    """(name, long trades on R2 days, same config long trades outside R2 days)."""
    res = []
    ict = ict[ict.side == 1]
    for tf in B.FRAMES:
        for e in (*Z.ENTRIES, "sb"):
            for s, win in ({"sb": None} if e == "sb" else Z.SESSIONS).items():
                x = ict[(ict.tf == tf) & (ict.entry == e)]
                if win is not None:
                    x = x[(x.t_sig >= win[0]) & (x.t_sig < win[1])]
                for f in EXTRA:
                    y = x[x["b_" + f]] if f else x
                    res.append((f"C1|{tf}|{e}|{s}|R2{'+' + f if f else ''}", first_per_day(y[y.r2]),
                                first_per_day(y[~y.r2])))  # fmt: skip
    orb = orb[orb.side == 1]
    for L in O.ORBS:
        for e in O.ENTRIES:
            x = orb[(orb.orb == L) & (orb.entry == e)]
            res.append((f"C2|orb{L}|{e}|R2", x[x.r2], x[~x.r2]))
    mk = mk[mk.side == 1]
    for tgt in ("1r", "2r"):
        cfg = (*M.PRIMARY[:-1], tgt)
        x = M.select(mk, cfg)
        res.append((f"C3|marko|{tgt}|R2", x[x.r2], x[~x.r2]))
    return res


def run(d81: Path) -> dict[str, Any]:
    ict, orb, mk, r2 = collect(d81)
    rows = []
    for name, x, y in configs(ict, orb, mk):
        st = stats(x.r.to_numpy())
        rows.append({
            "cfg": name, "r2": st, "non_r2": stats(y.r.to_numpy()),
            "ctrl": float(x.ctrl_r.mean()) if "ctrl_r" in x and len(x) else None,
            "gross": float(x.gross_r.mean()) if len(x) else None,
            "halves": [float(x[x.year <= 2023].r.mean()) if (x.year <= 2023).any() else None,
                       float(x[x.year >= 2024].r.mean()) if (x.year >= 2024).any() else None],
            "diff_p": diff_p(x.r.to_numpy(), y.r.to_numpy()),
        })  # fmt: skip
    p = np.array([t["r2"]["p"] if t["r2"].get("n", 0) >= 50 and t["r2"]["mean_r"] > 0 else 1.0 for t in rows])
    ok = Z.bh(p, 0.10)
    for i, t in enumerate(rows):
        s = t["r2"]
        t["bh"] = bool(ok[i] and p[i] < 1.0)
        t["passes"] = bool(
            t["bh"]
            and all(h is not None and h > 0 for h in t["halves"])
            and (s["without_top5"] or -1) > 0
            and (t["ctrl"] is None or s["mean_r"] > t["ctrl"])
            and t["diff_p"] < 0.05
            and (s["pf"] or 0) <= 2
            and s["win"] <= 0.7
        )
    n50 = [t for t in rows if t["r2"].get("n", 0) >= 50]
    # pooled view: every first long ICT signal per day, R2 vs not (informative)
    il = first_per_day(ict[(ict.side == 1) & (ict.tf == "m15")])
    res = {
        "round": 83,
        "K": len(rows),
        "r2_days": {k: len(v) for k, v in r2.items()},
        "n_cfg_n50": len(n50),
        "n_cfg_positive": int(sum(t["r2"]["mean_r"] > 0 for t in n50)),
        "n_bh": int(sum(t["bh"] for t in rows)),
        "passes": [t["cfg"] for t in rows if t["passes"]],
        "pooled_m15_first_long": {"r2": stats(il[il.r2].r.to_numpy()), "non_r2": stats(il[~il.r2].r.to_numpy()),
                                  "gross_r2": float(il[il.r2].gross_r.mean()),
                                  "gross_non_r2": float(il[~il.r2].gross_r.mean())},
        "orb_marko": [t for t in rows if not t["cfg"].startswith("C1")],
        "top15": sorted(n50, key=lambda t: -t["r2"]["mean_r"])[:15],
    }  # fmt: skip
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "report.json").write_text(json.dumps(res, indent=1, default=str))
    (OUT / "table.json").write_text(json.dumps(rows, default=str))
    return res


if __name__ == "__main__":
    r = run(Path(sys.argv[1]))
    print(json.dumps({k: r[k] for k in ("K", "r2_days", "n_cfg_n50", "n_cfg_positive", "n_bh", "passes")}))
    print(json.dumps(r["pooled_m15_first_long"], default=str))
    for t in r["orb_marko"]:
        print(t["cfg"], t["r2"].get("n"), t["r2"].get("mean_r"), "non", t["non_r2"].get("n"), t["non_r2"].get("mean_r"))
    for t in r["top15"][:8]:
        print(t["cfg"], json.dumps(t["r2"])[:160], t["diff_p"])
