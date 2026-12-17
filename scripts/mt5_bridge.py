"""SmartTrade MT5 most — SAMO ČITANJE, SAMO DEMO RAČUN.

Pokreće se na Windows računalu na kojem je instaliran i prijavljen MetaTrader 5 terminal (npr. Exness demo).
Čita M1 svijeće i spread za nekoliko simbola i šalje ih SmartTrade serveru (POST /api/mt5/ingest).

Što ovaj program NE radi: ne šalje naloge, ne otvara i ne zatvara pozicije, ne mijenja ništa na računu.
Koristi samo: initialize, account_info, symbols_get, symbol_select, symbol_info, symbol_info_tick, copy_rates_range,
shutdown.
Ako račun nije DEMO, program se odmah zaustavlja.

Postavke (datoteka mt5_bridge.env pokraj ove skripte ili varijable okruženja):
    SMARTTRADE_URL=https://tvoj-server            # adresa SmartTrade servera
    MT5_INGEST_TOKEN=...                           # isti tajni niz kao MT5_INGEST_TOKEN u .env na serveru
    MT5_SYMBOLS=auto                               # auto = sam nađe nazive; ili EURUSD=EURUSD.pro,US500=SPX500
    MT5_SERVER_UTC_OFFSET=auto                     # auto = izračuna iz zadnjeg ticka; ili broj sati (server − UTC)
    MT5_BACKFILL_DAYS=180                          # koliko dana povijesti poslati pri prvom pokretanju
    MT5_TERMINAL_PATH=                             # opcionalno: putanja do terminal64.exe

Pokretanje:  py -m pip install MetaTrader5 requests   pa   py mt5_bridge.py
Zaporka MT5 računa ne treba ovoj skripti: terminal mora već biti prijavljen na demo račun.
"""

from __future__ import annotations

import json
import os
import sys
import time
from datetime import UTC, datetime, timedelta
from pathlib import Path

CHUNK = 5000
# SmartTrade simbol → mogući početci naziva kod brokera (OANDA, IC Markets, Pepperstone, Exness, FTMO…)
ALIASES = {
    "EURUSD": ["EURUSD"], "GBPUSD": ["GBPUSD"], "USDJPY": ["USDJPY"], "AUDUSD": ["AUDUSD"], "NZDUSD": ["NZDUSD"],
    "USDCAD": ["USDCAD"], "USDCHF": ["USDCHF"], "XAUUSD": ["XAUUSD", "GOLD"], "XAGUSD": ["XAGUSD", "SILVER"],
    "USOIL": ["USOIL", "WTI", "XTIUSD", "USCRUDE", "CL"],
    "US500": ["US500", "SPX500", "SP500", "USSPX500", "US500CASH"],
    "US100": ["US100", "NAS100", "USTEC", "NDX100", "USTECH"],
    "US30": ["US30", "DJ30", "WS30", "DOW30", "USA30"], "DE40": ["DE40", "GER40", "DAX40", "DE30", "GER30"],
    "UK100": ["UK100", "FTSE100"], "JP225": ["JP225", "JPN225", "NIKKEI225", "JAP225"],
}  # fmt: skip
POLL_S = 60
STATE = Path(__file__).with_name("mt5_bridge_state.json")


def load_env() -> dict[str, str]:
    env = dict(os.environ)
    f = Path(__file__).with_name("mt5_bridge.env")
    if f.exists():
        for line in f.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                k, v = line.split("=", 1)
                env.setdefault(k.strip(), v.strip())
    return env


def parse_symbols(raw: str) -> dict[str, str]:
    out = {}
    for part in raw.split(","):
        if "=" in part:
            ours, broker = part.split("=", 1)
            out[ours.strip().upper()] = broker.strip()
        elif part.strip():
            out[part.strip().upper()] = part.strip()
    return out


def _norm(name: str) -> str:
    return "".join(ch for ch in name.upper() if ch.isalnum())


def auto_symbols(names: list[str]) -> dict[str, str]:
    """Pick the broker's name for each SmartTrade symbol: exact alias first, then the shortest name starting with it."""
    out: dict[str, str] = {}
    for ours, aliases in ALIASES.items():
        best = None
        for alias in aliases:
            hits = [n for n in names if _norm(n) == alias] or [n for n in names if _norm(n).startswith(alias)]
            if hits:
                best = min(hits, key=len)
                break
        if best:
            out[ours] = best
    return out


