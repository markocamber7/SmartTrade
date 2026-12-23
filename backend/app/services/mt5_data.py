"""MT5 demo bridge data (read-only): broker M1 candles and spreads pushed from the user's Windows PC.

The bridge (`scripts/mt5_bridge.py`) only reads candles from a DEMO account and POSTs them here. Nothing in
SmartTrade sends orders. Bars are stored per symbol and month under `out_dir()/mt5/` and used to compare the
broker's real spread with the cost model the backtests use (`engine.costs.COSTS`).
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from app.services.forward import out_dir
from engine.costs import COSTS

SYMBOLS = (
    "EURUSD", "GBPUSD", "USDJPY", "AUDUSD", "NZDUSD", "USDCAD", "USDCHF", "XAUUSD", "XAGUSD", "USOIL",
    "US500", "US100", "US30", "DE40", "UK100", "JP225",
)  # fmt: skip
TF_RULE = {"1m": "1min", "5m": "5min", "15m": "15min", "30m": "30min", "1h": "1h", "4h": "4h", "1d": "1D"}
_CACHE: dict[str, tuple[tuple, pd.DataFrame]] = {}
MAX_BARS = 20_000
COLS = ["open", "high", "low", "close", "tick_volume", "spread_points"]


class IngestError(ValueError):
    pass


def _dir() -> Path:
    d = out_dir() / "mt5"
    d.mkdir(parents=True, exist_ok=True)
    return d


def _frame(bars: list[dict[str, Any]], offset_h: float) -> pd.DataFrame:
    df = pd.DataFrame(bars)
    missing = {"t", "o", "h", "l", "c"} - set(df.columns)
    if missing:
        raise IngestError(f"nedostaju polja: {sorted(missing)}")
    out = pd.DataFrame(
        {
            "open": df["o"].astype(float),
            "high": df["h"].astype(float),
            "low": df["l"].astype(float),
            "close": df["c"].astype(float),
            "tick_volume": df.get("v", pd.Series(0, index=df.index)).astype(float),
            "spread_points": df.get("spread", pd.Series(np.nan, index=df.index)).astype(float),
        }
    )
    # MT5 bar time is broker server time; convert to UTC with the offset the bridge reports
    out.index = pd.to_datetime(df["t"].astype("int64"), unit="s") - pd.Timedelta(hours=offset_h)
    out.index.name = "t"
    bad = (out["high"] < out["low"]) | (out[["open", "high", "low", "close"]] <= 0).any(axis=1)
    if bad.any():
        raise IngestError(f"{int(bad.sum())} neispravnih svijeća (high < low ili cijena ≤ 0)")
    return out.sort_index()


def ingest(payload: dict[str, Any]) -> dict[str, Any]:
    sym = str(payload.get("symbol", "")).upper()
    if sym not in SYMBOLS:
        raise IngestError(f"simbol {sym!r} nije dopušten ({', '.join(SYMBOLS)})")
    acc = payload.get("account") or {}
    if acc.get("demo") is not True:
        raise IngestError("prihvaćaju se samo podaci s DEMO računa")
    bars = payload.get("bars") or []
    if not bars:
        return {"symbol": sym, "received": 0, "new": 0}
    if len(bars) > MAX_BARS:
        raise IngestError(f"najviše {MAX_BARS} svijeća po zahtjevu")
    point = float(payload.get("point") or 0)
    if point <= 0:
        raise IngestError("nedostaje 'point' (veličina boda)")
    df = _frame(bars, float(payload.get("server_utc_offset_hours") or 0))
    df["point"] = point
    new = 0
    for month, part in df.groupby(df.index.strftime("%Y-%m")):
        f = _dir() / f"{sym}_M1_{month}.pkl"
        old = pd.read_pickle(f) if f.exists() else None
        merged = part if old is None else pd.concat([old, part])
        merged = merged[~merged.index.duplicated(keep="last")].sort_index()
        new += len(merged) - (0 if old is None else len(old))
        merged.to_pickle(f)
    meta = _dir() / f"{sym}_meta.json"
    meta.write_text(
        pd.Series(
            {
                "broker_symbol": str(payload.get("broker_symbol", sym))[:40],
                "server": str(acc.get("server", ""))[:80],
                "digits": int(payload.get("digits") or 0),
                "point": point,
                "received_at": pd.Timestamp.now(tz="UTC").isoformat(),
            }
        ).to_json()
    )
    return {"symbol": sym, "received": len(df), "new": int(new)}


def load(sym: str) -> pd.DataFrame | None:
    files = sorted(_dir().glob(f"{sym}_M1_*.pkl"))
    if not files:
        return None
    key = tuple((f.name, f.stat().st_mtime_ns) for f in files)
    hit = _CACHE.get(sym)
    if hit and hit[0] == key:
        return hit[1]
    df = pd.concat([pd.read_pickle(f) for f in files]).sort_index()
    _CACHE[sym] = (key, df)
    return df


def max_age_s(now: pd.Timestamp | None = None) -> float:
    """How old the newest M1 bar may be before the feed counts as stopped (markets close over the weekend)."""
    now = now or pd.Timestamp.now(tz="UTC")
    wd, h = now.weekday(), now.hour
    weekend = (wd == 4 and h >= 21) or wd == 5 or (wd == 6 and h < 23)
    return 64 * 3600 if weekend else 3 * 3600


def last_bar(sym: str) -> pd.Timestamp | None:
    files = sorted(_dir().glob(f"{sym}_M1_*.pkl"))
    if not files:
        return None
    df = load(sym)
    return None if df is None or df.empty else df.index.max().tz_localize("UTC")


def fresh(sym: str) -> bool:
    """True while the bridge keeps sending this symbol (newest bar recent enough)."""
    if sym not in SYMBOLS:
        return False
    t = last_bar(sym)
    return t is not None and (pd.Timestamp.now(tz="UTC") - t).total_seconds() <= max_age_s()


def candles(sym: str, tf: str, limit: int) -> pd.DataFrame:
    """Broker candles for a timeframe, resampled from M1 (UTC buckets). The newest bucket may still be forming."""
    df = load(sym)
    if df is None or df.empty or tf not in TF_RULE:
        return pd.DataFrame(columns=["open", "high", "low", "close", "volume"])
    m1 = df.iloc[-min(len(df), limit * _minutes(tf) + _minutes(tf)) :]
    if tf == "1m":
        out = m1[["open", "high", "low", "close", "tick_volume"]].rename(columns={"tick_volume": "volume"})
    else:
        r = m1.resample(TF_RULE[tf], label="left", closed="left")
        out = pd.DataFrame(
            {"open": r["open"].first(), "high": r["high"].max(), "low": r["low"].min(), "close": r["close"].last(),
             "volume": r["tick_volume"].sum()}
        ).dropna()  # fmt: skip
    out.index = out.index.tz_localize("UTC")
    return out.iloc[-limit:]


def _minutes(tf: str) -> int:
    return {"1m": 1, "5m": 5, "15m": 15, "30m": 30, "1h": 60, "4h": 240, "1d": 1440}[tf]


def status() -> dict[str, Any]:
    rows: list[dict[str, Any]] = []
    for sym in SYMBOLS:
        df = load(sym)
        if df is None or df.empty:
            rows.append({"symbol": sym, "status": "no_data"})
            continue
        meta_f = _dir() / f"{sym}_meta.json"
        meta = pd.read_json(meta_f, typ="series").to_dict() if meta_f.exists() else {}
        sp = (df["spread_points"] * df["point"]).dropna()
        recent = sp[sp.index >= sp.index.max() - pd.Timedelta(days=30)] if len(sp) else sp
        model = COSTS[sym].spread if sym in COSTS else None
        med = float(recent.median()) if len(recent) else None
        row: dict[str, Any] = {
            "symbol": sym,
            "status": "ok",
            "broker_symbol": meta.get("broker_symbol"),
            "server": meta.get("server"),
            "bars": int(len(df)),
            "first": str(df.index.min()),
            "last": str(df.index.max()),
            "received_at": meta.get("received_at"),
            "live": fresh(sym),
            "spread_median_30d": med,
            "spread_p90_30d": float(recent.quantile(0.9)) if len(recent) else None,
            "model_spread": model,
            "ratio_to_model": (med / model) if med is not None and model else None,
        }
        rows.append(row)
    return {
        "symbols": rows,
        "note": "Podaci s MT5 DEMO računa, samo čitanje. SmartTrade ne šalje naloge. Dok most šalje svijeće (live), "
        "chart i signali za te simbole koriste cijene tvog brokera. Spread iz M1 svijeća (bodovi × "
        "veličina boda) uspoređen sa spreadom koji koriste backtestovi.",
        "disclaimer": "Informativno, nije financijski savjet.",
    }
