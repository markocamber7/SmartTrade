# SmartTrade — plan rada

Kratki plan izrade (autonomni način). Detaljne odluke su u `DECISIONS.md`, napredak u `PROGRESS.md`, blokade u `BLOCKERS.md`.

## Okolnosti na početku
- Repo sadrži samo `data/histdata/` (HistData M1, EURUSD i GBPUSD, 2022–2025, 8 ZIP datoteka).
- Mreža u razvojnom okruženju propušta samo registre paketa (PyPI, npm, Docker Hub). Vanjski izvori podataka
  (Binance, ECB, Dukascopy, Yahoo…) su blokirani → aplikacija se ovdje testira u DEMO načinu, a stvarni adapteri
  su implementirani i rade čim mreža/ključevi postoje.

## Faze
| Faza | Sadržaj | Kriterij gotovosti |
|---|---|---|
| M0 | repo, docker-compose (api, worker, db, redis, web), FastAPI + SQLAlchemy 2 + Alembic, health check, CI, PWA kostur s 5 ekrana | `make up` diže sve, testovi prolaze |
| M1 | `MarketDataProvider` (Binance, Twelve Data, OANDA, Demo), svijeće u bazi (Timescale hypertable), watchlist, favoriti na serveru, ocjena rizika s objašnjenjem, detalji | stvarni podaci kad je izvor dostupan, "nema podataka" kad padne |
| M2 | `NewsProvider` (RSS, Finnhub, GDELT, kalendar, Demo), deduplikacija, relevantnost, Web Push (VAPID), tihi sati, limit po satu | push radi (lokalno testirano mockom; na telefonu — vidi BLOCKERS) |
| M3 | backtest laboratorij: učitavanje HistData, resampling bez look-aheada, konzervativni simulator + unit testovi, podjela train/val/test, zapečaćena test godina, kontrola na random walku | testovi simulatora zeleni, nema lažnih pobjednika iznad očekivanog na nasumičnim podacima |
| M4 | predregistrirani eksperimenti (≤3 kruga, ≤~500 konfiguracija), FDR korekcija, jednokratno otvaranje test godine, `STRATEGY_REPORT.md` | izvještaj u repou (i ako je negativan) |
| M5 | Trading modul: isti kod strategije za live i backtest, fazni alarmi, graf, povijest, statistika uz signal, test ponovljivosti | live == backtest na povijesnim podacima |
| M6 | Ulaganja: skener, fundamentalni + tehnički rezultat, poklapanje, Claude sažeci s izvorima i cacheom, push | kartice KUPNJA/DRŽI/PRODAJA s izvorima |
| M7 | Portfelj: ručne pozicije, donut alokacija, rizik po stavci i ukupno, DCA podsjetnici | radi s demo i stvarnim cijenama |
| M8 | PWA instalacija, sigurnosni pregled (ključevi, CORS, rate-limit), dokumentacija, demo skripta, `README_ZA_MARKA.md` | sve dokumentirano |

## Podjela podataka za backtest (fiksno unaprijed)
- train: 2022-01-01 – 2023-12-31, validacija: 2024, test: 2025 (otvara se jednom, na kraju M4).

## Grane i PR
- Okruženje sesije dopušta push samo na granu `claude/exciting-lovelace-ecv40i` (umjesto `claude/smarttrade`),
  pa sve faze idu na nju, s jednim pull requestom prema `main` koji se ažurira nakon svake faze.
