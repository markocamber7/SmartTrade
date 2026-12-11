"""Live ICT entry models (round 66 zoo, re-checked in rounds 198-200) on M5: signals + push only, never orders.

Every model here FAILED the pre-registered tests, so each push says "NIJE PROŠLO TEST" and is off by default; the user
switches on the ones they want in Signali. Detection is the lab code itself (`lab.ict66.Mkt` / `_signals`) on closed
M5 bars from the live source; target = 2 R, the limit expires after 12 bars, exit at 16:00 New York at the latest.
"""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

import numpy as np
import pandas as pd
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import TradeSignal, User
from app.services.notifier import notify
from engine.costs import COSTS

NY = "America/New_York"
SYMBOLS = ("EURUSD", "GBPUSD", "XAUUSD", "US500", "US100")
SESSION = (120, 960)  # 02:00-16:00 New York, as the lab's "all" session
EXPIRY, EXIT_MIN, RR = 12, 960, 2.0
URL = "/signali"
MODELS: dict[str, tuple[str, str, str]] = {
    # key: (push category, name, why the entry fires)
    "fvg": ("ICT_FVG", "ICT FVG", "sweep likvidnosti → pomak strukture (MSS) → ulaz limitom na rubu FVG-a"),
    "fvg_ce": ("ICT_FVG_CE", "ICT FVG 50 % (CE)", "sweep → MSS → ulaz limitom na sredini (CE) FVG-a"),
    "ote": ("ICT_OTE", "ICT OTE", "sweep → MSS → ulaz limitom u OTE zoni (62–79 % povlačenja)"),
    "ob": ("ICT_OB", "ICT order block", "sweep → MSS → ulaz limitom na order blocku prije pomaka"),
    "breaker": ("ICT_BREAKER", "ICT breaker", "probijeni order block postaje breaker → ulaz limitom na povratku"),
    "unicorn": ("ICT_UNICORN", "ICT unicorn", "breaker i FVG se preklapaju → ulaz limitom u preklopu"),
    "ifvg": ("ICT_IFVG", "ICT inverzni FVG", "FVG probijen zatvaranjem postaje inverzni → ulaz limitom na njemu"),
    "turtle": ("ICT_TURTLE", "ICT turtle soup", "lažni proboj prethodnog vrha/dna i povratak → ulaz na zatvaranju"),
    "sb": ("ICT_SB", "ICT silver bullet", "FVG u prozoru silver bulleta (03–04, 10–11, 14–15 NY) → ulaz limitom"),
}
STATUS = "NIJE PROŠLO TEST"


def _outcome(m: Any, s: dict[str, Any], target: float) -> tuple[str, float | None, float | None]:
    """(phase, result R, fill) on the bars known so far: order_ready | expired | filled | tp | sl | time."""
    i, side, px, stop = s["i"], s["side"], s["px"], s["stop"]
    n = len(m.c)
    end = int(m.day_end[m.day_id[i]])
    lim_end = min(end, i + 1 + EXPIRY)
    if s["entry"] == "sb":
        while lim_end > i + 1 and m.tm[lim_end - 1] >= s["sb_end"]:
            lim_end -= 1
    if s.get("limit"):
        rng = np.arange(i + 1, min(lim_end, n))
        touch = (m.l[rng] <= px) if side > 0 else (m.h[rng] >= px)
        if not touch.any():
            done = lim_end <= n - 1 or end < n
            return ("expired" if done else "order_ready"), None, None
        f = int(rng[np.argmax(touch)])
        fill = min(m.o[f], px) if side > 0 else max(m.o[f], px)
    else:
        f = i + 1
        if f >= n:
            return "order_ready", None, None
        fill = m.o[f]
    risk = abs(fill - stop)
    if risk <= 0:
        return "expired", None, None
    st, tg = fill - side * risk, fill + side * abs(target - fill)
    ex = int(np.searchsorted(m.tm[f:end], EXIT_MIN)) + f
    for k in range(f, min(ex, n)):
        if (m.l[k] <= st) if side > 0 else (m.h[k] >= st):
            return "sl", -1.0, float(fill)
        if k > f and ((m.h[k] >= tg) if side > 0 else (m.l[k] <= tg)):
            return "tp", abs(tg - fill) / risk, float(fill)
    if ex < n or end < n:
        last = min(ex, n) - 1
        return "time", float((m.c[last] - fill) * side / risk), float(fill)
    return "filled", None, float(fill)


