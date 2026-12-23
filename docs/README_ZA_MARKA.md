# Marko, ovo pročitaj prvo

Sve faze M0–M8 su napravljene, pushane na granu `claude/exciting-lovelace-ecv40i` i otvoren je pull request prema `main`.

## 1. Što radi i kako pokrenuti

**Ekrani** (desktop "kontrolna soba": gornja traka, ticker, lijeva navigacija; ispod 768 px donja navigacija; PWA):
1. **Pregled** — KPI traka (signali, dnevni rizik od 2 %, papirnato d/30, status NEPOTVRĐENO), aktivni signal s mini
   chartom, kugla izvora (vijesti, kalendar, FRED, COT → signali, obavijesti, fundamenti), kontekst tržišta W/D/H4/H1.
2. **Tržišta** — svi instrumenti (valute, ETF, dionice, sirovine, kripto). Klik → detalj: rizik ulaganja (rizik po
   poziciji u % i €, stop u pipsima, veličina pozicije, R:R, dnevni limit), zašto je rizik takav, bias i tehnika,
   fundamenti (upozorenje PROTIV FUNDAMENTALA), najnovije vijesti, preporuka Vijesti deska s poviješću i ishodima.
3. **Chart** — Lightweight Charts, M5–W, slojevi FVG / likvidnost / sweep i CISD / sesije / signali, alati za crtanje
   (spremaju se po instrumentu), replay, HistData izvor za EURUSD/GBPUSD, "Provjeri setup" (Klopi / Ne klopi).
4. **Signali** — Signal Desk: 12 modula → odluka LONG/SHORT/NEMA, kartice instrumenata, ljestvica likvidnosti, radar,
   živi log.
5. **Vijesti desk** — preporuke KUPI/ULOŽI · DRŽI · PRODAJ/IZBJEGAVAJ samo iz vijesti i fundamenata (makro, mikro,
   sentiment), težine mijenjaš ti, papirno praćenje naspram SPY (1/5/20 dana), push samo na prijelaz praga.
6. **Ulaganja**, **Vijesti i obavijesti**, **Laboratorij**, **Krivulje kapitala**, **Strategije**, **Portfelj i dnevnik**
   (limiti 1 % / 2 % dnevno / 5 % tjedno, pauza nakon 3 gubitka), **Postavke** (veličina računa, izvori, push).
7. **Alati** (u detalju instrumenta): **Time Machine** (ostatak dana simuliran 10.000× iz stvarnih svijeća: koliko
   često prvo dođe cilj, a koliko stop), **Bik vs medvjed + tim za rizik**, **Tutor** (5 pitanja prije tradea + automatske
   provjere), **cjenovni alarmi** (push), **SEC izvještaji** za dionice. Na Vijesti desku: **Kongres** (javne objave
   trgovanja članova Zastupničkog doma, npr. Pelosi).
8. **Prilike** (na vrhu Ulaganja): svaki dan (00:37 i 14:37 UTC) pregleda ~55 dionica i ETF-ova i 42 coina, **i one koje
   ne pratiš**. Pravila: trend ≥ 70, fundamenti ≥ 60 (dionice), vijesti nisu negativne; kripto: novi long po dnevnom
   trendu. Push za nove prilike (samo stvarne cijene, najviše 3 dnevno, isti simbol jednom u 14 dana), isključiv
   kvačicom "push za prilike". Za stvarne cijene dionica/ETF-ova treba `TWELVEDATA_API_KEY` (besplatno).
9. **Backtesting**: (1) **Na suho (replay)**: povijesni chart (HistData 2022–2025) otkriva se svijeću po svijeću,
   budućnost je skrivena; KUPI/PRODAJ → klik STOP → klik CILJ, označiš zašto ulaziš (FVG, sweep, CISD…), trade se zatvara
   sam na stopu/cilju ili ručno; sve se snima. (2) **Generiraj strategiju i kod**: nakon ~10 tradeova aplikacija izmjeri
   što tvoji ulazi imaju zajedničko, pronađe pravila (strategija + filteri sata, dnevnog biasa i R:R) koja ih ponavljaju,
   napiše pravila na hrvatskom i kod, backtestira ih, a gumb **Automatiziraj** pokreće signale i push po njima
   (NEPOTVRĐENO). Uz to: popis tvojih replay tradeova i ručni "Backtest pravila".
10. **Portfelj i dnevnik**: tradeovi koje si stvarno uzeo (unos, zatvaranje na TP/SL/cijeni, R i % računa, limiti 2 %/5 %
   i pauza nakon 3 gubitka računaju se iz njih) + tvoja ulaganja (pozicije, alokacija, DCA).
11. **Makro** (FRED: Fed i ECB stope, prinosi 2/10 g., krivulja, realni prinos, dolar, VIX, nafta, spread, CPI,
   nezaposlenost, svaki s objašnjenjem), **Pouzdanost podataka** (izvor, svježina, rupe, skokovi i vijesti po
   instrumentu; status svakog izvora vijesti) i **Točnost** (svaka prilika i preporuka Pulsa tržišta mjeri se nakon 1, 5 i
   20 dana naspram S&P 500; signali; forward test). Portfelj: datum kupnje, uloženo, vrijedi, dobit/gubitak od početka i
   graf naspram S&P 500.
Ključevi i izvori: `docs/KLJUCEVI.md`. Detalji i usporedba s dizajnom: `docs/design/PROVJERA.md`.

**Pokretanje (5 koraka):**
1. Instaliraj Docker Desktop (ili Docker + Compose).
2. `cp .env.example .env` i u `.env` postavi `API_TOKEN` na dugačak nasumičan niz.
3. `make up`
4. Otvori <http://localhost:8080> → ⚙︎ (gore desno na Pregledu) → upiši token → Spremi.
5. (opcionalno) `bash scripts/demo.sh` — primjer portfelja, favoriti i jednokratno pokretanje svih poslova.

Testovi: `make test` (backend 88 testova, od toga 3 spora testa ponovljivosti na stvarnim podacima; frontend lint/tsc/vitest).

## 2. Što ne radi ili je u demo načinu
- **Bez ključeva sve osim kripta i HistData povijesti je DEMO PODACI** (jasno označeno na svakoj kartici).
  Kripto (Binance) ne treba ključ — ako Binance nije dostupan, prikazuje se "nema podataka".
- U razvojnom okruženju mreža je bila zatvorena (samo PyPI/npm/Docker Hub), pa adapteri za Binance, Twelve Data, OANDA,
  Finnhub, RSS, Forex Factory i Anthropic **nisu isprobani uživo** — samo testovima s lažnim HTTP odgovorima.
- Push nije isproban na stvarnom telefonu (enkripcija i VAPID potpis jesu, testom kroz pywebpush).
- Fundamenti samo preko Finnhuba (SEC EDGAR i FMP nisu implementirani). Vijesti: RSS središnjih banaka + Finnhub.
- Trading live signali trebaju M5 forex podatke (OANDA ili Twelve Data ključ); bez njih rade na demo svijećama.

## 3. Što moraš napraviti
0. **GitHub**: pregledaj pull request i, ako je CI zelen, spoji ga u `main`.
1. **Ključevi** (sve besplatno, upiši u `.env`, nikad u git):
   - `OANDA_API_KEY` — demo (practice) račun na oanda.com → *Manage API Access* (za live M5 forex i Trading signale).
   - `TWELVEDATA_API_KEY` — twelvedata.com (dionice, ETF, zlato; 800 zahtjeva/dan).
   - `FINNHUB_API_KEY` — finnhub.io (vijesti o kompanijama i fundamenti).
   - `ANTHROPIC_API_KEY` — console.anthropic.com (sažeci; budžet `AI_DAILY_TOKEN_BUDGET`). Ovo je jedini plaćeni
     servis — bez ključa sažeci su automatski, bez AI-a.
2. **Push na telefon**: `make vapid` → ključevi u `.env`; aplikaciju izloži preko HTTPS-a (npr.
   `cloudflared tunnel --url http://localhost:8080`) i dodaj adresu u `CORS_ORIGINS`; na iPhoneu Safari → Dijeli →
   *Dodaj na početni zaslon*; u aplikaciji ⚙︎ → *Uključi na ovom uređaju* → *Pošalji test*. Detalji: `BLOCKERS.md` B2.
3. **Više podataka za backtest** (opcionalno, za jači zaključak): HistData M1 ZIP-ovi za USDJPY, XAUUSD, indeks
   (`BLOCKERS.md` B3).
