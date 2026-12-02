# Prompt za Claude Code: SmartTrade (od nule, uključujući traženje strategije)

> Kako ga koristiti: Claude Code na webu (claude.ai/code) povezan s tvojim GitHub repoom. Zalijepi sve ispod crte i odi. Ovaj prompt je napisan da radi **bez tebe**.

---

## 0. Tko sam i što gradimo

Ja sam Marko, student računarstva na FESB-u. Projekt je za završni rad ("SmartTrade"). Gradiš **jednu mobilnu web aplikaciju (PWA)** koja prati tržište, šalje push obavijesti i javlja kad se pojavi trading setup. UI i poruke neka budu na hrvatskom, a kod, imena varijabli i komentari na engleskom.

**Sve gradiš od nule.** Nemaš nikakve postojeće datoteke ni kod. To uključuje i backtest engine i traženje strategije (odjeljak 3).

**Ja neću biti dostupan dugo vremena. Radi potpuno samostalno** (odjeljak 11): sve faze redom, bez pitanja i bez čekanja mojeg odobrenja. Nakon svake faze: testovi zeleni, commit, bilješka u `docs/PROGRESS.md`, pa odmah nastavi na sljedeću.

## 0b. Moje odluke (odgovori na pitanja, vrijede kao zadane vrijednosti)

- **Upravljanje tradeom:** fiksni SL i TP, bez break-evena i parcijalnog TP-a (za moju strategiju; ostale varijante testiraj samo kao eksperimente u laboratoriju).
- **Učestalost:** bez ograničenja broja signala po danu (ograničenja rizika iz zaštite kapitala i dalje vrijede).
- **Instrumenti:** svi: forex (EURUSD, GBPUSD, USDJPY, AUDUSD, USDCAD, NZDUSD, USDCHF), indeksi (NQ/ES ili ekvivalent), zlato, nafta, kripto. Implementiraj prošireni popis instrumenata kroz konfiguraciju; backtest radi na onima za koje postoje stvarni podaci.
- **Zadani rizik po tradeu:** 1%, a **0,5%** kad je bias suprotan višem timeframeu (odjeljak 3.2a, točka 3).
- **Obavijesti:** samo Web Push na mobitel. **Telegram NE implementiraj.**
- **Fundamentalna analiza:** sve što je dostupno, i makro i mikro: kamatne stope i središnje banke, makro podaci (NFP, CPI, BDP, zaposlenost), COT pozicioniranje, zarade i valuacije dionica, vijesti. Svaki izvor ide u skor s objašnjenjem.
- **Spajanje s tehničkom:** **samo upozorenje, ne strogi filter.** Signal se uvijek šalje, a ako je protiv fundamentalnog biasa, jasno je označen ("PROTIV FUNDAMENTALA"). Statistika se vodi odvojeno za signale u skladu s biasom i protiv njega, pa test u odjeljku 3.4 pokazuje isplati li se uopće obraćati pažnju na bias.
- **Najvažnije za završni rad: pošten backtest i metodologija.** Metodologija iz odjeljka 3 ima prednost pred svim ostalim. Negativan rezultat je valjan rezultat. Dokumentiraj: protokol, podjelu podataka, troškove, kontrolu na nasumičnim podacima, ograničenja i zaključke u `docs/STRATEGY_REPORT.md` tako da se može izravno koristiti u radu.

## 1. Tvrda pravila (ne krši ih)

1. **v1 = samo signali i obavijesti.** Nema automatskog izvršavanja naloga, nema spajanja na brokera za trgovanje.
2. **Nikakvih obećanja zarade** nigdje u UI-ju ni u tekstu. Svaki signal i preporuka nosi oznaku "Informativno, nije financijski savjet".
3. **Strategija se mora dokazati prije nego što se prikazuje kao pouzdana.** Dok ne prođe test iz odjeljka 3, svaki signal u UI-ju nosi oznaku "NEPOTVRĐENO" i prikazuje svoju backtest statistiku.
4. **Ne mijenjaj kriterije uspjeha da bi nešto prošlo.** Ako nijedna strategija ne prođe, reci to otvoreno. To je legitiman rezultat.
5. Nikad ne piši API ključeve u kod ni u repo. Samo `.env` (u `.gitignore`) i `.env.example`.
6. Ne izmišljaj podatke. Ako izvor nije dostupan, UI prikazuje "nema podataka". Demo podaci moraju biti jasno označeni "DEMO PODACI".
7. Ne zaobilazi blokade, rate-limite ni uvjete korištenja izvora. Ako izvor traži ključ ili plaćanje, reci mi.

