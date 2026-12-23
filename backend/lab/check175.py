"""Ručna provjera prolaza kruga 175 (zlato #1963): mjesečni p, pomaknute svijeće, susjedi, godine, bez RSI uvjeta,
preklapanje s postojećim zlatnim pravilima (140-993, 140-186, 150-801), nasumični long ulazi u istom razdoblju.

PYTHONPATH=. python -m lab.check175  → lab/output/check175.json
"""

from __future__ import annotations

import json
import random
from pathlib import Path

import numpy as np
import pandas as pd

from lab import hunt as H
from lab import hunt139 as L
from lab.cluster_check import monthly_sum_p
from lab.hunt138 import trade_list
from lab.hunt140 import CLASSES, data
from lab.shift158 import RULES, bars

O = Path(__file__).parent / "output"
A, B = pd.Timestamp("2025-01-01", tz="UTC"), pd.Timestamp("2026-12-01", tz="UTC")
RID = 1963


def test_trades(df: pd.DataFrame, idea: dict) -> list[dict]:
    c = CLASSES["zlato"]
    return [t for t in trade_list(df, idea, c["cost"], c["swap"], L.signals(df, idea)) if A <= t["signal_ts"] < B]


def main() -> None:
    r = next(x for x in json.loads((O / "hunt175" / "zlato.json").read_text()) if x["id"] == RID)
    idea = r["idea"]
    df = data("zlato")["PAXGUSDT"]
    out: dict = {"pravilo": r["text"], "idea": idea, "test": r["result"]["test"]}
    tt = test_trades(df, idea)
    out["mjesecno"] = {
        k: v for k, v in monthly_sum_p([(t["signal_ts"], t["net_r"]) for t in tt], A, B).items() if k != "monthly"
    }
    out["po_godini"] = {
        str(y): [len(g), float(np.mean(g))]
        for y, g in pd.Series([t["net_r"] for t in tt], index=[t["signal_ts"].year for t in tt])
        .groupby(level=0)
        .apply(list)
        .items()
    }
    out["pomaci"] = {f"+{k}h": H.stats([t["net_r"] for t in test_trades(bars(k), idea)]) for k in range(4)}
    nb = L.neighbours(idea)
    nres = [H.stats([t["net_r"] for t in test_trades(df, n)]) for n in nb]
    out["susjedi_test"] = {
        "n": len(nres),
        "pozitivno": sum((x["mean_r"] or 0) > 0 for x in nres),
        "mean_r": [x["mean_r"] for x in nres],
    }
    base = {**idea, "entry": [c for c in idea["entry"] if c["kind"] != "rsi_above"]}
    if base:
        out["bez_rsi"] = H.stats([t["net_r"] for t in test_trades(df, base)])
    # nasumični long ulazi s istim izlazima, isti broj trejdova, u test razdoblju (1000 ponavljanja)
    rng = random.Random(175)
    idx = np.where((df.index >= A) & (df.index < B))[0]
    means = []
    for _ in range(1000):
        sig = np.zeros(len(df), dtype=int)
        sig[rng.sample(list(idx[:-10]), len(tt))] = 1
        c = CLASSES["zlato"]
        tr = [t["net_r"] for t in trade_list(df, idea, c["cost"], c["swap"], sig) if A <= t["signal_ts"] < B]
        means.append(np.mean(tr) if tr else 0)
    m = float(np.mean([t["net_r"] for t in tt]))
    out["nasumicni_long"] = {
        "mean": float(np.mean(means)),
        "p95": float(np.percentile(means, 95)),
        "p": float(np.mean(np.array(means) >= m)),
    }
    ts = {t["signal_ts"] for t in tt}
    over = {}
    for rnd, f, rid in RULES:
        o = next(x for x in json.loads(f.read_text()) if x["id"] == rid)
        ots = {t["signal_ts"] for t in test_trades(df, o["idea"])}
        over[f"{rnd}-{rid}"] = len(ts & ots) / max(1, len(ts))
    out["preklapanje"] = over
    print(json.dumps({k: v for k, v in out.items() if k not in ("idea",)}, indent=1, default=float))
    (O / "check175.json").write_text(json.dumps(out, indent=1, default=float))
    sh = {
        "krug": 175,
        "id": RID,
        "pravilo": r["text"],
        "original_test": r["result"]["test"],
        "pomaci": out["pomaci"],
        "robusno": all((out["pomaci"][f"+{k}h"]["mean_r"] or 0) > 0 for k in (1, 2, 3)),
    }
    (O / "shift175.json").write_text(json.dumps([sh], indent=1, default=float))


if __name__ == "__main__":
    main()
