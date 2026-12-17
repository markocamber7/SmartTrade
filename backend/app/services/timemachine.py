"""Time Machine: replay the rest of the session many times from the instrument's own past bars.

Each simulated bar is a past bar from the same time-of-day slot (±2 bars) of an earlier session, expressed as ratios
to its previous close and scaled to the current simulated price (bootstrap, not a parametric model). Inside a bar the
stop is checked before the target (a bar touching both counts as a stop). Outcomes: target first, stop first, or still
open after the horizon. The comparison is the break-even hit rate 1 / (1 + R): a setup whose target-first share of
decided paths is close to that is a coin flip. A simulation, not a prediction: gaps and slippage can make real
results worse. Deterministic for a given seed.
"""

from __future__ import annotations

import random
from collections import defaultdict
from dataclasses import dataclass

from app.services.providers.base import CandleDTO

WINDOW = 2


@dataclass
class Bar:
    o: float
    h: float
    low: float
    c: float


def slot_of(c: CandleDTO, minutes: int) -> int:
    return (c.ts.hour * 60 + c.ts.minute) // minutes


def build_pool(candles: list[CandleDTO], minutes: int) -> dict[int, list[Bar]]:
    """Ratios of each bar to the previous bar's close, grouped by time-of-day slot."""
    pool: dict[int, list[Bar]] = defaultdict(list)
    for prev, cur in zip(candles[:-1], candles[1:], strict=True):
        if prev.close <= 0:
            continue
        gap = (cur.ts - prev.ts).total_seconds()
        if gap <= 0 or gap > minutes * 60 * 3:  # skip session breaks / weekends: no overnight gaps in the pool
            continue
        p = prev.close
        pool[slot_of(cur, minutes)].append(Bar(cur.open / p, cur.high / p, cur.low / p, cur.close / p))
    return pool


def _draw(pool: dict[int, list[Bar]], slot: int, n_slots: int, rng: random.Random) -> Bar:
    """A past bar from the same time-of-day slot ±WINDOW; nearest populated slot if that one is empty."""
    cand = pool.get((slot + rng.randint(-WINDOW, WINDOW)) % n_slots)
    if not cand:
        for d in range(n_slots):
            cand = pool.get((slot + d) % n_slots) or pool.get((slot - d) % n_slots)
            if cand:
                break
    assert cand
    return cand[rng.randrange(len(cand))]


def simulate(
    candles: list[CandleDTO],
    direction: int,
    entry: float,
    stop: float,
    target: float,
    bars: int = 78,
    n: int = 10_000,
    minutes: int = 5,
    seed: int = 19,
    keep_paths: int = 60,
) -> dict:
    if direction not in (1, -1):
        raise ValueError("direction must be 1 or -1")
    if (entry - stop) * direction <= 0 or (target - entry) * direction <= 0:
        raise ValueError("stop must be on the loss side and target on the profit side of entry")
    if len(candles) < 2:
        raise ValueError("not enough candles")
    pool = build_pool(candles, minutes)
    n_slots = 24 * 60 // minutes
    if not pool:
        raise ValueError("not enough candles")
    start_slot = (slot_of(candles[-1], minutes) + 1) % n_slots
    rng = random.Random(seed)
    counts = {"target": 0, "stop": 0, "open": 0}
    paths: list[list[float]] = []
    hit_bar: list[int] = []
    for k in range(n):
        price = entry
        path = [entry]
        outcome = "open"
        for i in range(bars):
            slot = (start_slot + i) % n_slots
            b = _draw(pool, slot, n_slots, rng)
            hi, lo, cl = price * b.h, price * b.low, price * b.c
            hit_stop = lo <= stop if direction > 0 else hi >= stop
            hit_tgt = hi >= target if direction > 0 else lo <= target
            if hit_stop:
                outcome, price = "stop", stop
            elif hit_tgt:
                outcome, price = "target", target
            else:
                price = cl
            path.append(price)
            if outcome != "open":
                hit_bar.append(i + 1)
                break
        counts[outcome] += 1
        if k < keep_paths:
            paths.append([round(x, 6) for x in path])
    r = abs(target - entry) / abs(entry - stop)
    decided = counts["target"] + counts["stop"]
    tshare = counts["target"] / decided if decided else None
    be = 1 / (1 + r)
    if tshare is None:
        verdict = "Nijedna simulacija nije stigla do cilja ni stopa u zadanom vremenu."
    elif abs(tshare - be) < 0.05:
        verdict = "Blizu bacanja novčića: udio cilja među odlučenim ishodima je unutar 5 bodova od praga isplativosti."
    elif tshare > be:
        verdict = "U simulaciji cilj dolazi češće nego što prag isplativosti traži (to nije predviđanje)."
    else:
        verdict = "U simulaciji stop dolazi prečesto za ovaj omjer: ispod praga isplativosti."
    return {
        "n": n,
        "bars": bars,
        "minutes": minutes,
        "rr": round(r, 2),
        "p_target": counts["target"] / n,
        "p_stop": counts["stop"] / n,
        "p_open": counts["open"] / n,
        "target_share_decided": tshare,
        "breakeven": be,
        "expected_r_decided": (counts["target"] * r - counts["stop"]) / n,
        "median_bars_to_exit": sorted(hit_bar)[len(hit_bar) // 2] if hit_bar else None,
        "pool_bars": sum(len(v) for v in pool.values()),
        "paths": paths,
        "verdict": verdict,
        "seed": seed,
    }
