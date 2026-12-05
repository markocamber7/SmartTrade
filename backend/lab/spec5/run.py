"""Round 35 runner: every variant of the five specified strategies on all available data, then reports.

python -m lab.spec5.run                 # writes lab/output/spec5/*
Outputs: trades.csv (base configurations), signals.csv, comparison.csv, variants.csv, monthly.csv, by_instrument.csv,
by_regime.csv, by_year.csv, by_volatility.csv, walk_forward.csv, equity.png, drawdown.png, summary.json.
"""

from __future__ import annotations

import copy
import json
import math
import time
from multiprocessing import get_context
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from engine.stats import p_value_positive_mean
from lab.spec5 import common as C
from lab.spec5 import donchian, meanrev, momentum, orb

OUT = Path(__file__).resolve().parents[1] / "output" / "spec5"
HISTDATA = ["EURUSD", "GBPUSD", "XAUUSD", "US500", "US100"]
CRYPTO = ["BTCUSDT", "ETHUSDT"]
INSTRUMENTS = HISTDATA + CRYPTO
YEARS = [2022, 2023, 2024, 2025]
MODS = {"donchian": donchian, "orb": orb, "momentum": momentum, "meanrev": meanrev}
LABEL = {
    "donchian": "A Trend Following (Donchian)",
    "orb": "B ORB",
    "momentum": "C Intraday Momentum",
    "meanrev": "D Mean Reversion",
    "xsec": "E Cross-Sectional",
}
SKIP_PERTURB = {"max_trades_per_day", "timeframes", "timeframe", "volume_filter", "regime_filter"}
RW_SEED = {s: 3500 + k for k, s in enumerate(INSTRUMENTS)}

DATA: dict[tuple[str, str], pd.DataFrame] = {}


# --------------------------------------------------------------------------------------------- data
def _crypto_m5(sym: str) -> pd.DataFrame:
    df = pd.read_csv(C.CONFIG_PATH.parents[3] / "data" / "raw" / "crypto" / f"{sym}_M5.csv.gz")
    df.index = pd.to_datetime(df["open_time"], unit="ms", utc=True)
    df = df[~df.index.duplicated()].sort_index()
    out = df[["open", "high", "low", "close", "volume"]].astype(float)
    return out[out["volume"] > 0]


def load_all(dataset: str = "real") -> None:
    from engine.data import load_m1, resample

    for sym in INSTRUMENTS:
        if sym in HISTDATA:
            base = load_m1(sym, YEARS)
        else:
            base = _crypto_m5(sym)
        if dataset == "rw":
            from lab.randomwalk import random_walk_like

            base = random_walk_like(base, RW_SEED[sym])  # same volatility profile, no edge, no volume
        for tf in ("M5", "M15", "H1", "H4", "D"):
            if tf == "M5" and sym in CRYPTO:
                df = base.copy()
                df["close_time"] = df.index + pd.Timedelta(minutes=5)
            else:
                df = resample(base, tf)
            DATA[(sym, tf)] = df.dropna(subset=["open", "high", "low", "close"])


# --------------------------------------------------------------------------------------------- variants
def _perturb(name: str, v: Any, f: float) -> Any:
    if isinstance(v, bool) or not isinstance(v, int | float):
        return None
    if name == "or_minutes":
        return int(5 * round(v * f / 5))
    if isinstance(v, int):
        return max(1, int(round(v * f)))
    return round(v * f, 6)


