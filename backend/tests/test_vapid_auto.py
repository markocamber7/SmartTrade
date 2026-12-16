"""Server makes its own Web Push keys once (shared cache volume), so no manual `gen_vapid` step is needed."""

from __future__ import annotations

import json

from app.services import vapid


def test_no_cache_dir_no_keys(monkeypatch):
    monkeypatch.delenv("SMARTTRADE_CACHE_DIR", raising=False)
    assert vapid.keys() == ("", "")
    assert not vapid.ready()


def test_generated_once_and_reused(monkeypatch, tmp_path):
    vapid._auto.cache_clear()
    monkeypatch.setenv("SMARTTRADE_CACHE_DIR", str(tmp_path))
    pub, priv = vapid.keys()
    assert pub and priv and vapid.ready()
    stored = json.loads((tmp_path / "vapid.json").read_text())
    assert stored == {"public": pub, "private": priv}
    assert (tmp_path / "vapid.json").stat().st_mode & 0o077 == 0
    vapid._auto.cache_clear()  # e.g. the worker process: same pair from the file
    assert vapid.keys() == (pub, priv)
    assert not list(tmp_path.glob("*.tmp"))
    vapid._auto.cache_clear()


def test_env_keys_win(monkeypatch, tmp_path):
    from app.core.config import get_settings

    monkeypatch.setenv("SMARTTRADE_CACHE_DIR", str(tmp_path))
    s = get_settings()
    monkeypatch.setattr(s, "vapid_public_key", "PUB")
    monkeypatch.setattr(s, "vapid_private_key", "PRIV")
    assert vapid.keys() == ("PUB", "PRIV")
    assert not (tmp_path / "vapid.json").exists()
