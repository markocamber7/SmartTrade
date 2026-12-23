"""Time-based split (fixed before any experiment, docs/PLAN.md) and the one-time test-year vault."""

from __future__ import annotations

import json
from datetime import UTC, datetime
from pathlib import Path

import pandas as pd

TRAIN = (pd.Timestamp("2022-01-01", tz="UTC"), pd.Timestamp("2024-01-01", tz="UTC"))
VAL = (pd.Timestamp("2024-01-01", tz="UTC"), pd.Timestamp("2025-01-01", tz="UTC"))
TEST = (pd.Timestamp("2025-01-01", tz="UTC"), pd.Timestamp("2026-01-01", tz="UTC"))
SEARCH_YEARS = [2022, 2023, 2024]
TEST_YEARS = [2024, 2025]  # 2024 only as indicator warm-up; trades are counted from 2025-01-01

OUTPUT = Path(__file__).resolve().parent / "output"
VAULT_FILE = OUTPUT / "test_unsealed.json"


class VaultError(RuntimeError):
    pass


def period_of(ts_seconds: int) -> str:
    ts = pd.Timestamp(ts_seconds, unit="s", tz="UTC")
    for name, (a, b) in (("train", TRAIN), ("val", VAL), ("test", TEST)):
        if a <= ts < b:
            return name
    return "other"


def test_is_unsealed() -> bool:
    return VAULT_FILE.exists()


def unseal_test(candidates: list[str], reason: str) -> None:
    """Record the single permitted opening of the test year. Raises if it was opened before."""
    if VAULT_FILE.exists():
        raise VaultError(
            f"Test godina je već otvorena ({VAULT_FILE.read_text()[:200]}). Ponovno otvaranje nije dopušteno."
        )
    if not 1 <= len(candidates) <= 3:
        raise VaultError("Test se otvara za 1–3 kandidata.")
    OUTPUT.mkdir(parents=True, exist_ok=True)
    VAULT_FILE.write_text(
        json.dumps({"opened_at": datetime.now(UTC).isoformat(), "candidates": candidates, "reason": reason}, indent=2)
    )
