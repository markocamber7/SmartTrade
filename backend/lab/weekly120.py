"""Krug 120: tjedno pravilo kruga 119 na indeksima, forexu i zlatu (FRED + PAXG Binance)."""

import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

from engine.stats import p_value_positive_mean
from lab.rsi81 import read
from lab.tsmom73 import FX

OUT = Path(__file__).parent / "output" / "weekly120"
START, END = "2000-01-01", "2026-11-30"
ALPHA = 0.05 / 3
IDX = {
    "NDX": ("fred81", "NASDAQ100"),
    "SPX": ("fred81", "SP500"),
    "DJIA": ("fred81", "DJIA"),
    "N225": ("fred92", "NIKKEI225"),
    **{c: ("fred100", f"NASDAQNQ{c}LC") for c in ("DE", "GB", "FR", "HK", "AU", "CA", "CH", "KR")},
}


def rule(w: pd.Series, mode: str, cost: float) -> pd.DataFrame:
    r = w.pct_change()
    sig = np.sign(r)
    pos = (sig.clip(lower=0) if mode == "M1" else sig).shift(1)
    turn = pos.diff().abs().fillna(pos.abs())
    return pd.DataFrame({"r": r, "pos": pos, "net": pos * r - cost * turn}).loc[START:END].dropna()


def control(frames: dict, cost: float, sym: bool, n_iter: int = 1000, seed: int = 120) -> np.ndarray:
    rng = np.random.default_rng(seed)
    out = []
    for _ in range(n_iter):
        cols = []
        for df in frames.values():
            if sym:
                p = rng.choice([1.0, -1.0], size=len(df))
            else:
                p = (rng.random(len(df)) < (df["pos"] > 0).mean()).astype(float)
            ps = pd.Series(p, index=df.index)
            cols.append(ps * df["r"] - cost * ps.diff().abs().fillna(ps.abs()))
        out.append(pd.concat(cols, axis=1).mean(axis=1).mean())
    return np.array(out)


def sharpe(x: pd.Series) -> float:
    return float(x.mean() / x.std() * np.sqrt(52)) if x.std() > 0 else 0.0


def group(series: dict, mode: str, cost: float, swap_week: float = 0.0) -> dict:
    frames = {k: rule(w, mode, cost) for k, w in series.items()}
    port = pd.concat({k: f["net"] for k, f in frames.items()}, axis=1).mean(axis=1).dropna()
    bh = pd.concat({k: f["r"] for k, f in frames.items()}, axis=1).mean(axis=1).dropna()
    half = len(port) // 2
    years = port.groupby(port.index.year).sum()
    ctrl = control(frames, cost, mode == "M2")
    swap = pd.concat({k: f["net"] - swap_week * f["pos"].abs() for k, f in frames.items()}, axis=1).mean(axis=1)
    per = {k: round(f["net"].mean() * 100, 3) for k, f in frames.items()}
    res = {
        "n_weeks": len(port),
        "mean_pct": round(port.mean() * 100, 4),
        "p": round(p_value_positive_mean(port.values), 4),
        "markets": per,
        "halves": [round(port.iloc[:half].mean() * 100, 4), round(port.iloc[half:].mean() * 100, 4)],
        "years_pos": f"{int((years > 0).sum())}/{len(years)}",
        "sharpe": round(sharpe(port), 2),
        "sharpe_bh": round(sharpe(bh), 2),
        "ctrl_p95_pct": round(float(np.percentile(ctrl, 95)) * 100, 4),
        "mean_with_cfd_swap_pct": round(swap.mean() * 100, 4),
    }
    checks = {
        "mean>0": res["mean_pct"] > 0,
        "p<alpha": res["p"] < ALPHA,
        "markets60": np.mean([v > 0 for v in per.values()]) >= 0.6,
        "halves>0": all(v > 0 for v in res["halves"]),
        "years60": (years > 0).mean() >= 0.6,
        "above_ctrl95": res["mean_pct"] > res["ctrl_p95_pct"],
        "sharpe>bh": res["sharpe"] > res["sharpe_bh"] if mode == "M1" else True,
    }
    res["checks"] = {k: bool(v) for k, v in checks.items()}
    res["pass"] = bool(all(checks.values()))
    return res


def main(scratch: str) -> None:
    sp = Path(scratch)
    idx = {k: read(sp / d, sid).resample("W-FRI").last().dropna() for k, (d, sid) in IDX.items()}
    fx = {}
    for cur, (sid, inv) in FX.items():
        s = read(sp / "fred73", sid)
        fx[cur] = (1 / s if inv else s).resample("W-FRI").last().dropna()
    k = json.loads((Path(__file__).parent / "output" / "cot115" / "PAXGUSDT_1d.json").read_text())
    g = pd.Series([float(x[4]) for x in k], index=pd.to_datetime([x[0] for x in k], unit="ms"))
    gold = {"PAXG": g.resample("W-SUN").last().dropna()}
    rep = {
        "indices_M1": group(idx, "M1", 0.0003, swap_week=0.0014),
        "fx_M2": group(fx, "M2", 0.0002),
        "gold_M1": group(gold, "M1", 0.001),
        "info_fx_M1_longbase": group(fx, "M1", 0.0002),
    }
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "report.json").write_text(json.dumps(rep, indent=1))
    json.dump(rep, sys.stdout, indent=1)


if __name__ == "__main__":
    main(sys.argv[1])
