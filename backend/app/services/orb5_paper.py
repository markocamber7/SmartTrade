"""Round 84 follow-up: paper tracking of the 5-min opening range breakout on US100. Signals + push only, no orders.

Rule (unchanged from lab/vp84.py orb_trades, L = 5): range = high/low of 09:30-09:34 NY M1 bars; first M1 bar after
09:35 whose high breaks the range high (long) or low breaks the range low (short), until 15:29; a bar breaking both
sides cancels the day. Fill = range edge (or the bar open on a gap). Stop = other side of the range. No target: exit on
the 15:59 close. One trade a day. Backtest US100 2022-25: +0.25 R net per trade (n 882, p 0.03, did NOT pass the
pre-registered p < 0.0125) -> NEPOTVRĐENO.
Data: M1 bars from the read-only MT5 DEMO bridge (`mt5_data`), else a live 1m provider; demo data is never used.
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
from engine.costs import COSTS

CATEGORY = "ORB5"
URL = "/tocnost"
SYMBOL = "US100"
NY = "America/New_York"
FORWARD_START = "2026-12-11"
ORB_MIN, LAST_ENTRY, LAST_BAR = 5, 930, 959  # minutes after midnight NY: 15:30 / 15:59
OPEN = 570  # 09:30
MIN_N, FINAL_N = 100, 250
BACKTEST_R = 0.25
RULE = (
    "Raspon = high/low prvih 5 min od 09:30 NY. Prvi proboj (do 15:30) → ulaz u smjeru proboja na rubu raspona; "
    "stop na drugoj strani raspona; bez cilja, izlaz na zatvaranju 15:59 NY. Jedan trade dnevno, samo papirnato."
)


def cost() -> float:
    return COSTS[SYMBOL].round_trip


def day_state(bars: pd.DataFrame, complete: bool) -> dict[str, Any]:
    """bars: one NY day of M1 bars (index tz-aware NY). Returns the day's ORB state."""
    mins = np.asarray(bars.index.hour * 60 + bars.index.minute)
    o, h, lo, c = (bars[k].to_numpy(float) for k in ("open", "high", "low", "close"))
    orb = (mins >= OPEN) & (mins < OPEN + ORB_MIN)
    if not (mins == OPEN).any():
        return {"state": "čeka 09:30" if not complete else "nema podataka"}
    if orb.sum() < 0.7 * ORB_MIN or mins.max() < OPEN + ORB_MIN:
        return {"state": "raspon se formira" if not complete else "nema podataka"}
    hi, low = float(h[orb].max()), float(lo[orb].min())
    out: dict[str, Any] = {"range_high": hi, "range_low": low}
    if hi <= low:
        return {**out, "state": "nema tradea (raspon 0)"}
    cand = np.flatnonzero((mins >= OPEN + ORB_MIN) & (mins < LAST_ENTRY))
    sig = None
    for j in cand:
        up, dn = h[j] > hi, lo[j] < low
        if up and dn:
            return {**out, "state": "nema tradea (svijeća probila obje strane)"}
        if up or dn:
            side = 1 if up else -1
            sig = (int(j), side, max(o[j], hi) if up else min(o[j], low))
            break
    if sig is None:
        done = complete or mins.max() >= LAST_ENTRY
        return {**out, "state": "nema tradea (bez proboja)" if done else "čeka proboj"}
    j, side, fill = sig
    stop = low if side > 0 else hi
    risk = (fill - stop) * side
    out.update(side=side, entry=float(fill), stop=float(stop), entry_time=bars.index[j].strftime("%H:%M"))
    if risk <= 0:
        return {**out, "state": "nema tradea (rizik 0)"}
    sess = np.flatnonzero(mins <= LAST_BAR)
    sess = sess[sess >= j]
    hit = (lo[sess] <= stop) if side > 0 else (h[sess] >= stop)
    if hit.any():
        k = int(sess[int(np.argmax(hit))])
        return {**out, **_closed(fill, stop, side, risk, bars.index[k], "stop")}
    full = complete and (mins == LAST_BAR).any()
    if full:
        k = int(sess[-1])
        return {**out, **_closed(fill, float(c[k]), side, risk, bars.index[k], "15:59")}
    if complete:
        return {**out, "state": "nema podataka (nedostaje zatvaranje 15:59)"}
    last = float(c[sess[-1]]) if len(sess) else float(fill)
    return {**out, "state": "otvoren", "last": last, "open_r": (last - fill) * side / risk}


def _closed(fill: float, px: float, side: int, risk: float, t: pd.Timestamp, why: str) -> dict[str, Any]:
    g = (px - fill) * side
    return {
        "state": "zatvoren",
        "exit": float(px),
        "exit_time": t.strftime("%H:%M"),
        "exit_reason": why,
        "r": (g - cost()) / risk,
        "gross_r": g / risk,
    }


def track(m1: pd.DataFrame, now: datetime, forward_start: str = FORWARD_START) -> dict[str, Any]:
    """m1: UTC M1 bars. One row per NY trading day from forward_start."""
    if m1 is None or m1.empty:
        return {"status": "nema podataka", "days": []}
    idx = pd.DatetimeIndex(m1.index)
    idx = idx.tz_localize("UTC") if idx.tz is None else idx.tz_convert("UTC")
    loc = m1.set_axis(idx.tz_convert(NY))
    loc = loc[loc.index >= pd.Timestamp(forward_start, tz=NY)]
    now_ny = pd.Timestamp(now).tz_convert(NY)
    days = []
    for d, g in loc.groupby(loc.index.date):
        day_end = pd.Timestamp(d, tz=NY) + pd.Timedelta(hours=16, minutes=5)
        st = day_state(g, complete=now_ny >= day_end)
        days.append({"date": str(d), **st})
    return {"status": "ok", "last_bar": str(idx.max()), "days": days}


