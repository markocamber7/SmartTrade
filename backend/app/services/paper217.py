"""Round 217: paper (forward) test of the portfolio without gold — IBS + Turnaround Tuesday + FX weekend gap.

Signals + push + paper only, never orders. Rules come unchanged from the lab (lab/ibs208.py, lab/pregled5.py TT,
lab/gap216.py) except the feasible entry for IBS/TT (next daily open, checked in rounds 208/215):
- IBS on 6 index CFDs: day closes with (C - L) / (H - L) < 0.2 -> long at the next day's open, exit at that day's close.
- TT on the same 6: Monday closes below Friday -> long at Tuesday's open, exit at Tuesday's close.
  Both: cost 0.03 % + swap 0.02 % a night, 1/6 of the account per index, no leverage.
- Weekend gap on 7 FX pairs: first H1 bar of the week opens >= 0.25 x daily ATR14 away from Friday's close -> trade
  toward the fill at that open, TP = Friday close, SL the same distance beyond, at most 24 H1 bars, cost 0.032 %,
  1 % of the account at risk. Levels are pushed before the open, because entering 1 h later was ~0 in the test.
Data: closed H1 bars from the configured live source (OANDA, bid); daily bars = H1 -> D with the NY rollover
(`engine.data.resample`), as in the backtest. DEMO data is never counted.
"""

from __future__ import annotations

import json
import math
from datetime import UTC, datetime
from typing import Any

import numpy as np
import pandas as pd
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import User
from app.services.forward import out_dir
from app.services.notifier import notify
from engine.data import resample

CATEGORY = "PORTFELJ217"
URL = "/tocnost"
FORWARD_START = pd.Timestamp("2026-12-12", tz="UTC")
IDX = {
    "US500": "S&P 500",
    "US100": "Nasdaq 100",
    "US30": "Dow 30",
    "DE40": "DAX 40",
    "UK100": "FTSE 100",
    "JP225": "Nikkei 225",
}
FX = ("EURUSD", "GBPUSD", "USDJPY", "AUDUSD", "USDCAD", "USDCHF", "NZDUSD")
COST_IDX, SWAP = 0.0003, 0.0002
COST_FX, GAP_MIN, HOLD = 0.00032, 0.25, 24
W_IDX, RISK_FX = 1 / 6, 0.01
MIN_MONTHS, MIN_N = 6, 100
NY = "America/New_York"
BACKTEST = {"IBS": "+0,117 % po trejdu", "TT": "+0,108 % po trejdu", "GAP": "+0,189 R po trejdu"}
RULE = (
    "IBS: indeks zatvori u donjih 20 % dnevnog raspona → long na sljedećem otvaranju, izlaz na zatvaranju tog dana. "
    "TT: ponedjeljak zatvori ispod petka → long na otvaranju utorka, izlaz na zatvaranju utorka. "
    "Vikend gap: forex otvori tjedan ≥ 0,25 × ATR od petka → trejd prema zatvaranju gapa, TP = petak, SL ista "
    "udaljenost, najviše 24 h. Samo papirnato i push, nikad nalozi."
)
CRITERIA = (
    "ocjena najranije nakon 6 mjeseci i ≥ 100 trejdova IBS + TT; prolaz: portfelj > 0, najveći pad ne gori od −12 %, "
    "svaka strategija Ø ≥ −0,05"
)


