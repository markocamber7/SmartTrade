"""Operations: health of every worker job, alerts to admins, daily database backup (and restore).

The forward test only means something if the worker ran every day, so:
- every job run is recorded (last run, last success, duration, last error) in app state
- a health job every 15 min pushes a "SUSTAV" alert to admins when a job is late or failing (at most every 6 h per job)
- a daily backup writes every table except re-fetchable market data to gzipped JSON (kept 30 days)
"""

from __future__ import annotations

import gzip
import json
import sys
import time
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from typing import Any

from sqlalchemy import func, select, text
from sqlalchemy.orm import Session

from app.core import state

HEALTH_KEY = "job_health"
STARTED_KEY = "worker_started"
BACKUP_DIR = Path(__file__).resolve().parents[2] / "lab" / "output" / "backups"
KEEP_BACKUPS = 30
# re-fetchable or bulky tables are not backed up (they come back from the sources)
SKIP_TABLES = {"candles", "news_items", "ai_cache", "scan_results", "alembic_version"}

M, H, D = 60, 3600, 86400
# longest normal gap between two successful runs (cron interval with a margin)
EXPECT: dict[str, tuple[str, int]] = {
    "refresh_quotes": ("Cijene", 20 * M),
    "refresh_news": ("Vijesti", 40 * M),
    "run_trading_engine": ("Zajednički signali", 20 * M),
    "user_strategies": ("Moje strategije (signali korisnika)", 20 * M),
    "price_alerts": ("Alarmi: cijena, crteži, kalendar", 20 * M),
    "warm_queue": ("Red za podatke", 15 * M),
    "fa_live": ("Fundamentalna analiza uživo", 50 * M),
    "news_desk": ("Puls tržišta", 2 * H + 30 * M),
    "run_scanner": ("Skener", 2 * H + 30 * M),
    "kb_queue": ("Baza znanja (red)", 2 * H + 30 * M),
    "opportunities": ("Prilike", 13 * H),
    "dca_reminders": ("DCA podsjetnici", 26 * H),
    "weekly_report": ("Tjedni izvještaj", 8 * D),
    "congress": ("Kongres", 26 * H),
    "trend_refresh": ("Trend", 26 * H),
    "crypto_trend": ("Kripto trend", 26 * H),
    "forward_test": ("Forward test (lab)", 26 * H),
    "trend_h4": ("Trend H4 (papirnato)", 2 * H + 30 * M),
    "rsi2_index": ("RSI(2) indeksi (krug 81, papirnato)", 13 * H),
    "orb5_paper": ("ORB 5 min US100 (krug 84, papirnato)", 3 * D + 6 * H),
    "paper217": ("Portfelj IBS + TT + vikend gap (krug 217, papirnato)", 2 * H + 30 * M),
    "dvol_stretch": ("DVOL stretch BTC/ETH (krug 101, papirnato)", 13 * H),
    "supertrend_1h": ("Supertrend 1h kripto (krug 116, papirnato)", 3 * H),
    "tsmom_weekly": ("Tjedni momentum BTC/ETH (krug 119, papirnato)", 26 * H),
    "index_vrp": ("Premija volatilnosti indeksa (krug 127, papirnato)", 26 * H),
    "night_hunt": ("Noćni lov: pobjednici 138–144 (papirnato)", 2 * H + 30 * M),
    "vol_forecast": ("TimesFM volatilnost (krug 37)", 2 * H + 30 * M),
    "strategy_hunt": ("Lov na strategije (krug 38)", 26 * H),
    "news_bot": ("Bot za vijesti (krug 40)", 26 * H),
    "qt_bot": ("Quarterly Theory bot", 50 * M),
    "donchian_ref": ("Donchian trend (krug 45, papirnato)", 4 * H + 30 * M),
    "funding_carry": ("Funding carry (krug 59, papirnato)", 26 * H),
    "orderflow_e": ("Order flow model E (krug 44, papirnato)", 10 * M),
    "kb_nightly": ("Baza znanja (noć)", 26 * H),
    "kb_report": ("Jutarnji izvještaj", 26 * H),
    "backup": ("Backup baze", 26 * H),
    "agent_desk": ("Agentski stol (dnevne presude)", 26 * H),
    "agent_eval": ("Agentski stol (ishodi)", 2 * H + 30 * M),
    "fa_weekly": ("Fundamentalna (tjedno)", 8 * D),
}


