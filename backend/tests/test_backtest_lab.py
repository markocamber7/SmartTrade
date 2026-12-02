import math

import pytest

from app.services import backtest_lab as BL


def test_to_config_maps_exit_and_validates():
    cfg = BL.to_config("ict_marko_v31", {"tf": "M15", "izlaz": "RR 1:2"})
    assert cfg.params["exit"] == "rr2" and cfg.params["tp"] == "fixed" and cfg.params["be"] is False
    cfg2 = BL.to_config("ict_marko_v31", {"izlaz": "prvi liquidity"})
    assert cfg2.params["exit"] == "htf_liq" and cfg2.params["tp"] == "first"
    assert BL.to_config("orb2", {"izlaz": "kraj sesije"}).params["exit"] == "time"
    with pytest.raises(ValueError):
        BL.to_config("ict_marko_v31", {"tf": "H1"})


def test_match_window_and_direction():
    sigs = {"EURUSD": [(1000, 1), (50_000, -1)]}
    trades = [
        {"symbol": "EURUSD", "direction": "long", "time": 1000 + 3600},
        {"symbol": "EURUSD", "direction": "long", "time": 50_000},
        {"symbol": "GBPUSD", "direction": "long", "time": 1000},
    ]
    assert BL._match(sigs, trades) == [True, False, False]


def test_summarize_features():
    rows = [
        {
            "bias": {"W": True, "D": True, "H4": False, "H1": None},
            "htf_zone": "H4",
            "sweep": True,
            "cisd": True,
            "zg_hour": 10.0,
            "rr": 2.0,
            "stop_pips": 10,
        },
        {
            "bias": {"W": False, "D": True, "H4": True, "H1": True},
            "htf_zone": None,
            "sweep": False,
            "cisd": False,
            "zg_hour": 17.0,
            "rr": 3.0,
            "stop_pips": 20,
        },
    ]
    s = BL.summarize_features(rows)
    assert s["n"] == 2 and s["bias_D"] == 1.0 and s["bias_W"] == 0.5 and s["htf_zone"] == 0.5
    assert s["zones"]["H4"] == 1 and s["in_9_16"] == 0.5 and s["rr_median"] == 2.5


def test_clean_makes_json_safe():
    out = BL.clean({"a": float("nan"), "b": [1.0, float("inf")], "c": {"d": 2}})
    assert out == {"a": None, "b": [1.0, None], "c": {"d": 2}}
    assert not any(isinstance(v, float) and math.isnan(v) for v in out.values() if isinstance(v, float))
