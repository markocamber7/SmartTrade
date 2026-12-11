"""Krug 160: 90 dnevnih kripto prolaza (138 + 139) na dnevnim svijećama s početkom u 06/12/18 h UTC (iz H1).

PYTHONPATH=. python -m lab.shift160  → lab/output/shift160.json
"""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd

from lab import hunt as H
from lab import hunt139 as L
from lab.hunt138 import CLASSES, COINS, trade_list
from lab.shift159 import END, h1

O = Path(__file__).parent / "output"
A = pd.Timestamp("2023-01-01", tz="UTC")
OFFS = (0, 6, 12, 18)


def daily(h: pd.DataFrame, offset: int) -> pd.DataFrame:
    # pandas ignorira `offset` za dnevni resample → pomakni indeks ručno i vrati ga nakon grupiranja
    sh = h.set_axis(h.index - pd.Timedelta(hours=offset))
    g = sh.resample("1D", label="left", closed="left")
    d = pd.DataFrame(
        {"open": g["open"].first(), "high": g["high"].max(), "low": g["low"].min(), "close": g["close"].last()}
    )
    d = d.dropna()
    d = d.set_axis(d.index + pd.Timedelta(hours=offset))
    return d[(d.index > h.index[0]) & (d.index + pd.Timedelta(days=1) <= END)]  # bez nepotpunih rubnih svijeća


def main() -> None:
    c = CLASSES["kripto"]
    frames = {k: {} for k in OFFS}
    for coin in COINS:
        h = h1(coin)
        for k in OFFS:
            frames[k][coin] = daily(h, k)
    out = []
    for rnd in (138, 139):
        sigfn = H.signals if rnd == 138 else L.signals
        for r in json.loads((O / f"hunt{rnd}" / "kripto.json").read_text()):
            if r["result"]["verdict"] not in ("prošao", "sumnja na grešku"):
                continue
            row = {"krug": rnd, "id": r["id"], "pravilo": r["text"], "original_test": r["result"]["test"], "pomaci": {}}
            for k, fr in frames.items():
                tr = []
                for df in fr.values():
                    sig = sigfn(df, r["idea"])
                    tr += [
                        t["net_r"]
                        for t in trade_list(df, r["idea"], c["cost"], c["swap"], sig)
                        if A <= t["signal_ts"] < END
                    ]
                row["pomaci"][f"+{k}h"] = H.stats(tr)
            sh = [row["pomaci"][f"+{k}h"]["mean_r"] or 0 for k in OFFS[1:]]
            row["robusno"] = all(x > 0 for x in sh)
            row["omjer"] = float(np.mean(sh) / r["result"]["test"]["mean_r"])
            out.append(row)
            print(
                rnd,
                r["id"],
                {k: round(v["mean_r"] or 0, 3) for k, v in row["pomaci"].items()},
                "orig",
                round(r["result"]["test"]["mean_r"], 3),
                row["robusno"],
                flush=True,
            )
    (O / "shift160.json").write_text(json.dumps(out, indent=1, default=float))
    print(
        "robusno", sum(r["robusno"] for r in out), "/", len(out), "medijan omjera", np.median([r["omjer"] for r in out])
    )


if __name__ == "__main__":
    main()
