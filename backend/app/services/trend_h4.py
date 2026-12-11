"""Round 36: hourly paper tracking of strategy A (Donchian H4) + push for new signals and closed trades. No orders."""

from __future__ import annotations

import json
from typing import Any

import pandas as pd
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models import User
from app.services.forward import out_dir
from app.services.notifier import notify

CATEGORY = "TREND_H4"
URL = "/tocnost"


def _file():  # noqa: ANN202
    return out_dir() / "trend_h4.json"


def _px(v: float | None) -> str:
    if v is None:
        return "—"
    return f"{v:,.2f}" if abs(v) >= 100 else f"{v:.5f}"


def _t(s: int) -> str:
    return pd.Timestamp(s, unit="s", tz="UTC").tz_convert("Europe/Zagreb").strftime("%d.%m. %H:%M")


def messages(data: dict[str, Any]) -> list[tuple[str, str, str]]:
    """(dedup key, title, body) for every pending signal and every closed trade in the forward period."""
    out = []
    for m in data.get("markets", []):
        if m.get("status") != "ok":
            continue
        sym = m["symbol"]
        p = m.get("pending")
        if p:
            out.append(
                (
                    f"th4:sig:{sym}:{p['signal_time']}:{p['direction']}",
                    f"NEPOTVRĐENO · {sym} Trend H4: {p['direction'].upper()}",
                    f"Signal na zatvaranju H4 svijeće {_t(p['signal_time'])} (Zagreb). "
                    f"Ulaz na otvaranju sljedeće ~{_px(p['entry_est'])}, početni SL ~{_px(p['sl_est'])} (2×ATR), "
                    "zatim trailing. Bez TP-a. Papirnato, bez naloga.",
                )
            )
        for t in m.get("closed", []):
            out.append(
                (
                    f"th4:close:{sym}:{t['signal_time']}",
                    f"{sym} Trend H4 zatvoren: {t['net_r']:+.2f} R",
                    f"{t['direction'].upper()} {_px(t['entry'])} → {_px(t['exit'])} ({t['exit_reason']}), "
                    "neto nakon troškova.",
                )
            )
    return out


def run_and_notify(db: Session) -> dict:
    from lab.spec5.live import run

    data = run(get_settings().oanda_api_key)
    f = _file()
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_text(json.dumps(data, indent=1, default=str))
    sent = 0
    msgs = messages(data)
    for u in db.scalars(select(User)):
        for key, title, body in msgs:
            sent += notify(db, u, CATEGORY, title, body, url=URL, dedup_key=key) == "sent"
    return {"markets": len(data["markets"]), "messages": len(msgs), "sent": sent, "n": data["summary"]["n"]}


def view() -> dict:
    f = _file()
    if not f.exists():
        return {
            "status": "čeka",
            "message": "Radnik još nije pokrenuo praćenje (svaki sat u :07).",
            "markets": [],
            "summary": {},
        }
    data = json.loads(f.read_text())
    data["status"] = "ok"
    data["disclaimer"] = "Informativno, nije financijski savjet."
    return data
