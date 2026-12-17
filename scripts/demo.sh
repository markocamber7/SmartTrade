#!/usr/bin/env bash
# Demo for a presentation: fills the app with a sample portfolio and runs every worker job once.
# Usage: bash scripts/demo.sh   (with `make up` running; uses API_TOKEN from .env)
set -euo pipefail
cd "$(dirname "$0")/.."
TOKEN=$(grep -E '^API_TOKEN=' .env | cut -d= -f2-)
API=${API:-http://localhost:8000}
H="Authorization: Bearer ${TOKEN}"
echo "== health"; curl -fsS "$API/api/health"; echo
echo "== favorites"; for s in AAPL BTCUSDT XAUUSD; do curl -fsS -X POST -H "$H" "$API/api/favorites/$s" >/dev/null; done
echo "== sample portfolio"
for b in '{"symbol":"VWCE","quantity":20,"avg_price":110}' '{"symbol":"AAPL","quantity":5,"avg_price":170}' \
         '{"symbol":"XAUUSD","quantity":0.5,"avg_price":2300}' '{"symbol":"BTCUSDT","quantity":0.02,"avg_price":60000}'; do
  curl -fsS -X POST -H "$H" -H "Content-Type: application/json" -d "$b" "$API/api/portfolio/positions" >/dev/null
done
curl -fsS -X POST -H "$H" -H "Content-Type: application/json" -d '{"symbol":"VWCE","amount":100,"day_of_month":1}' \
  "$API/api/portfolio/dca" >/dev/null
echo "== run worker jobs once"
docker compose exec -T worker python - <<'PY'
from app.core.db import session_factory
from app.services import market, news, trading, scanner, portfolio
with session_factory()() as db:
    for name, fn in [("quotes", market.refresh_watchlist_candles), ("news", news.refresh_news_and_notify),
                     ("trading", trading.run_live_engine), ("scanner", scanner.run_scanner_and_notify),
                     ("dca", portfolio.send_dca_reminders)]:
        try:
            print(name, str(fn(db))[:200])
        except Exception as exc:
            print(name, "FAILED", exc)
PY
echo "== open http://localhost:8080 (token: API_TOKEN from .env)"