def h1_frame(db: Session, symbol: str) -> tuple[pd.DataFrame | None, str]:
    """Closed H1 bars from the live source (never DEMO)."""
    from app.models import Instrument
    from app.services.market import asset_class_map
    from app.services.providers.base import ProviderUnavailable
    from app.services.providers.registry import choose_provider

    inst = db.get(Instrument, symbol)
    if inst is None:
        return None, "nepoznat instrument"
    prov = choose_provider(symbol, inst.asset_class, asset_classes=asset_class_map(db)).provider
    if prov is None or prov.is_demo:
        return None, "nema podataka (nema live izvora; DEMO se ne broji)"
    try:
        rows = prov.get_candles(symbol, "1h", 1500, inst.provider_symbol)
    except ProviderUnavailable as exc:
        return None, f"izvor nedostupan: {exc}"[:120]
    if not rows:
        return None, "nema podataka"
    df = pd.DataFrame(
        [(c.ts, c.open, c.high, c.low, c.close) for c in rows], columns=["t", "open", "high", "low", "close"]
    ).set_index("t")
    df.index = pd.DatetimeIndex(df.index).tz_convert("UTC")
    return df[~df.index.duplicated()].sort_index(), prov.name


def daily(h1: pd.DataFrame) -> pd.DataFrame:
    d = resample(h1, "D").dropna(subset=["open", "close"])
    return d[d["high"] > d["low"]]


def _day(ts: pd.Timestamp) -> str:
    return str(ts.tz_convert(NY).date())


def index_trades(d: pd.DataFrame, model: str, now: pd.Timestamp, start: pd.Timestamp = FORWARD_START) -> list[dict]:
    """Signal on a completed day i -> trade over day i + 1 (open to close). One trade at a time, as in the lab."""
    o, h, lo, c = (d[k].to_numpy(float) for k in ("open", "high", "low", "close"))
    ct = d["close_time"]
    done = (ct <= now).to_numpy()
    wd = ct.dt.tz_convert(NY).dt.day_of_week.to_numpy()
    out, i, n = [], 1, len(c)
    while i < n:
        if not done[i]:
            break
        if model == "IBS":
            ok = (c[i] - lo[i]) / (h[i] - lo[i]) < 0.2
        else:
            # as in the lab: Friday -> Monday -> Tuesday bars in a row (the Tuesday is unknown while pending)
            ok = wd[i] == 0 and wd[i - 1] == 4 and c[i] < c[i - 1] and (i + 1 >= n or wd[i + 1] == 1)
        if not ok or ct.iloc[i] < start:
            i += 1
            continue
        t: dict[str, Any] = {"model": model, "signal_day": _day(ct.iloc[i]), "signal_close": float(c[i])}
        if model == "IBS":
            t["ibs"] = round(float((c[i] - lo[i]) / (h[i] - lo[i])), 3)
        j = i + 1
        if j >= n:
            t["state"] = "signal"  # enter at the next daily open
        else:
            t.update(entry_day=_day(ct.iloc[j]), entry=float(o[j]))
            if done[j]:
                net = c[j] / o[j] - 1 - COST_IDX - SWAP
                t.update(state="zatvoren", exit=float(c[j]), net_pct=round(net * 100, 4))
            else:
                t.update(state="otvoren", last=float(c[j]), open_pct=round((c[j] / o[j] - 1 - COST_IDX) * 100, 4))
        out.append(t)
        i = j + 1
    return out


def _atr(d: pd.DataFrame) -> pd.Series:
    pc = d["close"].shift(1)
    tr = pd.concat([d["high"] - d["low"], (d["high"] - pc).abs(), (d["low"] - pc).abs()], axis=1).max(axis=1)
    return pd.Series(tr.ewm(alpha=1 / 14, adjust=False).mean().to_numpy(), index=d["close_time"])