## 2. Funkcionalnosti (5 ekrana)

Donja navigacija: **Pregled, Obavijesti, Ulaganja, Trading, Portfelj**. Tamna tema, font Inter, accent `#5B8DEF`, pozadina `#0E1116`, kartice `#171B22`, rast `#34D399`, pad `#FB7185`. Mobile-first (390px), PWA s instalacijom na početni ekran.

1. **Pregled:** watchlist (dionice, kripto, ETF, zlato), zvjezdica za favorite (spremaju se na serveru), oznaka rizika (Nizak/Srednji/Visok), mini sparkline. Klik vodi na detalje s objašnjenjem rizika.
2. **Obavijesti:** isključivo tržišne vijesti i događaji (VELIKA VIJEST, KALENDAR, VIJEST, TRŽIŠTE). Push samo za vijesti o mojim favoritima i makro događaje visokog utjecaja. Deduplikacija, ograničenje broja obavijesti po satu, tihi sati.
3. **Ulaganja:** skenira cijelo tržište (konfigurabilna lista), za kandidate prikazuje kartice KUPNJA / DRŽI / PRODAJA s tri reda: **fundamentalno**, **tehnički**, **poklapanje**. Na vrhu "velika vijest". Tekst "zašto" generira Claude API iz **stvarnih ulaznih podataka** (odjeljak 6). Push za novi jak kandidat ili veliku vijest.
4. **Trading (glavni modul, moja strategija):** Moja ICT/SMC strategija iz odjeljka 3.2 je **jezgra aplikacije**, implementirana kao plug-in `Strategy` sučelje (drugi pristupi se mogu dodati kao novi plug-ini bez diranja ostatka). Aplikacija **šalje signale push obavijestima** (Telegram se ne implementira), **fazno**: zona dodirnuta, sweep/CISD, nalog spreman s entry/SL/TP/RR i **preporučenom veličinom pozicije**. Graf svijeća (TradingView Lightweight Charts) s označenim zonama i razinama. Povijest signala i **živa statistika** (prosjek R, win %, drawdown) uz svaki signal. Obavezno: filter vijesti (nema signala 30 do 60 minuta oko visokih makro događaja) i sesijski filter (09:00 do 16:00 po Zagrebu).
   **Fundamentalno + tehničko:** za svaki instrument računaj fundamentalni bias (-2..+2): forex iz razlike kamatnih stopa, makro kalendara i COT-a; dionice iz zarade, valuacije i vijesti. Signal se uvijek šalje; ako je protiv biasa, označen je "PROTIV FUNDAMENTALA" (samo upozorenje). Kombinacija se **mora dokazati** po odjeljku 3.4.
5. **Portfelj i rizik:** ručni unos pozicija, alokacija (donut), ukupni rizik s objašnjenjem, DCA podsjetnici. Ocjena rizika po stavci: volatilnost 30d, najveći pad 12 mj., korelacija, likvidnost, uz objašnjenje "zašto" i "što bi je promijenilo".
   **Dodatno (obavezno): dnevnik tradeova i zaštita kapitala.** Ručni unos mojih stvarnih tradeova (par, smjer, entry, SL, TP, ishod, razlog, sesija) sa statistikom po setupu i sesiji (expectancy, win %, drawdown). **Kalkulator rizika:** veličina pozicije iz % rizika i udaljenosti SL-a, **dnevni i tjedni limit gubitka** (kad se dosegne, aplikacija prestaje slati signale taj dan i to jasno prikaže), upozorenje kad rizik po tradeu prelazi moj limit (zadano 1%), pauza nakon niza gubitaka (zadano 3).

## 3. Traženje strategije (najvažniji i najopasniji dio)

**Primarni cilj projekta: pronaći način da SmartTrade donosi zaradu**, tj. strategiju s dokazano pozitivnom očekivanom vrijednošću nakon troškova. Traži iscrpno i kreativno: više tržišta, timeframeova, pristupa i načina izlaza, unutar protokola ispod. Ako ništa ne prođe, to je rezultat koji prijavljuješ, a ne razlog da popustiš kriterije. Gradiš vlastiti backtest laboratorij.

