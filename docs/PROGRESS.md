# Napredak

Bilješka nakon svake faze. Ako se sesija prekine, nastavlja se odavde.

## M0 — temelji ✅
- Monorepo: `backend/` (FastAPI, SQLAlchemy 2, Alembic, arq worker), `frontend/` (React + Vite + TS PWA), `docs/`, `scripts/`.
- `docker-compose.yml`: db (TimescaleDB pg16), redis, api, worker, web (nginx s proxyjem na `/api`).
- Alembic početna migracija; `candles` postaje Timescale hypertable kad je ekstenzija dostupna.
- Health check `/api/health` (db + redis), token autentikacija (`/api/me`), CORS, rate-limit.
- PWA kostur: manifest, ikone, service worker (cache ljuske + push), 5 ekrana s donjom navigacijom.
- CI: ruff, ruff format, mypy, alembic na TimescaleDB, pytest; ESLint, tsc, vitest, build.
- Provjereno: `make up` digne svih 5 servisa (api healthy, hypertable postoji), `pytest` zelen, frontend lint/typecheck/build zeleni.

## M1 — podaci i Pregled ✅
- `MarketDataProvider` sučelje + adapteri: Binance, Twelve Data, OANDA (bid, samo zatvorene svijeće), Demo.
- Svijeće u `candles` (hypertable), upsert, worker posao `refresh_quotes` svakih 5 min.
- API: `/api/watchlist`, `/api/instruments/{s}`, `/api/candles/{s}`, `/api/favorites` (na serveru), `/api/sources`.
- Ocjena rizika s objašnjenjem po faktoru (`app/services/risk.py`).
- UI: Pregled (filtri, zvjezdica, rizik, sparkline, DEMO oznake), Detalji (graf svijeća, objašnjenje rizika), Postavke.
- Provjereno: testovi (mock HTTP) pokazuju "nema podataka" kad izvor padne; u ovom okruženju Binance je blokiran
  pa kripto stvarno prikazuje "nema podataka", a ostalo DEMO PODACI.

## M2 — Obavijesti ✅ (push na telefonu čeka korake iz BLOCKERS B2)
- `NewsProvider` adapteri: RSS (Fed/ECB/BoE), Forex Factory kalendar, Finnhub, Demo.
- Deduplikacija (točna + Jaccard), klasifikacija, označavanje simbola, relevantnost za favorite.
- `notifier.notify()` — jedina točka za sve push obavijesti (vijesti, trading, skener, DCA): dedup, tihi sati,
  limit po satu, Web Push (VAPID, pywebpush), brisanje isteklih pretplata (404/410).
- UI: ekran Obavijesti s filtrima i dnevnikom; Postavke: uključivanje pusha, test, tihi sati, limit.
- Testovi: dedup, relevantnost, limit po satu, tihi sati, duplikati, stvarna pywebpush enkripcija (presretnut samo HTTP POST).
- U ovom okruženju RSS i kalendar su blokirani mrežom → ekran pošteno prikazuje "Nema vijesti".

## M3 — backtest laboratorij ✅
- `engine/data.py` (HistData EST→UTC, resampling, trading dan 17:00 NY), `engine/simulator.py` (konzervativna pravila),
  `engine/features.py`, `engine/strategies/` (14 obitelji + 2 u krugu 2), `engine/stats.py` (bootstrap, BH-FDR),
  `engine/live.py` (isti kod, bar-po-bar), `lab/` (podjela, trezor test godine, random walk, CLI `python -m lab.run`).
- Testovi: 14 testova simulatora na ručnim svijećama (TP, SL, oboje u svijeći, svijeća ulaza, gap, BE, short=zrcalo,
  troškovi, limit/istek/poništenje, kraj dana, parcijalni, trailing, jedan po jedan), nul-test na random walku,
  test ponovljivosti live == backtest (3 strategije, stvarni EURUSD podaci).
- Kontrola na random walku (302 konfiguracije, s troškovima i bez): 0 prolaza nakon FDR-a (vidi STRATEGY_REPORT).
