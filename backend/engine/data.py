"""Historical data loading and resampling.

HistData ASCII M1: ``YYYYMMDD HHMMSS;open;high;low;close;volume`` in fixed EST (UTC-5, *no* DST), bid prices.
We convert to UTC by adding 5 hours. Everything inside the engine is UTC; local times (New York, Zagreb) are only
derived on the edges (sessions, trading-day boundaries).
"""

from __future__ import annotations

import io
import os
import zipfile
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pandas as pd

REPO_ROOT = Path(__file__).resolve().parents[2]
HISTDATA_DIRS = [REPO_ROOT / "data" / "histdata", Path("/data/histdata")]
CACHE_DIR = Path(os.environ.get("SMARTTRADE_CACHE_DIR", str(REPO_ROOT / "data" / "cache")))

TF_MINUTES = {"M1": 1, "M5": 5, "M15": 15, "H1": 60, "H4": 240, "D": 1440, "W": 10080}
NY = "America/New_York"
ZAGREB = "Europe/Zagreb"
# Forex trading day rolls over at 17:00 New York. Shifting NY time by +7h puts the rollover at midnight.
ROLLOVER_SHIFT = pd.Timedelta(hours=7)


# App symbol -> HistData file name (free M1 downloads; CFD-style markets use HistData's own tickers).
HISTDATA_NAME = {"USOIL": "WTIUSD", "US500": "SPXUSD", "US100": "NSXUSD"}


def _hd(symbol: str) -> str:
    return HISTDATA_NAME.get(symbol, symbol)


def histdata_dir() -> Path:
    for d in HISTDATA_DIRS:
        if d.exists() and any(d.glob("*.zip")):
            return d
    raise FileNotFoundError("HistData ZIP files not found in data/histdata (see docs/BLOCKERS.md)")


# Synthetic US Dollar Index from the ICE formula (six USD pairs). Built only from HistData files the user downloads.
DXY_CONST = 50.14348112
DXY_WEIGHTS = {"EURUSD": -0.576, "USDJPY": 0.136, "GBPUSD": -0.119, "USDCAD": 0.091, "USDSEK": 0.042, "USDCHF": 0.036}


def dxy_missing(years: range = range(2022, 2026)) -> list[str]:
    """HistData files still needed for the synthetic DXY (``PAR godina``), empty when every year is complete."""
    out = []
    for sym in DXY_WEIGHTS:
        try:
            have = set(available_years(sym))
        except FileNotFoundError:
            have = set()
        out += [f"{sym} {y}" for y in years if y not in have]
    return out


def available_years(symbol: str) -> list[int]:
    if symbol == "DXY":
        sets = [set(available_years(s)) for s in DXY_WEIGHTS]
        return sorted(set.intersection(*sets))
    d = histdata_dir()
    out = []
    for fmt in ("ASCII", "MT"):  # HistData "Generic ASCII" or "MetaTrader" download, both fixed EST
        for p in d.glob(f"HISTDATA_COM_{fmt}_{_hd(symbol)}_M1*.zip"):
            tail = p.stem.split("_M1")[-1]
            if tail.isdigit() and len(tail) == 4:
                out.append(int(tail))
    return sorted(set(out))


def _zip_for(symbol: str, year: int) -> Path:
    d = histdata_dir()
    for fmt in ("ASCII", "MT"):
        p = d / f"HISTDATA_COM_{fmt}_{_hd(symbol)}_M1{year}.zip"
        if p.exists():
            return p
    raise FileNotFoundError(f"HistData {symbol} {year} not found")


def parse_histdata_mt(raw: bytes | str) -> pd.DataFrame:
    """HistData MetaTrader M1: ``YYYY.MM.DD,HH:MM,open,high,low,close,volume``, same fixed EST as the ASCII files."""
    buf = io.StringIO(raw.decode() if isinstance(raw, bytes) else raw)
    df = pd.read_csv(
        buf,
        sep=",",
        header=None,
        names=["d", "t", "open", "high", "low", "close", "volume"],
        dtype={"d": str, "t": str},
    )
    est = pd.to_datetime(df["d"] + " " + df["t"], format="%Y.%m.%d %H:%M")
    df.index = (est + pd.Timedelta(hours=5)).dt.tz_localize("UTC")
    df.index.name = "ts"
    return df[["open", "high", "low", "close"]].astype(float)


def parse_histdata_csv(raw: bytes | str) -> pd.DataFrame:
    """Parse one HistData M1 CSV into a UTC-indexed OHLC frame."""
    head = (raw[:40].decode() if isinstance(raw, bytes) else raw[:40]).lstrip()
    if ";" not in head.split("\n")[0]:
        return parse_histdata_mt(raw)
    buf = io.StringIO(raw.decode() if isinstance(raw, bytes) else raw)
    df = pd.read_csv(
        buf, sep=";", header=None, names=["dt", "open", "high", "low", "close", "volume"], dtype={"dt": str}
    )
    est = pd.to_datetime(df["dt"], format="%Y%m%d %H%M%S")
    df.index = (est + pd.Timedelta(hours=5)).dt.tz_localize("UTC")  # fixed EST -> UTC
    df.index.name = "ts"
    return df[["open", "high", "low", "close"]].astype(float)