**Što "pronađi način" smije značiti:** šire i dublje pretraživanje, uključujući nove ideje koje sam smisliš, ali **uz korekciju za broj isprobanih konfiguracija** (npr. Bonferroni/FDR korigirane p-vrijednosti ili deflated Sharpe) i uz test godinu koja se otvara samo jednom. **Što NE smije značiti:** namještanje parametara dok backtest ne ispadne pozitivan, mijenjanje kriterija ili gledanje u test razdoblje.

### 3.1 Protokol (obavezan, ne smije se zaobići)
1. **Podaci:** minimalno 4 godine, više instrumenata (npr. EURUSD, GBPUSD, USDJPY, zlato, jedan indeks). Niži timeframe (M5/M15) za ulaz, viši za kontekst. Sva vremena u UTC, konverzija na rubovima.
2. **Troškovi uvijek uključeni:** spread + slippage po paru (konzervativno, ne optimistično).
3. **Podjela po vremenu, ne nasumična:** *train* = prve 2 godine, *validacija* = sljedeća godina, *test* = zadnja godina. **Test se otvara samo jednom**, na kraju, za konfiguraciju odabranu isključivo na train+validaciji. Ako zakaže, ne vraćaš se i ne mijenjaš pravila.
4. **Predregistracija:** prije pokretanja zapiši u `docs/EXPERIMENTS.md` popis strategija i parametara koje ćeš probati. Broji koliko si konfiguracija isprobao.
5. **Kontrola na nasumičnim podacima:** isti cijeli proces pokreni na generiranoj nasumičnoj seriji (random walk) i prijavi koliko "pobjednika" nastane. To je stopa lažnih otkrića i mora biti u izvještaju.
6. **Konzervativna simulacija:** unutar svijeće stop ima prednost pred ciljem; na svijeći ulaza računa se samo stop; BE se aktivira tek od sljedeće svijeće; nema gledanja u budućnost (kontroliraj multi-timeframe poravnanje).
7. **Kriterij prolaza:** pozitivan prosjek R **nakon troškova** na train **i** validaciji, na **više instrumenata**, uz dovoljan broj tradeova (min. 30 po razdoblju), pa tek onda na testu. U izvještaju: broj tradeova, win %, prosjek R, drawdown, interval pouzdanosti (bootstrap).
8. **Provjera zdrave pameti:** unit testovi simulatora na ručno složenim svijećama (pogodak cilja, stopa, BE, short kao zrcalo longa). Ako rezultat izgleda predobro, pretpostavi grešku u testu dok ne dokažeš suprotno.
9. Ako nijedna strategija ne prođe, **izvještaj to kaže jasno**. Ne mijenjaj kriterij.

### 3.2 Što smiješ isprobati
- Moje ICT/SMC ideje, kao hipoteze, ne kao istine: FVG zone u smjeru trenda na H1/H4/D, C1 → sweep → CISD ulaz, SMT potvrda s korelacijskim parom, Silver Bullet prozori, sweep Asia raspona u Londonu, PDH/PDL sweep, CRT (candle range), Turtle Soup.
- Tvoje vlastite prijedloge (trend-following, mean reversion, breakout, volatilnost), ali **svaku zapiši prije testiranja**.
- Za svaku isprobaj: više načina izlaza (fiksni RR, najbliža likvidnost), break-even, filter trenda na višem timeframeu, vremenske filtere (sesije).
- Moje pretpostavke o strategiji (provjeri ih, ne vjeruj im): ulaz tražim samo 09:00–16:00 po hrvatskom vremenu; cilj mi je najbliži swing high/low s RR ≥ 1:2.

### 3.2a Moja stvarna metoda (top-down), implementiraj ovo kao glavnu strategiju

Ovo su moji odgovori o tome kako stvarno trgujem. Pretvori ih u **precizna, strojno provjerljiva pravila**, zapiši ih u `docs/EXPERIMENTS.md` **prije** testiranja i ne mijenjaj ih nakon gledanja rezultata.

