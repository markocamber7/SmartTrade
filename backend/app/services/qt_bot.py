"""Quarterly Theory bot: market state per cycle (year / month / week / day / session), what happened, what QT
expects, and a mechanical signal with push. Signals only, never orders.

QT (Daye): every cycle splits into four quarters, read as A (accumulation) · M (manipulation) · D (distribution) ·
X (reversal or continuation). The True Open is the open of the 2nd quarter. Times are New York time:
- day: 18:00 → 18:00 NY, quarters of 6 h (Asia, London, NY AM, NY PM), true open 00:00 NY;
- session: the current 6 h quarter split into four 90 min quarters, true open at +90 min;
- week: Monday … Thursday are Q1 … Q4 (Friday closes the week), true open = Tuesday's daily open (Mon 18:00 NY);
- month: days 1–7, 8–14, 15–21, 22+ are Q1 … Q4, true open = open of day 8;
- year: calendar quarters, true open = 1 April.
The mechanical rule was tested in rounds 20/21 (0 of 144 passed), so every signal is NEPOTVRĐENO.
"""

from __future__ import annotations

import json
from datetime import UTC, datetime, timedelta
from typing import Any
from zoneinfo import ZoneInfo

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import User
from app.services.forward import out_dir
from app.services.notifier import notify

NY = ZoneInfo("America/New_York")
MARKETS = ["EURUSD", "GBPUSD", "XAUUSD", "US500", "US100", "BTCUSDT", "ETHUSDT"]
PHASE = {1: "A · akumulacija", 2: "M · manipulacija", 3: "D · distribucija", 4: "X · preokret ili nastavak"}
DAY_NAMES = {1: "Azija", 2: "London", 3: "New York AM", 4: "New York PM"}
URL = "/qt"
DISCLAIMER = "Informativno, nije financijski savjet."
BACKTEST_NOTE = "U backtestu (krug 20/21, 144 varijante na FX, zlatu i kripto) QT nije prošao, pa je signal NEPOTVRĐEN."

Bar = tuple[datetime, float, float, float, float]  # (time UTC, open, high, low, close)


# ------------------------------------------------------------------ cycles
def day_start(t: datetime) -> datetime:
    """Start (UTC) of the QT day containing t: 18:00 New York the previous evening."""
    ny = t.astimezone(NY)
    s = ny.replace(hour=18, minute=0, second=0, microsecond=0)
    if ny < s:
        s -= timedelta(days=1)
    return s.astimezone(UTC)


def quarters(cycle: str, t: datetime) -> tuple[datetime, list[datetime], int]:
    """(cycle start, starts of Q1..Q4 and the end, current quarter) in UTC."""
    ny = t.astimezone(NY)
    if cycle == "day":
        s = day_start(t).astimezone(NY)
        b = [s + timedelta(hours=6 * i) for i in range(5)]
    elif cycle == "session":
        d = day_start(t).astimezone(NY)
        q = int((ny - d) / timedelta(hours=6))
        s = d + timedelta(hours=6 * q)
        b = [s + timedelta(minutes=90 * i) for i in range(5)]
    elif cycle == "week":  # opens Sunday 18:00 NY; Monday..Thursday = Q1..Q4, Friday closes with Q4
        s = (ny - timedelta(days=(ny.weekday() + 1) % 7)).replace(hour=18, minute=0, second=0, microsecond=0)
        if s > ny:
            s -= timedelta(days=7)
        b = [s + timedelta(days=i) for i in range(4)] + [s + timedelta(days=5)]
    elif cycle == "month":
        s = ny.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
        nxt = (s + timedelta(days=32)).replace(day=1)
        b = [s, s.replace(day=8), s.replace(day=15), s.replace(day=22), nxt]
    elif cycle == "year":
        s = ny.replace(month=1, day=1, hour=0, minute=0, second=0, microsecond=0)
        b = [s.replace(month=m) for m in (1, 4, 7, 10)] + [s.replace(year=s.year + 1)]
    else:
        raise ValueError(cycle)
    bu = [x.astimezone(UTC) for x in b]
    q = next((i + 1 for i in range(4) if bu[i] <= t < bu[i + 1]), 4)
    return bu[0], bu, q


