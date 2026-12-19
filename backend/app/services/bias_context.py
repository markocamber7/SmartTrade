"""ICT-style bias context for a signal, at the moment of the signal (no look-ahead).

Per timeframe (W, D, H4, H1), from candles that closed at or before the signal time:
- direction toward the previous candle's liquidity (analysis.tf_bias);
- price entered / is inside an unfilled bullish or bearish FVG of that timeframe;
- the last candle swept the previous candle's high or low (took liquidity) and closed back inside;
- premium / discount: where the close sits in the range of the last 20 candles (50 % = equilibrium).
Deterministic description only; not a tested filter (NEPOTVRĐENO).
"""

from __future__ import annotations

from datetime import UTC, datetime

from sqlalchemy.orm import Session

from app.services.analysis import series_for, tf_bias
from app.services.providers.base import CandleDTO

TFS = ("W", "D", "H4", "H1")
TF_SECONDS = {"W": 7 * 86400, "D": 86400, "H4": 4 * 3600, "H1": 3600}
RANGE_N = 20
FVG_LOOKBACK = 60
NAME = {"W": "tjedni", "D": "dnevni", "H4": "H4", "H1": "H1"}


def _p(x: float) -> str:
    return f"{x:,.5g}".replace(",", " ") if abs(x) < 1000 else f"{x:,.2f}".replace(",", " ")


def _ts(c: CandleDTO) -> float:
    t = c.ts if c.ts.tzinfo else c.ts.replace(tzinfo=UTC)
    return t.timestamp()


def fvgs(candles: list[CandleDTO]) -> list[dict]:
    """Unfilled three-candle gaps formed before the last candle (newest first). Filled = a later close through it."""
    out = []
    n = len(candles)
    for k in range(n - 2, max(1, n - FVG_LOOKBACK) - 1, -1):
        a, c = candles[k - 2], candles[k]
        if c.low > a.high:
            g = {"dir": 1, "bottom": a.high, "top": c.low}
        elif c.high < a.low:
            g = {"dir": -1, "bottom": c.high, "top": a.low}
        else:
            continue
        later = candles[k + 1 : -1]
        if any((x.close < g["bottom"]) if g["dir"] > 0 else (x.close > g["top"]) for x in later):
            continue
        g["time"] = int(_ts(candles[k - 1]))
        out.append(g)
    return out


def describe(candles: list[CandleDTO], tf: str) -> dict | None:
    if len(candles) < 3:
        return None
    last, prev = candles[-1], candles[-2]
    b = tf_bias(candles)
    notes: list[dict] = []
    for g in fvgs(candles):
        if last.low <= g["top"] and last.high >= g["bottom"]:
            kind = "bikovski" if g["dir"] > 0 else "medvjeđi"
            inside = g["bottom"] <= last.close <= g["top"]
            verb = "je u" if inside else "je ušla u"
            notes.append(
                {
                    "dir": g["dir"],
                    "kind": "fvg",
                    "text": f"cijena {verb} {tf} {kind} FVG {_p(g['bottom'])}–{_p(g['top'])}",
                }
            )
            break
    if last.high > prev.high and last.close < prev.high:
        notes.append(
            {
                "dir": -1,
                "kind": "sweep",
                "text": f"uzela {tf} high prethodne svijeće ({_p(prev.high)}) i zatvorila ispod",
            }
        )
    if last.low < prev.low and last.close > prev.low:
        notes.append(
            {"dir": 1, "kind": "sweep", "text": f"uzela {tf} low prethodne svijeće ({_p(prev.low)}) i zatvorila iznad"}
        )
    rng = candles[-RANGE_N:]
    hi, lo = max(c.high for c in rng), min(c.low for c in rng)
    pos = (last.close - lo) / (hi - lo) * 100 if hi > lo else 50.0
    zone = "premium" if pos > 55 else "discount" if pos < 45 else "ravnoteža"
    notes.append(
        {
            "dir": -1 if zone == "premium" else 1 if zone == "discount" else 0,
            "kind": "pd",
            "text": f"{tf} {zone} ({pos:.0f} % raspona zadnjih {len(rng)} svijeća)",
        }
    )
    return {"tf": tf, "dir": b["dir"] if b else 0, "target": b["target"] if b else None, "notes": notes}


def tf_score(row: dict) -> int:
    """One timeframe's bias: candle direction plus every zone/sweep note. >0 bullish, <0 bearish, 0 neutral."""
    if row.get("missing"):
        return 0
    return int(row["dir"] or 0) + sum(int(n["dir"] or 0) for n in row["notes"])


def overall(rows: list[dict]) -> tuple[int, int, int, int]:
    """(direction, bullish TFs, bearish TFs, TFs with a clear bias)."""
    signs = [(s > 0) - (s < 0) for r in rows if (s := tf_score(r))]
    up, down = signs.count(1), signs.count(-1)
    return (1 if up > down else -1 if down > up else 0), up, down, len(signs)


def context(db: Session, symbol: str, side: str, ts: int | None) -> dict:
    ser = series_for(db, symbol.upper())
    at = ts or datetime.now(UTC).timestamp()
    want = 1 if side == "long" else -1
    rows = []
    for tf in TFS:
        cs = [c for c in ser.get(tf, []) if _ts(c) + TF_SECONDS[tf] <= at + 1]
        if cs and at - (_ts(cs[-1]) + TF_SECONDS[tf]) > TF_SECONDS[tf] * 3 + 3 * 86400:
            cs = []  # signal older than the stored history → no claim
        d = describe(cs, tf)
        rows.append(d or {"tf": tf, "dir": 0, "target": None, "notes": [], "missing": True})
    for r in rows:
        for x in r["notes"]:
            x["with"] = x["dir"] == want if x["dir"] else None
    key = [x for r in rows for x in r["notes"] if x["kind"] in ("fvg", "sweep") and x["with"]]
    return {
        "symbol": symbol.upper(),
        "side": side,
        "time": int(at),
        "rows": rows,
        "headline": key[0]["text"] if key else None,
        "note": "Opis stanja u trenutku signala (zatvorene svijeće). Kao filtar nije zasebno testirano.",
    }