1. **Bias na W, D, H4 i H1 određujem likvidnošću:** prema kojoj razini cijena ide (DOL, draw on liquidity): PWH/PWL (prethodni tjedni high/low), PDH/PDL (prethodni dnevni high/low), a na H4/H1 najbliži neuzeti swing high/low. Bias po timeframeu = smjer prema najvjerojatnijoj nepokupljenoj likvidnosti. Definiraj "najvjerojatnija" objektivno (npr. najbliža nepokupljena razina u smjeru zadnjeg pokupljenog suprotnog kraja) i zapiši u `docs/DECISIONS.md`.
2. **Valjan bias za traženje ulaza:** postoji bilo kakav FVG ili DOL u smjeru biasa. (Ovo je vrlo širok uvjet, pa **izmjeri koliko često je ispunjen** i prijavi u izvještaju; testiraj i strože varijante kao zasebne eksperimente: FVG na H4/D, sva četiri TF-a poravnata, najmanje tri od četiri.)
3. **Konflikt timeframeova:** ako se bias na višem TF-u razlikuje od nižeg, **vrijedi bias nižeg timeframea (npr. bearish) dok se na nižem TF-u ne promijeni**, ali se **rizik smanjuje** (zadano 0,5% umjesto 1%) upravo zato što je suprotan višem TF-u. Signal nosi oznaku "PROTIV VIŠEG TF-a" i statistika se vodi odvojeno.
4. **Timeframe ulaza:** **M15** kad su bias/narativ na **H4**; **M5** kad su bias/narativ na **H1** ili kad je slika na M15 nečista. Definiraj "nečista slika" objektivno (npr. broj preklapajućih zona ili nejasna struktura) i zapiši.
5. Ulaz, SL, TP i upravljanje kao u odjeljku 0b i 3.2 (C1 → sweep → CISD + SMT, fiksni SL i TP, RR >= 1:2).
6. Testiraj sve gore kao varijante (M15 samo, M5 samo, pravilo odabira M15/M5, istu logiku s različitim definicijama biasa) uz korekciju za broj isprobanih konfiguracija. Svaki pronađeni "edge" mora proći protokol iz 3.1.

Odluči sam (zadano: nema parcijalnog TP-a ni break-evena, bez minimuma veličine zone; testiraj obje varijante kao dio eksperimenata) i zapiši u `docs/DECISIONS.md`: kako upravljam tradeom nakon ulaza (parcijalni TP, break-even) i minimalnu veličinu zone.

### 3.3 Što radi aplikacija ovisno o ishodu
- **Neka strategija prođe test:** Trading modul javlja njene setupe, s njenom statistikom.
- **Nijedna ne prođe:** Trading modul se isporučuje s mojom ICT strategijom označenom "NEPOTVRĐENO" i prikazuje backtest statistiku uz svaki signal. Izvještaj o negativnom rezultatu ide u `docs/STRATEGY_REPORT.md` (koristan za završni rad). **Aplikacija nikad ne tvrdi da je strategija profitabilna dok test to ne pokaže.**
- **Živa provjera (paper trading):** svaki signal se automatski bilježi kao papirnati trade i prati do SL/TP. Aplikacija na ekranu pokazuje živu statistiku. Ako prosjek R nakon najmanje 30 papirnatih tradeova padne ispod nule, signali se označe "STRATEGIJA NE RADI TRENUTNO" i push za njih se isključi dok ja ne odlučim.

### 3.4 Kombinacija fundamentalnog i tehničkog (isti protokol)
Za svaku kombinaciju "tehnička strategija + fundamentalni filter" usporedi **samu tehničku** i **tehničku s filterom** na istim podacima, s troškovima, na train/validaciji, test godina se otvara jednom. Filter ostaje u aplikaciji samo ako poboljša prosjek R na train **i** validaciji preko više instrumenata. Povijesni fundamentalni podaci: FRED (kamatne stope, makro), CFTC COT, ekonomski kalendar iz javnog izvora. Ako izvor nije dostupan, zapiši u `docs/BLOCKERS.md` i nastavi bez njega.

## 4. Arhitektura

- **Backend:** Python 3.12, FastAPI, SQLAlchemy 2 + Alembic, PostgreSQL (TimescaleDB za svijeće), Redis, worker (`arq` ili Celery) za periodične poslove.
- **Frontend:** React + Vite + TypeScript, PWA (service worker, manifest), TradingView Lightweight Charts, TanStack Query.
- **Push:** Web Push (VAPID) preko `pywebpush`. iOS: PWA mora biti instalirana na početni ekran.
- **AI:** Anthropic API (Claude) samo za sažetke i objašnjenja. Model i ključ iz `.env`. Cache odgovora, budžet tokena.
- **Infra:** `docker-compose.yml` (api, worker, db, redis, web), `Makefile`, `.env.example`, GitHub Actions (lint + testovi).
- **Struktura:** `backend/app/{api,core,models,services,workers}`, `backend/engine/` (strategija + backtest), `backend/lab/` (eksperimenti), `backend/tests/`, `frontend/`, `docs/`, `scripts/`.
- Jedan korisnik u v1 (autentikacija tokenom), shema neka podržava više korisnika.
- **Jedan kod za live i backtest:** nema dvije verzije logike strategije.

