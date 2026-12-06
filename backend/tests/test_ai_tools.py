"""Round 37: order book walls (grouping, no data) and the verdict table for the tools from the screenshots."""

from __future__ import annotations

import json

import httpx
import pytest

from app.services import ai_tools, quant


def test_group_walls_buckets_and_span():
    bids = [["100.00", "1"], ["99.95", "5"], ["99.90", "2"], ["90.0", "999"]]  # 90 is outside ±3 %
    w = quant.group_walls(bids, 100.0, bin_pct=0.1, span_pct=3.0, top=2)
    assert len(w) == 2 and w[0]["qty"] == pytest.approx(7.0)  # 99.90 and 99.95 share the 99.9–100.0 bucket
    assert all(abs(x["dist_pct"]) <= 3 for x in w)


def test_walls_reports_no_data_on_network_error(monkeypatch):
    class Boom:
        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

        def get(self, *a, **k):
            raise httpx.ConnectError("blocked")

    monkeypatch.setattr(quant, "_client", lambda: Boom())
    r = quant.walls("BTCUSDT")
    assert r["ok"] is False and r["message"].startswith("nema podataka")


def test_view_without_reports_says_waiting(monkeypatch, tmp_path):
    monkeypatch.setattr(ai_tools, "OUT", tmp_path)
    v = ai_tools.view()
    kr = next(p for p in v["projects"] if p["name"] == "Kronos")
    assert kr["status"] == "čeka" and "nema podataka" in kr["why"]
    assert any(p["status"] == "ne prolazi analitički" for p in v["projects"])


def test_view_reads_reports(monkeypatch, tmp_path):
    monkeypatch.setattr(ai_tools, "OUT", tmp_path)
    model = {
        "n_dir": 900,
        "hit_rate": 0.51,
        "p_hit": 0.27,
        "n_trades": 400,
        "mean_net_ret": -0.001,
        "p_trades": 0.7,
        "passes": False,
    }
    (tmp_path / "report.json").write_text(
        json.dumps(
            {
                "n_origins": 999,
                "momentum_hit": 0.5,
                "kronos": model,
                "timesfm": model,
                "timesfm_vol": {"spearman_timesfm": 0.4, "spearman_ewma": 0.5, "p": 0.9, "passes": False},
            }
        )
    )
    (tmp_path / "smc_report.json").write_text(json.dumps({"oos": {"n": 20, "mean_r": -0.1, "p": 0.8}, "passes": False}))
    rows = {p["name"]: p for p in ai_tools.view()["projects"]}
    assert rows["Kronos"]["status"] == "ne prolazi" and "51.0 %" in rows["Kronos"]["why"]
    assert rows["smart-money-concepts"]["status"] == "ne prolazi"
    assert "EWMA 0.50" in rows["timesfm (volatilnost)"]["why"]


def test_vol_forecast_without_ml_says_no_data(monkeypatch, tmp_path):
    from app.services import vol_forecast as V

    monkeypatch.setenv("SMARTTRADE_CACHE_DIR", str(tmp_path))

    def no_ml():
        raise ImportError("timesfm")

    monkeypatch.setattr(V, "_model", no_ml)
    assert V.run()["status"].startswith("nema podataka")
    assert V.risk_note("BTCUSDT") is None


def test_vol_forecast_note_and_sigma(monkeypatch, tmp_path):
    from app.services import vol_forecast as V

    monkeypatch.setenv("SMARTTRADE_CACHE_DIR", str(tmp_path))
    assert V.sigma_from_quantiles(97.436, 102.564, 100.0) == pytest.approx(0.02, rel=1e-3)
    V._file().parent.mkdir(parents=True, exist_ok=True)
    V._file().write_text(json.dumps({"markets": {"BTCUSDT": {"sigma_24h": 0.021, "ewma_24h": 0.018, "price": 1}}}))
    note = V.risk_note("BTCUSDT")
    assert note and "±2.1 %" in note and "smjer ne zna" in note