def scan(bars: pd.DataFrame, symbol: str, since: pd.Timestamp) -> list[dict[str, Any]]:
    """ICT signals on closed M5 bars (UTC index) whose signal bar opened at/after `since`."""
    from lab.ict66 import Mkt, _signals

    b = bars.copy()
    b.index = b.index.tz_convert(NY)
    if len(b) < 300:
        return []
    m = Mkt(b)
    cost = COSTS[symbol].round_trip if symbol in COSTS else 0.0
    out = []
    for s in _signals(m):
        t = b.index[s["i"]]
        if t < since or not (SESSION[0] <= m.tm[s["i"]] < SESSION[1]) or s["entry"] not in MODELS:
            continue
        risk = abs(s["px"] - s["stop"])
        if risk <= 0:
            continue
        target = s["px"] + s["side"] * RR * risk
        phase, r, fill = _outcome(m, s, target)
        if r is not None and cost:
            r -= cost / risk
        out.append(
            {
                "model": s["entry"],
                "symbol": symbol,
                "side": int(s["side"]),
                "bar_t": int(t.timestamp()),
                "entry": float(s["px"]),
                "stop": float(s["stop"]),
                "target": float(target),
                "limit": bool(s.get("limit")),
                "phase": phase,
                "result_r": None if r is None else round(float(r), 3),
                "fill": fill,
            }
        )
    return out


def _px(v: float) -> str:
    return f"{v:,.2f}" if abs(v) >= 100 else f"{v:.5f}"


def run(db: Session, now: datetime | None = None, frames: dict[str, pd.DataFrame] | None = None) -> dict:
    from app.services.live_bars import frame

    now_ts = pd.Timestamp(now or datetime.now(UTC))
    users = list(db.scalars(select(User).where(User.active.is_(True))))
    report: dict[str, Any] = {}
    for sym in SYMBOLS:
        if frames is not None:
            bars, src = frames.get(sym), "test"
        else:
            bars, src = frame(db, sym, "5m", 3000)
        if bars is None or bars.empty:
            report[sym] = src
            continue
        if now_ts - bars.index[-1] > pd.Timedelta(hours=3):
            report[sym] = "tržište zatvoreno"
            continue
        sigs = scan(bars, sym, now_ts - pd.Timedelta(days=2))
        new = 0
        for s in sigs:
            cat, name, why = MODELS[s["model"]]
            key = f"ICT:{s['model']}:{sym}:{s['bar_t']}"
            row = db.scalar(select(TradeSignal).where(TradeSignal.key == key))
            if row is None:
                row = TradeSignal(
                    key=key,
                    strategy=cat,
                    symbol=sym,
                    direction="long" if s["side"] > 0 else "short",
                    phase=s["phase"],
                    entry=s["entry"],
                    stop=s["stop"],
                    target=s["target"],
                    rr=RR,
                    validated=False,
                    is_demo=False,
                    data_source=src,
                    meta={
                        "model": s["model"],
                        "name": name,
                        "reason": why,
                        "bar_t": s["bar_t"],
                        "tf": "5m",
                        "limit": s["limit"],
                        "status": STATUS,
                    },
                )
                db.add(row)
                new += 1
                fresh = now_ts.timestamp() - s["bar_t"] <= 20 * 60 and s["phase"] == "order_ready"
                if fresh:
                    arrow = "▲ KUPNJA" if s["side"] > 0 else "▼ PRODAJA"
                    kind = "limit" if s["limit"] else "na otvaranju"
                    body = (
                        f"{why}. Ulaz {kind} {_px(s['entry'])} · SL {_px(s['stop'])} · TP {_px(s['target'])} "
                        f"(2 R). Limit vrijedi 1 h, izlaz najkasnije 16:00 NY. Bez naloga."
                    )
                    for u in users:
                        notify(
                            db,
                            u,
                            cat,
                            f"{STATUS} · {sym} {name}: {arrow}",
                            body,
                            url=f"{URL}?s={sym}",
                            dedup_key=f"ict:{key}",
                        )
            else:
                row.phase, row.result_r = s["phase"], s["result_r"]
                row.updated_at = datetime.now(UTC)
            if s["fill"] is not None:
                row.meta = {**(row.meta or {}), "fill": s["fill"]}
        db.commit()
        report[sym] = f"{len(sigs)} signala (2 dana), novih {new}"
    return report
