"""Round 38: strategy hunt service: daily round of ideas, registry, paper tracking of winners, push. No orders.

Ideas come from a seeded random generator (free, default) or from Claude (only with ANTHROPIC_API_KEY and HUNT_LLM=1).
Claude sees the grammar and TRAINING results only. Ideas are data in a fixed grammar (lab.hunt.validate), never code.
"""

from __future__ import annotations

import json
import os
import random
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pandas as pd
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models import User
from app.services.forward import out_dir
from app.services.notifier import notify

CATEGORY = "HUNT"
URL = "/moj-lab"
PER_ROUND = 6
TIMEFRAMES = ("H4", "D")
FX = ["EURUSD", "GBPUSD", "XAUUSD"]
FAMILY_NAME = {"base": "Lov", "ict": "Lov ICT"}
DISCLAIMER = "Informativno, nije financijski savjet."


def _dir():  # noqa: ANN202
    return out_dir() / "strategy_hunt"


def _file(family: str = "base"):  # noqa: ANN202
    return _dir() / ("registry.json" if family == "base" else f"registry_{family}.json")


SEED = Path(__file__).resolve().parents[2] / "lab" / "output" / "strategy_hunt"


def load_registry(family: str = "base") -> dict[str, Any]:
    """The worker's registry; on a fresh server the committed seed (ideas already tested here) is the start."""
    f = _file(family)
    if f.exists():
        return json.loads(f.read_text())
    seed = SEED / f.name
    if family != "base" and seed.exists():
        return json.loads(seed.read_text())
    return {"rounds": [], "ideas": [], "paper": {}}


def save_registry(reg: dict[str, Any], family: str = "base") -> None:
    f = _file(family)
    f.parent.mkdir(parents=True, exist_ok=True)
    tmp = f.with_suffix(".tmp")
    tmp.write_text(json.dumps(reg, indent=1, default=str))
    tmp.replace(f)


def data(refresh: bool = True, family: str = "base") -> dict[str, dict[str, pd.DataFrame]]:
    from lab import hunt as H

    cache = _dir() / "cache"
    if family == "base":
        return {tf: {s: H.load(s, tf, cache, refresh) for s in H.SYMBOLS} for tf in TIMEFRAMES}
    out = {s: H.load(s, "H1", cache, refresh) for s in H.SYMBOLS}
    for s in FX:
        df = fx_h1(s, cache)
        if df is not None:
            out[s] = df
    return {"H1": out}


def fx_h1(sym: str, cache: Any) -> pd.DataFrame | None:
    """HistData M1 → H1 (2022–2025), cached; None when the files are not on this machine ("nema podataka")."""
    f = cache / f"{sym}_H1.pkl"
    if f.exists():
        return pd.read_pickle(f)
    try:
        from engine.data import available_years, load_m1, resample

        years = available_years(sym)
        if not years:
            return None
        df = resample(load_m1(sym, years), "H1")[["open", "high", "low", "close"]].dropna()
    except (FileNotFoundError, KeyError, ValueError):
        return None
    df.index = pd.DatetimeIndex(df.index).tz_localize("UTC") if df.index.tz is None else df.index
    cache.mkdir(parents=True, exist_ok=True)
    df.to_pickle(f)
    return df


# ------------------------------------------------------------------ proposers
def llm_enabled() -> bool:
    s = get_settings()
    return bool(s.anthropic_api_key) and os.environ.get("HUNT_LLM", "0") == "1"


