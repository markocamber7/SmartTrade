"""History hub: one place that serves past candles for every market (replay, strategy analysis, backtest, live).

Markets (all free, no keys needed except where noted):
- FX intraday   EURUSD, GBPUSD: HistData M1 2022–2025 (the same files as the lab), real prices, pip costs
- crypto + gold BTC/ETH/SOL/BNB/XRP/PAXG: Binance public klines (data-api.binance.vision), log prices with
                fractional costs (like the crypto lab). Local data/raw/crypto/*_M5.csv.gz is used when present; other
                months are downloaded once and cached under lab/output/cache/history (finished months only)
- stocks/ETF/other FX daily: the app's market provider (get_series 1d). Without a live source (e.g. no
                TWELVEDATA_API_KEY) the series is DEMO, and DEMO data is never used to build or test a strategy:
                the screen shows "nema podataka" instead.
Nothing is invented: a market without data returns an empty frame and the caller reports "nema podataka".
"""

from __future__ import annotations

import gzip
import time
from dataclasses import dataclass
from datetime import UTC, datetime
from functools import lru_cache
from pathlib import Path
from typing import Any

import httpx
import numpy as np
import pandas as pd

from engine.costs import CRYPTO_COST, CostModel, cost_for
from engine.data import Bars, resample

BACKEND = Path(__file__).resolve().parents[2]
REPO = BACKEND.parent
CACHE = BACKEND / "lab" / "output" / "cache" / "history"
RAW_DIRS = [REPO / "data" / "raw" / "crypto", Path("/data/raw/crypto")]
BINANCE = "https://data-api.binance.vision/api/v3/klines"
STOCK_COST = CostModel(spread=0.0005, slippage=0.00025, pip=0.0001)  # ≈ 0.1 % round trip on log prices

TF_SECONDS = {"M5": 300, "M15": 900, "H1": 3600, "H4": 14400, "D": 86400, "W": 604800}
BINANCE_TF = {"M5": "5m", "M15": "15m", "H1": "1h", "H4": "4h", "D": "1d", "W": "1w"}
INTRADAY_TFS = ["M5", "M15", "H1", "H4", "D"]
CTX_TFS = ["M5", "M15", "H1", "H4", "D", "W"]


@dataclass(frozen=True)
class Market:
    symbol: str
    label: str
    kind: str  # fx | crypto | stock
    source: str  # histdata | binance | provider
    intraday: bool
    log_prices: bool
    start: str  # first replay day (YYYY-MM-DD)
    end: str | None  # last replay day (None = today)

    @property
    def tfs(self) -> list[str]:
        return INTRADAY_TFS if self.intraday else ["D"]

    def as_dict(self) -> dict:
        return {
            "symbol": self.symbol,
            "label": self.label,
            "kind": self.kind,
            "source": self.source,
            "intraday": self.intraday,
            "tfs": self.tfs,
            "start": self.start,
            "end": self.end or datetime.now(UTC).strftime("%Y-%m-%d"),
        }


STATIC: dict[str, Market] = {
    "EURUSD": Market("EURUSD", "EUR/USD", "fx", "histdata", True, False, "2022-01-10", "2025-12-12"),
    "GBPUSD": Market("GBPUSD", "GBP/USD", "fx", "histdata", True, False, "2022-01-10", "2025-12-12"),
    "BTCUSDT": Market("BTCUSDT", "Bitcoin", "crypto", "binance", True, True, "2021-01-04", None),
    "ETHUSDT": Market("ETHUSDT", "Ethereum", "crypto", "binance", True, True, "2021-01-04", None),
    "SOLUSDT": Market("SOLUSDT", "Solana", "crypto", "binance", True, True, "2021-01-04", None),
    "BNBUSDT": Market("BNBUSDT", "BNB", "crypto", "binance", True, True, "2021-01-04", None),
    "XRPUSDT": Market("XRPUSDT", "XRP", "crypto", "binance", True, True, "2021-01-04", None),
    "PAXGUSDT": Market("PAXGUSDT", "Zlato (PAXG)", "crypto", "binance", True, True, "2021-01-04", None),
}


