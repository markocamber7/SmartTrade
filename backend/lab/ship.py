"""Write the files the app ships (lab/output/shipped_*.json) for one configuration.

    python -m lab.ship ict_marko-xxxxxxxx

Stats: train/val from the search data; the 2025 year is included but labelled when it was already opened before.
"""

from __future__ import annotations

import json
import sys
from datetime import UTC, datetime

import numpy as np

from engine.simulator import simulate
from engine.stats import summarize
from engine.strategies.registry import generate_signals
from lab import splits
from lab.experiments import ICT_MARKO, ICT_USER, all_configs_through
from lab.run import OUT, SYMBOLS, build_contexts

NAMES = {
    ICT_USER.id: "Markova ICT strategija v1 (H1 FVG → M5 sweep → CISD)",
    ICT_MARKO.id: "Markova strategija v2 (W/D/H4/H1 FVG → sweep + SMT + CISD → limit)",
}


def ship(cid: str) -> None:
    cfgs = {c.id: c for c in all_configs_through(99)}
    cfg = cfgs[cid]
    vault = json.loads(splits.VAULT_FILE.read_text()) if splits.VAULT_FILE.exists() else {"candidates": []}
    clean_test = cid in vault["candidates"]
    trades = []
    r_by: dict[str, list[float]] = {}
    for years, keep in ((splits.SEARCH_YEARS, ("train", "val")), (splits.TEST_YEARS, ("test",))):
        for sym, ctx in build_contexts("real", years).items():
            b = ctx.bars[cfg.entry_tf]
            tr, _ = simulate(b, generate_signals(ctx, cfg), ctx.cost)
            for t in tr:
                per = splits.period_of(int(b.t[t.signal.i]))
                if per not in keep:
                    continue
                r_by.setdefault(f"{sym}/{per}", []).append(t.r)
                trades.append(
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
    cells = {
        f"{s}/{p}": summarize(np.array(r_by.get(f"{s}/{p}", []))) for s in SYMBOLS for p in ("train", "val", "test")
    }
    allr = np.array([t["r"] for t in trades])
    note = (
        "Nijedna strategija nije prošla predregistrirani protokol; ova je označena NEPOTVRĐENO. Statistika uključuje "
        "troškove."
    )
    if not clean_test:
        note += " Godina 2025 je već bila otvorena za raniju verziju, pa njeni brojevi nisu čisti test izvan uzorka."
    shipped = {
        "config": {"family": cfg.family, "params": cfg.params},
        "id": cid,
        "validated": False,
        "name": NAMES.get(cid, cfg.label),
        "stats": {"cells": cells, "pooled_all": summarize(allr)},
        "note": note,
        "test_is_clean": clean_test,
        "generated_at": datetime.now(UTC).isoformat(),
    }
    (OUT / "shipped_strategy.json").write_text(json.dumps(shipped, indent=1))
    (OUT / "shipped_trades.json").write_text(json.dumps(trades))
    (OUT / "ship_override.txt").write_text(cid)
    print("shipped", cid, len(trades), "trades")


if __name__ == "__main__":
    ship(sys.argv[1])
