"""Backtest numbers (winrate, R:R, expectancy, trades, total, max drawdown) for strategies whose catalogue entry only
had a sentence. Everything is read from the lab's saved results in lab/output; a number the lab never computed stays
None ("—" in the app), nothing is estimated.

R:R here is the realised average win / average loss. With win rate w and profit factor PF over the same trades:
PF = w·avg_win / ((1-w)·avg_loss)  →  avg_win / avg_loss = PF·(1-w)/w.
"""

from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path
from typing import Any

LAB = Path(__file__).resolve().parents[2] / "lab" / "output"


def _load(rel: str) -> Any:
    f = LAB / rel
    try:
        return json.loads(f.read_text())
    except (OSError, ValueError):
        return None


def rr_from(win: float | None, pf: float | None) -> float | None:
    if win is None or pf is None or not 0 < win < 1:
        return None
    return round(pf * (1 - win) / win, 2)


def pool(cells: list[dict]) -> dict[str, float] | None:
    """Combine per-market results (n, win, mean_r, pf) into one; profit factor from the gross win/loss sums."""
    cells = [c for c in cells if c and c.get("n")]
    if not cells:
        return None
    n = sum(c["n"] for c in cells)
    win = sum(c["win"] * c["n"] for c in cells) / n
    total = sum(c["mean_r"] * c["n"] for c in cells)
    gw = gl = 0.0
    for c in cells:
        pf, net = c.get("pf"), c["mean_r"] * c["n"]
        if pf is None or abs(pf - 1) < 1e-9:
            return {"n": n, "win": win, "mean_r": total / n, "total_r": total, "pf": None}
        loss = net / (pf - 1)  # net = gross_win - gross_loss, pf = gross_win / gross_loss
        gw, gl = gw + pf * loss, gl + loss
    return {"n": n, "win": win, "mean_r": total / n, "total_r": total, "pf": gw / gl if gl > 0 else None}


def _bt(
    s: dict | None,
    unit: str,
    period: str,
    scale: float = 1.0,
    max_dd: float | None = None,
    note: str = "",
) -> dict[str, Any] | None:
    if not s:
        return None
    win, mean, total = s.get("win"), s.get("mean_r"), s.get("total_r")
    return {
        "period": period,
        "win_pct": round(win * 100, 1) if win is not None else None,
        "rr": rr_from(win, s.get("pf")),
        "expectancy": round(mean * scale, 3) if mean is not None else None,
        "unit": unit,
        "trades": s.get("n"),
        "total": round(total * scale, 1) if total is not None else None,
        "total_label": "ukupno %" if unit == "%" else None,
        "max_dd": max_dd,
        "max_dd_unit": "%" if unit == "%" else "R",
        "note": note,
    }


@lru_cache(maxsize=1)
def _all() -> dict[str, dict[str, Any] | None]:
    out: dict[str, dict[str, Any] | None] = {}
    r = _load("rsi81/report.json") or {}
    out["rsi2"] = _bt((r.get("P1_ndx_post") or {}).get("stats_net_pct"), "%", "Nasdaq 100 2009–2026, neto (krug 81)")
    r = _load("vp84/report.json") or {}
    out["orb5"] = _bt(((r.get("A4_orb") or {}).get("US100|orb5") or {}).get("all"), "R", "US100 2022–2025 (krug 84)")
    out["dvol"] = _bt(_load("dvol101/report.json"), "%", "BTC/ETH 2021–2026, neto (krug 101)", scale=100)
    r = _load("aibots116/report.json") or {}
    out["st1h"] = _bt(r.get("G1_grok_supertrend_ema_pct"), "%", "kripto 1h 2021–2026, neto (krug 116)", scale=100)
    night = _load("night_winners.json") or []
    nb = _bt(
        pool([w.get("test") for w in night if isinstance(w, dict)]),
        "R",
        f"test dio, {len(night)} pravila zajedno (krugovi 138–155)",
        note="Zbroj svih pravila nije rezultat jedne strategije, pa ukupno nije prikazano.",
    )
    if nb:
        nb["total"] = nb["total_label"] = None
    out["night"] = nb
    from app.services.crypto_trend import backtest_stats

    try:
        cells = (backtest_stats() or {}).get("cells") or {}
    except Exception:  # noqa: BLE001 - a missing lab file must not break the catalogue
        cells = {}
    out["CRYPTO_TREND"] = _bt(pool(list(cells.values())), "R", "trening + validacija + test, 2018–2026 (krug 51)")
    v = (_load("vrp127/report.json") or {}).get("indeksi")
    out["INDEX_VRP"] = _bt(v, "%", "indeksi, po ciklusu (krug 127)", max_dd=(v or {}).get("maxdd_approx_pct"))
    m = (_load("tsmom119/report.json") or {}).get("M1")
    out["TSMOM_WEEKLY"] = (
        {
            "period": "2019–2026, po tjednu (krug 119)",
            "win_pct": None,
            "rr": None,
            "expectancy": m.get("mean_pct"),
            "unit": "%",
            "trades": m.get("n_weeks"),
            "total": None,
            "total_label": None,
            "max_dd": m.get("maxdd_pct"),
            "max_dd_unit": "%",
            "note": f"Sharpe {m.get('sharpe')} (kupi-i-drži {m.get('sharpe_bh')}). Brojke su po tjednu, ne po trejdu.",
        }
        if m
        else None
    )
    c = (_load("carry59/report.json") or {}).get("A/pooled")
    out["CARRY"] = (
        {
            "period": "BTC/ETH, po mjesecu (krug 59)",
            "win_pct": c.get("pos_months_pct"),
            "rr": None,
            "expectancy": c.get("mean_month_pct"),
            "unit": "%",
            "trades": c.get("months"),
            "total": c.get("annual_pct"),
            "total_label": "godišnje %",
            "max_dd": c.get("worst_month_pct"),
            "max_dd_unit": "%",
            "note": "Winrate = udio pozitivnih mjeseci; najveći pad = najgori mjesec.",
        }
        if c
        else None
    )
    t = ((_load("trend_results.json") or {}).get("OOS_2012_danas") or {}).get("tsmom")
    out["TREND"] = (
        {
            "period": f"izvan uzorka {t.get('start')}–{t.get('end')}, po mjesecu",
            "win_pct": round(t["win_months"] * 100, 1) if t.get("win_months") is not None else None,
            "rr": None,
            "expectancy": None,
            "unit": "%",
            "trades": t.get("months"),
            "total": round(t["ann_return_raw"] * 100, 1) if t.get("ann_return_raw") is not None else None,
            "total_label": "godišnje %",
            "max_dd": None,
            "max_dd_unit": "%",
            "note": f"Sharpe {t.get('sharpe', 0):.2f} izvan uzorka (p {t.get('p', 1):.2f}). "
            "Winrate = udio pozitivnih mjeseci.",
        }
        if t
        else None
    )
    return out


def for_key(key: str) -> dict[str, Any] | None:
    return _all().get(key)


def fill(bt: dict[str, Any] | None, key: str) -> dict[str, Any] | None:
    """Fill the empty fields of a catalogue backtest from the lab results (existing numbers are kept)."""
    lab = for_key(key)
    if lab is None:
        return bt
    if bt is None:
        return lab
    out = dict(bt)
    for k, v in lab.items():
        if out.get(k) in (None, "") and v is not None:
            out[k] = v
    if bt.get("total") is None and lab.get("total") is not None:
        out["total_label"] = lab.get("total_label")
    return out
