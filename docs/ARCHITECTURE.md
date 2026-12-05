# Arhitektura

```
 telefon (PWA) ──HTTPS──> web (nginx: statički React build, /api proxy)
                              │
                              ▼
                     api (FastAPI, uvicorn) ───── db (PostgreSQL + TimescaleDB, Alembic)
                              │                         ▲
                              │                         │
                     worker (arq, cron poslovi) ────────┘
                              │        └── redis (red poslova arq)
                              ▼
          vanjski izvori (adapteri): OANDA · Twelve Data · Binance · Finnhub · RSS · Forex Factory · Anthropic
                              │
                              └── Web Push (VAPID) → FCM / Apple / Mozilla push servisi → telefon
```

## Backend (`backend/`)
| Mapa | Sadržaj |
|---|---|
| `app/core` | postavke (`.env`), baza, token autentikacija, rate-limit |
| `app/models` | SQLAlchemy 2 modeli (shema za više korisnika) |
| `app/api` | REST: `health`, `me`, `watchlist/instruments/candles/favorites/sources`, `news`, `push/*`, `notifications/log`, `trading/*`, `investments`, `portfolio/*` |
| `app/services/providers` | adapteri iza `MarketDataProvider`, `NewsProvider`, `FundamentalsProvider` (+ demo) |
| `app/services` | `market` (svijeće, watchlist), `risk`, `news` (dedup, relevantnost), `notifier` (jedina točka za push), `trading`, `scanner`, `ai`, `portfolio` |
| `app/workers/worker.py` | arq cron: cijene 5 min, vijesti 10 min, trading 5 min, skener 1 h, DCA dnevno |
| `engine/` | **jedan kod za backtest i live**: `data` (HistData, resampling, 17:00 NY trading dan), `features`, `strategies/` (obitelji, registry), `simulator`, `live`, `stats`, `costs` |
| `lab/` | protokol: `splits` (train/val/test + trezor), `experiments` (predregistrirane mreže), `randomwalk`, `run` (CLI), `report` |
| `tests/` | pytest: simulator, nul-test, ponovljivost live == backtest, API, push, dedup, AI, skener, portfelj |

## Tok signala (Trading)
1. Worker dohvaća zatvorene M5 svijeće (OANDA/Twelve Data, inače demo) → `m5_context` gradi M15/H1/H4/D iz M5.
2. `generate_signals(ctx, cfg)` (isti kod kao u labu) → `simulate()` → stanje svakog signala (`run_signal`).
3. `live_state` daje faze prije naloga (zona dodirnuta, sweep čeka CISD).
4. Promjene faza se spremaju u `trade_signals` i šalju kroz `notifier.notify` (dedup, tihi sati, limit/h).

## Načela
- Sve u UTC; Zagreb/New York samo na rubovima. Viši timeframe se koristi tek kad je svijeća zatvorena.
- Bez izvora → "nema podataka"; bez ključa → jasno označeni DEMO. Demo svijeće se ne spremaju u bazu.
- Nema izvršavanja naloga ni spajanja na brokera (OANDA se koristi samo za čitanje cijena).
- Tajne samo u `.env` (u `.gitignore`); u bazi je samo hash tokena.

## Frontend (`frontend/`)
React 18 + Vite + TypeScript, TanStack Query, React Router, TradingView Lightweight Charts 4. PWA: `public/manifest.webmanifest`,
`public/sw.js` (cache ljuske, nikad API; push i klik na obavijest). Ekrani: Pregled (+ detalji), Obavijesti, Ulaganja,
Trading, Portfelj, Postavke. Tema i boje iz zadatka (`src/styles.css`).
