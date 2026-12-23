"""Informativni pregled 5 strategija (krugovi 207, 208, 211, 215, 216): win rate, RR, godišnje i mjesečno.

R strategije (1, 5): 1 % rizika po trejdu. Strategije bez stopa (2, 3, 4): 1x izloženost (bez poluge);
indeksi kao portfelj 6 indeksa s 1/6 računa po indeksu i, informativno, 1x po indeksu.
PYTHONPATH=. python -m lab.pregled5 <usdjpy_m5.csv>
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

from engine.data import resample
from lab import gap216 as G
from lab import gotobi211 as J
from lab import ibs208 as I
from lab.spec5 import common as C
from lab.spec5 import donchian

O = Path(__file__).parent / "output"
MONTHLY: dict[str, pd.Series] = {}


def portfolio(names: list[str], k: float) -> dict:
    """Informativno: zbroj mjesečnih povrata odabranih strategija, svaka na punoj veličini × k."""
    m = pd.concat([MONTHLY[n] for n in names], axis=1).fillna(0.0)
    m = m[(m.index >= pd.Period("2007-01", "M"))].sum(axis=1) * k
    eq = (1 + m).cumprod()
    yrs = len(m) / 12
    y = (1 + m).groupby(m.index.year).prod() - 1
    pos, neg = m[m > 0], m[m < 0]
    return {
        "portfelj": " + ".join(names), "velicina": k, "razdoblje": f"{m.index[0]} → {m.index[-1]}",
        "godisnje_%": round(float((eq.iloc[-1] ** (1 / yrs) - 1) * 100), 2),
        "najveci_pad_%": round(float((eq / eq.cummax() - 1).min() * 100), 1),
        "pozitivnih_mjeseci_%": round(float((m > 0).mean() * 100), 1),
        "prosj_dobitni_mjesec_%": round(float(pos.mean() * 100), 2),
        "prosj_gubitni_mjesec_%": round(float(neg.mean() * 100), 2),
        "PF_mjesecno_dobit_/_gubitak": round(float(pos.sum() / -neg.sum()), 2),
        "najgori_mjesec_%": round(float(m.min() * 100), 1),
        "pozitivnih_godina": f"{int((y > 0).sum())}/{len(y)}",
        "godine_%": {int(a): round(float(b * 100), 1) for a, b in y.items()},
    }


def report(name: str, ts: pd.DatetimeIndex, r: np.ndarray, scale: float, unit: str) -> dict:
    """r = per-trade result (R or fraction); scale converts to account fraction (0.01 for 1 % risk)."""
    s = pd.Series(r * scale, index=ts).sort_index()
    m = s.groupby(s.index.to_period("M")).sum()
    full = pd.period_range(m.index.min(), m.index.max(), freq="M")
    m = m.reindex(full, fill_value=0.0)
    MONTHLY[name.split(" (")[0] if "1 indeks" not in name else name] = m
    eq = (1 + m).cumprod()
    years = len(m) / 12
    win, loss = r[r > 0], r[r < 0]
    return {
        "strategija": name, "jedinica": unit, "trejdova": len(r), "trejdova_god": round(len(r) / years, 1),
        "win_rate_%": round(float((r > 0).mean() * 100), 1),
        "RR_prosj_dobitak_/_gubitak": round(float(win.mean() / -loss.mean()), 2),
        "ocekivanje_po_trejdu": round(float(r.mean()), 4),
        "godisnje_%": round(float((eq.iloc[-1] ** (1 / years) - 1) * 100), 2),
        "mjesecno_prosjek_%": round(float(m.mean() * 100), 3),
        "pozitivnih_mjeseci_%": round(float((m > 0).mean() * 100), 1),
        "najveci_pad_%": round(float((eq / eq.cummax() - 1).min() * 100), 1),
        "razdoblje": f"{full[0]} → {full[-1]}",
        "godine_%": {int(a): round(float(b * 100), 1) for a, b in ((1 + m).groupby(m.index.year).prod() - 1).items()},
        "krivulja": [[str(k), round(float((v - 1) * 100), 2)] for k, v in eq.items()],
    }


def main() -> None:
    out = []
    cfg = C.load_config()
    p = cfg["donchian"]
    h1 = pd.read_pickle(O / "hunt205" / "XAUUSD_H1.pkl")
    f = donchian.calculate_indicators(resample(h1, "H4").dropna(subset=["open", "close"]), p, cfg, "XAUUSD")
    t = [x for x in C.run_engine(f, donchian, "XAUUSD", p, cfg)["trades"] if x["exit_reason"] != "kraj podataka"]
    t = [x for x in t if x["signal_time"] >= pd.Timestamp("2007-01-01", tz="UTC").timestamp()]
    out.append(report("1 Zlato Donchian H4", pd.to_datetime([x["exit_time"] for x in t], unit="s"),
                      np.array([x["net_r"] for x in t]), 0.01, "1 % rizika po trejdu"))
    for model, name in (("IBS", "2 Indeksi IBS"), ("D7", None)):
        if name is None:
            continue
        rows = []
        for s in I.IDX:
            rows += [(ts, r) for ts, r, _ in I.trades(I.daily(s), model) if I.A <= ts < I.B]
        ts = pd.DatetimeIndex([x[0] for x in rows]).tz_localize(None)
        r = np.array([x[1] for x in rows])
        out.append(report(name + " (portfelj 6, 1/6 računa po indeksu)", ts, r, 1 / 6, "% računa"))
        out.append(report(name + " (1 indeks, 1x)", ts, r, 1 / 6 * 1, "% po indeksu, prosjek") | {
            "godisnje_%_1x_po_indeksu_aritm": round(float(r.sum() / 6 / ((I.B - I.A).days / 365.25) * 100), 2)})
    rows = []
    for s in I.IDX:
        d = I.daily(s)
        wd = d["close_time"].dt.tz_convert("America/New_York").dt.weekday.to_numpy()
        c = d["close"].to_numpy()
        for i in range(1, len(c) - 1):
            if I.A <= d.index[i] < I.B and wd[i] == 0 and wd[i - 1] == 4 and wd[i + 1] == 1 and c[i] < c[i - 1]:
                nights = (d.index[i + 1] - d.index[i]).days
                rows.append((d.index[i], c[i + 1] / c[i] - 1 - I.COST - I.SWAP * nights))
    ts = pd.DatetimeIndex([x[0] for x in rows]).tz_localize(None)
    r = np.array([x[1] for x in rows])
    out.append(report("3 Indeksi Turnaround Tuesday (portfelj 6, 1/6 računa po indeksu)", ts, r, 1 / 6, "% računa"))
    raw = pd.read_csv(sys.argv[1])
    tsu = pd.DatetimeIndex(pd.to_datetime(raw.pop("time"), unit="s", utc=True))
    m5 = raw.set_index(tsu.tz_convert("Asia/Tokyo").tz_localize(None))
    m5 = m5[~m5.index.duplicated()].sort_index()
    m5 = m5[(m5.index >= J.A) & (m5.index < J.B)]
    day = m5.index.normalize()
    hm = m5.index.hour * 60 + m5.index.minute
    po = m5["open"].where(hm == 9 * 60 + 55).groupby(day).first()
    qc = m5["close"].where(hm == 10 * 60 + 55).groupby(day).first()
    df = pd.DataFrame({"po": po, "qc": qc}).dropna()
    df = df[df.index.weekday < 5]
    df = df[df.index.isin(list(J.gotobi_days(df.index)))]
    cost = J.COSTS["USDJPY"].round_trip
    r = ((df["po"] - df["qc"] - cost) / df["po"]).to_numpy()
    out.append(report("4 Forex USD/JPY gotobi (1x)", df.index, r, 1.0, "% računa, 1x bez poluge"))
    out.append(report("4 Forex USD/JPY gotobi (10x poluga)", df.index, r, 10.0, "% računa, 10x poluga"))
    syms, c2 = G.CLS["forex"]
    tr = [x for s in syms for x in G.trades(s, c2)]
    out.append(report("5 Forex vikend gap", pd.DatetimeIndex([x["ts"] for x in tr]).tz_localize(None),
                      np.array([x["r"] for x in tr]), 0.01, "1 % rizika po trejdu"))
    four = ["1 Zlato Donchian H4", "2 Indeksi IBS", "3 Indeksi Turnaround Tuesday", "5 Forex vikend gap"]
    for k in (0.5, 1.0, 2.0):
        out.append(portfolio(four, k))
    for drop in four:
        out.append(portfolio([n for n in four if n != drop], 1.0) | {"izbaceno": drop})
    for x in out:
        print(json.dumps(x, ensure_ascii=False), flush=True)
    (O / "pregled5.json").write_text(json.dumps(out, indent=1, ensure_ascii=False))


if __name__ == "__main__":
    main()
