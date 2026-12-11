"""Builds docs/STRATEGY_REPORT.md and the files the app ships (lab/output/shipped_*.json).

python -m lab.report select          # candidates for the one-time test (pre-registered rule)
python -m lab.report write           # after `lab.run test`: report + shipped strategy files
"""

from __future__ import annotations

import json
import pickle
import sys
from collections import defaultdict
from datetime import UTC, datetime
from pathlib import Path

import numpy as np

from engine.costs import ZERO_COST
from engine.simulator import simulate
from engine.stats import summarize
from engine.strategies.registry import StrategyConfig, generate_signals
from lab import splits
from lab.experiments import ICT_USER, ROUNDS, all_configs_through
from lab.run import CACHE, OUT, SYMBOLS, build_contexts, evaluate

LAST_ROUND = max(ROUNDS)
DOCS = Path(__file__).resolve().parents[2] / "docs"


def _fmt(v, d=3, sign=True):
    if v is None or (isinstance(v, float) and np.isnan(v)):
        return "—"
    return f"{v:+.{d}f}" if sign else f"{v:.{d}f}"


def _ci(c):
    return f"[{_fmt(c[0], 2)}, {_fmt(c[1], 2)}]" if c and c[0] is not None else "—"


def select_candidates() -> dict:
    ev = evaluate("real", LAST_ROUND)
    passing = [r for r in ev["rows"] if r["passes"]]
    if passing:
        cands = sorted(passing, key=lambda r: -r["pooled"]["ci"][0])[:3]
        mode = "candidates"
    else:
        # pre-registered: best by the lower bound of the 95 % bootstrap CI (computed for the top 40 rows)
        top = [r for r in ev["rows"][:40] if r["id"] != ICT_USER.id]
        best = sorted(top, key=lambda r: -r["pooled"]["ci"][0])[:2]
        cands = [next(r for r in ev["rows"] if r["id"] == ICT_USER.id), *best]
        mode = "descriptive"
    return {"mode": mode, "ids": [r["id"] for r in cands], "labels": [r["label"] for r in cands]}


def _all_r(dataset: str) -> dict[str, dict]:
    rs: dict[str, dict] = {}
    for r in sorted(ROUNDS):
        p = CACHE / f"{dataset}_round{r}_r.pkl"
        if p.exists():
            rs.update(pickle.loads(p.read_bytes()))
    return rs


def _assumption_effects(ev_rows: list[dict]) -> list[tuple[str, float, int, float]]:
    """Paired comparison of configs that differ in exactly one axis (pooled train+val mean R)."""
    by_label = {}
    cfgs = {c.id: c for c in all_configs_through(LAST_ROUND)}
    for r in ev_rows:
        by_label[json.dumps({"f": cfgs[r["id"]].family, **cfgs[r["id"]].params}, sort_keys=True)] = r
    out = []
    for axis, a, b, name in [
        ("session", "zg", "all", "Ulaz samo 09–16 Zagreb (vs. cijeli dan)"),
        ("exit", "liq", "rr2", "Cilj = najbliža likvidnost RR≥2 (vs. fiksni RR 2)"),
        ("be", True, False, "Break-even na 1R (vs. bez)"),
        ("partial", True, None, "Parcijalni TP 50 % na 1R (vs. bez)"),
        ("min_zone", 0.5, None, "Min. FVG zona 0,5×ATR (vs. bez minimuma)"),
        ("tf", "M15", "M5", "Ulaz M15 (vs. M5)"),
        ("entry", "limit", None, "Limit ulaz na CISD razini (vs. market)"),
    ]:
        diffs, wins = [], 0
        for key, r in by_label.items():
            d = json.loads(key)
            if d.get(axis) != a:
                continue
            other = dict(d)
            if b is None:
                other.pop(axis)
            else:
                other[axis] = b
            if axis == "min_zone":
                other.pop("partial", None) if not d.get("partial") else None
            o = by_label.get(json.dumps(other, sort_keys=True))
            if o is None or r["pooled"]["mean_r"] is None or o["pooled"]["mean_r"] is None:
                continue
            diff = r["pooled"]["mean_r"] - o["pooled"]["mean_r"]
            diffs.append(diff)
            wins += diff > 0
        if diffs:
            out.append((name, float(np.mean(diffs)), len(diffs), wins / len(diffs)))
    return out


