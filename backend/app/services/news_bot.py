"""Round 40: news bot live. Daily paper signals from the three pre-registered rules, push, outcomes. No orders.

A: PROXY surprise in US releases (FRED values) · B: direction of the release-day reaction · C: news tone (GDELT).
Pushes for rules that passed the backtest go to NEWS (on by default); the others to NEWS_ALL (off by default).
"""

from __future__ import annotations

import contextlib
import json
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import pandas as pd
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import User
from app.services.forward import out_dir
from app.services.notifier import notify

REPORT = Path(__file__).resolve().parents[2] / "lab" / "output" / "news_bot" / "report.json"
LIVE = ["BTCUSDT", "ETHUSDT", "PAXGUSDT", "EURUSD", "GBPUSD", "XAUUSD"]
URL = "/agenti#vijesti-bot"
DISCLAIMER = "Informativno, nije financijski savjet."


def _file() -> Path:
    return out_dir() / "news_bot.json"


def report() -> dict[str, Any] | None:
    return json.loads(REPORT.read_text()) if REPORT.exists() else None


def passed_rules() -> set[str]:
    rep = report() or {}
    return {k for k, r in (rep.get("rules") or {}).items() if r.get("passes")}


def load_state() -> dict[str, Any]:
    f = _file()
    return json.loads(f.read_text()) if f.exists() else {"signals": []}


def save_state(st: dict[str, Any]) -> None:
    f = _file()
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_text(json.dumps(st, indent=1, default=str))


# ------------------------------------------------------------------ data
def _daily_db(db: Session, sym: str) -> pd.DataFrame | None:
    from app.services.market import get_series

    try:
        res = get_series(db, sym, "1d", 120)
    except Exception:  # noqa: BLE001 - a missing market is skipped with "nema podataka"
        return None
    if res.status != "ok" or res.is_demo or not res.candles:
        return None
    df = pd.DataFrame(
        {"close": [c.close for c in res.candles]},
        index=pd.DatetimeIndex([pd.Timestamp(c.ts).tz_convert("UTC").normalize() for c in res.candles]),
    )
    return df[~df.index.duplicated(keep="last")]


def daily(db: Session | None, sym: str) -> pd.DataFrame | None:
    if sym.endswith("USDT"):
        from lab.hunt import fetch

        try:
            df = fetch(sym, "D", pd.Timestamp.now(tz="UTC") - pd.Timedelta(days=120))
        except OSError:
            return None
        df.index = df.index.normalize()
        return df[["close"]]
    return _daily_db(db, sym) if db is not None else None


def calendar_fresh() -> dict[str, Any]:
    """Release calendar with series refreshed from FRED (the newest print appears on FRED shortly after release)."""
    from lab.fundamental import load_dates
    from lab.fundamental_data import fetch_series

    cal = load_dates()
    done: set[str] = set()
    for ev in cal["events"].values():
        sid = ev.get("series")
        if not sid or sid in done:
            continue
        done.add(sid)
        with contextlib.suppress(Exception):  # keep the stored values when FRED does not answer
            cal["series"][sid] = [[d, v] for d, v in fetch_series(sid)]
    return cal


def tone_recent(days: int = 45) -> dict[str, pd.Series]:
    import time

    from lab import news_bot as NB

    end = datetime.now(UTC)
    start = end - timedelta(days=days)
    out = {}
    for i, q in enumerate(NB.TONE_QUERIES):
        if i:
            time.sleep(10)  # GDELT: at most one request every 5 s
        try:
            rows = NB.gdelt_tone(q, start.strftime("%Y%m%d%H%M%S"), end.strftime("%Y%m%d%H%M%S"))
        except Exception:  # noqa: BLE001 - "nema podataka" for this query today
            continue
        s = pd.Series({d: v for d, v in rows}, dtype=float)
        s.index = pd.to_datetime(s.index, format="%Y%m%d", utc=True)
        out[q] = s.groupby(s.index.normalize()).mean().sort_index()
    return out


# ------------------------------------------------------------------ signals
def new_signals(
    frames: dict[str, pd.DataFrame], cal: dict[str, Any], tone: dict[str, pd.Series], today: pd.Timestamp
) -> list[dict[str, Any]]:
    """Signals for the last CLOSED day (yesterday). Entry at its close, exactly as in the backtest."""
    from lab import news_bot as NB

    day = today - pd.Timedelta(days=1)
    out = []
    for sym, df in frames.items():
        if day not in df.index:
            continue
        for rule in ("A", "B", "C"):
            sig = NB.rule_signals(rule, df, sym, cal, tone)
            d = sig.get(day)
            if not d:
                continue
            for hold in NB.HOLDS:
                out.append(
                    {
                        "id": f"{rule}{hold}:{sym}:{day.date().isoformat()}",
                        "rule": f"{rule}{hold}",
                        "symbol": sym,
                        "day": day.date().isoformat(),
                        "dir": int(d),
                        "entry": float(df.loc[day, "close"]),
                        "hold": hold,
                        "exit_day": None,
                        "exit": None,
                        "net_pct": None,
                    }
                )
    return out


