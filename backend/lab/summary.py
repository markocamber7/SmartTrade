"""Build lab/output/lab_summary.json for the app's Laboratorij and Krivulje screens.

Reads the per-trade R caches of every search round (FX, crypto, gold), the sealed test results and the crypto
universe replications. Nothing is invented: every number in the summary comes from these files. Run after a round:

    python -m lab.summary
"""

from __future__ import annotations

import json
import pickle
import re
import zipfile
from datetime import UTC, datetime
from pathlib import Path

import numpy as np

OUT = Path(__file__).parent / "output"
CACHE = OUT / "cache"
DOCS = Path(__file__).resolve().parents[2] / "docs" / "EXPERIMENTS.md"
HIST = Path(__file__).resolve().parents[2] / "data" / "histdata"
MIN_TRADES = 30
IS_POINTS, OOS_POINTS = 48, 24


def _family(cid: str) -> str:
    return cid.rsplit("-", 1)[0]


def idea_kind(family: str) -> str:
    if family.startswith(("ict", "quarterly", "sb_", "silver", "turtle", "crt", "judas")):
        return "ict"
    if family in ("cvd_div", "delta_climax", "cvd_trend") or "delta" in family:
        return "orderflow"
    if family.startswith(("orb", "asia", "nr7", "breakout", "donchian")):
        return "proboj"
    if family in ("tsmom", "ma_cross", "trend", "daily_trend") or "trend" in family:
        return "trend"
    return "ostalo"


def _curve(per_symbol: list[np.ndarray], points: int) -> list[float]:
    """Sum of each symbol's cumulative R, sampled on a common 0..1 trade-progress axis."""
    xs = np.linspace(0, 1, points)
    total = np.zeros(points)
    for r in per_symbol:
        if len(r) == 0:
            continue
        c = np.concatenate([[0.0], np.cumsum(r)])
        total += np.interp(xs, np.linspace(0, 1, len(c)), c)
    return [round(float(v), 3) for v in total]


def _reason(cells: dict[str, np.ndarray]) -> str | None:
    if any(len(v) < MIN_TRADES for v in cells.values()):
        return "Premalo tradeova (< 30)"
    train = np.concatenate([v for k, v in cells.items() if k.endswith("train")])
    val = np.concatenate([v for k, v in cells.items() if k.endswith("val")])
    if train.mean() <= 0:
        return "Negativan R nakon troškova"
    if val.mean() <= 0 or any(v.mean() <= 0 for v in cells.values()):
        return "Pada na validaciji"
    return None


def _load_caches() -> list[dict]:
    rows: list[dict] = []
    for pth in sorted(CACHE.glob("*_round*_r.pkl")):
        m = re.match(r"(real|crypto|gold|rw0|rw)_round(\d+)_r\.pkl", pth.name)
        if not m:
            continue
        market, rnd = m.group(1), int(m.group(2))
        data = pickle.loads(pth.read_bytes())
        for cid, res in data.items():
            cells = {f"{s}/{p}": np.asarray(res[s].get(p, []), dtype=float) for s in res for p in ("train", "val")}
            per_sym = [np.concatenate([cells[f"{s}/train"], cells[f"{s}/val"]]) for s in res]
            rows.append(
                {
                    "id": cid,
                    "market": {"real": "fx"}.get(market, market),
                    "round": rnd,
                    "family": _family(cid),
                    "cells": cells,
                    "per_sym": per_sym,
                }
            )
    return rows


def _histdata_rows() -> dict:
    out: dict[str, int] = {}
    for z in sorted(HIST.glob("HISTDATA_COM_ASCII_*_M1*.zip")):
        sym = z.name.split("_")[3]
        try:
            with zipfile.ZipFile(z) as zf:
                csv = next(n for n in zf.namelist() if n.endswith(".csv"))
                with zf.open(csv) as f:
                    n = sum(1 for _ in f)
        except (OSError, StopIteration, zipfile.BadZipFile):
            continue
        out[sym] = out.get(sym, 0) + n
    return out


def _events() -> list[dict]:
    if not DOCS.exists():
        return []
    ev = []
    for line in DOCS.read_text(encoding="utf-8").splitlines():
        m = re.match(r"## Krug ([\d/]+) — ishod:?\s*(.*)", line)
        if m:
            txt = re.sub(r"\*\*", "", m.group(2)).strip() or "ishod zapisan"
            ok = "PROLAZ" in txt
            ev.append({"round": m.group(1), "kind": "PROLAZ" if ok else "ODBIJENO", "text": txt})
    return ev[-12:][::-1]