4. Za produkciju: `APP_ENV=prod` (gasi /api/docs i odbija slab token).

## 4. Rezultat traženja strategije — **nije prošla nijedna**
- 3 predregistrirana kruga, **422 konfiguracije** (14 ICT/SMC obitelji + vlastite: trend, mean reversion, breakout,
  momentum; s varijantama izlaza, BE, parcijalnog TP-a, min. zone, HTF filtera i sesija), troškovi uključeni
  (EURUSD 1,2 + 0,3 pipa, GBPUSD 1,6 + 0,4), podjela train 2022–23 / val 2024 / test 2025.
- **0** konfiguracija s pozitivnim prosjekom R na oba instrumenta u train i validaciji; **0** nakon BH-FDR korekcije.
- Test 2025 otvoren **jednom**, deskriptivno:
  | Konfiguracija | n | Ø R | 95 % CI | prolaz |
  |---|---|---|---|---|
  | Tvoja ICT (H1 FVG → M5 sweep → CISD, 09–16, cilj najbliži swing RR≥2) | 120 | −0,16 | [−0,43; +0,13] | ne |
  | tsmom L20 H3 | 172 | +0,01 | [−0,02; +0,04] | ne |
  | tsmom L60 H3 | 172 | −0,03 | [−0,06; +0,01] | ne |
- Tvoja ICT strategija na train+val: n = 309, win 23 %, Ø −0,32 R, 95 % CI [−0,50; −0,13]; **i bez troškova je
  negativna** (−0,13 R).
- Kontrola na random walku: bez korekcije 27 "pobjednika" iz čistog šuma, nakon FDR-a 0 — protokol radi.
- Od tvojih pretpostavki pomaže M15 umjesto M5 (+0,10 R u prosjeku), prozor 09–16 i BE neznatno (+0,01 R);
  cilj na likvidnosti i parcijalni TP ≈ 0. Ništa od toga ne daje pozitivan rezultat.
- Puni izvještaj (dobar za završni rad): `docs/STRATEGY_REPORT.md`; predregistracija: `docs/EXPERIMENTS.md`.

### Dodatak: tvoja strategija v2 (iz DA/NE intervjua)
Najnoviji FVG na W/D/H4/H1 u trendu → ulazak u zonu → M5 sweep + SMT + CISD → limit na CISD, SL iza sweepa,
TP sljedeća HTF likvidnost (RR ≥ 2), 09–16, drži preko noći. Uz 1 % rizika po tradeu:

| | n | Win | RR | Ø R | Račun |
|---|---|---|---|---|---|
| 2022–23 | 242 | 19,8 % | 1 : 4,6 | −0,04 | −14 % |
| 2024 | 115 | 16,5 % | 1 : 4,9 | −0,19 | −21 % |
| 2025 (već viđena, nije čisti test) | 127 | 17,3 % | 1 : 4,9 | −0,29 | −33 % |

Bruto (bez troškova) je na nuli (+0,006 R) — najbliže od svega testiranog, ali troškovi je guraju u minus.
Aplikacija sada prikazuje **ovu** verziju (NEPOTVRĐENO). Detalji: `STRATEGY_REPORT.md` → Krug 4.

### Dodatak: Trend modul (strategija s najjačim javnim dokazima)
Trading → kartica **Trend (mjesečno)**. Pravila iz objavljenog rada (Moskowitz, Ooi & Pedersen 2012), bez
podešavanja, 18 tržišta (valute, Nasdaq, Nikkei, nafta, plin, US obveznice, BTC, ETH), besplatni podaci (FRED, Binance),
osvježavanje svaki dan, push kad se signal promijeni.

| Razdoblje | Sharpe | p | Godišnje uz 10 % volatilnosti | Max pad |
|---|---|---|---|---|
| 1950–2011 (razdoblje iz rada) | 0,71 | < 0,0001 | 6,8 % | 33 % |
| **2012–2026 (nakon objave, pravi test)** | 0,25 | 0,17 | 2,0 % | 25 % |

Replicira rad, ali **nakon objave nije statistički dokazano profitabilna** → NEPOTVRĐENO. Detalji: `STRATEGY_REPORT.md`.
Podatke osvježava `python scripts/fetch_trend_data.py` (ili worker svaku noć).

### Noćno traženje (dok si spavao) — rezultat
- Probao sam **56 novih konfiguracija** (ukupno 482): tvoja v2 preformulirana na 16 načina, dodan **orderflow**
  (stvarna taker-buy delta s Binancea, BTC/ETH), čiste orderflow strategije i trend na kriptu. Sve predregistrirano.
- **Nijedna nije dokazano profitabilna** po pravilima zadanim unaprijed. Orderflow nije pomogao.
- **Najbolji nalaz: dnevni trend na BTC i ETH** (long ako je cijena viša nego prije 60 dana, short ako je niža;
  SL 2×ATR, trailing 3×ATR): 2020–2026 **87 tradeova, win 53 %, Ø +0,70 R po tradeu**, pozitivan i na zapečaćenom
  testu 2025–26 (+1,28 R, ali samo 22 tradea). Oznaka NEPOTVRĐENO dok ga forward test ne potvrdi.
- U aplikaciji: Trading → **Kripto trend (D)** — trenutna pozicija, zadnji tradeovi i statistika; push kad se otvori novi trade.
  Radi sa stvarnim Binance cijenama bez ključa.

### Forward test (od 1. 12. 2026.)
Prati se **19 zaključanih strategija**: sve kombinacije tvoje (M5/M15/H1 × TP 1:2 / 1:3 / HTF likvidnost × sweep wick /
zatvori natrag) + kripto dnevni trend, na novim podacima; rezultat je u aplikaciji (Trading → **Forward test**) i u `forward/REPORT.md`.
**Da radi bez tvog računala:**
1. Spoji PR u `main` (zakazani GitHub workflowi rade samo s glavne grane).
2. GitHub → repo → Settings → Secrets and variables → Actions → *New repository secret*: `OANDA_API_KEY`
   (OANDA practice račun → *Manage API Access*). Bez njega se prati samo kripto.
3. GitHub → Actions → *Forward test* → *Run workflow* (prvi put ručno); dalje svaku noć u 00:23 UTC sam.
   Dnevnik se sprema na granu `forward-test`.
Napomena: Binance ponekad blokira GitHubove (US) servere — ako u izvještaju piše "nedostupno", kripto dio forward
testa radit će u aplikaciji (worker) na tvom računalu.

### Druga noć (2.–3. 12. 2026.) — što je napravljeno dok si spavao
**Tvoja strategija (iz tvojih videa i slika):**
- Ugrađeno sve što si rekao: prioritet većeg TF FVG-a, narativ/entry mapiranje (W→H4/M15, D→H1/M5, H4→M15, H1→M5),
  tvoj CISD (fitilj sweepa prethodnu svijeću, tijelo zatvori iza nje), TP prvi liquidity, "čisti trade"
  (prvi dodir svježe zone, prva sesija), sweep **značajne (H1) likvidnosti**. Tvoj trade (2) od 29.10.2025. kod sada
  uzima gotovo točno kao ti (ulaz 1,16563, SL 1,1666, TP 1,16255) — ali samo ako dopustimo cijeli dan (CISD u 18:30).
- Testirano **224 nove varijante** na forexu (EURUSD/GBPUSD), kriptu (BTC/ETH) i **zlatu** (PAXG). Rezultat:
  **nijedna nije profitabilna**; što su pravila bliže tvojima, to je manje tradeova (s H1 likvidnošću 0,04–0,3 tjedno).
- Tvoji ciljevi (≥ 5 ili 20 tradeova tjedno, win ≥ 60 %, RR ≥ 1:2): od 179 testiranih strategija s ≥ 5 tradeova
  tjedno **nijedna nije pozitivna ni ima win ≥ 60 %**. Takva strategija bi zarađivala +0,8 R po tradeu — to nismo
  našli ni blizu (najbolje izmjereno je ~+0,1 R).

**Jedino što je prošlo pošten test: kripto dnevni trend** (zaključano pravilo, primijenjeno bez promjene na 20 coinova
koje nikad nisam gledao): 1158 tradeova 2018–2026, win 43 %, Ø +0,12 R po tradeu, p = 0,001, 15/20 coinova pozitivno.
Nije "vrhunski" (mali rub, 2024. negativna, pristranost preživjelih coinova), ne radi dokazano na zlatu ni forexu.
U aplikaciji: Trading → **Kripto trend (D)** sada prati **22 coina** (~2,7 tradea tjedno) i nalazi se u forward testu.

