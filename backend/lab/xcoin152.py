"""Krug 152: dnevni kripto prolazi (138 + 139) na drugim coinovima, svemir bez preživljavanja (krug 51).

PYTHONPATH=. python -m lab.xcoin152  → lab/output/xcoin152.json
"""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd

from engine.stats import benjamini_hochberg, p_value_positive_mean
from lab import hunt as H
from lab import hunt139 as L
from lab.hunt138 import COINS, trade_list
from lab.survivor51 import universe

O = Path(__file__).parent / "output"
DATA = O / "survivor51" / "d"
COST = 0.0018
EXCL = {f"{c}USDT" for c in COINS}
PERIODS = {"test": ("2023-01-01", "2026-12-01", "2022-01-01"), "rano": ("2019-01-01", "2023-01-01", "2018-01-01")}


def rules() -> list[dict]:
    out = []
    for rnd, gram in ((138, "138"), (139, "139")):
        for r in json.loads((O / f"hunt{rnd}" / "kripto.json").read_text()):
            if r["result"]["verdict"] in ("prošao", "sumnja na grešku"):
                out.append(
                    {
                        "key": f"{rnd}-{r['id']}",
                        "idea": r["idea"],
                        "text": r["text"],
                        "gram": gram,
                        "hunt_test": r["result"]["test"],
                    }
                )
    return out


def run_period(data: dict, uni: pd.DataFrame, rule: dict, lo: str, hi: str, warm: str) -> list[tuple]:
    sigfn = L.signals if rule["gram"] == "139" else H.signals
    a, b, w = (pd.Timestamp(x, tz="UTC") for x in (lo, hi, warm))
    out = []
    for sym, df in data.items():
        if sym not in uni.columns:
            continue
        u = uni[sym]
        live = u[(u.index >= a) & (u.index < b)]
        if not live.any():
            continue
        d = df[df.index >= w]
        if len(d) < 30:
            continue
        sig = sigfn(d, rule["idea"])
        for t in trade_list(d, rule["idea"], COST, 0.0, sig):
            ts = t["signal_ts"]
            if a <= ts < b and bool(u.get(ts, False)):
                out.append((ts, t["net_r"], sym))
    return out


def monthly_p(tr: list[tuple]) -> tuple[float | None, int]:
    if not tr:
        return None, 0
    s = pd.Series([r for _, r, _ in tr], index=pd.DatetimeIndex([ts for ts, _, _ in tr]))
    m = s.groupby(s.index.tz_localize(None).to_period("M")).mean().to_numpy()
    return (float(p_value_positive_mean(m)) if len(m) > 2 else None), len(m)


def main() -> None:
    data = {
        f.stem: pd.read_pickle(f)[["open", "high", "low", "close", "qvol"]].astype(float)
        for f in sorted(DATA.glob("*.pkl"))
    }
    data = {k: v for k, v in data.items() if len(v)}
    uni = universe(data)
    data = {k: v[["open", "high", "low", "close"]] for k, v in data.items() if k not in EXCL}
    rs = rules()
    res = []
    for i, rule in enumerate(rs):
        row = {"key": rule["key"], "text": rule["text"], "hunt_test_mean_r": rule["hunt_test"]["mean_r"]}
        for name, (lo, hi, warm) in PERIODS.items():
            tr = run_period(data, uni, rule, lo, hi, warm)
            r = np.array([x for _, x, _ in tr])
            p, months = monthly_p(tr)
            row[name] = {
                "n": len(r),
                "mean_r": float(r.mean()) if len(r) else None,
                "p_monthly": p,
                "months": months,
                "coins": len({s for _, _, s in tr}),
                "win": float((r > 0).mean()) if len(r) else None,
            }
        res.append(row)
        print(i + 1, rule["key"], row["test"], flush=True)
    pv = np.array([r["test"]["p_monthly"] if r["test"]["p_monthly"] is not None else 1.0 for r in res])
    mask = benjamini_hochberg(pv, 0.05)[0]
    for r, m in zip(res, mask, strict=True):
        t = r["test"]
        r["passes"] = bool(m) and t["n"] >= 100 and (t["mean_r"] or 0) > 0
    summ = {
        "rules": len(res),
        "passes": sum(r["passes"] for r in res),
        "test_mean_pos": sum((r["test"]["mean_r"] or 0) > 0 for r in res),
        "rano_mean_pos": sum((r["rano"]["mean_r"] or 0) > 0 for r in res),
    }
    print(summ)
    (O / "xcoin152.json").write_text(json.dumps({"summary": summ, "rules": res}, indent=1, default=float))


if __name__ == "__main__":
    main()
