"""One catalogue of every strategy the app runs: bots, SimpleICT, the ICT models, other signal sources and the
user's own strategies. Per user: which ones sit in the Trading Bot and whether each trades on paper or only
signals; realised results from the signal feed; daily / weekly / monthly / yearly reports; taken / skipped signals.

Read-only toward the market: nothing here places orders. "Paper" means the app follows the trade to SL / TP and
records the result; real execution stays locked until forward testing passes.
"""

from __future__ import annotations

import json
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.models import ExecutedTrade, SignalDecision, SignalTake, TradeSignal, User, UserStrategy

LAB = Path(__file__).resolve().parents[2] / "lab" / "output"
SIMPLE_ICT = "SimpleICT strategy"
PERIODS = {"dan": 1, "tjedan": 7, "mjesec": 30, "godina": 365}
MODES = ("paper", "signal")
PHASE_STATE = {
    "order_ready": "signal",
    "zone_touched": "signal",
    "trigger": "signal",
    "filled": "otvoren",
    "tp": "zatvoren",
    "sl": "zatvoren",
    "time": "zatvoren",
    "closed": "zatvoren",
    "expired": "isteklo",
    "cancelled": "isteklo",
}
SKIP_SOURCES = {"COUNCIL"}  # switched off for good


# ---------- backtest numbers that already exist in lab outputs ----------


def _simple_ict_bt() -> dict[str, Any] | None:
    from app.services.trading import shipped

    cells = (shipped().get("stats") or {}).get("cells") or {}
    test = [c for k, c in cells.items() if k.endswith("/test") and c.get("n")]
    if not test:
        return None
    n = sum(c["n"] for c in test)
    win = sum(c["win"] * c["n"] for c in test) / n
    mean = sum(c["mean_r"] * c["n"] for c in test) / n
    return {
        "period": "test dio (izvan uzorka)",
        "win_pct": round(win * 100, 1),
        "rr": None,
        "expectancy": round(mean, 3),
        "unit": "R",
        "trades": n,
        "total": round(sum(c.get("sum_r", 0.0) for c in test), 1),
        "max_dd": -round(max(c.get("max_dd_r", 0.0) for c in test), 1),
        "max_dd_unit": "R",
        "note": shipped().get("note") or "",
    }


def _ict_bt(model: str) -> dict[str, Any] | None:
    f = LAB / "ict66" / "table.json"
    if not f.exists():
        return None
    rows = [r for r in json.loads(f.read_text()) if r.get("cfg", "").startswith(f"{model}|") and "|none|2r" in r["cfg"]]
    if not rows:
        return None
    r = max(rows, key=lambda x: x["train"]["n"])["train"]
    return {
        "period": "krug 66, trening dio (M5, RR 2)",
        "win_pct": round(r["win"] * 100, 1),
        "rr": 2.0,
        "expectancy": round(r["mean_r"], 3),
        "unit": "R",
        "trades": r["n"],
        "total": round(r["total_r"], 1),
        "max_dd": None,
        "max_dd_unit": "R",
        "note": "Nijedna ICT konfiguracija nije prošla predregistrirani test (krug 66). NIJE PROŠLO TEST.",
    }


def _bot_bt(b: dict) -> dict[str, Any] | None:
    bt = b.get("backtest")
    if not bt:
        return None
    return {
        "period": bt.get("period"),
        "win_pct": bt.get("win_pct"),
        "rr": bt.get("rr"),
        "expectancy": bt.get("expectancy"),
        "unit": bt.get("unit", "R"),
        "trades": bt.get("trades"),
        "total": bt.get("annual_pct"),
        "total_label": "godišnje %" if bt.get("annual_pct") is not None else None,
        "max_dd": bt.get("max_dd_pct"),
        "max_dd_unit": "%",
        "note": bt.get("note") or "",
    }


def _user_bt(st: UserStrategy) -> dict[str, Any] | None:
    oos = (st.backtest or {}).get("out_of_sample")
    if not oos:
        return None
    return {
        "period": "30 % izvan uzorka",
        "win_pct": round(oos["win"] * 100, 1) if oos.get("win") is not None else None,
        "rr": None,
        "expectancy": oos.get("mean_r"),
        "unit": "R",
        "trades": oos.get("n"),
        "total": oos.get("sum_r"),
        "max_dd": -oos["max_dd_r"] if oos.get("max_dd_r") is not None else None,
        "max_dd_unit": "R",
        "note": "prošao 70/30" if (st.backtest or {}).get("oos_pass") else "nije prošao 70/30",
    }


# ---------- catalogue ----------