def _now() -> float:
    return time.time()


# ------------------------------------------------------------------ job health
def record(name: str, ok: bool, seconds: float, error: str | None = None) -> None:
    h: dict[str, dict] = state.get(HEALTH_KEY, {}) or {}
    j = h.get(name, {"runs": 0, "fails": 0})
    now = _now()
    j["last_run"] = now
    j["runs"] = int(j.get("runs", 0)) + 1
    j["duration"] = round(seconds, 2)
    if ok:
        j["last_ok"] = now
        j["streak_fail"] = 0
    else:
        j["fails"] = int(j.get("fails", 0)) + 1
        j["streak_fail"] = int(j.get("streak_fail", 0)) + 1
        j["last_error"] = (error or "")[:300]
        j["error_at"] = now
    h[name] = j
    state.put(HEALTH_KEY, h)


def mark_started() -> None:
    state.put(STARTED_KEY, _now())


def jobs_view(now: float | None = None) -> list[dict]:
    now = now or _now()
    h: dict[str, dict] = state.get(HEALTH_KEY, {}) or {}
    started = float(state.get(STARTED_KEY, 0) or 0)
    out = []
    for name, (label, expect) in EXPECT.items():
        j = h.get(name, {})
        last_ok = j.get("last_ok")
        ref = last_ok or started or None
        late = ref is not None and now - ref > expect and (started and now - started > expect)
        if j.get("streak_fail", 0) >= 3:
            status = "greška"
        elif late:
            status = "kasni"
        elif last_ok:
            status = "radi"
        else:
            status = "čeka prvo pokretanje"
        out.append(
            {
                "job": name,
                "label": label,
                "status": status,
                "expect_s": expect,
                "last_run": j.get("last_run"),
                "last_ok": last_ok,
                "duration": j.get("duration"),
                "runs": j.get("runs", 0),
                "fails": j.get("fails", 0),
                "streak_fail": j.get("streak_fail", 0),
                "last_error": j.get("last_error"),
                "error_at": j.get("error_at"),
            }
        )
    return out