IDEA_SCHEMA: dict[str, Any] = {
    "type": "object",
    "properties": {
        "ideas": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "name": {"type": "string"},
                    "why": {"type": "string"},
                    "timeframe": {"type": "string", "enum": ["H4", "D"]},
                    "direction": {"type": "string", "enum": ["long", "short", "both"]},
                    "entry": {
                        "type": "array",
                        "items": {
                            "type": "object",
                            "properties": {
                                "kind": {
                                    "type": "string",
                                    "enum": [
                                        "breakout",
                                        "ema_trend",
                                        "rsi_below",
                                        "rsi_above",
                                        "momentum",
                                        "squeeze",
                                        "pullback",
                                        "taker_delta",
                                    ],
                                },
                                "n": {"type": "number"},
                                "fast": {"type": "number"},
                                "slow": {"type": "number"},
                                "level": {"type": "number"},
                                "pct": {"type": "number"},
                                "pctile": {"type": "number"},
                                "z": {"type": "number"},
                            },
                            "required": ["kind"],
                            "additionalProperties": False,
                        },
                    },
                    "stop_atr": {"type": "number"},
                    "target_r": {"type": "number"},
                    "max_bars": {"type": "integer"},
                },
                "required": ["name", "why", "timeframe", "direction", "entry", "stop_atr", "target_r", "max_bars"],
                "additionalProperties": False,
            },
        }
    },
    "required": ["ideas"],
    "additionalProperties": False,
}


def _llm_prompt(feedback: list[dict[str, Any]], k: int) -> str:
    from lab import hunt as H

    grammar = {kind: {p: list(r) for p, r in ps.items()} for kind, ps in H.CONDITIONS.items()}
    return (
        f"Predloži {k} novih, međusobno različitih ideja za strategiju na kripto (BTC, ETH, SOL; H4 ili D svijeće).\n"
        "Ideja smije koristiti samo ovu gramatiku (1-3 uvjeta ulaza, svi moraju vrijediti; short strana je zrcalna):\n"
        f"{json.dumps(grammar)}\n"
        "Pravila izlaza: stop = stop_atr × ATR14 (1-4), target_r 0 (bez cilja) ili 1-5 R, max_bars 3-60.\n"
        "Trošak je 0,18 % po trgovini, pa ideje s puno kratkih trgovina rijetko prežive.\n"
        "Rezultati dosadašnjih ideja na TRENING razdoblju 2021-2023 (prosjek neto R po trgovini):\n"
        f"{json.dumps(feedback, ensure_ascii=False)}\n"
        "Ne ponavljaj ideje koje su pale. U 'why' jednom rečenicom (hrvatski) napiši ekonomski razlog ideje."
    )


def propose_llm(feedback: list[dict[str, Any]], k: int, client: Any = None) -> list[dict[str, Any]]:
    """Ideas from Claude (structured output). Returns [] on any API problem; the caller then uses the random one."""
    import anthropic

    s = get_settings()
    client = client or anthropic.Anthropic(api_key=s.anthropic_api_key)
    try:
        resp = client.beta.messages.create(
            model=s.anthropic_model,
            max_tokens=8000,
            thinking={"type": "adaptive"},
            output_config={"format": {"type": "json_schema", "schema": IDEA_SCHEMA}},
            betas=["server-side-fallback-2026-07-01"],
            fallbacks="default",
            messages=[{"role": "user", "content": _llm_prompt(feedback, k)}],
        )
    except anthropic.RateLimitError:
        return []
    except anthropic.APIStatusError as exc:
        print(f"[hunt] API error {exc.status_code}")
        return []
    except anthropic.APIConnectionError:
        return []
    if resp.stop_reason in ("refusal", "max_tokens"):
        return []
    text = "".join(b.text for b in resp.content if getattr(b, "type", "") == "text")
    try:
        return list(json.loads(text).get("ideas", []))[:k]
    except (json.JSONDecodeError, AttributeError):
        return []


def propose(
    reg: dict[str, Any], k: int, seed: int, client: Any = None, family: str = "base"
) -> tuple[list[dict[str, Any]], str]:
    from lab import hunt as H

    ideas: list[dict[str, Any]] = []
    source = "nasumični generator"
    if family == "base" and (llm_enabled() or client is not None):
        raw = propose_llm(H.train_feedback(reg["ideas"]), k, client)
        for r in raw:
            try:
                v = H.validate(r)
                v["why"] = str(r.get("why", ""))[:200]
                ideas.append(v)
            except (ValueError, TypeError):
                continue
        if ideas:
            source = "Claude"
    rng = random.Random(seed)
    while len(ideas) < k:
        ideas.append(H.random_idea(rng, family))
    return ideas[:k], source


