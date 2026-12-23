"""Krug 218: rotacija kapitala — R1 kripto faze BTC → ETH → altovi, R2 risk-on/off (AUD/JPY → NASDAQ100 ili obveznica).

PYTHONPATH=. python -m lab.rotation218 <fred_root>   (fred_root sadrži fred73, fred81, fred106)
Pravila i kriteriji: docs/EXPERIMENTS.md, krug 218 (predregistrirano prije izračuna).
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

from engine.stats import p_value_positive_mean
from lab.bond106 import monthly_excess
from lab.rsi81 import read
from lab.xsmom90 import load

OUT = Path(__file__).parent / "output" / "rotation218"
ALPHA = 0.025
START = pd.Timestamp("2019-01-06", tz="UTC")
END = pd.Timestamp("2026-11-29", tz="UTC")
LOOK = 28
COST_MAJOR, COST_ALT = 0.001, 0.002
MAJORS = ("BTCUSDT", "ETHUSDT")
PHASES = ("cash", "BTC", "ETH", "ALT")


# ---------------------------------------------------------------- R1 kripto faze
def crypto_weeks(close: pd.DataFrame, uni: pd.DataFrame) -> list[dict]:
    rows = []
    for t in close.index:
        if t.dayofweek != 6 or not (START <= t <= END - pd.Timedelta(days=7)):
            continue
        c0, past = close.loc[t], close.loc[t - pd.Timedelta(days=LOOK)]
        elig = uni.loc[t] & c0.notna() & past.notna()
        alts = [s for s in elig[elig].index if s not in MAJORS]
        if any(np.isnan(c0.get(m, np.nan)) or np.isnan(past.get(m, np.nan)) for m in MAJORS) or len(alts) < 5:
            continue
        mom = c0 / past - 1
        rb = float(mom["BTCUSDT"])
        re = float((c0["ETHUSDT"] / c0["BTCUSDT"]) / (past["ETHUSDT"] / past["BTCUSDT"]) - 1)
        ra = float(mom[alts].mean()) - rb
        win = close.loc[t : t + pd.Timedelta(days=7)]
        fwd = win.ffill().iloc[-1] / win.iloc[0] - 1  # coin that stops trading: closed at its last price
        rows.append(
            {
                "t": t,
                "rb": rb,
                "re": re,
                "ra": ra,
                "alts": alts,
                "r_btc": float(fwd["BTCUSDT"]),
                "r_eth": float(fwd["ETHUSDT"]),
                "r_alt": fwd[alts].fillna(0.0).to_numpy(),
            }
        )
    return rows


def phase(w: dict) -> str:
    if w["rb"] <= 0:
        return "cash"
    if w["ra"] > 0 and w["re"] > 0:
        return "ALT"
    if w["re"] > 0:
        return "ETH"
    return "BTC"


def run_phases(rows: list[dict], phases: list[str]) -> pd.DataFrame:
    prev: dict[str, float] = {}
    out = []
    for w, ph in zip(rows, phases, strict=True):
        if ph == "cash":
            wt: dict[str, float] = {}
            gross = 0.0
        elif ph == "BTC":
            wt, gross = {"BTCUSDT": 1.0}, w["r_btc"]
        elif ph == "ETH":
            wt, gross = {"ETHUSDT": 1.0}, w["r_eth"]
        else:
            n = len(w["alts"])
            wt = {s: 1 / n for s in w["alts"]}
            gross = float(w["r_alt"].mean())
        cost = 0.0
        for s in set(wt) | set(prev):
            c = COST_MAJOR if s in MAJORS else COST_ALT
            cost += c * abs(wt.get(s, 0.0) - prev.get(s, 0.0))
        out.append({"t": w["t"], "phase": ph, "net": gross - cost})
        if ph == "ALT":
            rr = dict(zip(w["alts"], w["r_alt"], strict=True))
            prev = {s: v * (1 + rr[s]) / (1 + gross) for s, v in wt.items()} if gross > -1 else {}
        else:
            prev = wt
    return pd.DataFrame(out).set_index("t")


def sharpe_w(x: pd.Series) -> float:
    return float(x.mean() / x.std() * np.sqrt(52)) if x.std() > 0 else 0.0


def max_dd(r: pd.Series) -> float:
    eq = (1 + r).cumprod()
    return float((eq / eq.cummax() - 1).min())


def r1() -> dict:
    close, uni = load()
    rows = crypto_weeks(close, uni)
    ph = [phase(w) for w in rows]
    rot = run_phases(rows, ph)
    filt = run_phases(rows, ["cash" if p == "cash" else "BTC" for p in ph])
    bh = pd.Series([w["r_btc"] for w in rows], index=rot.index)
    diff = rot["net"] - filt["net"]
    d = diff.to_numpy()
    half = len(d) // 2
    years = diff.groupby(diff.index.year).sum()
    rng = np.random.default_rng(218)
    on = [p for p in ph if p != "cash"]
    ctrl = []
    for _ in range(1000):
        shuffled = iter(rng.permutation(on))
        rand = [p if p == "cash" else next(shuffled) for p in ph]
        ctrl.append(float((run_phases(rows, rand)["net"] - filt["net"]).mean()))
    p95 = float(np.percentile(ctrl, 95))
    top_cut = np.sort(d)[:-5]
    res = {
        "weeks": len(d),
        "phase_counts": {k: ph.count(k) for k in PHASES},
        "mean_rot": float(rot["net"].mean()),
        "mean_filter": float(filt["net"].mean()),
        "mean_bh": float(bh.mean()),
        "mean_diff": float(d.mean()),
        "p": p_value_positive_mean(d),
        "half1": float(d[:half].mean()),
        "half2": float(d[half:].mean()),
        "years_pos": int((years > 0).sum()),
        "years": len(years),
        "years_detail": {int(k): round(float(v), 4) for k, v in years.items()},
        "sharpe_rot": sharpe_w(rot["net"]),
        "sharpe_filter": sharpe_w(filt["net"]),
        "sharpe_bh": sharpe_w(bh),
        "maxdd_rot": max_dd(rot["net"]),
        "maxdd_filter": max_dd(filt["net"]),
        "maxdd_bh": max_dd(bh),
        "ctrl_p95": p95,
        "diff_wo_top5": float(top_cut.mean()),
        "total_rot": float((1 + rot["net"]).prod() - 1),
        "total_filter": float((1 + filt["net"]).prod() - 1),
        "total_bh": float((1 + bh).prod() - 1),
        "by_phase_next_week": {
            k: float(rot.loc[rot["phase"] == k, "net"].mean()) for k in PHASES if (rot["phase"] == k).any()
        },
        "win_pct": float((rot.loc[rot["phase"] != "cash", "net"] > 0).mean() * 100),
    }
    res["pass"] = bool(
        res["mean_diff"] > 0
        and res["p"] < ALPHA
        and res["half1"] > 0
        and res["half2"] > 0
        and res["years_pos"] >= 0.6 * res["years"]
        and res["sharpe_rot"] > res["sharpe_bh"]
        and res["mean_diff"] > p95
        and res["diff_wo_top5"] > 0
    )
    return res


# ---------------------------------------------------------------- R2 risk-on/off
def sharpe_m(x: pd.Series) -> float:
    return float(x.mean() / x.std() * np.sqrt(12)) if x.std() > 0 else 0.0


def r2(root: Path) -> dict:
    aud = read(root / "fred73", "DEXUSAL")  # USD per AUD
    jpy = read(root / "fred73", "DEXJPUS")  # JPY per USD
    audjpy = (aud * jpy.reindex(aud.index).ffill()).dropna().resample("ME").last()
    ndx = read(root / "fred81", "NASDAQ100").resample("ME").last()
    bill = read(root / "fred106", "DTB3")
    bond_ex = monthly_excess(read(root / "fred106", "DGS10"), bill, 10.0)
    bill_m = (bill.resample("ME").last() / 100 / 12).shift(1)
    bond = (bond_ex + bill_m.reindex(bond_ex.index)).dropna()
    r_eq = ndx.pct_change()
    sig = (audjpy.pct_change(3) > 0).astype(float).reindex(r_eq.index)
    df = pd.DataFrame({"eq": r_eq, "bond": bond, "sig": sig}).dropna()
    df["pos"] = df["sig"].shift(1)
    df = df.dropna().loc["1987-01-01":"2026-11-30"]

    def strat(pos: pd.Series) -> pd.Series:
        sw = pos.diff().abs().fillna(0)
        return pos * df["eq"] + (1 - pos) * df["bond"] - 0.0005 * sw

    rot = strat(df["pos"])
    bh = df["eq"]
    mix = 0.6 * df["eq"] + 0.4 * df["bond"]
    s_rot, s_bh, s_mix = sharpe_m(rot), sharpe_m(bh), sharpe_m(mix)
    best = mix if s_mix >= s_bh else bh
    rng = np.random.default_rng(2182)
    n = len(rot)
    boots = []
    for _ in range(2000):
        idx = np.concatenate([np.arange(s, s + 12) % n for s in rng.integers(0, n, size=n // 12 + 1)])[:n]
        boots.append(sharpe_m(rot.iloc[idx].reset_index(drop=True)) - sharpe_m(best.iloc[idx].reset_index(drop=True)))
    p_boot = float((np.array(boots) <= 0).mean())
    half = n // 2
    h1 = sharpe_m(rot.iloc[:half]) - sharpe_m(best.iloc[:half])
    h2 = sharpe_m(rot.iloc[half:]) - sharpe_m(best.iloc[half:])
    ctrl = []
    for _ in range(1000):
        k = int(rng.integers(12, n - 12))
        ctrl.append(sharpe_m(strat(pd.Series(np.roll(df["pos"].to_numpy(), k), index=df.index))))
    p95 = float(np.percentile(ctrl, 95))
    res = {
        "months": n,
        "from": str(df.index[0].date()),
        "to": str(df.index[-1].date()),
        "risk_on_pct": float(df["pos"].mean() * 100),
        "switches": int(df["pos"].diff().abs().sum()),
        "sharpe_rot": s_rot,
        "sharpe_ndx": s_bh,
        "sharpe_6040": s_mix,
        "cagr_rot": float((1 + rot).prod() ** (12 / n) - 1),
        "cagr_ndx": float((1 + bh).prod() ** (12 / n) - 1),
        "cagr_6040": float((1 + mix).prod() ** (12 / n) - 1),
        "maxdd_rot": max_dd(rot),
        "maxdd_ndx": max_dd(bh),
        "maxdd_6040": max_dd(mix),
        "p_boot": p_boot,
        "half1_sharpe_diff": h1,
        "half2_sharpe_diff": h2,
        "ctrl_p95": p95,
        "eq_when_on": float(df.loc[df["pos"] == 1, "eq"].mean()),
        "eq_when_off": float(df.loc[df["pos"] == 0, "eq"].mean()),
    }
    res["pass"] = bool(
        s_rot > s_bh
        and s_rot > s_mix
        and p_boot < ALPHA
        and h1 > 0
        and h2 > 0
        and res["maxdd_rot"] > res["maxdd_ndx"]
        and s_rot > p95
    )
    return res


def main(root: str) -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    res = {"R1": r1(), "R2": r2(Path(root))}
    (OUT / "result.json").write_text(json.dumps(res, indent=2, ensure_ascii=False))
    print(json.dumps(res, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main(sys.argv[1])
