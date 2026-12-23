"""Krug 193: order flow, footprint i likvidnost na PAXGUSDT i EURUSDT (stvarni taker volumen), M15 i H1.

PYTHONPATH=. python -m lab.of193  → lab/output/of193.json
"""

from __future__ import annotations

import json
import random
from pathlib import Path

import numpy as np
import pandas as pd

from engine.stats import p_value_positive_mean

O = Path(__file__).parent / "output"
D = O / "of193"
SYMS = {"PAXGUSDT": (0.00025, 0.0005), "EURUSDT": (0.00016, 0.0002)}  # trošak, footprint razred
TRAIN_END = pd.Timestamp("2024-01-01", tz="UTC")
TEST_END = pd.Timestamp("2026-12-01", tz="UTC")
MID = pd.Timestamp("2025-01-01", tz="UTC")
TFS = {"M15": "15min", "H1": "1h"}
MODELS = ["OF1", "OF2", "OF3", "OF4", "OF5", "LQ1", "LQ2"]
TPS = (1.5, 2.0, 3.0)
HOLD = 32


def minutes(sym: str) -> pd.DataFrame:
    fs = sorted(D.glob(f"{sym}_*.pkl"))
    m = pd.concat([pd.read_pickle(f) for f in fs])
    m = m[~m.index.duplicated()].sort_index()
    return m[m.index.weekday < 5]


def bars(m: pd.DataFrame, rule: str, step: float) -> pd.DataFrame:
    g = m.resample(rule, label="left", closed="left")
    b = pd.DataFrame(
        {
            "open": g["open"].first(),
            "high": g["high"].max(),
            "low": g["low"].min(),
            "close": g["close"].last(),
            "volume": g["volume"].sum(),
            "buy": g["taker_buy"].sum(),
        }
    ).dropna()
    b["delta"] = 2 * b["buy"] - b["volume"]
    # footprint (procjena): 1-min volumen u cjenovni razred zatvaranja minute; složeni imbalance u donjoj polovici
    mm = m.copy()
    mm["bar"] = mm.index.floor(rule)
    mm["lvl"] = np.floor(np.log(mm["close"]) / step).astype(int)
    mm["sell"] = mm["volume"] - mm["taker_buy"]
    lv = mm.groupby(["bar", "lvl"])[["taker_buy", "sell"]].sum().reset_index()
    lv["imb_b"] = lv["taker_buy"] >= 3 * lv["sell"].clip(lower=1e-12)
    lv["imb_s"] = lv["sell"] >= 3 * lv["taker_buy"].clip(lower=1e-12)

    def stacked(g: pd.DataFrame, col: str, low_half: bool) -> bool:
        g = g.sort_values("lvl")
        lo, hi = g["lvl"].min(), g["lvl"].max()
        mid = (lo + hi) / 2
        sel = g[g["lvl"] <= mid] if low_half else g[g["lvl"] >= mid]
        run = best = 0
        prev = None
        for lvl, f in zip(sel["lvl"], sel[col], strict=True):
            run = run + 1 if f and prev is not None and lvl == prev + 1 and run > 0 else (1 if f else 0)
            prev = lvl
            best = max(best, run)
        return best >= 3

    fp = lv.groupby("bar").apply(
        lambda g: pd.Series({"fp_long": stacked(g, "imb_b", True), "fp_short": stacked(g, "imb_s", False)})
    )
    b = b.join(fp).fillna({"fp_long": False, "fp_short": False})
    # dnevni VWAP i POC prethodnog dana (iz 1-min)
    day = b.index.floor("D")
    tp = (b["high"] + b["low"] + b["close"]) / 3
    b["vwap"] = (tp * b["volume"]).groupby(day).cumsum() / b["volume"].groupby(day).cumsum()
    mm["day"] = mm.index.floor("D")
    poc = mm.groupby(["day", "lvl"])["volume"].sum().reset_index().sort_values("volume").groupby("day").last()
    poc_px = np.exp(poc["lvl"] * step + step / 2)
    poc_px.index = poc_px.index + pd.Timedelta(days=1)  # poznat tek idući dan
    b["poc_prev"] = poc_px.reindex(poc_px.index.union(day.unique())).ffill().reindex(day).to_numpy()
    dh = m["high"].resample("1D").max().dropna()
    dl = m["low"].resample("1D").min().dropna()
    b["pdh"] = dh.shift(1).reindex(dh.index.union(day.unique())).ffill().reindex(day).to_numpy()
    b["pdl"] = dl.shift(1).reindex(dl.index.union(day.unique())).ffill().reindex(day).to_numpy()
    b["cvd"] = b["delta"].groupby(day).cumsum()
    return b