# ------------------------------------------------------------------ round
def run_round(
    db: Session | None = None,
    k: int = PER_ROUND,
    dataset: dict[str, dict[str, pd.DataFrame]] | None = None,
    client: Any = None,
    now: datetime | None = None,
    family: str = "base",
    save: bool = True,
    reg: dict[str, Any] | None = None,
) -> dict[str, Any]:
    from lab import hunt as H

    now = now or datetime.now(UTC)
    reg = reg if reg is not None else load_registry(family)
    dataset = dataset or data(family=family)
    mins = H.FAMILIES[family]["min"]
    rnd = len(reg["rounds"]) + 1
    ideas, source = propose(reg, k, seed=rnd * 7919 + (0 if family == "base" else 104729), client=client, family=family)
    ids = []
    for idea in ideas:
        iid = len(reg["ideas"]) + 1
        res = H.evaluate(idea, dataset[idea["timeframe"]], budget=iid, mins=mins)
        reg["ideas"].append(
            {
                "id": iid,
                "round": rnd,
                "proposer": source,
                "idea": idea,
                "text": H.describe(idea),
                "result": res,
                "evaluated_at": now.isoformat(),
            }
        )
        if res["verdict"] == "prošao":
            reg["paper"][str(iid)] = {"since": int(now.timestamp()), "trades": [], "pending": None}
        ids.append(iid)
    reg["rounds"].append({"round": rnd, "at": now.isoformat(), "proposer": source, "ideas": ids})
    if save:
        track(reg, dataset, db, family)
        save_registry(reg, family)
    passed = [i for i in ids if reg["ideas"][i - 1]["result"]["verdict"] == "prošao"]
    return {"round": rnd, "ideas": len(ids), "passed": passed, "proposer": source, "budget": len(reg["ideas"])}


# ------------------------------------------------------------------ paper tracking of winners
def _px(v: float) -> str:
    return f"{v:,.2f}" if abs(v) >= 100 else f"{v:.4f}"


def track(
    reg: dict[str, Any], dataset: dict[str, dict[str, pd.DataFrame]], db: Session | None, family: str = "base"
) -> int:
    """Re-run each winner on fresh data; trades signalled after its pass date are its paper record."""
    from lab import hunt as H

    msgs: list[tuple[str, str, str]] = []
    for iid, p in reg["paper"].items():
        row = reg["ideas"][int(iid) - 1]
        idea = row["idea"]
        trades: list[dict[str, Any]] = []
        pending: list[dict[str, int | str]] = []
        for sym, df in dataset[idea["timeframe"]].items():
            for t in H.backtest(df, idea, sym):
                if t["signal_time"] >= p["since"]:
                    trades.append({**t, "symbol": sym})
            sig = H.signals(df, idea)
            stale = len(df) and (pd.Timestamp.now(tz="UTC") - df.index[-1]) > pd.Timedelta(days=2)
            if len(sig) and sig[-1] != 0 and not stale:
                pending.append({"symbol": sym, "dir": int(sig[-1]), "signal_time": int(df.index[-1].timestamp())})
        p["trades"], p["pending"] = trades, pending
        for q in pending:
            side = "LONG" if int(q["dir"]) > 0 else "SHORT"
            msgs.append(
                (
                    f"hunt:{family}:{iid}:{q['symbol']}:{q['signal_time']}",
                    f"NEPOTVRĐENO · {FAMILY_NAME[family]} #{iid}: {q['symbol']} {side}",
                    f"{row['text'][:120]}. Ulaz na otvaranju sljedeće svijeće, stop {idea['stop_atr']}×ATR. "
                    "Papirnato, bez naloga. " + DISCLAIMER,
                )
            )
        for t in trades:
            if t["exit_time"] < int(datetime.now(UTC).timestamp()) - 3 * 86400:
                continue
            msgs.append(
                (
                    f"hunt:close:{family}:{iid}:{t['symbol']}:{t['signal_time']}",
                    f"{FAMILY_NAME[family]} #{iid} {t['symbol']} zatvoren: {t['net_r']:+.2f} R",
                    f"{_px(t['entry'])} → {_px(t['exit'])} ({t['why']}), neto nakon troškova. Papirnato.",
                )
            )
    sent = 0
    if db is not None and msgs:
        for u in db.scalars(select(User)):
            for key, title, body in msgs:
                sent += notify(db, u, CATEGORY, title, body, url=URL, dedup_key=key) == "sent"
    return sent


