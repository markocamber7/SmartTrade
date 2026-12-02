"""Deterministic risk and position sizing (no model text). Covered by tests/test_sizing.py.

Rules (from the brief):
- risk per trade 1 % of the account; 0.5 % when the setup goes against the higher timeframe or against fundamentals;
- daily risk limit 2 % (sum of risk already taken today + this trade), weekly limit 5 %;
- pause after 3 consecutive losses (until the next trading day).
The app never places orders: these numbers are shown to the user, who decides.
"""

from __future__ import annotations

import math
from dataclasses import asdict, dataclass

BASE_RISK = 0.01
REDUCED_RISK = 0.005
DAILY_LIMIT = 0.02
WEEKLY_LIMIT = 0.05
MAX_CONSECUTIVE_LOSSES = 3

FX_LOT_UNITS = 100_000
GOLD_LOT_UNITS = 100  # troy ounces per standard lot
SILVER_LOT_UNITS = 5000


def risk_fraction(against_htf: bool, against_fundamentals: bool) -> float:
    return REDUCED_RISK if (against_htf or against_fundamentals) else BASE_RISK


def pip_size(symbol: str, asset_class: str) -> float | None:
    s = symbol.upper()
    if asset_class == "fx":
        return 0.01 if s.endswith("JPY") else 0.0001
    if asset_class == "metal" and s.startswith("XAU"):
        return 0.1
    if asset_class == "metal" and s.startswith("XAG"):
        return 0.01
    if asset_class == "index":
        return 1.0  # one index point
    return None


def quote_to_account(
    symbol: str, asset_class: str, price: float, account_ccy: str, eurusd: float | None
) -> float | None:
    """How many units of account currency one unit of the instrument's quote currency is worth."""
    s = symbol.upper()
    if asset_class in ("fx", "metal") and len(s) == 6:
        quote = s[3:]
    elif asset_class == "crypto" and s.endswith("USDT"):
        quote = "USD"
    else:
        quote = "USD"  # stocks/ETFs/indices are USD-quoted except VWCE and DE40 (EUR) and UK100 (GBP)
        if s in ("VWCE", "DE40"):
            quote = "EUR"
        if s == "UK100":
            quote = "GBP"
    if quote == account_ccy:
        return 1.0
    if quote == "USD" and account_ccy == "EUR":
        return 1.0 / eurusd if eurusd else None
    if quote == "EUR" and account_ccy == "USD":
        return eurusd
    if quote == "JPY" and account_ccy in ("USD", "EUR") and s == "USDJPY":
        usd = 1.0 / price
        return usd if account_ccy == "USD" else (usd / eurusd if eurusd else None)
    return None


@dataclass
class PositionSize:
    risk_fraction: float
    risk_amount: float
    stop_distance: float
    stop_pips: float | None
    size: float | None  # lots (fx, gold) or units (stocks, ETFs, crypto)
    size_unit: str
    rr: float | None
    actual_risk_amount: float | None  # after rounding the size down
    message: str

    def to_dict(self) -> dict:
        return asdict(self)


