# mypy: ignore-errors
"""Cross-check: the same simple NY-open rule in Nautilus Trader (independent engine).

Rule T0: bar 09:30-09:35 NY close vs EMA12 of M5 closes -> market order (fills next bar open),
stop-market at that bar's low (long) / high (short), flatten on the 15:55 bar close (fills next open).
"""

import sys
from decimal import Decimal

import pandas as pd
from nautilus_trader.backtest.engine import BacktestEngine, BacktestEngineConfig
from nautilus_trader.config import LoggingConfig, StrategyConfig
from nautilus_trader.model.currencies import USD
from nautilus_trader.model.data import Bar, BarType
from nautilus_trader.model.enums import AccountType, OmsType, OrderSide, TriggerType
from nautilus_trader.model.identifiers import Venue
from nautilus_trader.model.objects import Money, Price, Quantity
from nautilus_trader.persistence.wranglers import BarDataWrangler
from nautilus_trader.test_kit.providers import TestInstrumentProvider
from nautilus_trader.trading.strategy import Strategy

NY = "America/New_York"


class Cfg(StrategyConfig, frozen=True):  # type: ignore[call-arg]
    bar_type: str


class NyOpen(Strategy):
    def __init__(self, config: Cfg) -> None:
        super().__init__(config)
        self.bt = BarType.from_str(config.bar_type)
        self.ema: float | None = None
        self.alpha = 2 / 13
        self.pending_stop: tuple[OrderSide, float] | None = None
        self.log_rows: list[dict] = []

    def on_start(self) -> None:
        self.inst = self.cache.instrument(self.bt.instrument_id)
        self.subscribe_bars(self.bt)

    def on_bar(self, bar: Bar) -> None:
        c = float(bar.close)
        self.ema = c if self.ema is None else self.alpha * c + (1 - self.alpha) * self.ema
        t = pd.Timestamp(bar.ts_event, unit="ns", tz="UTC").tz_convert(NY)
        if t.hour == 9 and t.minute == 35 and t.day_of_week < 5:
            if not self.portfolio.is_flat(self.bt.instrument_id):
                return
            if c > self.ema:
                side, stop = OrderSide.BUY, float(bar.low)
            elif c < self.ema:
                side, stop = OrderSide.SELL, float(bar.high)
            else:
                return
            self.pending_stop = (OrderSide.SELL if side == OrderSide.BUY else OrderSide.BUY, stop)
            self.submit_order(self.order_factory.market(self.bt.instrument_id, side, Quantity.from_int(1)))
        elif t.hour == 15 and t.minute == 55:
            self.cancel_all_orders(self.bt.instrument_id)
            self.close_all_positions(self.bt.instrument_id)

    def on_position_opened(self, event) -> None:  # noqa: ANN001
        if self.pending_stop:
            side, px = self.pending_stop
            self.pending_stop = None
            self.submit_order(
                self.order_factory.stop_market(
                    self.bt.instrument_id,
                    side,
                    Quantity.from_int(1),
                    trigger_price=Price(px, 2),
                    trigger_type=TriggerType.LAST_PRICE,
                    reduce_only=True,
                )
            )

    def on_position_closed(self, event) -> None:  # noqa: ANN001
        self.cancel_all_orders(self.bt.instrument_id)


def main(csv: str, out: str) -> None:
    df = pd.read_csv(csv, index_col=0, parse_dates=True)
    eng = BacktestEngine(BacktestEngineConfig(logging=LoggingConfig(log_level="ERROR")))
    venue = Venue("XNAS")
    eng.add_venue(
        venue,
        OmsType.NETTING,
        AccountType.MARGIN,
        [Money(10_000_000, USD)],
        base_currency=USD,
        default_leverage=Decimal(1),
    )
    inst = TestInstrumentProvider.equity("NAS100", "XNAS")
    eng.add_instrument(inst)
    bt = BarType.from_str(f"{inst.id}-5-MINUTE-LAST-EXTERNAL")
    bars = BarDataWrangler(bt, inst).process(df[["open", "high", "low", "close"]].assign(volume=1_000_000))
    eng.add_data(bars)
    eng.add_strategy(NyOpen(Cfg(bar_type=str(bt))))
    eng.run()
    pos = eng.trader.generate_positions_report()
    pos.to_csv(out)
    print(len(pos), "positions")


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