def build() -> dict:
    rows = _load_caches()
    real = [r for r in rows if r["market"] in ("fx", "crypto", "gold")]
    control = [r for r in rows if r["market"] in ("rw", "rw0")]
    reasons: dict[str, int] = {}
    n_filter = 0
    curves = []
    forward_ids = set()
    refs = OUT / "forward_backtest_refs.json"
    if refs.exists():
        forward_ids = {v.get("id") for v in json.loads(refs.read_text()).values() if isinstance(v, dict)}

    tests: dict[str, dict] = {}
    for name, market in (("test_results.json", "fx"), ("crypto_test_results.json", "crypto")):
        p = OUT / name
        if p.exists():
            for cid, t in json.loads(p.read_text()).items():
                tests[cid] = {"market": market, **t}

    for r in real:
        why = _reason(r["cells"])
        if why:
            reasons[why] = reasons.get(why, 0) + 1
        else:
            n_filter += 1
        allr = np.concatenate(list(r["cells"].values()))
        if len(allr) < MIN_TRADES:
            continue
        is_curve = _curve(r["per_sym"], IS_POINTS)
        is_curve = [round(v - is_curve[-1], 3) for v in is_curve]  # every line meets 0 at the IS/OOS border
        t = tests.get(r["id"])
        oos = None
        outcome = "ispod_praga" if why else "prosla_filter"
        if t is not None:
            oos = _curve([np.asarray(v, dtype=float) for v in t["r"].values()], OOS_POINTS)
            outcome = "odobrena" if t.get("passes_test") else "pala_oos"
            reasons["Pada na neviđenoj godini"] = reasons.get("Pada na neviđenoj godini", 0) + (
                0 if t.get("passes_test") else 1
            )
        elif r["id"] in forward_ids:
            outcome = "test_tece"
        curves.append(
            {
                "id": r["id"],
                "market": r["market"],
                "round": r["round"],
                "kind": idea_kind(r["family"]),
                "n_is": int(len(allr)),
                "mean_r_is": round(float(allr.mean()), 4),
                "mean_r_oos": round(float(np.mean(np.concatenate([np.asarray(v) for v in t["r"].values()]))), 4)
                if t is not None and sum(len(v) for v in t["r"].values()) > 0
                else None,
                "outcome": outcome,
                "is": is_curve,
                "oos": oos,
            }
        )

    # locked crypto daily-trend rule: replicated on two unseen coin universes (rounds 14 and 19)
    book = []
    for rnd, fn in ((14, "round14_crypto_universe.json"), (19, "round19_crypto_universe2.json")):
        p = OUT / fn
        if p.exists():
            d = json.loads(p.read_text())
            pooled = d.get("pooled", {})
            book.append(
                {
                    "round": rnd,
                    "name": "Kripto dnevni trend (zaključano pravilo)",
                    "n": pooled.get("n"),
                    "mean_r": pooled.get("mean_r"),
                    "win": pooled.get("win"),
                    "p": d.get("p"),
                    "passes": bool(d.get("passes")),
                }
            )
    ts = OUT / "target_search_real.json"
    n_random = json.loads(ts.read_text()).get("n_configs", 0) if ts.exists() else 0
    approved = 1 if any(b["passes"] for b in book) else 0  # one locked rule, replicated twice

    curves.sort(key=lambda c: (c["outcome"] == "ispod_praga", c["id"]))
    return {
        "generated_at": datetime.now(UTC).isoformat(),
        "configs_real": len(real),
        "configs_random_search": n_random,
        "configs_control": len(control),
        "passed_filter": n_filter,
        "tests_opened": len(tests),
        "passed_test": sum(1 for t in tests.values() if t.get("passes_test")),
        "approved": approved,
        "rejection_reasons": sorted(reasons.items(), key=lambda kv: -kv[1]),
        "by_market": {m: sum(1 for r in real if r["market"] == m) for m in ("fx", "crypto", "gold")},
        "histdata_m1_rows": _histdata_rows(),
        "strategy_book": book,
        "events": _events(),
        "curves": curves,
        "note": (
            "Krivulje: zbroj kumulativnog R po simbolu na zajedničkoj osi napretka (redni broj tradea, ne vrijeme). "
            "Sve linije su s troškovima; OOS postoji samo za konfiguracije kojima je test razdoblje otvoreno."
        ),
    }


def main() -> None:
    s = build()
    (OUT / "lab_summary.json").write_text(json.dumps(s, ensure_ascii=False))
    print(
        "configs",
        s["configs_real"],
        "filter",
        s["passed_filter"],
        "tests",
        s["tests_opened"],
        "curves",
        len(s["curves"]),
        "reasons",
        s["rejection_reasons"],
    )


if __name__ == "__main__":
    main()
