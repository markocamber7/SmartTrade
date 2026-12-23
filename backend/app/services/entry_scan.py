"""Entry on the lower timeframes (H1 → M30 → M15 → M5 → M1): has a CISD, iFVG, CHoCH or BOS formed?

Deterministic description on closed candles only, newest first. Definitions:
- CISD (Marko): a candle sweeps the low/high of the last 10 candles while its body stays inside the previous candle,
  then within 20 candles a close goes beyond the opposite side of that previous candle (desk.sweeps_and_cisd).
- iFVG: an unfilled three-candle gap that price later CLOSES through; the gap flips side (bearish FVG closed above
  → bullish iFVG, and the reverse).
- CHoCH / BOS: swing highs/lows (2 candles each side). A close beyond the last swing in the opposite direction of the
  previous break = CHoCH (change of character); in the same direction = BOS (continuation).
Not a tested entry filter (NEPOTVRĐENO).
"""

from __future__ import annotations

from datetime import UTC, datetime

from sqlalchemy.orm import Session

from app.services.desk import aggregate, sweeps_and_cisd
from app.services.market import get_series
from app.services.providers.base import CandleDTO

TFS: tuple[tuple[str, str, int], ...] = (
    ("H1", "1h", 3600),
    ("M30", "15m", 1800),
    ("M15", "15m", 900),
    ("M5", "5m", 300),
    ("M1", "1m", 60),
)
FRESH = 20  # a pattern counts as "formed" when it happened in the last FRESH closed candles of that timeframe
SWING = 2
NAMES = {"CISD": "CISD", "iFVG": "iFVG", "CHoCH": "CHoCH", "BOS": "BOS"}


def _t(c: CandleDTO) -> int:
    ts = c.ts if c.ts.tzinfo else c.ts.replace(tzinfo=UTC)
    return int(ts.timestamp())


def closed(candles: list[CandleDTO], tf_s: int, now: float) -> list[CandleDTO]:
    return [c for c in candles if _t(c) + tf_s <= now + 1]


def ifvgs(c: list[CandleDTO]) -> list[dict]:
    """Inversions: (time of the close through the gap, new direction, gap edges)."""
    out = []
    n = len(c)
    for k in range(2, n):
        a, z = c[k - 2], c[k]
        if z.low > a.high:
            d, bottom, top = 1, a.high, z.low
        elif z.high < a.low:
            d, bottom, top = -1, z.high, a.low
        else:
            continue
        for j in range(k + 1, n):
            if (c[j].close < bottom) if d > 0 else (c[j].close > top):
                out.append(
                    {"kind": "iFVG", "dir": -d, "i": j, "price": bottom if d > 0 else top, "zone": (bottom, top)}
                )
                break
    return out


def structure(c: list[CandleDTO]) -> list[dict]:
    """CHoCH / BOS events from swing breaks (a swing is known only SWING candles after it)."""
    out: list[dict] = []
    hi = lo = None  # last confirmed swing high / low not yet broken
    last_dir = 0
    for i in range(len(c)):
        k = i - SWING
        if k >= SWING:
            if all(c[k].high > c[k + s].high and c[k].high > c[k - s].high for s in range(1, SWING + 1)):
                hi = c[k].high
            if all(c[k].low < c[k + s].low and c[k].low < c[k - s].low for s in range(1, SWING + 1)):
                lo = c[k].low
        for d, lvl in ((1, hi), (-1, lo)):
            if lvl is not None and ((c[i].close > lvl) if d > 0 else (c[i].close < lvl)):
                if last_dir:  # the first break has no prior direction to change or continue
                    out.append({"kind": "CHoCH" if last_dir == -d else "BOS", "dir": d, "i": i, "price": lvl})
                last_dir = d
                if d > 0:
                    hi = None
                else:
                    lo = None
                break
    return out


def cisds(c: list[CandleDTO]) -> list[dict]:
    idx = {_t(x): i for i, x in enumerate(c)}
    return [
        {"kind": "CISD", "dir": e["dir"], "i": idx[e["time"]], "price": e["price"]}
        for e in sweeps_and_cisd(c, lookback=len(c))
        if e["kind"] == "C" and e["time"] in idx
    ]


def scan_tf(c: list[CandleDTO], tf: str) -> list[dict]:
    """Patterns formed in the last FRESH closed candles, newest first, one per kind (the latest)."""
    n = len(c)
    found: dict[str, dict] = {}
    for e in sorted(cisds(c) + ifvgs(c) + structure(c), key=lambda x: x["i"], reverse=True):
        ago = n - 1 - e["i"]
        if ago >= FRESH or e["kind"] in found:
            continue
        word = "bikovski" if e["dir"] > 0 else "medvjeđi"
        found[e["kind"]] = {
            "kind": e["kind"],
            "dir": e["dir"],
            "time": _t(c[e["i"]]),
            "ago": ago,
            "price": round(float(e["price"]), 6),
            "text": f"{tf} {word} {NAMES[e['kind']]} "
            + (
                "na zadnjoj svijeći"
                if ago == 0
                else f"prije {ago} {'svijeće' if 2 <= ago % 10 <= 4 and not 12 <= ago % 100 <= 14 else 'svijeća'}"
            ),
        }
    return sorted(found.values(), key=lambda x: x["ago"])


def scan(
    db: Session, symbol: str, bias: int = 0, now: float | None = None, frames: dict[str, list[CandleDTO]] | None = None
) -> dict:
    """Every entry timeframe from H1 down to M1 and the first one with an entry in the bias direction."""
    now = now or datetime.now(UTC).timestamp()
    rows = []
    base: dict[str, list[CandleDTO]] = {}  # M30 is built from M15 (not every source has 30-minute candles)
    for tf, api_tf, tf_s in TFS:
        if frames is not None:
            raw = frames.get(tf, [])
        else:
            if api_tf not in base:
                res = get_series(db, symbol, api_tf, 600 if api_tf == "15m" else 300)
                base[api_tf] = res.candles if res.status == "ok" else []
            raw = aggregate(base[api_tf], tf) if tf == "M30" else base[api_tf]
        c = closed(raw, tf_s, now)
        if len(c) < 15 or now - (_t(c[-1]) + tf_s) > max(6 * tf_s, 4 * 3600) + 3 * 86400:
            rows.append({"tf": tf, "missing": True, "items": []})
            continue
        rows.append({"tf": tf, "missing": False, "items": scan_tf(c, tf)})
    pick = None
    for r in rows:
        for x in r["items"]:
            if bias and x["dir"] == bias and pick is None:
                pick = {**x, "tf": r["tf"]}
    if not bias:
        verdict = "Bias nije jasan: entry se ne traži dok viši timeframeovi ne pokažu smjer."
    elif pick:
        verdict = f"Entry formiran u smjeru biasa: {pick['text']}."
    else:
        verdict = (
            f"Nema entryja u smjeru biasa ({'gore' if bias > 0 else 'dolje'}) od H1 do M1: čekaj CISD, iFVG ili CHoCH."
        )
    return {"symbol": symbol, "bias": bias, "rows": rows, "pick": pick, "verdict": verdict}
