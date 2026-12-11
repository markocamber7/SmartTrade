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

## M4 — traženje strategije ✅ (negativan rezultat)
- 3 predregistrirana kruga, 422 konfiguracije (302 + 80 + 40), BH-FDR kumulativno.
- Stvarni podaci: 0 prolaza osnovnog kriterija, 0 nakon FDR-a. Random walk bez troškova: 27 naivnih / 0 FDR;
  s troškovima: 1 / 0.
- Test 2025 otvoren jednom (deskriptivno): ICT_USER −0,16 R (n = 120), tsmom +0,01 R i −0,03 R — nijedna ne prolazi.
- `docs/STRATEGY_REPORT.md` napisan; `backend/lab/output/shipped_strategy.json` (+ `shipped_trades.json`) =
  Markova ICT strategija, `validated=false` → u aplikaciji **NEPOTVRĐENO** sa statistikom.
- Ispravljene greške nađene usput (sve dokumentirane u EXPERIMENTS.md): `stop_atr` nije bio primijenjen (krug 2 ponovljen),
  `max_hold=0` u simulatoru (nađeno prije kruga 3), generator random walka (diskretizacija).

## M5 — Trading modul ✅
- `app/services/trading.py`: worker posao svakih 5 min dohvaća M5 svijeće (OANDA → Twelve Data → demo), gradi
  HTF iz M5 i poziva **isti** `generate_signals` + `simulate/run_signal` kao laboratorij. Fazni alarmi:
  zona dodirnuta → sweep/okidač → nalog spreman (entry/SL/TP/RR) → ulaz → zatvoreno, s dedupom po fazi.
  Push nosi "NEPOTVRĐENO", DEMO oznaku i backtest statistiku.
- API `/api/trading/{overview,live/{s},signals,history,history/{i}/chart}`.
- UI: kartica strategije (NEPOTVRĐENO + tablica train/val/test), live graf sa zonama, razinama i markerima,
  povijest live signala, 429 stvarnih backtest tradeova (HistData) s grafom svakog tradea.
- Test ponovljivosti (`tests/test_reproducibility.py`): live engine bar-po-bar == backtest (3 strategije).

## M6 — Ulaganja ✅
- `FundamentalsProvider` (Finnhub basic financials; demo), fundamentalni rezultat (P/E, rast prihoda, neto marža,
  ROE, dug/kapital) i tehnički rezultat (SMA50/200, povrat 3 mj., RSI14, udaljenost od 52-tj. maksimuma).
- KUPNJA/DRŽI/PRODAJA s tri reda (fundamentalno, tehnički, poklapanje), "velika vijest" na vrhu, izvori po kartici.
- `app/services/ai.py`: Claude dobiva samo strukturirani JSON, sustavni prompt traži "Činjenice:"/"Procjena:" i
  "nema podataka"; cache po hashu ulaza, dnevni budžet tokena, server-side fallback na odbijanje, deterministički
  sažetak bez AI-a kad nema ključa/budžeta. Push za novi jak kandidat (dedup po danu).

## M7 — Portfelj i rizik ✅
- Ručne pozicije (CRUD, validacija), alokacija po klasi (donut), ukupni rizik (volatilnost portfelja 30 d, najveći pad
  12 mj., koncentracija) s objašnjenjem i "što bi smanjilo rizik".
- Rizik po stavci: isti model kao Pregled, ali korelacija se računa s **ostatkom portfelja**.
- DCA podsjetnici (dan u mjesecu, jednom mjesečno po Zagrebu, push; ništa se ne kupuje automatski).
- Migracija `0002_widen_agreement` (Postgres je otkrio prekratak stupac koji SQLite testovi nisu).

## M8 — završnica ✅
- PWA: manifest, ikone, service worker, kartica "Instaliraj aplikaciju" (Android prompt, iOS upute).
- Sigurnost: tajne samo u `.env` (provjereno pretraživanjem repoa), hash tokena u bazi, CORS na popis izvora,
  rate-limit po IP-u, sigurnosna zaglavlja (API i nginx), `APP_ENV=prod` gasi docs i odbija slab/zadani token,
  OANDA samo za čitanje, nema izvršavanja naloga.
- Dokumentacija: README (5 koraka), ARCHITECTURE, DECISIONS, EXPERIMENTS, STRATEGY_REPORT, BLOCKERS, README_ZA_MARKA.
- `scripts/demo.sh`; provjereno: `make up` + demo skripta rade end-to-end (svih 5 servisa, svi poslovi).
- Push na GitHub i PR: nakon što je Marko instalirao Claude GitHub App, grana je pushana i PR otvoren.