def gross_edge(cfgs: list[StrategyConfig]) -> dict[str, dict]:
    """Same configs on the same real train+val data without costs (descriptive only, not used for selection)."""
    ctxs = build_contexts("real", splits.SEARCH_YEARS)
    for c in ctxs.values():
        c.cost = ZERO_COST
        c._cache.clear()
    out = {}
    for cfg in cfgs:
        rr = []
        for ctx in ctxs.values():
            tr, _ = simulate(ctx.bars[cfg.entry_tf], generate_signals(ctx, cfg), ZERO_COST)
            rr += [t.r for t in tr]
        out[cfg.id] = summarize(np.array(rr), with_ci=True)
    return out


def write() -> None:
    if not splits.test_is_unsealed():
        raise SystemExit("Test još nije otvoren (python -m lab.run test ...).")
    vault = json.loads(splits.VAULT_FILE.read_text())
    test = json.loads((OUT / "test_results.json").read_text())
    ev = evaluate("real", LAST_ROUND)
    ev_rw = evaluate("rw", LAST_ROUND)
    ev_rw0 = evaluate("rw0", LAST_ROUND)
    cfgs = {c.id: c for c in all_configs_through(LAST_ROUND)}
    n_per_round = {r: len(v) for r, v in ROUNDS.items()}
    passed_test = [cid for cid, t in test.items() if t["passes_test"]]
    ship_id = passed_test[0] if (passed_test and ev["n_pass"] > 0) else ICT_USER.id
    validated = ship_id in passed_test and ev["n_pass"] > 0
    ship_cfg = cfgs[ship_id]

    # ---------- shipped strategy files for the app
    rs = _all_r("real")
    ship_cells = {}
    for sym in SYMBOLS:
        for p in ("train", "val"):
            ship_cells[f"{sym}/{p}"] = summarize(np.array(rs[ship_id][sym].get(p, [])))
        ship_cells[f"{sym}/test"] = test[ship_id]["cells"][sym] if ship_id in test else summarize(np.array([]))
    all_r = [x for sym in SYMBOLS for p in ("train", "val") for x in rs[ship_id][sym].get(p, [])]
    if ship_id in test:
        all_r += [x for sym in SYMBOLS for x in test[ship_id]["r"][sym]]
    shipped = {
        "config": {"family": ship_cfg.family, "params": ship_cfg.params},
        "id": ship_id,
        "validated": validated,
        "name": "Markova ICT strategija (H1 FVG → M5 sweep → CISD)" if ship_id == ICT_USER.id else ship_cfg.label,
        "stats": {
            "cells": ship_cells,
            "pooled_all": summarize(np.array(all_r)),
            "pooled_test": test.get(ship_id, {}).get("pooled"),
        },
        "note": (
            "Prošla je predregistrirani test."
            if validated
            else "Nijedna strategija nije prošla predregistrirani protokol; ovo je Markova ICT strategija označena kao "
            "NEPOTVRĐENO. Statistika uključuje troškove."
        ),
        "generated_at": datetime.now(UTC).isoformat(),
    }
    (OUT / "shipped_strategy.json").write_text(json.dumps(shipped, indent=1))
    _write_shipped_trades(ship_cfg)

    # ---------- report
    L: list[str] = []
    w = L.append
    w("# Izvještaj o traženju strategije\n")
    w(
        f"*Generirano: {datetime.now(UTC):%Y-%m-%d %H:%M} UTC, `python -m lab.report write`. Predregistracija: "
        "`docs/EXPERIMENTS.md`.*\n"
    )
    w("## Sažetak\n")
    if validated:
        w(f"**Strategija `{ship_cfg.label}` prošla je predregistrirani protokol i test godinu.**\n")
    else:
        w(
            "**Nijedna strategija nije prošla predregistrirani protokol.** Od "
            f"{ev['n_configs']} isprobanih konfiguracija (3 kruga), **{ev['n_basic_pass']}** je ispunilo osnovni "
            "kriterij (pozitivan prosjek R nakon troškova na oba instrumenta u train i validaciji, n ≥ 30), a "
            f"**{ev['n_pass']}** ga je ispunilo i nakon Benjamini–Hochberg korekcije. To je legitiman, negativan "
            "rezultat: uz konzervativne troškove i bez gledanja u test godinu, nijedna od testiranih ICT/SMC ideja ni "
            "vlastitih prijedloga nema dokazivo pozitivnu očekivanu vrijednost na EURUSD/GBPUSD 2022–2024.\n"
        )
        w(
            "Aplikacija zato isporučuje Markovu ICT strategiju s oznakom **NEPOTVRĐENO** i uz svaki signal prikazuje "
            "njenu backtest statistiku (pravilo 3.3).\n"
        )
    w("## Postav\n")
    w("| | |\n|---|---|")
    w("| Podaci | HistData M1 bid, EURUSD i GBPUSD, 2022–2025, EST→UTC |")
    w(f"| Podjela | train 2022–2023 · validacija 2024 · test 2025 (otvoren jednom: {vault['opened_at'][:16]} UTC) |")
    w("| Troškovi | EURUSD 1,2 + 0,3 pipa; GBPUSD 1,6 + 0,4 pipa (spread + slippage po market/stop izvršenju) |")
    w(
        f"| Konfiguracija | krug 1: {n_per_round.get(1, 0)}, krug 2: {n_per_round.get(2, 0)}, krug 3: "
        f"{n_per_round.get(3, 0)} — ukupno {ev['n_configs']} |"
    )
    w("| Kriterij | n ≥ 30 i Ø R > 0 u svakoj ćeliji (2 instrumenta × train/val) + BH-FDR q = 0,05 |\n")

    w("## Kontrola lažnih otkrića (random walk)\n")
    w(
        "Isti postupak na random walku (stvarna vremenska mreža, stvarna volatilnost po minuti u tjednu, 32 pod-koraka):\n"
    )
    w("| Skup | Konfiguracija | Prolaz osnovnog kriterija (naivno) | Prolaz nakon BH-FDR |\n|---|---|---|---|")
    w(f"| Random walk, bez troškova | {ev_rw0['n_configs']} | {ev_rw0['n_basic_pass']} | {ev_rw0['n_pass']} |")
    w(f"| Random walk, s troškovima | {ev_rw['n_configs']} | {ev_rw['n_basic_pass']} | {ev_rw['n_pass']} |")
    w(f"| **Stvarni podaci** | {ev['n_configs']} | {ev['n_basic_pass']} | {ev['n_pass']} |\n")
    w(
        f'Bez korekcije bi na čistom šumu (bez troškova) "pobijedilo" {ev_rw0["n_basic_pass"]} konfiguracija '
        f"({100 * ev_rw0['n_basic_pass'] / max(ev_rw0['n_configs'], 1):.1f} %) — to je stopa lažnih otkrića naivnog "
        "pristupa. FDR korekcija ih svodi na 0, što znači da laboratorij ne proizvodi lažne pobjednike iznad očekivanog.\n"
    )
    w(
        "Napomena o diskretizaciji: s grubim generatorom (4 pod-koraka po minuti) zero-cost random walk je davao "
        '+0,01…+0,04 R jer se stop izvršava točno na razini dok diskretni put "preskoči" razinu. Kontrolirani test '
        "(`tests/test_null_drift.py`): +0,0375 R (5,7 SE) s 4 pod-koraka naspram +0,008 R (1,2 SE) sa 64. U stvarnim "
        "podacima isti efekt pokriva modelirani slippage.\n"
    )

    w("## Najbolje konfiguracije na train + validaciji\n")
    w("Rangirano po donjoj granici 95 % intervala pouzdanosti prosjeka R (spojeno, oba instrumenta).\n")
    w(
        "| # | Konfiguracija | n | Win | Ø R | 95 % CI | Max DD (R) | p | p (BH) | ćelije > 0 |\n"
        "|---|---|---|---|---|---|---|---|---|---|"
    )
    for k, r in enumerate(ev["rows"][:15], 1):
        ps = r["pooled"]
        pos = sum(1 for c in r["cells"].values() if (c["mean_r"] or 0) > 0)
        w(
            f"| {k} | `{r['label']}` | {ps['n']} | {_fmt(ps['win'], 2, False)} | {_fmt(ps['mean_r'])} | {_ci(ps['ci'])} "
            f"| {_fmt(ps['max_dd_r'], 1, False)} | {r['p']:.3f} | {r['p_bh']:.2f} | {pos}/4 |"
        )
    w("")
    fam = defaultdict(list)
    for r in ev["rows"]:
        if r["pooled"]["n"]:
            fam[r["family"]].append(r["pooled"]["mean_r"])
    w("### Po obiteljima (train + val, nakon troškova)\n")
    w("| Obitelj | Konfiguracija | Najbolji Ø R | Medijan Ø R |\n|---|---|---|---|")
    for f, ms in sorted(fam.items(), key=lambda kv: -np.median(kv[1])):
        w(f"| {f} | {len(ms)} | {_fmt(max(ms))} | {_fmt(float(np.median(ms)))} |")
    w("")

    w("## Markove pretpostavke (provjera, ne vjerovanje)\n")
    w("Uparene usporedbe konfiguracija koje se razlikuju samo u jednoj osi (train + val, Ø R spojeno):\n")
    w("| Pretpostavka | Ø razlika R | Parova | Udio parova gdje pomaže |\n|---|---|---|---|")
    for name, md, npairs, share in _assumption_effects(ev["rows"]):
        w(f"| {name} | {_fmt(md)} | {npairs} | {share * 100:.0f} % |")
    w("")
    u = next(r for r in ev["rows"] if r["id"] == ICT_USER.id)
    w(
        f"**`ICT_USER`** (`{ICT_USER.label}`) na train + val: n = {u['pooled']['n']}, win "
        f"{_fmt(u['pooled']['win'], 2, False)}, Ø R {_fmt(u['pooled']['mean_r'])}, 95 % CI {_ci(u['pooled']['ci'])}.\n"
    )
    w("| Ćelija | n | Win | Ø R | Max DD |\n|---|---|---|---|---|")
    for k, c in u["cells"].items():
        w(f"| {k} | {c['n']} | {_fmt(c['win'], 2, False)} | {_fmt(c['mean_r'])} | {_fmt(c['max_dd_r'], 1, False)} |")
    w("")
    gross = gross_edge([ICT_USER] + [cfgs[i] for i in vault["candidates"] if i != ICT_USER.id])
    w('### Bruto (bez troškova) — koliko troškovi "pojedu"\n')
    w(
        "Deskriptivno, ne koristi se za odabir: iste konfiguracije na istim train+val podacima bez spreada i slippagea.\n"
    )
    w("| Konfiguracija | n | Ø R bruto | 95 % CI |\n|---|---|---|---|")
    for cid, g in gross.items():
        w(f"| `{cfgs[cid].label}` | {g['n']} | {_fmt(g['mean_r'])} | {_ci(g['ci'])} |")
    w("")

    w("## Test godina 2025 (otvorena jednom)\n")
    w(f"Način: **{'kandidati' if vault['reason'].startswith('candidates') else 'deskriptivno'}** — {vault['reason']}\n")
    w("| Konfiguracija | Instrument | n | Win | Ø R | 95 % CI | Max DD | Prolaz |\n|---|---|---|---|---|---|---|---|")
    for t in test.values():
        for sym in SYMBOLS:
            c = t["cells"][sym]
            w(
                f"| `{t['label']}` | {sym} | {c['n']} | {_fmt(c['win'], 2, False)} | {_fmt(c['mean_r'])} | {_ci(c['ci'])} "
                f"| {_fmt(c['max_dd_r'], 1, False)} | |"
            )
        ps = t["pooled"]
        w(
            f"| ↳ spojeno | oba | {ps['n']} | {_fmt(ps['win'], 2, False)} | {_fmt(ps['mean_r'])} | {_ci(ps['ci'])} | "
            f"{_fmt(ps['max_dd_r'], 1, False)} | {'DA' if t['passes_test'] else 'NE'} (p = {t['p']:.3f}) |"
        )
    w("")
    w("## Zaključak\n")
    concl = OUT / "report_conclusion.md"
    w(
        concl.read_text()
        if concl.exists()
        else "_(zaključak se piše nakon pregleda brojki: lab/output/report_conclusion.md)_\n"
    )
    r4 = OUT / "report_round4.md"
    if r4.exists():
        w(r4.read_text())
    w("## Ograničenja\n")
    w(
        "- Samo dva, jako korelirana instrumenta (EURUSD, GBPUSD); USDJPY, zlato i indeks nisu bili dostupni "
        '(BLOCKERS B3). Kriterij "više instrumenata" je zato ispunjen minimalno.\n'
        "- 4 godine podataka; validacija i test su po jedna godina (~30–90 tradeova po ćeliji za mnoge strategije), pa "
        "je snaga testa za male rubove (< 0,1 R) ograničena.\n"
        "- HistData je bid bez stvarnog spreada; spread/slippage su modelirani konstantno (u vijestima je stvarni spread "
        "veći, što bi rezultate dodatno pogoršalo).\n"
        "- ICT pojmovi nemaju jedinstvenu definiciju; testirane su eksplicitne, razumne definicije iz `EXPERIMENTS.md`. "
        "Drugačija definicija je nova hipoteza i treba novi, predregistrirani test na novim podacima.\n"
    )
    (DOCS / "STRATEGY_REPORT.md").write_text("\n".join(L))
    override = OUT / "ship_override.txt"
    if override.exists():
        from lab.ship import ship

        ship(override.read_text().strip())
    shipped_now = override.read_text().strip() if override.exists() else ship_id
    print("wrote docs/STRATEGY_REPORT.md; shipped:", shipped_now, "validated" if validated else "NEPOTVRĐENO")


