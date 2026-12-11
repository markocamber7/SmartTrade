"""Krug 170: indeksi s x = WTI ili DGS10 (pomaknuto 1 dan), mehanika i presuda kruga 169.

PYTHONPATH=. python -m lab.hunt170 <scratchpad> <indeksi_nafta|indeksi_prinos> [n_ideja]
"""

from __future__ import annotations

import sys
from pathlib import Path

import pandas as pd

from lab import hunt138, hunt169

hunt169.CLASSES["indeksi_nafta"] = hunt138.CLASSES["indeksi"]
hunt169.CLASSES["indeksi_prinos"] = hunt138.CLASSES["indeksi"]
hunt169.XSRC["indeksi_nafta"] = hunt169.XSRC["forex_nafta"]
hunt169.XSRC["indeksi_prinos"] = hunt169.XSRC["forex_prinos"]
_orig = hunt169.data


def data(sp: Path, cls: str) -> dict[str, pd.DataFrame]:
    if not cls.startswith("indeksi"):
        return _orig(sp, cls)
    out = {}
    for k, df in hunt138.data(sp, "indeksi").items():
        df = df[df.index < hunt169.END].copy()
        df["x"] = hunt169._xprev(sp, cls, df.index)
        out[k] = df.dropna(subset=["x"])
    return out


hunt169.data = data

if __name__ == "__main__":
    hunt169.main(sys.argv[1], sys.argv[2], int(sys.argv[3]) if len(sys.argv) > 3 else 1500)