def variants(strategy: str, cfg: dict[str, Any]) -> list[tuple[str, dict[str, Any], str]]:
    """(variant id, params, kind). kind: base | pm20 | grid | or15 | cost2x | regime | novol."""
    base = dict(cfg[strategy])
    out = [("base", base, "base")]
    for k, v in base.items():
        if k in SKIP_PERTURB:
            continue
        for f in (0.8, 1.2):
            nv = _perturb(k, v, f)
            if nv is not None and nv != v:
                out.append((f"{k}={nv}", dict(base, **{k: nv}), "pm20"))
    if strategy == "donchian":
        for dc in (20, 55):
            for ef, es in ((20, 50), (50, 200)):
                for m in (1.5, 2.0, 3.0):
                    out.append(
                        (
                            f"grid dc{dc} ema{ef}/{es} atr×{m}",
                            dict(base, donchian=dc, ema_fast=ef, ema_slow=es, atr_mult=m),
                            "grid",
                        )
                    )
    if strategy == "orb":
        out.append(("or_minutes=15", dict(base, or_minutes=15), "or15"))
    if strategy in ("orb", "momentum"):
        out.append(("bez volumenskog filtra", dict(base, volume_filter="off"), "novol"))
    out.append(("troškovi ×2", base, "cost2x"))
    out.append(("režimski filtar", dict(base, regime_filter=True), "regime"))
    return out


def _tfs(strategy: str, cfg: dict[str, Any]) -> list[str]:
    s = cfg[strategy]
    return list(s["timeframes"]) if "timeframes" in s else [s["timeframe"]]


def _job(args: tuple[str, str, str, str, dict[str, Any], str, dict[str, Any]]) -> dict[str, Any]:
    strategy, tf, sym, vid, p, kind, cfg = args
    cfg = copy.deepcopy(cfg)
    if kind == "cost2x":
        cfg["common"]["cost_multiplier"] = 2.0
    df = DATA[(sym, tf)]
    t0 = time.time()
    res = MODS[strategy].backtest(df, sym, p, cfg)
    trades = res["trades"]
    for t in trades:
        t.update(config=f"{strategy}|{tf}|{vid}", tf=tf, variant=vid, kind=kind)
    sigs = []
    if kind == "base":
        for s in res["signals"]:
            sigs.append(
                {
                    "strategy": s.strategy,
                    "tf": tf,
                    "instrument": s.instrument,
                    "time": s.time,
                    "direction": "long" if s.direction > 0 else "short",
                    "entry_est": s.entry_est,
                    "sl": s.sl_est,
                    "tp": s.tp_est,
                    "atr": s.atr,
                    "regime": s.regime,
                    "vol_regime": s.vol_regime,
                    "status": s.status,
                    "reason": s.reason,
                    "indicators": json.dumps(
                        {
                            k: (None if isinstance(v, float) and not math.isfinite(v) else v)
                            for k, v in s.indicators.items()
                        }
                    ),
                }
            )
    span = (DATA[(sym, tf)].index[0], DATA[(sym, tf)].index[-1])
    return {
        "strategy": strategy,
        "tf": tf,
        "instrument": sym,
        "variant": vid,
        "kind": kind,
        "trades": trades,
        "signals": sigs,
        "span": span,
        "sec": time.time() - t0,
    }


# --------------------------------------------------------------------------------------------- statistics
def rstats(r: np.ndarray) -> dict[str, Any]:
    r = np.asarray(r, dtype=float)
    n = len(r)
    if n == 0:
        return {"n": 0, "mean_r": None, "win": None, "pf": None, "p": None, "sum_r": 0.0}
    g, lo = r[r > 0].sum(), -r[r < 0].sum()
    return {
        "n": n,
        "mean_r": float(r.mean()),
        "win": float((r > 0).mean()),
        "pf": float(g / lo) if lo > 0 else None,
        "p": p_value_positive_mean(r),
        "sum_r": float(r.sum()),
    }


def equity(tr: pd.DataFrame, risk_pct: float) -> pd.Series:
    if tr.empty:
        return pd.Series(dtype=float)
    t = tr.sort_values("exit_time")
    eq = np.cumprod(1.0 + risk_pct / 100.0 * t["net_r"].to_numpy())
    return pd.Series(eq, index=pd.to_datetime(t["exit_time"].to_numpy(), unit="s", utc=True))


