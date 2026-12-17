"""Round 35 shared standards: indicators, sessions, costs, position size, the bar-by-bar execution engine.

Rules (docs/EXPERIMENTS.md, round 35): indicators on closed bars only, a signal is formed at the close of bar t,
the market entry fills at the OPEN of bar t+1, SL/TP are computed from the real fill, costs (spread + slippage,
commission inside the spread) are subtracted from every trade, one open position per strategy and instrument.
"""

from __future__ import annotations

import math
import tomllib
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Protocol

import numpy as np
import pandas as pd

CONFIG_PATH = Path(__file__).resolve().parent / "config.toml"


def load_config(path: Path | None = None) -> dict[str, Any]:
    with open(path or CONFIG_PATH, "rb") as f:
        return tomllib.load(f)


# ----------------------------------------------------------------------------------------------- indicators
def _first_valid(x: np.ndarray) -> int:
    ok = np.flatnonzero(~np.isnan(x))
    return int(ok[0]) if len(ok) else len(x)


def wilder(x: np.ndarray, n: int) -> np.ndarray:
    """Wilder smoothing: seed = SMA of the first n values, then s_t = s_{t-1} + (x_t - s_{t-1}) / n."""
    x = np.asarray(x, dtype=float)
    out = np.full(len(x), np.nan)
    f = _first_valid(x)
    if len(x) - f < n:
        return out
    seed = f + n - 1
    out[seed] = float(np.mean(x[f : f + n]))
    rest = pd.Series(np.concatenate([[out[seed]], x[seed + 1 :]])).ewm(alpha=1.0 / n, adjust=False).mean().to_numpy()
    out[seed:] = rest
    return out


def ema(close: np.ndarray, n: int) -> np.ndarray:
    """EMA_t = a*C_t + (1-a)*EMA_{t-1}, a = 2/(n+1), seeded with the first close; the first n-1 values are NaN."""
    out = pd.Series(np.asarray(close, dtype=float)).ewm(span=n, adjust=False).mean().to_numpy(copy=True)
    out[: n - 1] = np.nan
    return out


def sma(x: np.ndarray, n: int) -> np.ndarray:
    return pd.Series(np.asarray(x, dtype=float)).rolling(n).mean().to_numpy()


def true_range(h: np.ndarray, low: np.ndarray, c: np.ndarray) -> np.ndarray:
    pc = np.concatenate([[np.nan], c[:-1]])
    tr = np.nanmax(np.vstack([h - low, np.abs(h - pc), np.abs(low - pc)]), axis=0)
    tr[0] = h[0] - low[0]
    return tr


def atr(h: np.ndarray, low: np.ndarray, c: np.ndarray, n: int = 14) -> np.ndarray:
    """Wilder ATR(n)."""
    return wilder(true_range(h, low, c), n)


def rsi(c: np.ndarray, n: int = 14) -> np.ndarray:
    """Wilder RSI(n)."""
    d = np.diff(np.asarray(c, dtype=float), prepend=np.nan)
    g = wilder(np.where(np.isnan(d), np.nan, np.maximum(d, 0.0)), n)
    lo = wilder(np.where(np.isnan(d), np.nan, np.maximum(-d, 0.0)), n)
    with np.errstate(divide="ignore", invalid="ignore"):
        out = 100.0 - 100.0 / (1.0 + g / lo)
    out[(lo == 0) & ~np.isnan(g)] = 100.0
    return out


def adx(h: np.ndarray, low: np.ndarray, c: np.ndarray, n: int = 14) -> np.ndarray:
    """Wilder ADX(n): +DM/-DM and TR smoothed by Wilder, DX, ADX = Wilder(DX) seeded with the mean of n DX values."""
    up = np.diff(h, prepend=np.nan)
    dn = -np.diff(low, prepend=np.nan)
    pdm = np.where((up > dn) & (up > 0), up, 0.0)
    mdm = np.where((dn > up) & (dn > 0), dn, 0.0)
    tr = true_range(h, low, c)
    pdm[0] = mdm[0] = tr[0] = np.nan
    s_tr, s_p, s_m = wilder(tr, n), wilder(pdm, n), wilder(mdm, n)
    with np.errstate(divide="ignore", invalid="ignore"):
        pdi, mdi = 100 * s_p / s_tr, 100 * s_m / s_tr
        dx = 100 * np.abs(pdi - mdi) / (pdi + mdi)
    dx[np.isinf(dx)] = np.nan
    dx[(pdi + mdi) == 0] = 0.0
    return wilder(dx, n)