def atr(b: pd.DataFrame, n: int = 14) -> pd.Series:
    pc = b["close"].shift()
    tr = pd.concat([b["high"] - b["low"], (b["high"] - pc).abs(), (b["low"] - pc).abs()], axis=1).max(axis=1)
    return tr.rolling(n).mean()


def signals(b: pd.DataFrame, model: str, s: int) -> tuple[np.ndarray, np.ndarray]:
    """Vraća (signal bool, razina stopa) za smjer s (+1 long, −1 short; short = zrcalo)."""
    h, lo, c, o = b["high"], b["low"], b["close"], b["open"]
    a = atr(b)
    dz = (b["delta"] - b["delta"].rolling(96).mean()) / b["delta"].rolling(96).std()
    if s < 0:  # zrcalo: zamijeni uloge high/low i predznak delte
        h, lo, c, o = -lo, -h, -c, -o
        dz = -dz
        cvd = -b["cvd"]
        vwap, poc, pdl = -b["vwap"], -b["poc_prev"], -b["pdh"]
        fp = b["fp_short"]
        delta = -b["delta"]
    else:
        cvd, vwap, poc, pdl, fp, delta = b["cvd"], b["vwap"], b["poc_prev"], b["pdl"], b["fp_long"], b["delta"]
    prev_low = lo.shift(1).rolling(24).min()
    stop_low = lo - 0.1 * a
    if model == "OF1":
        idx_low = lo.shift(1).rolling(24).apply(np.argmin, raw=True)
        pos = np.arange(len(b)) - 24 + idx_low.to_numpy()
        cvd_at = np.full(len(b), np.nan)
        ok = np.isfinite(pos)
        cvd_at[ok] = cvd.to_numpy()[pos[ok].astype(int)]
        sig = (lo < prev_low) & (c > prev_low) & (cvd.to_numpy() > cvd_at)
        stop = stop_low
    elif model == "OF2":
        sig = (lo < prev_low) & (dz < -2) & ((c - lo) / (h - lo).replace(0, np.nan) > 0.5)
        stop = stop_low
    elif model == "OF3":
        sig = (c > h.shift(1).rolling(24).max()) & (dz > 1.5) & (cvd.diff(24) > 0)
        stop = c - 1.5 * a
    elif model == "OF4":
        sig = fp.astype(bool) & (c > o)
        stop = stop_low
    elif model == "OF5":
        sig = (c > vwap) & (c.shift() <= vwap.shift()) & (dz > 1) & (c > poc)
        stop = c - 1.5 * a
    elif model == "LQ1":
        sig = (lo < pdl) & (c > pdl) & (delta > 0)
        stop = stop_low
    else:  # LQ2 jednaki low-ovi
        fr = (lo < lo.shift(1)) & (lo < lo.shift(2)) & (lo < lo.shift(-1)) & (lo < lo.shift(-2))
        fr_conf = fr.shift(2).fillna(False).astype(bool)  # fraktal potvrđen 2 svijeće kasnije
        lv = lo.shift(2).where(fr_conf)
        last1 = lv.ffill()
        last2 = lv.where(lv.notna()).shift().ffill()
        recent = fr_conf.astype(int).rolling(48).sum() >= 2
        eq = (last1 - last2).abs() < 0.1 * a
        lvl = np.minimum(last1, last2)
        sig = recent & eq & (lo < lvl) & (c > lvl)
        stop = stop_low
    sig = sig.fillna(False).to_numpy().astype(bool)
    stop = stop.to_numpy() if hasattr(stop, "to_numpy") else stop
    if s < 0:
        stop = -stop
    return sig, stop