def server_offset_hours(tick_time: int, now: float) -> float | None:
    """Broker server time − UTC in whole hours, from a fresh tick (None if the tick is older than ~10 minutes)."""
    diff = tick_time - now
    h = round(diff / 3600)
    return float(h) if abs(diff - h * 3600) <= 600 and abs(h) <= 14 else None


def bars_payload(rates) -> list[dict]:  # noqa: ANN001 — numpy structured array from MetaTrader5
    return [
        {
            "t": int(r["time"]),
            "o": float(r["open"]),
            "h": float(r["high"]),
            "l": float(r["low"]),
            "c": float(r["close"]),
            "v": float(r["tick_volume"]),
            "spread": int(r["spread"]),
        }
        for r in rates
    ]


def main() -> int:
    import MetaTrader5 as mt5  # noqa: N813 — official package name
    import requests

    env = load_env()
    url = env.get("SMARTTRADE_URL", "").rstrip("/")
    token = env.get("MT5_INGEST_TOKEN", "")
    raw_symbols = env.get("MT5_SYMBOLS", "auto").strip()
    raw_offset = env.get("MT5_SERVER_UTC_OFFSET", "auto").strip().lower()
    offset = 0.0 if raw_offset == "auto" else float(raw_offset)
    backfill = int(env.get("MT5_BACKFILL_DAYS", "180"))
    if not url or not token:
        print("Postavi SMARTTRADE_URL i MT5_INGEST_TOKEN u mt5_bridge.env")
        return 2

    path = env.get("MT5_TERMINAL_PATH") or None
    if not (mt5.initialize(path) if path else mt5.initialize()):
        print("MT5 terminal nije dostupan:", mt5.last_error())
        return 2
    try:
        acc = mt5.account_info()
        if acc is None or acc.trade_mode != mt5.ACCOUNT_TRADE_MODE_DEMO:
            print("STOP: terminal nije prijavljen na DEMO račun. Most radi samo s demo računom.")
            return 3
        account = {"server": acc.server, "demo": True}
        if raw_symbols.lower() == "auto":
            symbols = auto_symbols([x.name for x in (mt5.symbols_get() or [])])
        else:
            symbols = parse_symbols(raw_symbols)
        if not symbols:
            print("Nisam našao nijedan simbol. Upiši ih ručno u MT5_SYMBOLS (npr. EURUSD=EURUSD.pro).")
            return 2
        state = json.loads(STATE.read_text()) if STATE.exists() else {}
        print(f"Spojeno na demo račun ({acc.server}). Samo čitanje.")
        for ours, broker in symbols.items():
            print(f"  {ours:7s} ← {broker}")
        while True:
            if raw_offset == "auto":
                for broker in symbols.values():
                    tick = mt5.symbol_info_tick(broker) if mt5.symbol_select(broker, True) else None
                    found = server_offset_hours(int(tick.time), time.time()) if tick else None
                    if found is not None:
                        if found != offset:
                            print(f"Vrijeme servera brokera: UTC{found:+.0f}")
                        offset = found
                        break
            for ours, broker in symbols.items():
                if not mt5.symbol_select(broker, True):
                    print(f"{broker}: simbol ne postoji kod brokera — preskačem")
                    continue
                info = mt5.symbol_info(broker)
                last = state.get(ours)
                start = datetime.fromtimestamp(last + 60, UTC) if last else datetime.now(UTC) - timedelta(days=backfill)
                rates = mt5.copy_rates_range(broker, mt5.TIMEFRAME_M1, start, datetime.now(UTC) + timedelta(days=1))
                if rates is None or len(rates) == 0:
                    continue
                rates = rates[:-1]  # last bar is still forming
                for i in range(0, len(rates), CHUNK):
                    part = rates[i : i + CHUNK]
                    body = {
                        "symbol": ours,
                        "broker_symbol": broker,
                        "account": account,
                        "point": info.point,
                        "digits": info.digits,
                        "server_utc_offset_hours": offset,
                        "bars": bars_payload(part),
                    }
                    r = requests.post(f"{url}/api/mt5/ingest", json=body, headers={"X-Ingest-Token": token}, timeout=60)
                    if r.status_code != 200:
                        print(f"{ours}: server odbio ({r.status_code}): {r.text[:200]}")
                        break
                    state[ours] = int(part[-1]["time"])
                    STATE.write_text(json.dumps(state))
                    print(f"{ours}: poslano {len(part)} svijeća, novih {r.json().get('new')}")
            time.sleep(POLL_S)
    except KeyboardInterrupt:
        return 0
    finally:
        mt5.shutdown()


if __name__ == "__main__":
    sys.exit(main())
