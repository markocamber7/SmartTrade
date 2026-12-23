"""Picks a provider per instrument according to DATA_MODE and configured keys."""

from __future__ import annotations

from dataclasses import dataclass

from app.core.config import Settings, get_settings
from app.services.providers.base import MarketDataProvider
from app.services.providers.binance import BinanceProvider
from app.services.providers.demo import DemoProvider
from app.services.providers.mt5 import MT5Provider
from app.services.providers.oanda import OandaProvider
from app.services.providers.twelvedata import TwelveDataProvider


@dataclass
class ProviderChoice:
    provider: MarketDataProvider | None
    reason: str


_BUILT: dict[tuple, list[MarketDataProvider]] = {}


def live_providers(s: Settings) -> list[MarketDataProvider]:
    """Configured live sources, built once per configuration: each provider holds an HTTP client, and building one
    loads the TLS certificate store (~15 ms). A list of 120 elements used to build 240 of them per request."""
    key = (
        bool(s.mt5_ingest_token),
        s.oanda_api_key,
        s.oanda_account_env,
        s.twelvedata_api_key,
        s.enable_openbb,
        s.openbb_provider,
        s.enable_binance,
    )
    hit = _BUILT.get(key)
    if hit is None:
        if len(_BUILT) > 8:
            _BUILT.clear()
        hit = _BUILT[key] = _build(s)
    return list(hit)


def _build(s: Settings) -> list[MarketDataProvider]:
    # the user's own broker feed (MT5 demo bridge) wins while it is running
    out: list[MarketDataProvider] = [MT5Provider()] if s.mt5_ingest_token else []
    if s.oanda_api_key:
        out.append(OandaProvider(s.oanda_api_key, s.oanda_account_env))
    if s.twelvedata_api_key:
        out.append(TwelveDataProvider(s.twelvedata_api_key))
    if s.enable_openbb:
        from app.services.providers.openbb_provider import OpenBBProvider

        out.append(OpenBBProvider(s.openbb_provider))
    if s.enable_binance:
        out.append(BinanceProvider())
    return out


def choose_provider(
    symbol: str,
    asset_class: str,
    settings: Settings | None = None,
    providers: list[MarketDataProvider] | None = None,
    asset_classes: dict[str, str] | None = None,
) -> ProviderChoice:
    s = settings or get_settings()
    if s.data_mode == "demo":
        return ProviderChoice(DemoProvider(asset_classes), "DATA_MODE=demo")
    for p in providers if providers is not None else live_providers(s):
        if p.supports(symbol, asset_class):
            return ProviderChoice(p, f"live:{p.name}")
    if s.data_mode == "live":
        return ProviderChoice(None, "nema konfiguriranog izvora")
    return ProviderChoice(DemoProvider(asset_classes), "nema ključa za ovaj izvor → demo")
