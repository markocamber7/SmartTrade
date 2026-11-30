"""Order/signal model shared by backtest and live engine."""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass
class Signal:
    """A trade instruction known at the *close* of bar ``i`` (decision time).

    * market orders fill at the open of bar ``i + 1``
    * limit orders are active from bar ``i + 1`` until ``i + expiry`` (inclusive)
    """

    i: int
    direction: int  # +1 long, -1 short
    entry_type: str  # "market" | "limit"
    entry: float  # limit price, or the reference price (close of bar i) for market orders
    stop: float
    target: float | None  # None -> exit by trailing stop / time
    expiry: int = 12  # bars a limit order stays active
    max_hold: int = 288  # bars in trade before a time exit
    exit_at_day_end: bool = True
    be_at_r: float | None = None  # move stop to entry after price reached this many R
    partial_at_r: float | None = None  # take ``partial_frac`` off at this many R
    partial_frac: float = 0.5
    trail_atr: float | None = None  # chandelier trailing stop distance in price units
    window_end_hour: float | None = None  # pending limit orders are cancelled after this Zagreb hour
    tag: str = ""
    meta: dict = field(default_factory=dict)

    @property
    def risk(self) -> float:
        return abs(self.entry - self.stop)


@dataclass
class Trade:
    signal: Signal
    fill_i: int
    exit_i: int
    entry_fill: float
    exit_fill: float
    r: float
    exit_reason: str  # sl | tp | be | time | day_end | trail
    direction: int
    partial_r: float = 0.0

    def to_dict(self) -> dict:
        s = self.signal
        return {
            "signal_i": s.i,
            "fill_i": self.fill_i,
            "exit_i": self.exit_i,
            "direction": self.direction,
            "entry": s.entry,
            "stop": s.stop,
            "target": s.target,
            "entry_fill": self.entry_fill,
            "exit_fill": self.exit_fill,
            "r": self.r,
            "exit_reason": self.exit_reason,
            "tag": s.tag,
        }