def bollinger(c: np.ndarray, n: int = 20, k: float = 2.0) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Middle = SMA(n), Upper/Lower = Middle +- k * population sigma(n)."""
    s = pd.Series(np.asarray(c, dtype=float))
    mid = s.rolling(n).mean().to_numpy()
    sd = s.rolling(n).std(ddof=0).to_numpy()
    return mid, mid + k * sd, mid - k * sd


def highest_prev(x: np.ndarray, n: int) -> np.ndarray:
    """max(x[t-n ... t-1]) — the current bar excluded."""
    return pd.Series(np.asarray(x, dtype=float)).rolling(n).max().shift(1).to_numpy()


def lowest_prev(x: np.ndarray, n: int) -> np.ndarray:
    return pd.Series(np.asarray(x, dtype=float)).rolling(n).min().shift(1).to_numpy()


def regime_of(adx_value: float, reg: dict[str, Any]) -> str:
    if not np.isfinite(adx_value):
        return "unknown"
    if adx_value >= reg["trending"]:
        return "trending"
    if adx_value < reg["ranging"]:
        return "ranging"
    return "transition"


def add_common(df: pd.DataFrame, cfg: dict[str, Any]) -> pd.DataFrame:
    """Columns every strategy stores: regime ADX(14) and the volatility regime (ATR/price vs its past median)."""
    h, low, c = df["high"].to_numpy(), df["low"].to_numpy(), df["close"].to_numpy()
    df["adx_regime"] = adx(h, low, c, cfg["regime"]["adx_period"])
    a = atr(h, low, c, 14)
    pct = pd.Series(a / c)
    df["atr_pct"] = pct.to_numpy()
    df["atr_pct_med"] = pct.expanding(min_periods=50).median().shift(1).to_numpy()  # past only
    return df


# ----------------------------------------------------------------------------------------------- sessions
def unix_s(idx: pd.DatetimeIndex | pd.Series) -> np.ndarray:
    """Unix seconds independent of the datetime resolution (ns/us/s)."""
    return pd.DatetimeIndex(idx).as_unit("s").asi8.astype(np.int64)


def _hm(s: str) -> pd.Timedelta:
    hh, mm = s.split(":")
    return pd.Timedelta(hours=int(hh), minutes=int(mm))


def session_arrays(df: pd.DataFrame, sess: dict[str, str]) -> dict[str, np.ndarray]:
    """Per bar: session day id (-1 outside), session start/end (unix s). In session = open >= start, close <= end."""
    local = df.index.tz_convert(sess["tz"]).tz_localize(None).normalize()
    tz = sess["tz"]
    start = (local + _hm(sess["start"])).tz_localize(tz, ambiguous="NaT", nonexistent="shift_forward").tz_convert("UTC")
    end = (local + _hm(sess["end"])).tz_localize(tz, ambiguous="NaT", nonexistent="shift_forward").tz_convert("UTC")
    o = unix_s(df.index)
    ct = unix_s(df["close_time"])
    st, en = unix_s(start), unix_s(end)
    inside = (o >= st) & (ct <= en)
    day = (local - pd.Timestamp("1970-01-01")).days.to_numpy().astype(np.int64)
    sid = np.where(inside, day, -1)
    return {"sid": sid, "start": st, "end": en, "open": o, "close": ct}


def add_session(ind: pd.DataFrame, sess: dict[str, str]) -> pd.DataFrame:
    a = session_arrays(ind, sess)
    ind["sid"], ind["s_start"], ind["s_end"] = a["sid"], a["start"], a["end"]
    return ind


def session_exit(pos: Position, ind: Arr, i: int, phase: str) -> Exit | None:
    """Close at the scheduled session end (close of the bar ending at it); if a bar of another session/day comes
    first (data gap), close at that bar's open. Uses only the bar's own timestamps — no look-ahead."""
    day = pos.extra.get("sid")
    if phase == "open" and int(ind["sid"][i]) != day:
        return Exit(float(ind["open"][i]), "kraj sesije", "open")
    if phase == "close" and int(ind["close_time_s"][i]) >= int(ind["s_end"][i]):
        return Exit(float(ind["close"][i]), "kraj sesije", "close")
    return None


# ----------------------------------------------------------------------------------------------- costs & size
CRYPTO_ROUND_TRIP = 0.0018  # 0.18 % of price: taker fee both sides + spread + slippage (engine/costs.py)


def cost_price(instrument: str, entry: float, mult: float = 1.0) -> float:
    """Round-trip cost in price units: spread + 2 x slippage (commission folded into the spread)."""
    base = instrument.split("_")[0]
    if base in ("BTCUSDT", "ETHUSDT"):
        return CRYPTO_ROUND_TRIP * entry * mult
    from engine.costs import COSTS

    return COSTS[base].round_trip * mult


def position_size(equity: float, risk_pct: float, entry: float, sl: float, contract: dict[str, float]) -> float:
    """PositionSize = Equity*Risk% / (StopDistance * ContractMultiplier), rounded DOWN to the lot step; 0 if below
    the broker's minimum lot. ContractMultiplier = money per 1.0 price move per lot in the account currency."""
    dist = abs(entry - sl)
    if dist <= 0 or equity <= 0 or risk_pct <= 0:
        return 0.0
    mult = contract["tick_value"] / contract["tick_size"] * contract.get("quote_to_account", 1.0)
    raw = equity * risk_pct / 100.0 / (dist * mult)
    step = contract["lot_step"]
    lots = math.floor(raw / step + 1e-9) * step
    return round(lots, 8) if lots >= contract["min_lot"] - 1e-12 else 0.0