def _how(tf: str, markets: list[str], extra: str = "") -> str:
    mk = ", ".join(markets) if markets else "svoja tržišta"
    return (
        f"Bot redovito učita svježe {tf} svijeće za {mk} (samo stvarni podaci, DEMO se ne broji). Kad se ispune "
        f"pravila, zapiše signal s ulazom, stop lossom i ciljem i pošalje push ako si ga uključio. Zatim prati "
        f"cijenu do SL-a, TP-a ili vremenskog izlaza i zapiše rezultat. {extra}Nalog na brokeru ne otvara."
    ).replace("  ", " ")


def catalogue(db: Session, user: User) -> list[dict[str, Any]]:
    from app.services.bots import catalogue as bot_catalogue
    from app.services.ict_live import EXIT_MIN, EXPIRY, MODELS, RR, SYMBOLS
    from app.services.lab_stats import fill as lab_fill
    from app.services.notifier import SIGNAL_SOURCES

    out: list[dict[str, Any]] = []
    covered: set[str] = set()
    for b in bot_catalogue():
        covered.add(b["category"])
        out.append(
            {
                "key": b["key"],
                "kind": "bot",
                "name": b["name"],
                "group": "Botovi",
                "push_key": b["category"],
                "status": b["evidence"],
                "tone": b["tone"],
                "tf": b["tf"],
                "markets": b["markets"],
                "rule": b["rule"],
                "how": _how(b["tf"], b["markets"]),
                "backtest": lab_fill(_bot_bt(b), b["key"]),
                "default_mode": "paper",
                "default_in_bot": True,
            }
        )
    src = SIGNAL_SOURCES["TRADING"]
    out.append(
        {
            "key": "TRADING",
            "kind": "simpleict",
            "name": SIMPLE_ICT,
            "group": "SimpleICT",
            "push_key": "TRADING",
            "status": src["status"],
            "tone": "amber",
            "tf": "5m",
            "markets": ["EURUSD", "GBPUSD", "XAUUSD"],
            "rule": src["desc"],
            "how": _how("M5 (bias s W/D/H4/H1)", ["FX", "zlato"], "Faze: zona dodirnuta → sweep → nalog spreman. "),
            "backtest": _simple_ict_bt(),
            "default_mode": "signal",
            "default_in_bot": False,
        }
    )
    for model, (cat, name, why) in MODELS.items():
        out.append(
            {
                "key": cat,
                "kind": "ict",
                "name": name,
                "group": "ICT modeli",
                "push_key": cat,
                "status": SIGNAL_SOURCES[cat]["status"],
                "tone": "red",
                "tf": "5m",
                "markets": list(SYMBOLS),
                "rule": f"{why}. Cilj {RR}R, nalog vrijedi {EXPIRY} svijeća, izlaz najkasnije {EXIT_MIN // 60} h "
                "nakon ponoći NY.",
                "how": _how("M5", list(SYMBOLS)),
                "backtest": _ict_bt(model),
                "default_mode": "signal",
                "default_in_bot": False,
            }
        )
        covered.add(cat)
    for k, v in SIGNAL_SOURCES.items():
        if k in covered or k == "TRADING" or k in SKIP_SOURCES:
            continue
        out.append(
            {
                "key": k,
                "kind": "source",
                "name": v["name"],
                "group": "Ostale strategije",
                "push_key": k,
                "status": v["status"],
                "tone": "green" if v["status"].startswith("prošao") else "amber",
                "tf": "",
                "markets": [],
                "rule": v.get("desc", ""),
                "how": "Strategija radi u pozadini i šalje push kad se pojavi signal. Detalji su u njenom opisu.",
                "backtest": lab_fill(None, k),
                "default_mode": "signal",
                "default_in_bot": False,
            }
        )
    for st in db.scalars(select(UserStrategy).where(UserStrategy.user_id == user.id).order_by(UserStrategy.id)):
        out.append(
            {
                "key": f"USER:{st.id}",
                "kind": "user",
                "name": st.name,
                "group": "Moje strategije",
                "push_key": None,
                "user_strategy_id": st.id,
                "active": st.status == "active",
                "status": "moja strategija · live test",
                "tone": "amber",
                "tf": st.tf,
                "markets": list(st.symbols or []),
                "rule": st.rules_text or "",
                "how": _how(st.tf, list(st.symbols or []), "Signale šalje samo tebi i samo dok je aktivna. "),
                "backtest": _user_bt(st),
                "default_mode": "signal",
                "default_in_bot": False,
            }
        )
    return out


