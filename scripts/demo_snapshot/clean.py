"""Cleans the crawled answers into the public DEMO snapshot: no admin/auth data, the visitor is an anonymous guest."""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path

src, dst = Path(sys.argv[1]), Path(sys.argv[2])
raw: dict = json.loads(src.read_text())
DROP = re.compile(r"^/api/(admin|auth|knowledge|export|mt5|notifications/vapid)")


def _ohlc(o) -> bool:  # noqa: ANN001
    """Does the answer carry price candles (open/close rows)?"""
    if isinstance(o, list):
        if o and isinstance(o[0], dict) and {"open", "close"} <= set(o[0]):
            return True
        return any(_ohlc(v) for v in o[:20])
    if isinstance(o, dict):
        return any(_ohlc(v) for v in o.values())
    return False


GUEST = {"id": 0, "name": "Gost", "email": None, "plan": "free", "is_admin": False}

out = {}
for k, v in sorted(raw.items()):
    if DROP.match(k) or "source=histdata" in k:
        continue
    # only synthetic DEMO candles may be published (HistData / broker / exchange prices are licensed)
    if _ohlc(v) and not (isinstance(v, dict) and v.get("is_demo") is True):
        print(f"izbačeno (stvarne cijene): {k}", file=sys.stderr)
        continue
    if k.split("?")[0] == "/api/me" and isinstance(v, dict):
        v = {**v, **GUEST}
    out[k] = v

text = json.dumps(out, ensure_ascii=False, separators=(",", ":"))
assert "demo-snapshot-token" not in text, "token leaked into the snapshot"
dst.parent.mkdir(parents=True, exist_ok=True)
dst.write_text(text)
print(f"{len(out)} odgovora, {len(text) / 1e6:.2f} MB → {dst}")
