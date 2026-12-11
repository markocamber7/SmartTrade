"""Forward-test journal for the app: the worker runs lab.forward daily; the API serves the latest journal."""

from __future__ import annotations

import json
import os
from pathlib import Path

from sqlalchemy.orm import Session

from app.core.config import get_settings

REPO_FORWARD = Path(__file__).resolve().parents[3] / "forward"


def out_dir() -> Path:
    cache = os.environ.get("SMARTTRADE_CACHE_DIR")
    return Path(cache) / "forward" if cache else REPO_FORWARD


def run_daily(db: Session) -> dict:
    s = get_settings()
    if s.oanda_api_key:
        os.environ.setdefault("OANDA_API_KEY", s.oanda_api_key)
    from lab.forward import run

    return run(out_dir())["meta"]


def _with_trend_h4(data: dict) -> dict:
    """Round 36 (A Donchian H4) first in the summary, so the Točnost table always shows it."""
    from app.services import trend_h4

    t = trend_h4.view()
    if t.get("status") != "ok":
        return data
    s = t["summary"]
    row = {
        "name": t["name"],
        "status": "ok",
        "closed": {"n": s["n"], "win": s["win"], "mean_r": s["mean_r"], "p": s["p"]},
        "open": s["open"],
        "pending": s["pending"],
        "sum_r": s["sum_r"],
        "backtest_mean_r": t["backtest"]["mean_r"],
    }
    data["summary"] = {t["key"]: row, **(data.get("summary") or {})}
    return data


def view() -> dict:
    for d in (out_dir(), REPO_FORWARD, Path("/forward")):
        p = d / "journal.json"
        if p.exists():
            data = json.loads(p.read_text())
            data["disclaimer"] = "Informativno, nije financijski savjet."
            return _with_trend_h4(data)
    return _with_trend_h4(
        {"meta": None, "summary": {}, "trades": [], "disclaimer": "Informativno, nije financijski savjet."}
    )