def prefs(user: User) -> dict[str, Any]:
    p = user.bot_prefs or {}
    return {
        "modes": dict(p.get("modes") or {}),
        "bot": p.get("bot"),
        "smt": dict(p.get("smt") or {}),
        "current": p.get("current"),  # the strategy shown as "Trenutna strategija" on Pregled
    }


def smt_on(user: User, key: str) -> bool:
    return bool(prefs(user)["smt"].get(key, False))


def in_bot(user: User, item: dict) -> bool:
    lst = prefs(user)["bot"]
    return item["default_in_bot"] if lst is None else item["key"] in lst


def mode(user: User, item: dict) -> str:
    return prefs(user)["modes"].get(item["key"], item["default_mode"])


def set_prefs(
    db: Session,
    user: User,
    cat: list[dict],
    key: str,
    mode_: str | None,
    bot: bool | None,
    smt: bool | None = None,
    current: bool | None = None,
) -> None:
    item = next((x for x in cat if x["key"] == key), None)
    if item is None:
        raise KeyError(key)
    p = prefs(user)
    if mode_ is not None:
        if mode_ not in MODES:
            raise ValueError(mode_)
        p["modes"][key] = mode_
    if smt is not None:
        p["smt"][key] = smt
    if current is not None:
        p["current"] = key if current else (None if p["current"] == key else p["current"])
    if bot is not None:
        lst = [x["key"] for x in cat if in_bot(user, x)] if p["bot"] is None else list(p["bot"])
        if bot and key not in lst:
            lst.append(key)
        if not bot and key in lst:
            lst.remove(key)
        p["bot"] = lst
    user.bot_prefs = p
    db.commit()


# ---------- realised signals (feed) ----------


def _signal_row(s: TradeSignal, names: dict[str, str]) -> dict[str, Any]:
    from app.services.notifier import SIGNAL_SOURCES

    meta = s.meta or {}
    if s.strategy_id is not None:
        key = f"USER:{s.strategy_id}"
        status = "moja strategija"
    elif s.strategy.startswith("ICT_"):
        key, status = s.strategy, SIGNAL_SOURCES.get(s.strategy, {}).get("status", "NIJE PROŠLO TEST")
    else:
        key, status = "TRADING", SIGNAL_SOURCES["TRADING"]["status"]
    reason = meta.get("reason")
    if not reason and meta.get("phases"):
        reason = " → ".join(str(k) for k in meta["phases"])
    t = meta.get("bar_t") or int(s.created_at.replace(tzinfo=s.created_at.tzinfo or UTC).timestamp())
    return {
        "id": f"sig:{s.id}",
        "strategy": key,
        "source": key,
        "push_key": key if not key.startswith("USER:") else None,
        "source_name": names.get(key) or meta.get("name") or s.strategy,
        "status": status,
        "symbol": s.symbol,
        "side": s.direction,
        "state": PHASE_STATE.get(s.phase, s.phase),
        "phase": s.phase,
        "time": int(t),
        "exit_time": None,
        "entry": s.entry,
        "sl": s.stop,
        "tp": s.target,
        "exit": None,
        "rr": s.rr,
        "result": s.result_r,
        "unit": "R",
        "reason": reason or "",
        "tf": meta.get("tf") or "5m",
        "is_demo": s.is_demo,
        "signal_id": s.id,
    }


def _signal_filter(strategy: str | None) -> list:
    """SQL conditions that keep only one strategy's TradeSignals (the same keys _signal_row gives)."""
    if not strategy:
        return []
    if strategy.startswith("USER:"):
        try:
            return [TradeSignal.strategy_id == int(strategy[5:])]
        except ValueError:
            return [TradeSignal.id.is_(None)]
    if strategy.startswith("ICT_"):
        return [TradeSignal.strategy_id.is_(None), TradeSignal.strategy == strategy]
    if strategy == "TRADING":
        return [
            TradeSignal.strategy_id.is_(None),
            func.substr(TradeSignal.strategy, 1, 4) != "ICT_",
        ]  # LIKE ignores case in SQLite
    return [TradeSignal.id.is_(None)]  # a paper bot: its trades come from bots.overview()


def first_signal(db: Session, user: User, strategy: str | None = None) -> datetime | None:
    """When the worker stored the oldest signal (of one strategy): live history cannot go back further."""
    return db.scalar(
        select(func.min(TradeSignal.created_at))
        .where(or_(TradeSignal.user_id.is_(None), TradeSignal.user_id == user.id))
        .where(*_signal_filter(strategy))
    )