## 5. Izvori podataka (besplatno prvo)

Odaberi sam po ovom redoslijedu, a odluku i razlog zapiši u `docs/DECISIONS.md`. Opcije i ograničenja:
- **Forex/indeksi/zlato:** razmotri OANDA v20 demo API, Twelve Data (besplatni tier), Alpha Vantage, povijesne CSV-ove (npr. HistData, Dukascopy) za backtest. Provjeri rate-limite i povijest. Za backtest M1/M5 podatke možeš tražiti od mene da ih skinem i priložim.
- **Kripto:** Binance javni API.
- **Dionice/ETF fundamentali:** SEC EDGAR, Financial Modeling Prep ili Finnhub (besplatni tier), FRED za makro.
- **Vijesti:** Finnhub/NewsAPI/GDELT/RSS (Reuters, ECB, Fed priopćenja). Ekonomski kalendar iz javnog izvora.
- Za svaki izvor adapter iza zajedničkog sučelja (`MarketDataProvider`, `NewsProvider`).

**Povijesni podaci su već u repou** u `data/histdata/`: HistData ASCII M1 ZIP datoteke (EURUSD i GBPUSD, 2022–2025). Unutar svakog ZIP-a je CSV bez zaglavlja, razdvojen točkom-zarezom: `YYYYMMDD HHMMSS;open;high;low;close;volume`. Vrijeme je **fiksni EST (UTC-5, BEZ ljetnog računanja vremena)**: pretvori u UTC dodavanjem 5 sati, pa tek onda u New York ili Zagreb. Cijene su bid, bez stvarnog spreada, pa troškove modeliraj zasebno. Podaci imaju rupe (nema svijeće kad nije bilo promjene cijene), što je normalno. Ne stavljaj ih u `.gitignore`; `data/histdata/` mora ostati u repou. Ako ZIP-ova nema, zapiši to u `docs/BLOCKERS.md`.

## 6. AI sažetci

- Claude dobiva **samo strukturirane ulazne podatke** (naslovi, brojke, signali) i vraća kratko objašnjenje na hrvatskom, odvajajući činjenicu iz podataka od procjene.
- Model ne smije izmišljati brojke. Ako podatak nedostaje, kaže "nema podataka".
- Svaka kartica prikazuje izvore (linkove).
- UI uvijek dodaje "Informativno, nije financijski savjet".

## 7. Kvaliteta

- `pytest` testovi: simulator na ručnim svijećama, logika signala (bullish i bearish), poništenje naloga, matematika R-a, deduplikacija vijesti, ograničenje push-eva.
- Test ponovljivosti: live engine na povijesnim podacima daje iste tradeove kao backtest.
- Lint (ruff), tipovi (mypy ili pyright), ESLint.
- README s uputom za pokretanje u 5 koraka. `docs/ARCHITECTURE.md`, `docs/EXPERIMENTS.md`, `docs/STRATEGY_REPORT.md`.

## 8. Dizajn

Tamna tema, kartice zaobljenih rubova, mala "DEMO PODACI" oznaka dok god podaci nisu stvarni, veliki dodirni ciljevi (min. 44px), čitljivi kontrasti. Donja navigacija s 5 stavki. Stil: tamni "trading terminal", sitni monospace natpisi (veliko slovo, razmaknuti) za oznake sekcija, veliki brojevi za ključne vrijednosti, tanke linije, bez šarenila. Nikakvih tuđih imena, logotipa ni brenda; preuzimaš samo raspored i dojam.

**Tri ključna prikaza (mobile-first; na širem ekranu se slažu u stupce):**

**A) Signal / "Provjeri setup" (ekran Trading).** Graf svijeća s označenim elementima moje strategije: HTF zona (FVG), bias i narativ (smjer dana), C1, sweep, CISD, SMT, entry/SL/TP. Uz graf kartica koja objašnjava **jedan element po jedan** običnim jezikom hrvatskog ("Struktura: Range. Cijena se kreće između fiksne gornje i donje granice") i pokazuje iz kojih je podataka izračunano (npr. kratak prikaz pravila/koda ili vrijednosti). Ispod dva gumba **"Klopt"** i **"Ne klopt"** s poljem za bilješku ("npr. računaj samo u NY sesiji") te strelicama **prethodni / sljedeći** kroz označene elemente i prošle setupe. **Aplikacija sprema moje odgovore** (što je označeno i što sam ocijenio) uz svaki signal, prikazuje koliko se moje ocjene slažu s detekcijom algoritma i koristi ih u statistici i dnevniku. Ne mijenja pravila strategije automatski; prijedlog izmjene mora proći protokol iz odjeljka 3.

