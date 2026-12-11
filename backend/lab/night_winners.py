"""Popis noćnih pobjednika (krugovi 138–144) za papirnato praćenje: samo pravila na Binance podacima.

PYTHONPATH=. python -m lab.night_winners  → lab/output/night_winners.json
"""

from __future__ import annotations

import json
from pathlib import Path

from lab.hunt138 import CLASSES, COINS
from lab.hunt147 import CLASSES as _C147  # noqa: F401  (registrira klase 147/148)
from lab.hunt156 import CLASSES as _C156  # noqa: F401  (registrira klasu 156)
from lab.hunt156 import live_symbols
from lab.hunt162 import CLASSES as _C162  # noqa: F401  (registrira klasu 162)

O = Path(__file__).parent / "output"
SRC = [  # (krug, klasa, datoteka, gramatika, tf, simboli, samo radni dani)
    (138, "kripto", O / "hunt138" / "kripto.json", "138", "D", [f"{c}USDT" for c in COINS], False),
    (139, "kripto", O / "hunt139" / "kripto.json", "139", "D", [f"{c}USDT" for c in COINS], False),
    (140, "zlato", O / "hunt140" / "zlato.json", "139", "H4", ["PAXGUSDT"], True),
    (140, "forex_h4", O / "hunt140" / "forex_h4.json", "139", "H4", ["EURUSDT"], True),
    (150, "zlato", O / "hunt150" / "zlato.json", "139", "H4", ["PAXGUSDT"], True),
    (150, "forex_h4", O / "hunt150" / "forex_h4.json", "139", "H4", ["EURUSDT"], True),
    (157, "zlato", O / "hunt157" / "zlato.json", "139", "H4", ["PAXGUSDT"], True),
    (157, "forex_h4", O / "hunt157" / "forex_h4.json", "139", "H4", ["EURUSDT"], True),
    (175, "zlato", O / "hunt175" / "zlato.json", "139", "H4", ["PAXGUSDT"], True),
    (175, "forex_h4", O / "hunt175" / "forex_h4.json", "139", "H4", ["EURUSDT"], True),
    (147, "kripto_h4", O / "hunt147" / "kripto_h4.json", "139", "H4", [f"{c}USDT" for c in COINS], False),
    (156, "kripto_novi", O / "hunt156" / "kripto_novi.json", "139", "D", live_symbols(), False),
    (162, "kripto_novi_h4", O / "hunt162" / "kripto_novi_h4.json", "139", "H4", live_symbols(), False),
    (163, "kripto_novi_h4", O / "hunt162" / "kripto_novi_h4_163.json", "139", "H4", live_symbols(), False),
    (142, "zlato_h1", O / "hunt140" / "zlato_h1.json", "139", "H1", ["PAXGUSDT"], True),
    (142, "forex_h1", O / "hunt140" / "forex_h1.json", "139", "H1", ["EURUSDT"], True),
]
COST = {
    "zlato_h1": (0.00025, 0.0002),
    "forex_h1": (0.00016, 0.0001),
    "zlato": (0.00025, 0.0002),
    "forex_h4": (0.00016, 0.0001),
}
NOTES = {  # ručne provjere nakon presude (informativno, presuda ostaje) — vidi EXPERIMENTS
    (162, "kripto_novi_h4", 418): "samo četvrtkom; ostali dani i prije 2023 ≈ 0 — moguć prolazni režim",
    (175, "zlato", 1963): "trening 2020–22 ≈ 0 R — ovisi o uzlaznom trendu zlata (2024–26)",
}
LABEL = {
    "kripto": "Kripto",
    "kripto_h4": "Kripto",
    "kripto_novi": "Kripto",
    "kripto_novi_h4": "Kripto",
    "zlato": "Zlato",
    "forex_h4": "Forex",
    "zlato_h1": "Zlato",
    "forex_h1": "Forex",
}


def main() -> None:
    ctrl = {}
    rep = O / "night_report.json"
    if rep.exists():
        for r in json.loads(rep.read_text()):
            if "id" in r:
                ctrl[(r["krug"], r["klasa"], r["id"])] = r["kontrola_test"]
    rank = {}
    rk = O / "night_rank.json"
    if rk.exists():
        for r in json.loads(rk.read_text()):
            t = r["test"]
            rank[(r["krug"], r["klasa"], r["id"])] = {
                "max_dd_r": t.get("max_dd_r"),
                "sum_r": t.get("sum_r"),
                "per_month": t.get("per_month"),
                "last12_n": t.get("last12_n"),
                "last12_mean_r": t.get("last12_mean_r"),
                "double_cost_mean_r": r.get("dvostruki_trosak_mean_r"),
            }
    cc = O / "cluster_check.json"
    if cc.exists():
        for r in json.loads(cc.read_text()):
            k = (r["krug"], r["klasa"], r["id"])
            if k in rank:
                rank[k]["p_month_sum"] = r["p_month_sum"]
                rank[k]["pos_months"] = r["pos_months"]
    for sf, cl in (
        ("shift158.json", "zlato"),
        ("shift159.json", "kripto_h4"),
        ("shift160.json", "kripto"),
        ("shift175.json", "zlato"),
    ):
        if (O / sf).exists():
            for r in json.loads((O / sf).read_text()):
                k = (r["krug"], cl, r["id"])
                if k in rank:
                    sh = [v["mean_r"] or 0 for kk, v in r["pomaci"].items() if kk != "+0h"]
                    rank[k]["shift_ok"] = bool(r["robusno"])
                    rank[k]["shift_ratio"] = float(sum(sh) / len(sh) / r["original_test"]["mean_r"])
    out = []
    for rnd, cls, f, gram, tf, syms, wd in SRC:
        if not f.exists():
            continue
        cost, swap = COST.get(cls, (CLASSES.get(cls, {}).get("cost"), CLASSES.get(cls, {}).get("swap")))
        for r in json.loads(f.read_text()):
            if r["result"]["verdict"] not in ("prošao", "sumnja na grešku"):
                continue
            out.append(
                {
                    "key": f"{rnd}-{cls}-{r['id']}",
                    "round": rnd,
                    "class": LABEL[cls],
                    "id": r["id"],
                    "text": r["text"] if tf == "D" else r["text"].replace(" dana", f" svijeća ({tf})"),
                    "idea": r["idea"],
                    "grammar": gram,
                    "tf": tf,
                    "symbols": syms,
                    "weekdays_only": wd,
                    "cost": cost,
                    "swap": swap,
                    "train": r["result"]["train"],
                    "valid": r["result"]["valid"],
                    "test": r["result"]["test"],
                    "manual_check": r["result"]["verdict"] == "sumnja na grešku",
                    "note": NOTES.get((rnd, cls, r["id"])),
                    "control": ctrl.get((rnd, cls, r["id"])),
                    "rank": rank.get((rnd, cls, r["id"])),
                }
            )
    (O / "night_winners.json").write_text(json.dumps(out, indent=1, default=float))
    print(len(out), "pobjednika")


if __name__ == "__main__":
    main()
