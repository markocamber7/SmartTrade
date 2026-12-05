"""Krug 24 — Fundamentalna analiza: event study on real US macro release times (pre-registered in EXPERIMENTS.md).

    PYTHONPATH=. python -m lab.fundamental
writes lab/output/fundamental_events.json (read by the app's "Fundamentalna analiza" screen).
"""

from __future__ import annotations

import json
from collections import Counter, defaultdict
from datetime import UTC, datetime
from pathlib import Path

import numpy as np
import pandas as pd

from engine import events as E
from engine.costs import CRYPTO_COST, cost_for
from engine.stats import benjamini_hochberg

REPO = Path(__file__).resolve().parents[2]
DATES = [
    Path(__file__).resolve().parent / "output" / "release_dates.json",
    REPO / "data" / "fundamental" / "release_dates.json",
    Path("/data/fundamental/release_dates.json"),
]
OUT = Path(__file__).resolve().parent / "output" / "fundamental_events.json"
MIN_N = 30


def load_dates() -> dict:
    for p in DATES:
        if p.exists():
            return json.loads(p.read_text())
    raise FileNotFoundError("data/fundamental/release_dates.json (python -m lab.fundamental_data)")


def load_prices() -> dict[str, tuple[pd.DataFrame, int, float, str]]:
    """symbol -> (OHLC real prices, bar minutes, cost in % per trade, label)."""
    from engine.data import available_years, load_m1

    out = {}
    for sym in ("EURUSD", "GBPUSD"):
        if 2025 in available_years(sym):
            df = load_m1(sym, [2025])[["open", "high", "low", "close"]]
            rt = cost_for(sym).round_trip
            out[sym] = (df, 1, 100 * 3 * rt / float(df["close"].mean()), f"{sym} M1 (HistData)")
    try:
        from lab.crypto import load_m5

        g = load_m5("PAXGUSDT", None)
        g = g[g.index >= pd.Timestamp("2024-12-01", tz="UTC")]
        df = np.exp(g[["open", "high", "low", "close"]])
        out["PAXGUSDT"] = (df, 5, 100 * 2 * CRYPTO_COST.round_trip, "PAXG (zlato) M5 (Binance)")
    except FileNotFoundError:
        pass
    return out