def dxy_from(parts: dict[str, pd.DataFrame]) -> pd.DataFrame:
    """ICE DXY from M1 bars of the six pairs, aligned on EURUSD minutes (others forward-filled up to 5 minutes).

    Open/close use the components' open/close. High/low are the bound from each component's extreme in the direction
    of its exponent (EURUSD low -> DXY high, ...); the components move together within a minute, so this is a close
    upper/lower bound, clamped to contain open and close. Bid prices like every HistData file.
    """
    base = parts["EURUSD"].index
    al = {s: parts[s].reindex(base, method="ffill", limit=5) for s in DXY_WEIGHTS}
    ok = np.logical_and.reduce([al[s]["close"].notna().to_numpy() for s in DXY_WEIGHTS])
    idx = base[ok]
    out = {}
    for col in ("open", "close"):
        v = np.full(len(idx), DXY_CONST)
        for s, w in DXY_WEIGHTS.items():
            v = v * al[s][col].to_numpy()[ok] ** w
        out[col] = v
    hi = np.full(len(idx), DXY_CONST)
    lo = np.full(len(idx), DXY_CONST)
    for s, w in DXY_WEIGHTS.items():
        h, low = al[s]["high"].to_numpy()[ok], al[s]["low"].to_numpy()[ok]
        hi = hi * (h if w > 0 else low) ** w
        lo = lo * (low if w > 0 else h) ** w
    out["high"] = np.maximum.reduce([hi, out["open"], out["close"]])
    out["low"] = np.minimum.reduce([lo, out["open"], out["close"]])
    df = pd.DataFrame(out, index=idx)[["open", "high", "low", "close"]]
    df.index.name = "ts"
    return df


def load_m1(symbol: str, years: list[int] | None = None, use_cache: bool = True) -> pd.DataFrame:
    years = years or available_years(symbol)
    frames = []
    for y in years:
        cache = CACHE_DIR / f"{symbol}_M1_{y}.pkl"
        if use_cache and cache.exists():
            frames.append(pd.read_pickle(cache))
            continue
        if symbol == "DXY":
            df = dxy_from({s: load_m1(s, [y], use_cache) for s in DXY_WEIGHTS})
        else:
            zpath = _zip_for(symbol, y)
            with zipfile.ZipFile(zpath) as z:
                name = next(n for n in z.namelist() if n.endswith(".csv"))
                df = parse_histdata_csv(z.read(name))
        if use_cache:
            try:
                CACHE_DIR.mkdir(parents=True, exist_ok=True)
                df.to_pickle(cache)
            except OSError:
                pass  # read-only location: caching is optional
        frames.append(df)
    out = pd.concat(frames).sort_index()
    out = out[~out.index.duplicated(keep="first")]
    return drop_weekend(out)


def drop_weekend(df: pd.DataFrame) -> pd.DataFrame:
    """Drop ticks after the Friday 17:00 NY close / before the Sunday 17:00 NY open (fixed-EST file artefact)."""
    shifted = df.index.tz_convert(NY).tz_localize(None) + ROLLOVER_SHIFT
    return df[shifted.day_of_week < 5]


def trading_day(ts: pd.DatetimeIndex) -> np.ndarray:
    """Forex trading day id (days since epoch) with the 17:00 New York rollover (DST aware)."""
    ny = ts.tz_convert(NY).tz_localize(None) + ROLLOVER_SHIFT
    return (ny.normalize() - pd.Timestamp("1970-01-01")).days.values.astype(np.int64)


def _bucket_start(ts: pd.DatetimeIndex, tf: str) -> pd.DatetimeIndex:
    minutes = TF_MINUTES[tf]
    if minutes < 60:
        return ts.floor(f"{minutes}min")
    # H1 is aligned to the clock; H4 and D are aligned to the 17:00 NY rollover.
    if tf == "H1":
        return ts.floor("60min")
    ny = ts.tz_convert(NY).tz_localize(None) + ROLLOVER_SHIFT
    if tf == "H4":
        start_shifted = ny.floor("240min")
    elif tf == "W":  # trading week starts Sunday 17:00 NY (= Monday 00:00 in rollover-shifted time)
        start_shifted = ny.normalize() - pd.to_timedelta(ny.day_of_week, unit="D")
    else:
        start_shifted = ny.normalize()
    local = start_shifted - ROLLOVER_SHIFT
    return local.tz_localize(NY, ambiguous="NaT", nonexistent="shift_forward").tz_convert("UTC")