def simulate(b: pd.DataFrame, model: str, tp: float, cost: float, dirs=None) -> pd.DataFrame:
    o, h, lo, c = (b[k].to_numpy() for k in ("open", "high", "low", "close"))
    sigs = {s: signals(b, model, s) for s in (1, -1)}
    out, t, n = [], 0, len(b)
    while t < n - 1:
        d = 0
        for s in (1, -1):
            if sigs[s][0][t]:
                d = s
                stop = sigs[s][1][t]
                break
        if d == 0 or not np.isfinite(stop):
            t += 1
            continue
        if dirs is not None:
            d0 = d
            d = dirs.choice([1, -1])
            if d != d0:  # nasumičan smjer: zrcali stop oko zatvaranja
                stop = c[t] + (c[t] - stop)
        e = t + 1
        entry = o[e]
        risk = (entry - stop) * d
        if risk <= 0:
            t += 1
            continue
        sl, tgt = stop, entry + d * tp * risk
        x, px = None, None
        for j in range(e, min(n, e + HOLD)):
            if (d > 0 and lo[j] <= sl) or (d < 0 and h[j] >= sl):
                x, px = j, (min(o[j], sl) if d > 0 else max(o[j], sl))
                break
            if (d > 0 and h[j] >= tgt) or (d < 0 and lo[j] <= tgt):
                x, px = j, (max(o[j], tgt) if d > 0 else min(o[j], tgt))
                break
        if x is None:
            x = min(n - 1, e + HOLD - 1)
            px = c[x]
        gross = d * (px - entry) / risk
        net = gross - cost * entry / risk
        out.append({"ts": b.index[t], "r": net, "gross": gross})
        t = x + 1
    return pd.DataFrame(out)


def stats(r: pd.Series) -> dict:
    if len(r) < 2:
        return {"n": int(len(r))}
    pos, neg = r[r > 0].sum(), -r[r < 0].sum()
    return {
        "n": int(len(r)),
        "mean_r": float(r.mean()),
        "p": float(p_value_positive_mean(r.to_numpy())),
        "win": float((r > 0).mean()),
        "pf": float(pos / neg) if neg else None,
    }


def main() -> None:
    res: dict = {}
    frames = {}
    for sym, (_, step) in SYMS.items():
        m = minutes(sym)
        for tf, rule in TFS.items():
            frames[(sym, tf)] = bars(m, rule, step)
            print(sym, tf, len(frames[(sym, tf)]), flush=True)
    for model in MODELS:
        for tf in TFS:
            key = f"{model}_{tf}"
            tr_all = {}
            for tp in TPS:
                parts = []
                for sym, (cost, _) in SYMS.items():
                    t = simulate(frames[(sym, tf)], model, tp, cost)
                    if len(t):
                        t["sym"] = sym
                        parts.append(t)
                tr_all[tp] = pd.concat(parts) if parts else pd.DataFrame(columns=["ts", "r", "gross", "sym"])
            train = {tp: tr_all[tp][tr_all[tp].ts < TRAIN_END].r for tp in TPS}
            tp = max(TPS, key=lambda x: train[x].mean() if len(train[x]) else -9)
            t = tr_all[tp]
            te = t[(t.ts >= TRAIN_END) & (t.ts < TEST_END)]
            row = {
                "tp": tp,
                "train": stats(train[tp]),
                "test": stats(te.r),
                "test_gross": float(te.gross.mean()) if len(te) else None,
                "halves": [
                    float(te[te.ts < MID].r.mean()) if len(te) else None,
                    float(te[te.ts >= MID].r.mean()) if len(te) else None,
                ],
                "by_sym": {s: stats(g.r) for s, g in te.groupby("sym")},
            }
            rng = random.Random(193)
            ctrl = []
            for _ in range(200):
                parts = []
                for sym, (cost, _) in SYMS.items():
                    b = frames[(sym, tf)]
                    bt = b[(b.index >= TRAIN_END - pd.Timedelta(days=30)) & (b.index < TEST_END)]
                    x = simulate(bt, model, tp, cost, dirs=rng)
                    parts.append(x[x.ts >= TRAIN_END] if len(x) else x)
                cc = pd.concat(parts)
                ctrl.append(cc.r.mean() if len(cc) else 0)
            row["ctrl_p95"] = float(np.percentile(ctrl, 95))
            tst = row["test"]
            ok = (
                (row["train"].get("mean_r") or -1) > 0
                and tst.get("n", 0) >= 50
                and (tst.get("mean_r") or -1) > 0
                and tst["p"] < 0.05 / 14
                and min(x if x is not None else -1 for x in row["halves"]) > 0
                and tst["mean_r"] > row["ctrl_p95"]
            )
            sus = ok and ((tst.get("pf") or 0) > 2 or tst["win"] > 0.7)
            row["verdict"] = ("sumnja na grešku" if sus else "prošao") if ok else "pao"
            res[key] = row
            print(
                key,
                "TP",
                tp,
                "trening",
                row["train"].get("mean_r"),
                "test",
                tst,
                "bruto",
                row["test_gross"],
                row["verdict"],
                flush=True,
            )
    (O / "of193.json").write_text(json.dumps(res, indent=1, default=float))


if __name__ == "__main__":
    main()