def run() -> dict:
    dates = load_dates()
    grouped = E.group_events({k: v["times"] for k, v in dates["events"].items()})
    prices = load_prices()
    cpi = E.proxy_surprises(dates["series"].get("CPIAUCSL", []))
    core = E.proxy_surprises(dates["series"].get("CPILFESL", []))
    report: dict = {
        "generated_at": datetime.now(UTC).isoformat(timespec="seconds"),
        "source": dates["source"],
        "calendar_fetched_at": dates["fetched_at"],
        "instruments": {},
        "labels": {k: v["label"] for k, v in dates["events"].items()},
        "upcoming": [
            {"t0": t.isoformat(), "kind": k, "all": ks} for t, k, ks in grouped if t > pd.Timestamp.now(tz="UTC")
        ][:12],
    }
    pvals, keys = [], []
    for sym, (df, step, cost_pct, label) in prices.items():
        start, end = df.index[0], df.index[-1]
        rows = []
        for t0, kind, kinds in grouped:
            if not (start + pd.Timedelta(hours=1) <= t0 <= end - pd.Timedelta(hours=1)):
                continue
            r = E.analyse_event(df, t0, kind, step)
            if r is None:
                continue
            d = r.as_dict()
            d["all"] = kinds
            if kind == "cpi":
                ref = E.reference_month(t0)
                d["ref_month"] = ref
                d["surprise"] = cpi.get(ref)
                d["core_surprise"] = core.get(ref)
            rows.append(d)
        by_kind: dict[str, list[dict]] = defaultdict(list)
        for d in rows:
            by_kind[d["kind"]].append(d)

        def summ(lst: list[dict]) -> dict:
            car30 = [d["car"]["30"] for d in lst if d["car"].get("30") is not None]
            rr = [d["rr"] for d in lst if d["rr"] is not None]
            vr = [d["vr"] for d in lst if d["vr"] is not None]
            pat = Counter(d["pattern"] for d in lst)
            return {
                "n": len(lst),
                "abs_car30_pct": round(float(np.mean(np.abs(car30))), 4) if car30 else None,
                "impulse_pct": round(float(np.mean([d["impulse_pct"] for d in lst])), 4) if lst else None,
                "rr_median": round(float(np.median(rr)), 2) if rr else None,
                "vr_median": round(float(np.median(vr)), 2) if vr else None,
                "patterns": {k: pat.get(k, 0) for k in ("A", "B", "C", "djelomičan")},
                "reversal_share": round((pat.get("A", 0) + pat.get("B", 0)) / len(lst), 3) if lst else None,
            }

        rules = {}
        for rule in E.RULES:
            st = E.rule_stats([d["trades"][rule] for d in rows if rule in d["trades"]], cost_pct)
            rules[rule] = st
            pvals.append(st.get("p", 1.0))
            keys.append((sym, rule))
        model_rows = [
            (d["surprise"]["z"], d["car"]["30"])
            for d in rows
            if d["kind"] == "cpi" and d.get("surprise") and d["surprise"].get("z") is not None
        ]
        report["instruments"][sym] = {
            "label": label,
            "bar_minutes": step,
            "cost_pct": round(cost_pct, 4),
            "period": [str(start.date()), str(end.date())],
            "n_events": len(rows),
            "overall": summ(rows),
            "by_kind": {k: summ(v) for k, v in sorted(by_kind.items(), key=lambda kv: -len(kv[1]))},
            "rules": rules,
            "cpi_model": E.surprise_model(model_rows),
            "events": rows,
        }
    reject, adj = benjamini_hochberg(pvals) if pvals else (np.zeros(0, bool), np.zeros(0))
    for (sym, rule), rj, pa in zip(keys, reject, adj, strict=True):
        report["instruments"][sym]["rules"][rule]["p_fdr"] = round(float(pa), 4)
        report["instruments"][sym]["rules"][rule]["fdr_ok"] = bool(rj)
    verdicts = {}
    for rule in E.RULES:
        cells = [report["instruments"][s]["rules"][rule] for s in report["instruments"]]
        ok = bool(cells) and all(
            c.get("n", 0) >= MIN_N
            and c.get("mean_pct", 0) > 0
            and (c.get("first_half") or 0) > 0
            and (c.get("second_half") or 0) > 0
            and c.get("fdr_ok")
            for c in cells
        )
        suspicious = any((c.get("win") or 0) > 0.7 for c in cells)
        verdicts[rule] = {"passed": ok, "suspicious": suspicious}
    report["verdicts"] = verdicts
    report["passed_any"] = any(v["passed"] for v in verdicts.values())
    return report


def main() -> None:
    rep = run()
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(rep, ensure_ascii=False))
    for sym, r in rep["instruments"].items():
        o = r["overall"]
        print(
            f"\n{sym} {r['period']} događaja={r['n_events']} trošak={r['cost_pct']}%  |CAR30|={o['abs_car30_pct']}% "
            f"preokret A/B={o['reversal_share']} uzorci={o['patterns']} RR med={o['rr_median']} VR med={o['vr_median']}"
        )
        for k, s in r["by_kind"].items():
            print(
                f"   {k:9s} n={s['n']:3d} |CAR30|={s['abs_car30_pct']} imp={s['impulse_pct']} "
                f"A/B={s['reversal_share']} VR={s['vr_median']}"
            )
        for rule, s in r["rules"].items():
            print(f"   {rule:11s} {s}")
        print("   CPI model:", r["cpi_model"])
    print("\nPresude:", rep["verdicts"])


if __name__ == "__main__":
    main()