def summary(closed: list[dict[str, Any]]) -> dict[str, Any]:
    x = np.array([d["r"] for d in closed], float)
    n = len(x)
    out: dict[str, Any] = {"n": n}
    if n:
        out.update(mean_r=float(x.mean()), win=float((x > 0).mean()), sum_r=float(x.sum()))
    p = None
    if n >= 2 and x.std(ddof=1) > 0:
        p = 0.5 * math.erfc(x.mean() / (x.std(ddof=1) / math.sqrt(n)) / math.sqrt(2))
    out["p"] = p
    if n < MIN_N:
        out["state"] = "premalo"
        out["text"] = (
            f"{n}/{MIN_N} zatvorenih tradeova. ORB ima rijetke velike dobitke (win ≈ 21 %), pa je do tada rezultat "
            "slučajnost."
        )
    elif out["mean_r"] <= 0:
        out["state"] = "pad"
        out["text"] = f"Ø ≤ 0 nakon {n} tradeova: pravilo ne radi uživo."
    elif p is not None and p < 0.05 and n >= FINAL_N:
        out["state"] = "prolaz"
        out["text"] = "Forward test potvrđuje backtest (Ø > 0, p < 0,05). I dalje bez automatskih naloga."
    else:
        out["state"] = "nejasno"
        out["text"] = f"Ø > 0, ali još nije dokaz (konačna ocjena na {FINAL_N} tradeova, p < 0,05)."
    return out


def _file():  # noqa: ANN202
    return out_dir() / "orb5_paper.json"


def bars(db: Session | None) -> tuple[pd.DataFrame | None, str]:
    from app.services import mt5_data

    df = mt5_data.load(SYMBOL)
    if df is not None and not df.empty:
        return df[["open", "high", "low", "close"]], "MT5 DEMO most"
    if db is None:
        return None, "nema"
    from app.services.market import get_series

    try:
        res = get_series(db, SYMBOL, "1m", 1500)
    except Exception:  # noqa: BLE001 - no source -> "nema podataka"
        return None, "nema"
    if res.status != "ok" or res.is_demo or not res.candles:
        return None, "nema"
    df = pd.DataFrame(
        [(c.ts, c.open, c.high, c.low, c.close) for c in res.candles], columns=["t", "open", "high", "low", "close"]
    ).set_index("t")
    return df, f"izvor {res.source}"


def run(db: Session | None = None, now: datetime | None = None, m1: pd.DataFrame | None = None) -> dict[str, Any]:
    now = now or datetime.now(UTC)
    source = "test"
    if m1 is None:
        m1, source = bars(db)
    st = track(m1, now) if m1 is not None else {"status": "nema podataka", "days": []}
    f = _file()
    old = json.loads(f.read_text()) if f.exists() else {}
    keep = {d["date"]: d for d in old.get("days", []) if d.get("state") == "zatvoren"}
    for d in st["days"]:
        if d["date"] not in keep:  # a closed day stays as first recorded (provider history is short)
            keep[d["date"]] = d
    days = [keep[k] for k in sorted(keep)]
    closed = [d for d in days if d.get("state") == "zatvoren"]
    return {
        "round": 84,
        "symbol": SYMBOL,
        "rule": RULE,
        "forward_start": FORWARD_START,
        "source": source,
        "status": st["status"],
        "last_bar": st.get("last_bar"),
        "backtest_mean_r": BACKTEST_R,
        "criteria": f"prvi sud na {MIN_N} tradeova (Ø ≤ 0 = pad); prolaz: ≥ {FINAL_N} tradeova, Ø > 0, p < 0,05",
        "days": days[-60:],
        "closed_all": closed,
        "summary": summary(closed),
        "updated_at": now.isoformat(),
    }


def _px(v: float) -> str:
    return f"{v:,.2f}"


def messages(data: dict[str, Any]) -> list[tuple[str, str, str]]:
    out = []
    for d in data.get("days", [])[-3:]:
        if "side" not in d or d.get("state") not in ("otvoren", "zatvoren"):
            continue
        s = "LONG" if d["side"] > 0 else "SHORT"
        out.append(
            (
                f"orb5:in:{d['date']}",
                f"NEPOTVRĐENO · US100 ORB 5 min: {s}",
                f"Proboj raspona {_px(d['range_low'])}–{_px(d['range_high'])} u {d['entry_time']} NY. Papirnati ulaz "
                f"{_px(d['entry'])}, stop {_px(d['stop'])}, izlaz na zatvaranju 15:59 NY. Bez naloga.",
            )
        )
        if d["state"] == "zatvoren":
            why = "stop" if d["exit_reason"] == "stop" else "zatvaranje 15:59"
            out.append(
                (
                    f"orb5:close:{d['date']}",
                    f"US100 ORB 5 min zatvoren: {d['r']:+.2f} R",
                    f"{s} {_px(d['entry'])} → {_px(d['exit'])} ({why}, {d['exit_time']} NY), neto s troškom.",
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
    return {"status": data["status"], "messages": len(msgs), "sent": sent, "n": data["summary"]["n"]}


def view() -> dict:
    f = _file()
    if not f.exists():
        return {"status": "čeka", "message": "Radnik još nije pokrenuo praćenje (svake 2 min u NY sesiji).", "days": []}
    data = json.loads(f.read_text())
    data.pop("closed_all", None)
    data["disclaimer"] = "Informativno, nije financijski savjet."
    return data