def _range(bars: list[Bar], a: datetime, b: datetime) -> tuple[float, float] | None:
    xs = [x for x in bars if a <= x[0] < b]
    if not xs:
        return None
    return max(x[2] for x in xs), min(x[3] for x in xs)


def _open_at(bars: list[Bar], t: datetime) -> float | None:
    return next((x[1] for x in bars if x[0] >= t), None)


def read_cycle(bars: list[Bar], cycle: str, now: datetime) -> dict[str, Any]:
    """Quarter, phase, true open, Q1 range, Q2 manipulation and the QT expectation for one cycle."""
    _, b, q = quarters(cycle, now)
    last = bars[-1][4] if bars else None
    to = _open_at(bars, b[1]) if now >= b[1] else None
    r1 = _range(bars, b[0], min(b[1], now))
    r2 = _range(bars, b[1], min(b[2], now)) if now >= b[1] else None
    out: dict[str, Any] = {
        "cycle": cycle,
        "quarter": q,
        "phase": PHASE[q],
        "true_open": to,
        "price": last,
        "q1_high": r1[0] if r1 else None,
        "q1_low": r1[1] if r1 else None,
        "vs_true_open": None if to is None or last is None else ("iznad" if last > to else "ispod"),
        "bias": 0,
    }
    if r1 is None or last is None:
        out["happened"] = "nema podataka"
        out["expect"] = "nema podataka"
        return out
    hi1, lo1 = r1
    if q == 1:
        out["happened"] = f"Q1 gradi raspon {_fmt(lo1)} – {_fmt(hi1)}."
        out["expect"] = "Akumulacija. QT očekuje u Q2 lažni proboj jedne strane ovog raspona (manipulaciju)."
        return out
    took_low = r2 is not None and r2[1] < lo1
    took_high = r2 is not None and r2[0] > hi1
    if took_low and not took_high:
        out["happened"] = f"Q2 je uzeo Q1 low {_fmt(lo1)} (manipulacija prema dolje)."
        up = to is not None and last > to
        out["bias"] = 1 if up else 0
        out["expect"] = (
            "Cijena je natrag iznad true opena: QT očekuje distribuciju PREMA GORE, cilj Q1 high " + _fmt(hi1) + "."
            if up
            else "Cijena je još ispod true opena: manipulacija nije potvrđena, QT čeka povratak iznad true opena."
        )
    elif took_high and not took_low:
        out["happened"] = f"Q2 je uzeo Q1 high {_fmt(hi1)} (manipulacija prema gore)."
        dn = to is not None and last < to
        out["bias"] = -1 if dn else 0
        out["expect"] = (
            "Cijena je natrag ispod true opena: QT očekuje distribuciju PREMA DOLJE, cilj Q1 low " + _fmt(lo1) + "."
            if dn
            else "Cijena je još iznad true opena: manipulacija nije potvrđena, QT čeka povratak ispod true opena."
        )
    elif took_high and took_low:
        out["happened"] = "Q2 je uzeo i Q1 high i Q1 low."
        out["expect"] = "Nema čiste manipulacije: QT ovdje ne daje smjer."
    else:
        out["happened"] = f"Q2 je ostao unutar Q1 raspona {_fmt(lo1)} – {_fmt(hi1)}."
        out["expect"] = "Manipulacije još nema: QT čeka da se uzme jedna strana Q1 raspona."
    if q == 4:
        out["expect"] += " Q4 je kraj ciklusa (X): nove ulaze QT ovdje ne preporučuje."
    return out


def _fmt(v: float | None) -> str:
    if v is None:
        return "—"
    return f"{v:,.2f}" if abs(v) >= 100 else f"{v:.5f}"