CFD_LABEL = {
    "XAUUSD": "Zlato (XAU/USD)",
    "USOIL": "Nafta WTI",
    "US500": "S&P 500",
    "US100": "Nasdaq 100",
    "DXY": "Indeks dolara DXY (sintetički, ICE formula)",
}


def dxy_why() -> str:
    """Why the synthetic DXY is not available yet (which HistData files are missing)."""
    from engine.data import dxy_missing

    miss = dxy_missing()
    pairs = sorted({m.split()[0] for m in miss})
    return (
        "nema podataka: DXY se računa iz 6 parova (ICE formula). Nedostaju HistData M1 datoteke: "
        + ", ".join(pairs)
        + " (2022–2025) — preuzmi ih ručno s histdata.com u data/histdata/."
    )


def cfd_market(symbol: str) -> Market | None:
    """Gold, oil and US indices become intraday replay markets once their HistData M1 files are in data/histdata."""
    if symbol not in CFD_LABEL:
        return None
    from engine.data import available_years

    try:
        years = available_years(symbol)
    except FileNotFoundError:
        return None
    if not years:
        return None
    return Market(symbol, CFD_LABEL[symbol], "fx", "histdata", True, False, f"{years[0]}-01-10", f"{years[-1]}-12-12")


def market(db: Any, symbol: str) -> Market | None:
    if symbol in STATIC:
        return STATIC[symbol]
    cm = cfd_market(symbol)
    if cm is not None:
        return cm
    from app.models import Instrument

    inst = db.get(Instrument, symbol) if db is not None else None
    if inst is None or inst.asset_class == "crypto":
        return None
    kind = "fx" if inst.asset_class == "fx" else "stock"
    return Market(symbol, inst.name, kind, "provider", False, True, "2005-01-03", None)


def markets(db: Any) -> dict:
    """Everything the replay/strategy screens can use; daily markets say whether a live (non-DEMO) source exists."""
    from sqlalchemy import select

    from app.models import Instrument
    from app.services.market import asset_class_map
    from app.services.providers.registry import choose_provider

    out = [{**m.as_dict(), "available": True} for m in STATIC.values()]
    cfd = {s: m for s in CFD_LABEL if (m := cfd_market(s)) is not None}
    out += [{**m.as_dict(), "available": True} for m in cfd.values()]
    if "DXY" not in cfd:
        out.append(
            {
                **Market("DXY", CFD_LABEL["DXY"], "fx", "histdata", True, False, "2022-01-10", "2025-12-12").as_dict(),
                "available": False,
                "why": dxy_why(),
            }
        )
    classes = asset_class_map(db)
    for inst in db.scalars(select(Instrument).order_by(Instrument.symbol)):
        if (
            inst.symbol in STATIC
            or inst.symbol in cfd
            or inst.asset_class not in ("stock", "etf", "index", "fx", "metal")
        ):
            continue
        m = market(db, inst.symbol)
        if m is None:
            continue
        ch = choose_provider(inst.symbol, inst.asset_class, asset_classes=classes)
        live = ch.provider is not None and "demo" not in ch.reason
        out.append({**m.as_dict(), "available": live, "why": None if live else "nema izvora bez DEMO podataka"})
    return {
        "markets": out,
        "note": "FX: HistData M1 2022–2025. Kripto i zlato (PAXG): Binance javni podaci od 2021. Dionice/ETF/ostali "
        "FX: dnevne svijeće iz izvora aplikacije (bez ključa su DEMO pa se ne koriste za strategije).",
    }