def collect(
    db: Session, user: User, since: datetime, cat: list[dict] | None = None, strategy: str | None = None
) -> list[dict[str, Any]]:
    """Every strategy's signals since `since`: stored TradeSignals (shared + own) and the paper bots' trades.

    `strategy` (a catalogue key) keeps only that strategy, filtered in SQL so a long period stays fast."""
    from app.services.bots import overview
    from app.services.notifier import SIGNAL_SOURCES, source_enabled

    cat = cat if cat is not None else catalogue(db, user)
    names = {x["key"]: x["name"] for x in cat}
    rows = db.scalars(
        select(TradeSignal)
        .where(TradeSignal.created_at >= since)
        .where(or_(TradeSignal.user_id.is_(None), TradeSignal.user_id == user.id))
        .where(*_signal_filter(strategy))
        .order_by(TradeSignal.created_at.desc())
        .limit(20000 if strategy else 5000)
    ).all()
    items = [_signal_row(s, names) for s in rows]
    cut = int(since.timestamp())
    for b in overview()["bots"]:
        if strategy and b["key"] != strategy:
            continue
        meta = SIGNAL_SOURCES.get(b["category"], {})
        for i, t in enumerate(b.get("trades", [])):
            last = t.get("exit_time") or t.get("time") or 0
            if last < cut:
                continue
            items.append(
                {
                    "id": f"bot:{b['key']}:{t['symbol']}:{t.get('time')}:{i}",
                    "strategy": b["key"],
                    "source": b["category"],
                    "push_key": b["category"],
                    "source_name": b["name"],
                    "status": meta.get("status", b.get("evidence", "")),
                    "symbol": t["symbol"],
                    "side": t["side"],
                    "state": t["state"],
                    "phase": t["state"],
                    "time": t.get("time"),
                    "exit_time": t.get("exit_time"),
                    "entry": t.get("entry"),
                    "sl": t.get("sl"),
                    "tp": t.get("tp"),
                    "exit": t.get("exit"),
                    "rr": None,
                    "result": t.get("result"),
                    "unit": t.get("unit", "R"),
                    "reason": t.get("note", ""),
                    "tf": b["tf"],
                    "is_demo": False,
                    "bot": b["key"],
                }
            )
    items.sort(key=lambda x: x.get("time") or 0, reverse=True)
    enabled = {k: source_enabled(user, k) for k in SIGNAL_SOURCES}
    own_active = {f"USER:{x['user_strategy_id']}": x["active"] for x in cat if x["kind"] == "user"}
    takes = {
        r.item_key: r
        for r in db.scalars(select(SignalTake).where(SignalTake.user_id == user.id).order_by(SignalTake.id)).all()
    }
    for x in items:
        pk = x["push_key"]
        x["enabled"] = own_active.get(x["strategy"], True) if pk is None else enabled.get(pk, True)
        x["smt"] = smt_on(user, x["strategy"])
        tk = takes.get(x["id"])
        x["taken"] = None if tk is None else tk.taken
    return items


def _stats(closed: list[dict]) -> dict[str, Any]:
    rs = [x["result"] for x in closed if x.get("result") is not None]
    if not rs:
        return {"n": 0, "win_pct": None, "rr": None, "total": None, "worst": None, "best": None}
    wins = [r for r in rs if r > 0]
    losses = [r for r in rs if r <= 0]
    aw = sum(wins) / len(wins) if wins else None
    al = sum(losses) / len(losses) if losses else None
    return {
        "n": len(rs),
        "win_pct": round(len(wins) / len(rs) * 100, 1),
        "rr": round(aw / abs(al), 2) if aw is not None and al not in (None, 0) else None,
        "total": round(sum(rs), 2),
        "worst": round(min(rs), 2),
        "best": round(max(rs), 2),
    }


OPEN = ("signal", "otvoren")


def _end(x: dict) -> int:
    return int(x.get("exit_time") or x.get("time") or 0)


def _closed(xs: list[dict]) -> list[dict]:
    return [x for x in xs if x["state"] == "zatvoren" and x.get("result") is not None]


def hub(db: Session, user: User) -> dict[str, Any]:
    cat = catalogue(db, user)
    items = collect(db, user, datetime.now(UTC) - timedelta(days=365), cat)
    from app.services.notifier import source_enabled

    by: dict[str, list[dict]] = {}
    for x in items:
        by.setdefault(x["strategy"], []).append(x)
    out = []
    for c in cat:
        xs = by.get(c["key"], [])
        unit = xs[0]["unit"] if xs else (c["backtest"] or {}).get("unit", "R")
        push = c["active"] if c["kind"] == "user" else source_enabled(user, c["push_key"])
        shares = [x["name"] for x in cat if x["push_key"] and x["push_key"] == c["push_key"] and x["key"] != c["key"]]
        out.append(
            {
                **{k: v for k, v in c.items() if not k.startswith("default_")},
                "mode": mode(user, c),
                "in_bot": in_bot(user, c),
                "smt": smt_on(user, c["key"]),
                "push": push,
                "push_shared_with": shares,
                "live": {**_stats(_closed(xs)), "unit": unit, "open": sum(x["state"] in OPEN for x in xs)},
                "last": xs[:10],
            }
        )
    cur = prefs(user)["current"]
    return {
        "items": out,
        "current": cur if any(x["key"] == cur for x in out) else None,
        "disclaimer": "Informativno, nije financijski savjet. Papirno = aplikacija prati trejd do SL/TP i bilježi "
        "rezultat; naloge ne otvara.",
    }