# ------------------------------------------------------------------ data
def bars(db: Session, symbol: str, tf: str, limit: int) -> tuple[list[Bar], bool]:
    """(bars, is_demo). Empty list = nema podataka."""
    from app.services.market import get_series

    try:
        res = get_series(db, symbol, tf, limit)
    except Exception:  # noqa: BLE001 - a market without data shows "nema podataka"
        return [], False
    if res.status != "ok" or not res.candles:
        return [], bool(getattr(res, "is_demo", False))
    out = [(c.ts.astimezone(UTC), c.open, c.high, c.low, c.close) for c in res.candles]
    return sorted(out), bool(res.is_demo)


def market_state(db: Session, symbol: str, now: datetime | None = None) -> dict[str, Any]:
    now = now or datetime.now(UTC)
    intra, demo1 = bars(db, symbol, "15m", 2000)
    daily, demo2 = bars(db, symbol, "1d", 400)
    if not intra and not daily:
        return {"symbol": symbol, "status": "nema podataka", "cycles": []}
    cycles = []
    for cyc in ("year", "month", "week", "day", "session"):
        src = daily if cyc in ("year", "month") else intra
        if not src:
            cycles.append({"cycle": cyc, "happened": "nema podataka", "expect": "nema podataka", "quarter": None})
            continue
        cycles.append(read_cycle(src, cyc, now))
    day = next(c for c in cycles if c["cycle"] == "day")
    return {
        "symbol": symbol,
        "status": "ok",
        "is_demo": demo1 or demo2,
        "price": intra[-1][4] if intra else daily[-1][4],
        "day_quarter_name": DAY_NAMES.get(int(day.get("quarter") or 0), "—"),
        "cycles": cycles,
        "signal": signal(intra, now) if intra and not (demo1 or demo2) else None,
    }


# ------------------------------------------------------------------ signal (daily cycle, mechanical)
def signal(intra: list[Bar], now: datetime) -> dict[str, Any] | None:
    """Q2 (London) took one side of the Q1 (Asia) range and price closed back across the true open, during Q2 or the
    first half of Q3. Entry = last close, stop = Q2 extreme, target = the other side of the Q1 range (RR ≥ 1)."""
    _, b, q = quarters("day", now)
    if q not in (2, 3) or now > b[2] + timedelta(hours=3):
        return None
    c = read_cycle(intra, "day", now)
    if not c["bias"]:
        return None
    r2 = _range(intra, b[1], min(b[2], now))
    if r2 is None:
        return None
    entry = c["price"]
    d = c["bias"]
    stop = r2[1] if d > 0 else r2[0]
    target = c["q1_high"] if d > 0 else c["q1_low"]
    risk = (entry - stop) * d
    if risk <= 0 or (target - entry) * d < risk:
        return None
    return {
        "dir": d,
        "entry": entry,
        "stop": stop,
        "target": target,
        "rr": round((target - entry) * d / risk, 2),
        "day": day_start(now).date().isoformat(),
        "why": c["happened"] + " " + c["expect"],
    }


# ------------------------------------------------------------------ state, paper outcomes, push
def _file():  # noqa: ANN202
    return out_dir() / "qt_bot.json"


def load() -> dict[str, Any]:
    f = _file()
    return json.loads(f.read_text()) if f.exists() else {"signals": [], "pushed_quarters": []}


def save(st: dict[str, Any]) -> None:
    f = _file()
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_text(json.dumps(st, indent=1, default=str))


def resolve(sig: dict[str, Any], intra: list[Bar]) -> None:
    """Paper outcome: SL first if both inside one bar; otherwise exit at the end of the QT day (18:00 NY)."""
    if sig.get("result_r") is not None:
        return
    start = datetime.fromisoformat(sig["at"])
    end = day_start(start) + timedelta(days=1)
    d, risk = sig["dir"], abs(sig["entry"] - sig["stop"])
    for t, _o, h, lo, c in intra:
        if t <= start:
            continue
        if t >= end:
            sig["result_r"], sig["exit"] = round((c - sig["entry"]) * d / risk, 2), "kraj dana"
            return
        if (lo <= sig["stop"]) if d > 0 else (h >= sig["stop"]):
            sig["result_r"], sig["exit"] = -1.0, "SL"
            return
        if (h >= sig["target"]) if d > 0 else (lo <= sig["target"]):
            sig["result_r"], sig["exit"] = sig["rr"], "TP"
            return