# ------------------------------------------------------------------ Binance (public, no key)
def _binance(symbol: str, interval: str, start_ms: int, end_ms: int) -> pd.DataFrame:
    rows: list[list] = []
    cur = start_ms
    with httpx.Client(timeout=30) as c:
        while cur < end_ms:
            for attempt in range(3):
                try:
                    r = c.get(
                        BINANCE,
                        params={
                            "symbol": symbol,
                            "interval": interval,
                            "startTime": cur,
                            "endTime": end_ms - 1,
                            "limit": 1000,
                        },
                    )
                    if r.status_code == 429:  # respect the rate limit: back off, never hammer
                        time.sleep(float(r.headers.get("Retry-After", "10")))
                        continue
                    r.raise_for_status()
                    break
                except httpx.HTTPError:
                    if attempt == 2:
                        raise
                    time.sleep(1.5 * (attempt + 1))
            batch = r.json()
            if not batch:
                break
            rows.extend(batch)
            nxt = int(batch[-1][0]) + 1
            if nxt <= cur or len(batch) < 1000:
                break
            cur = nxt
    if not rows:
        return pd.DataFrame(columns=["open", "high", "low", "close", "volume"])
    idx = pd.to_datetime([int(k[0]) for k in rows], unit="ms", utc=True)
    df = pd.DataFrame(
        {
            "open": [float(k[1]) for k in rows],
            "high": [float(k[2]) for k in rows],
            "low": [float(k[3]) for k in rows],
            "close": [float(k[4]) for k in rows],
            "volume": [float(k[5]) for k in rows],
        },
        index=idx,
    )
    return df[~df.index.duplicated()].sort_index()


def _raw_m5(symbol: str) -> pd.DataFrame | None:
    for d in RAW_DIRS:
        p = d / f"{symbol}_M5.csv.gz"
        if p.exists():
            return _read_raw(str(p))
    return None


@lru_cache(maxsize=4)
def _read_raw(path: str) -> pd.DataFrame:
    df = pd.read_csv(path)
    df.index = pd.to_datetime(df["open_time"], unit="ms", utc=True)
    df = df[~df.index.duplicated()].sort_index()
    return df[["open", "high", "low", "close", "volume"]].astype(float)


def _month_m5(symbol: str, y: int, m: int) -> pd.DataFrame:
    """One month of 5-minute klines; finished months are cached on disk (about 9 requests the first time)."""
    start = pd.Timestamp(year=y, month=m, day=1, tz="UTC")
    end = start + pd.offsets.MonthBegin(1)
    now = pd.Timestamp.now(tz="UTC")
    path = CACHE / f"{symbol}_5m_{y:04d}-{m:02d}.csv.gz"
    if path.exists():
        return pd.read_csv(path, index_col=0, parse_dates=[0])
    df = _binance(symbol, "5m", int(start.timestamp() * 1000), int(min(end, now).timestamp() * 1000))
    if end <= now and len(df):
        try:
            CACHE.mkdir(parents=True, exist_ok=True)
            with gzip.open(path, "wt") as f:
                df.to_csv(f)
        except OSError:
            pass  # caching is optional
    return df


def crypto_m5(symbol: str, start: pd.Timestamp, end: pd.Timestamp, progress=None) -> pd.DataFrame:
    """Real-price 5-minute candles [start, end) from the local file and/or monthly Binance downloads."""
    raw = _raw_m5(symbol)
    parts: list[pd.DataFrame] = []
    have_until = start
    if raw is not None and len(raw):
        w = raw[(raw.index >= start) & (raw.index < end)]
        if len(w):
            parts.append(w)
            have_until = max(start, w.index[-1] + pd.Timedelta(minutes=5))
    months = pd.period_range(have_until.tz_convert(None), (end - pd.Timedelta(seconds=1)).tz_convert(None), freq="M")
    for k, p in enumerate(months):
        if progress:
            progress(k / max(len(months), 1), f"preuzimam {symbol} {p} (Binance)…")
        parts.append(_month_m5(symbol, p.year, p.month))
    if not parts:
        return pd.DataFrame(columns=["open", "high", "low", "close", "volume"])
    df = pd.concat(parts)
    df.index = pd.to_datetime(df.index, utc=True)
    df = df[~df.index.duplicated()].sort_index()
    return df[(df.index >= start) & (df.index < end)]


