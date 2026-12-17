"""Round 37C passed: TimesFM's 24 h quantile spread ranks future crypto volatility better than EWMA.

Used only as information for the risk manager (expected 24 h move → stop distance and size). It says nothing about
direction (37B: TimesFM direction 48 %, does not pass). Needs the optional ML extras (Docker build arg WITH_ML=1:
torch CPU + timesfm, ~1 GB). Without them the app shows "nema podataka" — never an invented number.
"""

from __future__ import annotations

import json
import math
from datetime import UTC, datetime
from typing import Any

import httpx
import numpy as np

from app.services.forward import out_dir

SYMBOLS = ["BTCUSDT", "ETHUSDT", "SOLUSDT"]
CTX, H = 512, 24
_MODEL: Any = None


def _file():  # noqa: ANN202
    return out_dir() / "vol_forecast.json"


def sigma_from_quantiles(q10: float, q90: float, price: float) -> float:
    """24 h volatility (fraction) implied by the 10–90 % forecast band (normal: q90 − q10 = 2·1.2816·σ)."""
    return (q90 - q10) / (2 * 1.2816 * price)


def ewma_sigma(closes: np.ndarray, lam: float = 0.94) -> float:
    lr = np.diff(np.log(closes))
    v = float(np.var(lr[:100]))
    for x in lr[100:]:
        v = lam * v + (1 - lam) * x * x
    return math.sqrt(v * H)


def _model():  # noqa: ANN202
    global _MODEL
    if _MODEL is None:
        import timesfm  # optional dependency

        m = timesfm.TimesFM_2p5_200M_torch.from_pretrained("google/timesfm-2.5-200m-pytorch")
        m.compile(
            timesfm.ForecastConfig(
                max_context=CTX,
                max_horizon=128,
                normalize_inputs=True,
                use_continuous_quantile_head=True,
                fix_quantile_crossing=True,
            )
        )
        _MODEL = m
    return _MODEL


def _closes(sym: str) -> np.ndarray:
    with httpx.Client(timeout=30, headers={"User-Agent": "SmartTrade/0.1"}) as c:
        r = c.get(
            "https://data-api.binance.vision/api/v3/klines", params={"symbol": sym, "interval": "1h", "limit": CTX + 1}
        )
        r.raise_for_status()
        rows = r.json()
    now_ms = datetime.now(UTC).timestamp() * 1000
    return np.array([float(k[4]) for k in rows if k[6] < now_ms][-CTX:])


def run(db: Any = None) -> dict:
    out: dict[str, Any] = {"updated_at": datetime.now(UTC).isoformat(), "markets": {}}
    try:
        m = _model()
    except ImportError:
        out["status"] = "nema podataka: ML paket nije instaliran (docker build s WITH_ML=1)"
        m = None
    if m is not None:
        out["status"] = "ok"
        for sym in SYMBOLS:
            try:
                c = _closes(sym)
                _, q = m.forecast(horizon=H, inputs=[c.astype(np.float32)])
                q10, q90 = float(q[0, H - 1, 1]), float(q[0, H - 1, 9])
                p = float(c[-1])
                out["markets"][sym] = {
                    "price": p,
                    "sigma_24h": sigma_from_quantiles(q10, q90, p),
                    "ewma_24h": ewma_sigma(c),
                    "band": [q10, q90],
                }
            except (httpx.HTTPError, ValueError, IndexError) as exc:
                out["markets"][sym] = {"error": f"nema podataka: {exc}"[:120]}
    f = _file()
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_text(json.dumps(out))
    return {"status": out["status"], "n": len(out["markets"])}


def latest(symbol: str) -> dict | None:
    f = _file()
    if not f.exists():
        return None
    d = json.loads(f.read_text())
    m = d.get("markets", {}).get(symbol)
    return m if m and "sigma_24h" in m else None


def risk_note(symbol: str) -> str | None:
    m = latest(symbol)
    if not m:
        return None
    return (
        f"TimesFM očekivani 24 h pomak ±{m['sigma_24h'] * 100:.1f} % (EWMA ±{m['ewma_24h'] * 100:.1f} %; "
        "krug 37: bolje rangira volatilnost, smjer ne zna) — širi stop znači manju poziciju."
    )