def summary_lines(states: list[dict[str, Any]]) -> list[str]:
    out = []
    for s in states:
        if s["status"] != "ok":
            out.append(f"{s['symbol']}: nema podataka")
            continue
        day = next(c for c in s["cycles"] if c["cycle"] == "day")
        pos = f", {day['vs_true_open']} TO" if day.get("vs_true_open") else ""
        out.append(f"{s['symbol']} Q{day.get('quarter')}{pos}: {day['expect'][:90]}")
    return out


def run(db: Session, now: datetime | None = None) -> dict[str, Any]:
    """Worker job (every 15 min): states, new signals (push), a summary push at each new daily quarter."""
    now = now or datetime.now(UTC)
    st = load()
    states = [market_state(db, m, now) for m in MARKETS]
    users = list(db.scalars(select(User).where(User.active.is_(True))))
    sent = 0
    for s in states:
        sig = s.get("signal")
        if not sig:
            continue
        key = f"qt:{s['symbol']}:{sig['day']}"
        if any(x["key"] == key for x in st["signals"]):
            continue
        st["signals"].append({**sig, "key": key, "symbol": s["symbol"], "at": now.isoformat(), "result_r": None})
        side = "LONG" if sig["dir"] > 0 else "SHORT"
        title = f"NEPOTVRĐENO · QT: {s['symbol']} {side}"
        body = (
            f"{sig['why']} Ulaz ~{_fmt(sig['entry'])}, SL {_fmt(sig['stop'])}, cilj {_fmt(sig['target'])} "
            f"(RR {sig['rr']}). {BACKTEST_NOTE} Papirnato, bez naloga. {DISCLAIMER}"
        )
        for u in users:
            sent += notify(db, u, "QT", title, body, url=URL, dedup_key=key) == "sent"
    # outcomes
    intra_cache: dict[str, list[Bar]] = {}
    for sig in st["signals"]:
        if sig.get("result_r") is None:
            sym = sig["symbol"]
            if sym not in intra_cache:
                intra_cache[sym] = bars(db, sym, "15m", 2000)[0]
            resolve(sig, intra_cache[sym])
    # one summary push per new daily quarter
    _, _, q = quarters("day", now)
    qkey = f"{day_start(now).date().isoformat()}:Q{q}"
    if qkey not in st["pushed_quarters"]:
        st["pushed_quarters"] = (st["pushed_quarters"] + [qkey])[-20:]
        lines = summary_lines(states)
        for u in users:
            sent += (
                notify(
                    db,
                    u,
                    "QT",
                    f"QT stanje · Q{q} {DAY_NAMES[q]} ({PHASE[q]})",
                    " | ".join(lines)[:900] + " " + DISCLAIMER,
                    url=URL,
                    dedup_key=f"qt:sum:{qkey}",
                )
                == "sent"
            )
    st["states"], st["updated_at"] = states, now.isoformat()
    save(st)
    return {"markets": len(states), "signals": len(st["signals"]), "sent": sent}


def view(db: Session) -> dict[str, Any]:
    st = load()
    closed = [s["result_r"] for s in st["signals"] if s.get("result_r") is not None]
    states = st.get("states") or [market_state(db, m) for m in MARKETS]
    return {
        "states": states,
        "signals": list(reversed(st["signals"][-40:])),
        "paper": {
            "n": len(closed),
            "mean_r": sum(closed) / len(closed) if closed else None,
            "win": sum(1 for x in closed if x > 0) / len(closed) if closed else None,
        },
        "updated_at": st.get("updated_at"),
        "backtest_note": BACKTEST_NOTE,
        "rules": __doc__,
        "disclaimer": DISCLAIMER,
    }