## Dodatak — krug 4 (Markova strategija v2) ✅
- DA/NE intervju → nova obitelj `ict_marko` (W/D/H4/H1 FVG zone, tjedne svijeće, sweep + SMT + CISD, limit ulaz,
  HTF likvidnost kao TP), test uzročnosti, statistika uz 1 % rizika, aplikacija isporučuje v2 (NEPOTVRĐENO);
  live servis dohvaća dnevne svijeće za W/D zone i povezuje EURUSD/GBPUSD za SMT.

## Dodatak — Trend modul ✅
- Okruženje: dopušteni `fred.stlouisfed.org` i `data-api.binance.vision` (Stooq odbačen: ima zaštitu protiv botova).
- `engine/trend.py` (TSMOM po MOP 2012), `scripts/fetch_trend_data.py`, `app/services/trend.py` (noćno osvježavanje,
  push na promjenu signala), `/api/trading/trend`, kartica Trend na ekranu Trading, testovi (smjer, bez look-aheada, troškovi).
- Rezultat: in-sample replicira rad (Sharpe 0,71), izvan uzorka 2012+ Sharpe 0,25, p = 0,17 → NEPOTVRĐENO.

## Noćno traženje (krugovi 5–7) ✅
- Krug 5 (FX, 16), krug 6 (kripto + orderflow, 24), krug 7 (16): 0 prolaza; ukupno 482.
- Binance M5 s taker-buy volumenom (`scripts/fetch_crypto_m5.py`), `lab/crypto.py` (log-cijene, troškovi 0,18 %/trade,
  zapečaćen test 2025-01 → 2026-11, otvoren jednom), orderflow obitelji `cvd_div`, `delta_climax`, `cvd_trend`.
- Ispravljene greške: `cvd_div` HTF cilj (cache), `cvd_trend` tražio volumen i za varijantu samo-cijena.
- Novi modul u aplikaciji: Kripto dnevni trend (NEPOTVRĐENO), live s Binance javnih podataka.

## Forward test ✅ (pokrenut 2026-12-01)
- `lab/forward.py` (svaki dan: svježi podaci, isti kod, dnevnik od 2026-12-01; samo zatvorene svijeće), `forward/`
  (dnevnik i izvještaj), GitHub Actions `forward-test.yml` (noćno, commit na granu `forward-test`), worker posao i
  kartica "Forward test" u aplikaciji. Binance adapter vraća samo zatvorene svijeće.

## Druga noć — v3 → v3.3, zlato, kripto univerzum ✅
- `ict_marko_v3` (prioritet zone, narativ TF), `ict_marko_v31` (Markov wick-CISD, TP prvi liquidity, čisti trade,
  H1 likvidnost, sweep kroz zonu), krugovi 10–13, 15–16 (FX, kripto, zlato/PAXG): 0 profitabilnih.
- Krug 14: zaključani kripto dnevni trend prolazi na 20 novih coinova (p = 0,001); krug 17: na zlatu/FX nije dokazan.
- Aplikacija i forward test: kripto trend na 22 coina; dvije najbolje v3.2 varijante u forward testu.
- Ispravljene greške: H1 likvidnost off-by-one, v3.1 bez SMT para (zlato).

## Redizajn "kontrolna soba" + Vijesti desk ✅ (2026-12-02)
- Desktop ljuska: gornja traka, ticker, lijeva navigacija; tokeni u `frontend/src/styles/tokens.css`; mobilni raspored ispod 768 px.
- Ekrani: Pregled (kugla izvora), Tržišta (detalj instrumenta s rizikom, razlozima, biasom, fundamentima, vijestima), Chart
  (Lightweight Charts, slojevi, alati za crtanje, replay, Provjeri setup), Signal Desk (hub 12 modula), Vijesti desk
  (preporuke samo iz vijesti i fundamenata, papirno praćenje naspram SPY), Ulaganja, Laboratorij, Krivulje kapitala,
  Portfelj i dnevnik, Postavke.
- Backend: `app/services/{sizing,analysis,desk,news_desk}.py`, rute `/api/desk/*` i `/api/news-desk/*`, migracije 0003–0004,
  radnik `news_desk` (svaki sat), `lab/summary.py` → `lab/output/lab_summary.json`.
- Testovi: 88 backend (novi `test_sizing.py`, `test_news_desk.py`), 2 frontend. Provjera izgleda: `docs/design/PROVJERA.md`.

## Alati iz videa (day-trader-skill, TradingAgents, OpenBB…) ✅ (2026-12-02)
Ugrađeno kao vlastiti kod s testovima (bez kopiranja tuđih repozitorija i bez izvršavanja naloga):
- **Time Machine** (`app/services/timemachine.py`): ostatak sesije 10.000× iz stvarnih 5-min svijeća (bootstrap po dobu
  dana), stop prije cilja, udio cilj/stop/otvoreno naspram praga isplativosti.
