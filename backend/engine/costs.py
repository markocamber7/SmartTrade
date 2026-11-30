"""Conservative transaction cost model (price units). Data is bid-only, so the spread is modelled explicitly."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class CostModel:
    spread: float  # ask - bid
    slippage: float  # adverse slippage on market/stop fills (per fill)
    pip: float

    @property
    def round_trip(self) -> float:
        return self.spread + 2 * self.slippage


# Retail standard-account levels, deliberately on the expensive side (see docs/DECISIONS.md).
COSTS: dict[str, CostModel] = {
    "EURUSD": CostModel(spread=1.2e-4, slippage=0.3e-4, pip=1e-4),
    "GBPUSD": CostModel(spread=1.6e-4, slippage=0.4e-4, pip=1e-4),
    "USDJPY": CostModel(spread=1.4e-2, slippage=0.3e-2, pip=1e-2),
    "XAUUSD": CostModel(spread=0.35, slippage=0.10, pip=0.1),
}

ZERO_COST = CostModel(0.0, 0.0, 1e-4)


def cost_for(symbol: str) -> CostModel:
    base = symbol.split("_")[0]  # e.g. "EURUSD_RW1" (random-walk copy) uses EURUSD costs
    return COSTS[base]
