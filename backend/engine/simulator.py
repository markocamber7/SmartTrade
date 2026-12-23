"""Conservative bar-by-bar trade simulator, shared by the backtest and the live engine.

Rules (see docs/DECISIONS.md, protocol §3.1.6):
* decisions are made at bar close; market orders fill at the next bar's open, limit orders are active from the next bar
* data is bid; longs buy at ask (= bid + spread), shorts buy back at ask; market and stop fills pay slippage
* on the fill bar only the stop is evaluated (never the target)
* if stop and target are both inside one bar, the stop wins
* a gap through the stop fills at the (worse) open
* break-even / trailing updates become effective from the *next* bar
* a pending limit order is cancelled if the target trades first, at the end of its window, or at day end
* intraday trades are closed at the close of the trading day's last bar (no weekend gap exposure)
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from engine.costs import CostModel
from engine.data import Bars
from engine.signals import Signal, Trade


@dataclass
class Outcome:
    status: str  # pending | open | cancelled | expired | closed | skipped
    trade: Trade | None = None
    fill_i: int | None = None
    end_i: int | None = None  # bar where the order was cancelled/expired or the trade closed
    reason: str = ""
    signal: Signal | None = None


def _views(bars: Bars, sig: Signal, cost: CostModel):
    """Return arrays/levels transformed into 'long space' (shorts are negated)."""
    sp = cost.spread
    if sig.direction > 0:
        ex = (bars.o, bars.h, bars.l, bars.c)  # exit side = bid
        en_open, en_low = bars.o + 0.0 + sp, bars.l + sp  # entry side = ask
        lv = (sig.entry, sig.stop, sig.target)
    else:
        ex = (-(bars.o + sp), -(bars.l + sp), -(bars.h + sp), -(bars.c + sp))  # exit side = ask, negated
        en_open, en_low = -bars.o, -bars.h  # entry side = bid, negated
        lv = (-sig.entry, -sig.stop, None if sig.target is None else -sig.target)
    return ex, en_open, en_low, lv


def run_signal(bars: Bars, sig: Signal, cost: CostModel, last_bar: int | None = None) -> Outcome:
    """Simulate one signal on ``bars[: last_bar + 1]`` (live engine passes the latest closed bar)."""
    n = len(bars) if last_bar is None else last_bar + 1
    (O, H, L, C), EO, EL, (entry, stop, target) = _views(bars, sig, cost)
    risk = entry - stop
    if risk <= 0:
        return Outcome("skipped", reason="neispravan stop")
    slip = cost.slippage
    day = bars.day

    # ---- entry ----
    fill_i: int | None = None
    fill_px = 0.0
    k = sig.i + 1
    if k >= n:
        return Outcome("pending")
    if sig.entry_type == "market":
        if day[k] != day[sig.i] and sig.exit_at_day_end:
            return Outcome("expired", end_i=k, reason="kraj dana")
        fill_i, fill_px = k, EO[k] + slip
    else:
        last = min(sig.i + sig.expiry, n - 1)
        for k in range(sig.i + 1, last + 1):
            if day[k] != day[sig.i]:
                return Outcome("expired", end_i=k, reason="kraj dana")
            if sig.window_end_hour is not None and bars.zg_hour[k] > sig.window_end_hour:
                return Outcome("expired", end_i=k, reason="izvan vremenskog prozora")
            if EL[k] <= entry:  # conservative: a touch of the limit counts as a fill at the limit price
                fill_i, fill_px = k, entry
                break
            if target is not None and H[k] >= target:
                return Outcome("cancelled", end_i=k, reason="cilj dosegnut prije ulaza")
        if fill_i is None:
            if sig.i + sig.expiry >= n:
                return Outcome("pending")
            return Outcome("expired", end_i=last, reason="nalog istekao")

    # ---- management ----
    cur_stop = stop
    partial_done = False
    partial_r = 0.0
    best_high = -np.inf

    def close(i: int, px: float, why: str) -> Outcome:
        r_rest = (px - fill_px) / risk
        r = partial_r * sig.partial_frac + r_rest * (1 - sig.partial_frac) if partial_done else r_rest
        if sig.direction > 0:
            ef, xf = fill_px, px
        else:
            ef, xf = -fill_px, -px
        tr = Trade(sig, fill_i, i, ef, xf, float(r), why, sig.direction, partial_r if partial_done else 0.0)
        return Outcome("closed", tr, fill_i, i, why)

    def is_day_last(i: int) -> bool:
        # causal: the trading day ends at 17:00 New York; known from the bar's own close time
        return abs(bars.ny_hour[i] - 17.0) < 1e-6

    # fill bar: stop only
    if L[fill_i] <= cur_stop:
        return close(fill_i, min(cur_stop, O[fill_i]) - slip, "sl")
    if sig.exit_at_day_end and is_day_last(fill_i):
        return close(fill_i, C[fill_i] - slip, "day_end")
    if sig.max_hold <= 0:
        return close(fill_i, C[fill_i] - slip, "time")

    for k in range(fill_i + 1, n):
        if sig.exit_at_day_end and day[k] != day[fill_i]:
            # the day's last bar was missing in the data: exit at the first opportunity
            return close(k, O[k] - slip, "day_end")
        stop_reason = "sl" if cur_stop == stop else ("be" if cur_stop == fill_px else "trail")
        if O[k] <= cur_stop:
            return close(k, O[k] - slip, stop_reason)
        if L[k] <= cur_stop:
            return close(k, cur_stop - slip, stop_reason)
        if sig.partial_at_r is not None and not partial_done and H[k] >= entry + sig.partial_at_r * risk:
            partial_done, partial_r = True, (entry + sig.partial_at_r * risk - fill_px) / risk
        if target is not None and H[k] >= target:
            return close(k, target, "tp")
        if k - fill_i >= sig.max_hold:
            return close(k, C[k] - slip, "time")
        if sig.exit_at_day_end and is_day_last(k):
            return close(k, C[k] - slip, "day_end")
        # updates effective from the next bar
        if sig.be_at_r is not None and H[k] >= entry + sig.be_at_r * risk:
            cur_stop = max(cur_stop, fill_px)
        if sig.trail_atr is not None:
            best_high = max(best_high, H[k])
            cur_stop = max(cur_stop, best_high - sig.trail_atr)
    return Outcome("open", fill_i=fill_i)


def simulate(
    bars: Bars, signals: list[Signal], cost: CostModel, one_at_a_time: bool = True
) -> tuple[list[Trade], list[Outcome]]:
    """Run signals in time order; with ``one_at_a_time`` a new signal is ignored while an order/trade is live."""
    trades: list[Trade] = []
    outcomes: list[Outcome] = []
    busy_until = -1
    for sig in sorted(signals, key=lambda s: s.i):
        if one_at_a_time and sig.i < busy_until:
            continue
        out = run_signal(bars, sig, cost)
        out.signal = sig
        outcomes.append(out)
        if out.trade is not None:
            trades.append(out.trade)
        if out.end_i is not None:
            busy_until = out.end_i
        elif out.status in ("open", "pending"):
            busy_until = len(bars)
    return trades, outcomes
