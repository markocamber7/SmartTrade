"""Prop-firm protection: a filter on SIGNALS, never on orders (the app places none).

Limits are measured on trades the user entered in "Portfelj i dnevnik" (ExecutedTrade), in % of the account:
- daily loss: today's closed losses + risk still open + the next trade's risk must stay within the limit;
- total loss: closed result since the start date + open risk + the next trade's risk, from the starting balance;
- trades per day, losses in a row (pause until the next day), and no signals around high-impact news.
When a limit is reached the signal is still recorded for the forward test (results stay honest), but it is not
pushed as an entry; the user gets one note per day saying why.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from zoneinfo import ZoneInfo

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import ExecutedTrade, NewsItem, User

DEFAULTS: dict = {
    "enabled": False,  # off until the user switches it on in Signali → Prop pravila
    "daily_loss_pct": 4.0,  # most prop firms: 5 %; one point of buffer
    "max_loss_pct": 8.0,  # most prop firms: 10 % from the starting balance
    "max_trades_day": 3,
    "max_losses_row": 3,
    "news_min": 15,  # no signals this many minutes before and after a high-impact event
    "risk_pct": 0.5,  # risk per trade used for the check and the size in the push
    "start": None,  # ISO date the challenge started (total loss is counted from here)
}
LIMITS = {
    "daily_loss_pct": (0.5, 20.0),
    "max_loss_pct": (1.0, 50.0),
    "max_trades_day": (1, 50),
    "max_losses_row": (1, 20),
    "news_min": (0, 240),
    "risk_pct": (0.05, 5.0),
}
# currencies whose high-impact news move each market (FX: both currencies; gold, oil, US indices, crypto: USD)
_USD = ("XAU", "XAG", "USOIL", "WTI", "US500", "US100", "US30", "NAS", "SPX", "BTC", "ETH", "SOL", "BNB", "XRP", "PAXG")


def rules(user: User) -> dict:
    return {**DEFAULTS, **(user.prop_rules or {})}


def clean(data: dict) -> dict:
    """Validate a settings update; unknown keys are dropped, numbers are clamped to sane limits."""
    out: dict = {}
    if "enabled" in data:
        out["enabled"] = bool(data["enabled"])
    for k, (lo, hi) in LIMITS.items():
        if k in data and data[k] is not None:
            v = float(data[k])
            v = min(max(v, lo), hi)
            out[k] = int(v) if k in ("max_trades_day", "max_losses_row", "news_min") else round(v, 2)
    if "start" in data:
        st = data["start"]
        out["start"] = datetime.fromisoformat(str(st)).date().isoformat() if st else None
    return out


def currencies(symbol: str) -> set[str]:
    s = symbol.upper()
    if len(s) == 6 and s.isalpha() and not s.startswith(("XAU", "XAG")):
        return {s[:3], s[3:]}
    if s.startswith(_USD) or s.endswith("USD") or s.endswith("USDT"):
        return {"USD"}
    return set()


def _aware(t: datetime) -> datetime:
    return t if t.tzinfo else t.replace(tzinfo=UTC)


def news_block(db: Session, symbol: str, minutes: int, now: datetime) -> NewsItem | None:
    if minutes <= 0:
        return None
    ccys = currencies(symbol)
    if not ccys:
        return None
    rows = db.scalars(
        select(NewsItem).where(
            NewsItem.kind == "CALENDAR",
            NewsItem.impact == "high",
            NewsItem.published_at >= now - timedelta(minutes=minutes),
            NewsItem.published_at <= now + timedelta(minutes=minutes),
        )
    ).all()
    for n in rows:
        if ccys & set(n.symbols or []):
            return n
    return None


def status(
    db: Session, user: User, symbol: str | None = None, now: datetime | None = None, force: bool = False
) -> dict:
    """Where the user stands against each limit, and whether a new signal may be pushed as an entry.

    `force` applies the limits even when the user has the prop guard switched off (the council's Sentinel).
    """
    now = now or datetime.now(UTC)
    r = rules(user)
    if force:
        r = {**r, "enabled": True}
    tz = ZoneInfo(user.timezone or "Europe/Zagreb")
    day0 = now.astimezone(tz).replace(hour=0, minute=0, second=0, microsecond=0).astimezone(UTC)
    start = datetime.fromisoformat(r["start"]).replace(tzinfo=tz).astimezone(UTC) if r.get("start") else None
    trades = db.scalars(
        select(ExecutedTrade).where(ExecutedTrade.user_id == user.id).order_by(ExecutedTrade.opened_at)
    ).all()
    closed = [t for t in trades if t.closed_at is not None and t.r is not None]
    open_ = [t for t in trades if t.closed_at is None]
    today_pnl = total_pnl = 0.0
    for t in closed:
        at = _aware(t.closed_at)  # type: ignore[arg-type]
        v = float(t.r or 0) * float(t.risk_pct or 0)  # % of the account
        if at >= day0:
            today_pnl += v
        if start is None or at >= start:
            total_pnl += v
    open_risk = sum(float(t.risk_pct or 0) for t in open_)
    n_today = sum(1 for t in trades if _aware(t.opened_at) >= day0)
    row = 0
    for t in reversed(closed):
        if (t.r or 0) < 0:
            row += 1
        else:
            break
    last_loss_today = bool(closed) and _aware(closed[-1].closed_at) >= day0  # type: ignore[arg-type]
    day_used = max(0.0, -today_pnl) + open_risk
    total_used = max(0.0, -total_pnl) + open_risk
    nxt = float(r["risk_pct"])
    reasons: list[dict] = []
    if day_used + nxt > r["daily_loss_pct"] + 1e-9:
        reasons.append(
            {
                "code": "daily",
                "text": f"dnevni gubitak: iskorišteno {day_used:.2f} % od {r['daily_loss_pct']:.1f} % "
                f"(sljedeći trade {nxt:.2f} % bi prešao granicu)",
            }
        )
    if total_used + nxt > r["max_loss_pct"] + 1e-9:
        reasons.append(
            {"code": "total", "text": f"ukupni gubitak: {total_used:.2f} % od {r['max_loss_pct']:.1f} % dopuštenih"}
        )
    if n_today >= r["max_trades_day"]:
        reasons.append({"code": "count", "text": f"danas već {n_today} tradea (limit {r['max_trades_day']})"})
    if row >= r["max_losses_row"] and last_loss_today:
        reasons.append({"code": "row", "text": f"{row} gubitka zaredom: pauza do sutra"})
    ev = news_block(db, symbol, int(r["news_min"]), now) if symbol else None
    if ev is not None:
        mins = int((_aware(ev.published_at) - now).total_seconds() // 60)
        when = f"za {mins} min" if mins >= 0 else f"prije {-mins} min"
        reasons.append({"code": "news", "text": f"važna vijest {when}: {ev.title[:80]}"})
    return {
        "enabled": bool(r["enabled"]),
        "allowed": (not r["enabled"]) or not reasons,
        "reasons": reasons if r["enabled"] else [],
        "rules": r,
        "today_pnl_pct": round(today_pnl, 2),
        "total_pnl_pct": round(total_pnl, 2),
        "open_risk_pct": round(open_risk, 2),
        "day_used_pct": round(day_used, 2),
        "day_left_pct": round(max(0.0, r["daily_loss_pct"] - day_used), 2),
        "total_used_pct": round(total_used, 2),
        "total_left_pct": round(max(0.0, r["max_loss_pct"] - total_used), 2),
        "trades_today": n_today,
        "losses_row": row,
        "source": "tradeovi upisani u Portfelj i dnevnik",
    }


def gate(db: Session, user: User, symbol: str, now: datetime | None = None) -> tuple[bool, str, list[dict]]:
    """(push as entry?, one-line reason, reasons) for the signal engines."""
    st = status(db, user, symbol, now)
    if st["allowed"]:
        return True, "", []
    return False, "; ".join(x["text"] for x in st["reasons"]), st["reasons"]


def asset_class_of(db: Session, symbol: str) -> str | None:
    from app.models import Instrument

    inst = db.get(Instrument, symbol)
    if inst is not None:
        return inst.asset_class
    if symbol.endswith("USDT"):
        return "crypto"
    return "fx" if len(symbol) == 6 and symbol.isalpha() else None


def blocked_push(db: Session, user: User, symbol: str, why: str, url: str) -> None:
    """At most one note per day per symbol: the entry was not pushed because a limit was reached."""
    from app.services.notifier import notify

    day = datetime.now(UTC).date().isoformat()
    notify(
        db,
        user,
        "TRADING",
        f"Zaštita: signal {symbol} nije poslan kao ulaz",
        f"{why}. Signal je zabilježen za statistiku, ali danas ga ne trebaš uzeti.",
        url=url,
        dedup_key=f"prop:{user.id}:{symbol}:{day}",
    )


def eurusd(db: Session) -> float | None:
    """Last real (non-DEMO) EUR/USD close for converting a EUR account; None when there is none."""
    from app.services.market import get_series

    try:
        res = get_series(db, "EURUSD", "1d", 3, fetch_if_stale=False)
    except Exception:  # noqa: BLE001 - sizing is optional in a push
        return None
    if res.status != "ok" or res.is_demo or not res.candles:
        return None
    return float(res.candles[-1].close)


def size_line(
    user: User,
    symbol: str,
    asset_class: str | None,
    entry: float | None,
    stop: float | None,
    eur_usd: float | None = None,
) -> str:
    """'Veličina ~0,12 lot (rizik 0,5 % = 50 EUR)' for the push, or '' when it cannot be computed honestly."""
    from app.services import sizing as SZ

    if entry is None or stop is None or not asset_class:
        return ""
    r = rules(user)
    try:
        ps = SZ.position_size(
            user.account_size,
            r["risk_pct"] / 100,
            entry,
            stop,
            symbol,
            asset_class,
            account_ccy=user.account_currency,
            eurusd=eur_usd,
        )
    except ValueError:
        return ""
    if not ps.size:
        return ""
    risk = f"rizik {r['risk_pct']:g} % = {ps.risk_amount:g} {user.account_currency}"
    return f" · veličina ~{ps.size:g} {ps.size_unit} ({risk})"
