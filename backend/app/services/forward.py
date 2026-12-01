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


def view() -> dict:
    for d in (out_dir(), REPO_FORWARD, Path("/forward")):
        p = d / "journal.json"
        if p.exists():
            data = json.loads(p.read_text())
            data["disclaimer"] = "Informativno, nije financijski savjet."
            return data
    return {"meta": None, "summary": {}, "trades": [], "disclaimer": "Informativno, nije financijski savjet."}
