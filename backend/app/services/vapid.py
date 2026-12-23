"""Web Push (VAPID) keys without a manual step.

Keys from .env (VAPID_PUBLIC_KEY / VAPID_PRIVATE_KEY) win. Without them the server makes a key pair once and keeps
it in the shared cache volume (SMARTTRADE_CACHE_DIR/vapid.json), so the API and the worker use the same pair and it
survives rebuilds. Outside Docker (no cache dir) nothing is generated and push stays off, as before.
"""

from __future__ import annotations

import base64
import json
import os
from functools import lru_cache
from pathlib import Path

from app.core.config import get_settings


def _b64url(b: bytes) -> str:
    return base64.urlsafe_b64encode(b).rstrip(b"=").decode()


def generate() -> tuple[str, str]:
    from cryptography.hazmat.primitives import serialization
    from cryptography.hazmat.primitives.asymmetric import ec

    key = ec.generate_private_key(ec.SECP256R1())
    priv = key.private_numbers().private_value.to_bytes(32, "big")
    pub = key.public_key().public_bytes(serialization.Encoding.X962, serialization.PublicFormat.UncompressedPoint)
    return _b64url(pub), _b64url(priv)


def _stored(cache_dir: str) -> tuple[str, str] | None:
    path = Path(cache_dir) / "vapid.json"
    if not path.exists():
        path.parent.mkdir(parents=True, exist_ok=True)
        pub, priv = generate()
        tmp = path.with_name(f"vapid.{os.getpid()}.tmp")
        tmp.write_text(json.dumps({"public": pub, "private": priv}))
        os.chmod(tmp, 0o600)
        try:
            os.link(tmp, path)  # atomic: if the API and the worker race, the first pair wins
        except FileExistsError:
            pass
        finally:
            tmp.unlink(missing_ok=True)
    try:
        d = json.loads(path.read_text())
        return d["public"], d["private"]
    except (OSError, ValueError, KeyError):
        return None


@lru_cache
def _auto(cache_dir: str) -> tuple[str, str] | None:
    return _stored(cache_dir)


def keys() -> tuple[str, str]:
    """→ (public, private); empty strings when push cannot work."""
    s = get_settings()
    if s.vapid_public_key and s.vapid_private_key:
        return s.vapid_public_key, s.vapid_private_key
    cache = os.environ.get("SMARTTRADE_CACHE_DIR", "")
    if not cache:
        return "", ""
    try:
        return _auto(cache) or ("", "")
    except OSError:
        return "", ""


def ready() -> bool:
    return all(keys())