@lru_cache(maxsize=32)
def _crypto_daily_cached(symbol: str, day: str) -> pd.DataFrame:
    start = int(pd.Timestamp("2017-08-01", tz="UTC").timestamp() * 1000)
    return _binance(symbol, "1d", start, int(time.time() * 1000))


def daily(db: Any, symbol: str) -> tuple[pd.DataFrame, str]:
    """Real-price daily candles + source label (empty frame = nema podataka)."""
    m = market(db, symbol)
    if m is None:
        return pd.DataFrame(), "nepoznat simbol"
    if m.source == "binance":
        return _crypto_daily_cached(symbol, datetime.now(UTC).strftime("%Y-%m-%d")), "Binance 1d"
    if m.source == "histdata":
        from engine.data import available_years, load_m1

        ys = available_years(symbol)
        if not ys:
            return pd.DataFrame(), "HistData nije dostupan"
        return resample(load_m1(symbol, ys), "D"), "HistData"
    from app.services.market import get_series

    res = get_series(db, symbol, "1d", 5000)
    if res.status != "ok" or res.is_demo or not res.candles:
        return pd.DataFrame(), "nema podataka (izvor je DEMO ili nedostupan)"
    df = pd.DataFrame(
        {
            "open": [c.open for c in res.candles],
            "high": [c.high for c in res.candles],
            "low": [c.low for c in res.candles],
            "close": [c.close for c in res.candles],
        },
        index=pd.DatetimeIndex([c.ts for c in res.candles]).tz_convert("UTC"),
    )
    return df[~df.index.duplicated()].sort_index(), res.source


