"""Cleans the crawled answers into the public DEMO snapshot: no admin/auth data, the visitor is an anonymous guest."""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path

src, dst = Path(sys.argv[1]), Path(sys.argv[2])
raw: dict = json.loads(src.read_text())
DROP = re.compile(r"^/api/(admin|auth|knowledge|export|mt5|notifications/vapid)")
GUEST = {"id": 0, "name": "Gost", "email": None, "plan": "free", "is_admin": False}

out = {}
for k, v in sorted(raw.items()):
    if DROP.match(k):
        continue
    if k.split("?")[0] == "/api/me" and isinstance(v, dict):
        v = {**v, **GUEST}
    out[k] = v

text = json.dumps(out, ensure_ascii=False, separators=(",", ":"))
assert "demo-snapshot-token" not in text, "token leaked into the snapshot"
dst.parent.mkdir(parents=True, exist_ok=True)
dst.write_text(text)
print(f"{len(out)} odgovora, {len(text) / 1e6:.2f} MB → {dst}")