def position_size(
    account: float,
    risk_frac: float,
    entry: float,
    stop: float,
    symbol: str,
    asset_class: str,
    target: float | None = None,
    account_ccy: str = "EUR",
    eurusd: float | None = None,
) -> PositionSize:
    if account <= 0 or entry <= 0 or risk_frac <= 0:
        raise ValueError("account, entry and risk must be positive")
    dist = abs(entry - stop)
    if dist == 0:
        raise ValueError("stop must differ from entry")
    risk_amount = round(account * risk_frac, 2)
    pip = pip_size(symbol, asset_class)
    stop_pips = round(dist / pip, 1) if pip else None
    rr = None
    if target is not None:
        reward = (target - entry) if entry > stop else (entry - target)
        rr = round(reward / dist, 2) if reward > 0 else None
    conv = quote_to_account(symbol, asset_class, entry, account_ccy, eurusd)
    if conv is None:
        return PositionSize(risk_frac, risk_amount, dist, stop_pips, None, "", rr, None, "nema tečaja za preračun")
    loss_per_unit = dist * conv  # account currency lost per 1 unit if the stop is hit
    if asset_class == "fx":
        lots = math.floor(risk_amount / (loss_per_unit * FX_LOT_UNITS) * 100 + 1e-9) / 100
        size, unit, units = lots, "lot", lots * FX_LOT_UNITS
    elif asset_class == "metal":
        lot_units = SILVER_LOT_UNITS if symbol.upper().startswith("XAG") else GOLD_LOT_UNITS
        lots = math.floor(risk_amount / (loss_per_unit * lot_units) * 100 + 1e-9) / 100
        size, unit, units = lots, "lot", lots * lot_units
    elif asset_class == "index":  # CFD: 1 contract = 1 currency unit per index point, 0.1 steps
        size = math.floor(risk_amount / loss_per_unit * 10 + 1e-9) / 10
        unit, units = "ugovora (1/bod)", size
    elif asset_class == "crypto":
        size = math.floor(risk_amount / loss_per_unit * 10_000 + 1e-9) / 10_000
        unit, units = "kom", size
    else:
        size = float(math.floor(risk_amount / loss_per_unit + 1e-9))
        unit, units = "kom", size
    actual = round(units * loss_per_unit, 2)
    msg = "" if size > 0 else "stop je preširok za ovaj rizik (veličina 0)"
    return PositionSize(risk_frac, risk_amount, dist, stop_pips, size, unit, rr, actual, msg)


@dataclass
class Guard:
    allowed: bool
    used_today: float  # fraction of the account already risked today
    remaining_today: float
    used_week: float
    consecutive_losses: int
    reason: str

    def to_dict(self) -> dict:
        return asdict(self)


def daily_guard(
    risk_taken_today: float,
    risk_taken_week: float,
    consecutive_losses: int,
    next_risk: float = BASE_RISK,
) -> Guard:
    """Fractions of the account. A new trade is allowed only if it stays within all limits."""
    rem = max(0.0, DAILY_LIMIT - risk_taken_today)
    if consecutive_losses >= MAX_CONSECUTIVE_LOSSES:
        return Guard(
            False,
            risk_taken_today,
            rem,
            risk_taken_week,
            consecutive_losses,
            f"pauza: {consecutive_losses} gubitka zaredom, nastavak sljedeći trgovački dan",
        )
    if risk_taken_today + next_risk > DAILY_LIMIT + 1e-12:
        return Guard(
            False, risk_taken_today, rem, risk_taken_week, consecutive_losses, "dnevni limit od 2 % bi bio prekoračen"
        )
    if risk_taken_week + next_risk > WEEKLY_LIMIT + 1e-12:
        return Guard(
            False, risk_taken_today, rem, risk_taken_week, consecutive_losses, "tjedni limit od 5 % bi bio prekoračen"
        )
    return Guard(True, risk_taken_today, rem, risk_taken_week, consecutive_losses, "u redu")


def consecutive_losses(results_r: list[float]) -> int:
    """Count losses at the end of a chronological list of trade results in R."""
    n = 0
    for r in reversed(results_r):
        if r < 0:
            n += 1
        else:
            break
    return n


# ------------------------------------------------------------------ long-term investing (Ulaganja / Vijesti desk)
MAX_POSITION = {"stock": 0.10, "crypto": 0.05, "metal": 0.10, "fx": 0.0, "etf": 0.30, "index": 0.30}
ETF_CORE_MIN = 0.50  # broad ETFs should be at least half of the long-term portfolio


def investment_allocation(account: float, asset_class: str) -> dict:
    """Maximum amount for one long-term position and the rule behind it (diversification, ETF as the core)."""
    cap = MAX_POSITION.get(asset_class, 0.05)
    if asset_class == "fx":
        rule = "Valute se ne drže kao dugoročno ulaganje; za trading vrijedi 1 % rizika po tradeu."
    elif asset_class in ("etf", "index"):
        rule = "Široki ETF je jezgra portfelja (preporuka ≥ 50 %); jedan ETF najviše 30 %."
    elif asset_class == "crypto":
        rule = "Kripto najviše 5 % računa po poziciji zbog volatilnosti."
    else:
        rule = f"Pojedinačna pozicija najviše {cap * 100:.0f} % računa (diverzifikacija)."
    return {"max_fraction": cap, "max_amount": round(account * cap, 2), "etf_core_min": ETF_CORE_MIN, "rule": rule}