def check(db: Session) -> dict:
    """Worker job (every 15 min): push admins about late or failing jobs (one alert per job per 6 h)."""
    from app.models import User
    from app.services.notifier import notify

    bad = [j for j in jobs_view() if j["status"] in ("kasni", "greška")]
    if not bad:
        return {"ok": True}
    admins = db.scalars(select(User).where(User.is_admin.is_(True), User.active.is_(True))).all()
    bucket = int(_now() // (6 * H))
    for j in bad:
        body = f"Zadnji uspjeh: {_ago(j['last_ok'])}. " + (
            f"Greška: {j['last_error'][:140]}" if j["status"] == "greška" and j["last_error"] else ""
        )
        for u in admins:
            notify(
                db,
                u,
                "SUSTAV",
                f"Sustav: {j['label']} {j['status']}",
                body,
                url="/sustav",
                dedup_key=f"ops:{j['job']}:{bucket}",
            )
    return {"ok": False, "bad": [j["job"] for j in bad]}


def _ago(ts: float | None) -> str:
    if not ts:
        return "nikad"
    s = int(_now() - ts)
    if s < 3600:
        return f"prije {s // 60} min"
    if s < 2 * D:
        return f"prije {s // 3600} h"
    return f"prije {s // D} dana"


# ------------------------------------------------------------------ backup / restore
def _tables():
    import app.models  # noqa: F401 - registers every table on the metadata (needed when run as a CLI)
    from app.core.db import Base

    return Base.metadata.sorted_tables


def _jsonable(v: Any) -> Any:
    if isinstance(v, (datetime, date)):
        return v.isoformat()
    return v


def backup(db: Session, directory: Path | None = None) -> dict:
    """Daily: every table (except re-fetchable market data) → gzipped JSON. Keeps the last 30 files."""
    d = directory or BACKUP_DIR
    d.mkdir(parents=True, exist_ok=True)
    data: dict[str, Any] = {"created_at": datetime.now(UTC).isoformat(), "tables": {}}
    counts: dict[str, int] = {}
    for table in _tables():
        if table.name in SKIP_TABLES:
            continue
        rows = [{k: _jsonable(v) for k, v in r._mapping.items()} for r in db.execute(table.select())]
        data["tables"][table.name] = rows
        counts[table.name] = len(rows)
    data["state"] = {k: state.get(k) for k in ("challenges",)}
    name = f"smarttrade_{datetime.now(UTC):%Y-%m-%d_%H%M}.json.gz"
    path = d / name
    with gzip.open(path, "wt", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False)
    files = sorted(d.glob("smarttrade_*.json.gz"))
    for old in files[:-KEEP_BACKUPS]:
        old.unlink(missing_ok=True)
    return {"file": name, "bytes": path.stat().st_size, "rows": counts}


def backups(directory: Path | None = None) -> list[dict]:
    d = directory or BACKUP_DIR
    if not d.exists():
        return []
    return [
        {"file": p.name, "bytes": p.stat().st_size, "at": datetime.fromtimestamp(p.stat().st_mtime, UTC).isoformat()}
        for p in sorted(d.glob("smarttrade_*.json.gz"), reverse=True)
    ]


def restore(db: Session, path: Path) -> dict:
    """Insert a backup into an EMPTY database (fresh install after `alembic upgrade head`). Never overwrites rows."""
    with gzip.open(path, "rt", encoding="utf-8") as f:
        data = json.load(f)
    done: dict[str, int] = {}
    tables = _tables()
    if not data.get("tables"):
        raise RuntimeError("backup nema tablica")
    for table in tables:
        rows = data["tables"].get(table.name)
        if not rows:
            continue
        if db.scalar(select(func.count()).select_from(table)):
            raise RuntimeError(f"tablica {table.name} nije prazna, vraćanje se ne radi preko postojećih podataka")
        conv = []
        for r in rows:
            row = {}
            for c in table.columns:
                v = r.get(c.name)
                try:
                    pt = c.type.python_type
                except NotImplementedError:
                    pt = None
                if isinstance(v, str) and pt is datetime:
                    v = datetime.fromisoformat(v)
                elif isinstance(v, str) and pt is date:
                    v = date.fromisoformat(v)
                row[c.name] = v
            conv.append(row)
        db.execute(table.insert(), conv)
        done[table.name] = len(conv)
    db.commit()
    if db.bind is not None and db.bind.dialect.name == "postgresql":  # move id sequences past the restored rows
        for table in tables:
            if table.name in done and "id" in table.columns:
                db.execute(
                    text(
                        f"SELECT setval(pg_get_serial_sequence('{table.name}', 'id'), "
                        f"COALESCE((SELECT MAX(id) FROM {table.name}), 1))"
                    )
                )
        db.commit()
    return done


def job_backup(db: Session) -> dict:
    return backup(db)


# ------------------------------------------------------------------ overview for the screen
def system_view(db: Session) -> dict:
    from app.models import TradeSignal, User, UserStrategy

    since = datetime.now(UTC) - timedelta(days=14)
    rows = db.execute(select(TradeSignal.created_at, TradeSignal.user_id).where(TradeSignal.created_at >= since)).all()
    per_day: dict[str, dict[str, int]] = {}
    for i in range(14, -1, -1):
        k = (datetime.now(UTC) - timedelta(days=i)).strftime("%Y-%m-%d")
        per_day[k] = {"shared": 0, "users": 0}
    for created, uid in rows:
        k = created.strftime("%Y-%m-%d")
        if k in per_day:
            per_day[k]["users" if uid else "shared"] += 1
    jobs = jobs_view()
    return {
        "jobs": jobs,
        "summary": {
            s: sum(1 for j in jobs if j["status"] == s) for s in ("radi", "kasni", "greška", "čeka prvo pokretanje")
        },
        "worker_started": state.get(STARTED_KEY),
        "signals_per_day": [{"day": k, **v} for k, v in per_day.items()],
        "users": db.scalar(select(func.count()).select_from(User).where(User.active.is_(True))) or 0,
        "active_strategies": db.scalar(
            select(func.count()).select_from(UserStrategy).where(UserStrategy.status == "active")
        )
        or 0,
        "backups": backups()[:10],
        "note": "Upozorenja idu adminu kao push (kategorija SUSTAV), najviše jednom u 6 h po poslu.",
    }


if __name__ == "__main__":  # python -m app.services.ops restore <file>
    if len(sys.argv) == 3 and sys.argv[1] == "restore":
        from app.core.db import session_factory

        with session_factory()() as s:
            print(restore(s, Path(sys.argv[2])))
    else:
        print("upotreba: python -m app.services.ops restore backend/lab/output/backups/<datoteka>.json.gz")