# ----------------------------------------------------------------------------------------------- records
@dataclass
class Signal:
    instrument: str
    time: int  # close time of the signal bar (unix s)
    strategy: str
    direction: int  # +1 long, -1 short
    entry_est: float  # signal close (the real entry is the next open)
    sl_est: float
    tp_est: float | None
    atr: float
    indicators: dict[str, float]
    reason: str
    bar: int
    regime: str = "unknown"
    vol_regime: str = "unknown"
    status: str = "pending"  # filled / skipped:<why>


@dataclass
class Position:
    signal: Signal
    direction: int
    entry: float
    sl: float
    tp: float | None
    entry_idx: int
    entry_time: int
    risk: float
    hh: float
    ll: float
    mfe: float = 0.0
    mae: float = 0.0
    extra: dict[str, Any] = field(default_factory=dict)


@dataclass
class Exit:
    price: float
    reason: str
    at: str = "intrabar"  # "open" (market at the bar open), "intrabar" (level touched), "close" (market at close)


Arr = dict[str, np.ndarray]


def to_arrays(ind: pd.DataFrame) -> Arr:
    return {k: ind[k].to_numpy(copy=True) for k in ind.columns if k != "close_time"}


class StrategyModule(Protocol):
    NAME: str

    def generate_signal(self, ind: Arr, i: int, state: dict[str, Any], p: dict[str, Any]) -> Signal | None: ...

    def on_fill(
        self, sig: Signal, entry: float, ind: Arr, i: int, p: dict[str, Any]
    ) -> tuple[float, float | None] | str: ...

    def manage_open_position(self, pos: Position, ind: Arr, i: int, p: dict[str, Any], phase: str) -> Exit | None: ...


def bar_exit(pos: Position, o: float, h: float, low: float) -> Exit | None:
    """Stops/targets inside one bar. Gap through a level -> fill at the open. SL and TP in the same bar -> SL."""
    d, sl, tp = pos.direction, pos.sl, pos.tp
    if d > 0:
        if o <= sl:
            return Exit(o, "SL (gap)")
        if tp is not None and o >= tp:
            return Exit(o, "TP (gap)")
        if low <= sl:
            return Exit(sl, "trailing SL" if sl != pos.extra.get("sl_initial", sl) else "SL")
        if tp is not None and h >= tp:
            return Exit(tp, "TP")
    else:
        if o >= sl:
            return Exit(o, "SL (gap)")
        if tp is not None and o <= tp:
            return Exit(o, "TP (gap)")
        if h >= sl:
            return Exit(sl, "trailing SL" if sl != pos.extra.get("sl_initial", sl) else "SL")
        if tp is not None and low <= tp:
            return Exit(tp, "TP")
    return None


def _close(pos: Position, ex: Exit, i: int, ind: Arr, instrument: str, cost_mult: float) -> dict[str, Any]:
    d = pos.direction
    gross = d * (ex.price - pos.entry)
    cost = cost_price(instrument, pos.entry, cost_mult)
    exit_time = int(ind["open_s"][i]) if ex.at == "open" else int(ind["close_time_s"][i])
    s = pos.signal
    return {
        "strategy": s.strategy,
        "instrument": instrument,
        "direction": "long" if d > 0 else "short",
        "signal_time": s.time,
        "entry_time": pos.entry_time,
        "exit_time": exit_time,
        "entry": pos.entry,
        "exit": ex.price,
        "sl_initial": pos.extra.get("sl_initial", pos.sl),
        "sl_final": pos.sl,
        "tp": pos.tp,
        "atr": s.atr,
        "risk_price": pos.risk,
        "gross_pnl_price": gross,
        "cost_price": cost,
        "net_pnl_price": gross - cost,
        "gross_r": gross / pos.risk,
        "net_r": (gross - cost) / pos.risk,
        "duration_min": (exit_time - pos.entry_time) / 60.0,
        "mfe_r": pos.mfe / pos.risk,
        "mae_r": pos.mae / pos.risk,
        "exit_reason": ex.reason,
        "regime": s.regime,
        "vol_regime": s.vol_regime,
        "reason": s.reason,
        "indicators": s.indicators,
    }


def prepare(df: pd.DataFrame) -> pd.DataFrame:
    df = df.copy()
    df["open_s"] = unix_s(df.index)
    df["close_time_s"] = unix_s(df["close_time"])
    return df


