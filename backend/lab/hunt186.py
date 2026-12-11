"""Krugovi 186–187: indeksi i forex s x = AUD/JPY prethodnog dana; mehanika i presuda kruga 169.

PYTHONPATH=. python -m lab.hunt186 <scratchpad> <indeksi_audjpy|forex_audjpy> [n_ideja]
"""

from __future__ import annotations

import sys
from pathlib import Path

import pandas as pd

from lab import hunt138, hunt169
from lab.hunt138 import T, _close_only

hunt169.CLASSES["indeksi_audjpy"] = hunt138.CLASSES["indeksi"]
hunt169.CLASSES["forex_audjpy"] = hunt169.FX
for k in ("indeksi_audjpy", "forex_audjpy"):
    hunt169.XSRC[k] = ("", "", "AUD/JPY (jučer)")
FXS = ["EUR", "GBP", "CHF", "CAD", "NOK", "SEK", "NZD"]


def _x(sp: Path, idx: pd.DatetimeIndex) -> pd.Series:
    px, _ = T.load(sp / "fred73")
    x = (px["AUD"] / px["JPY"]).dropna()
    x.index = pd.DatetimeIndex(x.index).tz_localize("UTC") + pd.Timedelta(days=1)
    return x.reindex(x.index.union(idx)).ffill().reindex(idx)


def data(sp: Path, cls: str) -> dict[str, pd.DataFrame]:
    if cls == "indeksi_audjpy":
        sets = {k: v[v.index < hunt169.END] for k, v in hunt138.data(sp, "indeksi").items()}
    else:
        px, _ = T.load(sp / "fred73")
        sets = {c: _close_only(px[c].loc["1990-01-01":"2026-11-30"]) for c in FXS}
    out = {}
    for k, df in sets.items():
        df = df.copy()
        df["x"] = _x(sp, df.index)
        out[k] = df.dropna(subset=["x"])
    return out


hunt169.data = data

if __name__ == "__main__":
    cls = sys.argv[2]
    hunt169.SEED = "186" if cls == "indeksi_audjpy" else "187"
    hunt169.D = hunt169.O / "hunt186"
    hunt169.main(sys.argv[1], cls, int(sys.argv[3]) if len(sys.argv) > 3 else 1500)