**Što trebaš odlučiti / poslati:**
1. Za trade (2): uzimaš li tradeove i **izvan 09–16** (CISD je bio u 18:30)?
2. Smije li sweep ići **izvan zone** (iznad/ispod FVG-a) dok se zona ne poništi zatvaranjem?
3. Je li "značajna likvidnost" = H1 swing, ili nešto drugo (high/low dana, Asia, London)?

### Strategija koja radi (2. 12. 2026.)
**Kripto dnevni trend** je prošao pošten test **dvaput**, na dva neovisna skupa od 20 coinova koje nikad nisam gledao
(+0,122 R i +0,118 R po tradeu, p = 0,001 i 0,004). Na 42 coina: **~5,8 tradeova tjedno**, win 43 %.
Uz **0,25 % rizika po tradeu** ≈ 12 % godišnje, najveći pad ≈ 24 % (2024. ≈ −21 %). Win rate nije 60 %, ali je to jedina
strategija s ponovljenim dokazom. U aplikaciji: Trading → **Kripto trend (D)** (42 coina) + forward test.
Nemoj koristiti 1 % po tradeu: pozicije se otvaraju istovremeno i kreću zajedno (pad do −68 %).

### Treća noć (2.–3. 12. 2026.) — lab uči iz videa + rad 24/7
**Novi ekran: LAB → Učenje iz videa (Baza znanja).** Dodaš link videa + transkript (YouTube: ⋯ → Prikaži transkript →
kopiraj), objavu s X-a ili screenshot analize. Lab:
1. pronađe pojmove iz rječnika (~55: ICT/SMC, MMXM, CRT, Judas/Po3, ali i RSI, MACD, prosjeci, Bollinger, proboji,
   mean reversion, momentum, Wyckoff…);
2. raspiše strategiju (s ANTHROPIC_API_KEY to radi Claude, inače rječnik) i napiše je kao kod od postojećih detektora,
   s varijantama i kombinacijama (sesija, likvidnost, ulaz FVG/CE/OTE, izlaz, filtar dnevnog biasa);
3. radnik je testira svaki sat i cijelu noć (EURUSD/GBPUSD 2022–24, troškovi, n ≥ 30 i Ø R > 0 u svakoj ćeliji, BH-FDR);
4. u **07:05** šalje jutarnji izvještaj na mobitel; „Automatiziraj“ je dopušten samo za ono što prođe, i daje samo signale.

Što **ne** radi i zašto: automatsko skidanje transkripata s YouTubea i čitanje X-a scraperom zabranjuju njihovi
uvjeti korištenja (a X API za čitanje se plaća). Zato lab čita samo ono što mu daš i, uz besplatni `YOUTUBE_API_KEY`,
javni naslov i opis novih videa praćenih trejdera (službeni API). Trejderi su upisani (ICT, ApolloMMXM, MMXM Trader,
Sir Pickle, TTrades, Smart Money Balkan); za Sir Pickle i Smart Money Balkan lab ne zna strategiju dok ne dodaš transkript.
Pojmovi bez koda (order block, breaker, unicorn, VWAP, trend linije…) su označeni „nema građevnog bloka“ — ne testiraju
se izmišljeno; pošalji mi transkript i dopišem detektor.

**Krug 23 (modeli mentora): 0 prolaza od 339.** Novi detektori: ICT 2022 model (sweep → MSS s FVG-om → ulaz FVG/CE/OTE),
MMXM aproksimacija, Judas swing / Power of 3, CRT + CISD (fraktalni), RSI i MACD. Najbolji: ICT 2022, London, sweep PDH/PDL,
H4 trend → +0,55 R ali samo 39 tradeova u 3 godine — i slučajni hod daje +0,51 R, dakle šum. Probni krug Baze
znanja (ugrađeni sažetci + probna bilješka s RSI/MACD/Bollinger/proboj: 17 strategija, 224 varijante): 0 prolaza. Detalji: `docs/EXPERIMENTS.md` „Krug 23“.

**24/7:** da vijesti, prilike i obavijesti rade i kad je laptop ugašen, aplikacija mora biti na stalno upaljenom
serveru. Upute korak po korak (besplatni Oracle Cloud server + besplatna DuckDNS domena + HTTPS): `docs/SERVER_24_7.md`.

## 5. Poznata ograničenja i rizici
- Samo dva korelirana instrumenta i 4 godine; mali rubovi (< 0,1 R) se ne mogu pouzdano otkriti s jednom godinom testa.
- **Test godina 2025 je potrošena** — svaka nova ideja treba novu, neviđenu godinu podataka.
- Spread je modeliran konstantno; u vijestima je stvarni veći.
- ICT pojmovi su definirani eksplicitno (EXPERIMENTS.md) — druga definicija je nova hipoteza, ne "popravak".
- Pravila skenera (KUPNJA/DRŽI/PRODAJA) nisu backtestirana; to su objašnjive heuristike, informativne.
- Jedan korisnik u v1 (token); shema je spremna za više korisnika. Rate-limit je u memoriji procesa (jedan api kontejner).
- Ništa ovdje nije financijski savjet; aplikacija ne trguje i ne obećava zaradu.

## Četvrta runda: Fundamentalna analiza, Kvantitativne financije, Isplativost parova, Footprint
U izborniku LAB su dva nova ekrana:
- **Fundamentalna analiza** (`/fundamentalna`): reakcija EURUSD, GBPUSD i zlata na CPI, NFP, PPI, PCE, maloprodaju,
  BDP, JOLTS, zahtjeve i FOMC (stvarna vremena objava iz FRED kalendara). Prikazuje uzorke A/B/C, Reversal Ratio,
  volatilnost prije i poslije, graf svake objave, CPI model iznenađenja i nadolazeće objave. Radi stalno: radnik
  ~1 h nakon svake objave izmjeri reakciju. Prognoze (konsenzus) možeš učitati CSV-om.
- **Kvantitativne financije** (`/kvant`):
  - *Isplativost parova*: upišeš npr. EURUSD i USDCHF (ili BTCUSDT i ETHUSDT, ili dvije dionice) i dobiješ korelaciju,
    kointegraciju, poluvrijeme, ADF, backtest izvan uzorka s troškovima, procjenu držanja i presudu.
  - *Ulaganje: koliko držati*: za dionicu, ETF ili kriptu povijesni povrat držanja 1 mj, 3 mj, 6 mj, 1 god i 2 god
    (medijan, loših i dobrih 10 %) i koje je trajanje povijesno imalo najbolji omjer. Isto je na ekranu Ulaganja.
  - *Footprint i order flow*: uživo footprint chart (bid × ask po cijeni, delta, CVD, POC, value area, neravnoteže)
    za kriptu s Binancea. FX nema pravi volumen, pa za njega piše „nema podataka“.
  - *Rezultati laba* i *Objašnjenja* (stat. arbitraža, RV, mean reversion, momentum, Deflated Sharpe, Kelly, Hawkes).
Iskren rezultat: **nijedno pravilo nije prošlo** (vidi `docs/EXPERIMENTS.md`, krugovi 24 i 25). Volatilnost oko vijesti
i grupiranje šokova su stvarni i korisni za rizik, ali smjer nakon objave, parovi, order flow i momentum nakon troškova i
korekcije za višestruko testiranje nemaju dokazan rub. Sve je „Informativno, nije financijski savjet“.

## Peta runda: svatko radi svoju strategiju (korisnici, sva tržišta, signali, forward test)
**Korisnici** (Postavke → Korisnici, vidiš samo ti kao admin): upišeš ime i klikneš *Dodaj korisnika*. Aplikacija prikaže
token **samo jednom** (sprema se samo njegov hash). Pošalji ga osobi privatno; ona ga upiše u Postavke → Pristupni token.
Možeš osobu isključiti, dati joj novi token ili je obrisati. Nema javne registracije. Svatko vidi samo svoje tradeove,
strategije i signale. Ti si admin jer je tvoj token `API_TOKEN` iz `.env`.

**Kako napraviti strategiju** (svaki korisnik):
1. *Backtesting → Na suho*: izaberi tržište (EURUSD, GBPUSD, BTC, ETH, SOL, BNB, XRP, **zlato PAXG**, a dionice/ETF
   dnevno ako imaš izvor bez DEMO podataka, npr. besplatni `TWELVEDATA_API_KEY` u `.env`) i dan. Budućnost je skrivena.
   Odradi ~10 tradeova: KUPI/PRODAJ → klik STOP → klik CILJ → svijeće naprijed.