def gap_trades(h1: pd.DataFrame, start: pd.Timestamp = FORWARD_START) -> list[dict]:
    o, h, lo, c = (h1[k].to_numpy(float) for k in ("open", "high", "low", "close"))
    atr = _atr(resample(h1, "D").dropna(subset=["open", "close"]))  # as lab/gap216.py
    gaps = np.flatnonzero(h1.index[1:] - h1.index[:-1] >= pd.Timedelta(hours=40)) + 1
    out = []
    for i in gaps:
        ts = h1.index[i]
        if ts < start:
            continue
        a = atr[atr.index <= h1.index[i - 1] + pd.Timedelta(hours=1)]
        if a.empty:
            continue
        fri, entry = c[i - 1], o[i]
        gap = entry - fri
        if gap == 0 or abs(gap) < GAP_MIN * a.iloc[-1]:
            continue
        side = -int(np.sign(gap))
        risk = abs(gap)
        sl, tp = entry - side * risk, entry + side * risk
        cr = COST_FX * entry / risk
        t: dict[str, Any] = {
            "week": _day(ts),
            "side": side,
            "entry": float(entry),
            "tp": float(tp),
            "sl": float(sl),
            "friday_close": float(fri),
            "gap_atr": round(float(abs(gap) / a.iloc[-1]), 2),
        }
        last = min(i + HOLD - 1, len(c) - 1)
        res = None
        for k in range(i, last + 1):
            if (lo[k] <= sl) if side > 0 else (h[k] >= sl):
                res = (-1.0, "SL")
                break
            if (h[k] >= tp) if side > 0 else (lo[k] <= tp):
                res = (1.0, "TP")
                break
        if res is None and last - i + 1 >= HOLD:
            res = (side * (c[last] - entry) / risk, "24 h")
        if res is None:
            t.update(state="otvoren", open_r=round(float(side * (c[last] - entry) / risk - cr), 3), last=float(c[last]))
        else:
            t.update(
                state="zatvoren",
                r=round(float(res[0] - cr), 4),
                exit_reason=res[1],
                exit_time=str(h1.index[min(k, last)]),
            )
        out.append(t)
    return out


def gap_plan(h1: pd.DataFrame, now: pd.Timestamp) -> dict | None:
    """Levels for the coming week open, shown from Friday's close until the first bar of the new week."""
    ny = now.tz_convert(NY)
    weekend = (ny.weekday() == 4 and ny.hour >= 17) or ny.weekday() == 5 or (ny.weekday() == 6 and ny.hour < 17)
    if not weekend or h1.empty:
        return None
    last_end = h1.index[-1] + pd.Timedelta(hours=1)
    if last_end.tz_convert(NY).weekday() != 4 or now - last_end > pd.Timedelta(days=3):
        return None
    atr = _atr(resample(h1, "D").dropna(subset=["open", "close"]))  # as lab/gap216.py
    a = atr[atr.index <= last_end]
    if a.empty:
        return None
    fri, thr = float(h1["close"].iloc[-1]), float(GAP_MIN * a.iloc[-1])
    return {"friday": _day(h1.index[-1]), "friday_close": fri, "short_above": fri + thr, "long_below": fri - thr}


def portfolio(trades: list[dict]) -> dict[str, Any]:
    """Closed trades -> account % (IBS/TT 1/6 of the account per index, gap 1 % risk)."""
    rows = []
    for t in trades:
        if t.get("state") != "zatvoren":
            continue
        if t["model"] == "GAP":
            rows.append((t.get("exit_time") or t["week"], t["model"], t["r"] * RISK_FX))
        else:
            rows.append((t["entry_day"], t["model"], t["net_pct"] / 100 * W_IDX))
    rows.sort(key=lambda x: str(x[0]))
    x = np.array([r[2] for r in rows], float)
    eq = np.cumprod(1 + x) if len(x) else np.array([1.0])
    dd = float((eq / np.maximum.accumulate(eq) - 1).min() * 100) if len(x) else 0.0
    per = {}
    for m in ("IBS", "TT", "GAP"):
        v = [t["r"] if m == "GAP" else t["net_pct"] for t in trades if t["model"] == m and t.get("state") == "zatvoren"]
        per[m] = {
            "n": len(v),
            "mean": round(float(np.mean(v)), 4) if v else None,
            "win": round(float(np.mean(np.array(v) > 0)), 3) if v else None,
            "unit": "R" if m == "GAP" else "% po trejdu",
        }
    return {"n": len(x), "total_pct": round(float((eq[-1] - 1) * 100), 3), "max_dd_pct": round(dd, 2), "per": per}


