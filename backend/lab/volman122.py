"""Krug 122: volatility-managed indeksi (Moreira i Muir 2017), test nakon objave."""

import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

from lab.rsi81 import read

OUT = Path(__file__).parent / "output" / "volman122"
MKT = {
    "NDX": ("fred81", "NASDAQ100"),
    "N225": ("fred92", "NIKKEI225"),
    **{c: ("fred100", f"NASDAQNQ{c}LC") for c in ("DE", "GB", "FR", "HK", "AU", "CA", "CH", "KR")},
}
TEST0, TEST1 = "2017-08-01", "2026-11-30"
COST = 0.0003


def managed(px: pd.Series) -> pd.DataFrame:
    r = px.pct_change().dropna()
    rv = r.rolling(21).std()
    tgt = r.expanding(252).std()
    me = r.groupby(r.index.to_period("M")).apply(lambda x: x.index[-1])
    w_at = (tgt / rv).clip(0, 2).reindex(me.values)  # weight decided on the month's last day
    mret = (1 + r).groupby(r.index.to_period("M")).prod() - 1
    w = pd.Series(w_at.values, index=me.index).shift(1)  # applied to the next month
    turn = w.diff().abs().fillna(w.abs())
    df = pd.DataFrame({"bh": mret, "w": w, "vm": w * mret - COST * turn}).dropna()
    df.index = df.index.to_timestamp()
    return df


def sharpe(x) -> float:
    x = np.asarray(x)
    return float(x.mean() / x.std(ddof=1) * np.sqrt(12)) if x.std(ddof=1) > 0 else 0.0


def maxdd(x: pd.Series) -> float:
    e = (1 + x).cumprod()
    return float((e / e.cummax() - 1).min())


def boot_p(vm: np.ndarray, bh: np.ndarray, n: int = 2000, block: int = 12, seed: int = 122) -> float:
    rng = np.random.default_rng(seed)
    T = len(vm)
    obs = sharpe(vm) - sharpe(bh)
    d = []
    for _ in range(n):
        idx = np.concatenate([np.arange(s, s + block) % T for s in rng.integers(0, T, T // block + 1)])[:T]
        d.append(sharpe(vm[idx]) - sharpe(bh[idx]) - obs)
    return float((np.array(d) >= obs).mean())


def main(scratch: str) -> None:
    sp = Path(scratch)
    per, cols_vm, cols_bh, pre = {}, {}, {}, {}
    for k, (d, sid) in MKT.items():
        df = managed(read(sp / d, sid))
        t = df.loc[TEST0:TEST1]
        p0 = df.loc[: "2017-07-31"]
        per[k] = round(sharpe(t.vm) - sharpe(t.bh), 3)
        pre[k] = round(sharpe(p0.vm) - sharpe(p0.bh), 3) if len(p0) > 24 else None
        cols_vm[k], cols_bh[k] = t.vm, t.bh
    vm = pd.concat(cols_vm, axis=1).mean(axis=1)
    bh = pd.concat(cols_bh, axis=1).mean(axis=1)
    h = len(vm) // 2
    rep = {
        "months": len(vm),
        "sharpe_vm": round(sharpe(vm), 3),
        "sharpe_bh": round(sharpe(bh), 3),
        "diff": round(sharpe(vm) - sharpe(bh), 3),
        "p": boot_p(vm.values, bh.values),
        "markets": per,
        "halves": [
            round(sharpe(vm.iloc[:h]) - sharpe(bh.iloc[:h]), 3),
            round(sharpe(vm.iloc[h:]) - sharpe(bh.iloc[h:]), 3),
        ],
        "maxdd_vm": round(maxdd(vm), 3),
        "maxdd_bh": round(maxdd(bh), 3),
        "ann_vm_pct": round(vm.mean() * 1200, 2),
        "ann_bh_pct": round(bh.mean() * 1200, 2),
        "info_pre_publication": pre,
    }
    checks = {
        "diff>0": rep["diff"] > 0,
        "p<0.05": rep["p"] < 0.05,
        "markets60": np.mean([v > 0 for v in per.values()]) >= 0.6,
        "halves>0": min(rep["halves"]) > 0,
        "dd_better": rep["maxdd_vm"] > rep["maxdd_bh"],
    }
    rep["checks"] = {k: bool(v) for k, v in checks.items()}
    rep["pass"] = bool(all(checks.values()))
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "report.json").write_text(json.dumps(rep, indent=1))
    print(json.dumps(rep, indent=1))


if __name__ == "__main__":
    main(sys.argv[1])
