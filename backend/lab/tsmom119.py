"""Krug 119: tjedni time-series momentum BTC/ETH (Liu & Tsyvinski 2021), samo poslije objave.

Tjedni ciklus na zatvaranju nedjelje (UTC). Signal = predznak povrata zadnjih 7 dana.
M1 long/flat, M2 long/short. Trošak 0,18 % po jedinici promjene pozicije.
"""

import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

from engine.stats import p_value_positive_mean

D = Path(__file__).parent / "output" / "survivor51" / "d"
OUT = Path(__file__).parent / "output" / "tsmom119"
COINS = ("BTCUSDT", "ETHUSDT")
COST = 0.0018
START, END = "2019-01-01", "2026-11-30"
ALPHA = 0.025


def weekly(sym: str) -> pd.Series:
    df = pd.read_pickle(D / f"{sym}.pkl")
    c = df["close"].copy()
    c.index = c.index.tz_localize(None)
    w = c.resample("W-SUN").last().dropna()
    return w


def run(sym: str, mode: str) -> pd.DataFrame:
    return rule(weekly(sym), mode).loc[START:END].dropna()


def rule(w: pd.Series, mode: str) -> pd.DataFrame:
    r = w.pct_change()
    sig = np.sign(r)  # na zatvaranju tjedna t
    pos = sig.clip(lower=0) if mode == "M1" else sig
    pos = pos.shift(1)  # drži tjedan t+1
    turn = pos.diff().abs().fillna(pos.abs())
    net = pos * r - COST * turn
    return pd.DataFrame({"r": r, "pos": pos, "net": net})


def sharpe(x: pd.Series) -> float:
    return float(x.mean() / x.std() * np.sqrt(52)) if x.std() > 0 else 0.0


def control(frames: dict, n_iter: int = 1000, seed: int = 119) -> np.ndarray:
    rng = np.random.default_rng(seed)
    out = []
    for _ in range(n_iter):
        means = []
        for df in frames.values():
            frac = (df["pos"] != 0).mean()
            if (df["pos"] < 0).any():
                p = rng.choice([1.0, -1.0], size=len(df), p=[(df["pos"] > 0).mean(), (df["pos"] < 0).mean()])
            else:
                p = (rng.random(len(df)) < frac).astype(float)
            ps = pd.Series(p, index=df.index)
            turn = ps.diff().abs().fillna(ps.abs())
            means.append(ps * df["r"] - COST * turn)
        out.append(pd.concat(means, axis=1).mean(axis=1).mean())
    return np.array(out)


def evaluate(mode: str) -> dict:
    frames = {s: run(s, mode) for s in COINS}
    port = pd.concat({s: f["net"] for s, f in frames.items()}, axis=1).dropna().mean(axis=1)
    bh = pd.concat({s: f["r"] for s, f in frames.items()}, axis=1).dropna().mean(axis=1)
    half = len(port) // 2
    years = port.groupby(port.index.year).sum()
    ctrl = control(frames)
    res = {
        "n_weeks": len(port),
        "mean_pct": round(port.mean() * 100, 3),
        "p": round(p_value_positive_mean(port.values), 4),
        "coins": {s: round(f["net"].mean() * 100, 3) for s, f in frames.items()},
        "halves": [round(port.iloc[:half].mean() * 100, 3), round(port.iloc[half:].mean() * 100, 3)],
        "years": {int(y): round(v * 100, 1) for y, v in years.items()},
        "sharpe": round(sharpe(port), 2),
        "sharpe_bh": round(sharpe(bh), 2),
        "exposure": round(float(np.mean([(f["pos"] != 0).mean() for f in frames.values()])), 2),
        "ctrl_p95_pct": round(float(np.percentile(ctrl, 95)) * 100, 3),
        "ctrl_mean_pct": round(float(ctrl.mean()) * 100, 3),
        "maxdd_pct": round(float(((1 + port).cumprod() / (1 + port).cumprod().cummax() - 1).min()) * 100, 1),
    }
    checks = {
        "mean>0": res["mean_pct"] > 0,
        "p<alpha": res["p"] < ALPHA,
        "coins>0": all(v > 0 for v in res["coins"].values()),
        "halves>0": all(v > 0 for v in res["halves"]),
        "years>=5": sum(v > 0 for v in res["years"].values()) >= 5,
        "sharpe>bh": res["sharpe"] > res["sharpe_bh"] if mode == "M1" else True,
        "above_ctrl95": res["mean_pct"] > res["ctrl_p95_pct"],
    }
    res["checks"] = {k: bool(v) for k, v in checks.items()}
    res["pass"] = bool(all(checks.values()))
    return res


def main() -> None:
    rep = {m: evaluate(m) for m in ("M1", "M2")}
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "report.json").write_text(json.dumps(rep, indent=1))
    json.dump(rep, sys.stdout, indent=1)


if __name__ == "__main__":
    main()