def report(db: Session, user: User, period: str) -> dict[str, Any]:
    days = PERIODS.get(period)
    if days is None:
        raise ValueError(period)
    now = datetime.now(UTC)
    since = now - timedelta(days=days)
    cat = catalogue(db, user)
    names = {c["key"]: c["name"] for c in cat}
    items = collect(db, user, since, cat)
    cut = int(since.timestamp())
    rows: dict[str, dict] = {}
    for x in items:
        r = rows.setdefault(
            x["strategy"],
            {
                "key": x["strategy"],
                "name": names.get(x["strategy"], x["source_name"]),
                "unit": x["unit"],
                "signals": 0,
                "open": 0,
                "_closed": [],
                "enabled": x["enabled"],
            },
        )
        if (x.get("time") or 0) >= cut:
            r["signals"] += 1
        if x["state"] in ("signal", "otvoren"):
            r["open"] += 1
        if _closed([x]) and _end(x) >= cut:
            r["_closed"].append(x)
    out = []
    for r in rows.values():
        st = _stats(r.pop("_closed"))
        state = "bez zatvorenih trejdova" if not st["n"] else ("u plusu" if (st["total"] or 0) > 0 else "u minusu")
        out.append({**r, **st, "state": state})
    out.sort(key=lambda r: (-(r["n"] or 0), r["name"]))
    total_r = _stats([x for x in _closed(items) if x["unit"] == "R" and _end(x) >= cut])
    return {
        "period": period,
        "since": since.isoformat(),
        "until": now.isoformat(),
        "rows": out,
        "total_r": total_r,
        "signals": sum(r["signals"] for r in out),
        "open": sum(r["open"] for r in out),
        "note": "Zbrajaju se samo zatvoreni trejdovi u razdoblju. R i % se ne miješaju: ukupno je samo za strategije "
        "u R. DEMO podaci se ne broje.",
        "disclaimer": "Informativno, nije financijski savjet.",
    }


# ---------- took it / skipped it ----------


def take(db: Session, user: User, body: dict[str, Any]) -> dict[str, Any]:
    key = str(body["item_id"])[:200]
    taken = bool(body["taken"])
    row = db.scalars(select(SignalTake).where(SignalTake.user_id == user.id, SignalTake.item_key == key)).first()
    if row is None:
        row = SignalTake(user_id=user.id, item_key=key, source=str(body.get("source") or "")[:64], taken=taken)
        db.add(row)
    row.taken = taken
    trade = None
    if taken and row.trade_id is None:
        side = body["side"]
        entry, stop = float(body["entry"]), float(body["sl"])
        d = 1 if side == "long" else -1
        if (entry - stop) * d <= 0:
            raise ValueError("Stop mora biti na strani gubitka (ispod ulaza za kupnju, iznad za prodaju)")
        trade = ExecutedTrade(
            user_id=user.id,
            symbol=str(body["symbol"]).upper(),
            direction=side,
            opened_at=datetime.now(UTC),
            entry=entry,
            stop=stop,
            target=float(body["tp"]) if body.get("tp") is not None else None,
            risk_pct=float(body.get("risk_pct") or 1.0),
            note=f"Signal: {str(body.get('source_name') or body.get('source') or '')[:120]} ({key})"[:500],
        )
        db.add(trade)
        db.flush()
        row.trade_id = trade.id
    if key.startswith("sig:"):
        sid = int(key.split(":", 1)[1])
        if db.get(TradeSignal, sid) is not None:
            dec = db.scalars(
                select(SignalDecision).where(SignalDecision.user_id == user.id, SignalDecision.signal_id == sid)
            ).first()
            if dec is None:
                dec = SignalDecision(user_id=user.id, signal_id=sid, created_at=datetime.now(UTC), tags=[])
                db.add(dec)
            dec.decision = "usao" if taken else "preskocio"
            dec.updated_at = datetime.now(UTC)
    db.commit()
    return {"ok": True, "taken": taken, "trade_id": row.trade_id}