def close_due(st: dict[str, Any], frames: dict[str, pd.DataFrame]) -> int:
    from lab import news_bot as NB

    n = 0
    for s in st["signals"]:
        if s["net_pct"] is not None or s["symbol"] not in frames:
            continue
        df = frames[s["symbol"]]
        d0 = pd.Timestamp(s["day"], tz="UTC")
        after = df.index[df.index > d0]
        if len(after) < s["hold"]:
            continue
        ex = after[s["hold"] - 1]
        px = float(df.loc[ex, "close"])
        s["exit_day"], s["exit"] = ex.date().isoformat(), px
        s["net_pct"] = (s["dir"] * (px / s["entry"] - 1) - NB.cost(s["symbol"], s["entry"])) * 100
        n += 1
    return n


def _px(v: float) -> str:
    return f"{v:,.2f}" if abs(v) >= 100 else f"{v:.5f}"


def run(db: Session, now: datetime | None = None) -> dict[str, Any]:
    """Worker job (daily after the 00:00 UTC close)."""
    from lab import news_bot as NB

    now = now or datetime.now(UTC)
    today = pd.Timestamp(now).normalize()
    frames = {s: df for s in LIVE if (df := daily(db, s)) is not None}
    cal = calendar_fresh()
    tone = tone_recent()
    st = load_state()
    have = {s["id"] for s in st["signals"]}
    fresh = [s for s in new_signals(frames, cal, tone, today) if s["id"] not in have]
    st["signals"] += fresh
    closed = close_due(st, frames)
    st["updated_at"] = now.isoformat()
    st["missing"] = [s for s in LIVE if s not in frames]
    st["tone_ok"] = sorted(tone)
    save_state(st)
    ok = passed_rules()
    sent = 0
    users = list(db.scalars(select(User).where(User.active.is_(True))))
    for s in fresh:
        good = s["rule"] in ok
        cat = "NEWS" if good else "NEWS_ALL"
        tag = "NEPOTVRĐENO" if good else "NIJE PROŠLO TEST"
        side = "LONG" if s["dir"] > 0 else "SHORT"
        title = f"{tag} · Vijesti {s['rule']}: {s['symbol']} {side}"
        body = (
            f"{NB.RULES[s['rule'][0]]}. Ulaz ~{_px(s['entry'])} (zatvaranje {s['day']}), izlaz nakon {s['hold']} d. "
            f"Papirnato, bez naloga. {DISCLAIMER}"
        )
        for u in users:
            sent += notify(db, u, cat, title, body, url=URL, dedup_key=f"newsbot:{s['id']}") == "sent"
    return {"new": len(fresh), "closed": closed, "sent": sent, "missing": st["missing"]}


# ------------------------------------------------------------------ view
def view() -> dict[str, Any]:
    from lab import news_bot as NB

    st = load_state()
    rep = report()
    ok = passed_rules()
    paper: dict[str, dict[str, Any]] = {}
    for rule in [f"{r}{h}" for r in NB.RULES for h in NB.HOLDS]:
        xs = [s["net_pct"] for s in st["signals"] if s["rule"] == rule and s["net_pct"] is not None]
        paper[rule] = {
            "n": len(xs),
            "mean_pct": sum(xs) / len(xs) if xs else None,
            "open": sum(1 for s in st["signals"] if s["rule"] == rule and s["net_pct"] is None),
        }
    return {
        "round": 40,
        "backtest": rep,
        "passed": sorted(ok),
        "paper": paper,
        "recent": list(reversed(st["signals"][-40:])),
        "updated_at": st.get("updated_at"),
        "missing": st.get("missing", []),
        "tone_ok": st.get("tone_ok", []),
        "status": "ok" if st.get("updated_at") else "čeka",
        "note": "Signali su papirnati; nalog se nikad ne šalje. Push za pravila koja nisu prošla test je isključen "
        "dok ga ne uključiš (Signali → Tehnika → Vijesti: sva pravila). " + DISCLAIMER,
    }
