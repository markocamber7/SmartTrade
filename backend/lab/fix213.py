"""Krug 213: reversal after the London 4pm WMR fix (FX) and the gold PM fix, OANDA M5 2005-2026.

PYTHONPATH=. python -m lab.fix213 <dir with <SYM>_m5.csv>
"""

from __future__ import annotations

import json
import math
import sys
from pathlib import Path

import numpy as np
import pandas as pd

O = Path(__file__).parent / "output"
PIP = 1e-4
FX_COST = {"EURUSD": 1.8, "GBPUSD": 2.4, "AUDUSD": 2.2, "NZDUSD": 2.6, "USDCHF": 2.6, "USDCAD": 2.6}
GOLD_COST = 0.55
A, MID, PUB, B = (pd.Timestamp(x) for x in ("2005-01-01", "2016-01-01", "2018-01-01", "2026-12-01"))


def load(d: Path, sym: str) -> pd.DataFrame:
    raw = pd.read_csv(d / f"{sym}_m5.csv")
    ts = pd.DatetimeIndex(pd.to_datetime(raw.pop("time"), unit="s", utc=True))
    m = raw.set_index(ts.tz_convert("Europe/London").tz_localize(None))
    m = m[~m.index.duplicated()].sort_index()
    return m[(m.index >= A) & (m.index < B) & (m.index.weekday < 5)]


def legs(m: pd.DataFrame, pre_h: int, fix_h: int) -> pd.DataFrame:
    day = m.index.normalize()
    hm = m.index.hour * 60 + m.index.minute

    def at(col: str, minute: int) -> pd.Series:
        return m[col].where(hm == minute).groupby(day).first()

    return pd.DataFrame({
        "p0": at("open", pre_h * 60), "p1": at("close", fix_h * 60 - 5),
        "q0": at("open", fix_h * 60), "q1": at("close", fix_h * 60 + 55),
    }).dropna()


def p1(x: np.ndarray) -> float:
    z = x.mean() / (x.std(ddof=1) / math.sqrt(len(x)))
    return 0.5 * math.erfc(z / math.sqrt(2))


def summary(df: pd.DataFrame, nmin: int, k: int, need_inst: bool) -> dict:
    r = df["net"].to_numpy()
    per = {s: round(float(g.mean() * 100), 5) for s, g in df.groupby("sym")["net"]}
    row = {
        "n": len(r), "mean_pct": round(float(r.mean() * 100), 5), "p": round(p1(r), 6),
        "bruto_pct": round(float(df["gross"].mean() * 100), 5),
        "h1_pct": round(float(df[df.index < MID]["net"].mean() * 100), 5),
        "h2_pct": round(float(df[df.index >= MID]["net"].mean() * 100), 5),
        "post2018_pct": round(float(df[df.index >= PUB]["net"].mean() * 100), 5),
        "po_instrumentu_pct": per,
        "po_godini_bruto_pct": {int(y): round(float(g.mean() * 100), 4) for y, g in df.groupby(df.index.year)["gross"]},
    }
    row["prolaz"] = bool(
        row["n"] >= nmin and row["mean_pct"] > 0 and row["p"] < 0.05 / k and row["h1_pct"] > 0 and row["h2_pct"] > 0
        and row["post2018_pct"] > 0 and (not need_inst or sum(v > 0 for v in per.values()) >= 4)
    )
    return row


def main() -> None:
    d = Path(sys.argv[1])
    rows = []
    for sym, c in FX_COST.items():
        m = load(d, sym)
        lg = legs(m, 15, 16)
        sgn = -np.sign(lg["p1"] - lg["p0"])
        gross = sgn * (lg["q1"] / lg["q0"] - 1)
        net = gross - c * PIP / lg["q0"]
        bdays = lg.index.to_series()
        last = bdays.groupby([bdays.index.year, bdays.index.month]).transform("max") == bdays
        f = pd.DataFrame({"gross": gross, "net": net, "sym": sym, "me": last})[sgn != 0]
        rows.append(f)
    fx = pd.concat(rows).sort_index()
    g = load(d, "XAUUSD")
    lg = legs(g, 14, 15)
    sgn = -np.sign(lg["p1"] - lg["p0"])
    gold = pd.DataFrame({"gross": sgn * (lg["q1"] / lg["q0"] - 1), "sym": "XAUUSD"})
    gold["net"] = gold["gross"] - GOLD_COST / lg["q0"]
    gold = gold[sgn != 0]
    res = {
        "F1": summary(fx[fx["me"]], 500, 3, True),
        "F2": summary(fx, 1000, 3, True),
        "P": summary(gold, 1000, 3, False),
    }
    for k, v in res.items():
        print(k, json.dumps({x: y for x, y in v.items() if x != "po_godini_bruto_pct"}), flush=True)
    (O / "fix213.json").write_text(json.dumps(res, indent=1))


if __name__ == "__main__":
    main()