def verdict(p: dict[str, Any], now: pd.Timestamp) -> dict[str, str]:
    months = (now - FORWARD_START).days / 30.44
    n_idx = p["per"]["IBS"]["n"] + p["per"]["TT"]["n"]
    if months < MIN_MONTHS or n_idx < MIN_N:
        return {
            "state": "premalo",
            "text": f"{months:.1f}/{MIN_MONTHS} mjeseci, {n_idx}/{MIN_N} trejdova IBS + TT. "
            "Do tada je rezultat slučajnost, ne dokaz.",
        }
    ok_each = all((v["mean"] or 0) >= -0.05 for v in p["per"].values())
    if p["total_pct"] > 0 and p["max_dd_pct"] >= -12 and ok_each:
        return {
            "state": "prolaz",
            "text": "Papirni test prošao predregistrirane uvjete. I dalje bez automatskih naloga; "
            "sljedeći korak je razgovor o malom pravom računu.",
        }
    return {"state": "pad", "text": "Papirni test nije prošao predregistrirane uvjete: portfelj ne ide uživo."}


def _merge(old: list[dict], new: list[dict], key: str) -> list[dict]:
    """A closed trade stays as first recorded (provider history is short); the rest is refreshed."""
    keep = {t[key]: t for t in old if t.get("state") == "zatvoren"}
    for t in new:
        if t[key] not in keep:
            keep[t[key]] = t
    return [keep[k] for k in sorted(keep)]


def _file():  # noqa: ANN202
    return out_dir() / "paper217.json"


def run(db: Session | None, now: datetime | None = None, frames: dict[str, pd.DataFrame] | None = None) -> dict:
    now_ts = pd.Timestamp(now or datetime.now(UTC))
    f = _file()
    old = json.loads(f.read_text()) if f.exists() else {}
    old_m = {m["symbol"]: m for m in old.get("markets", [])}
    markets, trades = [], []
    for sym in (*IDX, *FX):
        if frames is not None:
            h1, src = frames.get(sym), "test"
            src = src if h1 is not None else "nema podataka"
        else:
            h1, src = h1_frame(db, sym) if db is not None else (None, "nema podataka")
        m: dict[str, Any] = {"symbol": sym, "kind": "IBS + TT" if sym in IDX else "vikend gap", "source": src}
        prev = old_m.get(sym, {})
        if h1 is None or len(h1) < 48:
            m.update(status=src if h1 is None else "nema podataka", trades=prev.get("trades", []))
        else:
            m.update(status="ok", last_bar=str(h1.index[-1]), price=float(h1["close"].iloc[-1]))
            if sym in IDX:
                d = daily(h1)
                new = [
                    t | {"key": f"{t['model']}:{t['signal_day']}"}
                    for mdl in ("IBS", "TT")
                    for t in index_trades(d, mdl, now_ts)
                ]
                done = d[d["close_time"] <= now_ts]
                if len(done):
                    b = done.iloc[-1]
                    m["day"] = {
                        "date": _day(b["close_time"]),
                        "ibs": round(float((b["close"] - b["low"]) / (b["high"] - b["low"])), 3),
                    }
            else:
                new = [t | {"model": "GAP", "key": f"GAP:{t['week']}"} for t in gap_trades(h1)]
                m["plan"] = gap_plan(h1, now_ts)
            m["trades"] = _merge(prev.get("trades", []), new, "key")
        for t in m["trades"]:
            t["symbol"] = sym
        trades += m["trades"]
        markets.append(m)
    p = portfolio(trades)
    return {
        "round": 217,
        "rule": RULE,
        "criteria": CRITERIA,
        "forward_start": str(FORWARD_START.date()),
        "backtest": BACKTEST,
        "markets": markets,
        "portfolio": p,
        "summary": verdict(p, now_ts),
        "updated_at": now_ts.isoformat(),
    }