# ------------------------------------------------------------------ replay window
def window(db: Any, symbol: str, tf: str, around: int | None, n: int = 600) -> tuple[pd.DataFrame, str]:
    """About `n` real-price candles centred on `around` (unix s) for the replay chart."""
    m = market(db, symbol)
    if m is None and symbol == "DXY":
        return pd.DataFrame(), dxy_why()
    if m is None or tf not in m.tfs:
        return pd.DataFrame(), "nema podataka"
    if m.source == "histdata":
        from app.services.desk import _histdata

        c = _histdata(symbol, tf, around)
        df = pd.DataFrame(
            {
                "open": [x.open for x in c],
                "high": [x.high for x in c],
                "low": [x.low for x in c],
                "close": [x.close for x in c],
            },
            index=pd.DatetimeIndex([x.ts for x in c]),
        )
        return df, "HistData M1"
    if m.source == "binance":
        sec = TF_SECONDS[tf]
        t = around or int(time.time())
        start = (t - sec * (n // 2)) * 1000
        end = min(t + sec * (n // 2), int(time.time())) * 1000
        return _window_cached(symbol, BINANCE_TF[tf], start // (sec * 1000) * sec * 1000, end), "Binance (javni)"
    df, src = daily(db, symbol)
    if df.empty:
        return df, src
    k = int(df.index.searchsorted(pd.Timestamp(around or time.time(), unit="s", tz="UTC")))
    return df.iloc[max(0, k - n // 2) : k + n // 2], src


@lru_cache(maxsize=64)
def _window_cached(symbol: str, interval: str, start_ms: int, end_ms: int) -> pd.DataFrame:
    return _binance(symbol, interval, start_ms, end_ms)


# ------------------------------------------------------------------ contexts for the engine
def _bars(df: pd.DataFrame, symbol: str, tf: str) -> Bars:
    d = df.copy()
    if "close_time" not in d:
        d["close_time"] = d.index + pd.Timedelta(seconds=TF_SECONDS[tf])
    return Bars.from_frame(d, symbol, tf)


def _log(df: pd.DataFrame) -> pd.DataFrame:
    out = df.copy()
    for c in ("open", "high", "low", "close"):
        out[c] = np.log(out[c].astype(float))
    return out


def cost_of(m: Market):
    if m.kind == "fx" and not m.log_prices:
        return cost_for(m.symbol)
    return CRYPTO_COST if m.kind == "crypto" else STOCK_COST


def build_context(
    db: Any, symbol: str, start: pd.Timestamp | None = None, end: pd.Timestamp | None = None, progress=None
):
    """Engine Context for one symbol over [start, end). FX: real prices; others: log prices (fractional costs).
    Returns (ctx | None, message)."""
    from engine.strategies.context import Context

    m = market(db, symbol)
    if m is None:
        return None, "nepoznat simbol"
    if m.source == "histdata":
        from engine.data import available_years, load_m1

        ys = [
            y for y in available_years(symbol) if (start is None or y >= start.year) and (end is None or y <= end.year)
        ]
        if not ys:
            return None, "HistData za te godine nije dostupan (2022–2025)"
        m1 = load_m1(symbol, ys)
        bars = {tf: Bars.from_frame(resample(m1, tf), symbol, tf) for tf in CTX_TFS}
        return Context(bars, cost_for(symbol)), "HistData M1"
    if m.source == "binance":
        now = pd.Timestamp.now(tz="UTC")
        s = start if start is not None else now - pd.Timedelta(days=730)
        e = min(end, now) if end is not None else now
        m5 = crypto_m5(symbol, s, e, progress)
        if len(m5) < 2000:
            return None, "premalo podataka s Binancea"
        lg = _log(m5)
        bars = {"M5": _bars(lg, symbol, "M5")}
        for tf in CTX_TFS[1:]:
            bars[tf] = Bars.from_frame(resample(lg, tf), symbol, tf)
        return Context(bars, CRYPTO_COST), "Binance 5m (log cijene)"
    df, src = daily(db, symbol)
    if df.empty or len(df) < 250:
        return None, src if df.empty else "premalo dnevnih svijeća (< 250)"
    if start is not None:
        df = df[df.index >= start]
    if end is not None:
        df = df[df.index < end]
    lg = _log(df)
    bars = {"D": _bars(lg, symbol, "D"), "W": Bars.from_frame(resample(lg, "W"), symbol, "W")}
    return Context(bars, cost_of(m)), f"{src} (dnevno, log cijene)"


def to_ctx_price(m: Market, x: float | None) -> float | None:
    if x is None:
        return None
    return float(np.log(x)) if m.log_prices else float(x)


def from_ctx_price(m: Market, x: float | None) -> float | None:
    if x is None:
        return None
    return float(np.exp(x)) if m.log_prices else float(x)


def after(db: Any, symbol: str, t: int, days: int) -> pd.DataFrame:
    """Real-price candles after `t` for judging a marked trade (M1 for FX, 5m crypto, daily otherwise)."""
    m = market(db, symbol)
    ts = pd.Timestamp(t, unit="s", tz="UTC")
    if m is None:
        return pd.DataFrame()
    if m.source == "histdata":
        from engine.data import load_m1

        try:
            m1 = load_m1(symbol, sorted({ts.year, (ts + pd.Timedelta(days=days)).year} & {2022, 2023, 2024, 2025}))
        except FileNotFoundError:
            return pd.DataFrame()
        return m1[(m1.index > ts) & (m1.index <= ts + pd.Timedelta(days=days))]
    if m.source == "binance":
        e = min(ts + pd.Timedelta(days=days), pd.Timestamp.now(tz="UTC"))
        return _window_cached(symbol, "5m", int(ts.timestamp() * 1000) + 1, int(e.timestamp() * 1000))
    df, _ = daily(db, symbol)
    return df[(df.index > ts) & (df.index <= ts + pd.Timedelta(days=days))] if len(df) else df