def curve_stats(tr: pd.DataFrame, risk_pct: float, months: float) -> dict[str, Any]:
    eq = equity(tr, risk_pct)
    if eq.empty:
        return {"sharpe": None, "max_dd_pct": None, "cagr_like_total_pct": None, "trades_per_month": 0.0}
    dd = 1.0 - eq / np.maximum.accumulate(np.r_[1.0, eq.to_numpy()])[1:]
    daily = np.log(eq).groupby(eq.index.floor("D")).last()
    days = pd.date_range(daily.index[0], daily.index[-1], freq="D")
    lr = daily.reindex(days).ffill().diff().fillna(float(daily.iloc[0]))
    sh = float(lr.mean() / lr.std() * math.sqrt(365)) if lr.std() > 0 else None
    return {
        "sharpe": sh,
        "max_dd_pct": float(dd.max() * 100),
        "total_return_pct": float((eq.iloc[-1] - 1) * 100),
        "trades_per_month": len(tr) / months if months > 0 else None,
    }


def split_oos(tr: pd.DataFrame, spans: dict[str, tuple[pd.Timestamp, pd.Timestamp]], share: float) -> pd.Series:
    cut = {s: int((a + (b - a) * (1 - share)).timestamp()) for s, (a, b) in spans.items()}
    return tr["entry_time"] >= tr["instrument"].map(cut)


def walk_forward(trs: pd.DataFrame, base_vid: str, wf: dict[str, Any]) -> pd.DataFrame:
    """Each quarter: pick the variant with the best mean net R over the previous 12 months (n >= min_n), else base."""
    if trs.empty:
        return trs
    t = pd.to_datetime(trs["entry_time"], unit="s", utc=True)
    start = t.min().normalize() + pd.DateOffset(months=int(wf["train_months"]))
    end = t.max()
    picks = []
    q = start
    while q <= end:
        q2 = q + pd.DateOffset(months=int(wf["test_months"]))
        train = trs[(t >= q - pd.DateOffset(months=int(wf["train_months"]))) & (t < q)]
        g = train.groupby("variant")["net_r"].agg(["mean", "size"])
        g = g[g["size"] >= int(wf["min_n"])]
        vid = str(g["mean"].idxmax()) if len(g) else base_vid
        part = trs[(trs["variant"] == vid) & (t >= q) & (t < q2)].copy()
        part["wf_window"] = q.strftime("%Y-%m")
        picks.append(part)
        q = q2
    return pd.concat(picks) if picks else trs.iloc[0:0]


# --------------------------------------------------------------------------------------------- main
def run(dataset: str = "real", workers: int = 4) -> dict[str, Any]:
    cfg = C.load_config()
    t0 = time.time()
    load_all(dataset)
    jobs = []
    for strategy in MODS:
        vs = variants(strategy, cfg) if dataset == "real" else [("base", dict(cfg[strategy]), "base")]
        for tf in _tfs(strategy, cfg):
            for vid, p, kind in vs:
                for sym in INSTRUMENTS:
                    jobs.append((strategy, tf, sym, vid, p, kind, cfg))
    print(f"{len(jobs)} backtestova, podaci učitani za {time.time() - t0:.0f} s", flush=True)
    with get_context("fork").Pool(workers) as pool:
        results = pool.map(_job, jobs, chunksize=1)
    print(f"gotovo za {time.time() - t0:.0f} s", flush=True)
    return report(results, cfg, dataset)


