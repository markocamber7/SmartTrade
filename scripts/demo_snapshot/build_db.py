"""Builds the database behind the public DEMO snapshot: synthetic prices only (DATA_MODE=demo, no network, no keys).

Run by make_snapshot.sh; never against the real database."""

from __future__ import annotations

import os
import signal
import sys
import time

assert os.environ.get("DATA_MODE") == "demo", "DATA_MODE=demo is required"
assert os.environ.get("DATABASE_URL", "").startswith("sqlite:"), "use a throw-away sqlite file"

from app.core.db import Base, get_engine, session_factory  # noqa: E402
from app.core.security import ensure_default_user  # noqa: E402
from app.services.catalog import seed_instruments  # noqa: E402
from app.workers.worker import JOBS  # noqa: E402

import app.models  # noqa: E402,F401

SKIP = {"backup", "kb_nightly", "kb_queue", "kb_report", "congress", "refresh_news", "dca_reminders", "weekly_report"}

Base.metadata.create_all(get_engine())
with session_factory()() as db:
    ensure_default_user(db)
    seed_instruments(db)

import importlib  # noqa: E402

class _Slow(Exception):
    pass


def _alarm(*_):  # noqa: ANN002
    raise _Slow("predugo (čeka mrežu)")


signal.signal(signal.SIGALRM, _alarm)
for rnd in range(2):  # twice: later jobs read what earlier ones wrote
    for name, path in JOBS.items():
        if name in SKIP:
            continue
        mod, fn = path.rsplit(".", 1)
        t0 = time.monotonic()
        signal.alarm(45)  # a job that waits for the (disabled) network is cut off
        try:
            with session_factory()() as db:
                getattr(importlib.import_module(mod), fn)(db)
            print(f"[{rnd}] {name}: ok ({time.monotonic() - t0:.1f}s)", file=sys.stderr)
        except Exception as exc:  # noqa: BLE001 - a job that needs the network simply has no demo output
            print(f"[{rnd}] {name}: skipped ({exc!r})"[:200], file=sys.stderr)
        finally:
            signal.alarm(0)

if __name__ == "__main__" and os.environ.get("DEMO_SERVE_PORT"):
    import uvicorn

    from app.main import create_app

    # same process: jobs that keep their output in memory (no redis here) are still visible to the API
    uvicorn.run(create_app(), host="127.0.0.1", port=int(os.environ["DEMO_SERVE_PORT"]), log_level="warning")
