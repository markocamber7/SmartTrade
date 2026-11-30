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

## M2 — obavijesti
- **Izvori vijesti**: službeni RSS feedovi središnjih banaka (Fed, ECB, Bank of England) bez ključa; ekonomski kalendar
  iz javnog Forex Factory JSON-a (samo srednji/visoki utjecaj); Finnhub (ključ) za vijesti o kompanijama iz favorita.
  Reuters više nema javni RSS; NewsAPI i GDELT nisu uključeni u v1 (NewsAPI besplatni tier zabranjuje produkcijsku
  upotrebu, GDELT daje puno šuma). Demo vijesti samo kad nijedan izvor nije konfiguriran.
- **Deduplikacija**: SHA-256 normaliziranog naslova (mala slova, bez interpunkcije, bez " - Izvor" sufiksa, bez
  stop-riječi) + odbacivanje skoro-duplikata (Jaccard ≥ 0,8 u zadnjih 48 h).
- **Klasifikacija**: KALENDAR (iz kalendara), VELIKA VIJEST (ključne riječi: kamatne stope, FOMC, CPI, NFP, stečaj,
  preuzimanje…), TRŽIŠTE, inače VIJEST.
- **Push pravila**: samo (a) vijesti koje spominju favorit ili (b) makro događaji visokog utjecaja. Kalendarski
  događaj šalje se ~60 min prije objave. Vijesti starije od 6 h se ne šalju. Jedan ključ se nikad ne šalje dvaput.
  Tihi sati (zadano 22–07 po Zagrebu) i limit (zadano 4/h) — potisnute obavijesti se bilježe s razlogom i vide se u
  dnevniku na ekranu Obavijesti. Svaka push poruka nosi "Informativno, nije financijski savjet."

## M3 — backtest laboratorij
- **Upravljanje tradeom (zadano)**: bez parcijalnog TP-a i bez break-evena; minimalna veličina zone = 0. Obje
  varijante (BE na 1R; parcijalni 50 % na 1R; min. FVG zona 0,5 × ATR) testiraju se kao eksperimenti (krug 1 i 2).
  Zadano je odabrano jer je najjednostavnije i najlakše usporedivo; ništa se ne mijenja nakon rezultata.
- **Troškovi**: EURUSD 1,2 pipa spread + 0,3 pipa slippage po market/stop izvršenju; GBPUSD 1,6 + 0,4. To je
  razina standardnog retail računa (ECN račun s provizijom ~0,7 pipa round-trip + raw spread bio bi jeftiniji),
  dakle konzervativno.
- **Mikro-stopovi**: signal se odbacuje ako je stop < 2 × round-trip trošak (fiksno pravilo motora).
- **Kraj dana**: trading dan završava u 17:00 New York; intraday tradeovi se zatvaraju na zatvaranju svijeće koja
  završava u 17:00 (ili na otvaranju prve svijeće novog dana ako je ta svijeća nedostajala). Odluka je kauzalna
  (ne gleda sljedeću svijeću) — to je otkrio test ponovljivosti live == backtest.
- **Više timeframeove** gradimo iz M1 (backtest) ili iz M5 (live); H4 i D su poravnati na 17:00 NY. Vikend artefakt
  fiksnog EST-a (svijeće nakon petka 17:00 NY ljeti) se izbacuje.
- **Pandas 3** može čuvati vrijeme u µs: pretvorba u unix sekunde ide preko `as_unit("ns")` (greška otkrivena testom
  ponovljivosti — prije popravka poravnanje timeframeova bilo je grubo).
- **Random walk za kontrolu**: stvarna vremenska mreža, volatilnost po minuti u tjednu iz stvarnih podataka,
  32 pod-koraka po minuti (4 pod-koraka daju lažnu prednost stopovima — vidi EXPERIMENTS.md).
- **Statistika**: p-vrijednost jednostrana, normalna aproksimacija t-statistike (n ≥ 30); 95 % bootstrap CI
  (5000 uzoraka); BH-FDR q = 0,05 kumulativno; Bonferroni se prijavljuje.

## M6 — Ulaganja i AI
- **Model**: `ANTHROPIC_MODEL=claude-opus-5-5` (zadano), `effort: low` (kratki sažeci), `max_tokens` 400,
  cache sustavnog prompta, server-side `fallbacks: "default"` na odbijanje. Sažetak se kešira po SHA-256 ulaza,
  pa isti podaci nikad ne troše tokene dvaput; dnevni budžet `AI_DAILY_TOKEN_BUDGET` (zadano 200 000).
- **Fundamenti**: Finnhub (besplatno, 60 poziva/min). SEC EDGAR i FMP nisu implementirani u v1 (EDGAR traži
  mapiranje CIK-a i User-Agent s kontaktom; Finnhub pokriva potrebne omjere jednim pozivom).
- **Pravila preporuke** (fiksna, objašnjiva): KUPNJA ako su oba rezultata ≥ 60; PRODAJA ako su oba ≤ 40; za ETF,
  kripto i zlato samo tehnika (≥ 65 / ≤ 35); inače DRŽI. Ovo nije backtestirana strategija i UI to ne tvrdi.

## Trend modul
- Izvori: FRED CSV (bez ključa) i Binance javni podaci. Stooq je odbačen jer traži JavaScript provjeru (ne zaobilazi se).
- Sirovi podaci su u `data/raw/trend/` (nije u gitu: Nasdaq/Nikkei imaju vlasnička prava); skripta ih skida ponovo.
- Obveznice: sintetički višak povrata iz prinosa (trajanje 8 / 1,9 g., minus 3-mj. T-bill). WTI dan s negativnom cijenom
  (travanj 2020.) ima povrat 0 (nije definiran) — jedino odstupanje od predregistracije, zabilježeno ovdje.
