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
    # CFD retail levels, on the expensive side (round 27): WTI oil in $/bbl, S&P 500 and Nasdaq 100 in index points
    "USOIL": CostModel(spread=0.04, slippage=0.01, pip=0.01),
    "US500": CostModel(spread=0.6, slippage=0.25, pip=0.1),
    "US100": CostModel(spread=2.0, slippage=0.5, pip=0.1),
}

ZERO_COST = CostModel(0.0, 0.0, 1e-4)


def cost_for(symbol: str) -> CostModel:
    base = symbol.split("_")[0]  # e.g. "EURUSD_RW1" (random-walk copy) uses EURUSD costs
    return COSTS[base]


# Crypto is simulated on log prices, so costs are fractions of price. Conservative Binance USD-M futures, VIP0:
# taker fee 0.05 % on BOTH sides (even for limit entries) folded into the spread, + 0.02 % spread,
# + 0.03 % slippage on every market/stop fill  => ~0.18 % per round trip.
CRYPTO_COST = CostModel(spread=0.0012, slippage=0.0003, pip=0.0001)
COSTS["BTCUSDT"] = CRYPTO_COST
COSTS["ETHUSDT"] = CRYPTO_COST
