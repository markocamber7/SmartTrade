#!/usr/bin/env bash
# Builds frontend/public/demo/snapshot.json: what a visitor without login sees (DEMO, synthetic prices only).
# The backend runs with DATA_MODE=demo, a throw-away sqlite file and NO network, so no live or licensed data gets in.
# Usage: bash scripts/demo_snapshot/make_snapshot.sh   (needs backend/.venv, frontend/node_modules, Playwright)
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
WORK="$(mktemp -d)"
trap 'kill $(jobs -p) 2>/dev/null || true; rm -rf "$WORK"' EXIT
NO_NET=http://127.0.0.1:9
cd "$ROOT/backend"
env -i PATH="$PATH" HOME="$HOME" PYTHONPATH=. DATA_MODE=demo DATABASE_URL="sqlite:///$WORK/demo.db" \
  REDIS_URL=redis://127.0.0.1:1/0 API_TOKEN=demo-snapshot-token USER_DISPLAY_NAME=Gost ENABLE_BINANCE=false \
  ENABLE_RSS=false SMARTTRADE_CACHE_DIR="$WORK/cache" HTTP_PROXY=$NO_NET HTTPS_PROXY=$NO_NET http_proxy=$NO_NET \
  https_proxy=$NO_NET NO_PROXY=127.0.0.1,localhost DEMO_SERVE_PORT=8765 \
  .venv/bin/python "$ROOT/scripts/demo_snapshot/build_db.py" > "$WORK/backend.log" 2>&1 &
until curl -fsS http://127.0.0.1:8765/api/health >/dev/null 2>&1; do sleep 2; done
cd "$ROOT/frontend"
VITE_PROXY_TARGET=http://127.0.0.1:8765 VITE_API_TOKEN=demo-snapshot-token \
  npx vite --port 4199 --strictPort --host 127.0.0.1 > "$WORK/vite.log" 2>&1 &
until curl -fsS http://127.0.0.1:4199 >/dev/null 2>&1; do sleep 1; done
node "$ROOT/scripts/demo_snapshot/crawl.cjs" http://127.0.0.1:4199 "$WORK/raw.json"
python3 "$ROOT/scripts/demo_snapshot/clean.py" "$WORK/raw.json" "$ROOT/frontend/public/demo/snapshot.json"
