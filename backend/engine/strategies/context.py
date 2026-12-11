"""Per-instrument context with lazily cached, causal features."""

from __future__ import annotations

from functools import cached_property

import numpy as np

from engine.costs import CostModel
from engine.data import Bars, htf_index_for
from engine.features import SwingBook, atr, fvgs, htf_trend, prev_day_hl, session_range, sma


class Context:
    def __init__(self, bars: dict[str, Bars], cost: CostModel, peer: Context | None = None) -> None:
        self.bars = bars  # keys: "M5", "M15", "H1", "H4", "D"
        self.cost = cost
        self.peer = peer
        self.symbol = next(iter(bars.values())).symbol
        self._cache: dict = {}

    def cached(self, key, fn):
        if key not in self._cache:
            self._cache[key] = fn()
        return self._cache[key]

    def hidx(self, ltf: str, htf: str) -> np.ndarray:
        return self.cached(("hidx", ltf, htf), lambda: htf_index_for(self.bars[ltf], self.bars[htf]))

    def bias(self, ltf: str, htf: str, n: int = 50) -> np.ndarray:
        """HTF trend bias for each LTF bar, using only closed HTF bars."""

        def build() -> np.ndarray:
            tr = htf_trend(self.bars[htf], n)
            idx = self.hidx(ltf, htf)
            out = np.zeros(len(idx), np.int8)
            ok = idx >= 0
            out[ok] = tr[idx[ok]]
            return out

        return self.cached(("bias", ltf, htf, n), build)

    def atr(self, tf: str, n: int = 14) -> np.ndarray:
        return self.cached(("atr", tf, n), lambda: atr(self.bars[tf], n))

    def sma(self, tf: str, n: int) -> np.ndarray:
        return self.cached(("sma", tf, n), lambda: sma(self.bars[tf].c, n))

    def swings(self, tf: str, k: int = 3) -> SwingBook:
        return self.cached(("swings", tf, k), lambda: SwingBook(self.bars[tf], k))

    def fvgs(self, tf: str):
        return self.cached(("fvg", tf), lambda: fvgs(self.bars[tf]))

    def pdhl(self, tf: str):
        return self.cached(("pdhl", tf), lambda: prev_day_hl(self.bars[tf]))

    def session(self, tf: str, start: float, end: float, clock: str = "ny"):
        return self.cached(("sess", tf, start, end, clock), lambda: session_range(self.bars[tf], start, end, clock))

    def peer_index(self, tf: str) -> np.ndarray:
        """Index of the peer bar with the same open time (-1 if the peer has no such bar)."""

        def build() -> np.ndarray:
            assert self.peer is not None
            a, b = self.bars[tf].t, self.peer.bars[tf].t
            pos = np.searchsorted(b, a)
            pos = np.clip(pos, 0, len(b) - 1)
            return np.where(b[pos] == a, pos, -1)

        return self.cached(("peer", tf), build)

    @cached_property
    def min_risk(self) -> float:
        """Engine guard: stop distance must be >= 2x round-trip cost (pre-registered, docs/EXPERIMENTS.md)."""
        return 2.0 * self.cost.round_trip
