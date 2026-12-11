"""Krug 172: H4 zlato i EURUSDT s x = NASDAQ, VIX ili DGS2 (pomaknuto 1 dan), mehanika i presuda kruga 169.

PYTHONPATH=. python -m lab.hunt172 <scratchpad> <zlato_nasdaq|zlato_vix|eur_prinos2|eur_vix> [n_ideja]
"""

from __future__ import annotations

import sys
from pathlib import Path

import pandas as pd

from lab import hunt169

AU = hunt169.AU
EU = {"cost": 0.00016, "swap": 0.0001, "split": ("2023-01-01", "2025-01-01", "2026-12-01")}
NEW = {
    "zlato_nasdaq": (AU, ("fred73", "NASDAQCOM", "NASDAQ Composite (jučer)"), "PAXGUSDT"),
    "zlato_vix": (AU, ("fred81", "VIXCLS", "VIX (jučer)"), "PAXGUSDT"),
    "eur_prinos2": (EU, ("fred106", "DGS2", "US 2g prinos (jučer)"), "EURUSDT"),
    "eur_vix": (EU, ("fred81", "VIXCLS", "VIX (jučer)"), "EURUSDT"),
}
for k, (cfg, src, _) in NEW.items():
    hunt169.CLASSES[k] = cfg
    hunt169.XSRC[k] = src
_orig = hunt169.data


def data(sp: Path, cls: str) -> dict[str, pd.DataFrame]:
    if cls not in NEW:
        return _orig(sp, cls)
    sym = NEW[cls][2]
    g = pd.read_pickle(hunt169.O / "hunt140" / f"{sym}_H4.pkl")[["open", "high", "low", "close"]].astype(float)
    g = g[(g.index < hunt169.END) & (g.index.weekday < 5)].copy()
    g["x"] = hunt169._xprev(sp, cls, g.index)
    return {sym[:4]: g.dropna(subset=["x"])}


hunt169.data = data
_orig_main = hunt169.main


def main(sp: str, cls: str, n: int = 1500) -> None:
    hunt169.SEED = "172"
    hunt169.D = hunt169.O / "hunt172"
    _orig_main(sp, cls, n)


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2], int(sys.argv[3]) if len(sys.argv) > 3 else 1500)