def report(results: list[dict[str, Any]], cfg: dict[str, Any], dataset: str) -> dict[str, Any]:
    out = OUT if dataset == "real" else OUT / "rw"
    out.mkdir(parents=True, exist_ok=True)
    share, risk = float(cfg["common"]["oos_share"]), float(cfg["common"]["risk_pct"])
    alpha = float(cfg["common"]["alpha"]) / int(cfg["common"]["primary_tests"])
    spans: dict[str, tuple[pd.Timestamp, pd.Timestamp]] = {}
    for r in results:
        spans.setdefault(r["instrument"], r["span"])
    rows = [t for r in results for t in r["trades"]]
    all_tr = pd.DataFrame(rows)
    if all_tr.empty:
        raise SystemExit("nema transakcija")
    all_tr["oos"] = split_oos(all_tr, spans, share)
    all_tr["year"] = pd.to_datetime(all_tr["entry_time"], unit="s", utc=True).dt.year
    months_by_sym = {s: (b - a).days / 30.44 for s, (a, b) in spans.items()}
    base = all_tr[all_tr["kind"] == "base"].copy()

    # ---- trades.csv / signals.csv (base configurations)
    tcsv = base.copy()
    for col in ("signal_time", "entry_time", "exit_time"):
        tcsv[col] = pd.to_datetime(tcsv[col], unit="s", utc=True)
    tcsv["indicators"] = tcsv["indicators"].map(
        lambda d: json.dumps(
            {k: (None if isinstance(v, float) and not math.isfinite(v) else round(v, 8)) for k, v in d.items()}
        )
    )
    cols = [
        "strategy",
        "tf",
        "instrument",
        "direction",
        "signal_time",
        "entry_time",
        "exit_time",
        "entry",
        "exit",
        "sl_initial",
        "sl_final",
        "tp",
        "atr",
        "risk_price",
        "gross_pnl_price",
        "cost_price",
        "net_pnl_price",
        "gross_r",
        "net_r",
        "duration_min",
        "mfe_r",
        "mae_r",
        "exit_reason",
        "regime",
        "vol_regime",
        "oos",
        "reason",
        "indicators",
    ]
    if dataset == "real":
        tcsv[cols].sort_values(["strategy", "tf", "instrument", "entry_time"]).to_csv(
            out / "trades.csv.gz", index=False, compression="gzip"
        )
        sig = pd.DataFrame([s for r in results for s in r["signals"]])
        sig["time"] = pd.to_datetime(sig["time"], unit="s", utc=True)
        sig.sort_values(["strategy", "tf", "instrument", "time"]).to_csv(
            out / "signals.csv.gz", index=False, compression="gzip"
        )

    # ---- per configuration (strategy x tf x variant), pooled over instruments
    def months_for(df: pd.DataFrame) -> float:
        syms = df["instrument"].unique()
        a = min(spans[s][0] for s in syms)
        b = max(spans[s][1] for s in syms)
        return (b - a).days / 30.44

    var_rows = []
    for (strategy, tf, vid, kind), g in all_tr.groupby(["strategy", "tf", "variant", "kind"]):
        st, oos = rstats(g["net_r"].to_numpy()), rstats(g.loc[g["oos"], "net_r"].to_numpy())
        var_rows.append(
            {
                "strategy": strategy,
                "tf": tf,
                "variant": vid,
                "kind": kind,
                **st,
                "oos_n": oos["n"],
                "oos_mean_r": oos["mean_r"],
                "oos_p": oos["p"],
            }
        )
    var_df = pd.DataFrame(var_rows)

    comp, wf_rows, verdicts = [], [], {}
    for (strategy, tf), g in base.groupby(["strategy", "tf"]):
        key = f"{strategy}|{tf}"
        allv = all_tr[(all_tr["strategy"] == strategy) & (all_tr["tf"] == tf)]
        st = rstats(g["net_r"].to_numpy())
        ins = rstats(g.loc[~g["oos"], "net_r"].to_numpy())
        oos = rstats(g.loc[g["oos"], "net_r"].to_numpy())
        c2 = allv[allv["kind"] == "cost2x"]
        oos2 = rstats(c2.loc[c2["oos"], "net_r"].to_numpy())
        pm = var_df[(var_df["strategy"] == strategy) & (var_df["tf"] == tf) & (var_df["kind"] == "pm20")]
        pm_pos = int((pm["mean_r"].fillna(-1) > 0).sum())
        wf_pool = allv[allv["kind"].isin(["base", "pm20", "grid"])]
        wf = walk_forward(wf_pool, "base", cfg["walk_forward"])
        wfs = rstats(wf["net_r"].to_numpy()) if len(wf) else rstats(np.array([]))
        if len(wf):
            wf_rows.append(wf.groupby("wf_window")["variant"].first().rename(key))
        cs = curve_stats(g, risk, months_for(g))
        reg = allv[allv["kind"] == "regime"]
        regs = rstats(reg["net_r"].to_numpy())
        suspicious = (st["pf"] or 0) > 2 or (st["win"] or 0) > 0.7
        primary = (strategy == "orb" and tf == "M5") or strategy in ("donchian", "momentum", "meanrev")
        crit = {
            "oos_n>=30": oos["n"] >= int(cfg["common"]["min_n"]),
            "oos_mean>0": (oos["mean_r"] or -1) > 0,
            f"oos_p<{alpha:.4f}": (oos["p"] if oos["p"] is not None else 1) < alpha,
            "oos_troškovi×2_mean>0": (oos2["mean_r"] or -1) > 0,
            "walk_forward_mean>0": (wfs["mean_r"] or -1) > 0,
            "±20%_≥2/3_pozitivno": len(pm) > 0 and pm_pos >= math.ceil(2 * len(pm) / 3),
            "nije_sumnjivo": not suspicious,
        }
        passed = all(crit.values())
        verdicts[key] = {"primary": primary, "passed": passed, "criteria": crit}
        comp.append(
            {
                "strategija": LABEL[strategy],
                "tf": tf,
                "n": st["n"],
                "trejdovi_mj": cs["trades_per_month"],
                "win": st["win"],
                "profit_factor": st["pf"],
                "mean_net_r": st["mean_r"],
                "sharpe": cs["sharpe"],
                "max_dd_pct": cs["max_dd_pct"],
                "ukupno_pct_uz_1pct_rizika": cs.get("total_return_pct"),
                "is_n": ins["n"],
                "is_mean_r": ins["mean_r"],
                "oos_n": oos["n"],
                "oos_mean_r": oos["mean_r"],
                "oos_p": oos["p"],
                "oos_pf": oos["pf"],
                "oos_troskovi2x_mean_r": oos2["mean_r"],
                "wf_n": wfs["n"],
                "wf_mean_r": wfs["mean_r"],
                "pm20_pozitivnih": f"{pm_pos}/{len(pm)}",
                "rezimski_filtar_n": regs["n"],
                "rezimski_filtar_mean_r": regs["mean_r"],
                "prolaz": passed,
            }
        )
    comp_df = pd.DataFrame(comp)
    comp_df.to_csv(out / "comparison.csv", index=False)
    var_df.to_csv(out / "variants.csv", index=False)
    if wf_rows:
        pd.concat(wf_rows, axis=1).to_csv(out / "walk_forward.csv")

    # ---- breakdowns (base configurations)
    def brk(by: list[str]) -> pd.DataFrame:
        rows = []
        for k, g in base.groupby(by):
            k = k if isinstance(k, tuple) else (k,)
            st = rstats(g["net_r"].to_numpy())
            rows.append(
                {
                    **dict(zip(by, k, strict=True)),
                    **st,
                    "oos_mean_r": rstats(g.loc[g["oos"], "net_r"].to_numpy())["mean_r"],
                }
            )
        return pd.DataFrame(rows)

    bi = brk(["strategy", "tf", "instrument"])
    bi["trejdovi_mj"] = bi["n"] / bi["instrument"].map(months_by_sym)
    bi.to_csv(out / "by_instrument.csv", index=False)
    brk(["strategy", "tf", "regime"]).to_csv(out / "by_regime.csv", index=False)
    brk(["strategy", "tf", "vol_regime"]).to_csv(out / "by_volatility.csv", index=False)
    brk(["strategy", "tf", "year"]).to_csv(out / "by_year.csv", index=False)
    m = base.copy()
    m["month"] = pd.to_datetime(m["exit_time"], unit="s", utc=True).dt.strftime("%Y-%m")
    m["ret"] = np.log1p(risk / 100.0 * m["net_r"])
    mon = (
        m.groupby(["strategy", "tf", "month"])
        .agg(n=("net_r", "size"), sum_r=("net_r", "sum"), log_ret=("ret", "sum"))
        .reset_index()
    )
    mon["return_pct"] = (np.exp(mon["log_ret"]) - 1) * 100
    mon.drop(columns="log_ret").to_csv(out / "monthly.csv", index=False)

    # ---- charts
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    colors = ["#2a78d6", "#d6802a", "#1f9d6b", "#c43e5a", "#7a5cc4", "#7f8c8d"]
    for kind, fname, ylab in (
        ("eq", "equity.png", "kapital (početak = 100), 1 % rizika po tradeu"),
        ("dd", "drawdown.png", "drawdown %"),
    ):
        fig, ax = plt.subplots(figsize=(11, 5.5), dpi=130)
        for k, ((strategy, tf), g) in enumerate(base.groupby(["strategy", "tf"])):
            eq = equity(g, risk)
            y = eq * 100 if kind == "eq" else -(1 - eq / eq.cummax()) * 100
            ax.plot(y.index, y.to_numpy(), lw=1.3, color=colors[k % len(colors)], label=f"{LABEL[strategy]} {tf}")
        ax.set_ylabel(ylab)
        ax.grid(alpha=0.25)
        ax.legend(fontsize=8, frameon=False)
        ax.set_title(
            ("Krivulja kapitala" if kind == "eq" else "Drawdown")
            + " — osnovne konfiguracije, sva tržišta spojeno, neto nakon troškova"
            + (" (SLUČAJNI HOD)" if dataset == "rw" else ""),
            fontsize=10,
        )
        if kind == "eq":
            ax.set_yscale("log")
        fig.tight_layout()
        fig.savefig(out / fname)
        plt.close(fig)

    summary = {
        "dataset": dataset,
        "generated": pd.Timestamp.now(tz="UTC").isoformat(),
        "bonferroni_alpha": alpha,
        "spans": {s: [a.isoformat(), b.isoformat()] for s, (a, b) in spans.items()},
        "comparison": json.loads(comp_df.to_json(orient="records")),
        "verdicts": verdicts,
        "not_tested": [
            "E Cross-Sectional Momentum: nema point-in-time univerzuma od ≥ 30 instrumenata s delistanim instrumentima",
            "Volumenski filtar (B, C) na EURUSD, GBPUSD, XAUUSD, US500, US100: HistData nema volumen ni tick-volumen",
            "FX/zlato/indeksi prije 2022. i poslije 2025.; dionice; nafta",
            "Sesije FX-a, zlata i kripta su pretpostavke (nema službene sesije) — vidi EXPERIMENTS.md krug 35",
        ],
    }
    (out / "summary.json").write_text(json.dumps(summary, indent=1, ensure_ascii=False, default=str))
    return summary


def main() -> None:
    import argparse

    ap = argparse.ArgumentParser()
    ap.add_argument("--dataset", default="real", choices=["real", "rw"])
    ap.add_argument("--workers", type=int, default=4)
    a = ap.parse_args()
    s = run(a.dataset, a.workers)
    cols = [
        "strategija",
        "tf",
        "n",
        "trejdovi_mj",
        "profit_factor",
        "sharpe",
        "max_dd_pct",
        "mean_net_r",
        "oos_n",
        "oos_mean_r",
        "oos_p",
        "prolaz",
    ]
    print(pd.DataFrame(s["comparison"])[cols].to_string(index=False))


if __name__ == "__main__":
    main()
