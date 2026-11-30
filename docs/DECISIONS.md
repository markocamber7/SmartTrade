# Odluke

Odluke donesene u autonomnom radu, s razlogom.

## Opće
- **Grana**: okruženje dopušta push samo na `claude/exciting-lovelace-ecv40i`; ona zamjenjuje `claude/smarttrade`.
  Jedan PR prema `main` koji se ažurira nakon svake faze (umjesto PR-a po fazi) jer su sve faze na istoj grani.
- **Sinkroni SQLAlchemy** (psycopg3) u API-ju; worker (arq, async) poziva sinkrone servise kroz `asyncio.to_thread`.
  Jednostavnije i dovoljno brzo za jednog korisnika.
- **Testovi** backenda koriste SQLite u memoriji (brzo, bez servisa); CI dodatno pokreće Alembic migracije na TimescaleDB.
- **Autentikacija**: jedan bearer token iz `API_TOKEN` (u bazi se čuva samo SHA-256 hash). Shema (`users`, `user_id`
  stranični ključevi) podržava više korisnika.
- **Docker build iza TLS proxyja**: opcionalni build secret `extra_ca` (`EXTRA_CA_FILE` u `.env`); ne ulazi u image.
- **Vrijeme**: sve se sprema u UTC; konverzija u Europe/Zagreb / America/New_York samo na rubovima (UI, sesijski filtri).

## M1 — tržišni podaci i rizik
- **Izvori** (redoslijed): OANDA v20 practice (FX/zlato, bid svijeće, samo čitanje) → Twelve Data free (dionice, ETF,
  zlato, FX; 8 zahtjeva/min, 800/dan — poštuje se `Throttle`) → Binance javni API (kripto, bez ključa) → Demo.
  Alpha Vantage nije uključen: 25 zahtjeva/dan na besplatnom tieru je premalo za watchlist.
- **DATA_MODE**: `auto` (zadano) = stvarni izvor ako je konfiguriran, inače jasno označeni demo; `live` = nikad demo
  (kad izvor padne → "nema podataka"); `demo` = sve demo. Ako je stvarni izvor konfiguriran a padne, prikazuje se
  "nema podataka" — **nikad** se tiho ne prelazi na demo.
- Demo svijeće se ne spremaju u bazu (generiraju se deterministički), da se nikad ne pomiješaju sa stvarnima.
- Neuspjeli dohvat se ne ponavlja češće od 10 min po (simbol, timeframe) — zaštita rate-limita izvora.
- **Ocjena rizika** (dnevne svijeće): volatilnost 30 d (godišnja; prag 15 % / 35 %), najveći pad 12 mj. (15 % / 35 %),
  korelacija sa SPY ili portfeljem (|ρ| 0,5 / 0,8), likvidnost (prosječni dnevni promet 100 M / 5 M USD).
  Bodovi 0/1/2, težine 2/2/1/1; prosjek < 0,5 Nizak, < 1,25 Srednji, inače Visok; ekstremna volatilnost ili pad
  ne mogu dati "Nizak". Svaki faktor ima "zašto" i "što bi je promijenilo".