2. *Generiraj strategiju i kod*: kod izmjeri što tradeovi imaju zajedničko i nađe postavke koje ih ponavljaju.
3. *Spremi u Moje strategije*: pokreće se backtest **70/30** na cijeloj povijesti (prvih 70 % in-sample, zadnjih 30 %
   out-of-sample). Može i bez tradeova: *Moje strategije → + Nova*.
4. *Uključi signale*: motor svakih 5 min gleda zatvorene svijeće i šalje push **samo tebi**. To je forward test.
5. **Faza 4 (nalozi) je zaključana.** Ekran pokazuje napredak prema unaprijed zadanim kriterijima (30 zatvorenih
   signala, Ø R > 0, p < 0,05). I kad se ispune, nalozi se ne šalju dok to izričito ne odobriš i dok se ne napravi i
   provjeri poseban kod. Najviše 5 uključenih strategija po osobi.

Stara „aktivna strategija“ (jedna za sve) sada je tvoja strategija u *Moje strategije* (premješta se sama pri prvom
pokretanju radnika). Zajednička strategija iz laba i dalje šalje svoje signale svima.

**Server**: nakon `git pull` pokreni `docker compose up -d --build`; api pri pokretanju sam napravi migraciju baze
(`alembic upgrade head`), a worker dobije novi posao „Moje strategije“. Kripto povijest se skida s Binance javnih podataka i sprema u `backend/lab/output/cache/history` (jednom po
mjesecu). Ništa se ne plaća i ne treba ključ. Sve je „Informativno, nije financijski savjet“.

## Šesta runda: pouzdanost, kontrole, izazovi, sigurnost, poglavlje „Rezultati"

**Što je novo i gdje je:**
- **SUSTAV → Zdravlje sustava** (`/sustav`): svaki posao workera (zadnji uspjeh, trajanje, greške), signali po danu, popis
  backupa i gumb „Napravi backup sada". Ako posao kasni ili 3× padne, dobiješ push (kategorija SUSTAV). Backup baze svaki
  dan u 02:19 UTC, čuva se 30 dana (upute za vraćanje: `docs/SERVER_24_7.md`).
- **Moje strategije**: uz backtest 70/30 sad stoje **kontrole** (isti tradeovi u suprotnom smjeru, ulazi u nasumično
  vrijeme). Ako strategija nije bolja od tih kontrola, piše „Nije bolje od slučaja". Forward test ima **pojas iz backtesta**
  (je li uživo u skladu s očekivanim), kontrolu suprotnog smjera uživo i **kvalitetu izvršenja** (kašnjenje, slippage).
  Kriteriji za fazu 4 nisu promijenjeni; faza 4 i dalje zaključana.
- **Izvoz** (Moje strategije, lijevo): tvoji tradeovi i signali kao CSV (Excel) i **poglavlje „Rezultati" (.md)** za
  diplomski, generirano iz baze (backtest, kontrole, forward, pouzdanost sustava, ishodi lab krugova).
- **Backtesting → Generiraj**: „Koliko je izbor siguran?" (bootstrap: koliko često bi pobijedila ista postavka s malo
  drukčijim tradeovima) i uz svaki trade gumb **Usporedi**: chart s tvojim ulazom (žuto) i najbližim signalom koda (plavo).
- **Backtesting → Izazovi**: ti (admin) zadaš tržište i TF, aplikacija izabere nasumičan dan koji nitko ne zna. Svi tradaju
  iste svijeće, datum je skriven (vidi se samo sat), a ljestvica uspoređuje rezultat.
- **Sigurnost**: 20 krivih tokena s iste IP adrese u 10 min → ta IP je blokirana 15 min. **Postavke → Dnevnik radnji**
  (samo admin): dodavanje ljudi, novi tokeni, uključivanje signala, blokirane prijave.
- **Testovi**: 13 novih backend testova (ukupno 179) i 8 e2e testova u pregledniku (`cd frontend && npm run e2e`,
  API je u njima lažiran, nema stvarnih podataka). CI ih sad pokreće.

**Iskreno:** kontrole su stroge. Na provjeri (Donchian H4, BTC+ETH) strategija **nije** bolja od slučaja (p 0,60 i 0,61),
što se slaže s ranijim nalazom da ta strategija ne prolazi. Ništa od ovoga ne obećava zaradu. Informativno, nije
financijski savjet.

## Sedma runda: jednostavniji izbornik

Izbornik je podijeljen tako da svaki ekran ima jednu jasnu svrhu:

| Grupa | Ekran | Što radi |
|---|---|---|
| TRŽIŠTE | Tržišta, Chart | kao prije |
| | **Signali** | spojeni Signali + Puls tržišta. Upišeš element (npr. „SP500“, „zlato“, „bitcoin“) u tražilicu umjesto traženja po listi. Na vrhu sažetak: cijena, tehnika, vijesti i fundamenti, rizik. Prekidač Tehnika / Vijesti i fundamenti. |
| | Ulaganja | kandidati + kartica **Trend strategije** (validirane trend strategije koje su bile na ekranu Strategije) |
| | **Vijesti i makro** | vijesti (klik na naslov ili „Čitaj“ otvara cijeli sažetak) + kartica Makro pokazatelji |
| ANALIZA | **Fundamentalna analiza** | upišeš bilo koji element i dobiješ makro, fundamente tvrtke (SEC, samo dionice), COT, vijesti za 3/14/30 dana koje možeš pročitati i povijest ocjena |
| | **Kvantitativna analiza** | jedan element, bilo koji: prinos, volatilnost, najveći pad, trend ili povrat na sredinu (omjer varijance), momentum, dva jednostavna pravila izvan uzorka, koliko ga je povijesno vrijedilo držati, order flow za kripto. Parovi su uklonjeni. |
| | Učenje iz videa | kao prije |
| STRATEGIJE | **Moj laboratorij** | izgled „stanica“, ali sad pokazuje tvoj stvarni put iz baze: tradeovi na suho → strategija iz tradeova → spremljena → backtest 70/30 → kontrole slučaja → forward test → Faza 4 (zaključano). Uvijek kaže sljedeći korak i vodi na pravi alat. |
| | Backtesting, Moje strategije | kao prije |
| | **Točnost** (popravljeno) | vidi dolje |

Uklonjeno: stari Laboratorij (samo animacija), Krivulje kapitala, Strategije. Stari linkovi i push obavijesti preusmjeravaju na nove ekrane (`/puls` → Signali, `/krivulje` → Moj laboratorij, `/makro` → Vijesti i makro, `/strategije` i `/trading` → Moje strategije).

**Zašto je Točnost bila prazna:** bez `TWELVEDATA_API_KEY` dionice i ETF-ovi su DEMO, pa se njihove preporuke (ispravno) ne broje. Uz to se uspoređivalo s DEMO cijenom SPY-a, što je bio pravi bug: sad se usporedba s S&P 500 radi samo kad je SPY stvarna cijena, inače se mjeri samo je li smjer bio točan. Ekran sad piše zašto je nešto prazno i prikazuje forward test tvojih strategija.

### Alati za crtanje na Chartu

Lijevo od charta (tipka u zagradi bira alat, Esc odustaje, Ctrl+Z poništava zadnji crtež):

- **Trend linija (T)** i **Zraka (Z)**, linija produžena udesno; uz kraj piše promjena u %.
- **Horizontalna linija (H)** i **Pravokutnik / zona (R)**, uz raspon cijena.
- **Fibonacci (F)**: klikni početak pa kraj poteza; razine 0 · 0,236 · 0,382 · 0,5 · 0,618 · 0,786 · 1.
- **Long (L) / Short (S) pozicija**: klikni ulaz, stop pa cilj (cilj određuje i desni rub). Pokazuje stop i cilj u %, R:R i je li cijena nakon ulaza prvo pogodila cilj ili stop. Ako su oba u istoj svijeći, računa se stop.
- **Mjerenje (M)**, **Bilješka (N)** i **Gumica (E)**, koja briše crtež na koji klikneš.
- **Magnet** lijepi točku na open/high/low/close svijeće. Dok crtaš, oblik se vidi uživo.
- Crteži se spremaju po korisniku i elementu. Element biraš tražilicom.
- Alat „Spremi trade u ručni backtest“ ostaje za tradeove na suho.

