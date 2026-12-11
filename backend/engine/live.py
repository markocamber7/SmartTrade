"""Live engine: the *same* strategy + simulator code as the backtest, fed one closed bar at a time.

It keeps M5 history, rebuilds higher timeframes from M5 (M5 buckets nest exactly in M15/H1/H4/D buckets), runs
``generate_signals`` on a rolling window and keeps only decisions made on the newest bar. Orders/trades are tracked
with ``run_signal(..., last_bar=now)`` so phases (pending → filled → closed) are reported as they happen.
"""

from __future__ import annotations

from dataclasses import dataclass, field

import pandas as pd

from engine.costs import CostModel
from engine.data import Bars, resample
from engine.signals import Signal, Trade
from engine.simulator import Outcome, run_signal
from engine.strategies.context import Context
from engine.strategies.registry import StrategyConfig, generate_signals

HTF_LIST = ["M15", "H1", "H4", "D", "W"]


@dataclass
class LiveEvent:
    kind: str  # order_ready | filled | closed | cancelled | expired
    bar_t: int  # bar open time (unix s)
    signal: Signal
    outcome: Outcome | None = None


@dataclass
class LiveEngine:
    symbol: str
    cfg: StrategyConfig
    cost: CostModel
    ltf_window: int = 1500
    htf_window: int = 20000
    frame: pd.DataFrame = field(default_factory=lambda: pd.DataFrame(columns=["open", "high", "low", "close"]))
    active: tuple[Signal, int] | None = None  # (signal with global index, global offset)
    busy_until: int = -1
    trades: list[Trade] = field(default_factory=list)
    events: list[LiveEvent] = field(default_factory=list)
    _filled_reported: bool = False

    def _bars(self, start: int) -> dict[str, Bars]:
        df = self.frame.iloc[start:]
        m5 = df.copy()
        m5["close_time"] = m5.index + pd.Timedelta(minutes=5)
        out = {"M5": Bars.from_frame(m5, self.symbol, "M5")}
        for tf in HTF_LIST:
            out[tf] = Bars.from_frame(resample(df, tf), self.symbol, tf)
        return out

    def on_bar(self, ts: pd.Timestamp, o: float, h: float, l: float, c: float) -> list[LiveEvent]:
        """Feed one *closed* M5 bar (open time ``ts``, UTC)."""
        self.frame.loc[ts] = [o, h, l, c]
        n = len(self.frame)
        now = n - 1
        new_events: list[LiveEvent] = []

        # 1) progress the active order/trade on all bars up to now (global indexing)
        full = None
        if self.active is not None:
            full = self._bars(0)["M5"] if n <= self.htf_window else self._bars(n - self.htf_window)["M5"]
            off = 0 if n <= self.htf_window else n - self.htf_window
            sig, _ = self.active
            local = Signal(**{**sig.__dict__, "i": sig.i - off})
            out = run_signal(full, local, self.cost, last_bar=now - off)
            if out.fill_i is not None and not self._filled_reported:
                self._filled_reported = True
                new_events.append(LiveEvent("filled", int(self.frame.index[out.fill_i + off].timestamp()), sig, out))
            if out.status in ("closed", "cancelled", "expired", "skipped"):
                self.busy_until = (out.end_i + off) if out.end_i is not None else now
                if out.trade is not None:
                    tr = out.trade
                    tr.signal = sig
                    tr.fill_i += off
                    tr.exit_i += off
                    self.trades.append(tr)
                new_events.append(LiveEvent(out.status, int(ts.timestamp()), sig, out))
                self.active = None
                self._filled_reported = False

        # 2) new decisions on the newest bar
        start_htf = max(0, n - self.htf_window)
        bars = self._bars(start_htf)
        start_ltf = max(0, n - self.ltf_window)
        bars["M5"] = bars["M5"].slice(start_ltf - start_htf, n - start_htf)
        ctx = Context(bars, self.cost)
        sigs = [s for s in generate_signals(ctx, self.cfg) if s.i == len(bars["M5"]) - 1]
        for s in sigs:
            g = Signal(**{**s.__dict__, "i": now})
            new_events.append(LiveEvent("order_ready", int(ts.timestamp()), g))
            if self.active is None and now >= self.busy_until:
                self.active = (g, 0)
                self._filled_reported = False
        self.events.extend(new_events)
        return new_events
