"""Krug 123: Breedon & Ranaldo (2013) unutardnevna sezonalnost FX-a (EURUSD, GBPUSD; XAUUSD info)."""

import json
from pathlib import Path

import pandas as pd

from engine.costs import COSTS
from engine.data import load_m1
from lab.ict64 import YEARS
from lab.orb49 import stats

OUT = Path(__file__).parent / "output" / "fxhours123"
RULES = {"R1": ("Europe/London", "08:00", "12:00", -1), "R2": ("America/New_York", "09:00", "16:00", 1)}
SYMS = {"EURUSD": "EURUSD", "GBPUSD": "GBPUSD", "XAUUSD": "XAUUSD"}


def day_trades(m1: pd.DataFrame, tz: str, t0: str, t1: str, side: int, cost: float) -> pd.DataFrame:
    loc = m1["close"].copy()
    loc.index = loc.index.tz_convert(tz)
    rows = []
    for day, g in loc.groupby(loc.index.date):
        if pd.Timestamp(day).weekday() >= 5:
            continue
        start = pd.Timestamp(f"{day} {t0}", tz=tz)
        end = pd.Timestamp(f"{day} {t1}", tz=tz)
        ent = g[(g.index >= start) & (g.index < start + pd.Timedelta(minutes=5))]
        ex = g[(g.index >= end - pd.Timedelta(minutes=5)) & (g.index < end)]
        if ent.empty or ex.empty:
            continue
        p0, p1 = float(ent.iloc[0]), float(ex.iloc[-1])
        gross = side * (p1 - p0) / p0
        rows.append({"day": pd.Timestamp(day), "gross": gross, "net": gross - cost / p0})
    return pd.DataFrame(rows)


def main() -> None:
    rep = {}
    for rule, (tz, t0, t1, side) in RULES.items():
        parts = {}
        for k, v in SYMS.items():
            parts[k] = day_trades(load_m1(v, YEARS), tz, t0, t1, side, COSTS[k].round_trip)
            parts[k]["sym"] = k
        d = pd.concat([parts["EURUSD"], parts["GBPUSD"]]).sort_values("day")
        r = d["net"].to_numpy() * 100
        s = stats(r)
        h = len(r) // 2
        years = d.groupby(d.day.dt.year)["net"].mean()
        s.update(
            gross_pct=float(d["gross"].mean() * 100),
            pairs={k: float(parts[k]["net"].mean() * 100) for k in ("EURUSD", "GBPUSD")},
            pairs_gross={k: float(parts[k]["gross"].mean() * 100) for k in ("EURUSD", "GBPUSD")},
            halves=[float(r[:h].mean()), float(r[h:].mean())],
            years={int(y): round(v * 100, 4) for y, v in years.items()},
            info_xau={
                "net": float(parts["XAUUSD"]["net"].mean() * 100),
                "gross": float(parts["XAUUSD"]["gross"].mean() * 100),
            },
        )
        checks = {
            "mean>0": s["mean_r"] > 0,
            "p<0.025": s["p"] < 0.025,
            "pairs>0": all(v > 0 for v in s["pairs"].values()),
            "halves>0": min(s["halves"]) > 0,
            "years3of4": (years > 0).sum() >= 3,
        }
        s["checks"] = {k: bool(v) for k, v in checks.items()}
        s["pass"] = bool(all(checks.values()))
        rep[rule] = s
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "report.json").write_text(json.dumps(rep, indent=1))
    print(json.dumps(rep, indent=1))


if __name__ == "__main__":
    main()