### Pregled

Pregled sad ima **Trenutnu strategiju** (aktivna ili zadnja: backtest, forward test X/30, sljedeći korak) i **Povijest signala** (zadnjih 100: tvoje strategije i zajednička, s fazom i rezultatom u R, filter Svi / Moji / Zajednički). Klik na red otvara Signale za taj element.

## Osma runda: alarmi, indikatori, dnevnik uz signale, tjedni izvještaj, prvi koraci

- **Alarmi iz crteža**: na Chartu alat Alarm (A). Klikneš horizontalnu liniju, trend liniju, zraku ili zonu i ona dobije oznaku 🔔.
  - Svakih 5 minuta radnik provjerava cijenu.
  - Kad je cijena probije (ili uđe u zonu), dobiješ push jednom i alarm se sam gasi (🔕 okinuo).
  - Trend linija i zraka se za alarm produžuju do sadašnjeg trenutka.
  - Ponovni klik na crtež opet uključuje alarm.
- **Indikatori** iznad charta: EMA 20/50/200, VWAP (dnevni), RSI 14 i Volumen. Pamte se u pregledniku. VWAP i volumen trebaju volumen (kripto, dionice); forex izvori ga nemaju.
- **Dnevnik uz signale**: u Povijesti signala (Pregled) svaki signal ima „zabilježi“: ušao / preskočio / propustio, razlog (brze oznake + bilješka) i tvoj rezultat u R ako se razlikuje.
  - **Disciplina** (Pregled i Portfelj i dnevnik) uspoređuje prosjek svih signala, tvojih tradeova i preskočenih.
  - Ocjena ide tek od 10 zabilježenih zatvorenih signala.
- **Tjedni izvještaj**: push nedjeljom oko 19 h. Sadrži signale tjedna, Σ R, forward test, nezabilježene odluke, važne objave idućeg tjedna i sljedeći korak. Isti sažetak je na Pregledu („Ovaj tjedan“).
- **Kalendar**: push 60 minuta i 15 minuta prije važne objave. Na Pregledu je odbrojavanje („Važne objave“).
- **Prvi koraci** na Pregledu: tri koraka za novog korisnika, iz stvarnog napretka. Nestaju kad su gotovi ili kad klikneš Sakrij.
- **Za rad**: `docs/USABILITY.md` je protokol provjere upotrebljivosti (zadaci, mjere, SUS upitnik, prazna tablica rezultata).
- Nova tablica `signal_decisions` (migracija 0014) se primjenjuje sama pri `docker compose up -d --build`.

## Deveta runda: izvori bez grešaka, Točnost, Jezgra na vrhu, chart, alati u Backtestingu, „Što znači“

- **KALENDAR (429 Too Many Requests):** Forex Factory blokira ako se čita prečesto. Aplikacija ga sada čita
  najviše svakih 3 h (datoteka se mijenja otprilike jednom tjedno). Ako izvor ipak odgovori 429, čeka 2 h, a
  kalendar koji je već u bazi ostaje vidljiv. Status piše „ok · zadnje čitanje …“, a ne grešku.
- **FRED · MAKRO (read operation timed out):** javni CSV je ponekad spor. Sada se čita kraća datoteka (zadnjih
  500 dana), s duljim čekanjem (30 s) i jednim ponovnim pokušajem. Ako jedna serija i dalje ne stigne, ostaje
  zadnja dobra vrijednost (označena kao stara), pa makro ocjena ne nestaje.
- **Točnost:** ekran je bio prazan jer se mjere samo preporuke KUPI/PRODAJ. Uz malo izvora sve su preporuke bile
  DRŽI/NEMA. Sada ekran pokazuje:
  - **Prikupljeno do sada:** koliko je preporuka zabilježeno i kada stižu prvi rezultati (1, 5 i 20 dana);
  - **Smjer ocjene:** je li cijena krenula u smjeru ocjene i kad je ocjena bila preslaba za KUPI/PRODAJ
    (slabije mjerilo, ali dolazi puno ranije);
  - objašnjenje zašto je prazno i gumb „Pokušaj ponovno“ ako se ekran ne učita.
- **Pregled:** Jezgra (animacija izvora i signala) je prva, preko cijele širine, a sve ostalo je ispod nje.
- **Chart se više ne gasi:**
  - pravi uzrok bio je odgovor „nema podataka“ bez nekih polja, što je rušilo ekran; to je popravljeno;
  - crtanje se ne može srušiti jednom lošom svijećom;
  - ako ekran ipak padne, sam se ponovno pokrene (do 3 puta).
- **Timeframeovi na chartu:** M1, M5, M15, M30, H1, H2, H4, D, W i MN. M30 se slaže iz M15, H2 iz H1, a W i MN iz
  dnevnih svijeća.
- **Backtesting (replay) ima iste alate za crtanje kao Chart:**
  - alati: linija, zraka, horizontala, pravokutnik, Fibonacci, long i short pozicija, mjerenje, bilješka i
    brisanje, uz magnet, poništi (Ctrl+Z) i iste prečace na tipkovnici;
  - crteži se spremaju posebno za svaki replay (ne miješaju se s live chartom);
  - ishod long/short pozicije računa se samo iz svijeća koje su već prikazane, pa budućnost ostaje skrivena;
  - kad postavljaš STOP/CILJ za trade, alati se miču s puta.
- **„Što znači“ uz svaku vijest:** ispod svake vijesti (Fundamentalna analiza, Vijesti i makro, Ulaganja, Tržišta)
  piše jednostavnom rečenicom što ta vijest obično znači za taj element. Primjeri:
  - „Vijest zvuči strože za USD → obično jači dolar → EURUSD češće ide DOLJE.“
  - „Zvuči kao dobre vijesti (odobrenje, priljev) → to obično gura BTCUSDT GORE.“

  Rečenica se gradi iz istih pravila kao i ton vijesti. Ne obećava ništa; ovo je informativno, nije financijski
  savjet.

## Deseta runda: „bot“ kao Hermes, ali po našim pravilima

Hermes (Nikola Janjić) je zatvoreni, plaćeni intraday bot. Sam otvara pozicije na cTrader računu, trguje metalima,
naftom i US indeksima, još je u kalibraciji i nema javnih provjerljivih rezultata. Ne možemo ga ubaciti: kod je
zatvoren, plaćen je, a sam izvršava naloge (kod nas je to zaključano). Umjesto toga, aplikacija sada ima dva dijela.

**1. Prop-firm zaštita (Pregled → „Prop-firm zaštita“)**
- Pravila po korisniku, s mogućnošću promjene (gumb „Pravila“):
  - dnevni gubitak (zadano 4 %) i ukupni gubitak od početka izazova (zadano 8 %);
  - najviše tradeova dnevno (3) i pauza do sutra nakon 3 gubitka zaredom;
  - bez signala 15 min prije i poslije važne vijesti za tu valutu (zlato, nafta, indeksi i kripto prate USD);
  - rizik po tradeu (0,5 %).
- Računa se iz tradeova upisanih u „Portfelj i dnevnik“, uključujući rizik koji je još otvoren. **Upiši svaki trade.**
- Kad je granica dosegnuta, signal se **ne šalje kao ulaz**. Dobiješ jednu poruku dnevno s razlogom. Signal se i dalje
  bilježi za forward statistiku, pa rezultati ostaju pošteni.
- Push uz signal sada piše i veličinu pozicije za tvoj rizik (npr. „veličina ~0,25 lot (rizik 0,5 % = 50 EUR)“).
  Za račun u EUR treba stvarni tečaj EUR/USD; bez njega veličina se ne piše.

**2. Intraday bot za zlato, naftu, S&P 500 i Nasdaq 100 (Moj laboratorij → „Intraday bot“, krug 27)**
- Na zlatu (PAXG) i forexu već je testirano oko 2110 intraday pravila i **nijedno nije prošlo**. Zato ne izmišljamo
  novo pravilo, nego istih 221 već zapisanih pravila (ORB i modeli mentora) testiramo na pravim minutnim podacima za
  XAUUSD, WTI, US500 i US100, svako tržište posebno. Kriteriji su zapisani u `docs/EXPERIMENTS.md` **prije** podataka.
- **Što treba od tebe:** besplatne HistData M1 datoteke za 2022, 2023 i 2024 (histdata.com → ASCII ili MetaTrader → 1 Minute Bar
  Quotes: XAUUSD, WTIUSD, SPXUSD, NSXUSD). Stavi ih u `data/histdata` i pushaj na granu (kao EURUSD/GBPUSD datoteke). Ovaj cloud nema pristup
  histdata.com, zato ih treba skinuti ručno.
