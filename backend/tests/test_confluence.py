"""Round 32: the confluence rule (another model, same direction, last 60 min, killzone, one per hour)."""

import pandas as pd

from lab.confluence import confluence


def T(s: str) -> int:
    return int(pd.Timestamp(s, tz="Europe/Zagreb").timestamp())


def test_needs_another_model_same_direction_in_window():
    pm = {
        "a": [(T("2024-03-05 09:00"), 1, None)],  # not filled, but still counts as agreement
        "b": [(T("2024-03-05 09:40"), 1, 2.0)],
        "c": [(T("2024-03-05 09:45"), -1, -1.0)],  # opposite direction, alone
    }
    out = confluence(pm)
    assert [(x["model"], x["with"], x["r"]) for x in out] == [("b", ["a"], 2.0)]


def test_window_killzone_and_one_per_hour():
    far = {"a": [(T("2024-03-05 08:00"), 1, 1.0)], "b": [(T("2024-03-05 09:30"), 1, 1.0)]}  # 90 min apart
    assert confluence(far) == []
    outside = {"a": [(T("2024-03-05 11:50"), 1, 1.0)], "b": [(T("2024-03-05 12:00"), 1, 1.0)]}  # 12:00 not in KZ
    assert confluence(outside) == []
    many = {
        "a": [(T("2024-03-05 14:05"), 1, 1.0)],
        "b": [(T("2024-03-05 14:10"), 1, -1.0)],
        "c": [(T("2024-03-05 14:20"), 1, 3.0)],
    }
    out = confluence(many)
    assert len(out) == 1 and out[0]["model"] == "b"
