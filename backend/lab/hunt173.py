"""Krug 173: H4 zlato i EURUSDT s x = BTCUSDT H4 zatvaranje iste svijeće; mehanika i presuda kruga 169.

PYTHONPATH=. python -m lab.hunt173 <scratchpad> <zlato_btc|eur_btc> [n_ideja]
"""

from __future__ import annotations

import sys
from pathlib import Path

import pandas as pd

from lab import hunt169, hunt172

NEW = {"zlato_btc": (hunt169.AU, "PAXGUSDT"), "eur_btc": (hunt172.EU, "EURUSDT")}
for k, (cfg, _) in NEW.items():
    hunt169.CLASSES[k] = cfg
    hunt169.XSRC[k] = ("", "", "BTC")
_prev = hunt169.data


def data(sp: Path, cls: str) -> dict[str, pd.DataFrame]:
    if cls not in NEW:
        return _prev(sp, cls)
    sym = NEW[cls][1]
    btc = pd.read_pickle(hunt169.O / "hunt147" / "BTCUSDT_H4.pkl")["close"].astype(float)
    g = pd.read_pickle(hunt169.O / "hunt140" / f"{sym}_H4.pkl")[["open", "high", "low", "close"]].astype(float)
    g = g[(g.index < hunt169.END) & (g.index.weekday < 5)].copy()
    g["x"] = btc.reindex(g.index)
    return {sym[:4]: g.dropna(subset=["x"])}


hunt169.data = data


def main(sp: str, cls: str, n: int = 1500) -> None:
    hunt169.SEED = "173"
    hunt169.D = hunt169.O / "hunt173"
    hunt169.main(sp, cls, n)


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2], int(sys.argv[3]) if len(sys.argv) > 3 else 1500)