- **Bik vs medvjed + tim za rizik** (`app/services/tools.py`): argumenti samo iz vijesti, fundamenata i biasa; Claude
  samo prepričava (bez ključa deterministički tekst).
- **Tutor prije tradea**: 5 pitanja, automatske provjere (R:R ≥ 2, limiti, viši TF, fundamenti, vijesti), spremanje.
- **Cjenovni alarmi**: push kad cijena prijeđe razinu (radnik svakih 5 min).
- **Kongres (Pelosi tracker)** (`app/services/congress.py`): PTR objave House Clerka kao vijesti tipa CONGRESS.
- **SEC izvještaji** (`app/services/sec_facts.py`): zadnji kvartal iz XBRL-a (prihod g/g, marža, EPS, dug/kapital),
  koriste se kao mikro fundamenti u Vijesti desku (traži `SEC_USER_AGENT`).
- **OpenBB** (`app/services/providers/openbb_provider.py`): opcijski izvor cijena dionica/ETF-ova (`ENABLE_OPENBB`).
- Namjerno izostavljeno: Alpaca MCP / Order Executor i trading botovi (pravilo v1: bez naloga i brokera).

## Prilike (2026-12-02) ✅
- `app/services/opportunities.py`: dnevni pregled šireg skupa (38 dionica, 14 ETF-ova, 42 coina) uključujući nepraćene
  instrumente; fiksna pravila (trend, fundamenti, vijesti; kripto dnevni trend), push za nove stvarne prilike
  (max 3/dan, 14 dana razmak), korisnik ga može isključiti (`users.notify_opportunities`, migracija 0006).
- Ekran Ulaganja: panel Prilike (filtri, razlozi, rizici, limit pozicije, gumb Prati).

## Indeksi, COT, kripto fundamenti, Puls tržišta, Backtesting (2026-12-02) ✅
- Indeksi (US500, US100, US30, DE40, UK100) i srebro preko OANDA-e; sizing za CFD indekse i srebro (testovi).
- Fundamenti: CFTC COT (bez ključa), CoinGecko (kripto), FRED dolar + realni prinosi za zlato; COT kao 4. komponenta.
- "Vijesti desk" → **Puls tržišta**; naziv SmartTrade; "Trenutne prilike za ulaganje" na vrhu Ulaganja; `docs/KLJUCEVI.md`.
- **Backtesting**: `app/services/backtest_lab.py` + `/api/backtest/*` (backtest po parametrima, ručni tradeovi s ishodom
  na M1, analiza značajki i pretraga postavki koje ponavljaju ručne tradeove, aktivacija strategije, izvoz).
  Chart: alat "Označi trade", birač datuma za HistData, ispravljen z-index sloja (FVG zone, crteži sada vidljivi).

## Replay backtest, generator strategije, dnevnik tradeova, rizik po smjeru (2026-12-02) ✅
- Backtesting → Na suho (replay) i Generiraj strategiju i kod (filteri f_hours / f_dbias / f_min_rr u registry.apply_filters,
  rade i uživo), Automatiziraj = aktivna strategija.
- Portfelj i dnevnik: `executed_trades` (migracija 0008), dnevni/tjedni limit i pauza iz stvarnih tradeova.
- Rizik u Tržištima: kratkoročno kupnja vs prodaja, dugoročno (kupi i drži) s razlozima.
- Detalj prilike (zašto uložiti, vijesti po važnosti, fundamenti, rizik, koliko uložiti).
- Twelve Data: web zahtjevi ne čekaju limit (red čekanja `warm_queue` u radniku); ErrorBoundary umjesto crnog ekrana.

## Pouzdanost, makro, vijesti za sve, praćenje točnosti, portfelj od početka (2026-12-02) ✅
- `app/services/linking.py` (vijesti ↔ indeksi, ETF-ovi, zlato, kripto, valute), 9 javnih RSS izvora tržišnih vijesti,
  Finnhub general/forex/crypto; status svakog RSS izvora.
- FRED: 12 serija (+ službeni API s ključem), ekran Makro; ekran Pouzdanost podataka (`/api/desk/data-quality`).
- Točnost: prilike se bilježe (rec PRILIKA) i mjere 1/5/20 dana naspram SPY uz Puls tržišta; `/api/desk/accuracy`.
- Portfelj: `positions.bought_at` (migracija 0010), uloženo / vrijedi / P&L od početka, povijest i usporedba sa SPY.