- Zatim pokreni:
  - `cd backend && python -m lab.cfd status`
  - `python -m lab.cfd search`
  - `python -m lab.cfd search --dataset rw` (kontrola na slučajnom hodu)

  Rezultat se prikazuje u Mojem laboratoriju. Ista tržišta odmah postaju dostupna i za replay i backtest.
- Ako nešto prođe, i dalje je **NEPOTVRĐENO**. Ide u forward test: signali stižu kao push s ulazom, stopom, ciljem i
  veličinom, a ti odlučuješ hoćeš li ući. Za live signale na tim tržištima treba izvor svijeća od 5 min u stvarnom vremenu
  (npr. Twelve Data ključ u `.env`, ako tvoj plan pokriva ta tržišta).

## Jedanaesta runda: dubinska analiza (Makro · Opcije · Order flow + statistika)

**Gdje:** Fundamentalna analiza → upiši element (npr. EURUSD) → kartica **„dubinska analiza“** (sada je zadana).

- **Makro = zašto.** Kako prinosi SAD (FRED DGS2, realni prinos DFII10) i dolar djeluju baš na taj element, COT i važne objave za njegove valute u idućih 7 dana.
- **Opcije = gdje.** Besplatno postoje samo BTC i ETH opcije (Deribit javni API): max pain, call zid (otpor), put zid (podrška), omjer put/call. Za FX, indekse i zlato GEX i skew su samo u plaćenim servisima, pa piše „nema besplatnog izvora“. Ništa se ne izmišlja.
- **Order flow = kada.** Profil volumena iz svijeća (POC, VAH, VAL) za 5 i 60 dana i gdje je cijena po Auction Market Theory: iznad VAH, ispod VAL ili unutar (balans). Ako izvor nema volumen, profil se računa iz vremena na cijeni i tako je i označen.
- **„Samo kad se sva 3 slažu“.** Na vrhu piše slažu li se stupovi. Ako nedostaje opcijski stup (sve osim BTC i ETH), nikad ne piše da je ulaz u redu.
- **Kratkoročno (dani do tjedan) i dugoročno (mjeseci).** Smjer GORE, DOLJE ili NEUTRALNO dobiva se iz više faktora (D, H4 i W bias, order flow, vijesti, makro, COT, SMA 200, moment). Uz smjer piše cilj (najbliža razina unutar 1σ), razina poništenja i vjerojatnost da cijena dođe do cilja prije poništenja.
- **Matematika.** Dnevna i godišnja volatilnost, rasponi ±1σ i ±2σ za dan, tjedan, mjesec i 3 mjeseca, vjerojatnost dodira svake ključne razine (PDH, PDL, PWH, PWL, 20D max i min, SMA 200, POC, VAH, VAL, opcijski zidovi) i vjerojatnost „prvo gore ili prvo dolje“. Dodana je i povijesna reakcija na 20-dnevne ekstreme, s n i p-vrijednošću, uz oznaku „nije značajno“ kad je tako.
- Vjerojatnosti računa model slučajnog hoda. To nije prognoza. Sve je **NEPOTVRĐENO**. Informativno, nije financijski savjet.

## Dvanaesta runda: Agentski stol (krug 28)

**Gdje:** Analiza → **Agentski stol**. Upiši element.

- **Bik** skuplja argumente za rast, **Medvjed** za pad. Svaki faktor dubinske analize daje bod, a order flow (5 dana) i makro daju 2.
- **Risk manager** može staviti **veto**: DEMO podaci, važna objava u idućih 24 h, omjer nagrada/rizik ispod 1 ili prop-firm zaštita. Uz presudu piše i veličina pozicije.
- **Sudac** gleda neto (Bik − Medvjed). KUPI ili PRODAJ tek kad je neto barem 4 i nema veta. Inače je presuda BEZ POZICIJE. Uz smjer piše cilj, poništenje i R:R za 5 dana.
- Agenti nisu AI. To su fiksna pravila, bez plaćenih servisa i bez izvršavanja naloga.
- **Mjerenje:** svaki dan u 21:43 UTC radnik donosi presudu za EURUSD, GBPUSD, XAUUSD, BTCUSDT, ETHUSDT, SPY, VWCE i AAPL, a svaki sat zatvara presude koje su gotove (cilj, poništenje ili istek nakon 7 dana). Usporedba je s bacanjem novčića. Kriterij je zapisan unaprijed u `docs/EXPERIMENTS.md` (krug 28): tek nakon 100 zatvorenih presuda, Ø R > 0 (p < 0,05) i bolje od novčića. Do tada stol ostaje **NEPOTVRĐENO**.
- Nova tablica u bazi (`agent_verdicts`) napravi se sama pri pokretanju (alembic 0016).

## Trinaesta runda: biram koje strategije mi šalju signale

**Gdje:** Signali → **Tehnika** → panel „Strategije koje mi šalju signale“.
- **Zajedničke strategije** (Markova intraday, Kripto dnevni trend, Trend 12 mjeseci): kvačicom uključiš ili isključiš njihove push signale. Postavka je spremljena po korisniku (alembic 0017).
- **Moje strategije:** kvačica uključi ili pauzira strategiju (najviše 5 aktivnih), kao u Moje strategije.
- Isključena strategija i dalje se računa i papirnato mjeri. Samo ti ne šalje push. Naloga nema.

## Četrnaesta runda — tvoja strategija (Markova v4) i Backtesting chart
- **Pravila (kako si ih opisao)**: bias = najnoviji H4 FVG, vrijedi samo od FVG-a (IRL) do prve vanjske likvidnosti
  (ERL). Čeka se prvi dodir FVG-a, zatim u 3 h CISD + SMT na M15, pa M30, pa M5. Limit na CISD, SL iza ekstrema,
  TP = ERL, bez break-evena, cijeli dan. SMT: EURUSD ↔ GBPUSD, US500 ↔ US100, BTC ↔ ETH.
- **Backtest (krug 29, kriteriji zapisani prije)**: ne prolazi ni na jednom tržištu. Pogađa ~1 od 7 tradeova
  (dobitni ~+3 R), a slučajni hod daje isti oblik. Detalji u `docs/EXPERIMENTS.md`.
- **U aplikaciji**: Backtesting → Backtest pravila → „Markova v4“ → Pokreni. Uz svaki trade gumb **Setup** crta
  H4 FVG, dodir, CISD, ulaz, SL i ERL na M15 svijećama, da provjeriš vidi li kod isto što i ti.
- **Signali**: ako je spremiš u Moje strategije, šalje signale samo tebi (forward test, NEPOTVRĐENO). Nalozi zaključani.
- **Backtesting replay**: loše svijeće se preskaču; ako chart ipak pukne, sam se ponovno pokrene i pokaže grešku.
- Nakon `git pull` uvijek `docker compose up -d --build` (frontend se gradi u Dockeru).

## Petnaesta runda — kripto trend na drugim tržištima i slijepi test tebe
- **Krug 33 (trend na 14 tržišta iz FRED-a: valute, indeksi, nafta, plin, zlato…)**: na cijeloj povijesti od 1970-ih
  +0,11 R po tradeu (4522 tradea, p 0,005), ali kriterij zapisan prije bio je razdoblje **od 2012.**, a tamo je
  −0,06 R (1580 tradeova). Ne prolazi. Po desetljećima: 1970-e +0,58, 1980-e +0,40, 1990-e +0,17, 2000-e −0,01,
  2010-e −0,06, 2020-e −0,10. Trend je nekad radio, a zadnjih ~25 godina na tim tržištima više ne radi.
- **Krug 34 — slijepi test (Backtesting → „Slijepi test (ja)“)**: „Započni slijepi test“ izabere nasumično tržište i
  dan. Datum je skriven, a svijeće se otkrivaju jedna po jedna. Tradeaš kako inače tradeaš. Broje se samo tradeovi iz
  slijepih sesija (potpis na serveru, ne može se podmetnuti), **nakon troškova**.
- **Kriterij zapisan prije prvog tradea**: barem 50 slijepih tradeova, Ø neto R > 0 i p < 0,05. Ako prođe, tvoje oko ima
  prednost i ima smisla to pretvarati u pravila. Ako ne prođe, problem nije u kodu nego u samoj metodi.
