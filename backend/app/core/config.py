"""Application settings loaded from environment variables / .env (never hard-code secrets)."""

from __future__ import annotations

from functools import lru_cache
from typing import Literal

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=(".env", "../.env"), extra="ignore")

    app_env: Literal["dev", "test", "prod"] = "dev"
    database_url: str = "postgresql+psycopg://smarttrade:smarttrade@localhost:5432/smarttrade"
    redis_url: str = "redis://localhost:6379/0"

    # Single-user v1: bearer token. The schema supports many users.
    api_token: str = "change-me-local-token"
    user_display_name: str = "Marko"
    # Anyone who opens the page can create an account (email + password). False = only the admin adds users.
    allow_signup: bool = True

    cors_origins: str = "http://localhost:5173,http://localhost:8080"
    rate_limit_per_minute: int = 120

    # Data mode: auto = live provider when configured, otherwise clearly labelled demo data.
    data_mode: Literal["auto", "demo", "live"] = "auto"

    twelvedata_api_key: str = ""
    twelvedata_daily_limit: int = 800  # free tier; the app stops a little earlier and shares it between jobs
    oanda_api_key: str = ""
    oanda_account_env: Literal["practice", "live"] = "practice"
    finnhub_api_key: str = ""
    # MT5 demo bridge (read-only market data from the user's Windows PC): shared secret for /api/mt5/ingest
    mt5_ingest_token: str = ""
    fmp_api_key: str = ""
    fred_api_key: str = ""
    newsapi_api_key: str = ""
    sec_user_agent: str = ""  # SEC EDGAR requires "Name contact@email" — set by the user
    enable_binance: bool = True
    enable_rss: bool = True
    enable_calendar: bool = True
    enable_openbb: bool = False  # needs `pip install openbb`
    openbb_provider: str = "fmp"
    enable_congress: bool = True
    coingecko_api_key: str = ""  # optional free demo key
    youtube_api_key: str = ""  # optional: YouTube Data API v3 (public video titles/descriptions only)

    anthropic_api_key: str = ""
    anthropic_model: str = "claude-opus-5-5"
    ai_daily_token_budget: int = 200_000
    ai_max_tokens: int = 400

    vapid_public_key: str = ""
    vapid_private_key: str = ""
    vapid_subject: str = "mailto:admin@localhost"
    # e-mail notifications (any SMTP server, e.g. Gmail with an app password). Empty host = e-mail off.
    smtp_host: str = ""
    smtp_port: int = 587
    smtp_user: str = ""
    smtp_password: str = ""
    smtp_from: str = ""
    smtp_starttls: bool = True
    # public address of the app, used for links in e-mails (e.g. https://markotrade.duckdns.org)
    public_url: str = ""

    push_max_per_hour: int = 4
    quiet_hours_start: int = 22  # Europe/Zagreb local hour
    quiet_hours_end: int = 7
    timezone: str = "Europe/Zagreb"

    scanner_symbols: str = Field(
        default="AAPL,MSFT,NVDA,AMZN,GOOGL,META,TSLA,JPM,XOM,KO,SPY,QQQ,GLD,VWCE,US500,US100,DE40,XAUUSD,BTCUSDT,ETHUSDT"
    )
    trading_symbols: str = "EURUSD,GBPUSD"
    trend_push: bool = False  # Trend tab stays visible; push only for the main (Marko) strategy unless enabled

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()
