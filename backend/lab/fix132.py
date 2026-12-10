"""Krug 132: preokret nakon londonskog fiksinga (FX 16:00, zlato 15:00)."""

import json
from pathlib import Path

import pandas as pd

from engine.costs import COSTS
from engine.data import load_m1
from lab.ict64 import YEARS
from lab.orb49 import stats

OUT = Path(__file__).parent / "output" / "fix132"
TZ = "Europe/London"
RULES = {
    "F1": (("EURUSD", "GBPUSD"), "15:30", "15:59", "16:01", "17:00"),
    "F2": (("XAUUSD",), "14:30", "14:59", "15:01", "16:00"),
}


def trades(m1: pd.DataFrame, sym: str, a: str, b: str, e: str, x: str) -> list[dict]:
    c = m1["close"].copy()
    c.index = c.index.tz_convert(TZ)
    o = m1["open"].copy()
    o.index = o.index.tz_convert(TZ)
    cost = COSTS[sym].round_trip
    rows = []
    for day, g in c.groupby(c.index.date):
        if pd.Timestamp(day).weekday() >= 5:
            continue
        gd = g.index

        def at(hhmm: str, s=g, gd=gd, day=day):
            t = pd.Timestamp(f"{day} {hhmm}", tz=TZ)
            v = s[(gd >= t) & (gd < t + pd.Timedelta(minutes=1))]
            return float(v.iloc[0]) if len(v) else None

        pa, pb, px = at(a), at(b), at(x)
        go = o[
            (o.index >= pd.Timestamp(f"{day} {e}", tz=TZ))
            & (o.index < pd.Timestamp(f"{day} {e}", tz=TZ) + pd.Timedelta(minutes=1))
        ]
        if None in (pa, pb, px) or go.empty:
            continue
        move = pb / pa - 1
        if abs(move) < 0.0005:
            continue
        side = -1 if move > 0 else 1
        pe = float(go.iloc[0])
        rows.append(
            {
                "sym": sym,
                "day": pd.Timestamp(day),
                "net": (side * (px - pe) - cost) / pe * 100,
                "gross": side * (px - pe) / pe * 100,
            }
        )
    return rows


def main() -> None:
    rep = {}
    for rule, (syms, a, b, e, x) in RULES.items():
        rows = []
        for s in syms:
            rows += trades(load_m1(s, YEARS), s, a, b, e, x)
        d = pd.DataFrame(rows).sort_values("day")
        r = d["net"].to_numpy()
        s = stats(r)
        h = len(r) // 2
        yrs = d.groupby(d.day.dt.year)["net"].mean()
        s.update(
            gross=float(d.gross.mean()),
            markets={k: float(v) for k, v in d.groupby("sym")["net"].mean().items()},
            halves=[float(r[:h].mean()), float(r[h:].mean())],
            years={int(k): round(v, 4) for k, v in yrs.items()},
        )
        s["checks"] = {
            "n>=200": s["n"] >= 200,
            "mean>0": s["mean_r"] > 0,
            "p<0.025": s["p"] < 0.025,
            "markets>0": all(v > 0 for v in s["markets"].values()),
            "halves>0": min(s["halves"]) > 0,
            "years3of4": int((yrs > 0).sum()) >= 3,
        }
        s["checks"] = {k: bool(v) for k, v in s["checks"].items()}
        s["pass"] = all(s["checks"].values())
        rep[rule] = s
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "report.json").write_text(json.dumps(rep, indent=1))
    print(json.dumps(rep, indent=1))


if __name__ == "__main__":
    main()
