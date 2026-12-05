"""Claude summaries: structured input only, cached, with a daily token budget and a deterministic fallback."""

from __future__ import annotations

import hashlib
import json
from datetime import UTC, datetime, timedelta

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models import AiCache

SYSTEM_PROMPT = """Ti si asistent u aplikaciji SmartTrade. Pišeš kratka objašnjenja na hrvatskom za jednog
korisnika, studenta koji uči o tržištima.

Dobit ćeš JSON sa strukturiranim podacima (brojke, signali, naslovi vijesti). Pravila:
- Koristi isključivo podatke iz JSON-a. Ne uvodi nove brojke, cijene, datume ni događaje.
- Ako nekog podatka nema ili je null, napiši "nema podataka" za taj dio umjesto procjene.
- Odvoji dva dijela, svaki u svom retku:
  "Činjenice:" — što piše u podacima (prepričano, s brojkama iz JSON-a),
  "Procjena:" — tvoje tumačenje tih činjenica, uz jasnu nesigurnost.
- Ne obećavaj zaradu i ne daj naloge za trgovanje; ovo je informativno, ne financijski savjet.
- Najviše 90 riječi ukupno, bez naslova i bez markdowna."""


def _key(model: str, kind: str, payload: dict) -> str:
    blob = json.dumps({"m": model, "k": kind, "p": payload}, sort_keys=True, ensure_ascii=False)
    return hashlib.sha256(blob.encode()).hexdigest()


def tokens_used_today(db: Session) -> int:
    since = datetime.now(UTC) - timedelta(days=1)
    q = select(func.coalesce(func.sum(AiCache.input_tokens + AiCache.output_tokens), 0)).where(
        AiCache.created_at >= since
    )
    return int(db.scalar(q) or 0)


def _fallback(payload: dict) -> str:
    facts = payload.get("facts", {})
    parts = [f"{k}: {'nema podataka' if v is None else v}" for k, v in list(facts.items())[:6]]
    return (
        "Činjenice: "
        + "; ".join(parts)
        + ".\nProcjena: automatski sažetak bez AI-a (nema ključa ili je budžet potrošen)."
    )


def summarize(db: Session, kind: str, payload: dict, client=None) -> dict:
    """Return {"text", "source": "claude"|"fallback"|"cache", "model"}."""
    s = get_settings()
    model = s.anthropic_model
    key = _key(model, kind, payload)
    hit = db.get(AiCache, key)
    if hit is not None:
        return {"text": hit.text, "source": "cache", "model": hit.model}
    if not s.anthropic_api_key and client is None:
        return {"text": _fallback(payload), "source": "fallback", "model": None}
    if tokens_used_today(db) >= s.ai_daily_token_budget:
        return {"text": _fallback(payload), "source": "fallback", "model": None}
    import anthropic

    client = client or anthropic.Anthropic(api_key=s.anthropic_api_key)
    try:
        resp = client.beta.messages.create(
            model=model,
            max_tokens=s.ai_max_tokens,
            system=[{"type": "text", "text": SYSTEM_PROMPT, "cache_control": {"type": "ephemeral"}}],
            output_config={"effort": "low"},
            betas=["server-side-fallback-2026-07-01"],
            fallbacks="default",
            messages=[{"role": "user", "content": json.dumps(payload, ensure_ascii=False, sort_keys=True)}],
        )
    except anthropic.RateLimitError:
        return {"text": _fallback(payload), "source": "fallback", "model": None}
    except anthropic.APIStatusError as exc:
        print(f"[ai] API error {exc.status_code}")
        return {"text": _fallback(payload), "source": "fallback", "model": None}
    except anthropic.APIConnectionError:
        return {"text": _fallback(payload), "source": "fallback", "model": None}
    if resp.stop_reason == "refusal":
        return {"text": _fallback(payload), "source": "fallback", "model": None}
    text = "".join(b.text for b in resp.content if getattr(b, "type", "") == "text").strip()
    if not text:
        return {"text": _fallback(payload), "source": "fallback", "model": None}
    db.add(
        AiCache(
            key=key,
            model=resp.model,
            text=text,
            input_tokens=resp.usage.input_tokens,
            output_tokens=resp.usage.output_tokens,
        )
    )
    db.commit()
    return {"text": text, "source": "claude", "model": resp.model}