def _px(v: float | None) -> str:
    if v is None or (isinstance(v, float) and math.isnan(v)):
        return "—"
    return f"{v:,.2f}" if abs(v) >= 100 else f"{v:.5f}" if abs(v) < 10 else f"{v:.3f}"


def messages(data: dict[str, Any]) -> list[tuple[str, str, str]]:
    out = []
    for m in data.get("markets", []):
        sym = m["symbol"]
        if m.get("status") == "ok" and m.get("plan"):
            p = m["plan"]
            out.append(
                (
                    f"p217:plan:{sym}:{p['friday']}",
                    f"NEPOTVRĐENO · {sym} vikend gap: razine za otvaranje",
                    f"Petak {_px(p['friday_close'])}. Ako tjedan otvori ≥ {_px(p['short_above'])} → SHORT, ako ≤ "
                    f"{_px(p['long_below'])} → LONG; TP = {_px(p['friday_close'])}, SL ista udaljenost s druge strane, "
                    "najviše 24 h, 1 % rizika. Samo papirnato, bez naloga.",
                )
            )
        for t in m.get("trades", []):
            k = f"p217:{t['key']}:{sym}"
            if t["model"] == "GAP":
                side = "LONG" if t["side"] > 0 else "SHORT"
                if t["state"] == "otvoren":
                    out.append(
                        (
                            k + ":in",
                            f"NEPOTVRĐENO · {sym} vikend gap: {side}",
                            f"Otvorilo na {_px(t['entry'])} ({t['gap_atr']} × ATR od petka). TP {_px(t['tp'])}, "
                            f"SL {_px(t['sl'])}, najviše 24 h. Papirnato.",
                        )
                    )
                elif t["state"] == "zatvoren":
                    out.append(
                        (
                            k + ":out",
                            f"{sym} vikend gap zatvoren: {t['r']:+.2f} R",
                            f"{side} {_px(t['entry'])} → {t['exit_reason']}, neto s troškom.",
                        )
                    )
            elif t["state"] == "signal":
                why = f"IBS {t['ibs']:.2f} < 0,20" if t["model"] == "IBS" else "ponedjeljak ispod petka"
                out.append(
                    (
                        k + ":in",
                        f"NEPOTVRĐENO · {sym} {t['model']}: LONG na otvaranju",
                        f"{IDX.get(sym, sym)} zatvorio {t['signal_day']} na {_px(t['signal_close'])} ({why}). "
                        "Papirnati ulaz na sljedećem otvaranju, izlaz na zatvaranju istog dana (17:00 NY). "
                        "1/6 računa, bez poluge, bez naloga.",
                    )
                )
            elif t["state"] == "zatvoren":
                out.append(
                    (
                        k + ":out",
                        f"{sym} {t['model']} zatvoren: {t['net_pct']:+.2f} %",
                        f"{_px(t['entry'])} → {_px(t['exit'])} ({t['entry_day']}), neto.",
                    )
                )
    return out


def run_and_notify(db: Session) -> dict:
    data = run(db)
    f = _file()
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_text(json.dumps(data, indent=1, default=str))
    msgs = messages(data)
    sent = 0
    for u in db.scalars(select(User)):
        for key, title, body in msgs:
            sent += notify(db, u, CATEGORY, title, body, url=URL, dedup_key=key) == "sent"
    return {"markets": len(data["markets"]), "messages": len(msgs), "sent": sent, "n": data["portfolio"]["n"]}


def view() -> dict:
    f = _file()
    if not f.exists():
        return {"status": "čeka", "message": "Radnik još nije pokrenuo praćenje (svaki sat).", "markets": []}
    data = json.loads(f.read_text())
    data["status"] = "ok"
    data["disclaimer"] = "Informativno, nije financijski savjet."
    return data