def run_engine(
    frame: pd.DataFrame, mod: StrategyModule, instrument: str, p: dict[str, Any], cfg: dict[str, Any]
) -> dict[str, Any]:
    """Bar-by-bar execution: fill pending signal at this open -> manage (open phase) -> intrabar SL/TP -> manage
    (close phase: trailing, session end) -> new signal at the close if flat. Returns trades and all signals."""
    ind = to_arrays(frame)
    o, h, low, c = (ind[k] for k in ("open", "high", "low", "close"))
    n = len(o)
    cost_mult = float(cfg["common"].get("cost_multiplier", 1.0))
    state: dict[str, Any] = {"open": False, "day_trades": {}, "instrument": instrument, "cfg": cfg}
    pos: Position | None = None
    pending: Signal | None = None
    trades: list[dict[str, Any]] = []
    signals: list[Signal] = []
    for i in range(n):
        if pending is not None:
            sig, pending = pending, None
            res = mod.on_fill(sig, float(o[i]), ind, i, p)
            if isinstance(res, str):
                sig.status = f"skipped:{res}"
            else:
                sl, tp = res
                sig.status = "filled"
                pos = Position(
                    sig,
                    sig.direction,
                    float(o[i]),
                    sl,
                    tp,
                    i,
                    int(ind["open_s"][i]),
                    abs(o[i] - sl),
                    float(o[i]),
                    float(o[i]),
                )
                pos.extra["sl_initial"] = sl
                if "sid" in ind:
                    pos.extra["sid"] = int(ind["sid"][i])
                day = int(ind["sid"][i]) if "sid" in ind else -1
                state["day_trades"][day] = state["day_trades"].get(day, 0) + 1
        if pos is not None:
            d = pos.direction
            ex = mod.manage_open_position(pos, ind, i, p, "open")
            if ex is None:
                ex = bar_exit(pos, float(o[i]), float(h[i]), float(low[i]))
                if ex is None:
                    pos.mfe = max(pos.mfe, (h[i] - pos.entry) if d > 0 else (pos.entry - low[i]))
                    pos.mae = max(pos.mae, (pos.entry - low[i]) if d > 0 else (h[i] - pos.entry))
                    pos.hh, pos.ll = max(pos.hh, float(h[i])), min(pos.ll, float(low[i]))
                    ex = mod.manage_open_position(pos, ind, i, p, "close")
                elif ex.reason.startswith("TP"):  # SL not touched in this bar: its adverse extreme counts
                    pos.mfe = max(pos.mfe, d * (ex.price - pos.entry))
                    pos.mae = max(pos.mae, (pos.entry - low[i]) if d > 0 else (h[i] - pos.entry))
                else:  # SL-first assumption: the favourable part of this bar is not counted
                    pos.mfe = max(pos.mfe, d * (ex.price - pos.entry))
                    pos.mae = max(pos.mae, -d * (ex.price - pos.entry))
            else:
                pos.mfe = max(pos.mfe, d * (ex.price - pos.entry))
                pos.mae = max(pos.mae, -d * (ex.price - pos.entry))
            if ex is not None:
                trades.append(_close(pos, ex, i, ind, instrument, cost_mult))
                pos = None
        state["open"] = pos is not None
        if pos is None and pending is None:  # a signal on the newest bar stays "pending" (fills at the next open)
            new = mod.generate_signal(ind, i, state, p)
            if new is not None:
                allowed = cfg["regime"]["allowed"].get(new.strategy)
                if p.get("regime_filter") and allowed and new.regime not in allowed:
                    new.status = "skipped:režim"
                else:
                    pending = new
                signals.append(new)
    open_pos = None
    if pos is not None:
        open_pos = {
            "direction": pos.direction,
            "entry": pos.entry,
            "sl": pos.sl,
            "tp": pos.tp,
            "entry_time": pos.entry_time,
            "signal_time": pos.signal.time,
        }
        trades.append(_close(pos, Exit(float(c[-1]), "kraj podataka", "close"), n - 1, ind, instrument, cost_mult))
    return {"trades": trades, "signals": signals, "open": open_pos, "pending": pending}


def tag_signal(sig: Signal, ind: Arr, i: int, cfg: dict[str, Any]) -> Signal:
    sig.regime = regime_of(float(ind["adx_regime"][i]), cfg["regime"])
    a, m = float(ind["atr_pct"][i]), float(ind["atr_pct_med"][i])
    sig.vol_regime = "unknown" if not (np.isfinite(a) and np.isfinite(m)) else ("visoka" if a > m else "niska")
    return sig


def use_volume(df: pd.DataFrame, mode: str) -> bool:
    has = "volume" in df and bool(np.nansum(df["volume"].to_numpy()) > 0)
    return has if mode == "auto" else (mode == "on" and has)