def _write_shipped_trades(cfg: StrategyConfig) -> None:
    """All trades of the shipped config on real data (train/val from the search data, test from the test years)."""
    rows = []
    for years, keep in ((splits.SEARCH_YEARS, ("train", "val")), (splits.TEST_YEARS, ("test",))):
        ctxs = build_contexts("real", years)
        for sym, ctx in ctxs.items():
            b = ctx.bars[cfg.entry_tf]
            trades, _ = simulate(b, generate_signals(ctx, cfg), ctx.cost)
            for t in trades:
                per = splits.period_of(int(b.t[t.signal.i]))
                if per not in keep:
                    continue
                rows.append(
                    {
                        "symbol": sym,
                        "period": per,
                        "direction": t.direction,
                        "signal_time": int(b.t[t.signal.i]),
                        "fill_time": int(b.t[t.fill_i]),
                        "exit_time": int(b.t[t.exit_i]),
                        "entry": t.signal.entry,
                        "stop": t.signal.stop,
                        "target": t.signal.target,
                        "entry_fill": t.entry_fill,
                        "exit_fill": t.exit_fill,
                        "r": round(t.r, 4),
                        "exit_reason": t.exit_reason,
                    }
                )
    (OUT / "shipped_trades.json").write_text(json.dumps(rows))


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else "select"
    if cmd == "select":
        print(json.dumps(select_candidates(), indent=1))
    else:
        write()