**B) Izvori podataka (ekran Obavijesti ili posebna kartica).** Vizualizacija "odakle dolaze vijesti i fundamentalna analiza": lijevo popis izvora s brojem stavki danas i sparklineom (vijesti/RSS, ekonomski kalendar, FRED, COT, SEC/EDGAR ili drugi stvarni izvori koje koristiš), u sredini animirana kugla/čvor (lagani canvas, mora raditi tečno na mobitelu i poštovati `prefers-reduced-motion`), desno izlazi: prikupljeno, obrađeno, poslano kao obavijest. Brojke moraju biti **stvarne iz baze**, nikad izmišljene; bez ključa prikaži "DEMO PODACI". Prikaži i status svakog izvora (radi / greška / nema ključa).

**C) Analiza instrumenta (klik na instrument u Pregledu).** Graf na vrhu, a **ispod njega četiri bloka**: (1) **trenutna tehnička analiza** (stanje strategije, aktivne zone i razine, ATR), (2) **trend** po timeframeovima (M15, H1, H4, D, W sa smjerom), (3) **fundamentalna analiza** (bias -2..+2 s kratkim razlozima i izvorima), (4) **najnovije vijesti** za taj instrument (naslov, izvor, vrijeme, poveznica). Na dnu, za strategiju koja je u upotrebi: krivulja kapitala u R, drawdown, uspješnost po mjesecima i po sesiji/satu, s tekstom "čeka podatke" dok nema dovoljno tradeova.

### 8b. Desktop "kontrolna soba" (referenca: docs/design/D1, D2, D3 i ref4 do ref6 slike iz videa)

Aplikacija je **responzivna**: ispod 768 px širine mobilni raspored (donja navigacija, ekrani A, B, C), a na desktopu **bočna navigacija + gornja traka + traka s događajima**, kao u referenci. Isti podaci i komponente, drugi raspored. **Paleta se mijenja prema referenci (vrijedi i za mobilni):** pozadina `#090B0E`, paneli `#0D1014`, rubovi `#1A1F26`, tekst `#E6EAF0`, sekundarni `#9AA4B2`, **jantarna `#E9A94A`** (naglasak, upozorenja), **zelena `#6EE7A0`** (ok, odobreno), crvena `#FB7185` (pad, greška), plava `#4F8FD6` samo za linije izvora. Font Inter za tekst, **JetBrains Mono za sitne oznake (velika slova, razmaknuta), brojke i događaje**. Tanke linije, bez šarenila, bez sjena.

