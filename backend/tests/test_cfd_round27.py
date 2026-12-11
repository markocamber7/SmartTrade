"""Round 27 pipeline (gold, oil, US indices): file status, evaluation rules, and a run on synthetic data."""

from __future__ import annotations

import zipfile

import numpy as np
import pandas as pd

import engine.data as D
from lab import cfd


def test_status_names_the_missing_histdata_files(tmp_path, monkeypatch):
    monkeypatch.setattr(D, "HISTDATA_DIRS", [tmp_path])
    for y in (2022, 2023, 2024):
        with zipfile.ZipFile(tmp_path / f"HISTDATA_COM_ASCII_SPXUSD_M1{y}.zip", "w") as z:
            z.writestr("x.csv", "20220103 093000;4800;4801;4799;4800.5;0\n")
    st = {r["symbol"]: r for r in cfd.status()["markets"]}
    assert st["US500"]["ready"] and st["US500"]["histdata"] == "SPXUSD"
    assert not st["XAUUSD"]["ready"] and "HISTDATA_COM_ASCII_XAUUSD_M12022.zip" in st["XAUUSD"]["files"]
    assert st["USOIL"]["files"][0].startswith("HISTDATA_COM_ASCII_WTIUSD")
    assert cfd.status()["label"] == "NEPOTVRĐENO" and cfd.status()["n_configs"] == 221


def test_evaluation_rules():
    rng = np.random.default_rng(1)
    good = {"train": list(rng.normal(0.2, 1.0, 400)), "val": list(rng.normal(0.2, 1.0, 200))}
    weak = {"train": list(rng.normal(0.02, 1.0, 40)), "val": list(rng.normal(-0.1, 1.0, 35))}
    few = {"train": [1.0] * 10, "val": [1.0] * 5}
    too_good = {"train": [2.0] * 40 + [-1.0] * 5, "val": [2.0] * 40 + [-1.0] * 5}  # win 89 %: treated as a bug
    res = {"a": {"US500": good, "XAUUSD": weak}, "b": {"US500": few, "XAUUSD": too_good}}
    ev = cfd.evaluate(res, [])
    rows = {(r["id"], r["symbol"]): r for r in ev["top"]}
    assert rows[("a", "US500")]["passes"]
    assert not rows[("a", "XAUUSD")]["passes"] and not rows[("b", "US500")]["basic_pass"]
    assert rows[("b", "XAUUSD")]["suspicious"] and not rows[("b", "XAUUSD")]["passes"]
    assert ev["per_market"]["US500"]["pass"] == 1 and ev["n_pass"] == 1


def test_run_on_synthetic_minutes_keeps_test_year_out():
    idx = pd.date_range("2023-03-06 00:00", "2023-03-24 21:00", freq="1min", tz="UTC")
    idx = idx[idx.day_of_week < 5]
    rng = np.random.default_rng(7)
    close = 4000 + np.cumsum(rng.normal(0, 0.6, len(idx)))
    m1 = pd.DataFrame({"open": close, "high": close + 0.4, "low": close - 0.4, "close": close}, index=idx)
    bars = {tf: D.Bars.from_frame(D.resample(m1, tf), "US500", tf) for tf in cfd.TFS}
    from engine.costs import cost_for
    from engine.strategies.context import Context

    out = cfd.run({"US500": Context(bars, cost_for("US500"))}, cfd.CONFIGS[:4])
    assert set(out) == {c.id for c in cfd.CONFIGS[:4]}
    assert all(set(per) <= {"train"} for r in out.values() for per in r.values())


def test_metatrader_histdata_files_are_read_like_ascii(tmp_path, monkeypatch):
    monkeypatch.setattr(D, "HISTDATA_DIRS", [tmp_path])
    monkeypatch.setattr(D, "CACHE_DIR", tmp_path / "cache")
    with zipfile.ZipFile(tmp_path / "HISTDATA_COM_MT_XAUUSD_M12024.zip", "w") as z:
        z.writestr("DAT_MT_XAUUSD_M1_2024.csv", "2024.01.02,18:00,2062.5,2064.5,2062.4,2064.2,0\n")
        z.writestr("DAT_MT_XAUUSD_M1_2024.txt", "notes")
    assert D.available_years("XAUUSD") == [2024]
    m1 = D.load_m1("XAUUSD", [2024], use_cache=False)
    assert str(m1.index[0]) == "2024-01-02 23:00:00+00:00" and m1.close.iloc[0] == 2064.2  # 18:00 EST = 23:00 UTC