def resample(m1: pd.DataFrame, tf: str) -> pd.DataFrame:
    """OHLC resample; index = bar open time (UTC); column ``close_time`` = nominal bar end (UTC)."""
    if tf == "M1":
        out = m1.copy()
        out["close_time"] = out.index + pd.Timedelta(minutes=1)
        return out
    start = _bucket_start(m1.index, tf)
    g = m1.groupby(start)
    out = pd.DataFrame(
        {
            "open": g["open"].first(),
            "high": g["high"].max(),
            "low": g["low"].min(),
            "close": g["close"].last(),
        }
    )
    for col in ("volume", "buy_volume"):
        if col in m1:
            out[col] = g[col].sum()
    out = out[out.index.notna()]
    out.index.name = "ts"
    if tf in ("H4", "D", "W"):
        # nominal end = next bucket start in rollover time (handles DST changes)
        ny_shift = out.index.tz_convert(NY).tz_localize(None) + ROLLOVER_SHIFT
        step = {"H4": pd.Timedelta(hours=4), "D": pd.Timedelta(days=1), "W": pd.Timedelta(days=7)}[tf]
        end_local = ny_shift + step - ROLLOVER_SHIFT
        out["close_time"] = end_local.tz_localize(NY, ambiguous="NaT", nonexistent="shift_forward").tz_convert("UTC")
    else:
        out["close_time"] = out.index + pd.Timedelta(minutes=TF_MINUTES[tf])
    return out


def _unix_seconds(idx: pd.DatetimeIndex) -> np.ndarray:
    """Unix seconds regardless of the index resolution (pandas >= 3 may store s/ms/us)."""
    return (idx.as_unit("ns").asi8 // 1_000_000_000).astype(np.int64)


@dataclass
class Bars:
    """Numpy view of a bar series (fast access inside strategies and the simulator)."""

    symbol: str
    tf: str
    t: np.ndarray  # open time, int64 seconds UTC
    ct: np.ndarray  # close time, int64 seconds UTC
    o: np.ndarray
    h: np.ndarray
    l: np.ndarray  # noqa: E741
    c: np.ndarray
    day: np.ndarray  # trading-day id
    zg_hour: np.ndarray  # Zagreb local hour (float, e.g. 9.5) at bar close
    ny_hour: np.ndarray  # New York local hour (float) at bar close
    v: np.ndarray | None = None  # traded volume (crypto only; HistData FX has none)
    vb: np.ndarray | None = None  # taker-buy volume (order flow: delta = 2*vb - v)

    def __len__(self) -> int:
        return len(self.t)

    @classmethod
    def from_frame(cls, df: pd.DataFrame, symbol: str, tf: str) -> Bars:
        idx = df.index
        ct = pd.DatetimeIndex(df["close_time"])
        zg = ct.tz_convert(ZAGREB)
        ny = ct.tz_convert(NY)
        return cls(
            symbol=symbol,
            tf=tf,
            t=_unix_seconds(pd.DatetimeIndex(idx)),
            ct=_unix_seconds(ct),
            o=df["open"].to_numpy(float),
            h=df["high"].to_numpy(float),
            l=df["low"].to_numpy(float),
            c=df["close"].to_numpy(float),
            # trading day of the bar is the day of its *open* time
            day=trading_day(idx),
            zg_hour=(zg.hour + zg.minute / 60.0).to_numpy(float),
            ny_hour=(ny.hour + ny.minute / 60.0).to_numpy(float),
            v=df["volume"].to_numpy(float) if "volume" in df else None,
            vb=df["buy_volume"].to_numpy(float) if "buy_volume" in df else None,
        )

    def slice(self, start: int, end: int) -> Bars:
        cols = ("t", "ct", "o", "h", "l", "c", "day", "zg_hour", "ny_hour")
        kw = {f: getattr(self, f)[start:end] for f in cols}
        return Bars(
            symbol=self.symbol,
            tf=self.tf,
            **kw,
            v=None if self.v is None else self.v[start:end],
            vb=None if self.vb is None else self.vb[start:end],
        )

    def to_frame(self) -> pd.DataFrame:
        df = pd.DataFrame(
            {"open": self.o, "high": self.h, "low": self.l, "close": self.c},
            index=pd.to_datetime(self.t, unit="s", utc=True),
        )
        df["close_time"] = pd.to_datetime(self.ct, unit="s", utc=True)
        return df


def htf_index_for(ltf: Bars, htf: Bars) -> np.ndarray:
    """For each LTF bar i, index of the latest HTF bar that is *closed* at LTF bar i's close (-1 if none).

    This is the single place where multi-timeframe alignment happens, so look-ahead is controlled here.
    """
    return np.searchsorted(htf.ct, ltf.ct, side="right") - 1