Desktop elementi koje moraš izgraditi (svi podaci stvarni iz baze, bez ključa "DEMO PODACI"):
1. **Gornja traka:** naziv, statusne pilule (MOTOR RADI, IZVORI ČITAJU), **AI proračun** (potrošeno / dnevni limit, iz stvarnih poziva), brojač krugova, broj odluka koje čekaju mene, sat.
2. **Traka događaja (ticker)** ispod nje: zadnji događaji u sustavu s vremenom i oznakom (PRETRAGA, KALENDAR, PRORAČUN, TEST, FILTER, GREŠKA), uživo preko WebSocketa ili SSE.
3. **Bočna navigacija:** Pregled · Istraživanje (Laboratorij, Izvori, Strategije, Baza znanja) · Trading (Signali, Papirnato, Odluke) · Portfelj (Portfelj i rizik, Dnevnik). Značke s brojem stavki koje čekaju. Papirnato = papirnati trade; **"uživo" izvršavanje ostaje isključeno** (v1 je samo signali).
4. **Pregled (D1):** lijevi-desni "lijevak" rezultata: IDEJE, TESTIRANO, PROŠLO FILTER, PROŠLO TEST (neviđena godina), PAPIRNATO (s trakom napretka), PROSJEK R (čeka 30 tradeova), UŽIVO (samo signali), AI PRORAČUN. Ispod **jezgra**: animirana kugla s izvorima lijevo (vijesti, kalendar, FRED, COT, svaki sa sparklineom i brojem danas) i izlazom desno (ideje zapisane, varijante testirane, odobreno). Točkice teku iz izvora u kuglu i iz kugle prema izlazima; brzina i broj vezani uz stvarne događaje; poštuj prefers-reduced-motion.
5. **Laboratorij (D2):** "tok" od sedam stanica koje odgovaraju stvarnom procesu: 01 Podaci, 02 Građevni blokovi (detektori: FVG, sweep, CISD, SMT, bias), 03 Red čekanja, 04 Motor (backtest, testova na sat), 05 Provjere (filteri: troškovi, min. broj tradeova, validacija), 06 Kontrola (razlika live engine naspram backtesta), 07 Knjiga strategija. Klik na stanicu otvara desnu ploču s detaljima i zadnjim događajima. Ispod: **razlozi odbijanja** (stupci, brojke iz baze) i **zadnji događaji**.
6. **Krivulje kapitala (D3):** lijevo **IN-SAMPLE (viđeno)**, desno **OUT-OF-SAMPLE (nikad viđeno)**; svaka testirana strategija je linija u R jedinicama, zajednička točka na granici. Boje po ishodu (siva pala u OOS, jantarna ispod praga, zelena odobrena, bijela test teče), prekidači "boja po ishodu / po vrsti ideje" i "s troškovima / bez troškova", tooltip pri prelasku mišem (ime ideje, Sharpe IS i OOS, ishod). Ispod redak statistike: testirano, prošlo IS filter, prosječan Sharpe IS, prosječan Sharpe OOS, udio koji se održava. **Prikaz mora iskreno pokazivati kolaps u OOS-u kad se dogodi**; ne uljepšavaj i ne skaliraj da izgleda bolje.
7. Sve oznake i poruke na hrvatskom. Bez tuđih imena, logotipa i brenda iz reference (referenca ima vlastita imena, ne preuzimaj ih).

## 9. Faze (idi redom bez zaustavljanja)

- **M0, temelji:** repo, Docker Compose, baza, migracije, health check, CI, PWA kostur s 5 praznih ekrana. *Gotovo kad:* `make up` diže sve, testovi prolaze.
- **M1, podaci i Pregled:** `MarketDataProvider`, spremanje svijeća, watchlist, favoriti, ocjena rizika s objašnjenjem. *Gotovo kad:* stvarni podaci na ekranu; "nema podataka" kad izvor padne.
- **M2, Obavijesti:** `NewsProvider`, deduplikacija, relevantnost za favorite, Web Push, tihi sati, ograničenje spama. *Gotovo kad:* push stiže na moj telefon.
- **M3, backtest laboratorij (uključi desktop prikaze D2 i D3 iz odjeljka 8b):** simulator s testovima, učitavanje povijesnih podataka, protokol iz odjeljka 3, kontrola na nasumičnim podacima. *Gotovo kad:* simulator prolazi testove i laboratorij radi na nasumičnim podacima bez lažnih pobjednika iznad očekivanog.
- **M4, traženje strategije:** predregistrirani eksperimenti, izvještaj `docs/STRATEGY_REPORT.md` (uključujući negativan ishod ako je tako). Zapiši izvještaj u repo i nastavi na M5 (bez čekanja), uz pravilo 3.3.
- **M5, Trading modul (prikaz A iz odjeljka 8):** signali odabrane (ili "NEPOTVRĐENE") strategije, fazni alarmi, graf, povijest signala, statistika uz svaki signal. Test ponovljivosti.
- **M6, Ulaganja, prikazi B i C iz odjeljka 8 i desktop Pregled D1 iz odjeljka 8b:** skener, fundamentalni rezultat, poklapanje s tehnikom, Claude sažetci s izvorima, push.
- **M7, Portfelj i rizik** te **M8, završnica:** ručne pozicije, alokacija, DCA podsjetnici; PWA instalacija, sigurnosni pregled (ključevi, CORS, rate-limit), dokumentacija, demo skripta.

## 10. Git i GitHub

