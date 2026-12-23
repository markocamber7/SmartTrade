"""Alerts drawn on the chart: a horizontal line, a trend line / ray (extended to the right) or a zone.

Each drawing with ``alert: true`` is checked every 5 minutes against the latest price. The first check only records on
which side of the level the price is; a push goes out once when the side changes, then the alert switches itself off
(one-shot, like a broker alert). Only a notification: nothing here places an order.
"""

from __future__ import annotations

from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import ChartDrawing, User

ALERT_TYPES = ("hline", "line", "ray", "rect")


def level_at(d: dict, now_ts: float) -> tuple[float, float] | None:
    """(low, high) price band the drawing stands for at ``now_ts``; a line is a band of zero width."""
    p1, p2 = d.get("p1") or {}, d.get("p2") or {}
    try:
        if d["type"] == "hline":
            v = float(p1["price"])
            return v, v
        if d["type"] in ("line", "ray"):
            t1, t2 = float(p1["time"]), float(p2["time"])
            y1, y2 = float(p1["price"]), float(p2["price"])
            if t2 == t1:
                return None
            v = y1 + (y2 - y1) * (now_ts - t1) / (t2 - t1)  # the line extended to now
            return v, v
        if d["type"] == "rect":
            a, b = float(p1["price"]), float(p2["price"])
            return min(a, b), max(a, b)
    except (KeyError, TypeError, ValueError):
        return None
    return None


def side_of(price: float, band: tuple[float, float]) -> str:
    lo, hi = band
    if price > hi:
        return "iznad"
    if price < lo:
        return "ispod"
    return "unutra"


def describe(d: dict, before: str, after: str) -> str:
    kind = {"hline": "horizontalnu liniju", "line": "trend liniju", "ray": "zraku", "rect": "zonu"}[d["type"]]
    if d["type"] == "rect":
        return f"ušla u {kind}" if after == "unutra" else f"izašla iz zone ({after})"
    return f"probila {kind} prema {'gore' if after == 'iznad' else 'dolje'}"


def check(db: Session, price_of=None, now: datetime | None = None) -> dict:
    from app.services.notifier import notify
    from app.services.tools import last_price

    price_of = price_of or (lambda s: last_price(db, s))
    now = now or datetime.now(UTC)
    rows = db.scalars(select(ChartDrawing)).all()
    checked = fired = 0
    prices: dict[str, float | None] = {}
    for row in rows:
        data = list(row.data or [])
        if not any(isinstance(d, dict) and d.get("alert") for d in data):
            continue
        if row.symbol not in prices:
            prices[row.symbol] = price_of(row.symbol)
        price = prices[row.symbol]
        if price is None:
            continue
        changed = False
        for i, d in enumerate(data):
            if not (isinstance(d, dict) and d.get("alert") and d.get("type") in ALERT_TYPES):
                continue
            band = level_at(d, now.timestamp())
            if band is None:
                continue
            checked += 1
            s = side_of(price, band)
            before = d.get("alert_side")
            nd = {**d, "alert_side": s}
            # a line fires on any side change; a zone fires on entering it (and on leaving if it was armed inside)
            if before and before != s and (d["type"] != "rect" or s == "unutra" or before == "unutra"):
                nd.update({"alert": False, "alerted_at": now.isoformat(), "alerted_price": price})
                user = db.get(User, row.user_id)
                if user is not None:
                    notify(
                        db,
                        user,
                        "price_alert",
                        f"{row.symbol}: cijena {describe(d, before, s)}",
                        f"Cijena {price:g} · razina {band[0]:g}{'' if band[0] == band[1] else f'–{band[1]:g}'}. "
                        "Alarm s charta, informativno.",
                        url=f"/chart?s={row.symbol}",
                        dedup_key=f"dalert:{row.id}:{d.get('id', i)}:{now.isoformat()[:16]}",
                    )
                fired += 1
            if nd != d:
                data[i] = nd
                changed = True
        if changed:
            row.data = data  # new list so the JSON column is marked dirty
            db.commit()
    return {"checked": checked, "fired": fired}


def merge(server: list, incoming: list) -> list:
    """Saving from a stale browser tab must not re-arm an alert the worker already fired."""
    fired = {d.get("id"): d for d in server if isinstance(d, dict) and d.get("id") and d.get("alerted_at")}
    out = []
    for d in incoming:
        s = fired.get(d.get("id")) if isinstance(d, dict) else None
        if s and not d.get("alerted_at") and d.get("alert") and not d.get("rearm"):
            d = {**d, "alert": False, "alerted_at": s["alerted_at"], "alerted_price": s.get("alerted_price")}
        if isinstance(d, dict) and "rearm" in d:
            d = {k: v for k, v in d.items() if k not in ("rearm", "alerted_at", "alerted_price", "alert_side")}
        out.append(d)
    return out