- Preporuka: 2–5 tradeova po danu, pa „Novi slijepi dan“. Informativno, nije financijski savjet.

## Šesnaesta runda — pet strategija po tvojoj preciznoj specifikaciji (krug 35)
- **Kod**: `backend/lab/spec5/` — svaka strategija svoj modul (`donchian.py` A, `orb.py` B, `momentum.py` C,
  `meanrev.py` D, `xsec.py` E) s funkcijama `calculate_indicators`, `generate_signal`, `calculate_position_size`,
  `calculate_stop_loss`, `calculate_take_profit`, `manage_open_position`, `backtest`. Zajednička pravila u `common.py`,
  prioritet izvršavanja u `portfolio.py`. **Svi parametri** u `backend/lab/spec5/config.toml`. 30 unit testova
  (`tests/test_spec5.py`), po jedan za svako pravilo. Live trading nije razvijan.
- **Pokretanje**: `cd backend && python -m lab.spec5.run` (≈ 2 min) i `python -m lab.spec5.run --dataset rw` (kontrola).
- **Izlazi** (`backend/lab/output/spec5/`): `trades.csv.gz` (svaka transakcija: ulaz/izlaz, bruto/neto, troškovi,
  trajanje, MFE/MAE, razlog izlaza), `signals.csv.gz` (svaki signal s vrijednostima indikatora i razlogom),
  `comparison.csv`, `variants.csv` (±20 %, mreža, troškovi ×2, režim), `walk_forward.csv`, `monthly.csv`,
  `by_instrument.csv`, `by_regime.csv`, `by_volatility.csv`, `by_year.csv`, `equity.png`, `drawdown.png`.
- **Rezultat**: ni jedna ne prolazi kriterij zapisan prije testa. Najbliže je **A Donchian H4** (+0,10 R po tradeu,
  OOS +0,13 R, pozitivan na svih 7 tržišta i u svim varijantama, ali p 0,0097 umjesto < 0,0083) → NEPOTVRĐENO.
  B, C i D gube ~0,3 R po tradeu: troškovi su ~21 % rizika po tradeu, a prednosti prije troškova nema.
  E nije testiran (nema podataka bez pristranosti preživjelih). Detalji: `docs/EXPERIMENTS.md`, krug 35.
- Informativno, nije financijski savjet.

## Sedamnaesta runda — A Donchian H4 papirnato uživo (krug 36)
- **Što radi**: svaki sat (u :07) radnik dohvati svježe H1 svijeće, složi H4 jednako kao u backtestu i pusti **isti,
  zaključani kod** strategije A (Donchian 20, EMA 50/200, SL i trailing 2 × ATR, bez TP-a). Ništa se ne trguje.
- **Push**: kad se pojavi signal („NEPOTVRĐENO · ETHUSDT Trend H4: SHORT … ulaz na otvaranju sljedeće H4 svijeće,
  početni SL …“) i kad se trade zatvori (rezultat u R, neto). Isključuje se u Signali → Tehnika → „Trend Following H4“.
- **Gdje vidim**: **Točnost** → panel „Trend Following H4 · papirnato“: po tržištu otvorena pozicija, trenutni SL,
  signal na čekanju ili zašto nema podataka; broj zatvorenih tradeova prema cilju 100.
- **Tržišta**: BTCUSDT i ETHUSDT odmah (Binance, javno). EURUSD, GBPUSD, XAUUSD, US500, US100 tek kad u `.env` na
  serveru upišeš `OANDA_API_KEY` (besplatni practice račun, samo čitanje cijena; ključ nikad u chat ni u git).
- **Kriterij (zapisan prije prvog signala)**: nakon ≥ 100 zatvorenih tradeova Ø neto R > 0 i p < 0,05 → „forward
  prošao“; inače se strategija gasi. Prije 100 nema zaključka. Detalji: `docs/EXPERIMENTS.md`, krug 36.
- Nakon `git pull`: `docker compose up -d --build`.

## Osamnaesta runda — Backtesting chart: LIMIT nalog i SMT indikator
- **LIMIT KUPI / LIMIT PRODAJ** (Backtesting → Na suho): klikni cijenu limita (kupnja ispod, prodaja iznad trenutne),
  pa STOP i CILJ. Nalog čeka (narančasta isprekidana linija). Puni se kad svijeća dotakne limit (nakon gapa po
  otvaranju); ako cijena dođe do cilja prije limita, nalog se otkazuje. Na svijeći punjenja gleda se samo stop
  (konzervativno). „Otkaži limit“ ga briše. Spremljeni trade dobiva oznaku `limit`.
- **SMT**: gumb „SMT · par“ ispod charta (EURUSD↔GBPUSD, US500↔US100, BTC↔ETH). Ljubičasta točka: samo jedno od
  dvoje probilo je svoj high (SMT↓) ili low (SMT↑) zadnjih 10/20/50 svijeća. Svaka oznaka koristi samo svijeće do
  sebe (bez gledanja u budućnost). Isto pravilo kao SMT u strategiji v4. Zlato i ostala tržišta nemaju par.

## Devetnaesta runda — DXY za SMT na EURUSD/GBPUSD
- **SMT par**: na EURUSD i GBPUSD uključi SMT pa u izborniku pored gumba izaberi **GBPUSD** ili **DXY (sintetički)**.
- **DXY** se računa točno po ICE formuli iz 6 parova: 50,14348112 × EURUSD^-0,576 × USDJPY^0,136 × GBPUSD^-0,119
  × USDCAD^0,091 × USDSEK^0,042 × USDCHF^0,036 (M1, bid, poravnato po minuti). High/low su granica iz high/low
  pojedinih parova — vrlo blizu stvarnom, ali nije službeni ICE tick.
- **Obrnuta korelacija**: EURUSD gore = dolar dolje. SMT↓ = EURUSD novi high, a DXY **nije** napravio novi low;
  SMT↑ = EURUSD novi low, a DXY nije napravio novi high.
- **Dok nema podataka** chart piše „nema podataka“ i popis datoteka koje fale. Preuzmi ručno s histdata.com
  (Generic ASCII ili MetaTrader, M1, cijele godine 2022, 2023, 2024, 2025): **USDJPY, USDCAD, USDSEK, USDCHF**
  (16 ZIP-ova), stavi ih u `data/histdata/` uz EURUSD/GBPUSD i pushaj (ili kopiraj na server). Ništa se ne izmišlja.

## Dvadeseta runda — AI alati sa slika (krug 37)
Poslao si 8 slika sa 16 GitHub projekata. Testirano je sve što je besplatno i provjerljivo, kriteriji su zapisani prije testa.
- **TimesFM (Google) — smjer**: 1002 prognoze BTC/ETH/SOL za 24 h u 2026. Pogađa **48 %**, lošije od bacanja novčića;
  tradeovi gube 0,31 % po tradeu. **Ne prolazi.**
- **TimesFM — volatilnost**: bolje od standardne metode procjenjuje *koliko* će se cijena maknuti (ne *kamo*).
  **Prolazi** → Agentski stol → Risk manager za BTC/ETH/SOL piše „TimesFM očekivani 24 h pomak ±x %“. Traži veći
  Docker image: na serveru u `.env` stavi `WITH_ML=1` pa `docker compose up -d --build` (~1 GB više). Bez toga piše
  „nema podataka“.
- **Kronos**: ne prolazi. Smjer pogađa 48,9 % (lošije od bacanja novčića), 933 trejda u prosjeku −0,24 % nakon troškova.
- **smart-money-concepts (CHoCH)**: biblioteka „vidi budućnost“ ako se pusti na cijelu povijest; pošteno testirana
  daje premalo tradeova (25 izvan uzorka, Ø +0,12 R, p 0,25). **Ne prolazi.**
- **hummingbot / „Jane Street bot“**: market making gubi na naknadama prije ikakvog rizika (slika piše „no fees“).
- **ccxt / flowsurface**: delta i CVD smo testirali u krugu 25 — nema ruba. **Novo**: Kvant → (BTC/ETH…) → Order flow
  uživo → **Zidovi u knjizi naloga** (najveći nalozi ±3 %, osvježava se 15 s, bilježi povučene zidove dok je ekran
  otvoren). Samo prikaz — zidovi se povlače u sekundi i povijest im nije besplatna, pa nisu testirani kao signal.
- **RD-Agent, Gemini-TradingAgents, day-trader-skill, AI Chart Trader**: trebaju plaćeni LLM API; isto već radi
  Agentski stol. **freqtrade/hummingbot** šalju naloge (zabranjeno). **OpenBB/textual/lightweight-charts**: prikaz/
  podaci, lightweight-charts već koristimo.
