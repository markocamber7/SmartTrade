#!/usr/bin/env bash
# Builds frontend/public/demo/snapshot.json: what a visitor without login sees (DEMO, synthetic prices only).
# The backend runs with DATA_MODE=demo, a throw-away sqlite file + redis and NO network, so no live or licensed data
# gets in. Usage: bash scripts/demo_snapshot/make_snapshot.sh
# (needs backend/.venv, frontend/node_modules, Playwright and redis-server)
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
# DEMO_WORK=<dir> keeps the database and logs there (and reuses an existing database)
WORK="${DEMO_WORK:-$(mktemp -d)}"
mkdir -p "$WORK"
trap 'kill $(jobs -p) 2>/dev/null || true; [ -n "${DEMO_WORK:-}" ] || rm -rf "$WORK"' EXIT
NO_NET=http://127.0.0.1:9
redis-server --port 6391 --save '' --appendonly no --bind 127.0.0.1 > "$WORK/redis.log" 2>&1 &
ENV=(env -i PATH="$PATH" HOME="$HOME" PYTHONPATH=. DATA_MODE=demo DATABASE_URL="sqlite:///$WORK/demo.db"
  REDIS_URL=redis://127.0.0.1:6391/0 API_TOKEN=demo-snapshot-token USER_DISPLAY_NAME=Gost ENABLE_BINANCE=false
  ENABLE_RSS=false SMARTTRADE_CACHE_DIR="$WORK/cache" HTTP_PROXY=$NO_NET HTTPS_PROXY=$NO_NET http_proxy=$NO_NET
  https_proxy=$NO_NET NO_PROXY=127.0.0.1,localhost PYTHONFAULTHANDLER=1)
cd "$ROOT/backend"
[ -f "$WORK/demo.db" ] || "${ENV[@]}" .venv/bin/python "$ROOT/scripts/demo_snapshot/build_db.py"
if [ -n "$(git -C "$ROOT" status --porcelain -- backend/lab forward)" ]; then
  echo "Demo poslovi su promijenili datoteke u repozitoriju; vraćam ih i prekidam." >&2
  git -C "$ROOT" checkout -- backend/lab forward
  exit 1
fi
"${ENV[@]}" .venv/bin/uvicorn app.main:app --host 127.0.0.1 --port 8765 --log-level warning > "$WORK/api.log" 2>&1 &
until curl -fsS http://127.0.0.1:8765/api/health >/dev/null 2>&1; do sleep 1; done
cd "$ROOT/frontend"
VITE_PROXY_TARGET=http://127.0.0.1:8765 VITE_API_TOKEN=demo-snapshot-token \
  npx vite --port 4199 --strictPort --host 127.0.0.1 > "$WORK/vite.log" 2>&1 &
until curl -fsS http://127.0.0.1:4199 >/dev/null 2>&1; do sleep 1; done
node "$ROOT/scripts/demo_snapshot/crawl.cjs" http://127.0.0.1:4199 "$WORK/raw.json"
python3 "$ROOT/scripts/demo_snapshot/clean.py" "$WORK/raw.json" "$ROOT/frontend/public/demo/snapshot.json"
