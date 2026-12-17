"""Synthetic DXY (ICE formula) for SMT on EURUSD: formula, alignment, bounds, and the 'nema podataka' path."""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from engine import data as D


def bars(price: float, n: int = 10, step: float = 0.0, start: str = "2024-03-04 10:00") -> pd.DataFrame:
    idx = pd.date_range(start, periods=n, freq="1min", tz="UTC")
    c = price + step * np.arange(n)
    return pd.DataFrame({"open": c, "high": c * 1.0005, "low": c * 0.9995, "close": c}, index=idx)


PX = {"EURUSD": 1.08, "USDJPY": 150.0, "GBPUSD": 1.27, "USDCAD": 1.35, "USDSEK": 10.4, "USDCHF": 0.88}


def test_ice_formula_matches_hand_calc():
    df = D.dxy_from({s: bars(p) for s, p in PX.items()})
    want = D.DXY_CONST * np.prod([PX[s] ** w for s, w in D.DXY_WEIGHTS.items()])
    assert df["close"].iloc[0] == pytest.approx(want)
    assert 95 < want < 110  # realistic DXY level for these prices
    assert (df["high"] >= df[["open", "close"]].max(axis=1)).all()
    assert (df["low"] <= df[["open", "close"]].min(axis=1)).all()


def test_dxy_moves_opposite_to_eurusd_and_needs_all_pairs():
    parts = {s: bars(p) for s, p in PX.items()}
    parts["EURUSD"] = bars(1.08, step=0.001)
    df = D.dxy_from(parts)
    assert df["close"].is_monotonic_decreasing
    # a pair with no data for the first minutes -> those minutes are dropped (no invented prices)
    parts["USDSEK"] = bars(10.4, n=4, start="2024-03-04 10:06")
    assert D.dxy_from(parts).index[0] == pd.Timestamp("2024-03-04 10:06", tz="UTC")


def test_missing_files_listed(monkeypatch):
    monkeypatch.setattr(D, "available_years", lambda s: [2022, 2023, 2024, 2025] if s in ("EURUSD", "GBPUSD") else [])
    miss = D.dxy_missing()
    assert "USDJPY 2022" in miss and "USDCHF 2025" in miss and not any(m.startswith("EURUSD") for m in miss)
    from app.services import history as H

    assert H.market(None, "DXY") is None
    df, why = H.window(None, "DXY", "H1", None)
    assert df.empty and why.startswith("nema podataka") and "USDJPY" in why and "EURUSD" not in why