- Sve u tablici: **Agentski stol → AI alati sa slika (krug 37)**. Informativno, nije financijski savjet.

## Dvadeset prva runda — Lov na strategije (krug 38, RD-Agent/freqtrade petlja)

- **Gdje:** Agentski stol → **Lov na strategije (krug 38)**. Petlja: ideja → backtest na neviđenim podacima →
  zadržavaju se samo pobjednici nakon troškova → papirnato praćenje + push "NEPOTVRĐENO · Lov".
- **Ideje** su podaci u fiksnoj gramatici (proboj, EMA trend, RSI, moment, squeeze, pullback, taker delta; stop
  k×ATR, cilj u R, max svijeća), nikad kod. Predlaže ih besplatni nasumični generator, ili **Claude** ako u `.env`
  staviš `ANTHROPIC_API_KEY` i `HUNT_LLM=1` (plaća se po pozivu). Claude vidi samo rezultate s treninga.
- **Sito:** trening 2021–2023 → validacija 2024 → jedan pogled na test 2025–11/2026. Prag p dijeli se s brojem
  svih ikad isprobanih ideja (Bonferroni), pa nasumično "nalaženje" pobjednika postaje sve teže, kako i treba.
- **Radnik:** jedna runda od 6 ideja dnevno u 03:41 UTC; pobjednici se prate nakon svake H4 svijeće. Gumb
  "Pokreni rundu" radi samo za admina.
- **Probni pogon (izvan servera, 18 ideja):** nijedna nije prošla. Najbliža: LONG proboj 41 H4 svijeće,
  +0,19 R na testu, ali p nije ispod praga.
- **freqtrade:** svaki pobjednik ima gumb "freqtrade .py" (IStrategy). Samo za **dry-run**. Pravo trgovanje
  (Faza 4) nije uključeno i traži tvoju posebnu izričitu potvrdu. Informativno, nije financijski savjet.

## Dvadeset druga runda — Vijeće 7 agenata (krug 39, sa slika "Claude is the CEO")

- **Gdje:** izbornik **Analiza → Vijeće 7 agenata** (`/vijece`), plus push "Vijeće: UZMI/PRESKOČI · EURUSD ▲".
- Za svaki novi signal s ulazom i stopom:
  - **Atlas** čita makro.
  - **Lumen** zaključa stol ±15 min oko važne vijesti.
  - **Hydra** ocijeni setup prema pravilima (RR ≥ 1,5, Agentski stol u smjeru, strategija prošla backtest; ocjena C je veto).
  - **Sentinel** primijeni tvoja prop pravila, uvijek, bez pregovora.
  - **Hephaestus** složi ulaz, stop, cilj i veličinu.
  - **Mnemosyne** sve zapiše.
  - **Hermes** donese jednu odluku.
- Hermes je Claude ako u `.env` staviš `ANTHROPIC_API_KEY` i `COUNCIL_LLM=1` (plaća se po pozivu). Inače koristi fiksno pravilo. Veto ne može poništiti nitko.
- **"Ja samo kliknem approve":** gumb "zabilježi → ušao/preskočio" na svakoj odluci. To je zapis u dnevniku. **Nalog se ne šalje**; trgovinu otvaraš sam kod brokera.
- Ako želiš točno kao na slici (0,75 % rizika, 2 gubitka = kraj, 2 trgovine dnevno), upiši to u **Prop-firm zaštita → Pravila**. Sentinel čita ta pravila.
- **Tvrdnja sa slike** ("svaki dan zelen mjesec dana na Topstep 50K") nije dokaz: ~20 dana, nepoznato koliko je računa bilo, i sam piše "not a promise". Zato vijeće mjerimo unaprijed zapisanim kriterijem: UZMI mora biti bolji od PRESKOČI (≥ 50 i ≥ 20 zatvorenih signala, Welch p < 0,05). Do tada je **NEPOTVRĐENO**. Informativno, nije financijski savjet.

## Dvadeset treća runda — bot za vijesti, Lov ICT/SMC/QT i Quarterly Theory bot

- **Bot za vijesti (krug 40)** na Agentskom stolu → "Bot za vijesti". Tri spora pravila, ulaz na dnevnom
  zatvaranju, drže se 1 ili 5 dana:
  - A: iznenađenje u US objavi (PROXY);
  - B: nastavak smjera reakcije na dan objave;
  - C: ton vijesti (GDELT).
  - A i B **nisu prošli** (n 290–591, Ø od −0,22 % do +0,08 %). C se računa kad stignu povijesni podaci o tonu.
  - Push: "NEPOTVRĐENO · Vijesti" šalje se samo za pravila koja prođu. "NIJE PROŠLO TEST" možeš uključiti u
    Signali → Tehnika.
- **Lov ICT/SMC/QT (krug 41):** isti Lov, ali na satnim svijećama.
  - Kombinira FVG, sweep, azijski sweep, BOS, killzone, QT kvartale, true open, discount i sezonalnost po satu i danu.
  - Tržišta: BTC, ETH, SOL, EURUSD, GBPUSD, zlato.
  - Pobjednik mora imati **≥ 200 trejdova na testu**.
  - Radnik testira 6 novih ideja dnevno.
- **Quarterly Theory bot:** izbornik **Analiza → Quarterly Theory bot** (`/qt`).
  - Za svako tržište i svaki ciklus (godina, mjesec, tjedan, dan, sesija) pokazuje kvartal (A, M, D, X), true open,
    što se dogodilo i što QT očekuje.
  - Push na početku svakog dnevnog kvartala, i kad London uzme stranu azijskog raspona pa se cijena vrati preko true
    opena.
  - **NEPOTVRĐENO:** QT je u krugu 20/21 pao na 144 varijante.
- **Server:** radnikova mapa (registri, papirnato praćenje) sada je na trajnom volumenu `cache`, pa se više ne briše
  kod `docker compose up -d --build`.
- Informativno, nije financijski savjet.

## Dvadeset četvrta runda — čišćenje: push samo za ono što ima smisla
- **Ostaje uključeno**: kripto dnevni trend (prošao test), Trend H4 (papirnato), lov na strategije, bot za vijesti
  (samo pravila koja prođu), trend za ulaganja, alarmi, kalendar, tvoje strategije (sada vlastita kategorija push-a).
- **Push po zadanom isključen** (ekran i dalje radi, uključuješ u Signali → Tehnika): Markova zajednička strategija
  (pala na testovima), Quarterly Theory signali (`/qt` ostaje kao karta tržišta), preporuke Pulsa tržišta iz vijesti.
- **Vijeće 7 agenata**: ugašeno i maknuto iz izbornika (odlučivalo je o signalima koji ni sami nisu prošli test).
  Agentski stol ostaje.
- Ako si neki push ranije sam uključio, tvoj izbor ostaje. Iz laboratorija se ništa ne briše.

## Dvadeset peta runda — dva nova sita u Lovu na strategije (krug 43, s TikToka „AI research lab“)
- Prije jedinog pogleda na test ideja sad mora proći još dva sita: **stabilnost** (ostaje u plusu kad joj se
  parametri pomaknu ±20 %) i **bolje od sreće** (bolja od istih signala nasumično razbacanih, 200 puta).
- Njihovih „6 od 2101 pobjednika“ bez korekcije je upravo ono što sreća daje: uz p < 0,05 očekuje se ~105 lažnih.

## Dvadeset šesta runda — Donchian trend iz javnog GitHub repoa (krug 45), ekran „Donchian trend (krug 45)“
- **Reprodukcija**: njegov kod i moj neovisni kod daju istih 4062 tradea na 10 kripto tržišta (2017–2026), u
  prosjeku **+0,15 R po tradeu nakon troškova** (on je objavio +0,17 R). Portfelj: CAGR 21 % (on 34,5 %), DD −32 %.
- **Tvoji instrumenti**: EURUSD, GBPUSD, NAS100 i US500 **ne prolaze**; zlato je dobro samo long u 2024–25 (PF 2,8,
  pravilo kaže da je to sumnjivo pa ne prolazi). USDJPY i US30 nemaju podataka.
- **Signali**: 10 kripto tržišta, papirnato: ulaz, SL, ATR, trenutni trailing stop, veličina uz 0,5 % rizika,
  statistika po tržištu. Short traži futures račun. Push kategorija „Donchian trend H4“.