def track_only(db: Session) -> dict[str, Any]:
    out = {}
    for fam in ("base", "ict"):
        reg = load_registry(fam)
        if not reg["paper"]:
            out[fam] = {"winners": 0}
            continue
        sent = track(reg, data(family=fam), db, fam)
        save_registry(reg, fam)
        out[fam] = {"winners": len(reg["paper"]), "sent": sent}
    return out


def job(db: Session) -> dict[str, Any]:
    """Daily worker job: one round of ideas per family (+ paper tracking of all winners)."""
    return {"base": run_round(db), "ict": run_round(db, family="ict")}


# ------------------------------------------------------------------ views
def view(family: str = "base") -> dict[str, Any]:
    from lab import hunt as H

    reg = load_registry(family)
    ideas = reg["ideas"]
    stages = {"trening": 0, "validacija": 0, "test": 0}
    for r in ideas:
        stages[r["result"]["stage"]] = stages.get(r["result"]["stage"], 0) + 1
    winners = []
    for iid, p in reg["paper"].items():
        row = ideas[int(iid) - 1]
        st = H.stats([t["net_r"] for t in p["trades"]])
        winners.append(
            {
                "id": int(iid),
                "text": row["text"],
                "test": row["result"].get("test"),
                "since": p["since"],
                "paper": st,
                "pending": p.get("pending") or [],
                "status": "NEPOTVRĐENO",
            }
        )
    recent = [
        {
            "id": r["id"],
            "round": r["round"],
            "proposer": r["proposer"],
            "text": r["text"],
            "why": r["idea"].get("why"),
            "timeframe": r["idea"]["timeframe"],
            "verdict": r["result"]["verdict"],
            "train": r["result"]["train"],
            "valid": r["result"].get("valid"),
            "test": r["result"].get("test"),
            "alpha": r["result"].get("alpha"),
        }
        for r in reversed(ideas[-60:])
    ]
    return {
        "status": "ok" if ideas else "čeka",
        "message": None if ideas else "Još nema rundi. Radnik pokreće jednu rundu dnevno (03:41 UTC).",
        "rounds": len(reg["rounds"]),
        "ideas_total": len(ideas),
        "alpha_next": 0.05 / (len(ideas) + 1),
        "reached": stages,
        "winners": winners,
        "recent": recent,
        "proposer": "Claude" if llm_enabled() and family == "base" else "nasumični generator",
        "family": family,
        "min_trades": dict(zip(("train", "valid", "test"), H.FAMILIES[family]["min"], strict=True)),
        "markets": H.SYMBOLS + (FX if family == "ict" else []),
        "llm_available": llm_enabled(),
        "periods": {"train": "2021–2023", "valid": "2024", "test": "2025-01-01 – 2026-11-30"},
        "disclaimer": DISCLAIMER,
    }


def export(iid: int, family: str = "base") -> str | None:
    from lab import hunt as H

    reg = load_registry(family)
    if not 1 <= iid <= len(reg["ideas"]):
        return None
    return H.freqtrade_strategy(reg["ideas"][iid - 1]["idea"], class_name=f"SmartTradeHunt{iid}")