- Radi u mom GitHub repou: `GITHUB_REPO_URL` (postavit ću ga, ili ga već vidiš kao `origin`). Ako `origin` ne postoji, reci mi što da napravim.
- Radi na grani `claude/smarttrade` (ili grani po fazi, npr. `claude/m0-temelji`), **nikad force-push i nikad direktno na `main`**. Nakon svake faze otvori pull request prema `main` s opisom što je napravljeno i kako se testira.
- Česti, mali commitovi s jasnim porukama. `.gitignore` mora isključiti `.env`, `data/raw` (NE `data/histdata`), `node_modules`, `__pycache__`, build mape.
- Veliki podaci (povijesne svijeće) idu u Git LFS ili `data/` s uputom za preuzimanje. Nikad ključeve ni tajne.
- GitHub Actions: lint + testovi na svakom pull requestu.
- Tajne (API ključevi) idu u GitHub Secrets / varijable okruženja, a u repou samo `.env.example`.

## 11. Autonomni način (obavezno)

Ja neću biti dostupan. Ne smiješ čekati, ne smiješ pitati, ne smiješ stati osim kad je sve gotovo ili kad ti je zaista nemoguće nastaviti.

**Odluke i blokade**
- Gdje bi inače pitao: odluči sam po razumnim zadanim vrijednostima i zapiši odluku i razlog u `docs/DECISIONS.md`.
- Blokiran si (npr. nema API ključa): **obavi sve ostalo**, a blokadu zapiši u `docs/BLOCKERS.md` s točnim koracima što moram napraviti. Ništa ne smije stati zbog jedne blokade.
- Nakon svake faze commit, zeleni testovi, bilješka u `docs/PROGRESS.md`. Ako se sesija prekine, nastavi iz `docs/PROGRESS.md`, ne počinji ispočetka.

**Ako nema ključeva ili podataka**
- Svaki vanjski izvor mora imati **demo način**: kad nema ključa, aplikacija radi s jasno označenim "DEMO PODACI" i svaka kartica to pokazuje. Aplikacija se mora pokrenuti i biti upotrebljiva i bez ijednog ključa.
- Pokušaj sam skinuti javno dostupne povijesne podatke iz dopuštenih izvora (ako mreža dopušta). Ne zaobilazi blokade. Ako ne uspije, zapiši u `docs/BLOCKERS.md` koje točno datoteke trebam staviti u `data/`.
- **Traženje strategije radiš SAMO na stvarnim povijesnim podacima** (min. 4 godine, više instrumenata). Ako ih nemaš, M4 preskoči i napiši u `docs/BLOCKERS.md`: "M4 čeka podatke". Sve ostalo gradi dalje.
- Sintetičke/nasumične podatke koristi samo za testiranje ispravnosti koda i kontrolu lažnih otkrića, nikad za zaključke o strategiji.

**Traženje strategije (proračun, ne "dok ne nađeš")**
- Najviše 3 kruga istraživanja. Svaki krug: popis novih ideja unaprijed u `docs/EXPERIMENTS.md`, pa testiranje na train+validaciji.
- Ukupno najviše ~500 konfiguracija. Rezultate korigiraj za broj isprobanih (FDR/Bonferroni).
- Test godina se otvara jednom, na kraju, za najviše 3 kandidata odabrana na train+validaciji.
- Kad prođe test ILI kad iscrpiš proračun: **stani s traženjem** i napiši `docs/STRATEGY_REPORT.md`. Ne produžuj proračun i ne mijenjaj kriterij.
- Prejake rezultate (profit factor > 2, win rate > 70%) tretiraj kao grešku u testu (look-ahead, poravnanje timeframeova, trošak) dok ne dokažeš suprotno.

**Zaštite koje vrijede i kad me nema**
- Nikad ne šalji stvarne naloge, ne spajaj se na račun za trgovanje, ne stavljaj tajne u repo.
- Ne troši novac: nijedan plaćeni servis ne aktiviraj. Ako nešto traži plaćanje, zapiši u `BLOCKERS.md`.
- Ne briši ni ne prepisuj `main`. Radi samo na granama i pull requestima.

**Završetak (zadnji korak)**
Napiši `docs/README_ZA_MARKA.md`, na hrvatskom, koji čitam kad se vratim:
1. Što radi (s popisom ekrana) i kako pokrenuti (5 koraka).
2. Što ne radi ili je u demo načinu.
3. Što moram napraviti (ključevi, podaci, instalacija na telefon), s točnim koracima.
4. Rezultat traženja strategije: prošla je test ili nije, s brojevima i intervalima pouzdanosti, uključujući ako je negativan.
5. Poznata ograničenja i rizici.

## 12. Početak

Nemoj pitati ništa. Pročitaj ovaj prompt, napiši kratak plan u `docs/PLAN.md`, pa odmah počni s M0 i radi redom do kraja.
