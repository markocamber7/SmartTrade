"""Trading Bot screen: every paper bot in one shape — rules, backtest report, paper result and trades with levels.

Nothing here trades: the bots are the paper trackers that already run in the worker (signals + push only). This module
only reads their saved state and the lab reports and normalises them, so the screen can draw entry / SL / TP on a chart.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pandas as pd

LAB = Path(__file__).resolve().parents[2] / "lab" / "output"
NY = "America/New_York"


def _p5() -> dict[str, dict]:
    f = LAB / "pregled5.json"
    if not f.exists():
        return {}
    return {x["strategija"]: x for x in json.loads(f.read_text()) if "strategija" in x}


def _pct(v: float | None) -> float | None:
    return None if v is None else round(v * 100, 4)


def _bt_from_p5(row: dict | None, unit: str, note: str) -> dict[str, Any] | None:
    if not row:
        return None
    return {
        "period": row.get("razdoblje"),
        "win_pct": row.get("win_rate_%"),
        "rr": row.get("RR_prosj_dobitak_/_gubitak"),
        # pregled5 stores the % models' expectancy as a fraction of the stake; show it in %
        "expectancy": _pct(row.get("ocekivanje_po_trejdu")) if unit == "%" else row.get("ocekivanje_po_trejdu"),
        "unit": unit,
        "trades": row.get("trejdova"),
        "trades_per_year": row.get("trejdova_god"),
        "annual_pct": row.get("godisnje_%"),
        "monthly_pct": row.get("mjesecno_prosjek_%"),
        "positive_months_pct": row.get("pozitivnih_mjeseci_%"),
        "max_dd_pct": row.get("najveci_pad_%"),
        "years": row.get("godine_%") or {},
        "curve": row.get("krivulja") or [],
        "note": note,
    }


def _ts(day: str | None, hour: int = 17) -> int | None:
    """NY trading-day date -> unix seconds at `hour`:00 New York (for markers on daily / hourly charts)."""
    if not day:
        return None
    try:
        return int(pd.Timestamp(f"{day} {hour:02d}:00").tz_localize(NY).timestamp())
    except ValueError:
        return None


def _iso(v: Any) -> int | None:
    if v is None:
        return None
    if isinstance(v, int | float):
        return int(v)
    try:
        t = pd.Timestamp(v)
        return int((t if t.tzinfo else t.tz_localize("UTC")).timestamp())
    except ValueError:
        return None


def _paper(view: dict, n_key: str = "n", mean_key: str = "mean_r", unit: str = "R") -> dict[str, Any]:
    s = view.get("summary") or {}
    return {
        "since": view.get("forward_start"),
        "n": s.get(n_key) or 0,
        "mean": s.get(mean_key),
        "unit": unit,
        "win": s.get("win"),
        "state": s.get("state"),
        "text": s.get("text"),
        "updated_at": view.get("updated_at"),
    }


def _trade(symbol: str, side: int | str, state: str, **kw: Any) -> dict[str, Any]:
    if isinstance(side, str):
        side = 1 if side.lower().startswith("l") else -1
    return {"symbol": symbol, "side": "long" if side > 0 else "short", "state": state, **kw}


# ---------- adapters ----------


def _p217(model: str) -> dict[str, Any]:
    from app.services import paper217

    v = paper217.view()
    trades = []
    for m in v.get("markets", []):
        for t in m.get("trades", []):
            if t.get("model") != model:
                continue
            if model == "GAP":
                trades.append(
                    _trade(
                        m["symbol"],
                        t["side"],
                        t["state"],
                        time=t.get("entry_ts") or _ts(t.get("week"), 17),
                        entry=t.get("entry"),
                        sl=t.get("sl"),
                        tp=t.get("tp"),
                        exit_time=_iso(t.get("exit_time")),
                        result=t.get("r", t.get("open_r")),
                        unit="R",
                        note=f"gap {t.get('gap_atr')} × ATR od petka ({t.get('friday_close')})"
                        + (f" · izlaz {t['exit_reason']}" if t.get("exit_reason") else ""),
                    )
                )
            else:
                why = (
                    f"IBS {t['ibs']:.2f} < 0,20"
                    if model == "IBS" and t.get("ibs") is not None
                    else ("ponedjeljak zatvorio ispod petka" if model == "TT" else "")
                )
                trades.append(
                    _trade(
                        m["symbol"],
                        1,
                        t["state"],
                        time=t.get("entry_ts") or _ts(t.get("signal_day")),
                        entry=t.get("entry", t.get("signal_close")),
                        sl=None,
                        tp=None,
                        exit=t.get("exit"),
                        exit_time=_ts(t.get("entry_day")) if t["state"] == "zatvoren" else None,
                        result=t.get("net_pct", t.get("open_pct")),
                        unit="%",
                        note=f"signal {t.get('signal_day')}: {why}; ulaz na otvaranju, izlaz na zatvaranju istog dana",
                    )
                )
    per = ((v.get("portfolio") or {}).get("per") or {}).get(model) or {}
    paper = {
        "since": v.get("forward_start"),
        "n": per.get("n", 0),
        "mean": per.get("mean"),
        "unit": "R" if model == "GAP" else "%",
        "win": per.get("win"),
        "state": (v.get("summary") or {}).get("state"),
        "text": (v.get("summary") or {}).get("text"),
        "updated_at": v.get("updated_at"),
    }
    status = "ok" if v.get("status") == "ok" else "čeka"
    return {
        "trades": trades,
        "paper": paper,
        "status": status,
        "message": v.get("message"),
        "plans": [dict(m["plan"], symbol=m["symbol"]) for m in v.get("markets", []) if m.get("plan")]
        if model == "GAP"
        else [],
    }


def _trend_h4() -> dict[str, Any]:
    from app.services import trend_h4

    v = trend_h4.view()
    trades = []
    for m in v.get("markets", []):
        sym = m["symbol"]
        p = m.get("pending")
        if p:
            trades.append(
                _trade(
                    sym,
                    p["direction"],
                    "signal",
                    time=_iso(p.get("signal_time")),
                    entry=p.get("entry_est"),
                    sl=p.get("sl_est"),
                    tp=None,
                    note=p.get("reason") or "Donchian 20 proboj u smjeru EMA 50/200",
                )
            )
        o = m.get("open")
        if o:
            trades.append(
                _trade(
                    sym,
                    o["direction"],
                    "otvoren",
                    time=_iso(o.get("entry_time")),
                    entry=o.get("entry"),
                    sl=o.get("sl", o.get("sl_initial")),
                    tp=None,
                    result=None,
                    unit="R",
                    note="trailing stop 2 × ATR, bez TP-a",
                )
            )
        for t in m.get("closed", []):
            trades.append(
                _trade(
                    sym,
                    t["direction"],
                    "zatvoren",
                    time=_iso(t.get("entry_time")),
                    entry=t.get("entry"),
                    sl=t.get("sl_initial"),
                    tp=None,
                    exit=t.get("exit"),
                    exit_time=_iso(t.get("exit_time")),
                    result=t.get("net_r"),
                    unit="R",
                    note=f"{t.get('reason') or ''} · izlaz {t.get('exit_reason')}".strip(" ·"),
                )
            )
    return {"trades": trades, "paper": _paper(v), "status": v.get("status", "čeka"), "message": v.get("message")}


def _rsi2() -> dict[str, Any]:
    from app.services import rsi2_index

    v = rsi2_index.view()
    trades = []
    for m in v.get("markets", []):
        sym = m["symbol"]
        if m.get("pending_entry"):
            trades.append(
                _trade(
                    sym,
                    1,
                    "signal",
                    time=_ts(m["pending_entry"]["signal_date"]),
                    entry=m.get("price"),
                    note=f"RSI(2) {m.get('rsi2') or 0:.1f} < 10 iznad SMA200; ulaz na zatvaranju",
                )
            )
        o = m.get("open")
        if o:
            trades.append(
                _trade(
                    sym,
                    1,
                    "otvoren",
                    time=_ts(o["entry_date"]),
                    entry=o["entry"],
                    note=f"izlaz kad zatvaranje prijeđe SMA5 ({m.get('sma5') or 0:,.2f})",
                )
            )
        for t in m.get("closed", []):
            trades.append(
                _trade(
                    sym,
                    1,
                    "zatvoren",
                    time=_ts(t["entry_date"]),
                    entry=t["entry"],
                    exit=t["exit"],
                    exit_time=_ts(t["exit_date"]),
                    result=t["net_pct"],
                    unit="%",
                    note="RSI(2) < 10 → izlaz iznad SMA5",
                )
            )
    return {
        "trades": trades,
        "paper": _paper(v, mean_key="mean_pct", unit="%"),
        "status": v.get("status", "čeka"),
        "message": v.get("message"),
    }


def _orb5() -> dict[str, Any]:
    from app.services import orb5_paper

    v = orb5_paper.view()
    trades = []
    for d in v.get("days", []):
        if not d.get("side"):
            continue
        t0 = None
        if d.get("entry_time"):
            t0 = int(pd.Timestamp(f"{d['date']} {d['entry_time']}").tz_localize(NY).timestamp())
        state = "zatvoren" if d.get("r") is not None else "otvoren"
        trades.append(
            _trade(
                "US100",
                d["side"],
                state,
                time=t0,
                entry=d.get("entry"),
                sl=d.get("stop"),
                tp=None,
                exit=d.get("exit"),
                result=d.get("r", d.get("open_r")),
                unit="R",
                note=f"raspon {d.get('range_low')}–{d.get('range_high')} · {d.get('state', '')}",
            )
        )
    return {"trades": trades, "paper": _paper(v), "status": v.get("status", "čeka"), "message": v.get("message")}


def _crypto_simple(mod_name: str, coins: dict[str, str], tf_hint: str) -> dict[str, Any]:
    import importlib

    v = importlib.import_module(f"app.services.{mod_name}").view()
    trades = []
    for m in v.get("markets", []):
        sym = coins.get(m["symbol"], m["symbol"])
        o = m.get("open")
        if o:
            trades.append(
                _trade(
                    sym,
                    o.get("side", 1),
                    "otvoren",
                    time=_iso(o.get("entry_time")) or _ts(o.get("entry_date"), 0),
                    entry=o.get("entry"),
                    note="otvorena papirnata pozicija",
                )
            )
        for t in m.get("closed", []):
            trades.append(
                _trade(
                    sym,
                    t.get("side", 1),
                    "zatvoren",
                    time=_iso(t.get("entry_time")) or _ts(t.get("entry_date"), 0),
                    entry=t.get("entry"),
                    exit=t.get("exit"),
                    exit_time=_iso(t.get("exit_time")) or _ts(t.get("exit_date"), 0),
                    result=t.get("net_pct"),
                    unit="%",
                    note="",
                )
            )
    return {
        "trades": trades,
        "paper": _paper(v, mean_key="mean_pct", unit="%"),
        "status": v.get("status", "čeka"),
        "message": v.get("message"),
    }


def _night() -> dict[str, Any]:
    from app.services import night_hunt

    v = night_hunt.view()
    trades = []
    for r in v.get("rules", []):
        for p in r.get("pending", []):
            trades.append(
                _trade(
                    p["symbol"],
                    p["dir"],
                    "signal",
                    time=_iso(p.get("bar")),
                    entry=p.get("ref"),
                    sl=p.get("stop"),
                    tp=p.get("target"),
                    note=f"{r['key']}: {r['text']}"[:240],
                )
            )
    n = sum(r.get("n") or 0 for r in v.get("rules", []))
    return {
        "trades": trades,
        "paper": {
            "since": v.get("forward_start"),
            "n": n,
            "mean": None,
            "unit": "R",
            "win": None,
            "state": None,
            "text": v.get("criteria"),
            "updated_at": v.get("updated_at"),
        },
        "status": v.get("status", "čeka"),
        "message": v.get("message"),
    }


# ---------- catalogue ----------


def catalogue() -> list[dict[str, Any]]:
    """Static part of every bot (name, rule, backtest). Order = shown order."""
    p5 = _p5()
    ibs = "2 Indeksi IBS (portfelj 6, 1/6 računa po indeksu)"
    tt = "3 Indeksi Turnaround Tuesday (portfelj 6, 1/6 računa po indeksu)"
    return [
        {
            "key": "ibs",
            "name": "IBS indeksi",
            "group": "Indeksi",
            "category": "PORTFELJ217",
            "tf": "1d",
            "markets": ["US500", "US100", "US30", "DE40", "UK100", "JP225"],
            "round": "208 · papirno 217",
            "evidence": "prošao backtest",
            "tone": "green",
            "rule": "Indeks zatvori u donjih 20 % dnevnog raspona ((C − L) / (H − L) < 0,2) → "
            "long na sljedećem otvaranju, "
            "izlaz na zatvaranju tog dana. Bez stopa, 1/6 računa po indeksu, bez poluge.",
            "backtest": _bt_from_p5(
                p5.get(ibs),
                "%",
                "OANDA 2005–2026, 6 indeksa; n 5114, +0,117 % po trejdu, p ≈ 0, "
                "6/6 indeksa pozitivno, obje polovice > 0.",
            ),
            "load": lambda: _p217("IBS"),
        },
        {
            "key": "tt",
            "name": "Turnaround Tuesday",
            "group": "Indeksi",
            "category": "PORTFELJ217",
            "tf": "1d",
            "markets": ["US500", "US100", "US30", "DE40", "UK100", "JP225"],
            "round": "215 · papirno 217",
            "evidence": "prošao backtest",
            "tone": "green",
            "rule": "Ponedjeljak zatvori ispod petka → long na otvaranju utorka, izlaz na zatvaranju utorka. "
            "Bez stopa, 1/6 računa po indeksu.",
            "backtest": _bt_from_p5(
                p5.get(tt), "%", "OANDA 2005–2026; n 2892, +0,108 % po trejdu, p 5e-5, 6/6 pozitivno."
            ),
            "load": lambda: _p217("TT"),
        },
        {
            "key": "gap",
            "name": "Vikend gap forex",
            "group": "Forex",
            "category": "PORTFELJ217",
            "tf": "1h",
            "markets": ["EURUSD", "GBPUSD", "USDJPY", "AUDUSD", "USDCAD", "USDCHF", "NZDUSD"],
            "round": "216 · papirno 217",
            "evidence": "prošao backtest · krhko",
            "tone": "amber",
            "rule": "Tjedan otvori ≥ 0,25 × dnevni ATR od petkovog zatvaranja → trejd prema zatvaranju gapa: ulaz na "
            "otvaranju, TP = petkovo zatvaranje, SL ista udaljenost s druge strane, najviše 24 h. 1 % rizika.",
            "backtest": _bt_from_p5(
                p5.get("5 Forex vikend gap"),
                "R",
                "OANDA 2005–2026; n 661, +0,189 R, win 65,5 %, "
                "7/7 parova pozitivno. Krhko: ulaz sat kasnije ≈ 0, troškovi × 8 → gubitak.",
            ),
            "load": lambda: _p217("GAP"),
        },
        {
            "key": "trend_h4",
            "name": "Zlato trend H4 (Donchian)",
            "group": "Zlato",
            "category": "TREND_H4",
            "tf": "4h",
            "markets": ["XAUUSD", "EURUSD", "GBPUSD", "US500", "US100", "BTCUSDT", "ETHUSDT"],
            "round": "35 / 207 · papirno 36",
            "evidence": "prošao za zlato",
            "tone": "green",
            "rule": "Donchian 20 proboj u smjeru EMA 50/200 na H4; početni stop 2 × ATR, "
            "zatim trailing 2 × ATR; bez TP-a. "
            "1 % rizika. Prošao samo na zlatu; ostala tržišta se prate radi usporedbe.",
            "backtest": _bt_from_p5(
                p5.get("1 Zlato Donchian H4"),
                "R",
                "Zlato OANDA 2007–2026; n 588 (2005–21) +0,121 R, "
                "p 0,0066, obje polovice > 0. Forex i indeksi nisu prošli.",
            ),
            "load": _trend_h4,
        },
        {
            "key": "rsi2",
            "name": "RSI(2) indeksi",
            "group": "Indeksi",
            "category": "RSI2_INDEX",
            "tf": "1d",
            "markets": ["US100", "US500"],
            "round": "81",
            "evidence": "prošao backtest",
            "tone": "green",
            "rule": "Long kad je zatvaranje iznad SMA200 i RSI(2) < 10; "
            "izlaz na prvom zatvaranju iznad SMA5. Bez stopa.",
            "backtest": {
                "note": "Nasdaq 100 2009–2026: +0,43 % po trejdu (n 159, p 0,001); S&P 500 2017–26: +0,19 % (n 79).",
                "expectancy": 0.43,
                "unit": "%",
                "trades": 159,
                "curve": [],
                "years": {},
            },
            "load": _rsi2,
        },
        {
            "key": "orb5",
            "name": "ORB 5 min US100",
            "group": "Indeksi",
            "category": "ORB5",
            "tf": "5m",
            "markets": ["US100"],
            "round": "84",
            "evidence": "live test",
            "tone": "amber",
            "rule": "Raspon prvih 5 min od 09:30 NY; prvi proboj do 15:30 → ulaz u smjeru proboja "
            "na rubu raspona, stop "
            "na drugoj strani, izlaz na zatvaranju 15:59. Jedan trejd dnevno.",
            "backtest": {
                "note": "US100 2022–2025: +0,25 R po trejdu (n 882), p 0,03 nije prošao prag 0,0125.",
                "expectancy": 0.25,
                "unit": "R",
                "trades": 882,
                "curve": [],
                "years": {},
            },
            "load": _orb5,
        },
        {
            "key": "dvol",
            "name": "DVOL stretch BTC/ETH",
            "group": "Kripto",
            "category": "DVOL_STRETCH",
            "tf": "1d",
            "markets": ["BTCUSDT", "ETHUSDT"],
            "round": "101",
            "evidence": "slab dokaz",
            "tone": "amber",
            "rule": "Long kad je cijena iznad SMA200, a Deribit DVOL tri dana zaredom ≥ 5 % iznad SMA10; "
            "izlaz kad RSI(2) > 65.",
            "backtest": {
                "note": "2021–2026: +1,02 % po trejdu (n 74, p 0,023); na drugim tržištima ne radi.",
                "expectancy": 1.02,
                "unit": "%",
                "trades": 74,
                "curve": [],
                "years": {},
            },
            "load": lambda: _crypto_simple("dvol_stretch", {"BTC": "BTCUSDT", "ETH": "ETHUSDT"}, "1d"),
        },
        {
            "key": "st1h",
            "name": "Supertrend 1h kripto",
            "group": "Kripto",
            "category": "SUPERTREND_1H",
            "tf": "1h",
            "markets": ["BTCUSDT", "ETHUSDT", "SOLUSDT", "BNBUSDT"],
            "round": "116",
            "evidence": "slab dokaz",
            "tone": "amber",
            "rule": "Supertrend(10, 3) okret uz EMA200 na satnim svijećama; long i short.",
            "backtest": {
                "note": "2021–2026: +0,28 % po trejdu (n 2779, p 0,0105), ali +0,13 % s ulazom svijeću kasnije.",
                "expectancy": 0.28,
                "unit": "%",
                "trades": 2779,
                "curve": [],
                "years": {},
            },
            "load": lambda: _crypto_simple(
                "supertrend_1h", {"BTC": "BTCUSDT", "ETH": "ETHUSDT", "SOL": "SOLUSDT", "BNB": "BNBUSDT"}, "1h"
            ),
        },
        {
            "key": "night",
            "name": "Noćni lov (pobjednici)",
            "group": "Više tržišta",
            "category": "NIGHT_HUNT",
            "tf": "1h",
            "markets": [],
            "round": "138–144",
            "evidence": "live test",
            "tone": "amber",
            "rule": "Pravila koja su u noćnom lovu prošla trening, validaciju i test; svako ima svoja tržišta i TF.",
            "backtest": {
                "note": "Svako pravilo ima vlastiti backtest (ekran Točnost → Noćni lov).",
                "curve": [],
                "years": {},
            },
            "load": _night,
        },
    ]


def _safe(load: Any) -> dict[str, Any]:
    try:
        return load()
    except Exception as exc:  # noqa: BLE001 - one broken bot must not hide the others
        return {"trades": [], "paper": {}, "status": "greška", "message": str(exc)[:200]}


def _with_lab_numbers(bt: dict | None, key: str) -> dict | None:
    """Winrate / R:R / drawdown the catalogue entry left empty, from the saved lab results (never estimated)."""
    from app.services.lab_stats import for_key

    lab = for_key(key)
    if bt is None or lab is None:
        return bt
    out = dict(bt)
    for k in ("win_pct", "rr", "expectancy", "trades", "period"):
        if out.get(k) is None and lab.get(k) is not None:
            out[k] = lab[k]
    if out.get("max_dd_pct") is None and lab.get("max_dd") is not None and lab.get("max_dd_unit") == "%":
        out["max_dd_pct"] = lab["max_dd"]
    return out


def overview(with_trades: bool = True) -> dict[str, Any]:
    out = []
    for b in catalogue():
        live = _safe(b["load"])
        row = {k: v for k, v in b.items() if k != "load"}
        row["backtest"] = _with_lab_numbers(row.get("backtest"), b["key"])
        trades = sorted(live.get("trades", []), key=lambda t: t.get("time") or 0, reverse=True)
        open_n = sum(t["state"] in ("signal", "otvoren") for t in trades)
        row.update(
            status=live.get("status"),
            message=live.get("message"),
            paper=live.get("paper", {}),
            open=open_n,
            plans=live.get("plans", []),
        )
        if with_trades:
            row["trades"] = trades[:200]
        out.append(row)
    return {
        "bots": out,
        "disclaimer": "Informativno, nije financijski savjet. Botovi samo signaliziraju i papirnato "
        "prate; aplikacija ne izvršava naloge.",
    }
