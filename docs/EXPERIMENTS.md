# Eksperimenti — predregistracija

Ovaj dokument je napisan **prije** pokretanja svakog kruga na stvarnim podacima. Kriteriji i podjela podataka se ne
mijenjaju nakon što se vide rezultati. Kod: `backend/engine/` (strategije, simulator), `backend/lab/` (laboratorij).
Popis konfiguracija u kodu: `backend/lab/experiments.py` (`ROUND1`, `ROUND2`, `ROUND3`).

## Protokol (vrijedi za sve krugove)

| Stavka | Vrijednost |
|---|---|
| Instrumenti | EURUSD, GBPUSD (HistData M1, bid). Drugi instrumenti nisu dostupni u repou (vidi BLOCKERS B3). |
| Vrijeme | HistData EST (UTC−5, bez DST) → UTC (+5 h). Sesije se računaju u Europe/Zagreb i America/New_York s DST-om. Trading dan se mijenja u 17:00 New York. |
| Timeframeovi | M5 / M15 za ulaz; H1 / H4 / D za kontekst. Viši TF se koristi samo kad je njegova svijeća **zatvorena** u trenutku odluke (`htf_index_for`). |
| Podjela | train = 2022-01-01 – 2023-12-31; validacija = 2024; test = 2025 (zapečaćen; učitava se samo naredbom `lab.run test`, koja se smije izvršiti jednom). Trade pripada razdoblju u kojem je **signal** nastao. |
| Troškovi | EURUSD: spread 1,2 pipa + slippage 0,3 pipa po market/stop izvršenju; GBPUSD: 1,6 + 0,4 pipa. Limit i TP izvršenja bez slippagea, ali preko ask/bid strane. |
| Simulacija | Odluka na zatvaranju svijeće; market ulaz na otvaranju sljedeće; na svijeći ulaza računa se samo stop; ako su stop i cilj u istoj svijeći, stop ima prednost; gap preko stopa = izvršenje na (lošijem) otvaranju; BE/trailing vrijede od sljedeće svijeće; limit nalog se poništava ako cilj dođe prije ulaza, istekom (12 svijeća, Silver Bullet 6) ili krajem dana/prozora; intraday tradeovi se zatvaraju u 17:00 NY; jedan aktivan nalog/trade po instrumentu i strategiji. |
| Zaštita od mikro-stopova | Stop mora biti ≥ 2 × ukupni round-trip trošak, inače se signal odbacuje (pravilo motora, fiksno). |
| R | (izlaz − ulaz) × smjer / planirani rizik, gdje je planirani rizik |planirani ulaz − stop| (troškovi smanjuju R). |
| Brojanje | Svaka kombinacija (strategija, parametri) = 1 konfiguracija, bez obzira na broj instrumenata. Proračun: ≤ ~500 konfiguracija, ≤ 3 kruga. |

### Kriterij prolaza (train + validacija)
1. Za **svaki** instrument (EURUSD, GBPUSD) i **svako** razdoblje (train, validacija): broj tradeova ≥ 30 i prosjek R > 0 nakon troškova.
2. Jednostrana p-vrijednost (H0: prosjek R ≤ 0) na spojenim train+val tradeovima oba instrumenta mora proći
   **Benjamini–Hochberg FDR na q = 0,05** preko **svih** konfiguracija isprobanih do tog trenutka (kumulativno kroz krugove).
   Bonferroni se također prijavljuje.
3. Ako je profit factor > 2 ili win rate > 70 %, rezultat se tretira kao greška u testu dok se ne dokaže suprotno.

### Odabir za test i kriterij testa
- Test godina (2025) otvara se **jednom**, na kraju, za najviše 3 konfiguracije odabrane isključivo na train+val:
  one koje prolaze kriterij, rangirane po donjoj granici 95 % bootstrap intervala prosjeka R.
- Ako **nijedna** ne prođe: test se svejedno otvara jednom, ali **samo deskriptivno**, za (a) Markovu ICT konfiguraciju
  (`ICT_USER`, jer je aplikacija isporučuje kao NEPOTVRĐENO i treba poštenu statistiku izvan uzorka) i (b) do 2 najbolje
  konfiguracije po donjoj granici CI na train+val. Takav ishod se ne može proglasiti uspjehom.
- Prolaz testa: za oba instrumenta n ≥ 30 i prosjek R > 0, te p < 0,05 / (broj kandidata) na spojenim test tradeovima.

### Kontrola lažnih otkrića (nasumični podaci)
Cijeli postupak (iste konfiguracije, isti kriteriji, ista FDR korekcija) pokreće se i na **random walku** generiranom na
stvarnoj vremenskoj mreži (iste rupe u podacima) s volatilnošću po minuti u tjednu procijenjenom iz stvarnih podataka:
- `rw`: s istim troškovima — očekivano 0 pobjednika;
- `rw0`: bez troškova — mjeri "sirovu" stopu lažnih otkrića (koliko konfiguracija prođe samo kriterij 1 i koliko prođe
  i FDR). Pod nul-hipotezom BH na q = 0,05 očekuje se 0 (vjerojatnost ≥ 1 lažnog prolaza ≤ ~5 %).

### Napomena o razvoju
Tijekom razvoja (prije ove predregistracije) pokrenuto je 14 konfiguracija na train podacima (2022–2023, samo EURUSD)
kao smoke test koda. Sve su uključene u `ROUND1` i ubrajaju se u brojanje. Validacija i test nisu gledani.

## Hipoteze i definicije (Krug 1)

ICT/SMC ideje su hipoteze; ovdje su njihove točne, provjerljive definicije.

| Obitelj | Definicija | Mreža parametara | # |
|---|---|---|---|
| `fvg_trend` | 3-svijećni FVG na LTF-u u smjeru HTF trenda (zatvaranje HTF iznad/ispod SMA50). Limit na proksimalnom rubu FVG-a, SL iza C1/C2, istek 12 svijeća. | tf {M5,M15} × HTF {H1,H4} × sesija {09–16 Zagreb, cijeli dan} × izlaz {RR 2, najbliža likvidnost RR≥2} × BE {ne, 1R} | 32 |
| `sweep_cisd` | C1 → sweep: svijeća probije najbliži nepreuzeti potvrđeni swing (fraktal 3) → CISD: zatvaranje iza otvaranja prve svijeće zadnjeg suprotnog niza unutar 6 svijeća. Market ulaz, SL na ekstremu sweepa. U smjeru HTF trenda. | tf × HTF {H1,H4} × sesija × izlaz × BE | 32 |
| `ict_combo` | Markova ICT strategija: cijena u neiskorištenoj HTF FVG zoni u smjeru HTF trenda (zona dodirnuta) → LTF sweep swing likvidnosti → CISD → nalog. | tf × HTF {H1,H4} × sesija × izlaz × BE | 32 |
| `asia_sweep` | Asia raspon 19:00–24:00 NY; u prozoru, prvi sweep high/low tog dana pa CISD. | tf × HTF filter {nema, H4} × prozor {London 02–05 NY, 09–16 Zagreb} × izlaz × BE | 32 |
| `pdhl_sweep` | Sweep PDH/PDL (prethodni trading dan) pa CISD; prvi po smjeru po danu. | tf × HTF filter {nema, H4} × prozor {09–16 Zagreb, NY 07–11} × izlaz × BE | 32 |
| `smt_sweep` | Probijanje 20-svijećnog ekstrema dok korelacijski par (EURUSD↔GBPUSD) **ne** potvrđuje novi ekstrem (SMT), pa CISD. | tf × HTF H1 × sesija × izlaz × BE | 16 |
| `silver_bullet` | U prozoru (10–11 NY ili 03–04/10–11/14–15 NY) prvi FVG nakon sweepa dnevnog ekstrema (≤ 12 svijeća ranije). Limit na FVG, istek 6. | M5 × HTF {nema, H1} × prozor × izlaz × BE | 16 |
| `crt` | Candle Range Theory: HTF svijeća C2 probije high/low od C1 i zatvori unutar raspona C1 → ulaz suprotno, SL na ekstremu C2, cilj druga strana C1 (ili RR 2). | M15 × HTF svijeća {H1,H4,D} × sesija × izlaz {CRT, RR 2} × BE | 24 |
| `turtle_soup` | Novi 20-svijećni ekstrem (stari star ≥ 4 svijeće) i zatvaranje natrag unutra → suprotni ulaz, SL na novom ekstremu. | tf {M15,H1} × sesija × izlaz × BE | 16 |
| `donchian` *(moj)* | Zatvaranje iznad/ispod N-svijećnog kanala (trend-following), SL 2×ATR. | tf {H1,H4} × N {20,55} × D-filter {nema, SMA50} × izlaz {RR 3, trailing 3×ATR} | 16 |
| `bollinger` *(moj)* | Zatvaranje izvan Bollingerovog pojasa (20, z) → povratak sredini (mean reversion), SL 1,5×ATR. | tf {M15,H1} × z {2,0, 2,5} × sesija × izlaz {sredina, RR 1,5} | 16 |
| `orb` *(moj)* | Raspon prvih 30/60 min od 09:00 po Zagrebu; prvo zatvaranje izvan raspona do 16:00, SL druga strana raspona. | tf × raspon {30,60} × izlaz {RR 2, kraj dana} × BE | 16 |
| `nr7` *(moj)* | Najuža HTF svijeća od zadnjih 7 (kompresija volatilnosti) → prvo LTF zatvaranje izvan nje. | H1 × HTF svijeća {D,H4} × D-filter × izlaz {RR 2, trailing} × BE | 16 |
| `tsmom` *(moj)* | Vremenski momentum: smjer = predznak povrata zadnjih L dana, drži H dana, SL 2×ATR(D). | L {20,60,120} × H {3,5} | 6 |
| **Ukupno krug 1** | | | **302** |

Markove pretpostavke koje se provjeravaju unutar kruga 1: (a) ulaz samo 09–16 po Zagrebu (os `sesija`),
(b) cilj = najbliži swing s RR ≥ 2 (izlaz `liq`) naspram fiksnog RR 2, (c) break-even (os BE).
`ICT_USER` = `ict_combo(tf=M5, htf=H1, session=zg, exit=liq, be=False)`.

Krugovi 2 i 3 bit će predregistrirani ovdje prije pokretanja (uključujući parcijalni TP i minimalnu veličinu zone).

## Krug 1 — ishod (train + validacija)
Pokrenuto 302 konfiguracije. **Osnovni kriterij (oba instrumenta × oba razdoblja pozitivno, n ≥ 30) ne prolazi
nijedna; nakon BH-FDR također 0.** Markova `ICT_USER`: n = 309, prosjek −0,32 R. Detalji: `backend/lab/output/
eval_real_through1.json` i `docs/STRATEGY_REPORT.md`.

Napomena o kontroli: prvi generator random walka koristio je 4 pod-koraka po minuti. Na njemu je bez troškova
prosjek R bio blago pozitivan (+0,01 do +0,04 R na 4 seeda), što je **artefakt diskretizacije**: stop se izvršava
točno na razini, a diskretni put je "preskoči" (overshoot), pa stopovi ispadaju povoljniji nego u procesu koji
generira podatke. Kontrolirani test (`tests/test_null_drift.py`): +0,0375 R (5,7 SE) s 4 pod-koraka, +0,008 R
(1,2 SE) sa 64. Generator je prebačen na 32 pod-koraka (isti strategije/seedovi tada daju −0,0005 i −0,047 R),
a kontrola je ponovljena. Ovo je promjena **kontrole**, napravljena prije gledanja stvarnih rezultata, i ne mijenja
kriterije. Na stvarnim podacima ekvivalent overshoota je slippage, koji je modeliran (0,3–0,4 pipa po stop izlazu).

## Krug 2 — predregistracija (80 konfiguracija, kumulativno 382)
Odabrano isključivo na temelju train+val rezultata kruga 1 (validacija je dopuštena za odabir; test nije gledan).
Opažanje iz kruga 1: intraday ICT obitelji imaju prosjek −0,1 do −0,3 R; troškovi su velik dio rizika kod M5/M15
stopova. Bliže nuli su trend-following na H4/D. Zato:

| Blok | Što | Mreža | # |
|---|---|---|---|
| A — upravljanje tradeom (Markov zahtjev) | parcijalni TP 50 % na 1R; minimalna veličina FVG zone 0,5 × ATR | `sweep_cisd`, `ict_combo`, `pdhl_sweep`, `fvg_trend` na M15/H4/09–16 × izlaz {RR 2, liq} × BE {ne, da} × parcijalni {da}; `fvg_trend` × min. zona 0,5 × parcijalni {ne, da}; `ICT_USER` + parcijalni × BE | 26 |
| B — ICT na višem TF-u | ulaz na H1 (ili M15) s D/H4 kontekstom, zadržavanje do 3 dana | `fvg_trend` H1 × HTF {H4, D}; `sweep_cisd` H1 × {H4, D}; `ict_combo` {M15, H1} × D; × izlaz × BE; `crt` H1 × HTF svijeća {H4, D} × {CRT, RR 2} | 28 |
| C — trend-following | Donchian na D; križanje SMA (novo); tsmom drugi lookback i širi stop | `donchian` D × N {20,55} × {trail, RR 3}; `ma_cross` {H4,D} × brzi {10,20} × spori {50,100} × trail; `tsmom` L {10,40,250} × H {3,5}; `tsmom` L {20,60} × H {3,5} × stop 5×ATR | 22 |
| D — nova ideja | smjer Asia sesije (19–24 NY) u 09:00 po Zagrebu: prati ili suprotno; SL druga strana Asia raspona; izlaz RR 1,5 ili do 16:00 | `asia_dir` M15 × {follow, fade} × {RR 1,5, vrijeme} | 4 |

Kriteriji, troškovi i FDR (sada preko 382 konfiguracije) ostaju isti.

## Krug 2 — ishod
80 konfiguracija; kumulativno 382. **0 prolaza** (ni osnovni kriterij). Ispravak greške: 4 konfiguracije
`tsmom(stop_atr=5)` prvi put su se izvele bez primjene parametra (greška u mom kodu, stop je ostao 2×ATR); kod je
ispravljen i krug 2 ponovljen s istim, predregistriranim definicijama. Rezultat se nije promijenio (0 prolaza).

## Krug 3 — predregistracija (zadnji krug; 40 konfiguracija, kumulativno 422)
Na temelju train+val krugova 1–2: najbliže nuli su trend/momentum na H4/D (tsmom ≈ +0,02 R; Donchian H4 i NR7 do
+0,13 R ali s malim n i nekonzistentno po instrumentima), dok intraday ICT gubi ~0,1–0,3 R, velikim dijelom na
troškovima market ulaza.

| Blok | Što | Mreža | # |
|---|---|---|---|
| A — trend/momentum | više tradeova (kraće držanje) i dulji kanali | `tsmom` L {5,10,20} × H {1,2}; `donchian` H4 × N {55,100} × D-filter × RR 4; `donchian` H4 N 100 × {RR 3, trail}; `nr7` M15 (H4 svijeća, D filter) × {trail, RR 3}; `nr7` H1 × RR 3; `ma_cross` H4 × brzi {20,50} × spori 200 | 17 |
| B — ICT s limit ulazom | umjesto market ulaza nakon CISD-a, limit nalog na CISD razini (bez slippagea, bolji RR) | `sweep_cisd` i `ict_combo` M15/H4, `pdhl_sweep` M15 × sesija {09–16, cijeli dan} × izlaz {RR 2, liq}; `ICT_USER` s limit ulazom | 13 |
| C — London breakout | prvo zatvaranje izvan Asia raspona 02–05 NY; SL druga strana ili sredina raspona | `asia_breakout` M15 × SL {suprotno, sredina} × izlaz {RR 1, RR 2, kraj dana} | 6 |
| D — dnevni mean reversion | zatvaranje na novom 5-dnevnom ekstremu → suprotno, s/bez SMA200 filtra, izlaz po vremenu | `daily_mr` × filtar {SMA200, nema} × H {2,5} | 4 |

Prije pokretanja na stvarnim podacima nove obitelji su provjerene samo na random walku (broj signala, tip naloga).
Tom provjerom nađena je i ispravljena greška simulatora za `max_hold = 0` (H = 1 se ponašao kao H = 2); dodan je test.
Nakon kruga 3 traženje se završava (proračun: 3 kruga, 422 ≤ ~500 konfiguracija).

## Krug 3 — ishod i odabir za test (prije otvaranja test godine)
Kumulativno 422 konfiguracije (302 + 80 + 40). Stvarni podaci: **0** prolaza osnovnog kriterija, **0** nakon BH-FDR.
Random walk s troškovima: 1 / 0; random walk bez troškova: 27 / 0.

Po predregistriranom pravilu ("nijedna ne prođe" → deskriptivni test) test godina 2025 otvara se jednom za:
1. `ICT_USER` = `ict_combo(be=False, exit=liq, htf=H1, session=zg, tf=M5)` (aplikacija ga isporučuje kao NEPOTVRĐENO),
2. `tsmom(be=False, exit=time, hold=3, lookback=20, stop_atr=5.0)`,
3. `tsmom(be=False, exit=time, hold=3, lookback=60, stop_atr=5.0)`
(2 i 3 = najviša donja granica 95 % bootstrap CI na train+val). Ishod se ne može proglasiti uspjehom jer nijedna
nije prošla train+val. Kod testa je prije otvaranja isproban na validacijskoj godini (`--dry-run`).

## Krug 4 — Markova strategija iz intervjua (predregistracija, dodano na Markov izričit zahtjev)
Traženje je završilo nakon kruga 3. Marko je nakon toga opisao svoju strategiju točnije (DA/NE pitanja), pa je dodan
**jedan mali krug izvan prvobitnog proračuna** (kumulativno 426 konfiguracija). Pravila su preuzeta iz njegovih
odgovora, ne iz podataka:

1. **Zona**: najnoviji FVG u smjeru trenda na W, D, H4 ili H1 (trend = zatvaranje iznad/ispod SMA50 tog TF-a),
   formiran na zatvorenim svijećama, nije poništen zatvaranjem iza daljeg ruba.
2. **Čekanje**: ništa dok LTF svijeća ne uđe u zonu.
3. **Ulaz (M5 ili M15)**: u zoni sweep najbližeg LTF swinga **i** SMT (korelacijski par ne radi novi 20-svijećni
   ekstrem) → CISD unutar 6 svijeća → **limit nalog na CISD razini**, SL iza ekstrema sweepa.
4. **TP**: najbliža HTF likvidnost u smjeru tradea s RR ≥ 2 (nepreuzeti H1/H4 swing, PDH/PDL, high/low prošlog
   tjedna); ako je nema, nema tradea.
5. Ulazi samo 09–16 po Zagrebu; trade se drži preko noći (najviše 5 dana); bez BE-a i parcijala.

Mreža: tf {M5, M15} × zone {W/D/H4/H1, samo H4/H1} = 4 konfiguracije. `ICT_MARKO` = M5, sve zone.
Kriterij isti kao prije (oba para × train/val pozitivno, n ≥ 30, BH-FDR preko 426).

**Važno:** test godina 2025 već je otvorena u krugu 3 (za staru verziju strategije), pa rezultat ovog kruga na
2025 **nije čisti test izvan uzorka** — prijavljuje se odvojeno i ne može potvrditi strategiju. Čista provjera
traži podatke koje još nitko nije gledao (npr. 2026).

## Krug 4 — ishod
0 od 4 prolazi (kumulativno 426, 0 prolaza). `ICT_MARKO` (M5, sve zone): train −0,04 R (n = 242), val −0,19 R (n = 115),
2025 (već viđena) −0,29 R (n = 127); win ~18 %, planirani RR ~1 : 4,7; bruto +0,006 R. Uzročnost provjerena testom
`tests/test_marko_causal.py` (signal se reproducira iz podataka zatvorenih do trenutka odluke). Aplikacija isporučuje
`ICT_MARKO` kao NEPOTVRĐENO (`python -m lab.ship ict_marko-a09ab598`).

---

# Trend modul — predregistracija (prije preuzimanja podataka)

Na Markov zahtjev ("nađi dokazano profitabilnu strategiju") odabrana je strategija s najjačim javnim dokazima:
**time-series momentum** (Moskowitz, Ooi & Pedersen, *Journal of Financial Economics* 2012; Hurst, Ooi & Pedersen 2017,
67 tržišta od 1880.). Implementiraju se **pravila iz rada, bez ikakvog podešavanja** — zato nema traženja ni korekcije
za višestruko testiranje (testira se točno 1 konfiguracija).

**Pravila (MOP 2012):**
- Svaki mjesec, za svako tržište: signal = predznak povrata zadnjih 12 mjeseci (long ako > 0, short ako < 0).
- Veličina pozicije = 40 % / σ, gdje je σ ex-ante godišnja volatilnost (EWMA dnevnih povrata, centar mase 60 dana,
  ×√261), poznata na kraju mjeseca. Portfelj = prosjek preko dostupnih tržišta (jednak rizik).
- Rebalans na zadnji trgovinski dan u mjesecu; povrat se računa od sljedećeg dana (bez gledanja u budućnost).

**Podaci (besplatni, javni):** FRED (St. Louis Fed) dnevne cijene — 9 valuta prema USD, Nasdaq Composite, Nikkei 225,
WTI, Brent, prirodni plin, sintetički povrat 10-g. i 2-g. US obveznice iz prinosa (trajanje 8 / 1,9); Binance BTC i ETH.
Ograničenje: spot/indeks cijene, ne futuresi — nema carryja ni dividendi (to strategiji uglavnom šteti, ne pomaže).

**Troškovi** na promet |Δpozicija|: valute 2 bp, indeksi 5 bp, obveznice 3 bp, energija 10 bp, kripto 15 bp.

**Test:** in-sample (replikacija razdoblja iz rada) do 2011-12-31; **izvan uzorka = 2012-01 do zadnjeg podatka**
(nakon objave rada; nitko ga nije koristio za odabir pravila). Kriterij prolaza (unaprijed): prosječni mjesečni povrat
portfelja nakon troškova u razdoblju 2012+ > 0 s jednostranim p < 0,05. Prijavljuje se: godišnji prinos i volatilnost,
Sharpe (95 % bootstrap CI), najveći pad, udio pozitivnih mjeseci, i za usporedbu kupi-i-drži istih tržišta.
Rezultat se prijavljuje kakav god bio.

---

# Noćno traženje (Markov zahtjev: "radi cijelu večer, nađi profitabilnu strategiju")

Pravila ostaju ista: predregistracija prije pokretanja, kumulativni BH-FDR, test se otvara jednom, ne mijenjaju se
kriteriji. FX test godina 2025 je potrošena, zato je **završni čisti test** u ovoj noći na **kripto podacima**
(Binance, sa stvarnim taker-buy volumenom = orderflow), s test razdobljem 2025-01-01 → 2026-11 koje se ne gleda do kraja.

## Krug 5 — preformulacije Markove strategije na FX-u (16 konfiguracija, kumulativno 442)
Svaka varijanta mijenja jednu stvar u `ICT_MARKO` (M5, sve zone, 09–16, limit na CISD, SL iza sweepa, TP HTF
likvidnost RR ≥ 2): zone samo D/W, samo H4, samo H1; konfluencija ≥ 2 zone; market ulaz; SL iza cijele zone;
RR ≥ 3; minimalni stop 6× trošak; sesija 09–12 ili 14–17; jedan trade dnevno; bez SMT-a; te M15 s D/W zonama,
konfluencijom, SL iza zone, i SL iza zone + RR ≥ 3. Kriterij: isti (oba para × train 2022–23 / val 2024, n ≥ 30,
BH-FDR preko svih konfiguracija). Rezultat na 2025 se ne gleda (ionako nije čist).

## Krug 5 — ishod
0 prolaza (kumulativno 442). Na train+val pozitivan prosjek imaju samo varijante s **D/W zonama** (+0,22 R, n = 100) i
**minimalnim stopom 6× trošak** (+0,18 R, n = 94), ali s n < 30 po ćeliji — premalo da išta znači. Market ulaz
(−0,68 R) i bez SMT-a (−0,21 R) su lošiji od v2 → SMT i limit ulaz pomažu. Smjer "manje, veći tradeovi s višeg TF-a"
prenosi se u krug 6 (blok C), gdje ima više podataka.

## Krug 6 — kripto + orderflow (predregistracija; 24 konfiguracije, kumulativno 466)
**Podaci:** Binance spot M5 BTCUSDT i ETHUSDT od 2019-09, s volumenom i *taker-buy* volumenom (stvarni orderflow:
delta = 2·taker-buy − volumen; CVD = kumulativna delta). Simulacija na log-cijenama (troškovi proporcionalni cijeni).
**Troškovi (konzervativno, Binance USD-M futures VIP0):** taker naknada 0,05 % na obje strane i kod limit ulaza +
0,02 % spread + 0,03 % slippage po market/stop izvršenju ≈ 0,18 % po tradeu.
**Podjela:** train 2020–2023, validacija 2024, **test 2025-01-01 → 2026-11 zapečaćen** (`lab/crypto.py` ga ne učitava
bez `test` naredbe, koja se izvršava jednom). SMT par = BTC ↔ ETH. Sesija 09–16 Zagreb (i vikendom).

| Blok | Što | # |
|---|---|---|
| A | `ICT_MARKO` prenesen na kripto: tf {M5, M15} × zone {sve, D/W} | 4 |
| B | + orderflow potvrda: `delta_cisd` (CISD svijeća ima deltu u smjeru tradea) ili `delta_div` (pri sweepu cijena radi novi 20-svijećni ekstrem, CVD ne) — M5/M15 sve zone, M15 D/W | 6 |
| C | D/W zone + min. stop 6× trošak, tf {M5, M15} × orderflow {nema, delta_div} | 4 |
| D1 | `cvd_div`: novi 20-svijećni ekstrem bez potvrde CVD-a + odbijanje (zatvaranje u gornjoj/donjoj polovici) → suprotno; SL ekstrem; tf {M5, M15} × izlaz {RR 2, HTF likvidnost} | 4 |
| D2 | `delta_climax`: delta svijeće > 3σ (100 svijeća) koju cijena odbije (apsorpcija) → suprotno; tf {M5, M15} × {RR 1,5, RR 2} | 4 |
| D3 | `cvd_trend`: trend cijene i CVD-a (30 svijeća) se poklope → prati, SL 2×ATR, trailing; tf {H1, H4} | 2 |

**Kriterij:** BTC i ETH × train i val: n ≥ 30 i Ø R > 0; BH-FDR q = 0,05 preko **svih 466** konfiguracija.
**Test:** do 3 kandidata koja prođu (rangirano po donjoj granici CI); ako nijedna ne prođe, deskriptivno
`ICT_MARKO` na kripto + 2 najbolje po donjoj granici CI. Prolaz testa: oba coina n ≥ 30, Ø R > 0, p < 0,05/k.

## Krug 6 — ishod
0 prolaza (kumulativno 466). Ispravak greške: `cvd_div` s izlazom na HTF likvidnost dijelio je predmemoriranu
detekciju s RR-2 varijantom pa cilj nije bio postavljen (0 tradeova); cilj se sada računa u završnom koraku, krug je
ponovljen s istim definicijama, rezultat isti (0 prolaza). Na train+val najbliže nuli: `cvd_trend` H4 (+0,09 R,
n = 615, p = 0,08; BTC train −0,01) i `ICT_MARKO` M15 + `delta_cisd` (−0,01 R; ETH train +0,26, BTC −0,14).
Čisti orderflow fade-ovi (`cvd_div`, `delta_climax`) gube ~0,25–0,35 R.

## Krug 7 — zadnji (predregistracija; 16 konfiguracija, kumulativno 482)
- `cvd_trend` na H4 i D × lookback {15, 30, 60} × {s CVD potvrdom, samo cijena} — provjerava donosi li orderflow išta
  preko običnog trenda (konfiguracija H4/30/CVD je ista pravila kao u krugu 6 i broji se ponovo, konzervativno). 12
- `ICT_MARKO` M15 + `delta_cisd` na kripto: samo H4/H1 zone; konfluencija ≥ 2; jedan trade dnevno; bez SMT-a. 4

Nakon kruga 7 traženje se zatvara i kripto test (2025-01 → 2026-11) otvara se jednom po pravilu iz kruga 6.

## Krug 7 — ishod i odabir za kripto test (prije otvaranja)
0 prolaza; ukupno **482 konfiguracije, 0 prolaza** (ni osnovni kriterij ni FDR). Orderflow (CVD) nije pomogao: trend
same cijene na D svijećama bio je bolji od iste verzije s CVD potvrdom.

Po pravilu "nijedna ne prođe → deskriptivno" kripto test (2025-01-01 → 2026-11) otvara se **jednom** za:
1. `ict_marko(…, market=crypto, tf=M5, zones=all)` — Markova v2 prenesena na kripto,
2. `cvd_trend(cvd=False, n=60, tf=D)` i 3. `cvd_trend(cvd=False, n=30, tf=D)` — najviša donja granica 95 % CI na
   train+val (n po ćeliji < 30, dakle ni oni nisu kandidati koji prolaze).
Ishod ne može potvrditi strategiju; prijavljuje se kao opis.

## Krug 8 — fiksni TP 1:2 (Markov zahtjev; 2 konfiguracije, kumulativno 484)
`ICT_MARKO` s istim ulazom i SL-om, ali TP = ulaz ± 2R umjesto sljedeće HTF likvidnosti; M5 i M15.
Rezultat (troškovi uključeni; 2025 već viđena):
- M5: win 30 %, Ø −0,13 R (train −0,13 / val −0,19 / 2025 −0,09), bruto +0,04 R.
- M15: win 31 %, Ø −0,10 R (train −0,14 / val −0,13 / 2025 +0,01), bruto +0,03 R.
Za RR 1:2 uz troškove treba ~34 % pogođenih; ima ~30 %. 0 prolaza.

## Krug 9 — pravila "sweep ili proboj" (predregistracija; 16 konfiguracija, kumulativno 500 = kraj proračuna)
Analiza tradeova v2 pokazala je da nakon probijenog stopa cijena češće nastavi protiv tradea (74 %) nego do TP-a
(57 %), tj. dio "sweepova" su zapravo proboji. Testira se 8 pravila (sve kauzalno, do CISD svijeće):
`close_back` (sweep svijeća zatvori natrag preko razine), `reject_wick` (+ wick ≥ 50 % svijeće), `shallow`
(prodor iza razine ≤ 0,5×ATR), `fast` (CISD ≤ 3 svijeće nakon sweepa), `displacement` (tijelo CISD svijeće ≥ 1×ATR),
`no_close_beyond` (nijedna svijeća od sweepa do CISD-a ne zatvori iza razine), `close_shallow` (close_back + shallow),
`strict` (no_close_beyond + displacement) — svako na **M5 + HTF cilj** i **M15 + TP 1:2**.
Kriterij isti (oba para × train/val, n ≥ 30, BH-FDR preko 500). 2025 se prijavljuje odvojeno (već viđena).

## Krug 9 — ishod (proračun od 500 konfiguracija iskorišten; traženje zatvoreno)
0 prolaza. Pravila "sweep ili proboj" malo popravljaju v2 na train+val (`close_back`, `shallow`, `no_close_beyond`:
Ø ≈ +0,02 R umjesto −0,08 R; `strict` +0,24 R uz n = 77), ali ćelije su miješane, a na 2025 (već viđena) **sva su
negativna** (−0,15 do −0,45 R). Poboljšanje na train podacima ne prenosi se na novu godinu → nema stabilnog ruba.

---

# Forward test (zaključano 2026-12-01)

Jedini preostali pošten dokaz: strategije se **od 2026-12-01** prate na podacima koje nitko još nije vidio, istim kodom
kao backtest (`backend/lab/forward.py`). Pravila i parametri su zaključani u kodu (`STRATEGIES`) i ne mijenjaju se.

| Ključ | Strategija | Backtest Ø R (train+val) |
|---|---|---|
| `v2_m5` | Markova v2 (M5, limit na CISD, SL na wick, TP HTF likvidnost RR ≥ 2) | −0,08 |
| `v2_m5_close_back` | isto + sweep svijeća zatvori natrag preko razine | +0,02 |
| `v2_m15_rr2` | Markova v2 na M15 s TP 1:2 | −0,14 |
| `crypto_trend_d` | Kripto dnevni trend BTC/ETH (60 d, SL 2×ATR, trailing 3×ATR) | +0,70 (2020–26) |

**Kriterij (unaprijed):** strategija se smatra potvrđenom tek kad ima **≥ 100 zatvorenih tradeova** i prosjek R nakon
troškova > 0 s jednostranim p < 0,05/4 (Bonferroni za 4 strategije). Prije toga — NEPOTVRĐENO, bez obzira na brojke.
Pokreće se svaku noć (GitHub Actions `forward-test.yml` i worker u aplikaciji); dnevnik: `forward/journal.json`,
`forward/REPORT.md`.


## Forward test — proširenje na sve kombinacije (zaključano 2026-12-01, prije ikakvih FX forward podataka)
Na Markov zahtjev forward test prati **sve kombinacije** njegove strategije: ulazni TF {M5, M15, H1} × TP
{fiksno 1:2, fiksno 1:3, sljedeća HTF likvidnost} × sweep {samo wick, sweep svijeća zatvori natrag} = 18 + kripto
dnevni trend = **19 strategija**. Prijašnje tri (`v2_m5`, `v2_m5_close_back`, `v2_m15_rr2`) su sada `fx_m5_liq`,
`fx_m5_liq_cb`, `fx_m15_rr2`. Kriterij potvrde se zato strože korigira: ≥ 100 zatvorenih tradeova i p < 0,05/19.

Backtest reference (EURUSD + GBPUSD, 2022–2024, s troškovima):

| Ključ | Ulaz | TP | Sweep | n | Win | Ø R |
|---|---|---|---|---|---|---|
| `fx_m5_rr2` | M5 | 1:2 | wick | 417 | 29 % | -0.147 |
| `fx_m5_rr2_cb` | M5 | 1:2 | zatvori natrag | 243 | 31 % | -0.104 |
| `fx_m5_rr3` | M5 | 1:3 | wick | 415 | 22 % | -0.144 |
| `fx_m5_rr3_cb` | M5 | 1:3 | zatvori natrag | 245 | 23 % | -0.102 |
| `fx_m5_liq` | M5 | HTF likvidnost | wick | 357 | 19 % | -0.084 |
| `fx_m5_liq_cb` | M5 | HTF likvidnost | zatvori natrag | 214 | 20 % | +0.020 |
| `fx_m15_rr2` | M15 | 1:2 | wick | 251 | 30 % | -0.140 |
| `fx_m15_rr2_cb` | M15 | 1:2 | zatvori natrag | 159 | 32 % | -0.064 |
| `fx_m15_rr3` | M15 | 1:3 | wick | 251 | 22 % | -0.185 |
| `fx_m15_rr3_cb` | M15 | 1:3 | zatvori natrag | 160 | 21 % | -0.195 |
| `fx_m15_liq` | M15 | HTF likvidnost | wick | 209 | 21 % | -0.152 |
| `fx_m15_liq_cb` | M15 | HTF likvidnost | zatvori natrag | 134 | 19 % | -0.219 |
| `fx_h1_rr2` | H1 | 1:2 | wick | 87 | 25 % | -0.263 |
| `fx_h1_rr2_cb` | H1 | 1:2 | zatvori natrag | 59 | 32 % | -0.058 |
| `fx_h1_rr3` | H1 | 1:3 | wick | 86 | 24 % | -0.098 |
| `fx_h1_rr3_cb` | H1 | 1:3 | zatvori natrag | 58 | 31 % | +0.168 |
| `fx_h1_liq` | H1 | HTF likvidnost | wick | 71 | 23 % | -0.208 |
| `fx_h1_liq_cb` | H1 | HTF likvidnost | zatvori natrag | 48 | 29 % | +0.059 |

## Krug 10 — Markova v3 iz pregleda tradeova (predregistracija, 2026-12-01; 6 konfiguracija, kumulativno 506)
Nakon što je Marko pregledao video zadnjih 10 tradeova (trade 1: kod je uzeo H4 FVG širok 0,2 pipa, a ispod je bio
aktivan D FVG), pravila su dopunjena (`ict_marko_v3`):
1. **Prioritet:** vrijedi FVG najvećeg TF-a (W > D > H4 > H1) u smjeru trenda tog TF-a (SMA50). Ako u smjeru tradea
   postoji neispunjen FVG većeg TF-a do kojeg cijena još nije došla → nema tradea (čeka se).
2. **Narativ / entry:** W → H4 / M15; D → H1 / M5; H4 → M15 / M15; H1 → M5 / M5.
3. **Narativ:** nakon ulaska u zonu, na narativ TF-u CISD ili proboj strukture (zatvaranje kroz zadnji potvrđeni swing),
   što prvo; vrijedi 24 svijeće narativ TF-a. Ako su narativ i entry isti TF, ulogu preuzima entry CISD.
4. **Entry (na entry TF-u):** sweep + SMT (EURUSD↔GBPUSD na entry TF-u) + CISD → limit na CISD, SL na wick sweepa.
5. TP ∈ {1:2, 1:3, HTF likvidnost}; 09–16 Zagreb; drži preko noći.
Mreža: entry TF {M5 (D i H1 zone), M15 (W i H4 zone)} × TP = 6. Prijava: train 2022–23, val 2024; 2025 već viđena.
Nakon toga v3 ulazi u forward test (zaključano prije prvih FX forward podataka).

## Krug 10 — ishod (train+val) i pregled Markovog tradea
6 konfiguracija, ~25 tradeova godišnje, sve negativne (−0,11 do −0,39 R). Markov primjer (EURUSD long 09.12.2025.)
v3 nije uzeo: zona D, H1 narativ, M5 sweep i SMT su se poklopili, ali kod računa CISD kao otvaranje **prve** svijeće
silaznog niza (1,16423), a Marko ~1,16395, pa je RR do prvog liquidityja (1,16572) bio 1,67 < 2 i trade je preskočen.
Marko je potvrdio: TP = **prvi liquidity bez obzira na RR**; točno CISD pravilo šalje naknadno (v3.1 čeka to pravilo).

## Krug 11 — Markova v3.1 (predregistracija; 6 konfiguracija, kumulativno 512)
v3 + **Markov CISD** (iz njegovog crteža): bearish — svijeća fitiljem (ne tijelom) prođe high prethodne svijeće A,
zatim neka kasnija svijeća zatvori tijelom ispod A.low → CISD razina = A.low (bullish zrcalno, razina = A.high);
traži se unutar 12 svijeća nakon sweepa likvidnosti. Ulaz limit na CISD razini, SL na ekstrem od sweepa do CISD-a.
**TP = prvi liquidity bez minimalnog RR-a** (nepreuzeti H1/H4 swing, PDH/PDL, high/low prošlog tjedna), ili fiksno 1:2 / 1:3.
Mreža: entry TF {M5, M15} × TP {prvi liquidity, 1:2, 1:3}.
Napomena: Markov primjer (EURUSD long 09.12.2025.) na HistData feedu ne daje CISD jer svijeća 09:10 ima low 0,4 pipa
iznad prethodne (na FXCM-u je ispod) — pravilo je osjetljivo na razlike između brokera.

## Krug 11 — ishod
Sve negativno (train+val, s troškovima): M5 prvi liquidity −0,31 R (win 21 %), M5 1:2 −0,30, M5 1:3 −0,21;
M15 prvi liquidity −0,22 (win 26 %), M15 1:2 −0,20, M15 1:3 −0,19. Video zadnjih 10 tradeova v3.1:
`scripts/explain_trades_video_v31.py`.

## Krug 12 — Markova v3.2 "čisti trade" (predregistracija; 6 konfiguracija, kumulativno 518)
Marko je za trade 1 iz videa v3.1 (GBPUSD short 28.11.2025., ulaz 2 dana nakon ulaska u W FVG) rekao da nije čist;
trade 5 (GBPUSD short 08.12.2025.) je uzor. Dodano (`clean=True`): (1) svježa zona — samo **prvi** ulazak cijene u FVG
od njegovog nastanka, cijena ne smije izaći iz zone između prvog dodira i sweepa; (2) sweep mora biti u **prvoj sesiji
09–16** nakon prvog dodira (ista sesija ako je dodir u sesiji, inače sljedeća); (3) jedan trade po zoni.
Provjera: trade 1 se više ne uzima, trade 5 ostaje. Mreža i TP kao krug 11.

## Krug 12 — ishod
v3.2 ("čisti trade") na train+val: ~22 tradea godišnje (oba para), sve negativno: M5 prvi liquidity −0,26 R,
M5 1:2 −0,18, M5 1:3 −0,12; M15 −0,28 do −0,50 R.

## Krug 13 — noćna mreža Markove strategije (predregistracija; 128 konfiguracija, kumulativno 646)
Marko traži "najbolju varijantu svoje strategije" s ciljem **≥ 20 tradeova tjedno, win ≥ 60 %, RR ≥ 1:2**.
Napomena unaprijed: to znači očekivanje ≥ +0,8 R po tradeu i ≥ +16 R tjedno — daleko iznad svega izmjerenog
(najbolje ~+0,1 R uz ~2 tradea tjedno), pa se ishod "nijedna ne zadovoljava" očekuje i prijavit će se kao takav.
Mreža `ict_marko_v31`: entry {M5, M15} × čisti trade {ne, da} × TP {prvi liquidity, 1:2} × CISD prozor {6, 24 svijeće}
× sesija {09–16 Zagreb, cijeli dan} × SMT {da, ne} × narativ {da, ne} = 128.
Prijava: (a) službeni kriterij (oba para × train/val pozitivno, n ≥ 30, BH-FDR preko 646); (b) Markovi ciljevi na
train+val (tradeova/tjedan, win %, RR); (c) "granica mogućeg": najveći win % pri RR ≥ 2 i najviše tradeova tjedno.

## Krug 13 — ishod
128 varijanti: 0 prolaza. Najviše 6 tradeova tjedno, najveći win 46 % (n = 13), uz RR ≥ 2 najviše 39 %;
0 varijanti zadovoljava "≥ 20/tj, win ≥ 60 %, RR ≥ 2". 14 je pozitivno na train+val ali s 0,1–0,4 tradea tjedno.
Dvije najbolje dodane su u forward test (zaključane 2026-12-01, prije FX forward podataka).
Preko svih 642 testirane konfiguracije: 179 ima ≥ 5 tradeova tjedno — **nijedna nije pozitivna, nijedna nema win ≥ 60 %**.

## Krug 14 — kripto dnevni trend na NOVIM coinovima (predregistracija, 2026-12-01)
Pravilo je **zaključano** iz kruga 7 (cijena vs. prije 60 dana, SL 2×ATR, trailing 3×ATR, troškovi 0,18 %/trade) i
primjenjuje se **bez ikakve promjene** na 20 likvidnih Binance USDT parova koji u ovom radu nikad nisu gledani:
BNB, SOL, XRP, ADA, DOGE, TRX, LINK, AVAX, DOT, LTC, BCH, XLM, ATOM, ETC, FIL, NEAR, UNI, AAVE, ICP, HBAR —
cijela dostupna povijest (od listanja do 2026-11). To je čist test izvan uzorka (novi instrumenti), jedna konfiguracija.
**Kriterij prolaza:** n ≥ 200, Ø R > 0, jednostrani p < 0,05; uz to se prijavljuje broj tradeova tjedno (cilj ≥ 5),
win %, Ø dobitak/gubitak, rezultat po coinu i po godini, te koliko je coinova pozitivno.

## Krug 14 — ishod: **PROLAZ** (prvi u cijelom radu)
Zaključano pravilo kripto dnevnog trenda na 20 nikad gledanih coinova (2018–2026): n = 1158, win 43 %,
Ø dobitak +1,34 R / Ø gubitak −0,80 R, **Ø +0,122 R po tradeu, 95 % CI [+0,04; +0,20], p = 0,0012**; 15/20 coinova
pozitivno; ~2,5 tradea tjedno. Po godinama: 2018 +0,16 · 2019 +0,07 · 2020 +0,48 · 2021 +0,16 · 2022 +0,04 ·
2023 +0,19 · **2024 −0,28** · 2025 −0,01 · 2026 +0,49. Ograničenja: preživljavanje (odabrani su današnji likvidni
coinovi, propali nisu u uzorku → rezultat je vjerojatno precijenjen), jedan tip tržišta (kripto), ovisnost o
trending godinama. Rezultati: `backend/lab/output/round14_crypto_universe.json`.

## Krug 15 — v3.3: značajna likvidnost (predregistracija; 32 konfiguracije × 3 tržišta)
Iz Markovog pregleda tradea 4 (EURUSD short 29.10.2025.): kod je ušao nakon sweepa najbližeg sitnog fraktala, a pravi
sweep je bio kasnije, kad je cijena uzela značajne highove. Promjene (`ict_marko_v31`): `liq=H1` — sweep mora uzeti
**nepreuzeti potvrđeni H1 swing** (ispravljen i off-by-one: razina se čita sa stanja prije svijeće koja sweepa);
`zone_mode=recent` — sweep smije probiti zonu ako je zona dodirnuta u zadnjih 24 svijeće. S tim pravilima kod uzima
Markov trade (2): ulaz 1,16563 (Marko ~1,1658), SL 1,1666, TP 1,16255 — samo uz sesiju "cijeli dan" (CISD u 18:30).
Mreža: tf {M5, M15} × čisti {ne, da} × TP {prvi liquidity, 1:2} × sesija {09–16, cijeli dan} × zona {unutra, nedavno}
= 32, na **FX** (EURUSD/GBPUSD, train 2022–23, val 2024), **kripto** (BTC/ETH, train 2020–23, val 2024) i **zlato**
(Binance PAXGUSDT, token pokriven zlatom, train 2020–23, val 2024, bez SMT-a jer nema para). Kumulativno 646 + 96.

## Krug 15/16 — ishod
H1-likvidnost drastično smanjuje broj tradeova: FX 0,04–0,3 tradea tjedno (6/32 pozitivno, nijedna s dovoljno
tradeova), kripto BTC/ETH 0/32 pozitivno, zlato (PAXG) 0/28 pozitivno. (Ispravak: `ict_marko_v31` se gasio bez
SMT para i kad je SMT isključen — popravljeno, zlato ponovljeno.)

## Krug 17 — zaključano pravilo kripto dnevnog trenda na zlatu i forexu (predregistracija, 1 pravilo)
Isto pravilo iz kruga 7/14 bez promjene, na dnevnim svijećama: zlato (PAXGUSDT, 2019–2026) i EURUSD/GBPUSD (HistData
2022–2025). Troškovi: zlato kao kripto (0,18 %), FX standardni (spread + slippage). Deskriptivno: prijavljuje se
broj tradeova, win %, Ø R i p.

## Krug 18 — pretraga po Markovim ciljevima (predregistracija)
Marko traži strategiju s **≥ 5 tradeova tjedno, win ≥ 60 %, RR ≥ 1:2** ("sve iskombiniraj"). Nasumičnih 600
kombinacija iz prostora 10 obitelji (Markova v2/v3.1 sa svim pravilima, sweep/CISD, FVG, PDH/PDL, Asia, Silver Bullet,
Turtle Soup, ORB, Bollinger) s izlazima RR 2 / 2,5 / 3 (fiksno, seed 2026). Faza 1 (train 2022–23): pogodak = svi ciljevi
+ Ø R > 0. Faza 2: pogodak mora ponoviti ciljeve na validaciji 2024. **Kontrola:** isti 600 kombinacija na random walku
bez troškova (`rw0`) — broj pogodaka tamo = pogodci iz čiste slučajnosti. Kriteriji se ne mijenjaju.

## Krug 18 — ishod
| | Stvarni podaci (FX, s troškovima) | Random walk (bez troškova) |
|---|---|---|
| Kombinacija | 600 | 600 |
| Pogodaka Markovih ciljeva na train (≥ 5/tj, win ≥ 60 %, RR ≥ 2, Ø R > 0) | **0** | **0** |
| Ponovljeno na val 2024 | 0 | 0 |
| Najveći win % uz RR ≥ 2 (n ≥ 100) | 39 % (Ø −0,04 R) | 43 % |
| "Pozitivnih" na train (n ≥ 30) | 30 | 241 (čista slučajnost) |
Zaključak: uz RR ≥ 1:2 win rate od 60 % ne pojavljuje se nigdje — ni na stvarnim podacima ni na šumu. Na RR 1:2
slučajni ulaz pogađa ~33 %; 60 % bi značilo predvidjeti smjer daleko bolje od svega izmjerenog.

## Krug 19 — kripto dnevni trend na DRUGOM skupu novih coinova (predregistracija, 2026-12-02)
Isto zaključano pravilo (krug 7/14, bez promjene) na sljedećih likvidnih Binance USDT parovima koji nisu korišteni ni u
jednom prijašnjem krugu: ALGO, VET, EGLD, THETA, XTZ, EOS, NEO, IOTA, ZEC, DASH, KAVA, RUNE, LDO, IMX, GRT, SAND, MANA,
AXS, CRV, COMP, SNX, INJ, OP, ARB, APT (oni koje Binance više ne nudi se preskaču; prvih 20 dostupnih se koristi).
**Kriterij (isti kao krug 14):** n ≥ 200, Ø R > 0, jednostrani p < 0,05. Uz to: portfelj svih coinova (BTC, ETH + 20 iz
kruga 14 + 20 novih) uz 1 % rizika po tradeu — tradeova tjedno, win %, Ø R, krivulja kapitala, najveći pad.

## Krug 19 — ishod: **PROLAZ (replikacija)**
Drugi neovisni skup od 20 coinova (EOS preskočen jer se više ne trguje): n = 981, win 43,2 %, **Ø +0,118 R**,
95 % CI [+0,03; +0,21], **p = 0,004**, 15/20 coinova pozitivno — gotovo identično krugu 14 (+0,122 R).
Portfelj 42 coina (2020–2026): 2076 tradeova, **~5,8 tradeova tjedno**, win 43 %, Ø dobitak +1,35 R / gubitak −0,78 R,
Ø +0,15 R. Rizik: do 41 istovremeno otvorenih, jako koreliranih pozicija. Po riziku po tradeu (2020–2026):
1 % → ~52 %/god., pad −68 %; 0,5 % → 24 %, −43 %; **0,25 % → ~12 %/god., najveći pad −24 %, 2024. ≈ −21 %**;
0,1 % → 5 %, −11 %. Godine (Σ R): 2020 +68, 2021 +34, 2022 −5, 2023 +107, **2024 −84**, 2025 +23, 2026 +166.

## Krug 20/21 — Quarterly Theory (predregistracija, 2026-12-02)
Marko traži forex, indekse i zlato te "Orderflow, ICT ili Quarterly Theory". Quarterly Theory (Daye; izvori:
luxalgo.com/library/concept/quarterly-theory, arongroups.co, quantum-algo.com, TradingView skripte "Quarterly Theory
Q1–Q4") dijeli vrijeme po NY satu na četvrtine; **nijedan izvor ne donosi empirijski test**, a konvencije se razlikuju,
pa je pravilo zaključano ovako (`detect_quarterly`):
- **Ciklus** (NY sat): `ny_am` 06:00–12:00 u 4 × 90 min; `london` 00:00–06:00 u 4 × 90 min; `daily` 18:00–18:00 u 4 × 6 h.
- **Q1** = akumulacija → raspon (high/low). **True open** = otvaranje Q2.
- **Q2** = manipulacija: cijena probije Q1 low (za long) ili Q1 high (za short).
- **Ulaz** u Q2 ili Q3: `true_open` — prva svijeća koja zatvori natrag preko true opena (tržišni ulaz na zatvaranju);
  `cisd` — Markov wick-CISD nakon sweepa (limit na razini CISD-a).
- **SL** na ekstremu manipulacije. **TP**: `range` = suprotna strana Q1 (samo ako je ≥ 1 R), `rr2`, `rr3`.
  Izlaz najkasnije na kraju ciklusa (Q4). Bez break-evena.
- Krug 20: tf {M5, M15} × ciklus 3 × ulaz 2 × TP 3 = **36** na FX (EURUSD/GBPUSD, train 2022–23, val 2024),
  zlatu (PAXGUSDT, train 2020–23, val 2024) i BTC/ETH (isti split).
- Krug 21 (orderflow): isti M5 grid uz uvjet da je delta (2·taker-buy − volumen) svijeće ulaza u smjeru tradea = **18**,
  samo zlato i kripto (FX nema volumen).
**Kriteriji (nepromijenjeni):** prolaz = svaki simbol na train i val n ≥ 30 i Ø R > 0, te BH-FDR p < 0,05 preko svih
konfiguracija ikad testiranih. Test razdoblje (2025+) otvara se samo za prolaznike. Indeksi: nema intraday podataka u
repou — potrebni HistData ZIP-ovi (SPXUSD, NSXUSD) u `data/histdata/`.

## Krug 20/21 — ishod: **0 prolaza od 144**
| Tržište | Konfiguracija | Osnovni prolaz | Ukupno pozitivnih (train+val) | Najbolja (Ø R train+val) |
|---|---|---|---|---|
| FX EURUSD/GBPUSD | 36 | 0 | 0 | London, true open, TP = Q1 raspon, M15: −0,004 R (n = 169) |
| Zlato PAXG | 36 | 0 | 0 | London, CISD, TP raspon, M5: −0,09 R (n = 23) |
| Zlato PAXG + delta | 18 | 0 | 1 | +0,01 R, ali n = 21 (train +0,27 → val −0,82) |
| BTC/ETH | 36 | 0 | 0 | daily ciklus, true open, RR 2: −0,11 R (n = 1615) |
| BTC/ETH + delta | 18 | 0 | 0 | −0,12 R |
Win rate uz RR 1:2 je 26–41 %, uz TP na Q1 rasponu 27–49 %. Delta potvrda (orderflow) ne mijenja ništa bitno.
Zaključak: Quarterly Theory u ovoj (izvorima vjernoj) mehaničkoj formi nema mjerljivu prednost ni na jednom tržištu.
Test razdoblje se ne otvara (nema kandidata). Kumulativno ~1450 konfiguracija.

## Krug 22 — Opening Range Breakout (predregistracija, 2026-12-02)
Izvor: Zarattini & Aziz (2023), "Can Day Trading Really Be Profitable?" (SSRN 4416622) — 5-min ORB na QQQ: smjer prve
5-min svijeće, ulaz na otvaranju druge, SL na suprotnom ekstremu prve svijeće, TP 10 R ili zatvaranje na kraju dana,
doji se preskače. Rad pretpostavlja nula slippagea; replikacije (QuantInsti; MQL5 blog na 5 indeksa) javljaju da
rezultat ovisi o par dana ili nestaje nakon troškova. Pravilo `orb2`:
- Sesije (NY sat): `ny_open` 09:30–16:00, `ny_fx` 08:00–16:00, `london` 03:00–11:30. Izlaz najkasnije na zatvaranju sesije.
- Raspon: prvih {5, 15, 30} min.
- `first_candle` (Zarattini): smjer raspona (zatvaranje vs otvaranje), ulaz na zatvaranju raspona, SL suprotni ekstrem,
  preskače se ako je tijelo < 10 % raspona.
- `breakout`: prvo zatvaranje M5 izvan raspona do najviše 3 h nakon otvaranja; SL suprotna strana raspona ili sredina.
- TP: 10 R, 2 R, 3 R ili samo izlaz na kraju sesije. Jedan trade dnevno, bez BE.
- 36 + 72 = **108** konfiguracija na FX (EURUSD/GBPUSD), zlatu (PAXG) i BTC/ETH, isti split i troškovi kao prije.
**Kriteriji nepromijenjeni** (svaki simbol train i val n ≥ 30 i Ø R > 0, BH-FDR p < 0,05 preko svih konfiguracija).
Indeksi (QQQ/NQ, za koje je rad napisan): nema podataka u repou.

## Krug 22 — ishod: **0 prolaza od 324** (108 × 3 tržišta)
| Tržište | Pozitivnih (train+val) | Najbolja | Ø R | n |
|---|---|---|---|---|
| FX EURUSD/GBPUSD | 0/108 | London, prva 5-min svijeća, izlaz na kraju sesije | −0,05 | 822 |
| FX | | NY 09:30, proboj 30-min raspona, RR 2 (train EUR +0,05 → val −0,24) | −0,09 | 1376 |
| Zlato PAXG | 0/108 | NY 09:30, prva 5-min svijeća, RR 3 (samo 27 tradeova: PAXG svijeće su često doji) | −0,15 | 27 |
| BTC/ETH | 0/108 | NY 09:30, proboj 30-min raspona | −0,09 | 3041 |
Zarattinijevo pravilo prve svijeće s TP 10 R na FX-u: win 11–15 %, uz troškove negativno. Klasični proboj daje 30–46 %
win uz RR 2, ispod praga isplativosti (~36–40 % s troškovima). Ništa ne prelazi kriterije; test se ne otvara.
Kumulativno ~1770 konfiguracija.

## Krug 23 — modeli mentora (predregistracija, 2026-12-02)
Zahtjev: laboratorij uči iz videa trejdera (ICT, ApolloMMXM, MMXM Trader, Sir Pickle, TTrades, Smart Money Balkan).
Transkripti nisu automatski skinuti (uvjeti YouTubea/X-a to zabranjuju). Testiraju se **javno opisani** modeli kao
eksplicitna pravila (`engine/strategies/mentors.py`). To je naše tumačenje pojmova, a ne privatna pravila autora:
- `ict2022` — sweep likvidnosti (swing na ulaznom TF-u / PDH-PDL / azijski raspon / H1-H4 swing) → pomak koji zatvori
  iza zadnjeg potvrđenog suprotnog swinga (MSS) i ostavi FVG, sve unutar 12 svijeća istog dana → limit ulaz na rubu FVG-a,
  na CE ili na OTE 70,5 % pomaka; SL na ekstremu sweepa. Jedan trade dnevno po smjeru.
- `ict2022 target=origin` — aproksimacija MMXM-a: cilj je ishodište niza prema sweepu (najviši high / najniži low
  48 svijeća prije sweepa), najmanje 1:2.
- `judas` — Judas swing / Power of 3: azijski raspon 19–24 NY; u prozoru (London 02–05, NY 07–11 ili oba) cijena uzme
  azijski high/low i ode iza ponoćnog opena, prva svijeća koja zatvori natrag preko ponoćnog opena → ulaz suprotno, SL
  na ekstremu. Bias: bez / D trend / prethodni dan. Po3 varijanta: cilj high/low prethodnog dana.
- `crt_cisd` — fraktalni CRT u stilu TTrades: C2 (H1/H4 u nastanku) probije C1, cijena se vrati u C1 i niži TF napravi
  CISD → ulaz prema drugoj strani C1, SL ekstrem C2.
- Kombinacije: iste ideje + filtar dnevnog biasa (`f_dbias`).
- 48 + 8 + 27 + 6 + 16 + 8 = **113** konfiguracija × FX, BTC/ETH, zlato (PAXG) + kontrola na slučajnom hodu.
**Kriteriji nepromijenjeni** (svaki simbol train i val n ≥ 30 i Ø R > 0, BH-FDR p < 0,05 preko svih konfiguracija).

## Krug 23 — ishod: **0 prolaza od 339** (113 × 3 tržišta)
| Tržište | Pozitivno u svim ćelijama | Najbolja | Ø R | n |
|---|---|---|---|---|
| FX EURUSD/GBPUSD | 3/113 (sve s n < 30 po ćeliji) | ICT 2022: sweep PDH/PDL, H4 trend, London, ulaz rub FVG-a, RR 2 | +0,55 | 39 |
| FX | | ICT 2022 + dnevni bias, PDH/PDL, NY jutro, RR 2 (GBP train −0,03) | +0,25 | 96 |
| BTC/ETH | 2/113 (n ≤ 9) | ICT 2022 OTE, azijski raspon, London | +0,36 | 53 (val n=3) |
| Zlato PAXG | 0 s n ≥ 30 | ICT 2022 daje 1–6 tradeova (PAXG M5 svijeće) | — | ≤ 6 |
| Slučajni hod (kontrola) | 0/113 | MMXM varijanta | **+0,51** | 61 |
Najbolja FX varijanta (+0,55 R, 39 tradeova kroz 3 godine) izgleda dobro, ali slučajni hod bez ikakvog ruba daje
+0,51 R s 61 tradeom → razlika je u razini šuma. Kriteriji se ne mijenjaju; test godina 2025 se ne otvara.
Kandidat za praćenje unaprijed (paper, NEPOTVRĐENO): `ict2022` London + PDH/PDL + H4 — treba ~2 godine signala za n ≥ 30.
Kumulativno ~2110 konfiguracija, 0 intradnevnih prolaza.

## Krug 24 — Fundamentalna analiza: reakcija cijene na US makro objave (predregistracija, 2026-12-03)
Izvor: slajdovi „CPI kvantitativni model“ i „Market spike“ (Broker Hunt). Autorov vlastiti OOS test CPI modela:
točnost smjera 49,19 %, AUC 0,482, dakle bez ruba. Ovdje se provjerava na našim podacima. Sve je zapisano prije pokretanja.
- **Događaji**: FRED kalendar objava (`data/fundamental/release_dates.json`, CT → UTC): CPI (+ temeljni), PPI, NFP,
  maloprodaja, BDP, PCE, JOLTS, tjedni zahtjevi za naknadu, FOMC (sastanci s projekcijama). Kalendar postoji tek od 2025.,
  pa je uzorak 2025. (EURUSD/GBPUSD M1, do 31. 12. 2025.) i 2025.–2026. (PAXG M5 kao zlato, do 1. 12. 2026.).
  Ista minuta s više objava = jedan događaj (prioritet: FOMC > NFP > CPI > PCE > PPI > maloprodaja > BDP > JOLTS > zahtjevi).
- **Mjere** (log povrati r = 100·ln(Pt/Pt−1), P0 = zadnja cijena prije t0):
  CAR(0,k) za k = 1, 5, 15, 30, 60 min; RV prije/poslije = Σr² 30 min prije i 30 min poslije, VR = RV_poslije/RV_prije.
- **Uzorak spikea**: impuls = ekstrem u 0–5 min, smjer d = predznak (ekstrem − P0); P30 = cijena u 30. minuti.
  Reversal Ratio RR = (ekstrem − P30)·d / |ekstrem − P0|.
  **A/B (preokret)**: RR > 1 (P30 se vratio preko P0; A = bikovski spike pa medvjeđi preokret, B obrnuto);
  **C (nastavak)**: (P30 − P0)·d ≥ |ekstrem − P0|; inače **djelomičan povrat**.
- **Pravila za trgovanje** (4): prati (ulaz u smjeru d na zatvaranju 5. minute) ili blijedi (suprotno), izlaz u 30. ili
  60. minuti. Trošak = 3 × normalni round-trip (širi spread oko vijesti); PAXG 2 × kripto trošak.
  Prolaz: n ≥ 30 po instrumentu, Ø neto > 0 na svakom instrumentu **i** u obje kronološke polovice, BH-FDR p < 0,05
  preko svih 4 × instrumenata. PF > 2 ili win > 70 % = sumnja na grešku.
- **CPI model iznenađenja** (Model 1): CAR(0,30) = a + b·Z, Z = iznenađenje / σ, σ = proširujući std prethodnih
  iznenađenja (min 12, shift 1), HC3 greške, kronološki 70/30 → OOS R² i točnost smjera. Konsenzus prognoze nemamo
  besplatno, pa je **PROXY** iznenađenje = stvarni m/m − prethodni m/m (FRED revidirane vrijednosti, ne prvo
  objavljivanje). Prava prognoza ulazi samo kroz upload CSV-a (`datum, stvarno, prognoza`) ili ubuduće iz kalendara.
  Model 2 iz slajdova (ΔDXY, ΔUS2Y) se ne radi: nema minutnih podataka DXY i US2Y (piše „nema podataka“).

## Krug 25 — Kvantitativne financije (predregistracija, 2026-12-03)
Izvori: slajdovi „Tests to determine if a pair is worth trading“, „Quantitative Finance Essentials 01–04“
(Gatev i sur. 2006, Andersen i sur. 2003, Lo i MacKinlay 1988, Jegadeesh i Titman 1993) i „4 projects in QF“
(Deflated Sharpe, Kelly, Hawkes, gustoća iz opcija, predikcijska tržišta). Plus footprint/order flow.
- **Isplativost parova** (`engine/pairs.py`), dnevne log cijene, kronološki 70/30. Na treningu: OLS hedge omjer,
  Engle-Granger ADF (AIC lagovi, MacKinnon kritične vrijednosti −3,90/−3,34/−3,04), poluvrijeme −ln2/β.
  Pravilo: ulaz |z| ≥ 2, izlaz z = 0, stop |z| ≥ 4, vremenski stop 3 × poluvrijeme. Trošak po nozi (FX 2 bp, kripto 18 bp).
  **ISPLATIVO (NEPOTVRĐENO)** samo ako EG p < 5 % na treningu, poluvrijeme 1–60 dana, ≥ 5 OOS tradeova i Ø OOS > 0.
  Lab svemir: 9 FX tečajeva (FRED dnevno, svi parovi = 36) i 20 kripto valuta (svi parovi = 190), BH-FDR preko svih
  parova na t-testu OOS tradeova. Kontrola: 200 parova neovisnih slučajnih hodova (očekujemo ~5 % lažnih „kointegracija“).
- **Mean reversion** (jedan instrument): Lo-MacKinlay omjer varijance VR(q), q = 2, 5, 10 (heteroskedastično robusni z*);
  pravilo z = (P − SMA20)/σ20, ulaz |z| > 2 suprotno, izlaz z = 0; 70/30; trošak.
- **Momentum**: vremenski (12-1 mj., mjesečno, long/flat i long/short) i presječni (kripto, 126 dana, top/bottom 20 %,
  tjedni rebalans); 70/30, trošak; usporedba s kupi-i-drži.
- **Realizirana volatilnost**: RV iz 1-min, 5-min i dnevnih povrata (učinak frekvencije); HAR-RV prognoza
  (Corsi 2009) OOS R² protiv naivne (jučerašnji RV).
- **Deflated Sharpe** (Bailey i López de Prado 2014) na najboljoj od svih ~2110 testiranih konfiguracija laba:
  E[max SR] ≈ σ_SR·((1−γ)Z⁻¹(1−1/N) + γZ⁻¹(1−1/(Ne))) i DSR = Φ((SR−SR0)√(T−1)/√(1−skew·SR+(kurt−1)/4·SR²)).
- **Kelly** f* = (bp − q)/b iz statistike strategija laba (pri negativnom rubu f* = 0, ne ulaže se).
- **Hawkes** (eksponencijalna jezgra, MLE): vremena 5-min povrata |r| > 4σ (BTC, ETH, PAXG); omjer grananja n = α/β,
  OOS log-vjerodostojnost protiv Poissona. Opisno (grupiranje šokova), nije signal.
- **Order flow** (Binance M5 s taker buy volumenom, BTC/ETH): delta = kupnja − prodaja, delta_z (288 svijeća, shift 1).
  Pravila: (a) nastavak: |delta_z| > 2 → 12 svijeća u smjeru delte; (b) apsorpcija: |delta_z| > 2 i |povrat| < 0,25·ATR
  → suprotno od delte 12 svijeća; (c) CVD divergencija: novi 48-svijećni high/low cijene bez novog CVD ekstrema → suprotno,
  12 svijeća. Kripto trošak. Kripto split: train 2020–23, val 2024 (2025+ je već otvoren, samo informativno).
  Prolaz: n ≥ 30 po simbolu i periodu, Ø > 0 svugdje, BH-FDR p < 0,05.
- **Footprint** (živo, Binance aggTrades): volumen po cijeni kupnja × prodaja, delta, POC, VAH/VAL, dijagonalne
  neravnoteže ≥ 300 %. Alat za gledanje, ne strategija. FX iz HistData nema volumena → za FX „nema podataka“.
- **Ne radi se**: gustoća vjerojatnosti iz opcija (nema besplatnog izvora opcijskih lanaca s dopuštenim uvjetima),
  arbitraža Kalshi/Polymarket (predikcijska tržišta, geo-ograničenja, nisu ulaganja).
**Kriteriji nepromijenjeni**; negativni rezultati se objavljuju.

## Krug 24 — ishod: **0 od 4 pravila prolazi**
| Instrument | Događaja | Ø pomak 30 min | Preokret A/B | VR poslije/prije | Najbolje pravilo (neto) |
|---|---|---|---|---|---|
| EURUSD M1 2025 | 102 | 0,088 % | 38 % | 1,78× | blijedi 30 min −0,029 %/trade |
| GBPUSD M1 2025 | 102 | 0,080 % | 39 % | 1,52× | blijedi 30 min −0,038 % |
| PAXG M5 2025–26 | 208 | 0,274 % | 30 % | 1,92× (NFP 11×, FOMC 19×) | blijedi 60 min −0,337 % |
- Volatilnost nakon objave jasno raste (NFP, CPI, FOMC najviše), dakle reakcija postoji. Smjer nakon prvih 5 minuta ipak
  nije predvidljiv: bruto rezultat praćenja i blijeđenja je oko 0, a nakon širih troškova oko vijesti sva su pravila negativna.
- CPI model iznenađenja (PROXY): EURUSD n = 10, OOS točnost 33 % (3 test točke); PAXG n = 20, OOS točnost 50 %, R² 0,08.
  To se slaže s autorovim OOS rezultatom (49 %, AUC 0,48): nema ruba. Pravi konsenzus može se učitati CSV-om.
- Stalni rad: radnik svakih 15 min mjeri svaku novu objavu na PAXG i BTC (Binance 1-min), jednom tjedno osvježava kalendar i lab.

## Krug 25 — ishod: **ništa ne prolazi nakon korekcije za višestruko testiranje**
- **Parovi**: FX 10/36 kointegrirano na treningu, 2 zadovoljavaju pravilo para (AUDUSD/USDNOK, USDCAD/USDNOK). Kripto 76/780
  kointegrirano, 7 zadovoljava pravilo para (n OOS 5–15; dio s PF > 2 označen kao sumnja). **BH-FDR: 0 prolaza.**
  Kod gotovo svih kointegracija se na zadnjih 30 % raspala. Kontrola: neovisni slučajni hodovi daju 3 % lažnih kointegracija i 0 % lažnih prolaza.
- **Omjer varijance**: FX, kripto i nafta su blizu VR = 1 (slučajni hod). NASDAQ ima značajan kratkoročni povrat na sredinu
  (VR(2) = 0,90, z −3,5), ali pravilo z ± 2 nakon FDR-a ne prolazi ni na jednom od 16 instrumenata.
- **Momentum**: vremenski 12-1 bolji od kupi-i-drži izvan uzorka na 3/16 instrumenata. Presječni kripto (40 valuta) daje
  na treningu Sharpe 0,31, a izvan uzorka −0,01.
- **Realizirana volatilnost**: EURUSD 7,6 % (1 min) prema 7,1 % (dnevno), dakle mikrostruktura malo napuhuje RV.
  HAR-RV prognoza ima 17–36 % manju grešku od naivne (OOS R² 0,13–0,57). Korisno za veličinu pozicije i rizik, ne za smjer.
- **Hawkes**: omjer grananja 0,41–0,48 (BTC, ETH, PAXG), poluživot 26–46 min, izvan uzorka bolji od Poissona. Šokovi se grupiraju.
- **Order flow** (nastavak, apsorpcija, CVD divergencija): bruto ±0,02 % po tradeu na 2–10 tisuća tradeova, dakle nema ruba
  ispred troška 0,18 %. Svako pravilo neto −0,16 do −0,23 %.
- **Deflated Sharpe** najbolje od 2110 konfiguracija (ict2022 London): SR/trade 0,355, a granica sreće SR0 je 0,317.
  DSR 0,59 < 0,95, pa nije dokazano i Kelly = 0.

## Krug 26 — pred-registracija: strategije korisnika (više korisnika, sva tržišta) i forward test
Zapisano **prije** prvog uključivanja signala; kriteriji se kasnije ne mijenjaju.
- **Izvor strategije**: ~10 tradeova na suho na replay chartu (forex HistData 2022–2025, kripto i zlato PAXG s Binance
  javnih podataka od 2021, dionice/ETF dnevno samo iz izvora koji nije DEMO). Kod traži postavke postojećih obitelji
  (ICT/sesijske samo unutardnevno; RSI, MACD, MA presjek, Donchian, Bollinger na svim tržištima) koje ponavljaju najviše
  tradeova (isti smjer, ±2 h unutardnevno, ±1,5 svijeće dnevno). Izbor postavki = in-sample.
- **Backtest spremljene strategije**: cijela povijest tržišta (FX 2022–2025, kripto zadnje 2 godine, dnevno sve dostupno),
  kronološki **70/30** (prvih 70 % vremena in-sample, zadnjih 30 % out-of-sample), s troškovima (FX pipovi, kripto 0,18 %,
  dionice ≈ 0,1 % po krugu). OOS prolaz: **n ≥ 30, Ø R > 0, jednostrani p < 0,05**. PF > 2 ili win > 70 % = sumnja na bug.
- **Forward test** (uživo, signali samo vlasniku): broje se samo signali nastali **nakon prvog uključivanja**, na zatvorenim
  svijećama (svijeća u nastajanju se odbacuje), s istim kodom kao backtest. DEMO izvor ne daje signale.
- **Kriterij za fazu 4 (izvršavanje naloga)**: forward **n ≥ 30 zatvorenih signala, Ø R > 0, p < 0,05**. Ispunjen kriterij
  **ne otključava ništa sam**: faza 4 traži izričito odobrenje vlasnika aplikacije i poseban kod koji ne postoji. Do tada
  aplikacija šalje samo signale. Sve strategije ostaju NEPOTVRĐENO dok forward test ne prođe.
- Provjera alata (ne rezultat): Donchian H4 na BTC+ETH (2024-12 – 2026-12) daje IS Ø R −0,02 (n 203), OOS Ø R −0,07
  (n 94, p 0,64), dakle **ne prolazi**. To pokazuje da alat ne „uljepšava“ rezultat.

### Krug 26 — dodatak (3. 12. 2026.): kontrole uz rezultat (kriteriji se NE mijenjaju)
Zapisano prije nego što ijedna korisnička strategija ima forward rezultat. Kriteriji iznad ostaju isti; ovo su samo
dodatni podaci koji se uvijek prikazuju uz njih:
- **Kontrola suprotnog smjera**: za svaki OOS trade (i svaki forward signal) isti ulaz, isti stop i cilj u obrnutom smjeru.
  Uparena razlika, jednostrani p (strategija > kontrola).
- **Kontrola nasumičnog vremena**: isti broj OOS tradeova, isti smjer i rizik, ulaz u nasumičnoj svijeći istog razdoblja,
  30 ponavljanja; permutacijski p. „Bolje od slučaja" = obje kontrole p < 0,05.
- **Pojas backtesta**: forward Σ R uspoređuje se s 95 % pojasom iz OOS (Ø R · k ± 1,96 · sd · √k).
- **Kvaliteta izvršenja**: kašnjenje od zatvaranja svijeće do signala i slippage u R (tržišni ulazi viđeni unutar 15 min).
- **Stabilnost izbora** (graditelj): bootstrap 300× tradeova na suho — koliko često pobijedi ista postavka; Wilson CI za
  udio pogođenih tradeova.

## Krug 27 — intraday na zlatu, nafti i US indeksima (predregistracija, 3. 12. 2026., PRIJE ikakvih podataka)
Povod: korisnik želi „bot“ poput Hermesa (zatvoreni, plaćeni intraday bot za funded račune na metalima, nafti i US
indeksima; pravila nisu javna, provjerljivih rezultata nema). Ne kopiramo ga; testiramo **naša već definirana pravila**
na tim tržištima. Napisano dok u repou nema nijedne datoteke za ova tržišta.
- **Tržišta i podaci**: XAUUSD, USOIL (HistData `WTIUSD`), US500 (`SPXUSD`), US100 (`NSXUSD`) — HistData M1, besplatno
  preuzimanje, isto vrijeme (EST → UTC) kao FX. PAXG se **ne** koristi kao zamjena za XAUUSD (M5 svijeće su mu često doji).
- **Pravila (bez novog podešavanja)**: istih 221 konfiguracija kao krug 22 (ORB, 108) + krug 23 (modeli mentora, 113),
  nepromijenjene. Nijedan parametar se ne bira prema ovim tržištima.
- **Podjela**: train 2022–2023, validacija 2024; test 2025 zapečaćen (otvara se jednom, za najviše 3 kandidata koji prođu,
  zasebna oznaka; ako nitko ne prođe — ne otvara se).
- **Troškovi** (retail CFD, namjerno skuplje): XAUUSD spread 0,35 $ + slippage 0,10 $; USOIL 0,04 $ + 0,01 $;
  US500 0,6 boda + 0,25; US100 2,0 boda + 0,5. Pravilo motora o minimalnom stopu (≥ 2 × round-trip) vrijedi.
- **Kriterij prolaza, za svako tržište zasebno** (red = konfiguracija × tržište, 884 reda):
  1. train i validacija: svaki n ≥ 30 i Ø R > 0 nakon troškova;
  2. jednostrani p (H0: Ø R ≤ 0) na spojenim train+val tradeovima prolazi **BH-FDR q = 0,05** preko svih 884 redova
     **plus 2110 ranijih konfiguracija računatih kao p = 1** (kumulativno, strože);
  3. PF > 2 ili win > 70 % = sumnja na grešku, ne prolaz.
- **Kontrola**: isti postupak na slučajnom hodu po tržištu (`--dataset rw`); očekivano 0 prolaza.
- **Ishod**: i ako nešto prođe, strategija ostaje **NEPOTVRĐENO** dok forward test (krug 26: n ≥ 30, Ø R > 0, p < 0,05)
  ne prođe. Aplikacija šalje samo signale; prop-firm zaštita (dnevni/ukupni gubitak, broj tradeova, gubici zaredom,
  vijesti) je filtar signala i **ne mijenja** ove kriterije ni statistiku (blokirani signali se i dalje bilježe).
- Kod: `backend/lab/cfd.py` (`python -m lab.cfd status`, `python -m lab.cfd search`, `--dataset rw`).

## Krug 27 — ishod: **0 prolaza od 663** (221 × XAUUSD, US500, US100; nafta: nema podataka)
Podaci: HistData MetaTrader M1 2022–2024 (korisnik ih je dodao 4. 12. 2026.); 2025 ostaje zapečaćena.
| Tržište | Train i val n ≥ 30, Ø R > 0 | Prolaz (BH-FDR) | Slučajni hod: isto mjerilo |
|---|---|---|---|
| US100 (Nasdaq 100) | 14 / 221 | 0 | **15 / 221** |
| US500 (S&P 500) | 6 / 221 | 0 | 1 / 221 |
| XAUUSD (zlato) | 0 / 221 | 0 | 0 / 221 |
Najzanimljiviji red: US100, ORB proboj 15-min raspona na otvaranju New Yorka, izlaz na kraju dana — train +0,35 R (n 445),
val +0,18 R (n 252), spojeno +0,29 R, p = 0,019, ali **p nakon BH = 1,0**. Slučajni hod s istom volatilnošću na US100
daje jednako mnogo „pozitivnih“ pravila (15 naprema 14), pa razlika nije iznad šuma. Kriteriji se ne mijenjaju; test
godina 2025 se ne otvara. Kumulativno ~2770 konfiguracija, 0 intradnevnih prolaza. ORB US100 se može pratiti kao
paper/forward NEPOTVRĐENO ako korisnik to izričito želi; ne šalje se kao potvrđen signal.

## Krug 28 — agentski stol (predregistracija, 4. 12. 2026., PRIJE prve presude)
Povod: korisnik pita za „trading agente“ (TradingAgents, ai-hedge-fund…). Ne koristimo plaćeni LLM; preuzimamo samo
strukturu rasprave: **Bik**, **Medvjed**, **Risk manager**, **Sudac** — sve po fiksnim pravilima nad dubinskom analizom.
- **Argumenti (fiksne težine)**: svaki faktor sinteze s smjerom ±1 daje 1 bod svojoj strani; *Order flow (5D profil)*
  i *Makro (FRED)* daju 2; opcijski stup 1; „prvo gore/dolje“ ≥ 60 % daje 1. Bik = zbroj za rast, Medvjed = za pad.
- **Sudac**: neto = Bik − Medvjed. |neto| ≥ 4 → smjer (KUPI/PRODAJ), inače BEZ POZICIJE. Cilj i poništenje = plan iz
  dubinske analize (5 dana, razine ≥ ½ dnevne σ od cijene); bez razine → granica 1σ.
- **Risk manager (veto)**: DEMO podaci; važna objava za valute elementa u idućih 24 h; omjer nagrada/rizik < 1;
  prop-firm zaštita korisnika blokira. Vetirana presuda je BEZ POZICIJE, ali se njezin smjer prati zasebno.
- **Mjerenje**: primarni skup = dnevni rad radnika (21:43 UTC) nad 8 elemenata stola (EURUSD, GBPUSD, XAUUSD, BTCUSDT,
  ETHUSDT, SPY, VWCE, AAPL), najviše jedna presuda po elementu dnevno. Ishod na satnim svijećama najviše 7 kalendarskih
  dana: cilj prvi → +nagrada/rizik R; poništenje prvo (ili oboje u istoj svijeći) → −1 R; istek → R po zadnjoj cijeni.
  Trošak −0,05 R po presudi. Kontrola: isti ulaz i iste udaljenosti, smjer bacanjem novčića (fiksno po id-u).
- **Kriterij uspjeha (ne mijenja se)**: tek nakon ≥ 100 zatvorenih ne-vetiranih presuda iz primarnog skupa:
  Ø R > 0 uz jednostrani t-test p < 0,05 **i** Ø R veći od kontrole (Welch, p < 0,05). Prije toga piše „premalo“.
  PF > 2 ili pogodak > 70 % tretira se kao greška u mjerenju. Promjena bilo koje težine ili praga = novi krug, brojač od 0.
- Do prolaza sve je **NEPOTVRĐENO**; nema izvršavanja naloga.

## Krug 29 — Markova v4: H4 bias IRL → ERL, CISD + SMT na M15 / M30 / M5 (predregistracija, 4. 12. 2026., PRIJE pokretanja)
Povod: korisnik je opisao kako stvarno trguje. Jedna konfiguracija, **bez pretrage parametara**; sve odluke ispod
napisane su prije prvog pokretanja koda i ne mijenjaju se nakon rezultata (promjena = novi krug, brojač od 0).
- **Bias (H4)**: najnoviji H4 FVG (bilo kojeg smjera) na zatvorenim H4 svijećama određuje smjer (bullish → long,
  bearish → short). Novi H4 FVG zamjenjuje stari.
- **ERL**: prva vanjska likvidnost u smjeru biasa = najbliži nepokupljeni potvrđeni H4 swing (k = 3, najviše 120 H4 svijeća
  unatrag) poznat na zatvaranju svijeće koja je stvorila FVG. Nema ERL-a → nema biasa.
- **Bias vrijedi samo IRL → ERL**: od nastanka FVG-a dok cijena ne dotakne ERL, dok H4 svijeća ne zatvori tijelom kroz
  drugu stranu FVG-a, ili dok ne nastane noviji H4 FVG.
- **Dodir**: traži se samo **prvi** dodir FVG-a (M5 svijeća ulazi u zonu). Po jednom FVG-u najviše jedan trade.
- **Ulaz**: od prvog dodira traži se Markov CISD (svijeća fitiljem pokupi prethodnu svijeću, tijelo ostane unutra; zatim
  zatvaranje tijelom iza te prethodne svijeće) uz SMT, na M15, M30 i M5 (svijeće složene iz M5, samo zatvorene), u
  prozoru od **3 sata od dodira**. Uzima se prvi CISD koji se potvrdi; ako se dva potvrde u istoj M5 svijeći, prednost
  M15 > M30 > M5. Nakon dodira i 3 sata bez CISD-a + SMT-a: nema tradea.
- **SMT**: na istom TF-u kao CISD, od dodira do CISD-a: jedan instrument probije ekstrem zadnjih 20 svijeća prije dodira,
  a par ne (u bilo kojem redoslijedu). Parovi: EURUSD ↔ GBPUSD, US500 ↔ US100, BTCUSDT ↔ ETHUSDT. DXY (korisnik ga je
  naveo kao alternativu za EURUSD) nema besplatnih M1 podataka u repou → u backtestu se ne koristi. XAUUSD: nema
  podataka za srebro → nema SMT-a → ne trguje se.
- **Nalog**: limit na CISD razini; SL iza ekstrema od dodira do CISD-a; TP = ERL. Nema tradea ako je R:R < 1 ili je
  stop manji od 2 × trošak. Bez break-evena. Limit vrijedi 12 M5 svijeća (1 h), otkazuje se ako cilj dođe prije ulaza.
  Najdulje držanje 5 dana. Cijeli dan, bez filtra sesije.
- **Podaci i troškovi**: HistData M1 2022–2025 (EURUSD, GBPUSD, US500, US100), troškovi kao u krugu 27 i za FX kao u
  laboratoriju.
- **Kriterij (krug 26, strategije korisnika; ne mijenja se)**: kronološki 70/30 po tržištu; OOS (zadnjih 30 %):
  **n ≥ 30, Ø R > 0, jednostrani p < 0,05**, za svako tržište zasebno, i spojeno FX (EURUSD + GBPUSD) te indeksi.
  PF > 2 ili win > 70 % = sumnja na grešku. Uz to se prikazuju kontrole kruga 26 (suprotni smjer, nasumično vrijeme) i
  isti kod na slučajnom hodu (očekivano: ništa).
- **Ishod**: i ako prođe, ostaje **NEPOTVRĐENO** dok forward test (n ≥ 30, Ø R > 0, p < 0,05) ne prođe. Samo signali;
  faza 4 (nalozi) zaključana bez izričitog odobrenja.
- Kod: `engine/strategies/families.py` `detect_marko_v4`, `backend/lab/marko_v4.py`.

## Krug 29 — ishod: **ne prolazi ni na jednom tržištu**
Isti dan, kod pokrenut jednom (`python -m lab.marko_v4`, pa `--dataset rw`). HistData 2022–2025, 70/30 po tržištu.
| Tržište | In-sample n / Ø R | OOS n | OOS Ø R | p | Win | PF | Prolaz |
|---|---|---|---|---|---|---|---|
| EURUSD | 89 / −0,33 | 43 | +0,50 | 0,26 | 19 % | 1,59 | ne |
| GBPUSD | 78 / −0,21 | 32 | −0,43 | 0,91 | 13 % | 0,53 | ne |
| US500 | 34 / −0,47 | 17 | −0,62 | 0,98 | 12 % | 0,32 | ne (n < 30) |
| US100 | 50 / −0,32 | 22 | −0,60 | 0,97 | 9 % | 0,35 | ne (n < 30) |
| FX spojeno | | 75 | +0,11 | 0,41 | 16 % | 1,12 | ne |
| Indeksi spojeno | | 39 | −0,61 | 0,996 | 10 % | 0,34 | ne |
Ukupno 365 tradeova u 4 godine (≈ 1,8 tjedno na 4 tržišta); izlazi: 314 SL, 48 TP, 3 istek. Dobitni trade u medijanu
≈ +3,3 R, ali pogađa samo ~1 od 7. Kontrole (EURUSD OOS): suprotni smjer p = 0,38, nasumično vrijeme p = 0,03 → ne
„bolje od slučaja“ (traže se obje). **Slučajni hod** s istom volatilnošću daje isti oblik (win 13–18 %, FX OOS Ø R +0,37,
p = 0,12), dakle ni pozitivni EURUSD OOS nije iznad šuma. Kriteriji se ne mijenjaju. Strategija je u aplikaciji
(Backtesting → „Markova v4“) da korisnik na chartu provjeri vidi li kod iste setupove kao on; svaka izmjena pravila
(npr. drugačiji SL ili CISD samo na M15) = novi krug s novom predregistracijom.

## Krug 30 — Markova v4 + killzone (predregistracija, 4. 12. 2026., PRIJE pokretanja)
Povod: korisnik je pogledao setupove kruga 29 i rekao da su ulazi bili u „neprofitabilnom vremenu“. Odgovori korisnika
(zapisani doslovno): killzone **po zagrebačkom vremenu London 08–11, New York 13–16**; QT „samo kao dodatna potvrda“;
u killzoni mora biti **ulaz**. Sve ostalo je **identično krugu 29** (isti kod, isti 3-satni prozor od dodira).
- **Jedina promjena**: CISD + SMT mora se potvrditi zatvaranjem svijeće unutar killzone (08:00 < zatvaranje ≤ 11:00 ili
  13:00 < zatvaranje ≤ 16:00, Zagreb), a limit vrijedi najdulje do kraja te iste killzone (inače i dalje najviše 1 h).
  Ako je prvi CISD izvan killzone, traži se sljedeći unutar istog 3-satnog prozora. Dodir FVG-a može biti bilo kada.
- **QT**: ne filtrira. Uz svaki trade bilježi se dnevni kvartal (ciklus od 18:00 NY, kvartali po 6 h) i 90-minutni
  kvartal — samo za prikaz. Uspješnost po kvartalu se **ne** gleda u ovom krugu (bilo bi naknadno biranje).
- **Kriterij, podaci, troškovi, kontrole i slučajni hod**: isto kao krug 29 (70/30 po tržištu, OOS n ≥ 30, Ø R > 0,
  p < 0,05; PF > 2 ili win > 70 % = sumnja na grešku). Napomena: krug 30 je drugi pokušaj na istim podacima; i prolaz
  bi se morao potvrditi forward testom prije bilo kakve tvrdnje.

## Krug 30 — ishod: **ne prolazi; premalo tradeova**
| Tržište | In-sample n / Ø R | OOS n | OOS Ø R | p |
|---|---|---|---|---|
| EURUSD | 31 / −0,66 | 14 | +1,97 | 0,19 |
| GBPUSD | 22 / +0,53 | 12 | −0,32 | 0,73 |
| US500 | 10 / −0,78 | 6 | +0,14 | 0,43 |
| US100 | 9 / +0,75 | 5 | −1,02 | 1,0 |
| FX spojeno | | 26 | +0,91 | 0,23 |
Ukupno 124 tradea u 4 godine na 4 tržišta; nijedan OOS red nema n ≥ 30. Slučajni hod s istim pravilima: FX OOS Ø R +0,57
(n 79, p 0,10) — isti red veličine, dakle bez dokaza. Kriteriji se ne mijenjaju.

## Krug 31 — Markova v4 + killzone na ≥ 400 tradeova (predregistracija, 4. 12. 2026., PRIJE pokretanja)
Povod: korisnik traži test na najmanje 400 tradeova. Pravila su **točno krug 30** (killzone London 08–11, NY 13–16
Zagreb; sve ostalo krug 29), bez ikakve promjene. Povećava se samo uzorak:
- **Tržišta**: EURUSD, GBPUSD, US500, US100 (HistData 2022–2025) + **BTCUSDT ↔ ETHUSDT** (Binance M5, 2019-09 –
  2026-11, troškovi 0,18 % po krugu; SMT jedan s drugim). Više nema besplatnih podataka u repou.
- **Primarni kriterij (spojeno svih 6 tržišta)**: 70/30 kronološki po tržištu; spojeni OOS **n ≥ 30, Ø R > 0, p < 0,05**,
  i spojeni in-sample Ø R > 0. Uz to po tržištu (informativno) i kontrole kruga 26 te slučajni hod.
- **Ako ukupno bude < 400 tradeova**, to se piše kao rezultat; tada se (unaprijed određeno, kao drugi red, ne kao
  zamjena) prikazuju i pravila kruga 29 (cijeli dan) na istih 6 tržišta s istim kriterijem.
- Kod: `python -m lab.marko_v4 --round 31` (i `--dataset rw`).

## Krug 31 — ishod: **ne prolazi ni na 670 tradeova**
| Pravila | Tržišta | Ukupno n | In-sample Ø R | OOS n | OOS Ø R | OOS p | Win |
|---|---|---|---|---|---|---|---|
| Krug 30 (killzone) | 6 | 190 | −0,37 | 58 | +0,20 | 0,37 | 16 % |
| Krug 29 (cijeli dan), drugi red | 6 | **670** | **−0,34** | 194 | **−0,17** | 0,79 | 15 % |
S killzonama ni 6 tržišta ne daje 400 tradeova (190), pa je, kako je zapisano, prikazan drugi red: 670 tradeova,
in-sample −0,34 R po tradeu (p za > 0: 0,9996), OOS −0,17 R. Kripto sama: 305 tradeova, IS −0,37 R, OOS −0,20 R.
Slučajni hod (cijeli dan, 6 tržišta, 1735 tradeova): IS −0,17 R, OOS +0,08 R — stvarni rezultat nije bolji od slučaja.
Zaključak: pravila kakva su zapisana gube nakon troškova; kriteriji se ne mijenjaju. Ostaje: provjera na chartu s
korisnikom (vidi li kod iste setupove), pa eventualno nova, unaprijed zapisana pravila.

## Krug 32 — konfluencija svih strategija (predregistracija, 4. 12. 2026., PRIJE pokretanja)
Povod: korisnik traži da se sve isprobane strategije spoje u jednu koja ih kombinira. Pravilo spajanja je jedno i
zapisano je prije podataka (korisnik ga je potvrdio: „Backtestiraj mi to“).
- **Modeli (12, fiksno)**: sve obitelji iz Backtestinga u aplikaciji s **zadanim postavkama** (prva opcija svakog
  parametra, `backtest_lab.to_config(obitelj, {})`), bez ikakvog biranja prema rezultatu: marko_v4 (s killzonom),
  ict_marko_v31, orb2, quarterly, ict2022, judas, crt_cisd, rsi_rev, macd_cross, ma_cross, donchian, bollinger.
- **Signal modela**: kao u pojedinačnom backtestu (isti simulator, isti troškovi); vrijeme = zatvaranje svijeće odluke.
- **Konfluencijski trade**: kad model A da signal u smjeru d, a **barem jedan drugi model** dao je signal u istom smjeru
  u zadnjih **60 minuta** (uključivo), i svijeća odluke se zatvara **u killzoni** (Zagreb 08–11 ili 13–16) → uzima se
  trade modela A (njegov ulaz, SL, TP i ishod iz simulatora; neispunjen limit = nema tradea). Najviše jedan
  konfluencijski trade po tržištu po satu (prvi).
- **Tržišta**: EURUSD, GBPUSD, US500, US100 (HistData 2022–2025), BTCUSDT, ETHUSDT (Binance M5 2019-09 – 2026-11).
- **Kriterij (ne mijenja se)**: 70/30 kronološki po tržištu, spojeno svih 6: in-sample Ø R > 0 **i** OOS **n ≥ 30,
  Ø R > 0, p < 0,05**. PF > 2 ili win > 70 % = sumnja na grešku. Uz to: svaki od 12 modela sam za sebe na istim
  podacima (usporedba) i isti postupak na slučajnom hodu (kontrola).
- Kod: `python -m lab.confluence` (i `--dataset rw`).

## Krug 32 — ishod: **ne prolazi (3968 tradeova)**
| Tržište | In-sample n / Ø R | OOS n / Ø R | OOS p |
|---|---|---|---|
| EURUSD | 450 / −0,12 | 181 / −0,09 | 0,81 |
| GBPUSD | 420 / −0,16 | 176 / −0,01 | 0,55 |
| US500 | 384 / −0,21 | 181 / +0,02 | 0,42 |
| US100 | 417 / −0,06 | 157 / +0,02 | 0,41 |
| BTCUSDT | 524 / −0,17 | 198 / −0,17 | 0,96 |
| ETHUSDT | 601 / −0,15 | 279 / −0,04 | 0,69 |
| **Spojeno** | **2796 / −0,15** | **1172 / −0,05** | 0,88 |
Win 34–37 %. Slučajni hod s istim postupkom: IS −0,14 R (n 3164), OOS −0,14 R (n 1446) — stvarni rezultat je u istoj
zoni; konfluencija je nešto manje loša od većine pojedinačnih modela (OOS −0,12 do −0,29 R kod onih s n > 400), ali
ostaje negativna nakon troškova. Pojedinačni modeli s malim n (ma_cross 56, marko_v4 58, donchian 115) nisu dokaz.
Kriteriji se ne mijenjaju. Konfluencija se može koristiti samo kao alat za analizu na chartu (NEPOTVRĐENO).

## Krug 33 — zaključani kripto dnevni trend na 14 novih tržišta s dugom poviješću (predregistracija, 4. 12. 2026., PRIJE pokretanja)
Povod: korisnik traži strategiju koja radi; jedino pravilo koje je dvaput prošlo je kripto dnevni trend (krug 14 i 19).
Test širenja na nova tržišta, **pravilo potpuno nepromijenjeno**: `cvd_trend(cvd=False, n=60, tf=D, exit=trail)` —
long ako je zatvaranje više nego prije 60 dana, short ako je niže; SL 2 × ATR, zatim trailing 3 × ATR; jedan trade po
tržištu istovremeno. Isti kod motora (`engine`).
- **Tržišta (14, nijedno nije korišteno za izbor pravila)**: FRED dnevna zatvaranja: EUR, GBP, JPY, CAD, CHF, AUD, NZD,
  NOK, SEK prema USD (DEX*), WTI i Brent nafta, prirodni plin (Henry Hub), Nasdaq Composite, Nikkei 225. Cijela
  dostupna povijest svake serije (od 1971. do 1999., ovisno o seriji, do 11/2026). Kamate (DGS*, DTB3) se ne koriste
  (prinosi, ne cijene); BTC i ETH se ne broje (na njima je pravilo nađeno).
- **Ograničenje podataka**: samo zatvaranja → svijeća je O = H = L = C, ATR = prosjek |ΔC|, a stop se provjerava samo
  na zatvaranju (malo optimistično za stop; zato su troškovi namjerno visoki). Simulacija na log-cijenama.
- **Troškovi po tradeu (krug, proporcionalno)**: valute 0,04 %, indeksi 0,09 %, nafta i plin 0,20 %.
- **Kriterij (ne mijenja se)**: spojeno svih 14: **n ≥ 100, Ø R > 0, jednostrani p < 0,05**, **i** spojeno od 2012-01-01
  (nakon objave rada o vremenskom momentumu) Ø R > 0. PF > 2 ili win > 70 % = sumnja na grešku. Informativno: po
  tržištu, po desetljeću, i isto na slučajnom hodu (ista volatilnost, bez trenda → očekivano ≤ 0).
- Kod: `python -m lab.trend_d` (i `--dataset rw`).

## Krug 33 — ishod: **ne prolazi (drugi uvjet: od 2012. Ø R < 0)**
| | n | Win | Ø R | p (Ø R > 0) |
|---|---|---|---|---|
| Cijela povijest, 14 tržišta | 4522 | 32 % | **+0,11** | **0,005** |
| Od 2012. | 1580 | 31 % | **−0,06** | 0,89 |
| Slučajni hod (permutirani povrati), cijela povijest | 4883 | 32 % | −0,01 | 0,61 |
Po desetljećima: 1970-e +0,58 R, 1980-e +0,40, 1990-e +0,17, 2000-e −0,01, 2010-e −0,06, 2020-e −0,10. Pravilo je
na dugoj povijesti stvarno bolje od slučaja (slučajni hod ≈ 0), ali prednost je **nestala nakon ~2000.** — poznato
slabljenje trend-followinga na valutama. Od 2012. u plusu samo Nasdaq (+0,49, n 81), Nikkei (+0,35, n 120), WTI (+0,25,
n 100) i NZD (+0,22) — pojedinačno premalo i izabrano naknadno, dakle nije dokaz. Kriteriji se ne mijenjaju. Kripto
dnevni trend ostaje jedini prolaz (njegov uzorak je 2018+, tj. „mlado“ tržište — moguće da i tamo prednost s
vremenom oslabi; forward test to mjeri).

## Krug 34 — slijepi test korisnika (predregistracija, 4. 12. 2026., PRIJE prvog tradea)
Pitanje: ima li korisnik (Marko) prednost kad tradea „na oko“, neovisno o tome možemo li je prepisati u pravila.
- **Postupak**: Backtesting → „Slijepi test“: aplikacija (server) izabere nasumično tržište s unutardnevnim podacima i
  nasumični radni dan; datum je skriven (vidi se samo sat po Zagrebu), budućnost se otkriva svijeću po svijeću. Trade
  se broji kao slijep samo ako nosi potpisanu oznaku te sesije (HMAC na serveru) i ulaz je unutar 4 dana od početka.
- **R po tradeu**: izlaz koji odredi korisnik ili SL/TP, **minus trošak** (spread + slippage tržišta iz laboratorija,
  podijeljeno s rizikom tradea; kripto 0,18 % cijene).
- **Kriterij (ne mijenja se)**: nakon **≥ 50 zatvorenih slijepih tradeova**: Ø neto R > 0 i jednostrani t-test p < 0,05
  → „prednost izmjerena“ (i dalje NEPOTVRĐENO dok se ne ponovi na idućih 50). Prije 50 piše „premalo“. Win > 70 % uz
  PF > 2 se prijavljuje kao sumnja (npr. ponavljanje istog dana).
- Tek **nakon** prolaza traže se zajednička obilježja dobitnih tradeova (oznake, sat, tržište) — za novi, zasebno
  predregistrirani krug.

## Krug 35 — pet strategija po preciznoj specifikaciji (predregistracija, 5. 12. 2026., PRIJE prvog backtesta)
Specifikaciju je napisao korisnik (A Donchian, B ORB, C intraday momentum, D Bollinger+RSI+ADX, E cross-sectional
momentum). Kod: `backend/lab/spec5/`, svi parametri u `backend/lab/spec5/config.toml`. Pravila strategija se **ne
mijenjaju** bez upisa ovdje. Profitabilnost je hipoteza; sve je NEPOTVRĐENO dok ne prođe kriterij ispod.

**Podaci (stvarno dostupni, ništa se ne izmišlja)**
- HistData M1 2022–2025, samo bid, **bez volumena i bez tick-volumena**: EURUSD, GBPUSD, XAUUSD, US500, US100.
- Binance M5 BTCUSDT, ETHUSDT 2019-09 → 2026-11, **pravi volumen**.
- **Nije testirano**: E (cross-sectional) — nema point-in-time univerzuma od ≥ 30 instrumenata s delistanim
  instrumentima; dnevni kripto u `data/raw/crypto_d*` je *današnji* sastav (pristranost preživjelih), što
  specifikacija izričito zabranjuje. Modul E je napisan i testiran na sintetičkim podacima, bez backtesta.
  Dionice, nafta, FX prije 2022. i volumenski filtar na HistData tržištima također nisu testirani.

**Tumačenja nejasnih mjesta (odluka prije podataka)**
1. Ulaz: otvaranje sljedeće svijeće (nema tick podataka). SL i TP računaju se od stvarne cijene ulaza.
2. Troškovi: spread + 2 × slippage (provizija uključena u spread) iz `engine/costs.py`; kripto 0,18 % cijene po
   krugu. Neto R = (bruto pomak − trošak) / početni rizik. Test „udvostručeni troškovi“ = ×2.
3. Ako ista svijeća dotakne i SL i TP → računa se SL (konzervativno). Gap preko SL-a → izlaz na otvaranju.
4. EMA: α = 2/(n+1), početna vrijednost = prvo zatvaranje, prvih n−1 vrijednosti se ne koristi. ATR, RSI, ADX: Wilder (14).
   Bollinger σ = populacijska (ddof 0). SMA volumena uključuje trenutnu svijeću.
5. A: „Highest(High[t−20 … t−1])“ = 20 svijeća bez trenutne. Trailing se računa na zatvaranju svake svijeće (od
   svijeće ulaza), vrijedi od sljedeće; nema TP-a. Jedna pozicija po instrumentu i strategiji.
6. Sesije (vremenska zona burze, DST automatski): US500/US100 09:30–16:00 New York. FX i zlato nemaju službenu
   sesiju → **pretpostavka**: EURUSD/GBPUSD 08:00–17:00 London, XAUUSD 08:20–13:30 New York (COMEX dnevna sesija).
   Kripto nema sesiju → **pretpostavka**: 00:00–24:00 UTC.
7. B/C: volumenski filtar samo gdje postoji pravi volumen (kripto); na HistData tržištima isključen jer volumena
   nema. Na kriptu se dodatno prijavljuje i varijanta bez filtra. Signal mora biti na svijeći koja se zatvara
   prije kraja sesije (C: najkasnije 30 min prije), a ulazna svijeća mora biti u sesiji. „Jedna transakcija
   dnevno“ broji ispunjene ulaze. B: ako je |ulaz − SL| > 2 × ATR(14) u trenutku ulaza → signal se preskače.
8. D: TP = srednja traka na signalnoj svijeći; preskače se ako je TP već dosegnut ili je |TP − ulaz| ≤ trošak.
   Vremenski izlaz: nakon 32 držane M15 svijeće, na otvaranju 33. Bez sesije (cijeli dan).
9. E (samo kod): „preskočiti zadnjih 21 dan“ = svi povrati mjere se do t−21 (R3 = C[t−21]/C[t−84] − 1 itd.).
10. Režim: ADX(14) na timeframeu strategije, na signalnoj svijeći. Varijanta s filtrom: A/B/C samo trending +
    transition, D samo ranging + transition. Visoka/niska volatilnost: ATR/cijena iznad/ispod medijana dotadašnjih
    vrijednosti tog instrumenta (bez gledanja u budućnost).
11. Veličina pozicije: formula iz specifikacije s veličinom ugovora, vrijednošću ticka, minimalnim lotom i
    korakom (pretpostavljene tipične CFD specifikacije u configu). Backtest se izražava u R i krivulji kapitala uz
    1 % rizika po tradeu (idealno frakcijsko, bez zaokruživanja lota) jer veličina računa nije zadana.
12. Prioritet izvršavanja (više strategija na istom instrumentu): modul `portfolio.py` (postojeća pozicija →
    korelacija → ukupni rizik → duplikat → odbij). Rezultati se **ne kombiniraju** u ovom krugu.

**Testovi**: osnovna konfiguracija; svaki numerički parametar ×0,8 i ×1,2; dodatna mreža za A (Donchian 20/55,
EMA 20/50 i 50/200, ATR × 1,5/2/3); B s OR 15 i 30 min; po tržištu; po godini; visoka/niska volatilnost;
udvostručeni troškovi; walk-forward (svaki kvartal se bira varijanta s najboljim Ø R na prethodnih 12 mjeseci,
n ≥ 10, inače osnovna); OOS = zadnjih 30 % vremena svakog tržišta; kontrola na slučajnom hodu (osnovna konfiguracija).

**Kriterij prolaza (ne mijenja se)** — 6 primarnih konfiguracija: A-H1, A-H4, A-D1, B (OR 30), C, D, osnovni
parametri, sva tržišta spojeno. Strategija prolazi ako **sve** vrijedi:
- OOS: n ≥ 30, Ø neto R > 0, jednostrani p < **0,05 / 6 = 0,0083** (Bonferroni za 6 primarnih testova);
- OOS s udvostručenim troškovima: Ø R > 0;
- walk-forward OOS: Ø R > 0;
- ±20 %: barem 2/3 varijanti ima Ø neto R > 0 na cijelom uzorku;
- PF > 2 ili win > 70 % = sumnja na grešku, ne prolaz.
Sve ostalo (po tržištu, režimu, godini, volatilnosti, mreža za A) je informativno i ne može naknadno „spasiti“ strategiju.

## Krug 35 — ishod: **ni jedna strategija ne prolazi**; A-H4 je jedini blizak promašaj (p 0,0097 > 0,0083)
Pokrenuto `python -m lab.spec5.run` (917 backtestova) i `--dataset rw` (kontrola). Izlazi: `backend/lab/output/spec5/`.
Osnovne konfiguracije, 7 tržišta spojeno, neto nakon troškova, 1 % rizika po tradeu za krivulju kapitala:

| Strategija | n | Trejdovi/mj. | PF | Sharpe | Max DD | Ø neto R | OOS n | OOS Ø R | OOS p | Slučajni hod Ø R |
|---|---|---|---|---|---|---|---|---|---|---|
| A Donchian H1 | 5807 | 66,8 | 0,90 | −1,07 | 95,0 % | −0,04 | 1785 | −0,05 | 0,98 | −0,03 |
| A Donchian H4 | 1504 | 17,3 | 1,29 | 1,05 | 28,9 % | **+0,10** | 466 | **+0,13** | **0,0097** | −0,02 |
| A Donchian D1 | 212 | 2,4 | 1,98 | 1,15 | 7,1 % | +0,31 | 73 | +0,25 | 0,061 | −0,02 |
| B ORB (OR 30) M5 | 2338 | 26,9 | 0,63 | −3,85 | 99,9 % | −0,30 | 789 | −0,31 | 1,00 | −0,26 |
| C Intraday momentum M15 | 8803 | 101,2 | 0,66 | −6,20 | 100 % | −0,29 | 2652 | −0,33 | 1,00 | −0,17 |
| D Mean reversion M15 | 3328 | 38,3 | 0,67 | −3,79 | 100 % | −0,28 | 979 | −0,38 | 1,00 | −0,18 |
| E Cross-sectional | — | — | — | — | — | — | — | — | — | nije testirano |

Kriteriji po strategiji (✗ = nije ispunjen):
- **A-H4**: OOS n ✓, OOS Ø > 0 ✓, **p < 0,0083 ✗ (0,0097)**, troškovi ×2 OOS +0,09 ✓, walk-forward +0,12 (n 1156) ✓,
  ±20 % 10/10 pozitivno ✓, PF/win normalni ✓. Svih 7 tržišta pozitivno (+0,06 do +0,14 R), mreža 12/12 pozitivna
  (+0,01 do +0,14). **Ne prolazi** — kriterij se ne mijenja naknadno.
- **A-D1**: sve osim p (0,061); PF 1,98 tik ispod granice sumnje, n po tržištu 19–51 → premalo.
- **A-H1, B, C, D**: padaju na svim kriterijima. Unutardnevne strategije plaćaju ~21 % rizika po tradeu u troškovima
  (medijan trošak/rizik; Donchian 6 %) i na slučajnom hodu daju sličan gubitak → nema prednosti prije troškova.
- B: pravilo „SL > 2 × ATR(14) → preskoči“ odbacuje 92 % proboja na US500 (2790 od 3035 signala). OR 15 min: −0,41 R.
- B, C na kriptu bez volumenskog filtra: −0,35 i −0,31 R (s filtrom −0,30 i −0,29) — filtar ne spašava.
- Režimski filtar ne pomaže: A-H4 u „trending“ (ADX ≥ 25) +0,06 R, a u „ranging“ +0,15 R — suprotno pretpostavci.
- Visoka/niska volatilnost: ni u jednoj grupi B, C, D nisu pozitivne.
- **Nije testirano**: E (nema point-in-time univerzuma), volumenski filtar na HistData tržištima (nema volumena),
  FX/indeksi/zlato izvan 2022–2025, dionice, nafta.

**Zaključak**: A-H4 (Donchian 20, EMA 50/200, 2 × ATR, trailing) je jedini kandidat vrijedan forward testa: pozitivan
na svim tržištima, varijantama, walk-forwardu i s duplim troškovima, a slučajni hod daje ~0. Ali p 0,0097 ne prolazi
Bonferroni prag zapisan unaprijed → ostaje **NEPOTVRĐENO**. Sljedeći korak, ako ga korisnik želi: novi krug s
kriterijem zapisanim prije podataka (forward/papirnato praćenje A-H4 bez ikakve promjene parametara).

## Krug 36 — papirnato praćenje A Donchian H4 uživo (predregistracija, 5. 12. 2026., PRIJE prvog forward signala)
Korisnik je odobrio forward test jedinog kandidata iz kruga 35. **Ništa se ne trguje**: samo signali, push i dnevnik.
- **Pravilo zaključano**: `backend/lab/spec5/donchian.py` + `[donchian]` i `[common]` iz `config.toml` točno kakvi su u
  commitu ovog kruga (Donchian 20, EMA 50/200, ATR 14, 2 × ATR početni i trailing stop, bez TP-a, bez režimskog
  filtra). Isti kod kao backtest; promjena bilo čega = novi krug, a ovaj se zatvara.
- **Tržišta**: BTCUSDT, ETHUSDT (Binance javni H1), EURUSD, GBPUSD, XAUUSD, US500, US100 (OANDA H1 bid; samo ako
  postoji `OANDA_API_KEY` — inače se ta tržišta ne prate i to piše u aplikaciji). H4 se slaže iz H1 jednako kao u
  backtestu (poravnanje na 17:00 New York). Zagrijavanje od 2025-12-05 (fiksno, da je izračun determinističan).
- **Broji se**: samo signali čija se svijeća zatvorila **od 2026-12-05 00:00 UTC**; R neto nakon istih troškova kao u
  backtestu. Svaki sat se cijeli forward period ponovno izračuna iz podataka (nema ručnih izmjena).
- **Kriterij (ne mijenja se)**: nakon **≥ 100 zatvorenih tradeova** (≈ 6 mjeseci uz ~17/mj.): Ø neto R > 0 **i**
  jednostrani p < 0,05 → „forward prošao“ (i dalje bez automatskog izvršavanja). Ako je nakon 100 tradeova Ø R ≤ 0 →
  strategija se gasi. Prije 100: prikazuje se samo stanje, bez zaključka. Usporedba: backtest Ø +0,10 R, OOS +0,13 R.

## Krug 37 — alati sa slika (predregistracija, 6. 12. 2026., PRIJE preuzimanja modela i podataka)
Korisnik je poslao 8 slika s 16 GitHub projekata i pitao „radi li, ima li koristi“. Testira se samo ono što je
besplatno, provjerljivo i bez izvršavanja naloga. Familija testova: 37A, 37B, 37C, 37D → **alfa = 0,05 / 4 = 0,0125**.

**Zajedničko za 37A–37C (prognostički modeli)**: Binance javni H1, BTCUSDT, ETHUSDT, SOLUSDT. Točke prognoze svaki dan u
00:00 UTC od 2026-01-01 do 2026-11-30 (oba modela objavljena su 2025., pa su ove svijeće izvan njihovog treninga).
Kontekst 512 H1 svijeća, horizont 24 h. Model ne vidi ništa poslije točke prognoze.
- **37A Kronos-small** (NeoQuasar/Kronos-small + Kronos-Tokenizer-base, T = 1,0, top_p = 0,9, 32 putanje po točki):
  P(gore) = udio putanja kojima je zatvaranje za 24 h > zadnje zatvaranje.
- **37B TimesFM 2.5 200M** (google/timesfm-2.5-200m-pytorch, na zatvaranjima): P(gore) linearno iz kvantila q10–q90
  na 24 h.
- Za oba: smjer = predznak P(gore) − 0,5. Trade: P(gore) ≥ 0,6 → long, ≤ 0,4 → short, drži 24 h, trošak 0,18 %.
  **Prolaz**: ≥ 100 tradeova, Ø neto povrat po tradeu > 0 s jednostranim p < 0,0125, **i** pogodak smjera na svim
  točkama > 50 % s binomnim p < 0,0125, **i** pogodak bolji od naivnog momentuma (predznak zadnjih 24 h).
  Dodatno se prijavljuje Brier P(gore) prema 0,25 (bez utjecaja na prolaz).
- **37C TimesFM volatilnost** (tvrdnja sa slike: „TimesFM vol → veličina pozicije“): σ̂ = (q90 − q10) / (2 · 1,2816 ·
  cijena). Mjera: Spearman sa stvarnom 24 h realiziranom volatilnošću (korijen zbroja kvadrata H1 log povrata).
  Usporedba: EWMA (λ = 0,94 na H1 povratima, × √24). **Prolaz**: Spearman(TimesFM) − Spearman(EWMA) > 0, bootstrap
  (2000) jednostrani p < 0,0125.

**37D biblioteka smart-money-concepts** (pip `smartmoneyconcepts`, neovisna implementacija ICT/SMC): H1 EURUSD,
GBPUSD (HistData 2022–2025), BTCUSDT, ETHUSDT (Binance 2022–2025). `swing_highs_lows(swing_length=10)`,
`bos_choch(close_break=True)`. Signal = CHoCH u smjeru proboja, na zatvaranju svijeće proboja, ali **ne prije** nego
što su svi korišteni swingovi potvrđeni (swing + 10 svijeća; biblioteka gleda unaprijed pa se to mora odgoditi).
Ulaz na otvaranju sljedeće svijeće, SL na zadnjem suprotnom swingu, TP 2R, najviše 48 svijeća, jedna pozicija po
tržištu, troškovi kao u krugu 35 (spec5). Podjela 70/30 kronološki po tržištu. **Prolaz**: OOS skupno n ≥ 30,
Ø neto R > 0, jednostrani p < 0,0125.

**37E market making (hummingbot / „Jane Street bot“)**: analitički, bez podataka. Kotiranje ±10 $ oko zadnjeg
trgovanja na BTC ≈ 60 000 $ hvata 1,7 bp po punjenju; Binance spot maker naknada je 7,5–10 bp po punjenju. Unaprijed:
**ne prolazi** ako je naknada > uhvaćeni polu-spread (prije štete od informiranih trgovaca). Slika sama piše „no fees“.

**Ne testira se (razlog)**: RD-Agent, Gemini-TradingAgents, day-trader-skill, AI Chart Trader — trebaju plaćeni LLM
API (pravilo: ništa plaćeno); Agentski stol (krug 28) već radi bik/medvjed/risk/sudac i prati se. freqtrade, hummingbot
— izvršavaju naloge (zabranjeno); backtest motor već imamo. JaneStreetETC22 — bot za simuliranu burzu jednodnevnog
natjecanja, ne za stvarno tržište. ccxt / flowsurface — order flow (delta, CVD) je testiran u krugu 25 i ne prolazi;
povijest knjige naloga („zidovi“) nije besplatno dostupna, pa se zidovi mogu samo prikazivati uživo, bez tvrdnje.
OpenBB, textual, lightweight-charts — knjižnice za podatke i prikaz (lightweight-charts aplikacija već koristi).

**Dopuna kruga 37 (6. 12. 2026., prije ikakve evaluacije; jedina pokrenuta prognoza bila je mjerenje brzine na jednoj
točki bez gledanja ishoda)**: Kronos s 32 putanje traje ~75 s po točki na 4 CPU jezgre (~21 h za ~1000 točaka).
Smanjeno na **8 putanja** (~15 s po točki): P(gore) u koracima od 1/8, pa prag 0,6 znači ≥ 5/8, a 0,4 znači ≤ 3/8.
Sve ostalo ostaje isto. Težine se preuzimaju s Hugging Face (`HF_HUB_DISABLE_XET=1`).


## Krug 37 — ishod (6. 12. 2026.): **smjer ne prolazi ni jedan alat; TimesFM volatilnost prolazi**
- **37B TimesFM smjer 24 h** (1002 prognoze, BTC/ETH/SOL, 2026.): pogodak **48,1 %** (p 0,89), lošije od bacanja
  novčića i od naivnog momentuma (49,3 %). Brier 0,273 > 0,25 (lošije od „50 : 50“). 422 tradea, Ø neto **−0,31 %**
  po tradeu. **Ne prolazi.**
- **37C TimesFM volatilnost**: Spearman s budućom 24 h volatilnošću **0,587** naspram EWMA **0,519**, bootstrap p < 0,001.
  **Prolazi.** Isto kao HAR-RV u krugu 25: volatilnost se dade prognozirati, smjer ne. Uključeno samo kao informacija
  Risk manageru (Agentski stol) za BTC/ETH/SOL, uz opcijski Docker build `WITH_ML=1`.
- **37D smart-money-concepts (CHoCH)**: biblioteka pušta svinge iz budućnosti ako se pozove na cijeloj povijesti; bez
  toga daje malo signala. Izvan uzorka **25 tradeova** (< 30), Ø **+0,12 R**, p 0,25. **Ne prolazi.** Po tržištu OOS:
  EURUSD +0,11 R (7), GBPUSD −0,11 R (2), BTC +0,33 R (9), ETH −0,07 R (7).
- **37E market making**: ne prolazi analitički (naknada 7,5–10 bp > uhvaćenih 1,7 bp po punjenju).
- **37A Kronos-small smjer 24 h** (1002 prognoze, 8 putanja; 933 s jasnim smjerom, ostale točno 4/8): pogodak
  **48,9 %** (p 0,76), lošije od naivnog momentuma (49,3 %). Brier 0,386 (8 putanja daje grube vjerojatnosti, puno
  lošije od 0,25). 933 tradea, Ø neto **−0,24 %** po tradeu (p 0,995). Po tržištu: BTC 46,3 %, ETH 49,5 %,
  SOL 50,8 %. **Ne prolazi.** Ni jedan od dva prognostička modela ne zna smjer 24 h unaprijed.

## Krug 38 — „Lov na strategije“ po uzoru na RD-Agent + freqtrade (predregistracija, 6. 12. 2026., PRIJE prve ideje)
Korisnik želi petlju sa slike: *izmisli ideje → kodiraj → testiraj na neviđenim podacima → zadrži što zarađuje nakon
troškova → prati papirnato*. Napravljeno tako da se ne može prevariti samo sebe.
- **Ideje** su u fiksnoj gramatici (JSON): 1–3 uvjeta ulaza (proboj N, EMA trend, RSI ispod/iznad, momentum N,
  stisnuta volatilnost, povlačenje do EMA, taker delta z) + smjer + stop k × ATR(14) + cilj u R ili bez cilja +
  najviše svijeća. Predlaže ih **slučajni generator** (besplatno, zadano) ili **Claude** (samo ako je u `.env`
  `ANTHROPIC_API_KEY` i `HUNT_LLM=1`; plaćeno po pozivu). Claude vidi samo rezultate na **treningu**, nikad validaciju
  ni test. Ideja se ne izvršava kao kod — samo se tumači gramatika.
- **Podaci**: Binance javni H4 (i D) BTCUSDT, ETHUSDT, SOLUSDT, 2021-01-01 → 2026-11-30. **Trening** 2021–2023,
  **validacija** 2024, **test** 2025-01-01 → 2026-11-30 (neviđeno). Signal na zatvaranju svijeće, ulaz na otvaranju
  sljedeće, SL prvi kad su SL i TP u istoj svijeći, gap puni po otvaranju, trošak 0,18 % po krugu (kao spec5), jedna
  pozicija po tržištu.
- **Sito**: trening skupno n ≥ 30 i Ø neto R > 0 → validacija n ≥ 15 i Ø > 0 → tek tada **jedan** pogled na test.
- **Prolaz na testu**: n ≥ 30, Ø neto R > 0, jednostrani p < **0,05 / (broj svih ideja ikad ocijenjenih u ovom krugu,
  uključujući tu)** — Bonferroni na cijeli „budžet“ pokušaja, jer 150 ideja daje sretne pobjednike. Dodatno PF > 2 ili
  win rate > 70 % = sumnja na grešku (ne prolazi dok se ne provjeri).
- **Prolaznik** ide u papirnato praćenje od dana prolaza (push „NEPOTVRĐENO · Lov“), bez naloga. Izvoz u freqtrade
  strategiju je moguć, ali isključivo za **dry-run** (papir); pravo trgovanje traži posebno izričito odobrenje (faza 4).
- Ritam: jedna runda od 6 ideja dnevno (radnik) + gumb „Pokreni rundu“. Pravila se ne mijenjaju; promjena = krug 39.

## Krug 39 — Vijeće 7 agenata (Atlas, Lumen, Hydra, Sentinel, Hephaestus, Mnemosyne, Hermes)

Zapisano 2026-12-06, prije ikakvog podatka. Izvor ideje: TikTok objava "7 AI agents, Claude is the CEO" (tvrdnja
"svaki dan zelen na Topstep 50K mjesec dana" nije dokaz: 20-ak dana, nepoznat broj računa, bez troškova).

**Što radi.** Za svaki novi signal s ulazom i stopom (`TradeSignal`, nije DEMO) vijeće daje jednu odluku UZMI ili
PRESKOČI. Uloge:
- Atlas (makro): makro stup dubinske analize za, protiv ili neutralno prema smjeru signala. Nema veta.
- Lumen (vijesti): veto ako je važna vijest za valute elementa unutar ±15 min.
- Hydra (ocjena prema pravilima): bodovi RR ≥ 1,5, Agentski stol (neto Bik−Medvjed) u smjeru signala, strategija
  prošla backtest. A = 3, B = 2, C ≤ 1. C je veto.
- Sentinel (rizik): prop pravila korisnika (rizik po trgovini, dnevni i ukupni gubitak, broj trgovina, gubici
  zaredom). Uvijek uključen za vijeće. Veto je po korisniku i ne ulazi u mjerenje.
- Hephaestus (nalog): ulaz, stop, cilj, RR i veličina. Samo plan, nalog se ne šalje.
- Mnemosyne (dnevnik): sprema svaku odluku i razlog. Korisnik odobrava ili preskače u dnevniku.
- Hermes (Claude): konačna odluka kad nema veta. Bez ključa (ili bez `COUNCIL_LLM=1`) koristi fiksno pravilo:
  UZMI ako je Hydra A, ili B kad Atlas nije protiv. Hermes ne može poništiti veto.

**Mjerenje (jedno, unaprijed).** Zatvoreni signali (`result_r` poznat) s odlukom vijeća prije Sentinela.
- Prolaz: n(UZMI) ≥ 50 i n(PRESKOČI) ≥ 20.
- Prosjek R(UZMI) > 0.
- Welchov test, jednostrano, za R(UZMI) > R(PRESKOČI) daje p < 0,05.
- Dok prolaz nije postignut, vijeće je NEPOTVRĐENO.
- Promjena pravila znači novi krug; brojanje kreće od nule.
- Push i dalje šalje svaki signal kao i prije. Vijeće samo dodaje svoju preporuku.

## Krug 40 — Bot za vijesti (predregistracija, 6. 12. 2026., PRIJE ikakvog izračuna)

Na zahtjev korisnika. Krug 24 testirao je trgovanje u prvih 30–60 min nakon objave (0/4). Ovdje se testira **sporiji**
bot: ulaz na zatvaranju dnevne svijeće (00:00 UTC), dakle nakon prve reakcije, i držanje 1 ili 5 dana.
- **Tržišta:** BTCUSDT, ETHUSDT, PAXGUSDT (Binance dnevno); EURUSD, GBPUSD, XAUUSD (HistData M1 → dnevno, do 31. 12. 2025.).
- **Objave:** FRED kalendar 2025-01 – 2026-11: CPI (+ temeljni), PPI, NFP, maloprodaja, PCE, JOLTS, BDP, FOMC.
  Tjedni zahtjevi se ne koriste (sporedni). Više objava istog dana je jedan događaj.
- **Pravila (6):**
  - **A1/A5 — iznenađenje (PROXY):**
    - Vrijednost objave je m/m za CPI, PPI, maloprodaju i PCE, a promjena za NFP i JOLTS. Referentni mjesec je
      mjesec prije objave; za JOLTS dva mjeseca prije.
    - Iznenađenje = vrijednost − prosjek prethodne tri, podijeljeno s std-om prethodnih 12. Uzimaju se vrijednosti
      iz FRED-a. To je **PROXY**: besplatnog konsenzusa nema, a FRED vrijednosti su revidirane.
    - Zbroj iznenađenja dana > 0 znači jači USD (vruća inflacija, jak rad, jaka potrošnja). Tada su sva tržišta
      SHORT; ako je zbroj < 0, LONG. BDP i FOMC ovdje nemaju broj, pa ih pravilo ne koristi.
  - **B1/B5 — smjer reakcije:** na dan objave smjer = predznak (zatvaranje dana − zatvaranje dana prije), za svako
    tržište posebno. Ulaz u tom smjeru.
  - **C1/C5 — ton vijesti (GDELT):**
    - Ulaz: dnevni prosječni ton članaka za upite "bitcoin" (BTC), "ethereum" (ETH) i "gold price" (PAXG, XAUUSD).
    - z = (ton dana − prosjek 30 prethodnih dana) / std istih 30 dana.
    - z > 1,5 → LONG; z < −1,5 → SHORT.
    - Podaci 2017–2026-11, gdje tržište postoji.
  - Ulaz je na zatvaranju dana signala, izlaz na zatvaranju 1. ili 5. sljedećeg dana. Jedna pozicija po tržištu i pravilu.
- **Trošak:** kripto i PAXG 0,18 % round trip; FX i zlato po `engine.costs` (normalni, jer se ne ulazi u minuti objave).
- **Prolaz (po pravilu, spojeno preko tržišta):**
  - n ≥ 30;
  - Ø neto povrat > 0, i to u obje kronološke polovice;
  - jednostrani p < 0,05 / 6.
  - PF > 2 ili win > 70 % = sumnja na grešku.
- **Uživo:** sva pravila daju papirnate signale. Push "NEPOTVRĐENO · Vijesti" šalje se po zadanom samo za pravila
  koja prođu. Za ostala ga korisnik može uključiti sam, uz oznaku "NIJE PROŠLO TEST". Nalog se nikad ne šalje.

## Krug 41 — Lov ICT/SMC/QT na satnim svijećama, puno trejdova (predregistracija, 6. 12. 2026., PRIJE pokretanja)

Na zahtjev korisnika: bot koji neprestano testira ICT, SMC i Quarterly Theory ideje i traži strategiju s **puno
trejdova**. Prethodni testovi (krugovi 9–13, 20–23, 27, 29–32, 37D) testirali su fiksne modele mentora; nijedan nije
prošao. Ovdje bot slaže **kombinacije** pojmova u gramatici i testira ih istim sitom kao krug 38.
- **Gramatika (H1, 1–3 uvjeta, long ili zrcalno short):** svi uvjeti iz kruga 38, plus:
  - `fvg_retest` (cijena se vratila u bikovski FVG nastao u zadnjih k svijeća);
  - `sweep` (low ispod najnižeg low-a zadnjih N, zatvaranje natrag iznad);
  - `asia_sweep` (sweep azijskog raspona 00–06 UTC, ulaz 07–16 UTC);
  - `bos` (zatvaranje iznad zadnjeg potvrđenog fraktalnog swing high-a);
  - `killzone` (London 07–10 ili New York 13–16 UTC);
  - `qt_quarter` (dnevni kvartal po Quarterly Theory, 6 h od 22:00 UTC, mora biti Q1–Q4);
  - `true_open` (zatvaranje ispod "true opena": otvaranje 2. dnevnog kvartala, 04:00 UTC; za short iznad);
  - `discount` (zatvaranje u donjih p % raspona prethodnog dana);
  - `hour` i `weekday` (sezonalnost iz literature: sat ili dan u tjednu).
- **Izlaz:** stop k×ATR14 (H1), cilj u R ili bez cilja, najviše N svijeća (3–48).
- **Tržišta i podaci:**
  - BTCUSDT, ETHUSDT, SOLUSDT: Binance H1 2021–2026-11.
  - EURUSD, GBPUSD, XAUUSD: HistData M1 → H1 2022–2025.
  - Trošak: kripto 0,18 %, FX i zlato po `engine.costs`.
- **Podjela:** trening do 31. 12. 2023., validacija 2024., test 2025-01-01 – 2026-11-30 (FX do kraja 2025.).
- **Sito:**
  - trening: n ≥ 200 i Ø neto R > 0;
  - validacija: n ≥ 100 i Ø > 0;
  - test: n ≥ **200**, Ø > 0 i p < 0,05 / (broj svih ideja kruga 41, ova uključena);
  - PF > 2 ili win > 70 % = sumnja na grešku.
- **Budžet:** zaseban registar od kruga 38. Odmah se pokreće 300 ideja (50 rundi × 6), a radnik dalje 6 dnevno. Prag
  se stalno pooštrava.
- Pobjednici idu u papirnato praćenje, s pushom "NEPOTVRĐENO · Lov ICT". Nalog se nikad ne šalje.

## Krug 41 — ishod: **0 prolaza od 300** (50 rundi × 6 ideja, H1, 6 tržišta)
- **Podaci:** BTC, ETH i SOL po 51 964 satne svijeće (2021–2026-11); EURUSD, GBPUSD i XAUUSD po oko 23 000 (2022–2025).
- **Pad na treningu:** 280 od 300 ideja. Nakon troškova Ø neto R ≤ 0 ili n < 200; medijan broja trejdova na
  treningu bio je 966.
- **Pad na validaciji:** 18 ideja.
- **Do testa** su stigle samo 2 ideje i obje su tamo bile negativne:
  - LONG, EMA19 iznad EMA114 i sat 22:00 UTC: trening +0,006 R (n 1488), validacija +0,009 R (n 593),
    test −0,06 R (n 918).
  - LONG, taker delta z > 2 i povratak u bikovski FVG: trening +0,09 R, validacija +0,12 R, test −0,11 R (n 200).
- **Zaključak:** kombinacije ICT, SMC i QT pojmova te sezonalnosti na satnim svijećama s puno trejdova ne preživljavaju
  troškove. Mali pozitivni rezultati na treningu i validaciji nestanu na testu, što je tipičan znak slučajnosti.
- **Registar** (`lab/output/strategy_hunt/registry_ict.json`) je početna točka radnika. Budžet se nastavlja od 300,
  pa je prag za sljedeću ideju p < 0,05/301.

## Krug 43 — dva nova sita u Lovu na strategije (predregistracija, 7. 12. 2026., prije ikakve nove ideje)
Izvor: TikTok „AI research lab“ (jessepbuilds): *tested → unseen data → survive costs → stable when tweaked → beat
pure luck*. Prva tri sita već imamo (krug 38/41). Dodaju se zadnja dva, **između validacije i testa**, za sve nove
ideje u obje familije (base i ict). Ideje već ocijenjene se ne diraju. Bonferroni brojač ideja se nastavlja.
- **Stabilnost**: svaki brojčani parametar ideje (n, fast, slow, level, pct, pctile, k, z-prag, p, stop_atr,
  target_r > 0, max_bars; **ne** sat, dan, kvartal ni killzona jer su kategorije) pomakne se ×0,8 i ×1,2, svaki
  posebno, kroz istu gramatiku. Prolaz: **barem 2/3 susjeda** ima Ø neto R > 0 na treningu + validaciji zajedno.
- **Bolje od sreće**: signali ideje na validaciji se nasumično premiješaju po svijećama (isti broj i isti smjerovi,
  isti stop, cilj i vrijeme držanja), 200 puta, sjeme 43. Prolaz: Ø neto R ideje na validaciji veći od Ø R
  premiješanih u **≥ 95 %** slučajeva (p_sreća < 0,05).
- Tek tada jedan pogled na test, s istim pravilom kao prije (n, Ø R > 0, p < 0,05 / broj ideja; PF > 2 ili win
  > 70 % = sumnja na grešku).
- Napomena unaprijed: TikTok brojke (2101 testirano → 6 „pobjednika“) bez korekcije za višestruko testiranje
  su upravo ono što bi čista sreća dala: uz p < 0,05 na 2101 ideju očekuje se ~105 lažnih prolaza.

## Krug 45 — Donchian trend (javni repo Tttiiimmm-code/trading-bot): reprodukcija pa moji instrumenti (predregistracija, 7. 12. 2026.)
Korisnik traži: najprije reproducirati objavljene rezultate s istim pravilima, tek onda testirati na svojim tržištima.
**Referentna pravila** (pročitana iz `ict_bot/strategy/trend_strategy.py`, `backtest/engine.py`, `execution/paper.py`,
`scripts/eval_entry_rsi.py`, commit d6af0f0 od 18. 9. 2026.): H4; signal kad zatvaranje probije kanal 20 prethodnih
svijeća (bez trenutne); filtar režima SMA 100 zatvaranja (long samo iznad, short samo ispod); ATR 14 (jednostavni
prosjek TR); početni stop 2 × ATR od zatvaranja; trailing 3 × ATR (udaljenost fiksirana na signalu) prati **zatvaranje**
i pomiče se tek nakon što je svijeća provjerena na stari stop; bez TP-a; ulaz je limit na cijeni zatvaranja signala,
puni se ako je sljedeće 2 svijeće dotaknu; jedna pozicija po tržištu; troškovi maker 0,02 % (ulaz), taker 0,05 %
(stop) + 0,02 % klizanja na stopu; rizik 1 % po tradeu (R = dobit / 1 % kapitala na ulazu).
- **45A Reprodukcija (pokrenut njegov vlastiti kod na mojim Binance H4 podacima 2017-08 → 2026-11, 10 tržišta)**:
  4062 tradea, Ø **+0,148 R**, t 5,0 (do 1. 3. 2026.: 3638, +0,162 R, t 5,38). Objavljeno: 4053, +0,169 R, t 5,68.
  Long +0,191 R (t 4,5), short +0,095 R (t 2,4); objavljeno long +0,161, short +0,178. 10/10 tržišta pozitivno,
  28/38 kvartala, t po kvartalima 4,08 (objavljeno 4,56). **Ocjena: reproducirano na razini ruba (unutar ~5 % do
  ožujka 2026.)**; raspodjela long/short se razlikuje (moji podaci: BCH tek od 2019-11, kraj 2026-11).
- **45B Neovisni drugi motor**: moja reimplementacija u `lab/donchian_ref.py` mora dati ≥ 99 % istih tradeova (isti
  ulaz i izlaz) kao referentni kod. Inače se ništa dalje ne objavljuje.
- **45C Portfelj** (objavljeno: 10 tržišta, 0,5 % rizika, najviše 5 otvorenih, long+short: CAGR 34,5 %, max DD −35,1 %,
  Sharpe 1,29): reproducirano ako je CAGR unutar ±25 % relativno i DD unutar ±10 postotnih bodova.
- **45D Nakon objave** (tradeovi otvoreni od 18. 9. 2026.): samo prikaz, premalo za odluku.
- **45E Moji instrumenti**: EURUSD, GBPUSD, XAUUSD, NAS100 (HistData NSXUSD), US500 (SPXUSD; zamjena za US30 jer US30
  nema besplatnih podataka); **USDJPY i US30: nema podataka** (HistData nije preuzet). M1 2022–2025 → H1/H4/D. Troškovi:
  spread + provizija + klizanje iz `lab.spec5.common.cost_price`, plus swap 0,01 % nominalne vrijednosti po noći za FX
  i 0,02 % za zlato i indekse (obje strane, konzervativno).
  - **Bez promjene**: referentna pravila (20 / 2 / 3 / SMA100, H4, L+S) na svakom instrumentu, prikaz.
  - **Mreža** (216 po instrumentu): TF {H1, H4, D} × kanal {10, 20, 55} × stop {2, 3} × trail {2, 3, 4} × režim
    {0, 100} × strana {L+S, samo long}.
  - **Walk-forward (sidreni)**: izbor na 2022–2023 → test 2024; izbor na 2022–2024 → test 2025. Izbor nije najveći
    profit nego najveći t Ø R na treningu uz n ≥ 30 i uz to da ≥ 2/3 susjeda (jedan korak u jednom parametru) ima
    Ø R > 0 na treningu. Ocjenjuje se spojeni WF-OOS (2024 + 2025).
  - **Prolaz po instrumentu**: WF-OOS n ≥ 30, Ø R > 0, jednostrani p < 0,05 / 5 = 0,01, bez 5 najboljih tradeova
    i dalje Ø R > 0, Monte Carlo (2000 permutacija redoslijeda) 5. percentil ukupnog R > 0. PF > 2 ili win > 70 % =
    sumnja na grešku. Prikazuju se mjeseci i godine, CAGR, PF, Sharpe, Sortino, max DD, win, expectancy, n.
- Signal nastaje samo za instrument koji prođe 45E, pa ide u papirnato praćenje. Za kripto (45A) papirnato praćenje
  referentnih pravila. Pravo trgovanje ostaje isključeno.

## Krug 46 — „EMA + VWAP cross“ s TikTok videa (Roboquant reklama), predregistracija, 7. 12. 2026.
Video: „entry on 3 minute TF“, „entry when candle wicks thru VWAP“, „exit when candle breaks thru EMA“; prikazan
backtest 396 tradeova, win 56,6 %, PF 1,92, Sharpe 1,66 (tržište i razdoblje se ne vide; reklama za platformu).
**Pravila (moje čitanje slika, unaprijed)**: M3; VWAP sidren na dan (kripto 00:00 UTC); EMA 9 zatvaranja.
Short: EMA ispod VWAP-a, svijeća fitiljem dotakne VWAP odozdo (high ≥ VWAP) i zatvori ispod njega → short na
zatvaranju; stop = high te svijeće; izlaz kad svijeća zatvori iznad EMA. Long zrcalno. Najviše jedna pozicija.
**Podaci**: samo tržišta sa stvarnim volumenom: Binance BTCUSDT i ETHUSDT M3, 2023-01 → 2026-11 (FX, zlato i
indeksi iz HistData nemaju volumen, pa VWAP ne postoji → nema testa). Trošak 0,18 % po krugu (kao spec5 kripto).
Trening 2023–2024, test 2025-01 → 2026-11. Varijanta EMA 20 prijavljuje se uz osnovnu (2 testa, α = 0,025).
**Prolaz**: test n ≥ 100, Ø neto R > 0, p < 0,025; PF > 2 ili win > 70 % = sumnja na grešku.

## Krug 44 — ishod (7. 12. 2026.): **0 od 9 modela prolazi**
OOS (kripto 2025-01 → 2026-11, ostalo 2025), neto nakon troškova i pravila računa; TP biran na IS-u.

| Model | TP | IS n, Ø R | Val n, Ø R | OOS n, Ø R, p | OOS bez troškova | Ø stop |
|---|---|---|---|---|---|---|
| A CVD div. + sweep | 3 | 429, −0,85 | 164, −0,77 | 507, −0,92, 1,00 | −0,04 | 0,28 % |
| B apsorpcija + MSS | 3 | 83, −0,50 | 28, −0,15 | 162, −0,42, 1,00 | +0,07 | 0,51 % |
| C footprint + FVG | 3 | 190, −2,07 | 76, −1,88 | 294, −2,33, 1,00 | +0,05 | 0,19 % |
| D VWAP + POC + delta | 1,5 | 601, −0,56 | 224, −0,13 | 730, −0,43, 1,00 | +0,03 | 0,47 % |
| A+B | 2 | 4 | 1 | 5 (premalo) | | |
| A+C | 3 | 26, −3,49 | 10, −1,31 | 70, −43,9 (sitni stopovi) | −0,44 | 0,20 % |
| B+D | 1,5 | 9 | 1 | 15 (premalo) | | |
| A′ sweep + MSS (FX, zlato, indeksi) | 1,5 | 697, −0,01 | 336, −0,14 | 271, −0,10, 0,94 | −0,03 | 0,30 % |
| C′ FVG + BOS (FX, zlato, indeksi) | 1,5 | 458, −1,41 | 219, −1,43 | 276, −0,91, 1,00 | −0,04 | 0,05 % |

Nijedan model nema pozitivnu validaciju i pozitivan OOS. Bez troškova B, C i D su oko nule (+0,03 do +0,07 R), tj.
stvarni order flow na M15 ne daje prednost koja preživi trošak od 0,18 %. Kombinacije daju premalo tradeova.
Confidence score: nema podataka (nijedan model ne prolazi). Model E nastavlja samo papirnato uživo (dopuna 44E).

## Krug 46 — ishod (7. 12. 2026.): **ne prolazi; troškovi pojedu sve**
| Varijanta | Trening n, Ø neto R | Test n, Ø neto R, p | Test bez troškova Ø R, win | Ø stop | trošak u R (medijan) |
|---|---|---|---|---|---|
| EMA 9 (video) | 24 119, −4,19 | 22 646, −3,82, 1,00 | +0,18, 33 % | 0,09 % | 1,96 R |
| EMA 20 | 23 441, −3,83 | 22 061, −3,68, 1,00 | +0,18, 35 % | 0,09 % | 1,91 R |

Stop na fitilju M3 svijeće je u medijanu samo ~0,09 % od cijene, a trošak kruga 0,18 % je dvostruko veći → svaki
trade plati ~2 R troška. Bez troškova pravilo je blago pozitivno, ali to se na stvarnom računu ne može ostvariti.
Neto win 6–8 % (video: 56,6 %, PF 1,92 — tržište i troškovi se u reklami ne vide). FX/zlato/indeksi: nema volumena,
nema testa. Ništa se ne mijenja naknadno (širi stop, veći TF = nova runda).

## Krug 45 — ishod (7. 12. 2026.): **reproducirano na kriptu po tradeu; na mojim instrumentima ne prolazi**
- **45A/B reprodukcija**: njegov kod i moj neovisni motor (`lab/donchian_ref.py`) daju **identičnih 4062/4062
  tradeova** (100 %), Ø **+0,148 R**, t 5,0 (objavljeno 4053, +0,169 R, t 5,68; razlika je u podacima: moji
  završavaju 30. 11. 2026., BCH tek od 2019.). Long +0,19 R (2209), short +0,10 R (1853). PF 1,27, win 35 %,
  Ø RR 2,3, bez 5 najboljih +0,13 R, Monte Carlo 5. percentil ukupno +408 R, 65 % mjeseci pozitivno.
- **45C portfelj (0,5 %, max 5 otvorenih)**: CAGR **21,2 %** (objavljeno 34,5 %), max DD −31,8 % (−35,1 %), Sharpe
  0,96 (1,29). CAGR izvan ±25 % → **portfelj nije reproduciran**. Njegova skripta za portfelj nije u repou; moj je
  izračun na zatvorenim tradeovima. Godine portfelja: 2021 −8 %, 2023 +1 %, 2026 −7 %.
- **45D nakon objave repoa** (od 18. 9. 2026.): 112 tradeova, Ø +0,05 R (premalo za odluku).
- **45E moji instrumenti (2022–2025)**:

| Instrument | Bez promjene H4 (n, Ø R) | WF-OOS 2024–25 (n, Ø R, p) | Ishod |
|---|---|---|---|
| EURUSD | 148, −0,12 | 25, −0,27, 0,94 | ne prolazi |
| GBPUSD | 147, −0,12 | 18, −0,00, 0,51 | ne prolazi |
| XAUUSD | 159, +0,01 | 63, +0,50, 0,004, PF 2,84 | **PF > 2 → ne prolazi** (samo long u rekordnom rastu zlata 2024–25; nije pronađena greška) |
| NAS100 | 151, −0,03 | 119, +0,02, 0,43 | ne prolazi |
| US500 | 155, −0,13 | 287, −0,04, 0,76 | ne prolazi |
| USDJPY, US30 | nema podataka | | |

- **Zaključak**: rub je stvaran na kripto H4 (široki stopovi, troškovi ~0,02 R), ali se **ne prenosi** na FX i
  indekse; zlato je jedini zanimljiv slučaj, i to samo long u jednom režimu. Signali: papirnato praćenje
  referentnih pravila na 10 kripto tržišta (ekran /donchian, push kategorija DONCHIAN), NEPOTVRĐENO.

## Krug 44 — order flow istraživanje (predregistracija, 7. 12. 2026., prije preuzimanja podataka)
Korisnikov zahtjev („QUANTITATIVE ORDER FLOW TRADING SYSTEM“) uz dogovoreno ograničenje: pravi order flow samo gdje
postoji besplatno.
**Izvori i ograničenja (dokumentirano po instrumentu)**:
- BTCUSDT, ETHUSDT: Binance javne 1-min svijeće s **taker buy volumenom** (stvarni agresivni kupci; prodavači =
  volumen − taker buy). Delta, CVD, VWAP i volume profile su stvarni. **Footprint je procjena**: volumen svake 1-min
  svijeće pripisan je cijeni njenog zatvaranja (razlučivost 1 min, ne tick). Order book povijest: nema (samo uživo).
  Open interest: Binance futures daje samo zadnjih 30 dana → **nema podataka** za backtest.
- EURUSD, GBPUSD, XAUUSD, NAS100 (NSXUSD), US500 (SPXUSD): HistData M1 **bez volumena** → delta, CVD, footprint,
  apsorpcija, VWAP i volume profile **ne postoje**; testiraju se samo cjenovni modeli (sweep, MSS/BOS, FVG).
  USDJPY i US30: nema podataka.
**Značajke** (M15 iz 1-min, sve kauzalne): delta, CVD (od 00:00 UTC), apsorpcija (|delta| z > 2 na 96 svijeća, a
svijeća zatvori suprotno od delte), sweep (low ispod najnižeg low-a prethodnih 24 svijeće pa zatvaranje iznad),
MSS/BOS (zatvaranje iznad zadnjeg fraktalnog swing high-a potvrđenog s 3 svijeće sa svake strane), FVG (3-svijećni
jaz u zadnjih 8 svijeća, cijena se vrati u njega), footprint imbalance (cjenovni koraci 0,05 %; ≥ 2 složena koraka
s kupnjom ≥ 3 × prodaja), VWAP dnevni, prethodnodnevni POC/VAH/VAL (70 %), delta divergencija (niži low cijene,
viši CVD nego na prethodnom low-u u 24 svijeće).
**Modeli** (long; short zrcalno; ulaz na otvaranju sljedeće svijeće, najviše 32 svijeće):
- **A** CVD divergencija + sweep. SL ispod sweep low-a − 0,1 ATR.
- **B** Apsorpcija (u zadnje 4 svijeće) + MSS. SL ispod low-a apsorpcijske svijeće.
- **C** Footprint imbalance + FVG retest, delta > 0. SL ispod dna FVG-a.
- **D** VWAP + volume profile + delta: zatvaranje prijeđe iznad dnevnog VWAP-a, iznad je prethodnodnevnog POC-a,
  delta z > 1. SL 1,5 ATR.
- **E** Order book imbalance + preokret likvidnosti: povijest ne postoji → **samo papirnato uživo** od danas.
- **Kombinacije**: A+B, A+C, B+D (oba modela isti smjer unutar 4 svijeće).
- Bez volumena (FX, zlato, indeksi): **A′** sweep + MSS, **C′** FVG retest + BOS.
- Parametar koji se bira: cilj TP ∈ {1,5; 2; 3} R (jedini), na in-sampleu; validacija mora biti Ø R > 0.
**Rizik u simulaciji**: 0,5 % po tradeu, najviše 2 tradea dnevno po tržištu, dnevni limit −2 R (dan staje), zaštita
DD (nakon −10 % od vrha pauza do kraja mjeseca), korelacijski filtar (BTC i ETH isti smjer unutar 1 h → samo prvi),
filtar sesija za FX/zlato/indekse (London + New York, 07–20 UTC), filtar vijesti (±30 min oko jakih US objava iz
`lab.fundamental` kalendara, kad postoji).
**Troškovi**: kripto 0,18 % po krugu (spec5); ostalo `cost_price` + swap kao krug 45.
**Podjela**: kripto IS 2023-01 → 2024-06, validacija 2024-07 → 2024-12, OOS 2025-01 → 2026-11; ostalo IS 2022–2023,
validacija 2024, OOS 2025. Uz to rolajući walk-forward po kvartalima (prikaz).
**Prolaz** (svaki model × grupa tržišta; Bonferroni K = 7 kripto + 2 × 5 bez volumena = 17 → α = 0,0029): OOS n ≥ 100
(kripto skupno) ili ≥ 50, Ø neto R > 0, p < α, bez 5 najboljih > 0, Monte Carlo 5. percentil ukupnog R > 0, ≥ 55 %
mjeseci pozitivno, PF ≤ 2 i win ≤ 70 % (inače sumnja na grešku). Režimi (volatilnost tercili, ADX trend/raspon) i
sesije se prikazuju. Confidence score samo za model koji prođe, kalibriran na IS + validaciji; inače „nema podataka“.
Signali tek nakon prolaza i papirnatog testa. Pravo trgovanje isključeno.
**Dopuna 44E (7. 12. 2026., prije prvog papirnatog tradea)** — točna pravila modela E: zadnja zatvorena 1-min
svijeća BTCUSDT/ETHUSDT spusti se ispod najnižeg low-a prethodnih 60 svijeća i zatvori iznad njega (short zrcalno),
a neravnoteža order booka unutar ±0,25 % od sredine, (bid − ask) / (bid + ask), je ≥ +0,2 (short ≤ −0,2). Ulaz na
zatvaranju te svijeće, SL na sweepu − 0,1 ATR(14, 1 min), TP 2 R, najviše 60 min, trošak 0,18 %, jedan otvoreni
trade po tržištu. Provjera svake minute. Prolaz: isti kriteriji kao ostali modeli (n ≥ 100, p < 0,0029, …) na
papirnatim tradeovima od pokretanja; do tada bez pusha i bez naloga.

## Krug 47 — objavljene anomalije na podacima nakon objave (predregistracija, 7. 12. 2026., prije izračuna)
Korisnik: „pronađi profitabilnu“. Umjesto novih pravila (višestruko testiranje) uzimam pravila iz recenziranih radova
**bez ikakvog podešavanja** i testiram ih samo na razdoblju nakon objave (pravi OOS; McLean i Pontiff 2016: prosječna
anomalija nakon objave izgubi ~polovicu). Sva vremena po NY satu (DST), dnevne svijeće iz M1.
- **H1 intraday momentum** (Gao, Han, Li, Zhou, JFE 2018): predznak povrata od zatvaranja prethodnog dana (16:00) do
  10:00 → pozicija 15:30–16:00 u tom smjeru. US500, NAS100 (HistData M1 2022–2025). 2 testa.
- **H2 Bitcoin intraday momentum** (Shen, Urquhart, Wang, Financial Review 2022; satna verzija): predznak povrata
  00:00–00:30 UTC → pozicija 23:30–24:00 UTC. BTCUSDT, ETHUSDT (Binance M1 2023-01 → 2026-11). 2 testa.
- **H3 overnight drift** (Kelly i Clark 2011; Lou, Polk, Skouras JFE 2019): long 16:00 → 09:30 sljedećeg radnog dana.
  US500, NAS100. Uključen swap po noći (kao krug 45). 2 testa.
- **H4 turn of month** (Lakonishok i Smidt 1988; McConnell i Xu 2008): long od zatvaranja (16:00) predzadnjeg radnog
  dana u mjesecu do zatvaranja 3. radnog dana idućeg mjeseca. US500 i NAS100 skupno. 1 test.
- **H5 month-end FX fix** (Melvin i Prins, JIMF 2015): zadnji radni dan u mjesecu, 10:00 → 16:00 London (fix);
  ako je US500 u tom mjesecu (do 10:00 tog dana) porastao → short USD (long EURUSD/GBPUSD), inače long USD.
  EURUSD i GBPUSD skupno. 1 test.
- Pre-FOMC drift: nema pouzdanih datuma FOMC-a za 2022–2024 u repou → **nema podataka** (ne testira se).
**Troškovi**: `cost_price` (spread + 2× slippage) po krugu, kripto 0,18 %; swap kao krug 45.
**Mjera**: neto povrat po tradeu u % cijene. K = 8 → **α = 0,05/8 = 0,00625** (jednostrani t-test, Ø > 0).
**Prolaz**: n ≥ 50, Ø neto > 0, p < α, obje polovice razdoblja Ø neto > 0, bez 5 najboljih > 0, PF ≤ 2 i win ≤ 70 %
(inače sumnja na grešku). Prolaznik ide samo na papirnato praćenje (signal + push), nikad nalog.

## Krug 47 — ishod (7. 12. 2026.): **0 od 8 prolazi; nakon objave efekti su nestali**
| Test | n | Ø neto % | Ø bez troškova % | p | 1./2. polovica neto % |
|---|---|---|---|---|---|
| H1 intraday momentum US500 | 907 | −0,023 | +0,000 | 1,00 | −0,016 / −0,029 |
| H1 intraday momentum NAS100 | 897 | −0,011 | +0,008 | 0,85 | +0,001 / −0,022 |
| H2 BTC intraday momentum | 1429 | −0,179 | +0,001 | 1,00 | −0,167 / −0,190 |
| H2 ETH intraday momentum | 1428 | −0,178 | +0,002 | 1,00 | −0,180 / −0,177 |
| H3 overnight US500 | 934 | −0,022 | +0,029 | 0,84 | −0,061 / +0,017 |
| H3 overnight NAS100 | 927 | −0,016 | +0,030 | 0,71 | −0,078 / +0,045 |
| H4 turn of month (indeksi) | 82 | +0,008 | +0,143 | 0,49 | +0,546 / −0,531 |
| H5 month-end FX fix | 92 | −0,016 | +0,001 | 0,68 | −0,025 / −0,007 |

Bez troškova je sve blizu nule: objavljene intraday i kalendarske anomalije 2022–2026 ne postoje u iskoristivoj mjeri
(u skladu s McLean i Pontiff 2016). Noćni povrat i prijelaz mjeseca su bruto pozitivni, ali ih swap i spread pojedu.

## Krug 48 — time-series momentum i FX carry, mjesečno, nakon objave (predregistracija, 7. 12. 2026., prije izračuna)
Najbolje dokumentirane anomalije (Hurst, Ooi, Pedersen 2017: trend kroz stoljeće; Koijen i dr. JFE 2018: carry).
Podaci: FRED dnevno (besplatno): EURUSD, GBPUSD, AUDUSD, USDJPY, USDCAD, USDCHF (H.10), NASDAQ Composite, DJIA (od
2016-12), WTI nafta; kamate: US 3M T-bill (DTB3) i OECD 3M međubankovne (EZ i UK završavaju 2026-01 → zadnja
vrijednost se prenosi). Zlato: nema podataka (FRED ga više ne objavljuje). Rebalans na zadnjem danu u mjesecu.
**Višak povrata po instrumentu (mjesec)**: FX = promjena cijene strane valute u USD + (kamata strana − US)/12;
indeksi i nafta = promjena cijene − US kamata/12 (bez dividendi; nafta je spot, ne futures).
- **T1 TSMOM** (Moskowitz, Ooi, Pedersen JFE 2012, točno pravilo): pozicija = predznak viška povrata zadnjih 12
  mjeseci × 40 % / σ, σ = godišnja EWMA volatilnost dnevnih povrata (centar mase 60 dana) na dan rebalansa.
  Portfelj = prosjek svih 9 instrumenata koji imaju podatke. 1 test.
- **T2 FX carry**: 6 valuta prema USD; long 2 s najvećom razlikom kamata, short 2 s najmanjom, jednake težine.
  1 test.
**Troškovi**: promjena pozicije × trošak kruga (FX 0,02 %, indeksi 0,03 %, nafta 0,10 %) + 1 % godišnje marže
financiranja na |poziciju|. **Razdoblje testa**: 2013-01 → 2026-11 (sve nakon objave). K = 2 → **α = 0,025**.
**Prolaz**: ≥ 100 mjeseci, Ø neto mjesečni povrat > 0, p < α (jednostrani t), obje polovice > 0, bez 5 najboljih
mjeseci > 0; PF > 2 ili ≥ 70 % pozitivnih mjeseci = sumnja na grešku. Prikazuju se Sharpe, max DD i godine.
Prolaznik: samo mjesečni papirnati signal + push, nikad nalog.

## Krug 48 — ishod (7. 12. 2026.): **ne prolazi ni TSMOM ni carry**
| Test | Mjeseci | Ø neto/mj. | Ø bez troškova/mj. | Godišnje neto | Sharpe | Max DD | p | 1./2. polovica |
|---|---|---|---|---|---|---|---|---|
| T1 TSMOM (9 instrumenata) | 167 | −0,17 % | +0,22 % | −4,0 % | −0,10 | −67 % | 0,65 | +0,19 % / −0,52 % |
| T2 FX carry (6 valuta) | 167 | −0,06 % | +0,00 % | −0,7 % | −0,31 | −15 % | 0,88 | −0,13 % / +0,01 % |

TSMOM je bez troškova blago pozitivan (~2,6 % godišnje), ali uz polugu 40 %/σ (FX ~5×) marža financiranja i
promjene pozicija pojedu više od toga; druga polovica (2020–2026) negativna i bruto. Po instrumentu (neto Ø/mj.):
USDJPY +1,20 %, NASDAQ +1,29 %, WTI +0,36 %, USDCAD +0,09 %, ostali negativni — pojedinačni se ne testiraju (bili bi
odabrani naknadno). Carry 2013–2026 bruto nula.

## Krug 49 — „ORB scalper“ s TikTok videa (predregistracija, 7. 12. 2026., prije izračuna)
Video (transkript): „orb range 9:30–9:45 ET“, M15, Micro Nasdaq (MNQ); „regime filters like ATR, relative volume“;
„parameter optimization“; ulaz kad svijeća zatvori izvan raspona, SL i TP fiksni; iz koda: sve zatvoreno u 12:00.
Tvrdnje: 2270 tradeova, win 79,9 %, PF 1,258, DD 17 % (jedna postavka); 2177 tradeova, win 51 %, +271 %, DD 15 %
(druga); zadnjih 365 dana 305 tradeova, win 53 %, +54 %. Parametri filtara nisu prikazani; RVOL se ne može testirati
(HistData nema volumen) → testira se ORB bez filtara + jedan ATR filtar.
**Pravila**: NAS100 (HistData NSXUSD M1 → M15, NY vrijeme). Raspon = high/low svijeće 9:30–9:45. Od 9:45 do 11:45
prva M15 svijeća koja **zatvori** iznad high-a → long na zatvaranju (ispod low-a → short); jedan trade dnevno.
Izlaz: SL, TP ili 12:00. Mreža (16): SL ∈ {suprotna strana raspona, sredina raspona} × TP ∈ {0,5; 1; 1,5; 2} R ×
ATR filtar ∈ {bez, raspon ≥ medijan raspona zadnjih 20 dana}. SL prvi kad su oba u istoj M1 svijeći.
**Troškovi**: `cost_price('US100')` (3 boda po krugu). **Podjela**: trening 2022–2023 (izbor jedne postavke po Ø R),
validacija 2024 (mora Ø R > 0), test 2025 (otvara se jednom). US500 (SPXUSD) s istom odabranom postavkom samo kao
prikaz. **Prolaz** (1 test, α = 0,05): test n ≥ 100, Ø neto R > 0, p < 0,05, bez 5 najboljih > 0; PF > 2 ili
win > 70 % = sumnja (osim za TP 0,5 R gdje se visok win očekuje, tada samo PF > 2).

## Krug 49 — ishod (7. 12. 2026.): **ne prolazi; svih 16 postavki negativno već na treningu**
Trening 2022–2023: najbolja postavka (SL suprotna strana raspona, TP 2 R, bez filtra) Ø −0,032 R (n 384; bez
troškova +0,023 R). Validacija 2024: n 248, Ø −0,045 R, p 0,75. **Test 2025: n 246, Ø −0,099 R, p 0,93**, win 41 %,
PF 0,80. US500 2025 ista postavka: n 250, Ø −0,19 R. Varijante s TP 0,5 R imaju win ~61–64 % (to je „visok win
rate“ iz videa), ali Ø R je negativan. Bez troškova sve je oko nule → ORB na Nasdaqu nema prednost; krivulja iz
videa je rezultat optimizacije parametara na istim podacima.

## Krug 50 — dva TikTok videa: „4 research papera“ i „IV walls + market maker ceiling“ (predregistracija, 7. 12. 2026.)
**Video A** (transkript): pairs trading (Gatev, Goetzmann, Rouwenhorst RFS 2006), momentum („buy last year's top
10th, sell bottom 10th“, Jegadeesh i Titman 1993), market-making bot (Avellaneda i Stoikov 2008), AI prediktor (video
sam kaže da nakon troškova gubi od momentuma). Dionice: nema besplatnih dnevnih podataka za stotine dionica u repou
→ isti radovi na **42 kripto coina** (Binance dnevno; preživjeli coinovi = optimistična pristranost).
- **A1 presječni momentum** (Liu, Tsyvinski, Wu JF 2022 za kripto: 1–4 tjedna): svaki ponedjeljak rang po povratu
  zadnja 3 tjedna; long gornja petina, short donja petina, jednake težine; trošak 0,18 % po krugu na promjene.
  Test 2019-01 → 2026-11 (nakon njihovog uzorka).
- **A2 pairs trading** (Gatev i dr., metoda udaljenosti): formacija 12 mjeseci (normirane cijene, 5 parova s
  najmanjim zbrojem kvadrata razlika), trgovanje idućih 6 mjeseci; otvori kad razlika > 2σ (σ iz formacije), zatvori
  kad se razlika prekriži ili na kraju razdoblja; trošak 0,18 % × 2 noge. Test 2019-01 → 2026-11.
- Market making: zahtijeva knjigu naloga i tickove (ispune na 1-min svijećama bile bi izmišljene) → **nema podataka**.
  AI prediktor: autor sam objavljuje da ne prolazi → ne testira se.
**Video B**: „IV walls“ = očekivani dnevni raspon iz implicirane volatilnosti, „90 % šanse da ostanemo unutra“;
preokret sa zida; „market maker ceiling/floor“ (gamma izloženost) zahtijeva podatke o opcijama → **nema podataka**,
testira se samo IV zid. Zid = zatvaranje prethodnog dana (16:00 NY) ± zatvaranje × VIX/100/√252 × 1,645 (90 %);
US500 s VIX-om, NAS100 s VXN-om (FRED, vrijednost prethodnog dana). Prvi dodir zida 9:30–16:00 → limit ulaz na zidu
u suprotnom smjeru, SL = zid ± 0,25 × (1σ raspon), TP ∈ {1 R, prethodno zatvaranje} (biran na 2022–2023),
izlaz najkasnije 16:00; trošak `cost_price`. Validacija 2024, test 2025. Uz to se mjeri koliko je dana cijena
stvarno ostala unutar zidova (tvrdnja 90 %).
**K = 4** (A1, A2, B US500, B NAS100) → **α = 0,0125**. Prolaz: n ≥ 50 tradeova (A1: ≥ 100 tjedana), Ø neto > 0,
p < α, obje polovice testa > 0, bez 5 najboljih > 0; PF > 2 ili win > 70 % = sumnja.

## Krug 50 — ishod (7. 12. 2026.): **0 od 4 prolazi**
- **A1 kripto presječni momentum** (42 coina, tjedno, 2019–2026): 412 tjedana, Ø neto **+0,86 %/tjedan**, bez
  troškova +1,03 %, p **0,033 > α 0,0125**; 1. polovica +1,71 %, **2. polovica +0,02 %** (2021 −28 %, 2024 −53 %,
  2026 −50 %, a 2019/2020/2025 +246/+234/+161 %). Ne prolazi: nije značajno nakon korekcije, druga polovica nula,
  ogromne oscilacije; uz to preživjeli coinovi i short na malim coinovima (futures, financiranje) → stvarnost lošija.
- **A2 pairs trading** (Gatev): 97 tradeova, Ø neto −1,5 %, p 0,56 (win 65 %, ali gubitci veći).
- **B IV zid US500 (VIX)**: cijena je ostala unutar zidova **91 %** dana (tvrdnja točna — zato dodira ima malo:
  ~20 godišnje). Trening Ø +0,01 R (n 40), validacija +0,01 R (n 19), **test 2025 n 20** (premalo; Ø +0,12 R, p 0,39).
- **B IV zid NAS100 (VXN)**: unutar 87 % dana; test 2025 n 30, Ø **−0,42 R**, p 0,99.
Market making, AI prediktor, GEX ceiling/floor i dionice: nema podataka (vidi predregistraciju).

## Krug 51 — napad na jedino pravilo koje je prošlo: kripto dnevni trend (predregistracija, 7. 12. 2026., prije izračuna)
Cilj: provjeriti da prednost iz krugova 14/19 nije slučajna ni posljedica preživljavanja. Pravilo se **ne mijenja**
(`cvd_trend`, n = 60, trail, D, isti motor i trošak).
- **51A bez pristranosti preživljavanja**: svi Binance USDT spot parovi uključujući **ugašene** (status BREAK, npr.
  LUNA, FTT), bez stablecoina i polužnih tokena (UP/DOWN/BULL/BEAR). Svaki dan svemir = 50 parova s najvećim
  prosječnim dnevnim prometom u USDT zadnjih 30 dana (poznato u tom trenutku) i ≥ 120 dana povijesti. Trade se
  računa samo ako je coin u svemiru na dan signala. Ugašeni coin: trade se zatvara na zadnjoj cijeni. 2018-01 → 2026-11.
- **51B plato parametara**: isto kao 51A za n ∈ {20, 40, 60, 90, 120, 180}.
- **51C suprotno pravilo** (kontrola): isti ulazi u suprotnom smjeru moraju biti negativni.
**Prolaz (sve tri)**: 51A n ≥ 500, Ø neto R > 0, p < 0,01, ≥ 6 od 9 godina Ø R > 0, bez 5 najboljih > 0;
51B ≥ 5 od 6 vrijednosti n s Ø R > 0; 51C Ø R < 0. Ako prođe: pravilo ostaje u papirnatom praćenju sa svemirom
iz 51A. Ako ne prođe: kripto trend gubi oznaku „prošao backtest“.

### Krug 51 — ishod (7. 12. 2026.): **PROLAZI (A, B i C)**
Svemir: 715 Binance USDT spot parova, 599 s podacima, **192 ugašena** u uzorku (npr. LUNA, FTT, BCHSV); 298 coinova
trgovano. Prvo pokretanje palo je na paru s ne-ASCII imenom (URL nije bio kodiran); popravljeno, pravilo i kriteriji
nepromijenjeni.

| Test | Rezultat | Prag | |
|---|---|---|---|
| 51A n | 2734 | ≥ 500 | ✔ |
| 51A Ø neto R | **+0,098 R** (win 43,6 %) | > 0 | ✔ |
| 51A p | 0,00004 | < 0,01 | ✔ |
| 51A godine > 0 | 7 od 9 (2019 −0,01 R, **2024 −0,22 R**) | ≥ 6 | ✔ |
| 51A bez 5 najboljih | +0,084 R | > 0 | ✔ |
| 51B plato n = 20/40/60/90/120/180 | +0,08 / +0,11 / +0,10 / +0,06 / +0,09 / −0,04 R | ≥ 5 od 6 > 0 | ✔ |
| 51C suprotno pravilo | −0,018 R (p 0,76) | < 0 | ✔ |

Po godinama (Ø R): 2018 +0,15, 2019 −0,01, 2020 +0,34, 2021 +0,16, 2022 +0,03, 2023 +0,09, 2024 −0,22, 2025 +0,04,
2026 +0,38. Najveći pad unutar 2024. je 94 R (uz 0,25 % rizika ≈ −23 %). Prednost je mala i neravnomjerna, ali
nije posljedica preživljavanja ni odabira parametra. Prema predregistraciji papirnato praćenje sada koristi svemir
iz 51A: `crypto_trend.refresh_universe` svaki dan rangira sve TRADING USDT parove po prosječnom prometu zadnjih
30 dana (≥ 120 dana povijesti), uzima top 50, a trade se broji samo ako je coin bio u svemiru na dan ulaza.
Status ostaje **NEPOTVRĐENO** dok forward test ne potvrdi.

## Krug 52 — svi botovi iz službenog repozitorija freqtrade-strategies (predregistracija, 7. 12. 2026., prije izračuna)
Korisnik: „imaš cijeli GitHub, pronađi“. Unaprijed zaključan popis: **sve** strategije iz
github.com/freqtrade/freqtrade-strategies (`user_data/strategies/*.py` i `berlinguyinca/*.py`, commit od 5. 12. 2026.),
bez biranja. Pokreću se njihove vlastite funkcije `populate_indicators / populate_entry_trend / populate_exit_trend`
(freqtrade 2026.11 kao biblioteka; backtester freqtradea traži api.binance.com koji ovdje nije dopušten → moja
simulacija njihovih pravila): signal na zatvaranju → ulaz na otvaranju sljedeće svijeće; izlaz na exit signal
(otvaranje sljedeće), `minimal_roi` tablicu i `stoploss` (SL prvi ako su oba u istoj svijeći); `trailing_stop` gdje je
uključen (aproksimacija na high/low svijeće); `custom_stoploss`/`custom_exit` i shortovi se ne koriste (zabilježeno po
strategiji). Samo long, jedna pozicija po paru. **Podaci**: BTC/USDT i ETH/USDT, Binance 1m → TF strategije,
2023-02-01 → 2026-11-30 (sve nakon objave). **Trošak** 0,1 % po strani + 0,02 % slippage po strani.
**Prolaz** (po strategiji, K = broj strategija koje se uspješno izvrše; α = 0,05/K): n ≥ 100, Ø neto povrat po tradeu
> 0, p < α, obje polovice > 0, bez 5 najboljih > 0; PF > 2 ili win > 70 % uz Ø > 0 = provjera greške prije prolaza.

**Dopuna metode (prije izračuna):** izvršavanje preuzetog koda strategija u ovom okruženju nije dopušteno, pa su
pravila **ručno prepisana** u `backend/lab/freqtrade52.py` (TA-Lib indikatori, qtpylib pomoćne funkcije prepisane).
Prepisano je 20 strategija s jednoznačnim pravilima; popis je zaključan u kodu prije pokretanja, pa je **K = 20,
α = 0,0025**. Nisu prepisane (razlog u `SKIPPED`): Low_BB (nejasan izlaz), Strategy003/004 (dvosmislene zagrade),
hyperopt/informativne/custom_* i demo strategije. Kriteriji prolaza nepromijenjeni. Podaci: Binance 1m iz kruga 44.

### Krug 52 — ishod (7. 12. 2026.): **0 od 20 prolazi**
| Strategija | TF | n | tradeova/mj | Ø neto/trade | win | PF | p | 1. pol. | 2. pol. |
|---|---|---|---|---|---|---|---|---|---|
| ADXMomentum | 1h | 1322 | 28,8 | −0,19 % | 75 % | 0,80 | 0,999 | −0,09 % | −0,31 % |
| AdxSmas | 1h | 877 | 19,1 | −0,19 % | 42 % | 0,84 | 0,94 | +0,03 % | −0,40 % |
| ASDTSRockwellTrading | 5m | 25048 | 545 | −0,24 % | 17 % | 0,30 | 1,0 | −0,23 % | −0,24 % |
| AverageStrategy | 4h | 405 | 8,8 | +0,04 % | 27 % | 1,02 | 0,45 | +0,82 % | −0,61 % |
| AwesomeMacd | 1h | 497 | 10,8 | −0,11 % | 27 % | 0,93 | 0,71 | +0,24 % | −0,47 % |
| BbandRsi | 1h | 270 | 5,9 | −0,02 % | 63 % | 0,99 | 0,52 | +0,26 % | −0,29 % |
| BinHV45 | 1m | 19 | 0,4 | +0,57 % | 89 % | 2,03 | 0,11 | +1,25 % | +0,07 % |
| ClucMay72018 | 5m | 72 | 1,6 | −0,19 % | 74 % | 0,79 | 0,76 | −0,25 % | −0,13 % |
| CMCWinner | 15m | 859 | 18,7 | −0,32 % | 37 % | 0,37 | 1,0 | −0,24 % | −0,39 % |
| CofiBitStrategy | 5m | 6710 | 146 | −0,24 % | 20 % | 0,15 | 1,0 | −0,23 % | −0,24 % |
| CombinedBinHAndCluc | 5m | 97 | 2,1 | +0,32 % | 81 % | 1,33 | 0,15 | +0,40 % | +0,25 % |
| MACDStrategy_crossed | 5m | 550 | 12,0 | −0,13 % | 86 % | 0,87 | 0,79 | −0,02 % | −0,22 % |
| Quickie | 5m | 570 | 12,4 | −0,14 % | 93 % | 0,88 | 0,74 | +0,30 % | −0,64 % |
| Scalp | 1m | 37608 | 818 | −0,23 % | 4 % | 0,02 | 1,0 | −0,24 % | −0,23 % |
| Simple | 5m | 14536 | 316 | −0,23 % | 38 % | 0,39 | 1,0 | −0,21 % | −0,25 % |
| SmoothScalp | 1m | 6915 | 151 | −0,22 % | 23 % | 0,20 | 1,0 | −0,22 % | −0,22 % |
| Strategy001 | 5m | 1107 | 24,1 | −0,29 % | 88 % | 0,76 | 0,996 | −0,01 % | −0,56 % |
| Strategy002 | 5m | 174 | 3,8 | −0,47 % | 91 % | 0,50 | 0,98 | −0,16 % | −0,66 % |
| hlhb | 4h | 102 | 2,2 | −0,14 % | 58 % | 0,87 | 0,64 | −0,22 % | −0,08 % |
| UniversalMACD | 5m | 76 | 1,7 | +0,77 % | 59 % | 2,84 | 0,052 | +1,14 % | +0,48 % |

Strategije s ≥ 20 tradeova mjesečno sve su negativne nakon troškova (0,24 % po round-tripu). Visok win rate
(75–93 %) uz gubitak dolazi od malog ROI cilja i dalekog stop-lossa: mnogo malih dobitaka, rijetki veliki gubici.
Jedine pozitivne (UniversalMACD, CombinedBinHAndCluc, BinHV45) imaju < 100 tradeova u 4 godine i p > α — **ne
prolaze** i ostaju NEPOTVRĐENO; UniversalMACD je hyperopt rezultat s izlazom koji nikad ne okida (min > max), pa
izlazi samo kroz ROI. Kriteriji se ne mijenjaju naknadno.

## Krug 53 — „D-faza“ sustav Nikole Kosanovića (Smart Money Balkan), zlato (predregistracija, 7. 12. 2026., prije izračuna)
Izvor: lekcija koju je korisnik poslao kao video (backtest zlata, srebra i platine, rujan 2020.; autor prikazuje 2
trejda u mjesecu i 77 % win u FX Replay sesiji od 22 trejda). Prijepis lokalno (faster-whisper), bez skidanja s
YouTubea. Mehanizacija je **naše tumačenje** njegovih riječi:
- **Vrijeme** (New York, kao Quarterly Theory): dan 18:00 → 18:00; četvrtine Q1 18–00, Q2 00–06, Q3 06–12, Q4 12–18.
- **Tjedni ciklus, bullish D-faza** u tjednu W: najniža cijena tjedna W−1 nastala je u **četvrtak ili petak**
  („specifično vrijeme za okret“) i W−1 je zatvorio iznad sredine svog raspona; cilj = high tjedna W−1. Faza vrijedi
  dok cijena ne padne ispod tog lowa ili ne dosegne cilj. Bearish zrcalno.
- **Dnevni ciklus, D-faza** na dan d (uto–pet): dan d−1 je skinuo low dana d−2 i zatvorio iznad svog otvaranja
  (okret); cilj = high dana d−1. Ponedjeljak se preskače („range“). Bearish zrcalno.
- **Kvartal**: prethodna četvrtina (Q1 za ulaz u Q2, Q2 za ulaz u Q3) napravila je low dana do tog trenutka (Judas
  swing ispod azijskog dna); ulaz samo u Q2 ili Q3.
- **Ulaz (CISD, M5)**: u toj četvrtini prvo M5 zatvaranje iznad otvaranja prve svijeće zadnjeg niza medvjeđih svijeća
  koji je napravio dno → long na otvaranju sljedeće svijeće. **SL** = low dana; **TP** = cilj dnevnog ciklusa (high
  dana d−1); trade se preskače ako je TP < 1,5 R. Izlaz najkasnije u 16:00 NY. Jedan trade dnevno.
- **Varijante (K = 3)**: V1 tjedni + dnevni + kvartal; V2 dnevni + kvartal; V3 tjedni + kvartal.
- **SMT nije uključen**: autor ga radi sa srebrom i platinom, za koje nemamo M1 podatke. Test SMT-a čeka XAGUSD/XPTUSD
  s MT5 mosta ili HistData XAGUSD (novi krug).
- **Podaci i trošak**: XAUUSD HistData M1 2022–2025, trošak iz `engine/costs.py` (spread 0,35 + slippage 0,10 po fillu).
- **Prolaz** (po varijanti, α = 0,05/3): n ≥ 100, Ø neto R > 0, p < α, obje polovice (2022–23, 2024–25) Ø R > 0, bez
  5 najboljih Ø R > 0. **Kontrola**: isti filtri s nasumičnim satom ulaza unutar istih četvrtina mora biti lošija.
  PF > 2 ili win > 70 % = provjera greške.

### Krug 53 — ishod (7. 12. 2026.): **0 od 3 prolazi**
| Varijanta | n | /mj | Ø R | win | PF | p | 2022–23 | 2024–25 | bez top 5 | kontrola (nasumičan ulaz) |
|---|---|---|---|---|---|---|---|---|---|---|
| V1 tjedni + dnevni + kvartal | 6 | 0,1 | −1,03 | 0 % | 0 | 1,0 | −1,03 | −1,03 | −1,05 | n 4, −1,02 |
| V2 dnevni + kvartal | 81 | 1,7 | **+0,05** | 30 % | 1,06 | 0,41 | +0,02 | +0,07 | −0,26 | n 43, −0,64 |
| V3 tjedni + kvartal | 96 | 2,0 | −0,10 | 22 % | 0,87 | 0,69 | +0,19 | −0,43 | −0,45 | n 60, −0,09 |
Sva tri ciklusa zajedno skoro se nikad ne poklope (6 tradeova u 4 godine). V2 je blago pozitivan i bolji od nasumičnog
ulaza (CISD ulaz pomaže), ali n < 100, p = 0,41 i bez 5 najboljih negativan — **ne prolazi**, NEPOTVRĐENO.
Učestalost je ~2 tradea mjesečno, kao u autorovu videu. SMT sa srebrom/platinom nije testiran (nema podataka).

## Krug 54 — D-faza V2 na FX-u i indeksima, sa i bez SMT-a (predregistracija, 7. 12. 2026., prije izračuna)
Korisnik: „probaj nekako“. Pravilo **V2 iz kruga 53 ostaje nepromijenjeno** (dnevni ciklus + kvartal, CISD M5, SL
low/high dana, TP high/low jučer ≥ 1,5 R, izlaz 16:00 NY). Novo je samo tržište i SMT:
- **54A replikacija**: V2 bez SMT-a na EURUSD, GBPUSD, US500, US100 (HistData M1 2022–2025, troškovi iz
  `engine/costs.py`), zbirno.
- **54B SMT**: V2 + SMT s parom (EURUSD↔GBPUSD, US500↔US100): za long je SMT kad je naš instrument napravio low dana u
  četvrtini prije ulaza, a par **nije** (njegov low dana do tada je iz ranije četvrtine); short zrcalno.
- **Prolaz** (zbirno po varijanti, K = 2, α = 0,025): n ≥ 100, Ø neto R > 0, p < α, obje polovice (2022–23, 2024–25)
  > 0, bez 5 najboljih > 0 i bolje od kontrole s nasumičnim ulazom u istoj četvrtini. Po tržištu samo izvještaj.

### Krug 54 — ishod (7. 12. 2026.): **0 od 2 prolazi**
| Varijanta | n | /mj | Ø R | win | PF | 2022–23 | 2024–25 | kontrola |
|---|---|---|---|---|---|---|---|---|
| 54A bez SMT-a (EURUSD, GBPUSD, US500, US100) | 364 | 7,6 | **−0,39** | 18 % | 0,54 | −0,30 | −0,50 | −0,31 (n 230) |
| 54B sa SMT-om | 10 | 0,2 | −0,43 | 10 % | 0,54 | −0,28 | −1,02 | +0,16 (n 5) |
Po tržištu 54A: EURUSD −0,22, GBPUSD −0,45, US500 −0,44, US100 −0,44 R (sva četiri negativna u obje polovice).
SMT po ovoj definiciji je rijedak (korelirani parovi gotovo uvijek naprave low dana u istoj četvrtini) → 10 tradeova u
4 godine. Blagi plus V2 na zlatu (krug 53) ne ponavlja se ni na jednom drugom tržištu. Kriteriji se ne mijenjaju.

## Krug 55 — mreža tumačenja D-faza sustava (predregistracija, 7. 12. 2026., prije izračuna)
Korisnik: „istestiraj pa vidi koji radi“. Pošteni oblik: unaprijed zaključana mreža tumačenja, izbor samo na
2022–2023, provjera na 2024–2025. Ulaz je uvijek CISD M5 iz kruga 53 (prethodna četvrtina napravila ekstrem dana, SL
ekstrem dana, izlaz 16:00 NY, jedan trade dnevno po smjeru).
- Tjedni filtar: {bez, okret tjedna čet/pet + zatvaranje iza sredine raspona}.
- Dnevni okret (jučer): {sweep predjučerašnjeg ekstrema + zatvaranje u smjeru, samo sweep, zatvaranje iza sredine
  jučerašnjeg raspona u smjeru}.
- Četvrtina ulaza: {Q2, Q3, Q2 ili Q3}.
- Cilj: {jučerašnji high/low (≥ 1,5 R), fiksno 2 R}.
- 2 × 3 × 3 × 2 = **36 konfiguracija**, svaka zbirno na XAUUSD, EURUSD, GBPUSD, US500, US100 (HistData M1).
**Izbor (samo 2022–2023)**: 3 konfiguracije s najvećim Ø neto R uz n ≥ 60. **Prolaz (2024–2025, α = 0,05/3)**: n ≥ 50,
Ø R > 0, p < α, bez 5 najboljih > 0 i Ø R > 0 na barem 3 od 5 tržišta. Napomena: 2024–25 su već viđene u krugovima
53/54 za V2 pa ovo nije čist test; konfiguracija koja prođe ide na provjeru na novim podacima (MT5 2026, papirnato).

## Krug 56 — kombinacija duljina kripto trenda (predregistracija, 7. 12. 2026., prije izračuna)
Korisnik: „iskombiniraj sve strategije“. Jedino pravilo s dokazima je kripto dnevni trend (krug 51: sve duljine
20–120 pozitivne). Profesionalni trend fondovi ne biraju jednu duljinu nego kombiniraju više. Test je **konstrukcija
portfelja**, ne nova prednost (podaci 2018–2026 već viđeni u krugu 51), pa se ishod koristi samo za odluku koji oblik
ide u papirnato praćenje.
- **56E (ansambl)**: isti svemir top 50 iz 51A; pravilo `cvd_trend` (trail, D) za n ∈ {20, 40, 60, 90, 120}, svaka
  pod-strategija s 1/5 rizika (0,05 % računa po tradeu umjesto 0,25 %).
- **Usporedba**: 56S = samo n = 60 (sadašnje praćenje) s 0,25 % rizika.
- Mjesečni prinos portfelja = zbroj R × rizik tradeova zatvorenih u mjesecu.
- **Prelazak na ansambl ako sve vrijedi**: Sharpe (mjesečni, godišnje) ansambla ≥ Sharpe 56S, najveći pad ansambla
  ≤ pad 56S, i ansambl ima ≥ 7 od 9 godina pozitivnih. Inače ostaje n = 60.

### Krug 56 — ishod (7. 12. 2026.): **ostaje n = 60** (ansambl ne ispunjava treći uvjet)
| | Tradeova/mj | CAGR | Sharpe | Najveći pad | Pozitivnih godina |
|---|---|---|---|---|---|
| 56S n = 60, 0,25 % rizika | 25,8 | 6,7 % | 0,50 | −28,9 % | 7/9 (2024 −21,1 %) |
| 56E ansambl 20–120, 0,05 % rizika | 146 | 7,2 % | **0,61** | **−10,8 %** | **5/9** |
Ansambl je glađi (Sharpe ✔, pad ✔, 2024 samo −1,3 %), ali ima 4 blago negativne godine (2019, 2021, 2022, 2024,
svaka između −0,3 % i −2,4 %), pa ne ispunjava predregistrirani uvjet ≥ 7/9. Pravilo se ne mijenja naknadno: papirno
praćenje ostaje n = 60. Ansambl je zabilježen kao kandidat za novi krug na novim podacima (2027+).

### Krug 55 — ishod (7. 12. 2026.): **0 od 3 prolazi**
Na treningu (2022–23) samo **4 od 36** tumačenja imaju Ø R > 0 uz n ≥ 60. Tri izabrana na provjeri (2024–25):
| Tumačenje (tjedan/dnevni okret/četvrtina/cilj) | trening n, Ø R | provjera n, Ø R | win | tržišta > 0 |
|---|---|---|---|---|
| tjedni / samo sweep / Q2 ili Q3 / jučerašnji ekstrem | 76, +0,08 | 68, **−0,67** | 7 % | 0/5 |
| bez / sweep + zatvaranje / Q3 / 2 R | 281, +0,03 | 267, −0,04 | 36 % | 1/5 |
| tjedni / samo sweep / Q2 ili Q3 / 2 R | 114, +0,01 | 104, −0,22 | 27 % | 1/5 |
Poučan detalj: najbolja tumačenja na treningu s malo tradeova izgledala su sjajno (n 8: +1,84 R; n 30: +0,77 R,
p 0,02), ali su isključena pravilom n ≥ 60 — upravo su takvi „pogoci“ slučajnost koja na novim podacima nestaje.
Zaključak za D-faza sustav (krugovi 53–55): u mehaničkom obliku nema prednosti na zlatu, FX-u ni indeksima.

## Krug 57 — bez troškova (samo informativno, ne može proći)

Na zahtjev korisnika ponovljeni su krugovi 52–54 s troškovima postavljenima na nulu
(`backend/lab/nocost57.py`). Ništa nije prethodno registrirano kao kriterij uspjeha:
rezultat bez troškova **ne može proći** jer stvarno trgovanje uvijek plaća spread,
proviziju i slippage. Svrha je vidjeti postoji li signal *prije* troškova.

**Freqtrade 20 (kripto, 2018–2025, bez 0,24 % troškova po krugu):**
- Visokofrekventni (Scalp n 37 609, SmoothScalp n 6 918, CofiBit n 6 710, Simple n 14 924,
  ASDTSRockwell n 25 551) bruto zarađuju samo 0,003–0,015 % po trejdu, tj. 15–80× manje od
  troškova (0,24 %). Scalp je bruto statistički pozitivan (p < 0,001, obje polovice +), ali
  nakon troškova gubi oko −0,23 % po trejdu.
- Rijetki: UniversalMACD +0,92 % (n 76, obje polovice +), CombinedBinHAndCluc +0,48 % (n 97),
  BinHV45 +0,92 % (n 19). Premalo trejdova (≤ 2/mjesec) i/ili win > 70 % (sumnja na pristranost).
- Ostali bruto ≈ 0 ili negativni, a polovice se ne slažu.

**D-faza (V1/V2/V3 na 5 tržišta, 2022–2025, bez troškova):**
- XAUUSD V2: n 89, +0,28R, PF 1,43, p 0,11, obje polovice + (0,33 / 0,22). S troškovima +0,05R.
- Sve ostale kombinacije V2 negativne već bez troškova (EURUSD −0,02R, GBPUSD −0,16R,
  US500 −0,23R, US100 −0,27R). V1 ima 6–9 trejdova po tržištu. V3 miješano (US500 +0,09R, p 0,36).

**Zaključak:** greška nije u troškovima backtesta. Većina strategija nema prednost ni bez
troškova. Gdje bruto prednost postoji (scalperi), premala je da pokrije troškove.
Jedini kandidat vrijedan novog, unaprijed registriranog testa je D-faza V2 na zlatu
(bruto +0,28R), ali ni bez troškova nije značajna (p 0,11), pa ostaje NEPOTVRĐENO.

## Krug 58 — "Claude trading bot" s GitHuba (Byte-Ventures/claude-trader), prethodna registracija

Korisnik je tražio "pravog Claude trading bota koji radi". Pretraga (Google/GitHub) dala je
nekoliko javnih projekata; nijedan ne objavljuje provjerljive rezultate backtesta ni live
trgovanja. Najpotpuniji i determinističan (AI pregled je po zadanim postavkama isključen) je
`Byte-Ventures/claude-trader`. Njegov kod NIJE pokrenut; pravila su ručno prenesena iz
`src/strategy/signal_scorer.py`, `src/indicators/*.py`, `src/strategy/position_sizer.py` i
`src/backtest/backtester.py` u `backend/lab/claudetrader58.py`.

**Pravila (njihove zadane vrijednosti, 1h svijeće):** zbroj RSI(14, Wilder; 35/65, mrtva zona
45–55) ×25, MACD(12/26/9, histogram skaliran ATR%-om, ONE_HOUR množitelj 0,75) ×25,
Bollinger %B(20, 2σ; mrtva zona 0,35–0,65) ×20, EMA 9/21 (križanje ±1, razmak > 0,3 %) ×15;
momentum (RSI > 60 tri svijeće) smanjuje negativne RSI/BB doprinose; volumen (> 3× SMA20
+30 %, > 1,5× +20 %, < 0,7× −10); trend filtar (EMA razmak ±1 %, kazna 20, preskače se kod
RSI < 25 ili > 75 ako cijena nije na novom 12-svijećnom dnu); ADX množitelj (< 20 ×0,5,
< 25 ×0,75, ≤ 40 ×1, inače ×1,1); prag ±60. Kao u njihovom backtesteru: samo long, ulaz na
kupnju, izlaz na prodajni signal ili SL = max(1,5 ATR, 1,5 %) / TP = 2 ATR. HTF bias i
Fear & Greed nisu u njihovom backtesteru pa ni ovdje.

**Razlike u izvedbi (naš standard):** ulaz i izlaz na signal po otvaranju sljedeće svijeće
(oni koriste zatvaranje iste svijeće); SL se provjerava prije TP-a unutar svijeće.
Troškovi 0,12 % po strani (Binance taker 0,1 % + 0,02 % slippage).

**Podaci:** BTCUSDT i ETHUSDT 1h (iz M1, 2023-02 → 2026-12), polovice po sredini razdoblja.

**Kriterij uspjeha (jedan test, α = 0,05):** n ≥ 100, srednji prinos po trejdu > 0 s
troškovima, p < 0,05, obje polovice > 0, bez 5 najboljih > 0. Kontrola: isti broj ulaza u
nasumično vrijeme (isti izlazni mehanizam), 20 ponavljanja. Bez troškova samo informativno.

**Dopuna prije pokretanja varijante B (zapisano prije izračuna B):** provjera učestalosti
pokazala je da varijanta A (njihov backtester, bez HTF-a) daje samo 3–5 kupnji po paru u
~4 godine, iako README navodi "20–50/mjesec" za prag 60. Živi bot po zadanim postavkama
dodaje dnevni trend (MTF): `MTF_ALIGNED_BOOST=20`, `MTF_COUNTER_PENALTY=30`, dnevni trend =
EMA 9/21 razmak ±1 % na dnevnim svijećama. **Varijanta B** = A + dnevni trend prethodnog
završenog UTC dana, dodan nakon trend filtra a prije ADX množitelja (kao u kodu). Isti
kriteriji, α = 0,025 za B (Bonferroni za dva testa). Primarni rezultat A ostaje kako je
registriran.

**Ishod kruga 58 (BTC+ETH 1h, 2023-02 → 2026-12, troškovi 0,12 %/strana):**

| Varijanta | n | trejdova/mj | prosjek/trejd | win | PF | p | 1. pol. | 2. pol. | nasumična kontrola | bez troškova |
|---|---|---|---|---|---|---|---|---|---|---|
| A (njihov backtester) | 7 | 0,2 | −1,00 % | 29 % | 0,19 | 0,98 | −1,74 % | −0,03 % | −0,51 % | −0,76 % |
| B (+ dnevni trend, kao živi bot) | 214 | 4,7 | −0,23 % | 51 % | 0,74 | 0,98 | −0,34 % | −0,07 % | −0,20 % | +0,005 % |

**PAD** (obje varijante). B nije bolja od nasumičnog ulaska s istim izlazima, a bez troškova
je točno na nuli (PF 1,01). (Prvi izračun B imao je grešku — varijabla volumena prebrisala je
HTF bonus; ispravljeno prije konačnog izvještaja, kriteriji nepromijenjeni.) Ni uz dnevni
trend ne postiže "20–50 trejdova mjesečno" iz README-a (4,7/mj) — ta brojka vjerojatno dolazi od živog izračuna svake minute na
nedovršenoj svijeći, što nije provjerljivo backtestom. Projekt ne objavljuje vlastite
rezultate, a README sam upozorava "YOU WILL VERY LIKELY LOSE MONEY".

## Krug 59 — kripto funding carry (cash-and-carry) na Deribitu (predregistracija, 7. 12. 2026., prije preuzimanja podataka)

Ideja nije predviđanje smjera nego naplata premije: kad su perpetual ugovori skuplji od spota,
shortovi primaju funding. Pozicija: drži BTC (ili ETH) kao kolateral i short perpetual iste
USD vrijednosti → delta-neutralno; prinos = funding + promjena baze − troškovi. Signal i push
samo; nalog nikad.

**Podaci:** Deribit javni API (`get_funding_rate_history` → `interest_1h`, satno; cijena
perpetuala iz `get_tradingview_chart_data`, 60 min, za bazu; `index_price` kao spot).
BTC-PERPETUAL i ETH-PERPETUAL od prvog dostupnog sata do 2026-11-30. ≤ 1 zahtjev/s.

**Pravila (bez podešavanja, oba unaprijed fiksirana):**
- **A (uvijek uključeno):** carry otvoren cijelo razdoblje (jedan ulaz, jedan izlaz).
- **B (filtrirano):** na početku UTC dana otvori ako je prosjek `interest_1h` zadnjih 7 dana
  × 24 × 365 > 10 % godišnje; zatvori na početku dana kad prosjek zadnja 3 dana < 0.

**Troškovi:** spot 0,1 % + perpetual 0,05 % po strani (0,30 % za otvaranje+zatvaranje).
Baza: short perp dobiva (P0 − P1)/P0, spot (index) (S1 − S0)/S0, satno. Nije modeliran
rizik burze (npr. FTX 2022) — navodi se kao glavno ograničenje.

**Mjera:** mjesečni neto prinos, BTC i ETH 50/50. 2 testa (A, B) → α = 0,025.
**Prolaz:** prosjek mjesečnog neto prinosa > 0, p < 0,025 (jednostrani t), obje polovice
razdoblja > 0, ≥ 5 od 7 kalendarskih godina > 0, **godišnje neto ≥ 4 %** (mora pobijediti
nerizičnu kamatu/stablecoin), najveći mjesečni gubitak > −5 % (inače nije "neutralno").

## Krug 60 — kripto cross-sectional momentum (Liu, Tsyvinski, Wu, Journal of Finance 2022), nakon objave (predregistracija, 7. 12. 2026., prije izračuna)

Pravilo iz rada bez podešavanja: rangiraj coinove po prinosu zadnja 3 tjedna (21 dan), drži
gornji kvintil, tjedno rebalansiranje. Test SAMO na razdoblju nakon objave (2023-01-02 →
2026-11-30); 2018–2022 samo informativno.

**Univerzum:** krug 51 (top 50 USDT parova po 30-dnevnom prosječnom volumenu poznatom tog
dana, ≥ 120 dana povijesti, bez stablecoina i poluga; uključeni i kasnije delistani coinovi).
**Ritam:** ponedjeljak 00:00 UTC; rang na zatvaranjima do nedjelje; drži do sljedećeg
ponedjeljka. Coin bez podataka u tjednu drži se do zadnjeg dostupnog zatvaranja.
**Troškovi:** 0,2 % po strani na promet (0,1 % provizija + 0,1 % slippage na altovima);
short noga dodatno plaća 0,03 %/dan funding (konzervativno).

**Testovi (α = 0,025 svaki):**
- **A long-short:** gornji kvintil − donji kvintil (jednake težine, 50/50).
- **B long-only višak:** gornji kvintil − jednako ponderirani cijeli univerzum (oboje neto),
  tj. dodaje li momentum išta preko samog držanja kripta.

**Prolaz:** tjedni neto prosjek > 0, p < 0,025 (jednostrani t), obje polovice > 0,
≥ 3 od 4 godine (2023–2026) > 0, bez 5 najboljih tjedana > 0.

**Ishod kruga 60: PAD (0 od 2).** 599 coinova (s delistanima), 204 tjedna 2023–2026.

| Test | tjedni neto Ø | p | 1./2. polovica | bruto Ø | 2018–2022 (info) |
|---|---|---|---|---|---|
| A long-short Q5 − Q1 | −0,31 % | 0,89 | −0,49 / −0,14 % | −0,01 % | +0,42 % |
| B gornji kvintil − cijeli univerzum | −0,87 % | 0,995 | −0,87 / −0,88 % | −0,72 % | +0,66 % |

Prije objave (2018–2022) momentum je bio pozitivan, nakon objave nestao je i bruto — isti
obrazac kao krug 47 (McLean i Pontiff). Jednako ponderiranih top 50 altova 2023–2026: −82 %.

**Ishod kruga 59: PROLAZ (A i B, skupno BTC+ETH).** Deribit 2019-04-30 → 2026-11-30, 92 mjeseca.

| Pravilo | godišnje neto | Ø mjesečno | p | 1./2. pol. | najgori mjesec | god. > 0 | u tržištu |
|---|---|---|---|---|---|---|---|
| A uvijek uključeno | 6,0 % | 0,50 % | 0,00007 | 0,55 / 0,45 % | −4,98 % | 5/6 | 100 % |
| B filtrirano (> 10 % ulaz, < 0 izlaz) | 6,1 % | 0,50 % | < 0,00001 | 0,71 / 0,29 % | −0,38 % | 5/6 | ~36 % |

Po godinama (B skupno): 2019 +8,0 %, 2020 +10,5 %, 2021 +15,7 %, 2022 −0,1 %, 2023 +5,6 %,
2024 +7,3 %, 2025 +0,8 %, 2026 −0,1 %. Pojedinačno: BTC prolazi oboje; ETH A ima p 0,0024 ali
godišnje 4,98 %, B 4/6 godina — ETH sam ne bi prošao.

**Ispravak greške prije zaključka:** prvi izračun dao je −36 %/god., što je za delta-neutralnu
poziciju nemoguće. Uzrok: Deribit `ticks` su vremena OTVARANJA satne svijeće, a uzeto je
zatvaranje kao da je u tom trenutku → perp i spot pomaknuti 1 sat (korelacija satnih
prinosa −0,02; nakon ispravka 0,996). Kriteriji nisu mijenjani.

**Iskreno ograničenje:** premija pada — 2025. i 2026. ispod nerizične kamate (~4 %). Rizik
burze (FTX 2022) nije modeliran. Ovo nije "zarada na smjeru", nego naplata premije uz mali
rizik; očekivanje je nekoliko % godišnje, ne više.

## Krug 61 — „prva M5 svijeća NY otvaranja vs EMA 12“ s TikTok videa (QuantLab), predregistracija, 8. 12. 2026., prije izračuna

Video (transkript + sličice): NAS100 M5; prva M5 svijeća NY otvaranja (9:30–9:35 ET) zatvori iznad EMA 12 → long,
ispod → short; „algo upravlja pozicijom i vuče stop dok traje momentum“. Tvrdnje: 2019–2026, 1448 tradeova, +982 %,
win 57 %, PF 1,29, max DD 19,7 %. Početni stop i način vučenja nisu navedeni → tri unaprijed fiksirana tumačenja.

**Pravila:** HistData NSXUSD M1 → M5 (NY vrijeme), EMA 12 na neprekidnom M5 nizu. Ulaz na otvaranju 9:35.
Početni stop = suprotni kraj prve svijeće (long: njen low). Vučenje:
- **T1:** izlaz kad M5 svijeća zatvori na krivoj strani EMA 12 (izlaz na otvaranju sljedeće).
- **T2:** chandelier 2 × ATR(14, M5) od najboljeg zatvaranja, stop se pomiče samo u korist.
- **T3:** stop na low (short: high) prethodne zatvorene M5 svijeće, samo u korist.
Sve: stop provjeren na M1; najkasniji izlaz 15:55. Jedan trade dnevno.

**Troškovi:** `COSTS['US100'].round_trip` (kao krug 49). **Podjela:** trening 2022–2023 (izbor jednog tumačenja po
Ø R), validacija 2024 (mora Ø R > 0), test 2025 (otvara se jednom). **Kontrola:** isti izlazi, nasumičan smjer.
**Prolaz** (1 test, α = 0,05): test n ≥ 100, Ø neto R > 0, p < 0,05, bez 5 najboljih > 0; PF > 2 ili win > 70 % =
sumnja na grešku. US500 s istim tumačenjem samo kao prikaz.

**Ishod kruga 61: PAD.** NAS100 2022–2025, 880 dana s tradeom (video: 1448 u 2019–2026, isti ritam ~1/dan).

| | n | Ø neto R | win | PF | p |
|---|---|---|---|---|---|
| Trening 2022–2023, najbolje T1 (izlaz na zatvaranju preko EMA) | 389 | +0,10 | 23 % | 1,09 | 0,42 |
| Trening T2 (2×ATR) / T3 (prethodna svijeća) | 389 | −0,34 / −0,35 | 26 / 32 % | 0,67 / 0,59 | — |
| Validacija 2024 (T1) | 245 | −0,05 | 27 % | 0,95 | 0,57 |
| **Test 2025 (T1)** | 246 | **−0,38** | 26 % | 0,56 | 0,998 |
| US500 2025 (prikaz) | 246 | −1,98 | 21 % | 0,24 | — |

U % cijene po tradeu sva tri tumačenja su ≈ −0,011 % neto i ≈ −0,0001 % bruto — isto kao nasumičan
smjer (−0,0001 %). Pozitivan bruto R (T1 +0,35) dolazi od dana s vrlo malim stopom (prva svijeća uska), ne od
smjera. Win 23–33 % umjesto tvrdnjenih 57 %. Signal "prva svijeća vs EMA 12" nema prednost; +982 % iz videa je
vjerojatno posljedica optimizacije/poluge, ne provjerljivo bez njihovog koda.

## Provjera backtestera neovisnim motorom: Nautilus Trader (8. 12. 2026.)
Na pitanje "možda je problem u tvom backtestiranju": isto pravilo pokrenuto u Nautilus Traderu 1.231.0
(otvoreni, event-driven motor, Rust jezgra) i u našoj simulaciji na istim NAS100 M5 svijećama 2025. →
**254/254 tradea identična** (ulaz i izlaz na 0,01, zbroj +43,17 boda). Skripte i opis: `backend/lab/nautilus62/`.
Zajedno s krugom 45 (4062/4062 trejda identična referentnom repou) ovo potvrđuje da simulacija ulaza, stopova i
izlaza radi ispravno; padovi strategija nisu posljedica greške u backtestu.

## Krug 62 — „value area trade“ s TikTok videa (S&P 500), predregistracija, 8. 12. 2026., prije izračuna

Video: cijena dotakne rub value area → limit nalog, cilj POC; stop 1,5 boda iza razine; 2019–2026, 3119 tradeova,
1 % rizika: +342 % prije troškova; sami kažu da uz ~0,5 boda troška po tradeu „edge nestaje“ i savjetuju širi stop.
**Ograničenje:** HistData SPXUSD nema volumen → profil se gradi po vremenu na cijeni (TPO / Market Profile,
1-minutne svijeće, koš 1 bod), standardna zamjena za volumni profil.

**Pravila:** US500 M1 (NY vrijeme). Profil prethodnog RTH dana (9:30–16:00): POC = koš s najviše minuta;
value area = širenje od POC-a do 70 % minuta → VAH, VAL. Sljedeći dan, ako otvaranje 9:30 leži unutar VA: buy
limit na VAL i sell limit na VAH od 9:30 do 15:30; prvi dodir puni (jedan trade dnevno), cilj POC, izlaz najkasnije
16:00. Stop (tri unaprijed fiksirana): **S1** 1,5 boda iza razine (video), **S2** 1,5 × ATR(14, M5), **S3** pola
širine VA. Stop prije cilja u istoj svijeći.
**Troškovi:** `COSTS['US500'].round_trip`. **Podjela:** trening 2022–2023 (izbor stopa po Ø R), validacija 2024
(Ø R > 0), test 2025. **Kontrola:** isti ulazi, nasumičan smjer s istim udaljenostima stopa i cilja.
**Prolaz** (α = 0,05): test n ≥ 100, Ø neto R > 0, p < 0,05, bez 5 najboljih > 0; PF > 2 ili win > 70 % = sumnja
(osim kad je cilj bliže od stopa). NAS100 s istim stopom samo kao prikaz.

**Ishod kruga 62: PAD** (US500 2022–2025, 210 dana s tradeom; uvjet „otvaranje unutar VA prethodnog dana“
ispunjen je ~25 % dana, pa je n manji od videa).

| | n | Ø neto R | Ø bruto R | win | PF | p |
|---|---|---|---|---|---|---|
| Trening S1 (1,5 boda, video) | 88 | −1,11 | −0,38 | 9 % | 0,29 | 1,00 |
| Trening S2 (1,5 × ATR) | 88 | −0,31 | −0,13 | 30 % | 0,63 | 0,97 |
| Trening S3 (pola širine VA), odabran | 88 | −0,20 | −0,11 | 44 % | 0,66 | 0,96 |
| Validacija 2024 (S3) | 65 | −0,16 | — | 48 % | 0,70 | 0,90 |
| **Test 2025 (S3)** | 57 | **−0,22** | — | 47 % | 0,61 | 0,96 |
| NAS100 2025 (prikaz) | 57 | +0,05 | — | 60 % | 1,11 | 0,36 |

Za razliku od videa (pozitivno prije troškova), ovdje je **već bruto negativno** za sva tri stopa (≈ −0,008 % cijene
po tradeu), a nasumičan smjer s istim udaljenostima je ≈ 0 bruto. Širi stop (savjet iz videa) smanjuje gubitak ali
ne daje prednost. Napomena o podacima: HistData SPXUSD/NSXUSD 2023. ima satne rupe u RTH (139/256 punih dana);
takvi dani su isključeni (≥ 300 minuta). Ograničenje: TPO umjesto volumnog profila.

## Krug 63 — EMA/VWAP cross s TikTok videa (RoboQuant, MES 3 min), predregistracija, 8. 12. 2026., prije izračuna

Video: 3-minutni graf; ulaz kad svijeća zatvori kroz VWAP (dnevno sidren od 9:30 NY), izlaz kad svijeća zatvori kroz
EMA. Optimizator s 2 520 kombinacija parametara (5 040 pokretanja) na MES-u dao je najbolje: EMA 4 / 11 / 9,
start sesije 9:30, „dodatni pokušaji nakon prvog gubitka 2“, Sharpe 1,3–1,5, ~56 % win, PF 1,8. Tvrdnja „45k mjesečno“.
**Ograničenja:** HistData SPXUSD nema volumen → VWAP se računa kao kumulativni prosjek tipične cijene M1 svijeća od
9:30 (vremenski ponderirani VWAP); parametar „maximum relative ATR 0,9“ nije opisan → izostavljen.

**Pravila:** US500 M1 → 3 min (NY vrijeme), RTH 9:30–16:00. Long kad 3-min svijeća zatvori iznad VWAP-a nakon što je
prethodna zatvorila ispod (short obrnuto); ulaz na otvaranju sljedeće svijeće. Izlaz na otvaranju svijeće nakon
one koja zatvori s druge strane EMA-e; najkasnije zatvaranje 15:57. Najviše 3 tradea dnevno: nakon dobitnog tradea
dan završava, nakon gubitka dopuštena još 2 pokušaja. Signali od 9:33 do 15:45. EMA ∈ {4, 9, 11} (tri s videa).
**Troškovi:** `COSTS['US500'].round_trip` po tradeu; rezultat u % cijene (strategija nema stop pa nema R).
**Podjela:** trening 2022–2023 (izbor EMA po Ø neto %), validacija 2024 (Ø > 0), test 2025.
**Kontrola:** isti ulazi i izlazi, nasumičan smjer.
**Prolaz** (α = 0,05): test n ≥ 100, Ø neto % > 0, p < 0,05, bez 5 najboljih > 0; PF > 2 ili win > 70 % = sumnja.
NAS100 s istim parametrima samo kao prikaz.

**Ishod kruga 63: PAD** (US500 2022–2025, trošak 1,1 bod po tradeu, ~2,2 tradea dnevno, prosječno ~4–6 svijeća
od 3 min u tradeu).

| | n | Ø neto % po tradeu | Ø bruto % | win | PF | p |
|---|---|---|---|---|---|---|
| Trening EMA 4, odabrana | 837 | −0,029 | −0,003 | 27 % | 0,61 | 1,00 |
| Trening EMA 9 | 856 | −0,031 | −0,005 | 25 % | 0,63 | 1,00 |
| Trening EMA 11 | 868 | −0,031 | −0,005 | 24 % | 0,64 | 1,00 |
| Validacija 2024 (EMA 4) | 584 | −0,019 | — | 22 % | 0,57 | 1,00 |
| **Test 2025 (EMA 4)** | 529 | **−0,011** | — | 27 % | 0,78 | 0,90 |
| Nasumičan smjer (EMA 4, sve godine) | 1 934 | −0,023 | −0,0004 | 26 % | 0,56 | 1,00 |
| NAS100 2025 (prikaz) | 522 | +0,010 | — | 32 % | 1,16 | 0,22 |

Bruto (bez troškova) prosjek je ≈ 0 za sve tri EMA-e (+0,0009 % do −0,0003 % na 2022–2025), jednako kao nasumičan
smjer; trošak od 1,1 bod (~0,02 % cijene) pojede sve. Win 22–27 % umjesto 56 % s videa. Napomena: optimizator s
videa birao je između 2 520 kombinacija na jednom kratkom razdoblju (tipično prenaučenje), a „utrostruči rizik da
prođeš prop izazov“ povećava i vjerojatnost propasti računa. NAS100 2025 je slučajno blago pozitivan (p = 0,22, bez
5 najboljih negativno). Ograničenja: vremenski VWAP umjesto volumnog; filtar „relative ATR 0,9“ izostavljen; ulaz na
otvaranju sljedeće svijeće umjesto čekanja retesta.

## Krug 64 — ICT modeli iz repozitorija newsqlguru/ict-index, predregistracija, 8. 12. 2026., prije izračuna

Izvor: github.com/newsqlguru/ict-index — 490 tekstualnih transkripata ICT-jevih videa (repo nema koda ni strategija).
Iz njih su uzeta dva modela koje ICT opisuje s jasnim pravilima, a ovdje još nisu testirani u tom obliku, te jedna
statistička tvrdnja:
„2023 ICT Mentorship – ICT Silver Bullet Time Based Trading Model“, „2017 Mentorship Month 08 – Central Bank Dealers
Range“ i „Charter Price Action Model 9“ („70 % vremena utorak stvara low tjedna“). Diskrecijski dijelovi (bias,
„draw on liquidity“ po procjeni) zamijenjeni su unaprijed fiksiranim mehaničkim pravilima ispod.
Podaci HistData M1 2022–2025 (NY vrijeme); trošak `COSTS[...].round_trip`. Trening 2022–2023, validacija 2024,
test 2025. Dva modela (A, B) → α = 0,025 po modelu.

**64A Silver Bullet.** Tržišta: US100, US500, EURUSD, GBPUSD, XAUUSD (skupno). Prozori 3–4, 10–11 i 14–15 h NY.
Prvi M1 FVG (bikovski: low[i] > high[i−2]; medvjeđi: high[i] < low[i−2]) čija treća svijeća zatvori unutar prozora
određuje smjer. Ulaz: limit na bližem rubu gapa (long: low[i]), vrijedi do kraja prozora; inače nema tradea.
Stop: ekstrem prve svijeće (long: low[i−2]). Cilj (draw on liquidity): najbliža razina u smjeru tradea između
high/low prethodnog dana i high/low od 00:00 NY do početka prozora; trade samo ako je cilj udaljen barem okvir
(10 bodova indeksi, 15 pipa FX, 3 $ zlato) od ulaza. Izlaz na cilj, stop (stop prvi u istoj svijeći) ili vrijeme
(London 9:30, AM i PM 15:55). Jedan trade po prozoru i tržištu.

**64B CBDR (EURUSD, GBPUSD).** CBDR = najviše i najniže tijelo (open/close) M5 svijeća 14:00–20:00 NY prethodnog dana;
samo ako je raspon ≤ 40 pipa. SD = raspon. Od 00:00 do 05:00 NY: buy limit na CBDR low − 2 SD, sell limit na
CBDR high + 2 SD, prvi dodir puni (jedan trade dnevno). Stop 2 SD dalje (± 4 SD), cilj sredina CBDR-a, izlaz
najkasnije 12:00 NY. **B1** oba smjera; **B2** samo u smjeru dnevnog biasa (zatvaranje prethodnog dana iznad SMA 20
dana → samo buy, ispod → samo sell). Izbor B1/B2 na treningu po Ø R.

**Prolaz (A i B zasebno):** trening Ø R > 0, validacija Ø R > 0, test n ≥ 100, Ø neto R > 0, p < 0,025,
bez 5 najboljih > 0; PF > 2 ili win > 70 % = sumnja (osim kad je cilj bliže od stopa).
**Kontrola:** isti ulazi, nasumičan smjer s istim udaljenostima stopa i cilja.

**64C tvrdnja „utorak stvara low tjedna“** (EURUSD, GBPUSD, XAUUSD, US100, US500, tjedni pon–pet NY):
u rastućim tjednima udio tjedana kad je low tjedna u ponedjeljak ili utorak, i posebno u utorak. Kontrola:
10 000 permutacija dnevnih prinosa unutar svakog instrumenta (isti dnevni pomaci, nasumičan raspored).
**Tvrdnja prolazi** ako je udio „pon ili uto“ ≥ 70 % i veći od permutacija uz p < 0,05.

**Ishod kruga 64: A PAD, B PAD (premalo tradeova), C tvrdnja NE PROLAZI.**

| | n | Ø neto R | win | PF | p |
|---|---|---|---|---|---|
| A Silver Bullet trening 2022–23 | 3 551 | −0,55 | 18 % | 0,58 | 1,00 |
| A validacija 2024 | 1 846 | −0,80 | 16 % | 0,51 | 1,00 |
| **A test 2025** | 2 134 | **−0,61** | 17 % | 0,54 | 1,00 |
| A nasumičan smjer (sve) | 7 531 | −0,67 | 17 % | 0,52 | 1,00 |
| B CBDR trening B1 (oba smjera) | 101 | −0,04 | 47 % | 0,91 | 0,67 |
| B trening B2 (s biasom), odabran | 35 | +0,06 | 51 % | 1,14 | 0,36 |
| B validacija 2024 (B2) | 25 | +0,34 | 72 % | 2,06 | 0,046 |
| **B test 2025 (B2)** | 32 | **+0,18** | 56 % | 1,49 | 0,15 |

**A:** bruto (bez troškova) Ø **+0,034 R** naspram nasumičnog smjera −0,004 R — sitna razlika; M1 FVG daje vrlo
uske stopove pa spread i slippage pojedu ~0,6 R po tradeu. Negativno na svih 5 tržišta i u sva 3 prozora.
**B:** CBDR ≤ 40 pipa i dodir ± 2 SD u Londonu događa se rijetko (~30 tradeova godišnje na 2 para), pa test ima
n = 32 < 100 i p = 0,15; bez 5 najboljih ≈ 0. Smjer je pozitivan (bruto Ø +0,26 R, nasumičan smjer +0,06 R), ali
dokaza nema. Moguć novi krug s više FX parova (trebaju HistData datoteke za AUDUSD, USDJPY, USDCAD, EURJPY…).
**C:** u 558 rastućih tjedana low je u pon/uto u **71 %** slučajeva (utorak sam 19 %) — ali isti dnevni pomaci u
nasumičnom redoslijedu daju **73 %** (p = 0,83). „70 %“ je matematička posljedica (u rastućem tjednu najniža točka
je prirodno blizu početka), ne obrazac koji bi se mogao iskoristiti.

## Krug 65 — ICT modeli iz ict-index repoa, 2. dio, predregistracija, 8. 12. 2026., prije izračuna

Korisnik: „ICT repo koristi kao strategije“. Svih 490 transkripata pretraženo po pojmovima (order block 2 299 spominjanja,
FVG 2 196, opening price 1 034, breaker 833, NWOG 338, macro 293, silver bullet 200 …). Već testirano ranije:
FVG trend, sweep + CISD, Asia sweep, PDH/PDL sweep, SMT, OTE (krug 18), Silver Bullet (krug 18 i 64), CRT, Turtle Soup,
ICT 2022 model, Judas swing, CBDR (krug 64). Novo u ovom krugu, iz „2023 Mentorship – Opening Range Gap Repricing Macro“
i „One Trading Setup For Life“: opening range gap (ORG), NY midnight opening price, new week opening gap (NWOG).
Pravila (ICT ih opisuje na ES/NQ):
- **ORG** = razlika zatvaranja prethodnog dana u 16:14 NY i otvaranja u 9:30; sredina = consequent encroachment (CE).
- „Najbolji shortovi su iznad NY midnight opening pricea“ (00:00 NY), longovi ispod; „Judas swing“ 9:30–10:00 ide
  suprotno pa algoritam „reprice-a“ natrag u ORG.

Podaci HistData M1 2022–2025, trošak `COSTS[...].round_trip`, trening 2022–23, validacija 2024, test 2025.
Tri strategije → α = 0,05/3 = 0,0167.

**65A ORG popunjavanje (US100, US500).** Ako |ORG| ≥ 0,1 % cijene: ulaz na otvaranju 9:30 prema gapu. **A1:** cilj CE,
stop jednako daleko na drugu stranu (1 : 1). **A2:** cilj puno zatvaranje gapa, stop |ORG| (1 : 1). Izlaz najkasnije
12:00. Izbor A1/A2 na treningu.
**65B ORG + Judas (US100, US500).** Gap gore (premija, |ORG| ≥ 0,1 %): 9:30–10:00 cijena mora trgovati iznad
max(otvaranje 9:30, midnight open); zatim prva M5 svijeća do 10:30 koja zatvori ispod otvaranja 9:30 → short na
otvaranju sljedeće M5; stop = najviša cijena od 9:30; cilj CE ORG-a (trade samo ako je cilj ispod ulaza); izlaz 12:00.
Gap dolje zrcalno.
**65C Midnight open (US100, US500, EURUSD, GBPUSD, XAUUSD).** Bias = zatvaranje prethodnog dana vs SMA 20 dana.
Bikovski: 00:00–11:00 NY cijena mora trgovati ispod midnight opena, zatim prva M5 svijeća koja zatvori iznad njega →
long na otvaranju sljedeće M5; stop = najniža cijena od 00:00; cilj high prethodnog dana (mora biti iznad ulaza);
izlaz 16:00. Medvjeđi zrcalno. Jedan trade dnevno.
**Prolaz (svaka):** trening Ø R > 0, validacija Ø R > 0, test n ≥ 100, Ø neto R > 0, p < 0,0167, bez 5 najboljih > 0;
PF > 2 ili win > 70 % = sumnja. Kontrola: isti ulazi, nasumičan smjer s istim udaljenostima.

**65D tvrdnje o „magnetu“ (statistika, bez troškova).** (1) ORG CE dodirnut 9:30–16:00 vs zrcalna razina (ista
udaljenost od otvaranja na suprotnoj strani). (2) NWOG (zadnja cijena petka → prva cijena tjedna; FX/zlato/indeksi)
CE dodirnut do srijede 16:00 NY vs zrcalna razina. **Tvrdnja prolazi** ako se prava razina dodiruje češće, test
predznaka na neslaganjima p < 0,05.

**Ispravak prije ishoda:** prvo pokretanje 65B dalo je n = 0 jer je provjera stopa bila obrnuta (svaki short sa stopom
iznad ulaza bio je odbačen); NWOG nije našao vikende jer je indeks u mikrosekundama. Oba popravljena prije gledanja
ijednog rezultata tih dijelova; pravila i kriteriji nepromijenjeni.

**Ishod kruga 65: A, B, C PAD; D obje tvrdnje statistički PROLAZE, ali se ne daju unovčiti.**

| | n | Ø neto R | win | PF | p |
|---|---|---|---|---|---|
| A ORG trening A1 (cilj CE) | 711 | −0,16 | 47 % | 0,71 | 1,00 |
| A ORG trening A2 (puno zatvaranje), odabran | 711 | −0,04 | 48 % | 0,90 | 0,89 |
| A validacija 2024 | 378 | −0,12 | 47 % | 0,74 | 1,00 |
| **A test 2025** | 365 | **+0,03** | 55 % | 1,10 | 0,21 |
| B ORG + Judas trening | 411 | −0,28 | 40 % | 0,62 | 1,00 |
| B validacija 2024 | 213 | −0,31 | 42 % | 0,60 | 1,00 |
| **B test 2025** | 209 | **+0,12** | 44 % | 1,17 | 0,29 (bez 5 najboljih −0,22) |
| C midnight open trening | 2 333 | −0,98 | 15 % | 0,44 | 1,00 |
| **C test 2025** | 1 190 | **−0,89** | 18 % | 0,42 | 1,00 |

C bruto Ø +0,05 R (nasumičan smjer −0,02 R), ali stop od najniže cijene od ponoći je uzak pa troškovi pojedu ~1 R.
B: bruto +0,08 R je **ispod** nasumičnog smjera s istim udaljenostima (+0,17 R).

| D „magnet“ | n | prava razina dodirnuta | zrcalna razina | samo prava / samo zrcalna | p |
|---|---|---|---|---|---|
| ORG CE (9:30–16:00, US100+US500) | 1 779 | 79 % | 75 % | 401 / 323 | 0,002 |
| NWOG CE (do srijede 16:00, 5 tržišta) | 1 039 | 97 % | 93 % | 72 / 34 | 0,0001 |

Gapovi se doista češće „popune“ do sredine nego što cijena ode jednako daleko na drugu stranu (+4 postotna boda),
ali razlika je mala, a obje razine dodirnu se većinu dana pa trgovanje prema gapu (A) nakon troškova nije pozitivno.

## Krug 66 — „zoološki vrt“ ICT modela (174 konfiguracije), predregistracija, 8. 12. 2026., prije izračuna

Korisnik: „pronađi ICT strategiju, mora biti profitabilna, ima ~100 modela, sve backtestiraj“. Profitabilnost se ne
može obećati; ovdje se svi ICT modeli s jasnim pravilima iz ict-index transkripata testiraju zajedno, uz korekciju za
višestruko testiranje. **Podaci:** HistData M5 (iz M1) US100, US500, EURUSD, GBPUSD, XAUUSD, 2022–2025, NY vrijeme,
skupno po konfiguraciji. Trošak `COSTS[...].round_trip`. Ispuna limita na M5 (ako svijeća dotakne razinu; otvaranje
ako je preko nje), stop prije cilja u istoj svijeći, izlaz najkasnije 16:00 NY, jedan trade po konfiguraciji, tržištu i danu.

**Zajednička struktura (ICT „2022 model“ / market structure):** swing = fraktal 2 + 2 (potvrđen 2 svijeće kasnije).
Bikovski događaj: svijeća probije zadnji potvrđeni swing low (sweep sell-side), zatim unutar 24 svijeće zatvaranje
iznad zadnjeg potvrđenog swing higha prije sweepa (MSS). Noga = najniža cijena od sweepa → najviša do MSS-a. Stop
uvijek ispod najniže cijene noge. Limit vrijedi 12 svijeća (1 h) od MSS-a. Medvjeđe zrcalno.

**Ulazi (7 + Silver Bullet):**
1. **FVG** — prvi bikovski FVG u nozi, limit na bližem rubu. 2. **FVG CE** — isti, limit na sredini.
3. **OTE** — limit na 70,5 % povrata noge. 4. **Order block** — zadnja medvjeđa svijeća prije MSS-a u nozi, limit na
njenom vrhu. 5. **Breaker** — zadnja bikovska svijeća prije pada koji je napravio sweep, limit na njenom vrhu (samo ako
je ispod cijene na MSS-u). 6. **Unicorn** — preklop breakera i FVG-a, limit na vrhu preklopa.
7. **iFVG** — medvjeđi FVG koji svijeća unutar 24 svijeće zatvori iznad → limit na njegovom vrhu, stop najniža
cijena od nastanka FVG-a. 8. **Turtle soup** — svijeća probije PDH/PDL ili Asia high/low (19–24 NY) i zatvori natrag
→ ulaz na otvaranju sljedeće, stop iza fitilja.
**Silver Bullet M5** — prvi M5 FVG u prozorima 3–4, 10–11, 14–15 NY, limit na rubu, stop najniža/najviša cijena
zadnjih 10 svijeća (strukturni, širi od kruga 64).

**Varijante:** sesija signala {London 2–5, NY AM 7–10, NY PM 13:30–16, cijeli dan 2–16} (osim SB) × bias {bez,
SMA 20 dnevno, premium/discount prema midnight openu (long samo ispod, short samo iznad)} × cilj {2 R, najbliža
likvidnost ≥ 1 R: PDH/PDL, Asia, high/low od ponoći, zadnja 3 swinga; ako je nema, nema tradea}.
Ukupno 8 × 4 × 3 × 2 = 192 + SB 3 × 2 = **198 konfiguracija** (u naslovu greškom 174; popis varijanti je isti).

**Odabir (bez gledanja testa):** trening 2022–2023: n ≥ 100, Ø neto R > 0, BH-FDR q < 0,10 preko svih 174.
Validacija 2024: Ø R > 0 i p < 0,05. **Test 2025** za k preživjelih: n ≥ 100, Ø neto R > 0, p < 0,05 / k, bez 5
najboljih > 0; PF > 2 ili win > 70 % = sumnja. Kontrola: isti ulazi, zrcalni smjer s istim udaljenostima.
Ako ništa ne preživi trening, prijavljuje se najboljih 10 po treningu samo kao informacija (test se ne otvara).

**Ispravak greške prije zaključka:** u prvom pokretanju cilj se smio dosegnuti već u svijeći u kojoj se limit ispunio
(njen high/low mogao je nastati prije ispune) — pristranost u korist strategije (OTE je tako imao bruto +0,18 R).
Popravljeno: na svijeći ispune provjerava se samo stop. Pravila i kriteriji nepromijenjeni; vrijedi samo drugo pokretanje.

**Ishod kruga 66: 0 od 198 konfiguracija prolazi** (nijedna nije ni pozitivna na treningu 2022–23; 194 ima n ≥ 100;
BH-FDR 0 prolaza, validacija i test se ne otvaraju).

| Ulaz (svi signali, sve sesije, 2022–2025) | n | Ø neto R | Ø bruto R | zrcalni smjer neto |
|---|---|---|---|---|
| FVG (rub) | 16 635 | −0,36 | −0,03 | −0,43 |
| FVG CE | 15 332 | −0,42 | −0,04 | −0,52 |
| OTE 70,5 % | 20 604 | −0,59 | −0,07 | −0,82 |
| Order block | 24 938 | −0,33 | −0,05 | −0,37 |
| Breaker | 26 329 | −0,26 | −0,02 | −0,29 |
| Unicorn | 6 827 | −0,35 | −0,02 | −0,43 |
| iFVG | 248 511 | −0,37 | −0,01 | −0,40 |
| Turtle soup | 180 706 | −1,12 | −0,03 | −1,13 |
| Silver Bullet M5 | 17 819 | −0,21 | 0,00 | −0,24 |

Najbolje na treningu (informativno): breaker | NY AM | SMA 20 | likvidnost, n 617, Ø −0,03 R (bruto +0,20 R).
**Zaključak:** ni prije troškova nijedan ICT ulaz nema prednost (bruto Ø od −0,07 do 0,00 R); trošak (spread +
slippage) na M5 stopovima iznosi 0,2–1 R po tradeu. Zajedno s krugovima 18–33, 41, 53–55, 64, 65 ovo je više od
2 000 testiranih ICT/SMC konfiguracija bez prolaza.

## Krug 67 — „teži“ ICT modeli mehanizirani (IPDA, Market Maker, tjedni profil, London close, Power of 3), predregistracija, 8. 12. 2026., prije izračuna

Korisnik: „pokušaj ih mehanizirati, nekako“. Modeli iz transkripata (Charter modeli 4/9 „IPDA data ranges“,
„Market Maker Buy/Sell Model“, „One Shot One Kill“ tjedni profil, Month 08 „London close“, „Power of 3“) prevedeni su
u pravila ispod. **Nisu mehanizirani jer nema podataka:** sezonske tendencije, COT, SMT s obveznicama / kamatama
(nema podataka o obveznicama), kvartalni pomaci (traže iste). Trošak: HistData `COSTS[...].round_trip`, kripto
0,18 % po krugu. Pet modela → α = 0,05/5 = 0,01.

**Dnevni modeli — kripto top 50 bez pristranosti preživljavanja (svemir i podaci kruga 51), 2018-01 → 2026-11;
trening 2018–2022, validacija 2023, test 2024–2026. HistData 5 tržišta 2022–2025 dnevno samo kao prikaz.**
- **67A IPDA discount/premium reversal.** H60/L60/EQ60 = najviša, najniža i sredina 60 dana prije dana t; L20/H20 =
  20 dana. Long: low[t] < L20, close[t] > L20 i close[t] < EQ60 (discount) → ulaz na otvaranju t+1, stop low[t];
  cilj **A1** EQ60 ili **A2** H60 (izbor na treningu); najdulje 20 dana. Short zrcalno (premium, sweep H20).
- **67B Market Maker Buy/Sell Model (dnevno).** Close < EQ60 i u zadnjih 10 dana sweep L20 (dan s); zatim dnevno
  zatvaranje iznad zadnjeg potvrđenog dnevnog swing higha (fraktal 2 + 2) nastalog prije zatvaranja → long na
  otvaranju sljedećeg dana; stop najniža cijena od dana s; cilj H60; najdulje 30 dana. Zrcalno MMSM.

**Unutardnevni modeli — HistData US100, US500, EURUSD, GBPUSD, XAUUSD 2022–2025 (trening 2022–23, validacija 2024,
test 2025).** ADR5 = prosječni dnevni raspon zadnjih 5 dana.
- **67C Tjedni profil (One Shot One Kill).** Tjedni bias = zatvaranje prošlog tjedna vs SMA 10 tjednih zatvaranja.
  Bikovski: u utorak ili srijedu (do srijede 16:00 NY) cijena trguje ispod ponedjeljkovog lowa, zatim prvo M15
  zatvaranje iznad njega → long na otvaranju sljedeće M15; stop najniža cijena od probijanja; cilj high prošlog
  tjedna (mora biti ≥ 1 R, inače nema tradea); izlaz najkasnije petak 16:00 NY. Zrcalno.
- **67D London close retracement.** Ako je od midnight opena do 10:00 NY cijena prošla ≥ 1 × ADR5 u jednom smjeru:
  u 10:00 ulaz suprotno, cilj sredina raspona (midnight open … ekstrem dana), stop ekstrem + 0,25 × ADR5, izlaz 12:00.
- **67E Power of 3 sa stopom po ADR-u.** Dnevni bias SMA 20. Bikovski: buy limit na midnight open − 0,25 × ADR5
  (00:00–11:00 NY), stop midnight open − 0,75 × ADR5, cilj high prethodnog dana (mora biti ≥ 1 R), izlaz 16:00.
  Medvjeđi zrcalno.

**Prolaz (svaki model):** trening Ø R > 0, validacija Ø R > 0, test n ≥ 100 (dnevni modeli n ≥ 50), Ø neto R > 0,
p < 0,01, bez 5 najboljih > 0; PF > 2 ili win > 70 % = sumnja. Kontrola: isti ulazi, zrcalni smjer, iste udaljenosti.
Na svijeći ulaza (limit) provjerava se samo stop.

**Ishod kruga 67: 0 od 5 prolazi.**

| Model | trening n / Ø R | validacija n / Ø R | test n / Ø R / p | bruto Ø R (sve) | zrcalni smjer Ø R |
|---|---|---|---|---|---|
| A IPDA reversal (kripto, odabran A1 cilj EQ60) | 5 081 / −0,01 | 1 486 / −0,20 | 4 235 / −0,12 / 1,00 | −0,02 | −0,03 |
| B Market Maker Buy/Sell (kripto) | 726 / +0,04 | 198 / +0,46 | 640 / **−0,08** / 0,96 | +0,06 | +0,05 |
| C tjedni profil (One Shot One Kill) | 227 / +0,08 | 150 / −0,51 | 130 / +0,05 / 0,44 | +0,09 | −0,18 |
| D London close | 205 / −0,27 | 131 / −0,03 | 123 / −0,05 / 0,77 | 0,00 | −0,14 |
| E Power of 3 (ADR stop) | 882 / −0,03 | 448 / −0,04 | 503 / −0,04 / 0,79 | +0,01 | −0,06 |

B je dobar primjer zašto postoji test: odlična validacija 2024. (+0,46 R, PF 2,3), a zatim 2024–2026 −0,08 R.
HistData dnevno (prikaz, bez troškova): IPDA A1 −0,14 R, A2 −0,09 R, MMBM −0,24 R.

## Krug 68 — pošteno "namještanje" ICT zoološkog vrta na M15 i H1 (predregistrirano 2026-12-08)

Pitanje: postoji li ijedna kombinacija ICT ulaza (iz kruga 66) koja je profitabilna kad troškovi po R padnu
(veći timeframe → veći stop) i kad se dodatno optimiziraju RR i razmak stopa — a da preživi strogi odabir.

**Podaci:** HistData M1 → M15 i H1 (NY vrijeme), US100, US500, EURUSD, GBPUSD, XAUUSD, 2022–2025. Trening
2022–23, validacija 2024, test 2025. Trošak `COSTS[...].round_trip`.

**Prostor (sve se bira samo na treningu):** timeframe {M15, H1} × ulaz {fvg, fvg_ce, ote, ob, breaker, unicorn,
ifvg, turtle} × sesija {london, ny_am, ny_pm, all} × bias {none, sma20, midnight} × cilj {1,5R, 2R, 3R, liq} ×
razmak stopa {0, 0,25 × ATR14 tog timeframea} = 1 536, plus Silver Bullet {M15, H1} × bias × cilj × razmak = 48 →
**1 584 konfiguracije**. Logika signala, isteka limita (12 svijeća), izlaza 16:00 NY i pravila "na svijeći ulaza
samo stop" ista kao u krugu 66; jedan trade po tržištu i danu (prvi ispunjeni).

**Odabir:** trening n ≥ 100, Ø neto R > 0, BH-FDR q = 0,10 preko svih 1 584 → validacija 2024 n ≥ 50, Ø R > 0,
p < 0,05 → test 2025: n ≥ 50, Ø neto R > 0, p < 0,05 / k (k = broj preživjelih validaciju), bez 5 najboljih > 0,
Ø R > Ø R kontrole (isti ulaz, nasumično zrcaljen smjer, iste udaljenosti). PF > 2 ili win > 70 % = sumnja na bug.
Ako prođe: samo papirnato praćenje (NEPOTVRĐENO), bez izvršavanja naloga.

**Ishod kruga 68: 0 od 1 584 prolazi.** 862 konfiguracije imaju n ≥ 100 na treningu; samo 3 su na treningu
iznad nule (najbolja H1 OTE ny_am 3R: +0,017 R, p 0,46, bez 5 najboljih −0,12 R), 0 prolazi BH-FDR, 0 ide na
validaciju i test. Veći timeframe nije pomogao: troškovi po R jesu manji, ali bruto rub nestaje ili postaje
negativan.

| Ulaz (svi signali, 2R, bez razmaka) | M15 n / neto / bruto Ø R | H1 n / neto / bruto Ø R |
|---|---|---|
| fvg | 2 991 / −0,18 / −0,02 | 168 / −0,16 / −0,09 |
| fvg_ce | 2 745 / −0,23 / −0,04 | 142 / −0,20 / −0,12 |
| ote | 4 253 / −0,39 / −0,10 | 538 / −0,27 / −0,14 |
| ob | 4 963 / −0,20 / −0,04 | 515 / −0,22 / −0,15 |
| breaker | 5 442 / −0,18 / −0,05 | 653 / −0,19 / −0,13 |
| unicorn | 1 195 / −0,14 / +0,03 | 78 / −0,17 / −0,10 |
| ifvg | 38 229 / −0,21 / −0,02 | 5 671 / −0,13 / −0,02 |
| turtle | 54 255 / −0,63 / −0,07 | 27 066 / −0,35 / −0,10 |
| Silver Bullet | 4 093 / −0,11 / +0,01 | 0 (prozor od 1 h ne ostavlja H1 svijeću za ispunjenje) |

Napomena: na H1 ny_pm (13:30–16:00) cilj 1,5R/2R/3R daje iste rezultate jer izlaz u 16:00 dolazi prije cilja.
Zaključak preko krugova 64–68 (> 3 500 konfiguracija): mehanizirani ICT ulazi nemaju bruto rub na ovih 5 tržišta
2022–2025; "namještanje" parametara ga ne stvara.

## Krug 69 — viši timeframe BIAS × svi ICT ulazi (predregistrirano 2026-12-08)

Pitanje korisnika: "isprobaj BIAS + sve modele". Krug 66/68 imao je samo SMA20 i midnight filtar. Ovdje se dodaju
ICT definicije dnevnog/tjednog biasa (svaka izračunata samo iz podataka do kraja prethodnog dana).

**Biasi:** `sma20` (dnevno zatvaranje vs SMA20, kao krug 66); `pdclose` (jučer zatvoreno iznad prekjučerašnjeg
highja → bikovski, ispod lowa → medvjeđi, inače bez tradea); `weekly` (zatvaranje prošlog tjedna vs SMA10 tjednih
zatvaranja); `ipda` (jučerašnje zatvaranje ispod sredine raspona zadnjih 20 dana → samo long (discount), iznad →
samo short); `all3` (sma20, weekly i ipda se slažu); `none`. Svaki × {bez, s} midnight filtrom (long samo ispod
midnight opena, short iznad) → 12 bias varijanti.

**Prostor:** timeframe {M5, M15, H1} × 8 ulaza × 4 sesije × 12 biasa × cilj {2R, 3R, liq}, razmak stopa 0, plus
Silver Bullet {M5, M15, H1} × 12 × 3 → **3 564 konfiguracije**. Ostala logika ista kao krug 68.

**Odabir (isti kao krug 68):** trening 2022–23 n ≥ 100, Ø R > 0, BH-FDR q 0,10 preko 3 564 → validacija 2024
n ≥ 50, Ø R > 0, p < 0,05 → test 2025 n ≥ 50, Ø R > 0, p < 0,05/k, bez 5 najboljih > 0, iznad kontrole; PF > 2 ili
win > 70 % = sumnja. Dodatno se izvještava (samo informativno) koliko svaki bias sam po sebi pogađa smjer dana.

**Ishod kruga 69: 0 od 3 564 prolazi.** 1 847 konfiguracija s n ≥ 100 na treningu, 11 iznad nule, 0 prolazi
BH-FDR, 0 na validaciju/test. Najbolja na treningu: H1 turtle soup ny_pm + pdclose, cilj liq: n 103, +0,31 R,
p 0,13, bez 5 najboljih −0,17 R — nakon 3 564 pokušaja to je očekivani šum (validacija/test nisu gledani).

| Bias (svi signali, 2R, trening) | n signala | neto Ø R | bruto Ø R | konfig. > 0 / s n ≥ 100 |
|---|---|---|---|---|
| none | 217 643 | −0,53 | −0,04 | 1 / 414 |
| sma20 | 102 984 | −0,48 | −0,03 | 0 / 374 |
| pdclose | 51 468 | −0,51 | −0,06 | 6 / 324 |
| weekly | 97 992 | −0,52 | −0,03 | 1 / 368 |
| ipda | 107 612 | −0,59 | −0,06 | 3 / 367 |
| all3 | 2 621 | −0,66 | −0,12 | 0 / 0 |

Pogađa li bias sam smjer dana (zatvaranje vs otvaranje dana, 2022–2025)? sma20 48–51 %, pdclose 48–53 %,
weekly 50–54 %, ipda 50–51 % na svih 5 tržišta; jedino XAUUSD weekly 54 % (zlato je 2022–25 bilo u trendu).
all3 se pojavljuje 13–35 dana po tržištu u 4 godine. Zaključak: ovi ICT biasi ne predviđaju smjer dana bolje od
novčića, pa ni filtriranje ulaza njima ne stvara rub.

## Krug 70 — Markov bias (H4/D FVG, inverzija, IRL → ERL) × svi ICT ulazi (predregistrirano 2026-12-08)

Povod: "de BIAS onako kako ja radim". Izvor pravila: korisnikov video (release `videi-1`, asset 851462862) i krug 29:
"bullish FVG smo zatvorili (inverzija) → idemo prema dolje do sljedećeg FVG-a"; daily pa H4; "kada uđemo u zonu"
spustim se na 1 h / 15 min / 5 min i čekam CISD (ili iFVG, strukturu, SMT); prvi TP "minimalno jedan" R (≈ 1,2);
killzone London 08–11 i NY 13–16 po Zagrebu (krug 30) = NY 02–05 i 07–10.

**HTF svijeće:** H4 (od ponoći NY: 00, 04, 08 …) i D (NY kalendarski dan), složene iz M1; koristi se samo zatvorena
svijeća. Swing = fraktal 2 + 2, poznat 2 svijeće kasnije.
- **Događaj FVG:** nova svijeća k stvara bullish FVG (L[k] > H[k−2]) ili bearish (H[k] < L[k−2]).
- **Događaj inverzija:** zatvaranje tijelom kroz drugu stranu aktivnog (neinvertiranog) FVG-a → smjer suprotan FVG-u.
- **ERL:** na događaju, najbliži potvrđeni nepokupljeni swing u smjeru biasa (high iznad zatvaranja za bikovski).
  Nema ERL-a → nema biasa. Bias se gasi na zatvaranju HTF svijeće koja je dotaknula ERL.
- **Biasi:** `fvg_last` = smjer zadnjeg novog FVG-a (gasi se i ako taj FVG bude invertiran); `ifvg` = smjer zadnje
  inverzije; `marko` = smjer zadnjeg događaja bilo koje vrste (ako su oba u istoj svijeći, vrijedi novi FVG).
- **Zona:** `zone` = cijena ulaza leži u aktivnoj HTF zoni u smjeru biasa (bikovski: neinvertirani bullish FVG ili
  invertirani bearish FVG koji još nije probijen natrag); `any` = bez uvjeta.

**Ulazi na nižem TF-u {M5, M15}:** 8 ulaza krugova 66–69 + Silver Bullet + **CISD** (svijeća j fitiljem pokupi low
(high) svijeće j−1 i zatvori iznad (ispod) njega; u idućih ≤ 6 svijeća zatvaranje iza high (low) svijeće j−1 → limit
na toj razini, stop ekstrem od j). Sesije {london NY 02–05, ny_am NY 07–10, kz = obje, all 02–16}. Ciljevi
{1R, 2R, liq}. Izlaz 16:00 NY, na svijeći ulaza samo stop, jedan trade po tržištu i danu.

**Prostor:** HTF {H4, D} × bias {fvg_last, ifvg, marko} × zona {any, zone} × LTF {M5, M15} × (9 ulaza × 4 sesije + SB)
× 3 cilja = **2 664 konfiguracije**. Tržišta i podjela kao krug 68/69 (2022–23 / 2024 / 2025).

**Primarni test (jedna konfiguracija, korisnikov postupak doslovno):** H4 | marko | zone | M5 | cisd | kz | 1R.
Prolaz: 2022–2025 ukupno n ≥ 100, Ø neto R > 0, p < 0,05, bez 5 najboljih > 0 i Ø R > kontrole; i test 2025 Ø R > 0.
**Zoo:** odabir identičan krugu 69 (trening BH-FDR q 0,10 preko 2 664 → validacija 2024 → test 2025 Bonferroni).
PF > 2 ili win > 70 % = sumnja. SMT se ne koristi (nema para za XAUUSD; u krugu 29–31 nije pomogao).
Ako išta prođe: samo papirnato praćenje, NEPOTVRĐENO.
Napomena prije punog pokretanja: pri provjeri koda pogledan je primarni test samo na EURUSD 2022 (n 115, −0,33 R);
kriteriji i kod se zbog toga ne mijenjaju.

**Ishod kruga 70: primarni test ne prolazi; zoo 0 od 2 664.**

Primarni (H4 | marko | zone | M5 | cisd | kz | 1R), 5 tržišta 2022–2025: n 2 411, **Ø neto −0,43 R**, bruto +0,02 R,
win 48 %, PF 0,40, p 1,0; kontrola (nasumično zrcaljen smjer) −0,58 R. Po godinama −0,33 / −0,55 / −0,51 / −0,34 R;
po tržištu svih 5 između −0,30 i −0,51 R. Smjer biasa daje jedva nešto bolje od nasumičnog smjera (bruto +0,02 R,
win 48 % pri 1R), ali CISD na M5 ima mali stop pa trošak pojede ≈ 0,45 R po tradeu.

Zoo: 2 227 konfiguracija s n ≥ 100, 20 iznad nule na treningu, 0 prolazi BH-FDR. Najviše na treningu: H4 fvg_last
zone M15 turtle london liq +1,06 R (n 376, p 0,26) — ali bez 5 najboljih −0,73 R: nekoliko tradeova s minijaturnim
stopom i dalekim ciljem, ne rub.

| Bias (svi signali, 1R, trening) | n | neto Ø R | bruto Ø R | kontrola Ø R |
|---|---|---|---|---|
| H4 fvg_last / zone | 90 761 / 30 523 | −0,53 / −0,64 | −0,08 / −0,08 | −0,56 / −0,68 |
| H4 ifvg / zone | 116 092 / 41 050 | −0,49 / −0,57 | −0,07 / −0,07 | −0,53 / −0,61 |
| H4 marko / zone | 128 587 / 41 240 | −0,49 / −0,59 | −0,07 / −0,08 | −0,53 / −0,63 |
| D fvg_last / zone | 92 237 / 24 623 | −0,52 / −0,57 | −0,07 / −0,07 | −0,56 / −0,61 |
| D ifvg / zone | 118 790 / 31 382 | −0,52 / −0,52 | −0,07 / −0,07 | −0,56 / −0,55 |
| D marko / zone | 132 754 / 33 413 | −0,52 / −0,55 | −0,07 / −0,07 | −0,56 / −0,59 |

Biasi su ≈ 0,04 R bolji od nasumičnog smjera (neto vs kontrola), što je premalo da pokrije trošak. Zona ne pomaže.

## Krug 71 — D-faza Smart Money Balkana po webinaru (HL → HH, lanac ciklusa) (predregistrirano 2026-12-08)

Izvor: webinari "Mehanizam marketa / D-phase" (asset 851473831), "Fraktalni pogled" (851468874) i backtest lekcije
(851469610, 851468252) iz releasea `videi-1`; prijepis faster-whisper lokalno. Razlika od krugova 53–55: tamo je
dnevni okret bio "sweep jučerašnjeg dna"; na webinaru autor definira D-fazu strukturno: **ciklus koji se otvara
između higher lowa (formiranog u prethodnom ciklusu) i prethodnog higher higha, koji je njegov target** (bearish
zrcalno: između lower higha i prethodnog lower lowa); traži lanac ≥ 3 uzastopna ciklusa u D-fazi; SL high/low dana;
TP target dnevnog ciklusa; ~4–8 tradeova mjesečno. Mehanizacija je naše tumačenje:

**Ciklusi (NY vrijeme; autor: "od 0 do 6 prva četvrtina"):** mjesec (kalendarski), tjedan (ned 00:00 → sub),
dan (00:00 → 24:00), četvrtina dana (00, 06, 12, 18), 90-min ciklus (4 unutar četvrtine).

**Bullish D-faza ciklusa t** (samo zatvoreni ciklusi, N = 10 prethodnih):
HH = najviši high ciklusa t−10 … t−2 (indeks a); PL = najniži low od t−10 do a; mora biti PL prije HH (uzlazna
noga). Ciklus t−1 napravio je higher low: low[t−1] > PL, low[t−1] ≤ PL + 0,5 × (HH − PL) (discount), low[t−1] ≤
svi lowovi između a i t−1; okret: close[t−1] iznad sredine raspona t−1; target netaknut: high[t−1] < HH; open[t] u
(low[t−1], HH). Target = HH, invalidacija = low[t−1]. D-faza višeg ciklusa vrijedi dok cijena od njegova otvaranja
ne dotakne target ni invalidaciju. Bearish zrcalno.

**Varijante (K = 4), sve u istom smjeru:**
- **V1 W → D → Q:** tjedan i dan u D-fazi, četvrtina u D-fazi → ulaz na otvaranju četvrtine.
- **V2 D → Q → 90:** dan, četvrtina, 90-min ciklus u D-fazi → ulaz na otvaranju 90-min ciklusa.
- **V3 M → W → D:** mjesec, tjedan, dan → ulaz na otvaranju dana.
- **V4 M → W → D → Q → 90** (cijeli lanac s webinara) → ulaz na otvaranju 90-min ciklusa.
Stop = invalidacija najnižeg ciklusa u lancu (low[t−1] tog ciklusa) i ne dalje od low dana do ulaza; cilj = target
dnevne D-faze (V3: dnevni target); preskače se ako je cilj < 1 R. Izlaz na cilju, stopu ili 24:00 NY (kraj dana).
Na minuti ulaza provjerava se samo stop. Jedan trade po tržištu i danu.

**Podaci:** HistData M1 2022–2025 XAUUSD, EURUSD, GBPUSD, US500, US100; trošak `COSTS[...].round_trip`.
**Prolaz (po varijanti, α = 0,05/4):** n ≥ 100, Ø neto R > 0, p < α, obje polovice (2022–23, 2024–25) Ø R > 0, bez 5
najboljih > 0, Ø R > kontrole (isti ulaz, nasumičan smjer, iste udaljenosti). PF > 2 ili win > 70 % = sumnja.
SMT se ne koristi (nema srebra/platine). Prolaz → papirnato praćenje, NEPOTVRĐENO.

## Krug 72 — potraga za biasom koji stvarno predviđa smjer (predregistrirano 2026-12-08)

Pitanje: postoji li bias s dokazivom prednošću? Ishod = predznačeni povrat od trenutka kad je bias poznat do 16:00
NY, u jedinicama ATR20 dnevnog raspona (bez troškova, mjeri se samo smjer). Kandidati (17):
- dnevni, prozor 00:00–16:00: **tsmom5/20/60/120** (predznak povrata zadnjih L dana), **pd_dir** (jučer close vs
  open), **pd_clv** (jučerašnji close u gornjoj/donjoj polovici raspona), **wtd** (tjedan do jučer), **pw_dir**
  (prošli tjedan), **donch20** (smjer zadnjeg proboja 20-dnevnog raspona), **dphase_d** (dnevna D-faza kruga 71);
- unutardnevni: **asia** (18:00–24:00 dan prije → prozor 00:00–16:00), **london** (00:00–07:00 → 07:00–16:00),
  **overnight** (16:00 jučer – 09:30 → 09:30–16:00), **first30** (09:30–10:00 → 10:00–16:00), **first60**
  (09:30–10:30 → 10:30–16:00), **mo_0830** (cijena u 08:30 vs midnight open → 08:30–16:00), **mo_0930** (09:30 vs
  midnight open → 09:30–16:00).
Testira se nastavak (+) i dvostrano (ako je predznak negativan, bias radi kao fade). 17 × (5 tržišta + spojeno) = 102
hipoteze. **Odabir:** trening 2022–23 dvostrani t-test, BH-FDR q 0,10 → validacija 2024 isti predznak, p < 0,05 →
test 2025 isti predznak, p < 0,05/k. Uz preživjele (ako ih ima) prijavljuje se i čisti bias-trade (ulaz na početku
prozora, izlaz 16:00, neto trošak) te kombinacija s ICT ulazima (M15, ulazi kruga 69, prozor biasa, ciljevi 2R/liq;
odabir trening/validacija/test kao krug 69). Ako ništa ne prođe, kombinacija se ne radi.

**Dopuna kruga 71 prije ijednog rezultata (viđen je samo broj D-faza, ne R):** po zapisanoj definiciji dnevna
D-faza na XAUUSD 2022–23 javlja se 33 puta (≈ 1,4 mjesečno), daleko ispod autorovih 4–8 tradeova mjesečno.
Najviše režu naši dodaci "discount ≤ 50 %" i "close[t−1] iznad sredine" (autor ih ne navodi kao uvjet D-faze).
Zato se dodaje **labava definicija L**: PL prije HH, low[t−1] > PL, low[t−1] najniži od HH-a naovamo, high[t−1] < HH,
open[t] između — bez discounta i bez uvjeta zatvaranja. Svaka od V1–V4 testira se sa strogom (S) i labavom (L)
definicijom → K = 8, **α = 0,05/8**. Ostalo nepromijenjeno.

**Ishod kruga 71: 0 od 8 prolazi — lanci D-faza se gotovo nikad ne poklope.** (Ispravljen bug prije čitanja
rezultata: ključevi ciklusa bili su u µs pa je godina tradea ispala 1970; nakon ispravka samo podjela po polovicama.)

| Varijanta | n (5 tržišta, 4 god.) | /mj | Ø neto R | bruto Ø R | p | 2022–23 / 2024–25 | bez top 5 |
|---|---|---|---|---|---|---|---|
| V1 W→D→Q (S / L) | 0 / 12 | 0 / 0,25 | — / +0,13 | — / +0,43 | — / 0,42 | +1,14 / −0,59 | −1,41 |
| V2 D→Q→90 (S / L) | 0 / 70 | 0 / 1,5 | — / **−1,06** | — / −0,31 | — / 1,0 | −0,95 / −1,15 | −1,68 |
| V3 M→W→D (S / L) | 0 / 3 | — | — / −0,86 | | | | |
| V4 cijeli lanac (S / L) | 0 / 1 | — | — / −2,15 | | | | |
Stroga definicija nijednom ne poklopi lanac; labava daje 86 tradeova u 4 godine na 5 tržišta (autor: 4–8 mjesečno).
V2 (najčešći) gubi i prije troškova; stop iza prethodnog 90-min ciklusa je malen (medijan cilja 8,5 R), pa trošak
dodaje ≈ 0,75 R. Autorovi rezultati (77 % win u FX Replayu) uključuju diskrecijski izbor ("ovo nije clean, preskačem")
koji se ne da mehanizirati; ovdje se ne potvrđuju.

**Ishod kruga 72: 0 od 102 hipoteze prolazi BH-FDR na treningu → nema biasa s dokazanom prednošću; kombinacija s
ICT ulazima se prema predregistraciji ne radi.** Najbolji na treningu 2022–23 (dvostrani p, bez korekcije):

| Bias | Tržište | n | Ø ATR (smjer) | pogodak | p |
|---|---|---|---|---|---|
| mo_0830 (08:30 iznad midnight opena → long do 16:00) | spojeno | 1 959 | +0,035 | 52,7 % | 0,006 |
| london (smjer 00–07 nastavlja se do 16:00) | spojeno | 2 106 | +0,032 | 51,9 % | 0,010 |
| asia (smjer azije) — fade | spojeno | 1 311 | −0,042 | 46,8 % | 0,022 |
| london | US100 | 409 | +0,062 | 54,8 % | 0,032 |
| dphase_d (dnevna D-faza, labava) | XAUUSD | 141 | +0,089 | 58,9 % | 0,073 |
Nakon 102 testa ništa nije iznad šuma (BH prag za najbolji ≈ 0,001). Čak i najbolji, +0,035 ATR po danu, manji je od
troška za FX i indekse na intradnevnom ulazu. Zaključak: nijedan od 17 jednostavnih biasa (trend, prethodni dan,
tjedan, D-faza, azija/london, otvaranje NY, prvi sat) ne pogađa smjer dana dovoljno da bi nosio strategiju.

## Krug 73 — trend i carry na desetljećima dnevnih podataka (FRED), test nakon objave (predregistrirano 2026-12-08)

Povod: "nađi nešto što radi, imaš internet i GitHub". ICT/SMB intradnevno ne prolazi (krugovi 64–72). Najjači
javni dokaz izvan ICT-a: time-series momentum (Moskowitz, Ooi, Pedersen, JFE 2012; Hurst, Ooi, Pedersen 2017
"A Century of Evidence on Trend-Following") i FX carry (Lustig, Roussanov, Verdelhan 2011). Pravila se preuzimaju iz
radova **bez ikakvog podešavanja**; test je razdoblje **nakon objave**.

**Podaci (FRED, besplatno, dnevno):** USD prema EUR (DEXUSEU, od 1999), GBP, JPY, CHF, CAD, AUD, NZD, SEK, NOK
(DEXUSUK, DEXJPUS, DEXSZUS, DEXCAUS, DEXUSAL, DEXUSNZ, DEXSDUS, DEXNOUS); Nasdaq Composite (NASDAQCOM); WTI nafta
(DCOILWTICO). Za carry mjesečne 3-mjesečne kamate (IR3TIB01…M156N). Sve valute izražene kao vrijednost strane
valute u USD.

**Pravila (portfelj jednakih težina rizika, mjesečno rebalansiranje zadnjeg trgovinskog dana u mjesecu):**
- **R1 TSMOM 12M:** pozicija = predznak povrata zadnjih 252 dana × (10 % / godišnja volatilnost), volatilnost
  = EWMA dnevnih povrata s centrom mase 60 dana (samo prošli podaci).
- **R2 trend ansambl (Hurst i dr.):** pozicija = prosjek predznaka povrata 21, 63 i 252 dana × isto volatilnosno
  skaliranje.
- **R3 FX carry:** samo 9 valuta; long valute s kamatom višom od USD, short s nižom, svaka 1/9 težine, isto skaliranje;
  povrat = promjena tečaja + razlika kamata/12.
**Troškovi:** promet × (FX 2 bp, Nasdaq 5 bp, nafta 5 bp). Nasdaq i nafta: cjenovni povrat (bez dividendi i bez
kamate na kolateral — konzervativno za long).

**Razdoblja:** prije objave (od početka podataka do 2012-12) = trening; **test 2013-01 → 2025-12**.
**Prolaz (po pravilu, α = 0,05/3):** test mjesečni neto Ø > 0, jednostrani p < α, test Sharpe > 0,3; trening Ø > 0;
u testu ≥ 7 od 13 godina > 0; bez 5 najboljih mjeseci Ø > 0. Kontrola: isto pravilo sa slučajnim predznakom
(100 permutacija) — stvarni Sharpe mora biti iznad 95. percentila.
Ishod se koristi samo za signale i papirnato praćenje (NEPOTVRĐENO do forward testa); bez izvršavanja naloga.

**Ishod kruga 73: 0 od 3 prolazi — prednost postoji do objave, nakon objave nestaje.**

| Pravilo | prije objave (1971–2012) god. / Sharpe / p | test 2013–2025 god. / Sharpe / p | godine > 0 | slučajni predznak p95 |
|---|---|---|---|---|
| R1 TSMOM 12M (9 valuta, Nasdaq, nafta) | +3,9 % / 0,63 / < 0,0001 | +0,2 % / 0,06 / 0,41 | 8/13 | 0,43 |
| R2 trend ansambl 1/3/12M | +4,4 % / 0,85 / < 0,0001 | −0,3 % / −0,05 / 0,57 | 5/13 | 0,39 |
| R3 FX carry (9 valuta) | +2,0 % / 0,29 / 0,03 | −0,6 % / −0,07 / 0,60 | 8/13 | 0,35 |
Po imovini u testu (R1 Sharpe): Nasdaq 0,65, JPY 0,49, WTI 0,24, ostale valute −0,43 … 0,13. Napomena: FX u R1/R2
je samo cjenovni povrat (bez kamatne razlike). Obrazac je isti kao krugovi 47 i 60 (McLean i Pontiff): objavljene
anomalije na likvidnim tržištima nakon objave slabe ili nestaju. Kriteriji se ne mijenjaju.

## Krug 74 — 12 neisprobanih kripto anomalija, bez pristranosti preživljavanja (predregistrirano 2026-12-08)

Povod: "pronađi novog pobjednika". Jedini prolazi u cijelom radu su na kriptu (krugovi 14/19/51, 59) → traži se
ondje, idejama koje dosad nisu testirane. Podaci i svemir kruga 51 (715 Binance USDT parova, ugašeni uključeni, top 50
po 30-dnevnom prometu poznatom tog dana, ≥ 120 dana povijesti). Tjedno rebalansiranje na zatvaranju nedjelje (UTC);
jednake težine; trošak 0,09 % po strani na promet; ugašeni coin drži se do zadnje cijene.

Hipoteze (tjedni neto povrat; "− svemir" = razlika prema jednako ponderiranom top 50; "L−S" = long − short):
- **H1 niska volatilnost, long − svemir:** 10 coinova s najnižom 30-dnevnom volatilnošću.
- **H2 niska − visoka volatilnost, L−S** (10 vs 10).
- **H3 tjedni preokret, long − svemir:** 10 najvećih gubitnika prošlog tjedna.
- **H4 BTC režim na košari:** top 50 jednako ponderirano samo dok je BTC iznad SMA 200 (inače gotovina); apsolutno.
- **H5 BTC režim na BTC-u:** BTC dok je iznad SMA 200; apsolutno.
- **H6 šok prometa, long − svemir:** 10 s najvećim omjerom prometa 7 d / 90 d.
- **H7 blizina 52-tjednog maksimuma, long − svemir:** 10 najbližih maksimumu (George i Hwang).
- **H8 veličina, L−S:** mjesta 41–50 po prometu − mjesta 1–10.
- **H9 novi ulazak, svemir − novi:** coinovi koji su u top 50 ušli u zadnjih 30 dana (short).
- **H10 vikend BTC:** BTC samo subotom i nedjeljom (dnevno, apsolutno).
- **H11 prijelaz mjeseca BTC:** BTC od zadnjeg dana mjeseca do 3. dana (dnevno, apsolutno).
- **H12 MAX efekt, long − svemir:** 10 s najmanjim najvećim dnevnim povratom u 30 dana.

**Podjela:** trening 2018-01 → 2022-12, validacija 2023, test 2024-01 → 2026-11. **Odabir:** trening jednostrani p
(Ø > 0), BH-FDR q 0,10 preko 12 → validacija Ø > 0 → test: Ø neto > 0, p < 0,05/k, obje polovice testa > 0, bez 5
najboljih tjedana (dana) > 0. Short noge pretpostavljaju perpetual (funding se ne modelira — navodi se). Prolaz →
papirnato praćenje, NEPOTVRĐENO.

**Ishod kruga 74: 0 od 12 prolazi BH-FDR na treningu → nijedna ne ide na test po pravilima.**

| Hipoteza | trening 2018–22 Ø tjedno / p | validacija 2023 | test 2024–26 Ø / p (samo informativno) |
|---|---|---|---|
| H1 niska vol. − svemir | +0,34 % / 0,09 | −0,37 % | +1,08 % / 0,0008 |
| H2 niska − visoka vol. (L−S) | +0,86 % / 0,08 | +0,78 % | **+3,48 % / < 0,0001** |
| H3 gubitnici tjedna − svemir | −0,55 % / 0,98 | −0,41 % | −0,93 % |
| H4 BTC > SMA200 → top 50 | +0,69 % / 0,09 | +0,61 % | −0,87 % |
| H5 BTC > SMA200 → BTC | +0,65 % / 0,06 | +1,26 % | +0,19 % / 0,32 |
| H6 šok prometa − svemir | −0,32 % | −0,55 % | −1,51 % |
| H7 blizu 52-tj. maksimuma − svemir | +0,76 % / 0,03 | −0,26 % | +0,30 % / 0,22 |
| H8 mali − veliki | −0,14 % | −0,31 % | −1,48 % |
| H9 svemir − novi u top 50 | −0,17 % / 0,61 | +0,43 % | **+2,08 % / < 0,0001** |
| H10 BTC vikendom (dnevno) | −0,01 % | +0,05 % | −0,01 % |
| H11 BTC prijelaz mjeseca (dnevno) | +0,05 % / 0,04 | 0,00 % | −0,02 % |
| H12 niski MAX − svemir | +0,15 % / 0,26 | −0,05 % | +0,87 % / 0,002 |
Jednako ponderirani top 50: trening −66 %, 2023 +63 %, 2024–26 −89 %. H2, H9 i H1/H12 jaki su **samo** u 2024–26
(razdoblje kad su visokovolatilni i novi altcoini propadali), a na treningu nisu dokazani → to je pomak režima, ne
potvrđena prednost. Po pravilima se ne proglašavaju pobjednikom; jedini pošten nastavak je forward test (krug 75).

## Krug 75 — forward test H2 i H9 od 2026-12-08 (predregistrirano, prije prvog tjedna)
Pravila H2 (long 10 najniže 30-d volatilnosti − short 10 najviše) i H9 (long top 50 − short novih u top 50) točno
kao u krugu 74, tjedno od nedjelje 2026-12-13 (UTC), samo papirnato. **Prolaz:** nakon ≥ 26 tjedana Ø neto > 0 i
jednostrani p < 0,025 (po pravilu); short noge na perpetualima s funding troškom iz Binance/Deribit podataka kad su
dostupni. Do tada NEPOTVRĐENO; bez izvršavanja naloga.

## Krug 76 — "TradeX QuantORB" s TikTok videa (MNQ, 86 % win), predregistrirano 2026-12-09
Video (prijepis + sličice): opening range breakout na MNQ 15 min, automatiziran u NinjaTraderu; tvrdnje: 5+ godina,
win 86,5 % (2380/2751), +51 %, max DD 4,3 %; druga varijanta win 79,9 %, PF 1,22. Postavke na slici: filtar
"ORB / Daily ATR" 0,05–0,25 (ATR 20 dana), filtri relativnog volumena i kvalitete proboja isključeni. Kod je plaćeni
indikator → nema ga, pravila se prenose ručno sa slika:
- **Scalp (slika 1):** ORB = svijeća 09:30–09:45 NY; ulaz stop nalogom na proboju raspona (ulaz 30910,75 = low),
  stop ≈ 0,77 × širina raspona natrag, cilj ≈ 0,15 × širina (30895,25).
- **Potvrda (slika 2):** ulaz na zatvaranju 15-min svijeće izvan raspona (otvaranje sljedeće), stop druga strana
  raspona, cilj ≈ 1,25 R.
**Test:** HistData NSXUSD (US100) M1 2022–2025, trošak `COSTS['US100'].round_trip`; ulazi 09:45–12:00, izlaz
najkasnije 15:55, jedan trade dnevno (prvi proboj). Mreža za izbor na treningu: {scalp cilj 0,15 W, scalp cilj
0,20 W, potvrda 1,25 R} × filtar ATR {uključen, isključen} = 6. Na M1 svijeći ulaza samo stop; ako su stop i cilj
u istoj svijeći, stop. Izbor jedne na 2022–23 (Ø R), validacija 2024 Ø > 0, **test 2025: n ≥ 100, Ø neto R > 0,
p < 0,05, bez 5 najboljih > 0**; PF > 2 = sumnja (visok win kod scalpa je očekivan). US500 istim pravilom informativno.

**Ishod kruga 76: ne prolazi.** Odabrana na treningu: potvrda 1,25 R bez filtra (trening −0,01 R, validacija
+0,01 R, **test 2025 n 248, −0,06 R**, win 46 %, PF 0,88).

| US100 2022–2025 | n | win | Ø neto R | bruto Ø R | PF |
|---|---|---|---|---|---|
| scalp cilj 0,15 W | 945 | 72 % | −0,13 | −0,03 | 0,40 |
| scalp cilj 0,15 W + ATR filtar | 575 | 68 % | −0,16 | −0,04 | 0,29 |
| scalp cilj 0,20 W | 945 | 74 % | −0,12 | −0,04 | 0,52 |
| potvrda 1,25 R | 905 | 48 % | −0,02 | +0,04 | 0,96 |
| potvrda 1,25 R + ATR filtar | 559 | 47 % | −0,03 | +0,05 | 0,94 |
US500 isto: sve varijante −0,08 … −0,25 R. Scalp ima visok win (72–74 %, video 86 %), ali za stop 0,77 W i cilj
0,15 W treba > 84 % da bi bio na nuli; gubi i bez troškova. Video prikazuje TradingView "Replay/Strategy" krivulju
na kontinuiranom MNQ1! nizu bez navedenih troškova; to se ovdje ne reproducira.

## Krug 77 — optimizacija ORB-a (432 konfiguracije) + objavljeni 5-min ORB (Zarattini i Aziz 2023), predregistrirano 2026-12-09
Povod: "optimiziraj ORB da bude profitabilan". Pošteno: velika mreža, izbor samo na treningu, korekcija za broj
pokušaja.

**Primarni test (1 pravilo, bez podešavanja):** Zarattini i Aziz, SSRN 2023, "Can Day Trading Really Be
Profitable?" — 5-min ORB na QQQ: ako prva 5-min svijeća (09:30–09:35) zatvori iznad otvaranja → long na 09:35,
ispod → short, doji preskače; stop = suprotni ekstrem prve svijeće; cilj 10 R; inače izlaz 15:55. Na US100
(HistData NSXUSD) 2022–2025, trošak `COSTS['US100']`. Rad je objavljen 2023 → **2024–2025 je čisti test nakon objave**.
Prolaz: 2024–25 n ≥ 200, Ø neto R > 0, p < 0,05, bez 5 najboljih > 0; i 2022–23 Ø > 0.

**Mreža (US100 i US500):** ORB {5, 15, 30 min} × ulaz {proboj stop nalogom, smjer prve svijeće, zatvaranje 5-min
svijeće izvan raspona} × stop {suprotna strana raspona, 0,5 × širina} × cilj {1 R, 2 R, 3 R, 10 R / kraj dana} ×
filtar {nema, ORB/ATR20 0,05–0,25, gap u smjeru tradea (otvaranje 09:30 vs jučer 16:00)} × 2 tržišta = **432**.
Ulazi do 12:00, izlaz 15:55, jedan trade dnevno, na M1 svijeći ulaza samo stop. **Odabir:** trening 2022–23
n ≥ 100, Ø > 0, BH-FDR q 0,10 → validacija 2024 Ø > 0, p < 0,05 → test 2025 n ≥ 100, Ø > 0, p < 0,05/k, bez 5
najboljih > 0. PF > 2 ili win > 70 % = sumnja.

**Ishod kruga 77: ne prolazi ni objavljeni ORB ni optimizirana mreža.**
- **Zarattini i Aziz 5-min ORB (US100):** 2022–23 n 375, −0,02 R (win 18 %); **nakon objave 2024–25 n 493,
  −0,11 R**, p 0,80; po godinama +0,13 / −0,28 / −0,19 / −0,02 R; bruto (bez troškova) +0,12 R — trošak pojede
  prednost na 5-min rasponu (mali stop).
- **Mreža 432:** 118 konfiguracija pozitivno na treningu, **0 prolazi BH-FDR**, 0 na validaciju/test. Najbolje na
  treningu sve su "30-min ORB + ATR filtar + cilj 10 R / kraj dana" (US100 +0,55 R, n 184, p 0,02; bez 5 najboljih
  +0,29 R) — nakon 432 pokušaja p 0,02 je očekivani šum (BH prag ≈ 0,0002). Validacija/test nisu gledani.

## Krug 78 — sve dosadašnje strategije s fiksnim RR 1:2 (predregistrirano 2026-12-09)
Povod: "svaku strategiju, sve SMB i ICT modele opet backtestiraj s fiksnim 1:2 RR". Ulaz, stop i filtri svakog
modela ostaju točno kako su bili; mijenja se samo cilj: **cilj = ulaz ± 2 × |ulaz − stop|** (izlaz na cilju, stopu
ili vremenskom izlazu modela). Pravila koja su preskakala trade ako je njihov cilj < 1 R zadržavaju to pravilo
(odabir ulaza ostaje isti).

**A. Motor (krugovi 1–23, 26–31):** svih 985 konfiguracija iz `lab/experiments.py` + Markova v4 (krug 29 i 30),
`exit = rr2`, bez break-evena i djelomičnih izlaza; duplikati nakon toga spajaju se. Tržišta EURUSD, GBPUSD,
XAUUSD, US500, US100 (HistData M1 2022–2025, SMT parovi EUR↔GBP, US500↔US100), spojeno. Odabir: trening 2022–23
n ≥ 100, Ø > 0, BH-FDR q 0,10 → validacija 2024 Ø > 0, p < 0,05 → test 2025 n ≥ 50, Ø > 0, p < 0,05/k, bez 5
najboljih > 0.
**B. Lab modeli (po jedan red):** ICT zoo po ulazu i TF-u (M5 krug 66, M15/H1 krug 68: fvg, fvg_ce, ote, ob, breaker,
unicorn, ifvg, turtle, Silver Bullet), Silver Bullet M1 i CBDR (64), ORG fill / ORG Judas / midnight open (65),
IPDA / MMBM (kripto) i tjedni profil / London close / Power of 3 (67), D-faza V2 (53–55: dnevni okret + Q2/Q3 CISD),
D-faza lanci V1–V4 labavi (71), ORB 5/15/30 svi ulazi (77, cilj 2 R). Za svaki: 2022–2025 (kripto 2018–2026) n ≥ 100,
Ø neto R > 0, p < 0,05/K (K = broj redova), obje polovice > 0, bez 5 najboljih > 0. PF > 2 ili win > 70 % = sumnja.

**Ishod (2026-12-09): 0 prolaza u A i B — PADA.**
- **A. Motor:** 985 konfiguracija → 424 jedinstvene nakon `exit = rr2` (BE/partial/tp/min_rr odbačeni). 341 ima
  n ≥ 100 ukupno, 41 ima Ø > 0 ukupno; **0 prolazi BH na treningu**, 0 do validacije/testa. Sve ICT/SMC obitelji
  (fvg_trend, sweep_cisd, ict_combo, asia_sweep, pdhl_sweep, smt_sweep, silver_bullet, crt, crt_cisd, turtle_soup,
  judas, quarterly 18/18, orb2, marko_v4) imaju **najbolju konfiguraciju < 0 R**. Pozitivne su samo pojedinačne
  konfiguracije `ict_marko` (5/52, najbolja +0,07 R, n 233, p 0,24), `ict_marko_v31` (2/100, +0,13 R n 172 p 0,13),
  `ict2022` (1/36, +0,03 R). Trend obitelji (donchian 8/12, tsmom 18/22, ma_cross 2/10) blago pozitivne ukupno
  (najbolje +0,06…+0,12 R) ali nijedna ne prolazi trening BH, a donchian-d4882bcd (trening +0,15, val +0,22) pada
  na testu 2025 (−0,01 R).
- **B. Lab:** K = 62 modela; medijan Ø −0,18 R. Pozitivna samo 2: 71|V4 labavi (n = 1, bez značenja) i
  67crypto|B_mm (IPDA/MMBM kripto, n 1566, +0,041 R, p 0,074 > 0,05/62). Najbolji forex/indeksi: ORB US100 30 min
  break −0,017 R; ORG Judas A2 −0,029 R; D-faza tjedan −0,041 R. Najgori: turtle M5 −1,86 R, midnight open −0,92 R.
- Zaključak: fiksni 1:2 RR ne pretvara nijedan ICT/SMB model u pozitivan; ulazi nemaju rubni smjer (bruto ≈ 0), pa
  ih troškovi guraju ispod nule bez obzira na cilj. Izlazi: `lab/output/rr2_78/{lab,engine,engine_table}.json`.

## Krug 79 — biasi (CRT, IRL/ERL, SMT, Judas, …) i sve njihove kombinacije × svi ICT ulazi, RR 1:2 (predregistrirano 2026-12-09)
Povod: "različiti biasi s različitim modelima, sve moguće kombinacije; za bias CRT, IRL/ERL ili nešto drugo".
Podaci i podjela kao krug 69: HistData M1 EURUSD, GBPUSD, XAUUSD, US500, US100; trening 2022–23, validacija 2024,
test 2025; NY vrijeme; troškovi `engine.costs`.

**Biasi (11 osnovnih, svaki zna samo zatvorene svijeće prije signala):**
sma20, pdclose, weekly, ipda (kao krug 69); **crt_d** (jučerašnja dnevna svijeća probila high/low predjučerašnje i
zatvorila natrag unutra → suprotni smjer; obje strane → 0); **crt_w** (isto na zadnjem zatvorenom tjednu);
**crt_h4** (isto na zadnjoj zatvorenoj H4 svijeći); **irl_h4**, **irl_d** (Markov IRL→ERL iz kruga 70, stanje
"marko" na H4 / D); **smt_d** (jučer tržište napravilo niži low od predjučer, a par (EUR↔GBP, US500↔US100) nije →
long; viši high bez para → short; XAU nema par → 0); **judas** (London 02–05 h probije Asia high, ne i low →
short; obrnuto → long; vrijedi samo za signale od 05:00).
Kombinacije: none + 11 pojedinačnih + svih 55 parova (oba se slažu sa smjerom) = **67 biasa**.

**Faza 1 (samo bias, informativno + kriterij):** u 07:00 NY za svaki dan: pogađa li bias smjer od cijene u 07:00 do
zatvaranja dana. Bias "radi" ako trening pogodak > 50 % s binomnim p < 0,05/67, a validacija i test oba > 50 %.

**Faza 2 (bias × model):** ulazi iz kruga 66 (fvg, fvg_ce, ote, ob, breaker, unicorn, ifvg, turtle × london, ny_am,
ny_pm, all + Silver Bullet) na M5, M15, H1 = 99 modela × 67 biasa = **6633 konfiguracija**, cilj **fiksno 2 R**,
1 trade po tržištu i danu. Odabir: trening n ≥ 100, Ø > 0, BH-FDR q 0,10 → validacija 2024 n ≥ 50, Ø > 0, p < 0,05 →
test 2025 n ≥ 50, Ø > 0, p < 0,05/k, bez 5 najboljih > 0, Ø > kontrola (nasumičan smjer), PF ≤ 2, win ≤ 70 %.
Prolaz = NEPOTVRĐENO dok forward test ne potvrdi.

**Ishod (2026-12-09): PADA — 0 biasa radi (faza 1), 0 / 6633 konfiguracija prolazi (faza 2).**
- **Faza 1** (pogodak smjera 07:00 → zatvaranje, trening / val / test): sma20 51 / 49 / 50 %, pdclose 48 / 54 / 52 %,
  weekly 51 / 47 / 51 %, ipda 49 / 50 / 51 %, crt_d 51 / 57 / 49 %, crt_w 52 / 55 / 55 %, crt_h4 53 / 51 / 52 %,
  irl_h4 51 / 51 / 52 %, irl_d 50 / 49 / 49 %, smt_d 46 / 59 / 52 %, judas 52 / 50 / 50 %. Najbolji par
  sma20+crt_h4 55,5 % na treningu (p 0,012 > 0,05/66), pa 47 % na validaciji. Nijedan bias ne pogađa smjer dana
  pouzdano bolje od bacanja novčića.
- **Faza 2:** 2469 konfiguracija s n ≥ 100 na treningu, samo 28 Ø > 0, **0 prolazi BH**, 0 do validacije. Bez biasa
  svi signali imaju bruto −0,04 R (prije troškova!), neto −0,53 R. Ni jedan bias ni par ne podiže bruto iznad
  +0,015 R (smt_d+judas, n 3129). Najbolja na treningu h1|turtle|ny_pm|pdclose +0,30 R, n 124, p 0,09 — šum.
- Zaključak: CRT, IRL/ERL, SMT, Judas i njihove kombinacije ne daju smjer, pa filtriranje ICT ulaza njima ne
  stvara prednost. Izlazi: `lab/output/bias79/{report,table}.json`.

## Krug 80 — "Kosanović" makro bias: smjer centralnih banaka (+ povlačenje / + trend) na FX (predregistrirano 2026-12-09)
Povod: Telegram poruka N. Kosanovića (USDJPY short "BoJ hike + intervencija kod 160", AUD slab "pazim na RBA", "čekam
povlačenje pre novih shortova", "ništa na silu pre Feda i CPI"). Njegova cjelovita pravila nisu javna (vidi zadatak 40);
testira se samo **mehanizabilna srž**: valuta čija centralna banka relativno **podiže** kamate jača (policy
divergence), ulaz na **povlačenju**. Podaci i okvir točno kao krug 73 (FRED dnevni tečajevi 8 valuta prema USD,
mjesečne 3M kamate, kamata mjeseca m−1 = zadnja sigurno poznata; volatilnosno skaliranje 10 %; trošak 2 bp prometa;
trening do 2012-12, **test 2013-01 → 2025-12**). Križni parovi (AUDCAD, AUDNZD…) su razlike dviju USD noga, pa ih
portfelj USD noga pokriva.
- **K1 smjer politike:** predznak( Δ6M kamate valute − Δ6M kamate USD ); 0 ako jednako.
- **K2 K1 + povlačenje:** pozicija K1 samo kad je zadnjih 21 dan tečaj išao **protiv** K1 (povlačenje), inače 0.
- **K3 K1 + trend:** pozicija K1 samo kad se 63-dnevni trend slaže s K1.
Prolaz (po pravilu, α = 0,05/3) kao krug 73: test Ø > 0, p < α, Sharpe > 0,3, trening Ø > 0, ≥ 7/13 godina > 0, bez 5
najboljih > 0, Sharpe iznad 95. percentila 100 permutacija. Filtar "ništa pred Fed/CPI" se ne testira (nema
provjerenog povijesnog kalendara u repou) — navodi se kao ograničenje.

**Ishod (2026-12-09): sva tri PADAJU.**
| Pravilo | Trening Sharpe / p | Test 2013–25 god. / Sharpe / p | god. > 0 | perm p95 |
|---|---|---|---|---|
| K1 smjer politike | −0,20 / 0,91 | +1,1 % / 0,23 / 0,20 | 10/13 | 0,32 |
| K2 + povlačenje | −0,48 / 0,999 | +1,0 % / 0,26 / 0,18 | 7/13 | 0,36 |
| K3 + trend | +0,37 / 0,008 | 0,0 % / 0,02 / 0,48 | 7/13 | 0,37 |
K1/K2 su u testu blago pozitivni, ali nisu značajni, ispod su permutacijske granice i bili su negativni na 40 godina
treninga; K3 radi na treningu, a u testu je nula. Makro smjer centralnih banaka sam po sebi nema mjerljivu prednost
na mjesečnoj razini. Izlaz: `lab/output/kosanovic80/report.json`.

## Krug 81 — Connorsov RSI(2) povratak na indeksima, FX-u i zlatu, samo nakon objave (predregistrirano 2026-12-09)
Povod: "još jedna strategija koja radi, za forex, indekse, zlato". HistData 2022–25 je potrošen (80 krugova), pa se
uzima **objavljeno pravilo bez podešavanja** i testira na dugim podacima **nakon objave** (Connors i Alvarez, *Short
Term Trading Strategies That Work*, 2008). Ekonomska logika: kratkoročni preprodani padovi u uzlaznom trendu
dioničkih indeksa se vraćaju (pružanje likvidnosti), uz pozitivan drift indeksa.
**Pravilo (glavno):** long kad je zatvaranje > SMA200 i RSI(2) (Wilder) < 10; ulaz na tom zatvaranju; izlaz na prvom
zatvaranju > SMA5. Jedna pozicija po instrumentu. **Trošak:** 0,03 % po krugu + swap 0,02 % po kalendarskoj noći
(CFD long, konzervativno). Neto povrat po tradeu u %.
- **P1 (glavni):** NASDAQ-100 (FRED NASDAQ100) 2009-01 → 2026-12. 1986–2008 = prije objave, samo informativno.
- **P2:** S&P 500 (FRED SP500) 2016-12 → 2026-12 (replikacija). DJIA isto, informativno.
- **P3:** HistData US500 i US100 CFD 2022–2025, dnevno zatvaranje = zadnja M1 svijeća prije 16:00 NY, troškovi
  `engine.costs` + swap kao gore (replikacija na stvarno trgovivom instrumentu).
- **S1 FX:** 8 valuta prema USD (FRED, kao krug 73), simetrično: long > SMA200 i RSI2 < 10, short < SMA200 i RSI2 > 90,
  izlaz na prelasku SMA5; trošak 0,02 % + swap 0,01 %/noć; 2009 → 2025 skupno.
- **S2 zlato:** XAUUSD HistData 2022–2025, simetrično kao S1, trošak `engine.costs` + 0,02 %/noć.
**Prolaz (α = 0,05/4 za P1, P2, S1, S2):** n ≥ 100 (P2, S2: ≥ 50), Ø neto > 0, jednostrani p < α, obje polovice > 0,
bez 5 najboljih > 0, Ø iznad 95. percentila kontrole (1000 × nasumični ulazi u danima s istim filtrom trenda i istim
trajanjima), ulaz dan kasnije (zatvaranje t+1) i dalje Ø > 0, plato RSI praga 5/10/15/20/25: ≥ 4 od 5 Ø > 0.
Win > 70 % ili PF > 2 → obavezna ručna provjera budućih podataka prije prolaza (kod povratka u srednju vrijednost
visok win je očekivan; Connors navodi ~70–80 %), ne automatski pad. **Indeksi "rade"** samo ako P1 prođe i P2, P3 imaju
Ø neto > 0. Svaki prolaz ide samo na papirnato praćenje (NEPOTVRĐENO).

**Ishod (2026-12-09): P1 PROLAZI → indeksi "rade" po predregistraciji (status NEPOTVRĐENO do forward testa).
FX (S1) i zlato (S2) NE prolaze.**
| Test | n | Ø neto / trade | p | win | PF | polovice | kontrola Ø / p95 | ulaz t+1 | plato 5/10/15/20/25 |
|---|---|---|---|---|---|---|---|---|---|
| **P1 NASDAQ-100 2009–26** | 159 | **+0,43 %** | **0,0011** | 68 % | 1,85 | +0,37 / +0,50 % | +0,10 / +0,38 % | +0,39 % | +0,58 / +0,43 / +0,49 / +0,44 / +0,36 % |
| P2 S&P 500 2017–26 | 80 | +0,30 % | 0,039 | 68 % | 1,65 | +0,10 / +0,51 % | +0,01 / +0,32 % | +0,23 % | sve > 0 |
| DJIA 2017–26 (info) | 82 | +0,17 % | 0,18 | 67 % | 1,31 | | | | 2 / 5 > 0 |
| P3 US500 CFD 2022–25 | 32 | +0,58 % | 0,006 | 78 % | 2,84 | | | | |
| P3 US100 CFD 2022–25 | 29 | +0,56 % | 0,041 | 79 % | 2,27 | | | | |
| S1 FX 8 valuta 2009–25 | 1711 | −0,009 % | 0,61 | 59 % | 0,98 | −0,04 / +0,03 % | | | |
| S2 XAUUSD 2022–25 | 27 | +0,00 % | 0,50 | 63 % | 1,00 | | | | |
- Prije objave (NDX 1986–2008, info): +0,44 % po tradeu, n 172 — prednost se **nije smanjila nakon objave**.
- Ručna provjera (P3 ima win > 70 % i PF > 2): RSI i SMA200 izračunati na seriji odrezanoj na dan signala daju iste
  vrijednosti (nema budućih podataka); izlaz jedno zatvaranje kasnije (info) +0,49 %; P3 je mali uzorak (≈ 30) i
  dosljedan s P1 za iste godine (2023 +0,41, 2024 +1,36, 2025 +0,44 %).
- Profil: ≈ 9 tradeova godišnje, ≈ 33 dana u tržištu godišnje, Ø 3,7 dana po tradeu; godine < 0: 2011, 2016, 2018,
  2022 (4 od 18). Najgori trade −8,2 % (kolovoz 2011.), pravilo nema stop; najveći pad zbroja % (1×) −12,7 %, zbroj
  2009–26 +68,9 %. Ovo je mala, rijetka prednost, ne "stroj za novac".
- Sljedeće prema predregistraciji: papirnato praćenje US100 i US500 (signal na zatvaranju, push), bez naloga.
- **Forward test (predregistrirano 2026-12-09, prije prvog signala):** `app/services/rsi2_index.py`, US100 (FRED
  NASDAQ100) i US500 (FRED SP500), signali od 2026-12-10. Jer FRED objavljuje zatvaranje sljedeći dan, papirnati ulaz
  i izlaz su na zatvaranju **dan nakon** signala (isti kod na povijesti: NDX 2009–26 +0,43 %, n 159; SPX 2017–26
  +0,19 %, n 79). **Prolaz:** ≥ 30 zatvorenih tradeova (oba tržišta zajedno, ≈ 1,5–2 godine), Ø neto > 0 i
  jednostrani p < 0,05; **pad:** Ø ≤ 0 nakon 30. Samo signal i push, bez naloga. Ekran: Točnost → RSI(2) panel.

## Krug 82 — još 6 objavljenih pravila, samo nakon objave (predregistrirano 2026-12-09)
Povod: "daj još strategija". Isti pristup kao krug 81: pravila iz literature **bez podešavanja**, test samo na
razdoblju nakon objave. Zlato: dugi dnevni podaci više nisu besplatno dostupni (FRED GOLDAMGBD228NLBM ukinut) →
**nema podataka**, ne testira se. α = 0,05/6 (Bonferroni po pravilu).
**Indeksi** (glavni test NASDAQ-100 FRED 2009-01 → 2026-12; replikacija S&P 500 FRED 2017-10 → 2026-12 mora imati
Ø > 0; trošak i swap kao krug 81: 0,03 % + 0,02 %/kalendarska noć; ulaz/izlaz na zatvaranju):
- **A1 Cumulative RSI** (Connors i Alvarez, *High Probability ETF Trading*, 2009): zatvaranje > SMA200 i zbroj RSI(2)
  zadnja 2 dana < 35 → long; izlaz kad RSI(2) > 65. Plato praga 25/30/35/40/45.
- **A2 Double 7s** (isto): zatvaranje > SMA200 i zatvaranje = najniže od zadnjih 7 → long; izlaz kad je zatvaranje
  najviše od zadnjih 7. Plato prozora 5/6/7/8/10.
- **A3 VIX stretch** (Connors, 2009): zatvaranje > SMA200 i VIX (FRED VIXCLS) ≥ 5 % iznad svoje SMA10 najmanje 3 dana
  zaredom → long; izlaz kad RSI(2) > 65. Plato rastezanja 3/5/7/10 %.
- **A4 Dan prije praznika** (Ariel 1990): long od zatvaranja dan prije zadnjeg trgovinskog dana prije NYSE praznika
  do zatvaranja tog dana. Praznik = radni dan bez kotacije u FRED-u, osim neplaniranih zatvaranja (11.–14. 9. 2001.,
  11. 6. 2004., 2. 1. 2007., 29.–30. 10. 2012., 5. 12. 2018., 9. 1. 2025.).
- **A5 Prijelaz mjeseca** (McConnell i Xu 2008): long od zatvaranja predzadnjeg trgovinskog dana u mjesecu do
  zatvaranja 3. trgovinskog dana idućeg mjeseca. Plato prozora (−1,+3), (−2,+3), (−2,+2), (−3,+3).
Prolaz (A1–A5): n ≥ 100, Ø neto > 0, jednostrani p < α, obje polovice > 0, bez 5 najboljih > 0, Ø iznad 95.
percentila kontrole (1000 × nasumični ulazi s istim trajanjima; A1–A3 samo u danima iznad SMA200), A1–A3 ulaz t+1
Ø > 0, plato ≥ 4/5 (A3, A5 ≥ 3/4), S&P 500 Ø > 0. Win > 70 % ili PF > 2 → ručna provjera. Informativno: preklapanje
s tradeovima kruga 81 (isti efekt povratka?).
**FX:**
- **A6 vrijednost valuta** (Asness, Moskowitz, Pedersen, JF 2013): mjesečno, 8 valuta prema USD (FRED kao krug 73);
  realni tečaj = tečaj × CPI strani / CPI US (CPI s 2 mjeseca kašnjenja; JPY isključen kad je CPI stariji od 12
  mjeseci); signal = −(5-godišnja promjena log realnog tečaja); težine po rangu, zbroj 0 (long jeftine, short skupe),
  povrat uključuje razliku kamata; volatilnosno skaliranje kao krug 73 (10 %). Trening do 2012-12, **test 2013-01 →
  2025-03** (kraj CPI podataka). Prolaz kao krug 73: test Ø > 0, p < α, Sharpe > 0,3, trening Ø > 0, ≥ 7/12 godina
  > 0, bez 5 najboljih > 0, Sharpe iznad 95. percentila 100 permutacija rangova.
Svaki prolaz → samo papirnato praćenje (NEPOTVRĐENO).

**Ishod (2026-12-09): prolazi samo A1, a on je 86 % isti tradeovi kao krug 81 → nema nove neovisne strategije.**
| Pravilo | NDX 2009–26 n / Ø neto / p | kontrola p95 | ulaz t+1 | plato | S&P 500 Ø | preklapanje s RSI(2) | |
|---|---|---|---|---|---|---|---|
| A1 Cumulative RSI | 160 / **+0,46 %** / **0,0016** | 0,36 % | +0,40 % | 5/5 > 0 | +0,27 % | **86 %** | PROLAZI |
| A2 Double 7s | 188 / +0,51 % / 0,0052 | 0,60 % ✗ | +0,50 % | 5/5 | +0,20 % | 70 % | pada (ispod kontrole) |
| A3 VIX stretch | 138 / +0,38 % / 0,024 ✗ | 0,36 % | +0,25 % | 4/4 | **−0,08 %** ✗ | 63 % | pada |
| A4 dan prije praznika | 160 / +0,12 % / 0,069 ✗ | 0,18 % ✗ | — | — | +0,16 % | 11 % | pada |
| A5 prijelaz mjeseca | 215 / +0,26 % / 0,058 ✗ | 0,43 % ✗ | — | 4/4 | +0,15 % | 32 % | pada |
| A6 vrijednost valuta | trening Sharpe 0,54 (p 0,0005) → test 2013–25 Sharpe 0,26, p 0,18 ✗ | perm p95 0,45 ✗ | | | | | pada |
- A1 ručna provjera (win 73 %): signal koristi samo zatvaranja t i t−1, ulaz t+1 i dalje +0,40 % → nema budućih
  podataka. Ali to je **isti efekt povratka** kao RSI(2) (86 % tradeova preklapa se s krugom 81), pa se ne dodaje
  kao zasebna strategija; RSI(2) praćenje ostaje jedino.
- A2 je bruto pozitivan, ali dulje drži poziciju (7,9 dana) pa nasumični ulazi u uzlaznom trendu daju gotovo isto
  (kontrola p95 0,60 %) — to je drift indeksa, ne prednost pravila.
- A6 (FX vrijednost) je radila do 2012., nakon objave Sharpe pao s 0,54 na 0,26 (nije značajno). Napomena:
  predregistracija kaže "8 valuta", a korišteno je svih 9 iz kruga 73 (uključen NOK), kao što piše "kao krug 73".

## Krug 83 — ICT, ORB, CRT i Markova strategija samo u danima RSI(2) biasa (predregistrirano 2026-12-09)
Povod: "probaj ICT, moju strategiju, ORB, CRT, sve iskombiniraj". Krugovi 68–80 pokazali su da ti ulazi sami nemaju
smjer (bruto ≈ 0). Jedini dnevni bias koji je prošao test na neovisnim podacima je RSI(2) na indeksima (krug 81).
Hipoteza: intradnevni long ulazi **samo dok je RSI(2) pozicija otvorena** imaju Ø > 0.
**R2 dan:** NY datum d za koji pravilo kruga 81 (FRED NASDAQ100 za US100, SP500 za US500; ulaz na zatvaranju signala)
drži poziciju: zatvaranje signala < d ≤ zatvaranje izlaza. Samo **long**. Podaci: HistData US500, US100 2022–2025,
troškovi `engine.costs`, cilj fiksno 2 R, 1 trade po tržištu i danu.
- **C1 ICT zoo** (krug 79: fvg, fvg_ce, ote, ob, breaker, unicorn, ifvg, turtle × london/ny_am/ny_pm/all + Silver
  Bullet; M5, M15, H1 = 99 modela) × filtri {R2, R2+crt_d, R2+crt_h4, R2+irl_h4, R2+judas, R2+smt_d} = 594.
- **C2 ORB** (krug 77: 5/15/30 min × break/candle/close5, stop suprotna strana, 2 R) × R2 = 9.
- **C3 Markova procedura** (krug 70 primarna: H4 IRL→ERL bias, zona, M5 CISD, killzone) × R2, cilj 1 R (izvorno) i
  2 R = 2.
K = 605. Uzorak je mali (≈ 120 R2 dana po indeksu), pa nema podjele na trening/test: **BH-FDR q 0,10 na svih 605**
(n ≥ 50, Ø > 0), zatim: obje polovice (2022–23, 2024–25) Ø > 0, bez 5 najboljih > 0, Ø iznad kontrole (nasumičan
smjer), Ø veći od iste konfiguracije u long smjeru **izvan** R2 dana (razlika, jednostrani p < 0,05), PF ≤ 2 i
win ≤ 70 % (inače ručna provjera). Prolaz = kandidat za papirnato praćenje, NEPOTVRĐENO (test na podacima 2022–25 koji
su već korišteni u 80 krugova je slab dokaz).

**Ishod (2026-12-09): PADA — 0 / 605 prolazi BH.** 82 konfiguracije imaju n ≥ 50 na R2 danima, 14 ih je Ø > 0,
nijedna značajna.
- Skupno (prvi long M15 ICT signal po danu): R2 dani **−0,27 R** (n 228, bruto vidi report) prema −0,58 R izvan R2
  (n 1823). RSI(2) bias **poboljšava** ICT ulaze (dani rastu), ali ne dovoljno da pokriju stop/troškove.
- C2 ORB na R2 danima: najbolji orb5 break +0,11 R (n 109, p 0,22) i orb5 close5 +0,10 R (p 0,24); ostali ≤ 0.
- C3 Markova procedura na R2 danima: 1 R −0,30 R, 2 R −0,16 R (n 42); izvan R2 −0,34 / −0,33 R.
- Najbolji C1: m5 breaker all R2+crt_h4 +0,18 R (n 70, p 0,12), m5 ifvg london R2 +0,11 R (n 205, p 0,15) — šum
  nakon korekcije za 605 testova.
- Zaključak: prednost je u samom dnevnom RSI(2) tradeu (ulaz na zatvaranju, izlaz iznad SMA5), ne u intradnevnim
  ICT/ORB/CRT ulazima; intradnevni ulaz s uskim stopom pretvara malu dnevnu prednost u gubitak troškova i stopova.
  Izlazi: `lab/output/combo83/{report,table}.json`.

## Krug 84 — 8 oblika volume profila s footprint potvrdom (@orderflowsimple) + ORB s TikTok videa + kombinacije (predregistrirano 2026-12-10)
Povod: 10 slika "8 Volume Profile Shapes & Entries with exact footprint confirmations" i 3 TikTok videa
(ORB 5/15/30/60 min s kontrolom nasumičnog ulaza; ORB 09:30–09:45; Kelly kriterij). Zahtjev: prvo svaku strategiju
samu, zatim kombinacije s ICT-om, Markovom strategijom, QT-om i biasima.
**Ograničenje podataka:** HistData FX/indeksi/zlato nemaju volumen (stupac = 0) → volume profil i footprint za
EURUSD, GBPUSD, XAUUSD, US500, US100 = **nema podataka**. Oblici se testiraju samo na BTCUSDT i ETHUSDT (Binance
1 min s pravim volumenom i taker-buy volumenom, `lab/output/orderflow44`, 2023-01 → 2026-11). Footprint je procjena:
delta 5-min svijeće = 2 × taker_buy − volumen (ne po cijenama unutar svijeće).

**A1. Profil (prethodni UTC dan):** 1-min svijeće, volumen svake raspoređen jednoliko po binovima između low i high,
60 binova na rasponu dana, izglađeno pomičnim prosjekom 3. POC = najveći bin; value area 70 % širenjem od POC-a
(VAH/VAL). Položaj = (cijena − low) / raspon. Oznake oblika (ne isključuju se):
- **D:** POC položaj 0,35–0,65 i nema drugog vrha (lokalni maksimum ≥ 50 % POC-a udaljen ≥ 0,25 raspona).
- **P:** POC ≥ 0,65 i donja polovica ≤ 35 % volumena. **b:** POC ≤ 0,35 i gornja polovica ≤ 35 % volumena.
- **B:** drugi vrh ≥ 50 % POC-a udaljen ≥ 0,25 raspona i najniži bin između njih ≤ 50 % manjeg vrha (srednji LVN).
- **Tanki I:** |close − open| ≥ 0,6 raspona i VA ≥ 0,6 raspona; smjer = predznak close − open.
- **Ravni vrh:** gornjih 10 % raspona ima ≥ 15 % volumena (ravno dno zrcalno).
- **Dijamant:** POC 0,4–0,6, VA ≤ 0,4 raspona, gornjih i donjih 20 % raspona svaki ≤ 10 % volumena.
- **Višak (excess) vrh:** rep od high-a do cijene gdje kumulativni volumen odozgo dosegne 2 % ≥ 0,15 raspona; baza
  repa = ta cijena (dno zrcalno).
LVN ispod = najniži izglađeni bin između low + 0,1 raspona i POC-a; LVN iznad zrcalno; mikro HVN za tanki I =
najveći bin u trećini raspona u smjeru trenda.

**A2. Footprint potvrde na 5-min svijećama tekućeg UTC dana** (dr = delta / volumen, cp = (close − low)/(high − low),
veliki = volumen ≥ 1,5 × prosjek prethodnih 288 svijeća):
- **apsorpcija long** na razini L: low ≤ L, close > L, dr ≤ −0,10, cp ≥ 0,5, veliki (zrcalno **zarobljeni short**:
  high ≥ L, close < L, dr ≥ +0,10, cp ≤ 0,5, veliki).
- **složeni kupci** (stacked): dr ≥ +0,25, cp ≥ 0,6, veliki (zrcalno prodavači).

**A3. Pravila (prema slikama; zrcalna strana uključena gdje je oblik simetričan):**
1. **D:** cijena probije ispod VAL-a, apsorpcija long na VAL → long, cilj POC (zrcalno VAH, zarobljeni short).
2. **P:** apsorpcija long na LVN-u ispod → long, cilj high prethodnog dana. 3. **b:** zarobljeni short na LVN-u
   iznad → short, cilj low prethodnog dana.
4. **B:** apsorpcija long na srednjem LVN-u → long, cilj gornji vrh (zrcalno zarobljeni short, cilj donji vrh).
5. **Tanki I:** u smjeru trenda: svijeća dotakne mikro HVN, zatvori s njegove strane trenda i ima složene kupce
   (prodavače) → ulaz, cilj 2 R.
6. **Ravni vrh:** složeni kupci i close > high prethodnog dana → long, cilj 2 R (ravno dno zrcalno).
7. **Dijamant:** 5-min close iznad VAH-a, kasnije apsorpcija long na VAH-u → long, cilj 2 R (zrcalno VAL).
8. **Višak:** zarobljeni short na bazi gornjeg repa → short, stop iznad max(high prethodnog dana, high svijeće),
   cilj POC (zrcalno donji rep, long).
Ulaz na otvaranju sljedeće 5-min svijeće, signali 00:05–22:00 UTC, prvi signal po pravilu, simbolu i danu. Stop =
ekstrem signalne svijeće (osim 8), najmanje 0,15 % cijene (uži se širi na 0,15 %). Strukturni cilj mora biti ≥ 1 R,
inače nema tradea. Izlaz na cilju, stopu (ako oboje u istoj 1-min svijeći: stop) ili zatvaranju 23:59 UTC. Trošak
0,18 % po krugu (kao krug 44). Informativno ista pravila **bez footprint uvjeta** (samo razina + smjer svijeće).
**Podjela kao krug 44:** IS 2023-01 → 2024-06, validacija 2024-07 → 2024-12, OOS 2025-01 → 2026-11.
**Prolaz pravila (K = 8, BTC+ETH spojeno):** IS Ø > 0, validacija Ø > 0, OOS n ≥ 30, Ø neto R > 0, p < 0,05/8,
bez 5 najboljih > 0, OOS Ø iznad 95. percentila kontrole nasumične strane (isti ulaz, zrcaljeni stop/cilj,
2000 permutacija). PF > 2 ili win > 70 % = ručna provjera.

**A4. ORB s videa 2 (točna replikacija):** US100 (HistData NSXUSD) 2022–2025, raspon prvih {5, 15, 30, 60} min od
09:30 NY; prvi proboj (stop nalog na rubu, gap → otvaranje svijeće) do 15:30, svijeća koja probije obje strane =
nema tradea; stop suprotna strana raspona; izlaz 15:59 zatvaranje; 1 trade dnevno; trošak `COSTS['US100']`.
Prolaz (K = 4): n ≥ 200, Ø neto R > 0, p < 0,05/4, 2022–23 i 2024–25 Ø > 0, bez 5 najboljih > 0, ukupni R iznad
95. percentila kontrole nasumične strane (video tvrdi 30 min +137 R vs nasumično +3 R na 7 godina NASDAQ-a).
US500 informativno. Napomena: ti podaci korišteni u krugovima 22/49/76/77 (slab dokaz).

**B. Kombinacije:** 16 baza (8 pravila A3 BTC+ETH, 4 ORB US100, 4 ORB US100→US500) × 37 filtara: bez filtra,
8 biasa u smjeru tradea i 28 parova (oba u smjeru). Biasi (poznati u trenutku signala): **sma20** (dnevni close vs
SMA20), **pdclose** (jučerašnja svijeća gore/dolje), **crt_d**, **crt_h4** (CRT krug 79), **irl_h4**, **irl_d**
(Markov IRL→ERL bias, `ict70.Htf` "marko"), **qt** (Quarterly Theory: signal u Q2 ili Q3 dana, 00:00–12:00 NY;
smjer se ne traži), **ict_fvg** (5-min FVG u smjeru tradea u zadnjih 6 svijeća uključujući signalnu). K = 592.
Odabir: trening (kripto IS, indeksi 2022–23) n ≥ 30, Ø > 0, BH-FDR q 0,10 → validacija Ø > 0, p < 0,05 → test
n ≥ 30, Ø > 0, p < 0,05/k, bez 5 najboljih > 0. Prolaz = kandidat za papirnato praćenje, NEPOTVRĐENO.

**C. Kelly (video 3, informativno, nije test):** f* = (b·p − q)/b iz backtest tradeova RSI(2) NDX (krug 81) i
kripto trenda (krug 51 ako postoji popis tradeova); prikaz punog, ½ i ¼ Kellyja.

**Ishod kruga 84 (2026-12-10): A3 0 / 8 oblika prolazi, A4 ORB 0 / 4 prolazi (5 min i 60 min blizu), B 0 / 592.**

A3 — oblici volume profila na BTC+ETH (s footprint potvrdom; Ø neto R, trošak 0,18 %):

| oblik | IS | validacija | OOS 2025–26 | sve: n / Ø / bruto | bez footprinta (sve) |
|---|---|---|---|---|---|
| D (VAL/VAH fade → POC) | −0,65 | −0,71 | −1,22 (n 75) | 152 / −0,94 / −0,09 | 551 / −0,99 / −0,04 |
| P (LVN long → high) | −0,20 | −0,07 (n 2) | −1,46 (n 28) | 50 / −0,90 / −0,25 | 157 / −0,68 / +0,09 |
| b (LVN short → low) | −1,25 | n 1 | −1,00 (n 14) | 26 / −1,14 / −0,27 | 139 / −0,90 / −0,07 |
| B (srednji LVN) | −1,02 | −1,45 | −0,71 (n 157) | 263 / −0,88 / −0,06 | 1148 / −0,92 / −0,06 |
| Tanki I (mikro HVN + složeni) | −0,43 | +0,20 | −0,46 (n 47) | 78 / −0,33 / +0,23 | 234 / −0,73 / +0,12 |
| Ravni vrh/dno (proboj) | −0,75 (n 6) | n 2 | +0,06 (n 11) | 19 / −0,34 / +0,03 | 24 / −0,41 / +0,07 |
| Dijamant (VAH retest) | −1,13 | −0,19 | −0,62 (n 17) | 47 / −0,84 / +0,09 | 229 / −1,05 / −0,05 |
| Višak (rep) | −0,75 | +0,91 (n 4) | −1,00 (n 17) | 45 / −0,69 / −0,21 | 121 / −0,42 / +0,01 |

- Bruto (prije troškova) svi su oko nule (−0,27 … +0,23 R). Footprint potvrda (delta iz taker-buy) ne mijenja to
  bitno. Stop iza signalne 5-min svijeće je uzak (često 0,15–0,3 % cijene), pa trošak od 0,18 % pojede 0,6–1,2 R po
  tradeu. Isti zaključak kao krug 44: pravi order flow na kripto nema smjer koji pokriva troškove.
- Win 4–57 %, PF < 1 svugdje; nijedna sumnja na bug (PF > 2 / win > 70 %).

A4 — ORB s videa 2 na US100 2022–2025 (izlaz na zatvaranju, stop suprotna strana):

| ORB | n | Ø neto R | p | 2022–23 | 2024–25 | ukupno R | kontrola p95 | bez 5 najboljih |
|---|---|---|---|---|---|---|---|---|
| 5 min | 882 | +0,25 | 0,032 | +0,38 | +0,14 | +217 | +185 | +0,07 |
| 15 min | 882 | +0,14 | 0,061 | +0,24 | +0,06 | +120 | +136 | — |
| 30 min | 880 | +0,08 | 0,12 | +0,16 | +0,01 | +68 | +146 | — |
| 60 min | 857 | +0,11 | 0,027 | +0,17 | +0,06 | +91 | +82 | +0,05 |

- **Ne prolazi** (prag p < 0,0125). 5 min i 60 min pobjeđuju kontrolu nasumične strane i pozitivni su u obje
  polovice, ali p 0,03. Rezultat nose rijetki veliki dobitnici: kod 5-min ORB-a win je 21 %, 15 tradeova od 389 u
  2022–23 je > 10 R (najveći +40 R). S ograničenjem cilja na 10 R (krug 77) isti ulaz daje +0,09 R / 0,01 R.
  Po godinama 5 min: +0,39 / +0,36 / +0,16 / +0,12 R, dakle slabi. Tvrdnja videa (5 min +154 R prema nasumično
  +75 R) približno se reproducira po smjeru, ne po značajnosti.
- US500 isti ORB: −0,03 … +0,01 R (2024–25 negativno) → ne prenosi se.
- Ručna provjera: ulazi 95 % u 09:35–10:00, nema gledanja unaprijed (fill na rubu raspona ili otvaranju svijeće,
  izlaz na zatvaranju 15:59).

B — kombinacije (592): 212 pozitivnih na treningu (n ≥ 30), **0 prolazi BH-FDR**, 0 do validacije/testa.
Najbolje na treningu su ORB 60/30 min US100 + Markov irl_h4 ili sma20 (trening +0,46 … +0,75 R, p 0,001–0,007),
ali validacija 2024 ≈ 0 (+0,01 … +0,06) i test 2025 negativan (−0,11 … −0,27 R). Volume-profil oblici s biasima:
nijedan nema Ø > 0 s n ≥ 30 na treningu uz značajnost.

C — Kelly (informativno): RSI(2) NDX 2009–2026, n 159, win 68 %, b = prosj. dobitak / prosj. gubitak 0,87 →
f* = 0,31 (puni), ½ = 0,16, ¼ = 0,08 udjela kapitala izloženog prosječnom gubitku. Procjena iz backtesta je
precijenjena (najgori trade −8,2 %, mali n); puni Kelly nije razuman. Kripto trend (krug 51): popis tradeova nije
spremljen → nema podataka.
Izlazi: `lab/output/vp84/{report,table}.json`, `vp_trades.pkl`.

### Krug 84 — papirnato praćenje ORB 5 min US100 (predregistrirano 2026-12-10, prije prvog signala)
Na zahtjev korisnika, iako backtest **nije prošao** (p 0,03 > 0,0125) → NEPOTVRĐENO. Pravilo bez ikakve promjene
(`lab/vp84.py` orb_trades, L = 5; test `tests/test_orb5_paper.py` provjerava iste tradeove kao lab).
Servis `app/services/orb5_paper.py`, radnik svake 2 min pon–pet 13–22 UTC, push na ulazu i zatvaranju, bez naloga.
Podaci: US100 M1 s MT5 DEMO mosta (samo čitanje), inače živi 1m izvor; DEMO podaci se ne koriste; trošak
`COSTS['US100']`. Početak: dani od **2026-12-11**. Kriteriji (ne mijenjaju se): na 100 zatvorenih tradeova Ø neto
R ≤ 0 → **pad** (gasi se); prolaz tek na ≥ 250 tradeova uz Ø > 0 i p < 0,05; između → nejasno. Zbog niskog win-a
(≈ 21 %) i rijetkih velikih dobitaka očekuje se da odluka traje > 1 godinu.

## Krug 85 — ICT "3-6-9" vremenski model na NQ (TikTok ICT4F), predregistrirano 2026-12-10
Video (prijepis + sličice): NY jutro 07:20–10:45 podijeljeno u 3 ciklusa (07:20–08:25, 08:25–09:29, 09:29–10:45);
"vremenski Fibonacci" 0,315 / 0,63 / 0,81 → 0,63 ≈ 09:29. Kontekst: cijena ispod otvaranja 00:00 i/ili 08:22 =
diskont (iznad = premium); to nije ulaz. Ulaz: sweep relevantnog prethodnog low-a (high-a), **SMT NQ vs ES između
09:27 i 09:33** (NQ niži low, ES viši low), zatim CISD ili povlačenje u OB/FVG; cilj BSL (SSL). Brojke uspjeha nisu
navedene.
**Podaci:** HistData M1 US100 (NSXUSD) = NQ, US500 (SPXUSD) = ES, 2022–2025, trošak `COSTS['US100']`. Ti su podaci
korišteni u 80+ krugova → slab dokaz; prolaz = samo kandidat za papirnato praćenje (NEPOTVRĐENO).
**Pravila (long; short zrcalno):** prethodni low = najniži low US100 u ciklusu 2 do 09:26 (08:25–09:26); isto za
US500. Sweep + SMT: u 09:27–09:33 US100 low < svoj prethodni low, a US500 low ≥ svoj prethodni low (oba uvjeta u
prozoru). Kontekst u 09:26 (zatvaranje): **oba** = ispod otvaranja 00:00 i 08:22 (short: iznad oba), **jedan** = ispod
barem jednog, **bez** = bez konteksta. Potvrda (od svijeće sweepa do 10:30):
- **CISD:** prvo M1 zatvaranje iznad otvaranja zadnje medvjeđe svijeće prije najnižeg low-a od 09:27; ulaz na
  otvaranju sljedeće svijeće.
- **FVG:** prva bikovska M1 FVG (low[k] > high[k−2]) nakon najnižeg low-a; ulaz limitom na vrhu FVG-a ako se cijena
  vrati do 10:30 (ne na svijeći koja ju je stvorila).
Stop = najniži low od 09:27 do ulaza. Cilj: **BSL** = najviši high US100 u ciklusu 2 (mora biti ≥ 1 R, inače nema
tradea) ili **2 R**. Izlaz na cilju, stopu (oboje u istoj svijeći: stop) ili zatvaranju 10:45. Jedan trade dnevno
(prvi signal). Mreža 3 konteksta × 2 potvrde × 2 cilja = 12.
**Primarna (vjerno videu):** kontekst oba + CISD + BSL. Prolaz: n ≥ 50, Ø neto R > 0, p < 0,05, 2022–23 i 2024–25
Ø > 0, bez 5 najboljih > 0, Ø iznad 95. percentila kontrole nasumične strane (isti ulaz, zrcaljeni stop/cilj).
Ostalih 11: isto uz p < 0,05/12. PF > 2 ili win > 70 % = ručna provjera. Informativno: isti signali bez SMT
uvjeta (samo sweep) i US500 kao glavno tržište (NQ kao par).

**Ishod kruga 85 (2026-12-10): PADA — 0 / 12, primarna −0,18 R.**
- SMT sweep u 09:27–09:33 dogodio se 149 dana od ~1000 (2022–2025, US100 vs US500).
- **Primarna** (kontekst oba + CISD + BSL): n 45, **−0,18 R**, win 29 %, PF 0,80; 2022–23 +0,03, 2024–25 −0,34;
  bruto +0,06 R; kontrola nasumične strane p95 +0,52 (mali n). Ne zadovoljava ni n ≥ 50.
- Ostalih 11: sve Ø < 0 (−0,04 … −0,34 R); najbolja "oba + FVG + BSL" −0,04 R (n 39). Diskont/premium kontekst
  ne pomaže dosljedno (oba −0,04 … −0,20; jedan −0,24 … −0,29; bez −0,20 … −0,34).
- Bez SMT uvjeta (samo sweep): CISD + BSL n 288, −0,01 R, bez 5 najboljih −0,20 → SMT ne dodaje prednost.
- US500 kao glavno tržište: −0,42 … −1,10 R.
- Zaključak: kao i krugovi 64–79 (Silver Bullet, SMT, CISD, CBDR), vremenski prozor + sweep + SMT nema smjer na
  ovim podacima; bruto ≈ 0, troškovi i uski stop daju gubitak. Izlaz: `lab/output/ict369_85/report.json`.

## Krug 86 — ICT repozitoriji s GitHub teme "ict-concepts" (predregistrirano 2026-12-10)
Tema ima 9 repozitorija: 5 su indikatori za crtanje ili ploča (FVG-OB indikator, Quarterly Theory ploča, HTF Po3,
NWOG/NDOG, prvi FVG) → nema pravila za test. Ostala 4 (samo README pročitan, kod se ne pokreće, pravila prenesena
ručno):
- **S2 prashanthaitha24/nq-strategy-b-bot** (tvrdi: 1 MNQ 2023-01 → 2026-05, 432 tradea, win 53,5 %, PF ≈ 2,3,
  13/14 kvartala u plusu; troškovi nenavedeni; varijante birane na istim podacima). **Primarni test.**
- **S1 foeed/FvgGold-EA** (XAUUSD M15; tvrdi +48,7 % u 6 mj. 2026, win 45 %, 64 tradea; "optimizirani" parametri).
- S3 nq-atb-bot-archived: autor ga je ugasio (PF 1,20), ORB ulazi već testirani u krugovima 22/49/76/77/84 → ne testira se.
- S4 ShiTmoZ/Auto-trade: autorova vlastita sirova pravila PF 1,04 (+0,026 R), prednost tvrdi samo MLP filtar s
  njegovim težinama (tuđi model se ne pokreće) → ne testira se.

**S2 pravila (US100 = HistData NSXUSD, NY vrijeme, 2022–2025):** 15-min bikovski FVG (low[k] > high[k−2]) aktivan
dok 15-min zatvaranje ne padne ispod njegova dna, star najviše 3 dana; 5-min bikovski FVG isto, star najviše 1 dan,
nastao prije signalne svijeće; 5-min FVG unutar 15-min FVG-a (dno5 ≥ dno15, vrh5 ≤ vrh15 + 5 bodova). Signal:
5-min svijeća s početkom 09:30–11:55 čiji low ≤ vrh 5-min FVG-a i close > vrh. Ulaz na otvaranju sljedeće 5-min
svijeće, stop = dno 5-min FVG-a − 2 boda, cilj 2 R, izlaz najkasnije zatvaranje 15:44 (M1). Samo long, jedna
pozicija istodobno, najviše 2 tradea dnevno. Trošak `COSTS['US100']`; informativno i trošak 1 bod (MNQ futures).
Prolaz: n ≥ 100, Ø neto R > 0, p < 0,025 (2 testa), 2022–23 i 2024–25 Ø > 0, bez 5 najboljih > 0, Ø iznad
95. percentila kontrole nasumičnog vremena (isti dan, nasumična 5-min svijeća 09:35–12:00, long, isti rizik, 2 R,
isti izlaz; 500 permutacija). PF > 2 ili win > 70 % = ručna provjera.

**S1 pravila (XAUUSD M15, GMT, 2022–2025; skor 0–100 iz EA-a nije reproduciran — aproksimacija):** bikovski
M15 FVG nastao u killzoni (07:00–10:00 ili 12:00–16:00 GMT) dok je H1 EMA50 > EMA200 → buy limit dno + 1,5,
stop dno − 3,0, cilj 1,5 R; nalog vrijedi do kraja te killzone; break-even kad cijena ode + 0,5 × ATR14 (M15);
izlaz najkasnije 21:00 GMT; short zrcalno; jedna pozicija istodobno. Trošak `COSTS['XAUUSD']`. Prolaz: isti
kriteriji kao S2 (n ≥ 100, p < 0,025, polovice, bez 5 najboljih), kontrola nasumične strane (zrcaljeni stop/cilj).

**Ishod kruga 86 (2026-12-10): PADA — S2 i S1 ne prolaze.**
- **S2 NQ strategija B (US100 2022–2025):** n 888, **−0,27 R** neto, win 33 %, PF 0,68; bruto −0,03 R (prije
  troškova nula); s troškom futuresa 1 bod −0,11 R. Svaka godina negativna (−0,31 / −0,28 / −0,25 / −0,23 R).
  Kontrola nasumičnog vremena p95 −0,18 R → pravilo je lošije od nasumičnog long ulaza s istim stopom. Medijan
  stopa 18 bodova. Informativno: 1 trade dnevno n 577, −0,24 R (bruto 0,00); samo 2023–25 (autorovo razdoblje)
  n 705, −0,25 R. Autorova tvrdnja (win 53,5 %, PF 2,3) se ne reproducira: mi imamo win 33 % uz cilj 2 R, što
  odgovara nuli prije troškova. Razlike mogu biti u definicijama (aktivnost FVG-a, MNQ vs CFD podaci), ali ne mogu
  objasniti razliku od PF 0,7 do 2,3; autorovi brojevi nemaju troškove ni test izvan uzorka (varijante birane na
  istim podacima) i sam README ima dvije različite neto brojke.
- **S1 FvgGold (XAUUSD 2022–2025, aproksimacija bez EA skora):** n 1569, **−0,07 R**, win 19 % (break-even pretvara
  mnoge u ≈ 0 − trošak), PF 0,79; bruto +0,05 R; 2022–23 −0,16, 2024–25 +0,01 (2025 +0,03). Ne prolazi.
- Zaključak: kao krugovi 64–79 i 85 — FVG/IFVG retest ulazi nemaju smjer; troškovi i uski stop daju gubitak.
  Izlazi: `lab/output/ictgh86/{report.json,s2_trades.csv}`.

## Krug 87 — islero/ICT-NT Turtle Soup (NautilusTrader, ES), predregistrirano 2026-12-10
Autor: ESZ5 2025-01-01 → 2025-10-20, 79 pozicija, win 35,4 %, PF 1,34, +13,5 %, Sharpe 1,87; komisije 0, bez
slippagea, jedno razdoblje. Pravila ručno prenesena iz koda (`strategies/turtle_soup/turtle_soup_strategy.py` +
`notebooks/turtle_soup_strategy_backtest.ipynb`), kod se ne pokreće. Aktivna pravila: liquidity pool, SMA filtar,
TurtleSoupMultiTF, reuse, ulaz; izlazi (SMA exit, trailing, BE, partial) **nisu** uključeni u autorovoj strategiji.
**Pravila (US500 = HistData SPXUSD ≈ ES, UTC dani, 2022–2025):**
- Bazeni za dan d: gornji = najviši high dnevnih svijeća d−3…d−1, donji = najniži low (extremums 1, prozor 3).
- Okidač na zatvaranju svake 1H, 15M i 5M svijeće (tim redom kad se zatvaraju istodobno), zadnje 4 svijeće tog TF-a
  (najnovija prva): **short** ako najnovija close < gornji bazen, neka od 3 prethodne ima close > bazen, a ona ili
  starija ima open < bazen (zrcalno long na donjem bazenu). Prvo gornji, zatim donji.
- Stop short = max(high zadnje 4 svijeće okidnog TF-a, high zadnje 4 svijeće 1H) + 4 boda (long zrcalno).
- Filtar: zadnje dnevno zatvaranje > SMA75 dnevnih → samo long; inače samo short.
- Reuse (tumačenje): bazen se ne koristi ako je neka završena 1H svijeća od početka dana d, prije prozora od 4
  svijeće okidača, **zatvorila** iza bazena.
- Najviše 3 pokušaja po bazenu po danu; nema novog ulaza dok je pozicija otvorena (netting).
- Ulaz na zatvaranju okidne svijeće, cilj 2 R, izlaz samo na stopu ili cilju (može trajati danima; stop prvi kad su
  oba u istoj M1 svijeći). Trošak `COSTS['US500']`; informativno trošak 0 (kao autor).
**Prolaz:** n ≥ 100, Ø neto R > 0, p < 0,05, 2022–23 i 2024–25 Ø > 0, bez 5 najboljih > 0, Ø iznad 95. percentila
kontrole nasumične strane (zrcaljeni stop/cilj). Informativno: 2025-01 → 2025-10 (autorovo razdoblje), US100.

**Ishod kruga 87 (2026-12-10): PADA.**
- **US500 2022–2025:** n 201, **−0,01 R** neto, win 36 %, PF 0,98; bez troškova +0,08 R (p 0,23); 2022–23
  −0,005, 2024–25 −0,02; po godinama −0,05 / +0,02 / +0,18 / −0,22 R; kontrola nasumične strane p95 +0,14 →
  pravilo nije bolje od slučajnog smjera. Po TF-u: 5 min +0,11 R (n 103, p 0,22), 15 min −0,20, 1H −0,09.
- **Autorovo razdoblje 2025-01 → 2025-10:** n 30 (autor 79), −0,17 R; bez troškova −0,10 R. Autorov rezultat
  (PF 1,34) se ne reproducira; razlika u broju tradeova dolazi od ES futures podataka i tumačenja reuse/retry
  pravila, ali smjer je isti kao drugdje: bez prednosti.
- **US100 (informativno):** n 232, −0,17 R; bez troškova −0,08 R.
- Medijan trajanja 4,7 h (US500). Zaključak: Turtle Soup na dnevnim bazenima likvidnosti s SMA75 filtrom ≈ 0 prije
  troškova, kao krugovi 66/68/78/79. Izlazi: `lab/output/tsoup87/`.

## Krug 88 — objavljeni intradnevni momentum na indeksima: Zarattini, Aziz i Barbon 2024 + Gao i sur. 2018 (predregistrirano 2026-12-10)
Povod: korisnik traži strategiju koja radi; odabrana su dva objavljena pravila s najjačim dokazima koja nisu testirana.
- **Z — "Beat the Market: An Effective Intraday Momentum Strategy for SPY"** (SSRN 4824172, svibanj 2024; autori:
  2007–2024 neto Sharpe 1,33). Pravila: σ(t) = prosjek |close(t)/open(09:30) − 1| u istoj minuti dana zadnjih 14
  dana; gornja granica = max(open, jučerašnji close 16:00) × (1 + σ(t)), donja = min(open, jučerašnji close) ×
  (1 − σ(t)). Provjera u HH:00 i HH:30 od 10:00 do 15:30 (zatvaranje M1 svijeće te minute): close > gornja → long,
  < donja → short (okret ako se prijeđe suprotna). Trailing stop provjeren u istim točkama: long izlazi ako close
  < max(gornja, VWAP), short ako > min(donja, VWAP). **VWAP = prosjek tipične cijene od 09:30 (TWAP; HistData nema
  volumen)**. Sve se zatvara na zatvaranju 15:59. Izloženost 1× (bez ciljanja volatilnosti). Trošak po ulazu/izlazu
  pola `COSTS[...]` round trip u bodovima.
- **G — Gao, Han, Li i Zhou (JFE 2018) intradnevni momentum:** r1 = close(10:00) / jučerašnji close 16:00 − 1;
  ulaz u 15:30 u smjeru predznaka r1, izlaz na zatvaranju 15:59. Trošak round trip.
**Podaci:** HistData US500 (SPXUSD ≈ SPY) primarno, US100 (NSXUSD ≈ QQQ, autori ga također koriste) informativno,
2022–2025 (NY vrijeme). **Mjerna jedinica:** dnevni neto prinos u % cijene pri 1× izloženosti.
**Prolaz (svaki, K = 2 → α 0,025):** na US500 Ø dnevni neto prinos (dani s pozicijom) > 0, p < 0,025, godišnji
Sharpe > 0,5, 2022–23 i 2024–25 Ø > 0, **Z nakon objave (2024-06 → 2025-12) Ø > 0**, bez 5 najboljih dana > 0,
Ø iznad 95. percentila kontrole nasumične strane (isti ulazi/izlazi, nasumičan smjer, 1000 permutacija). PF > 2 ili
win > 70 % = ručna provjera. Prolaz → papirnato praćenje (NEPOTVRĐENO).

**Ishod kruga 88 (2026-12-10): ne prolazi ni Z ni G — ali Z ima bruto efekt kao u radu.**

| | dana s tradeom | Ø neto/dan | p | Sharpe neto | Ø bruto/dan | Sharpe bruto | 2022 / 23 / 24 / 25 (Σ neto %) | nakon objave neto |
|---|---|---|---|---|---|---|---|---|
| **Z US500** | 536 | +0,009 % | 0,35 | 0,21 | +0,044 % | **1,01** (p 0,03) | +10,9 / −1,1 / +2,8 / −7,6 | −0,019 % |
| Z US100 (info) | 534 | +0,047 % | 0,066 | 0,82 | +0,075 % | **1,31** (p 0,008) | +19,6 / −1,2 / +12,6 / −6,1 | +0,016 % |
| G US500 | 882 | −0,014 % | 0,96 | −0,92 | +0,008 % | 0,50 | −3,9 / +1,0 / −7,9 / −2,0 | −0,014 % |
| G US100 (info) | 880 | −0,014 % | 0,92 | −0,75 | +0,004 % | 0,21 | | |

- Z: 1,5–1,6 tradea po danu s tradeom; CFD trošak (US500 1,1 boda, US100 3 boda po krugu) pojede 80 % (US500)
  odnosno 37 % (US100) bruto prednosti. Bruto Sharpe 1,0–1,3 odgovara radu (1,33 na SPY 2007–2024, uz trošak
  ≈ 0,002 % po strani na ETF-u). Godina 2025 negativna na oba tržišta; nakon objave US500 neto < 0.
- G (prvih pola sata → zadnjih pola sata): bez prednosti i bruto (Sharpe 0,2–0,5), neto negativno.
- Zaključak: Z je jedini intradnevni efekt u 88 krugova čiji se **bruto** rezultat ponavlja na neovisnim podacima
  (2022–25, autori su koristili 2007–2024 SPY). Neto ovisi o trošku: s CFD troškom ne prolazi.

## Krug 89 — Zarattini "noise area" intradnevni momentum na kriptu (BTC, ETH), predregistrirano 2026-12-10
Povod: krug 88 — bruto efekt na indeksima se ponavlja, troškovi CFD-a ga pojedu. Neovisna provjera mehanizma na
drugom tržištu s pravim podacima: Binance BTCUSDT, ETHUSDT 1 min, 2023-01 → 2026-11 (`lab/output/orderflow44`).
Sesija = UTC dan (open = 00:00, "jučerašnji close" = 23:59 prethodnog dana); σ(t) iz zadnjih 14 dana u istoj minuti;
granice i VWAP stop kao krug 88, ali **VWAP pravi** (volumen postoji). Provjere: **Z30** svakih 30 min od 00:30
do 23:30; **Z60** svaki sat od 01:00 do 23:00. Zatvaranje na 23:59. Trošak 0,18 % po krugu (pola po strani),
izloženost 1×. BTC+ETH spojeno (Ø dnevnog prinosa po simbolu-danu). K = 2 → α 0,025.
Prolaz: Ø dnevni neto prinos (dani s tradeom) > 0, p < 0,025, godišnji Sharpe > 0,5 (svi dani), 2023–24 i 2025–26
Ø > 0, oba simbola Ø > 0, bez 5 najboljih dana > 0, Ø iznad 95. percentila kontrole nasumične strane.
Prolaz → papirnato praćenje (NEPOTVRĐENO).

**Ishod kruga 89 (2026-12-10): PADA.** Z30: 2558 simbol-dana s tradeom, 3,6 tradea/dan, **neto −0,58 %/dan**
(bruto +0,073 %/dan, p 0,04, Sharpe bruto 0,52). Z60: 2,5 tradea/dan, neto −0,37 %/dan (bruto +0,081 %, p 0,03,
Sharpe 0,57). Svaka godina i oba simbola negativni neto. Mehanizam (bruto momentum izvan "noise area") postoji i
na kriptu, ali je malen u odnosu na trošak od 0,18 % po krugu. Zaključak krugova 88–89: intradnevni momentum ima
stvaran bruto efekt, ali ga isplativim čini samo trošak blizu ETF/futures razine (≈ 0,005 % po strani).

## Krug 90 — presječni kripto momentum, tjedni rebalans, svemir bez preživljavanja (predregistrirano 2026-12-10)
Povod: krugovi 84–89 — intradnevne prednosti pojede trošak; treba mali promet. Izvor: Liu, Tsyvinski i Wu,
"Common Risk Factors in Cryptocurrency", Journal of Finance 2022 (momentum 1–4 tjedna); Fieberg i sur. JFQA 2025
(CTREND) samo kao motivacija — njegova ML konstrukcija se ne kopira. Krug 23 testirao je presječni momentum na
preživjelim coinovima; ovdje je svemir **bez pristranosti preživljavanja** iz kruga 51 (715 Binance USDT spot parova,
192 ugašena; svaki dan top 50 po prosjeku dnevnog prometa u USDT zadnjih 30 dana, ≥ 120 dana povijesti).
- Rebalans svake nedjelje na dnevnom zatvaranju (UTC); signal = povrat zadnjih L dana, **L ∈ {7, 14, 21, 28}** (K = 4).
- Portfelj: **long** top 20 % (10 coinova) jednako ponderirano, drži se tjedan close → close. Shortova nema (spot).
  Ugašeni coin: zatvara se na zadnjoj cijeni, ostatak tjedna gotovina.
- Trošak: 0,09 % po strani na stvarni promet (zbroj |Δ težine|).
- Mjerilo: jednako ponderirani cijeli svemir (top 50), bruto, isti tjedni rebalans. **Višak** = neto portfelj − mjerilo.
- Periodi: trening 2018–2021, validacija 2022–2023, **test 2024-01 → 2026-11** (nakon objave LTW 2022).
- Kontrola: 200 nasumičnih portfelja od 10 coinova iz istog svemira svaki tjedan, isti trošak.
- Informativno (ne odlučuje): bottom 20 %, long–short razlika, varijanta s filtrom (drži samo kad je mjerilo iznad
  svojeg 20-tjednog prosjeka).
**Prolaz za L** (sve): Ø tjedni višak > 0 na cijelom uzorku, BH-FDR p < 0,05 preko K = 4 (jednostrani t-test na
tjedni višak); Ø višak > 0 u treningu, validaciji i testu zasebno; bez 5 najboljih tjedana Ø višak > 0; ukupni neto
apsolutni prinos portfelja > 0 i u cijelom uzorku i u testu; Ø višak iznad 95. percentila kontrole.
Prolaz → papirnato praćenje (NEPOTVRĐENO). Pad → objavljuje se negativan rezultat.

## Krug 91 — prijelaz mjeseca i dan prije praznika na 40 godina NASDAQ-100, nakon objave (predregistrirano 2026-12-10)
Povod: krug 47 H4 (prijelaz mjeseca) bio je bruto +0,14 %/trade, ali n = 82 (2022–25) — premalo za ikakav zaključak.
Mali promet (12–21 trade godišnje) pa trošak ne dominira. Podaci: FRED NASDAQ100 dnevno 1986 → 2026-12 (neovisno o
potrošenom HistData), SP500 i DJIA 2016-12 → 2026-12 za replikaciju. Trošak kao krug 81: 0,03 % po krugu + swap
0,02 % po kalendarskoj noći (CFD long, konzervativno). Dani trgovanja = dani s vrijednošću u FRED-u.
- **T (prijelaz mjeseca)** — Lakonishok i Smidt 1988, McConnell i Xu 2008: long na zatvaranju predzadnjeg dana
  trgovanja u mjesecu (dan −2), izlaz na zatvaranju 3. dana trgovanja idućeg mjeseca (dani −1 … +3).
- **H (dan prije praznika)** — Ariel 1990: long na zatvaranju dana prije "pred-blagdanskog" dana, izlaz na zatvaranju
  pred-blagdanskog dana. Pred-blagdanski dan = dan trgovanja nakon kojeg slijedi radni dan (pon–pet) bez trgovanja.
- Glavni period **2009-01 → 2026-12** (nakon objave obaju radova). 1986–2008 samo informativno. K = 2 → **α = 0,025**.
- Kontrola: 1000 × nasumični ulazi u istom periodu s istim trajanjem i brojem tradeova.
**Prolaz (za T i H zasebno):** n ≥ 100, Ø neto > 0, jednostrani p < α, obje polovice glavnog perioda Ø neto > 0, bez 5
najboljih > 0, Ø iznad 95. percentila kontrole, replikacija SP500 2016–26 Ø neto > 0. Win > 70 % ili PF > 2 → ručna
provjera. Prolaz → papirnato praćenje (signal + push, NEPOTVRĐENO). Informativno, nije financijski savjet.

**Ishod kruga 91 (2026-12-10): T i H PADAJU.**
| | n | Ø neto | p | win | PF | polovice | bez top 5 | kontrola Ø / p95 | SPX 2016+ |
|---|---|---|---|---|---|---|---|---|---|
| T NDX 2009+ | 215 | **+0,26 %** | 0,058 | 55 % | 1,33 | +0,21 / +0,31 | +0,12 | +0,16 / 0,46 | +0,15 % (p 0,20) |
| T NDX 1986–2008 (info) | 276 | +0,52 % | 0,009 | 58 % | 1,46 | +0,79 / +0,25 | +0,35 | +0,07 / 0,43 | |
| H NDX 2009+ | 165 | +0,09 % | 0,14 | 60 % | 1,27 | +0,05 / +0,13 | +0,01 | +0,02 / 0,19 | +0,10 % (p 0,11) |
| H NDX 1986–2008 (info) | 194 | +0,07 % | 0,29 | 54 % | 1,13 | | −0,08 | | |
- T: pozitivan neto u obje polovice, ali p 0,058 > 0,025 i Ø je ispod 95. percentila nasumičnih 4-dnevnih ulaza
  (velik dio je običan drift NASDAQ-a). Prije objave efekt je bio dvostruko veći (+0,52 %) — tipično slabljenje
  nakon objave (McLean i Pontiff 2016). Godine 2014–16 i 2021–22 negativne.
- H: malen (+0,09 %), neznačajan, prije objave još slabiji.

## Krug 92 — Connorsov RSI(2) na neovisnom tržištu: Nikkei 225 (predregistrirano 2026-12-10)
Povod: RSI(2) iz kruga 81 jedino je indeksno pravilo koje je prošlo, ali samo na američkim indeksima (NDX, SPX,
međusobno korelirani). Neovisna replikacija na **tržištu koje lab još nije vidio**: FRED NIKKEI225 dnevno
(1949 → 2026-12), skinut 2026-12-10. Pravilo, trošak (0,03 % po krugu + 0,02 % swap po kalendarskoj noći) i kriteriji
**identični** krugu 81 P1 (`lab.rsi81.evaluate`): long kad je zatvaranje > SMA200 i RSI(2) < 10, izlaz na prvom
zatvaranju > SMA5; glavni period **2009-01 → 2026-12**; n ≥ 100, Ø neto > 0, jednostrani p < 0,0125, obje polovice > 0,
bez 5 najboljih > 0, Ø iznad 95. percentila kontrole, ulaz t+1 Ø > 0, plato praga 5/10/15/20/25 ≥ 4 od 5 > 0.
Informativno: Nikkei 1986–2008 (prije objave), NASDAQ Composite 2009+ (nije neovisan o NDX).
Prolaz → JP225 se dodaje u papirnati RSI(2) bot (NEPOTVRĐENO). Pad → objavljuje se, RSI(2) ostaje samo na SAD indeksima.

**Ishod kruga 92 (2026-12-10): Nikkei PADA — RSI(2) se ne prenosi na japanski indeks.**
| | n | Ø neto | p | win | PF | polovice | kontrola p95 | t+1 | plato 5/10/15/20/25 |
|---|---|---|---|---|---|---|---|---|---|
| Nikkei 2009+ | 125 | +0,27 % | 0,11 | 67 % | 1,34 | **−0,02** / +0,56 | 0,33 | +0,16 | +0,43/+0,27/+0,13/+0,06/+0,08 |
| Nikkei 1986–2008 (info) | 130 | −0,09 % | 0,67 | 65 % | 0,89 | −0,08 / −0,10 | 0,31 | +0,17 | sve < 0 |
| NASDAQ Composite 2009+ (info, nije neovisan) | 150 | +0,56 % | 0,00004 | 75 % | 2,35 | +0,51 / +0,61 | 0,33 | +0,49 | sve > 0 |
- Pad: p 0,11, prva polovica negativna, Ø ispod 95. percentila kontrole. Prije objave na Nikkeiju negativno.
- Posljedica za krug 81: prednost RSI(2) postoji na američkim indeksima (NDX, SPX, NASDAQ Composite), ali **ne na
  neovisnom tržištu**. To slabi tumačenje "općeg" efekta; papirnati bot ostaje samo na SAD indeksima i ostaje
  NEPOTVRĐENO do forward testa.

## Krug 93 — Connorsovo "VIX stretch" pravilo, nakon objave (predregistrirano 2026-12-10)
Izvor: Connors i Alvarez, *Short Term Trading Strategies That Work* (2008), poglavlje o VIX-u (ista knjiga kao RSI(2)
iz kruga 81). Logika: kad strah (implicirana volatilnost) naglo poraste u uzlaznom trendu, indeks se kratkoročno vraća.
**Pravilo (bez podešavanja):** long na zatvaranju kad je indeks > SMA200 i indeks volatilnosti je **≥ 5 % iznad svoje
SMA10 tri dana zaredom**; izlaz na prvom zatvaranju s RSI(2) indeksa > 65. Jedna pozicija. Trošak kao krug 81
(0,03 % + 0,02 % po kalendarskoj noći).
- **Glavni:** NASDAQ-100 + VXN (FRED VXNCLS) 2009-01 → 2026-12. **Replikacija:** S&P 500 + VIX 2016-12 → 2026-12
  (Ø neto > 0). Informativno: NASDAQ Composite + VIX 2009+, NDX + VXN 2001–2008 (prije objave).
- **Prolaz:** n ≥ 60, Ø neto > 0, jednostrani p < 0,025, obje polovice > 0, bez 5 najboljih > 0, Ø iznad 95. percentila
  kontrole (1000 × nasumični ulazi u danima iznad SMA200 s istim trajanjima), ulaz t+1 Ø > 0, plato praga 3/5/7/10 %
  ≥ 3 od 4 Ø > 0, replikacija SPX Ø > 0. Win > 70 % ili PF > 2 → ručna provjera.
- Uz to se izvještava **preklapanje s RSI(2)** (udio tradeova kruga 93 koji su u isto vrijeme otvoreni u RSI(2)) — ako je
  > 80 %, pravilo ne dodaje ništa novo i ne ide u bot ni kad prođe.
Prolaz (i preklapanje ≤ 80 %) → papirnato praćenje (NEPOTVRĐENO).

**Ishod kruga 93 (2026-12-10): PADA — replikacija na S&P 500 negativna.**
| | n | Ø neto | p | win | PF | polovice | bez top 5 | kontrola p95 | t+1 | plato 3/5/7/10 % | preklapanje s RSI(2) |
|---|---|---|---|---|---|---|---|---|---|---|---|
| NDX + VXN 2009+ | 138 | **+0,41 %** | 0,006 | 74 % | 1,88 | +0,53 / +0,30 | +0,31 | 0,32 | +0,20 | sve > 0 | 52 % |
| SPX + VIX 2016+ (replikacija) | 74 | **−0,08 %** | 0,58 | 72 % | 0,90 | −0,54 / +0,38 | −0,27 | 0,30 | −0,12 | 1 od 4 > 0 | 61 % |
| NASDAQ Comp. + VIX 2009+ (info) | 135 | +0,32 % | 0,059 | 72 % | 1,54 | +0,36 / +0,28 | +0,20 | 0,31 | +0,13 | sve > 0 | 50 % |
| NDX + VXN 2001–2008 (info) | 28 | +0,20 % | 0,34 | 68 % | 1,36 | | −0,23 | | | | |
- Na NDX pravilo zadovoljava sve pojedinačne uvjete, ali predregistrirani uvjet replikacije (SPX Ø > 0) nije ispunjen,
  pa krug pada. Win 74 % je očekivan za povratak u srednju vrijednost (izlaz na RSI(2) > 65), ručna provjera nije
  potrebna jer pravilo ionako pada. Kao i RSI(2) na Nikkeiju (krug 92): efekt je jak samo na tehnološkom indeksu.

**Ishod kruga 90 (2026-12-10): 0 od 4 prolazi.** 453 tjedna (2018-01 → 2026-11).
| L | Ø tjedni višak | p | trening / val / test višak | bez top 5 | ukupno neto | mjerilo (EW top 50) | test ukupno | promet/tj. |
|---|---|---|---|---|---|---|---|---|
| 7 | −0,02 % | 0,53 | +0,70 / −0,87 / −0,39 % | −0,30 % | −95 % | −89 % | −93 % | 1,52 |
| 14 | −0,15 % | 0,68 | +0,65 / −1,33 / −0,37 % | −0,47 % | −98 % | −89 % | −94 % | 1,11 |
| 21 | +0,06 % | 0,42 | +1,27 / −1,02 / −0,75 % | −0,26 % | −94 % | −89 % | −96 % | 0,93 |
| 28 | −0,28 % | 0,82 | +0,58 / −0,83 / −1,02 % | −0,62 % | −98 % | −89 % | −97 % | 0,82 |
Kontrola (nasumičnih 10, L = 28): Ø višak −0,12 %, p95 +0,23 %.
- Presječni momentum radio je u 2018–2021 (kao u radu LTW, čiji uzorak završava 2018/19), a od 2022. je negativan.
- Jednako ponderirani top 50 altcoina izgubio je 89 % od 2018. — long-only košarica altcoina je gubitnička bez obzira
  na odabir. Filtar trenda (info) pomaže u 2018–21, ali test 2024–26 je i s njim −29 do −56 %.
- Zaključak: od kripto pravila prolaze samo vremenski trend (krug 51) i funding carry (krug 59), nijedno presječno.

## Krug 94 — portfelj triju strategija koje su prošle (opisno, predregistrirano 2026-12-10)
Pitanje: koliko bi papirnati bot zarađivao/gubio kad bi vodio sve tri prolazne strategije zajedno. **Nije novi test
prednosti** (komponente su izabrane jer su prošle → brojke su optimistične, NEPOTVRĐENO). Pravila se ne mijenjaju:
- **Kripto trend** (krug 51A, `cvd_trend` n 60, svemir bez preživljavanja): rizik **0,25 % kapitala po tradeu**
  (kao `crypto_trend.RISK_PCT`), R se knjiži na mjesec izlaza.
- **Funding carry** (krug 59, pravilo B, BTC+ETH pooled, mjesečni povrat 1× kapitala dijela).
- **RSI(2) NDX** (krug 81 P1, neto povrat tradea × 1 kapital dijela, knjiži se na mjesec izlaza).
- Raspodjela kapitala unaprijed: **1/3 svakoj**, mjesečni rebalans; zajednički period 2019-01 → 2026-11.
Izvještava se: godišnji prinos, Sharpe (mjesečni × √12), max DD, najgori mjesec, korelacije, prinos po godini, za
svaku komponentu i portfelj. Kriterij nema (opisno); služi kao očekivanje za forward praćenje.

**Ishod kruga 94 (2026-12-10), 2019-01 → 2026-11 (95 mjeseci), backtest, NEPOTVRĐENO:**
| | godišnje | Sharpe | max DD | najgori mjesec | 2019 | 2020 | 2021 | 2022 | 2023 | 2024 | 2025 | 2026 |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| Kripto trend (0,25 % rizika) | 7,2 % | 0,52 | −28,9 % | −6,7 % | 0,0 | +34,7 | +7,3 | +5,5 | +5,2 | **−21,1** | +4,2 | +31,6 |
| Funding carry (B) | 5,9 % | 1,75 | −0,4 % | −0,4 % | +8,0 | +10,5 | +15,7 | −0,1 | +5,6 | +7,3 | +0,8 | −0,1 |
| RSI(2) NDX | 5,0 % | 1,01 | −4,8 % | −4,8 % | +4,0 | +1,6 | +7,6 | −3,8 | +3,7 | +17,5 | +5,1 | +5,4 |
| **Portfelj 1/3 svakoj** | **6,4 %** | **1,23** | **−3,4 %** | −1,7 % | +4,0 | +15,5 | +10,4 | +0,7 | +5,2 | +0,1 | +3,6 | +12,1 |
Korelacije mjesečnih povrata: trend–carry −0,03, trend–RSI(2) −0,26, carry–RSI(2) −0,07.
- Strategije su gotovo nekorelirane, pa portfelj ima manji pad (−3,4 %) od svake pojedinačne i svaku godinu ≥ 0.
- Prinos je skroman (~6 % godišnje bez poluge); carry je 2025–26 pao blizu nule (premija ispod nerizične kamate).
- Brojke su iz backtesta strategija izabranih nakon ~90 krugova → realno očekivanje je niže. Forward papirnato
  praćenje odlučuje. Informativno, nije financijski savjet.

## Krug 95 — funding kao pokazatelj raspoloženja: kontra-signali na BTC/ETH (predregistrirano 2026-12-10)
Ideja (česta na X/YouTubeu i u radovima o kripto derivatima): kad su long pozicije pretjerane, funding je visok i slijedi
pad; kad shortovi plaćaju (funding < 0), slijedi rast. Podaci: Deribit BTC/ETH perpetual, sat po sat, 2019-05 → 2026-11
(cache kruga 59, bez novih zahtjeva). Signal na kraju UTC dana iz prosjeka fundinga **zadnjih 7 dana** (godišnje, APY).
- **F1 kontra long:** APY7 < 0 → long spot (index cijena) na zatvaranju dana, drži 7 dana. Trošak 0,18 % po krugu.
- **F2 kontra short:** APY7 > 50 % → short perpetual na zatvaranju dana, drži 7 dana; short **prima** funding tog
  razdoblja. Trošak 0,18 % po krugu.
- Tradeovi se ne preklapaju (novi ulaz tek nakon izlaza). BTC i ETH skupno po pravilu. K = 2 → **α = 0,025**.
**Prolaz (po pravilu):** n ≥ 30, Ø neto > 0, jednostrani p < α, obje polovice (po vremenu) > 0, oba simbola Ø > 0,
bez 5 najboljih > 0, Ø iznad 95. percentila kontrole (1000 × isti broj tradeova istog smjera i trajanja u nasumične
dane), plato pragova (F1: −5 %, 0, +5 %; F2: 30, 50, 70 %) ≥ 2 od 3 Ø > 0. Prolaz → papirnato (NEPOTVRĐENO).

**Ishod kruga 95 (2026-12-10): F1 i F2 PADAJU — F1 za dlaku.**
| | n | Ø neto / 7 dana | p | win | PF | polovice | BTC / ETH | bez top 5 | kontrola Ø / p95 | plato |
|---|---|---|---|---|---|---|---|---|---|---|
| F1 kontra long (APY7 < 0) | 275 | **+1,82 %** | 0,001 | 54 % | 1,68 | +2,65 / +0,99 % | +1,58 / +1,99 % | +1,27 % | +0,85 / **1,83 %** | 3 od 3 |
| F2 kontra short (APY7 > 50 %) | 37 | −1,46 % | 0,73 | 57 % | 0,75 | −4,9 / +1,8 % | +3,0 / −5,2 % | −4,4 % | −1,1 / 1,6 % | 1 od 3 |
- F1 ispunjava sve uvjete osim jednog: Ø +1,817 % je **ispod** 95. percentila nasumičnih 7-dnevnih longova (+1,828 %).
  Po pravilu predregistracije to je pad. Godine: 2019 +2,8, 2020 +3,8, 2021 +3,7, 2022 +0,3, 2023 +4,7, **2024 −1,1**,
  2025 +0,5, 2026 +0,9 % po tradeu — slabi s vremenom. Kandidat za neovisnu provjeru na drugoj burzi/razdoblju (novi krug).
- F2 (short kad je funding visok): nema efekta.

## Krug 96 — F1 (kontra long kad je funding < 0) na neovisnim coinovima (predregistrirano 2026-12-10)
Povod: krug 95 F1 je pao za 0,01 postotnog boda na kontroli. Neovisna provjera **istog pravila bez promjene** na coinovima
koje krug 95 nije vidio: Deribit USDC linearni perpetuali s poviješću od 2022.: ADA, ALGO, AVAX, BCH, DOGE, DOT, LINK,
LTC, NEAR, SOL, TRX, UNI, XRP (13). Podaci: javni Deribit API (`get_funding_rate_history`, ≤ 1 zahtjev/s), funding po
satu i index (spot) cijena; od prvog dostupnog dana do 2026-11-30. Pravilo: APY7 < 0 na kraju UTC dana → long spot
7 dana, bez preklapanja, trošak 0,18 % po krugu.
**Prolaz (α = 0,05, jedan test):** n ≥ 50 ukupno, Ø neto > 0, jednostrani p < 0,05, obje vremenske polovice > 0, bez
5 najboljih > 0, Ø iznad 95. percentila kontrole (1000 × nasumični 7-dnevni longovi, isti broj po coinu), ≥ 60 %
coinova (s ≥ 5 tradeova) Ø > 0. Prolaz → F1 u papirnato praćenje na BTC/ETH + ovih 13 (NEPOTVRĐENO).

## Krug 97 — Connorsov RSI(2) na kriptu (BTC, ETH dnevno), predregistrirano 2026-12-10
Neovisna provjera pravila kruga 81 na tržištu koje nije dioničko: Binance BTCUSDT i ETHUSDT dnevno (UTC zatvaranje,
`lab/output/survivor51/d`, 2017-08 → 2026-11; sve nakon objave 2008). Pravilo **identično** krugu 81 P1 (long kad je
zatvaranje > SMA200 i RSI(2) < 10, izlaz na prvom zatvaranju > SMA5). Trošak 0,18 % po krugu, bez swapa (spot).
BTC i ETH skupno, K = 1 → α = 0,0125 (isti prag kao krug 81, konzervativno).
**Prolaz:** n ≥ 60, Ø neto > 0, p < 0,0125, obje polovice > 0, oba simbola Ø > 0, bez 5 najboljih > 0, Ø iznad 95.
percentila kontrole (nasumični ulazi iznad SMA200, ista trajanja), ulaz t+1 Ø > 0, plato 5/10/15/20/25 ≥ 4 od 5 > 0.
Prolaz → BTC/ETH u RSI(2) papirnati bot (NEPOTVRĐENO).

**Ishod kruga 97 (2026-12-10): PADA.** n 140, Ø neto **+0,76 %**/trade (bruto +0,94 %), p 0,048 (> 0,0125), win 69 %,
PF 1,48; polovice +0,61 / +0,91 %; BTC +0,84 %, ETH +0,68 %; bez top 5 +0,39 %; kontrola Ø +0,54 %, **p95 +1,56 %**
(Ø ispod); t+1 +0,46 %; plato 5/10/15/20/25 sve > 0. Godine: 2018 −5,8, 2019 −0,1, 2020 +3,2, 2021 −0,1, 2022 −8,7
(n 1), 2023 +1,4, 2024 +0,2, 2025 +1,3, 2026 +1,2 %. Kupnja preprodanog u uzlaznom trendu na kriptu je pozitivna,
ali ne razlikuje se od nasumičnog ulaza u uzlaznom trendu (drift BTC/ETH-a): nema dokazive prednosti.

## Krug 98 — presječni valutni momentum (Menkhoff, Sarno, Schmeling, Schrimpf, JFE 2012), predregistrirano 2026-12-10
Nije testirano u krugovima 48/73 (ondje vremenski momentum i carry). Podaci kruga 73 (FRED): 9 valuta prema USD
(EUR od 1999), 3-mjesečne kamate (IR3TIB01…, mjesečno, zadnja vrijednost se prenosi naprijed ako kasni).
- Na zadnji trgovinski dan u mjesecu: rangiranje 9 valuta po **ukupnom povratu prema USD** (tečaj + kamatna razlika)
  zadnjih **L mjeseci, L ∈ {1, 3, 6, 12}** (K = 4 → α = 0,0125). Long 3 najjače, short 3 najslabije, jednake težine
  (po 1/3 na svaku stranu), drži mjesec dana.
- Povrat valute = promjena tečaja + (kamata strane valute − kamata USD)/12. Trošak 2 bp po prometu + **0,5 % godišnje**
  marža swapa na bruto izloženost (CFD realnost).
- **Trening 1976–2012** (prije objave), **test 2013-01 → 2026-10**.
**Prolaz (po L):** test Ø mjesečno > 0, jednostrani p < 0,0125, Sharpe testa > 0,3, trening Ø > 0, u testu ≥ 7 od 14
godina > 0, bez 5 najboljih mjeseci Ø > 0, Sharpe iznad 95. percentila kontrole (200 × nasumični odabir 3 long / 3 short).
Prolaz → papirnati signali (NEPOTVRĐENO).

**Ishod kruga 98 (2026-12-10): 0 od 4 prolazi.**
| L | trening 1976–2012 god. / Sharpe | test 2013–2026 god. / Sharpe / p | godine > 0 | max DD testa |
|---|---|---|---|---|
| 1 | +0,6 % / 0,11 | −3,6 % / −0,61 / 0,99 | 2/14 | −42 % |
| 3 | −1,4 % / −0,14 | −4,9 % / −0,82 / 1,00 | 2/14 | −57 % |
| 6 | −2,2 % / −0,23 | −2,4 % / −0,42 / 0,94 | 5/14 | −40 % |
| 12 | −2,2 % / −0,23 | −1,9 % / −0,31 / 0,88 | 4/14 | −32 % |
Na 9 glavnih valuta (rad koristi do 48, uključujući tržišta u razvoju) presječni momentum ne postoji ni prije objave;
nakon objave negativan. Uključena marža swapa (1 % godišnje na bruto izloženost) — i bez nje test bi bio < 0.

## Krug 99 — jedino kripto pravilo koje je prošlo (trend, krug 51) na neovisnim tržištima (predregistrirano 2026-12-10)
Ako je kripto trend stvarna pojava (a ne slučajnost kripta), isto pravilo mora davati Ø > 0 i drugdje. Pravilo
**identično** krugu 51 (`cvd_trend`, samo cijena, n = 60 dana, ulaz na promjeni predznaka 60-dnevnog povrata, long i
short, stop 2 × ATR(20), izlaz trailing; isti motor, log cijene). Podaci FRED dnevno, samo zatvaranje (OHLC = close,
ATR iz promjena zatvaranja — aproksimacija): NASDAQ-100, Nikkei 225, WTI, 9 valuta prema USD (EUR, GBP, JPY, CHF, CAD,
AUD, NZD, SEK, NOK). Trošak po krugu: indeksi 0,03 %, nafta 0,05 %, FX 0,02 %; **swap po kalendarskoj noći**: indeksi i
nafta 0,02 %, FX 0,01 % (obje strane, konzervativno), oduzet u R.
- **Glavni period 2013-01 → 2026-11** (nakon objave TSMOM radova; krug 73 je ondje našao nestanak mjesečnog trenda).
  Informativno: 1986–2012.
**Prolaz:** sva tržišta skupno n ≥ 300, Ø neto R > 0, jednostrani p < 0,01, ≥ 60 % tržišta Ø R > 0, obje vremenske
polovice > 0, bez 5 najboljih > 0, isto pravilo u suprotnom smjeru Ø R < 0. Prolaz → papirnati signali na tim
tržištima (NEPOTVRĐENO). Pad → kripto trend ostaje "radi samo na kriptu".

**Ishod kruga 99 (2026-12-10): PADA.** 2013–2026: n 1245, Ø neto **−0,24 R** (bez swapa −0,07 R), win 29 %, PF 0,70,
polovice −0,25 / −0,23 R, 3 od 12 tržišta > 0 (NDX +0,02, Nikkei +0,13, WTI +0,02 R; sve valute < 0), suprotno pravilo
−0,12 R. 1986–2012 (info): −0,11 R. Napomena: ATR iz samih zatvaranja manji je od pravog pa su stopovi uži nego na
kriptu (aproksimacija na štetu pravila), ali i bez swapa valute su negativne. Zaključak: prednost trend pravila je
**specifična za kripto** (krug 51); na FX-u i indeksima nakon 2013. je nema, isto kao krug 73.

## Krug 100 — RSI(2) na 8 neovisnih dioničkih tržišta (predregistrirano 2026-12-10)
Povod: krug 92 (Nikkei) je pao; treba šira provjera je li RSI(2) efekt opći ili samo američki. Stooq je dopušten u
mrežnim postavkama, ali vraća anti-bot izazov (proof-of-work) → **ne koristi se** (ne zaobilazimo zaštite). Umjesto toga
FRED dnevni Nasdaq indeksi zemalja u **lokalnoj valuti** (cjenovni, od 2001-03): Njemačka (NASDAQNQDELC),
UK (…GBLC), Francuska (…FRLC), Hong Kong (…HKLC), Australija (…AULC), Kanada (…CALC), Švicarska (…CHLC),
Koreja (…KRLC). Skinuto 2026-12-10.
Pravilo, trošak (0,03 % + 0,02 %/noć) i ispitivanja **identični** krugu 81 P1; glavni period 2009-01 → 2026-12; tržišta
skupno. **Prolaz:** n ≥ 300, Ø neto > 0, jednostrani p < 0,01, ≥ 6 od 8 tržišta Ø > 0, obje vremenske polovice > 0,
bez 5 najboljih > 0, Ø iznad 95. percentila skupne kontrole, ulaz t+1 Ø > 0, plato 5/10/15/20/25 ≥ 4 od 5 > 0.
Prolaz → RSI(2) bot dobiva tržišta s Ø > 0 (GER40, UK100, FRA40 …), NEPOTVRĐENO. Pad → RSI(2) ostaje "samo SAD".

**Ishod kruga 100 (2026-12-10): PADA.** 8 tržišta 2009–2026: n 981, Ø neto **+0,10 %** (bruto +0,25 %), p 0,09, win 64 %,
PF 1,14, polovice +0,07 / +0,13 %, bez top 5 +0,05 %, kontrola Ø −0,07 / p95 +0,05 % (Ø iznad), t+1 +0,11 %, plato
sve > 0 — ali p > 0,01 i samo 5 od 8 tržišta > 0. Po tržištu (Ø neto %): Njemačka +0,34 (n 129), UK +0,29, Francuska
+0,22, Koreja +0,62, Kanada +0,03, Hong Kong −0,06, Švicarska −0,18, Australija −0,49. Efekt postoji izvan SAD-a, ali je
oko 4× slabiji nego na NDX (+0,43 %) i neujednačen. Pojedinačna tržišta se ne biraju naknadno (bila bi pristranost).

## Krug 101 — "VIX stretch" na BTC/ETH s Deribit DVOL indeksom (predregistrirano 2026-12-10)
Krug 93: pravilo je jako na NDX, ali ne i na SPX. Neovisno tržište s vlastitim indeksom implicirane volatilnosti:
Deribit DVOL (BTC i ETH, dnevno, javni API `get_volatility_index_data`, ≤ 1 zahtjev/s, od 2021). Cijena = Binance
BTCUSDT/ETHUSDT dnevno zatvaranje (`survivor51/d`). Pravilo **identično** krugu 93 (cijena > SMA200, DVOL ≥ 5 % iznad
SMA10 tri dana zaredom → long na zatvaranju; izlaz na prvom zatvaranju s RSI(2) > 65). Trošak 0,18 % po krugu (spot).
BTC + ETH skupno. **Prolaz:** n ≥ 25, Ø neto > 0, jednostrani p < 0,05, oba simbola Ø > 0, obje polovice > 0, bez
3 najbolja > 0, Ø iznad 95. percentila kontrole (nasumični ulazi iznad SMA200, ista trajanja), ulaz t+1 Ø > 0.
Mali n → i prolaz bi bio slab dokaz (samo papirnato, NEPOTVRĐENO).

**Ishod kruga 101 (2026-12-10): PROLAZI (slab dokaz zbog malog n) → papirnato praćenje, NEPOTVRĐENO.**
| n | Ø neto | p | win | PF | polovice | BTC / ETH | bez top 3 | kontrola Ø / p95 | t+1 | Ø dana |
|---|---|---|---|---|---|---|---|---|---|---|
| 74 (2021-04 → 2026-11) | **+1,02 %** | 0,023 | 64 % | 2,05 | +0,98 / +1,05 % | +0,36 % (n 40) / +1,79 % (n 34) | +0,66 % | −0,03 / 0,85 % | +0,73 % | 2,0 |
- **Ručna provjera (PF > 2):** DVOL svijeća ima oznaku početka dana (|open(D+1) − close(D)| Ø 0,05 prema |open − close|
  Ø 1,97), pa su DVOL close(D) i cijena close(D) isti trenutak (kraj UTC dana D); RSI(2), SMA200 i SMA10 samo prošlost.
  Nema budućih podataka. PF > 2 dolazi od nekoliko velikih dobitaka (+10,1, +8,8, +7,7 %); najveći gubitak −22 % (svibanj
  2021). Ulaz dan kasnije i dalje +0,73 %.
- Ograničenja: samo 74 tradea u 5,6 godina; BTC sam (+0,36 %) bio bi slab, većina prednosti je na ETH-u. p 0,023 uz
  ~100 krugova testiranja nije dokaz → **samo papirnato**, forward start 2026-12-11, prolaz forwarda ≥ 30 tradeova,
  Ø > 0, p < 0,05 (kao krug 81).

**Ishod kruga 96 (2026-12-10): PADA — F1 se ne prenosi na druge coinove.** 13 coinova, 2022-03 → 2026-11:
n 1775, Ø neto **−0,31 %** po 7 dana (bruto −0,13 %), p 0,87, win 46 %, PF 0,93; polovice −0,34 / −0,27 %; 4 od 13
coinova > 0 (UNI +1,11, NEAR +0,41, DOGE +0,21, TRX +0,20 %; ADA −1,61, AVAX −1,69 %); kontrola Ø +0,13 / p95 +0,62 %.
Godine: 2022 −2,4, 2023 +1,2, 2024 +2,2, 2025 −0,5, 2026 −0,6 %. Napomena: Deribit USDC perpetuali na altcoinima su
manje likvidni od BTC/ETH, pa je njihov funding bučniji signal. Zaključak: "negativan funding = kupi" nema dokazive
prednosti; skoro-prolaz na BTC/ETH (krug 95) najvjerojatnije je posljedica drifta 2019–2021.

## Krug 102 — "VIX stretch" na tri neovisna tržišta s vlastitim indeksom volatilnosti (predregistrirano 2026-12-10)
Krug 101 (BTC/ETH s DVOL) prošao je s malim n; krug 93 prošao na NDX, pao na SPX. Neovisna replikacija istog pravila
(cijena > SMA200; indeks volatilnosti ≥ 5 % iznad SMA10 tri dana zaredom → long na zatvaranju; izlaz na prvom
zatvaranju s RSI(2) > 65) na: **Dow Jones (FRED DJIA, od 2016-12) + VXD (VXDCLS)**, **WTI nafta (DCOILWTICO) + OVX
(OVXCLS)**, **EURUSD (DEXUSEU) + EVZ (EVZCLS, do 2025-03)**. Period 2009-01 → kraj podataka (DJIA od 2017-10 zbog SMA200).
Trošak: indeks 0,03 % + 0,02 %/noć, nafta 0,05 % + 0,02 %/noć, FX 0,02 % + 0,01 %/noć.
**Prolaz (skupno):** n ≥ 60, Ø neto > 0, jednostrani p < 0,05, ≥ 2 od 3 tržišta Ø > 0, obje polovice > 0, bez 5
najboljih > 0, Ø iznad 95. percentila skupne kontrole, ulaz t+1 Ø > 0. Prolaz → obitelj pravila smatra se općom; papirnati
bot dodaje NDX + VXN (krug 93). Pad → DVOL bot ostaje sam, s oznakom slabog dokaza.

**Ishod kruga 102 (2026-12-10): PADA — pravilo nije opće.** n 225, Ø neto **−0,16 %** (bruto −0,03 %), p 0,75, PF 0,85,
polovice −0,62 / +0,31 %, t+1 −0,43 %. DJIA+VXD −0,05 % (n 73), WTI+OVX −0,13 % (n 89), EURUSD+EVZ −0,32 % (n 63).
Posljedica: "VIX stretch" radi na NDX (krug 93) i BTC/ETH (krug 101), ali ne na SPX, DJIA, nafti ni EURUSD → DVOL bot
ostaje u papirnatom praćenju s oznakom **slab dokaz** (vjerojatno slučajnost ili osobina tržišta s jakim driftom).

## Krug 103 — sektorski (industrijski) momentum u SAD-u (Moskowitz i Grinblatt 1999), predregistrirano 2026-12-10
Podaci: FRED Nasdaq US Benchmark sektorski indeksi, dnevno, cjenovni: tehnologija (NASDAQNQUSB10), telekom (15),
zdravstvo (20), financije (30), nekretnine (35), industrija (50), materijali (55), energija (60), komunalije (65) od
2011-05; potrošačka diskrecijska (40) i osnovna (45) od 2020-09 (ulaze kad imaju dovoljno povijesti). Sve nakon objave.
- Zadnji trgovinski dan u mjesecu: rangiranje sektora po povratu **6 mjeseci (MG glavni)** i **12−1 mjeseci** (K = 2 →
  α = 0,025). Long **3 najjača**, jednake težine, drži mjesec. Trošak 0,05 % po strani na promet.
- Mjerilo: jednako ponderirani svi dostupni sektori (bruto). **Višak** = neto strategija − mjerilo.
**Prolaz (po varijanti):** Ø mjesečni višak > 0, jednostrani p < 0,025, godišnji Sharpe viška > 0,3, obje polovice
> 0, bez 5 najboljih mjeseci > 0, ≥ 60 % godina višak > 0, Ø višak iznad 95. percentila kontrole (500 × nasumična 3
sektora). Izvještava se i apsolutni prinos/DD. Prolaz → papirnati mjesečni signal (NEPOTVRĐENO).

**Ishod kruga 103 (2026-12-10): 0 od 2 prolazi.**
| | mjeseci | Ø višak/mj. | p | Sharpe viška | polovice | godine > 0 | god. neto / mjerilo | max DD / mjerilo |
|---|---|---|---|---|---|---|---|---|
| M6 (MG glavni) | 180 | −0,06 % | 0,66 | −0,11 | −0,12 / −0,01 % | 47 % | 8,5 / 9,3 % | −21 / −25 % |
| M12−1 | 174 | +0,15 % | 0,18 | 0,24 | 0,00 / +0,30 % | 53 % | 11,0 / 9,2 % | −21 / −25 % |
Kontrola (nasumična 3 sektora): Ø −0,06 %, p95 +0,15 %. 12−1 je blago pozitivan i iznad kontrole za dlaku (0,147 <
0,154 — ispod), ali neznačajan. Industrijski momentum na 9–11 američkih sektora 2012–2026 nema dokazivu prednost.

## Krug 104 — RSI(2) na kripto svemiru bez preživljavanja (predregistrirano 2026-12-10)
Krug 97 (samo BTC/ETH): +0,76 %/trade, ali ne bolje od nasumičnih ulaza u uzlaznom trendu. Veći uzorak: pravilo kruga 81
(zatvaranje > SMA200 i RSI(2) < 10 → long na zatvaranju; izlaz na prvom zatvaranju > SMA5) na svim coinovima svemira
kruga 51 (715 Binance USDT parova, ugašeni uključeni; trade vrijedi samo ako je coin tog dana u top 50 po prometu).
2018-01 → 2026-11, trošak 0,18 % po krugu. Ugašeni coin: zatvara se na zadnjoj cijeni.
**Prolaz:** n ≥ 500, Ø neto > 0, jednostrani p < 0,01, obje polovice > 0, ≥ 6 od 9 godina > 0, bez 5 najboljih > 0,
Ø iznad 95. percentila kontrole (200 × nasumični ulazi u istim coinovima iznad SMA200 dok su u svemiru, ista trajanja),
ulaz t+1 Ø > 0. Prolaz → papirnati signali (NEPOTVRĐENO).

**Ishod kruga 104 (2026-12-10): PADA.** 288 coinova, n 2698, Ø neto **+0,38 %** (bruto +0,56 %), p 0,073, win 60 %,
PF 1,10, polovice +0,63 / +0,13 %, bez top 5 +0,14 %, kontrola Ø −0,42 / p95 +0,09 % (Ø iznad), t+1 +0,15 %; godine
2018 −3,1, 2019 −1,6, 2020 +0,8, 2021 +2,9, 2022 −5,2, 2023 +0,8, 2024 +0,2, 2025 +0,7, 2026 −1,3 % (5 od 9 > 0).
Pravilo je bolje od nasumičnog ulaza (kontrola je negativna), ali p > 0,01 i samo 5 od 9 godina pozitivno; slabi u
drugoj polovici. Ne prolazi.

## Krug 105 — YouTube trend indikatori: Supertrend i Ichimoku na kripto svemiru (predregistrirano 2026-12-10)
Najčešće reklamirani indikatori na YouTubeu koji u labu nisu testirani (nema ih u krugovima 1–104). Testiraju se ondje
gdje je trend jedini prošao (kripto, krug 51): svemir kruga 51 (715 parova, ugašeni uključeni, top 50 po prometu na dan
signala), dnevno 2018-01 → 2026-11, **samo long** (spot), trošak 0,18 % po krugu, ugašeni coin zatvara se na zadnjoj cijeni.
- **S1 Supertrend(10, 3)** (ATR Wilder 10, množitelj 3): ulaz na zatvaranju kad linija prijeđe u uzlazni smjer; izlaz na
  zatvaranju kad prijeđe u silazni.
- **S2 Ichimoku (9, 26, 52):** ulaz na zatvaranju kad je zatvaranje iznad oblaka (max(Senkou A, B) pomaknut 26 dana
  naprijed, dakle poznat) i Tenkan > Kijun, a dan prije uvjet nije vrijedio; izlaz na prvom zatvaranju ispod Kijuna.
K = 2 → α = 0,025. **Prolaz (po pravilu):** n ≥ 300, Ø neto po tradeu > 0, jednostrani p < α, obje polovice > 0, ≥ 6 od
9 godina > 0, bez 5 najboljih > 0, Ø iznad 95. percentila kontrole (200 × nasumični ulazi dok je coin u svemiru, ista
trajanja). Prolaz → papirnati signali (NEPOTVRĐENO); usporedba korelacije s kriptotrendom (krug 51).

**Ishod kruga 105 (2026-12-10): 0 od 2 prolazi (pada na uvjetu godina).**
| | n | Ø neto/trade | medijan | p | win | PF | polovice | godine > 0 | kontrola Ø / p95 | Ø dana |
|---|---|---|---|---|---|---|---|---|---|---|
| S1 Supertrend | 1243 | +17,8 % | −9,3 % | < 0,0001 | 36 % | 2,56 | +35,1 / **+0,5 %** | **4 od 9** | +9,3 / 14,1 % | 41 |
| S2 Ichimoku | 1980 | +5,8 % | −3,5 % | < 0,0001 | 34 % | 1,98 | +10,0 / +1,5 % | **5 od 9** | +2,0 / 3,3 % | 13 |
Godine (Ø %/trade) S1: 2018 −1,6, 2019 −3,1, **2020 +119**, 2021 +31, 2022 −15, 2023 +13, 2024 +1,4, 2025 −5,8, 2026 −2,9;
S2: −5,5 / +3,2 / +17,9 / +13,4 / −5,6 / +4,6 / +5,0 / −1,9 / −0,2.
- Oba su bolja od nasumičnog ulaza, ali gotovo sva dobit je iz bikovskog tržišta 2020–2021; druga polovica blizu nule,
  a u 5 od 9 (S1) odnosno 4 od 9 (S2) godina gube. To je "kupi altcoine u bull marketu", ne stabilna prednost.
  PF > 2 kod S1 objašnjen je s nekoliko ogromnih dobitaka u 2020 (medijan tradea je −9 %) — nije greška u kodu.
- Kriptotrend iz kruga 51 (long + short, 7 od 9 godina > 0) ostaje bolji.

## Krug 106 — trend (time-series momentum) na američkim državnim obveznicama (Moskowitz, Ooi i Pedersen 2012), predregistrirano 2026-12-10
Podaci: FRED konstantne ročnosti DGS10 (glavni), DGS2, DGS5, DGS30 (replikacija) i DTB3 (gotovina), dnevno, uzima se
zadnji dostupni prinos u mjesecu. Mjesečni ukupni prinos obveznice (metoda par-obveznice): kupon = prinos na kraju
prošlog mjeseca, ročnost T − 1/12, polugodišnji kuponi, cijena po prinosu na kraju mjeseca; povrat = cijena − 1 +
kupon/12. Višak = povrat − DTB3/12. Razdoblje: od prvog mjeseca s 12 mjeseci povijesti do 2026-11.
- **T1 long/short:** na kraju mjeseca znak zbroja viška zadnjih 12 mjeseci → long (+1) ili short (−1) idući mjesec.
- **T2 long/flat:** isto, ali −1 zamijenjeno s 0 (gotovina, višak 0).
- Trošak 0,05 % po strani na promjenu pozicije. K = 2 → α = 0,025.
**Prolaz (po varijanti, na DGS10):** Ø mjesečni neto višak > 0, jednostrani p < α, obje polovice (prva/druga po broju
mjeseci) > 0, **2010-01 → 2026-11 (poslije objave rada) Ø > 0**, ≥ 55 % kalendarskih godina > 0, bez 5 najboljih
mjeseci > 0, Ø iznad 95. percentila kontrole (500 × nasumični predznaci s istim udjelom long mjeseci), replikacija:
Ø > 0 na najmanje 2 od 3 (DGS2, DGS5, DGS30). Prolaz → papirnati mjesečni signal (NEPOTVRĐENO).

**Ishod kruga 106 (2026-12-10): 0 od 2 prolazi (DGS10 pada na uvjetu godina).**
| DGS10 | mjeseci | Ø neto/mj. | p | Sharpe | polovice | 2010+ | godine > 0 | bez top 5 | kontrola Ø / p95 | god. | max DD |
|---|---|---|---|---|---|---|---|---|---|---|---|
| T1 long/short | 767 | +0,19 % | 0,010 | 0,29 | +0,25 / +0,12 % | +0,14 % | **53 %** | +0,14 % | −0,04 / +0,10 % | 2,3 % | −20 % |
| T2 long/flat | 767 | +0,15 % | 0,005 | 0,32 | +0,16 / +0,15 % | +0,10 % | **42 %** | +0,11 % | +0,04 / +0,11 % | 1,8 % | −16 % |
Replikacija (Ø > 0) 3 od 3 za obje varijante: DGS2 T1 +0,10 % (p 0,001), DGS5 T1 +0,14 % (p 0,005), DGS30 T1 +0,30 %
(p 0,03; 2010+ samo +0,006 %). Kupi-i-drži DGS10 višak +0,12 %/mj. — trend je iznad toga, ali jedva.
- Svi ostali uvjeti prolaze; pada samo na ≥ 55 % godina (T1 53 %; T2 42 % jer godine u gotovini imaju višak 0).
  Prema pravilu: ne prolazi, kriterij se ne mijenja. Učinak postoji (konzistentan na 4 ročnosti, i poslije 2010),
  ali je malen (Sharpe ~0,3, 2 %/god. iznad gotovine) i nije dovoljno stabilan iz godine u godinu.

## Krug 107 — IBS (internal bar strength) na kripto svemiru (predregistrirano 2026-12-10)
IBS = (zatvaranje − najniža) / (najviša − najniža) dnevne svijeće; poznat povratni efekt na dioničkim indeksima
(Pagonidis 2013). Ovdje kao neovisna mjera "slabog zatvaranja" (krug 104 koristio RSI(2)). Svemir i uvjeti kao u krugu
104 (715 Binance USDT parova, ugašeni uključeni, trade vrijedi samo ako je coin na dan signala u top 50, 2018-01 →
2026-11, trošak 0,18 % po krugu, ugašeni coin zatvara se na zadnjoj cijeni).
- Ulaz na zatvaranju kad je zatvaranje > SMA200 i IBS < 0,2 (svijeća s H = L se preskače); izlaz na prvom zatvaranju s
  IBS > 0,7 ili nakon najviše 5 dana (na zatvaranju 5. dana).
**Prolaz:** n ≥ 500, Ø neto > 0, jednostrani p < 0,01, obje polovice > 0, ≥ 6 od 9 godina > 0, bez 5 najboljih > 0,
Ø iznad 95. percentila kontrole (200 × nasumični ulazi u istim coinovima iznad SMA200 dok su u svemiru, ista trajanja),
ulaz t+1 Ø > 0. Prolaz → papirnati signali (NEPOTVRĐENO).

**Ishod kruga 107 (2026-12-10): PADA.** 322 coina, n 7069, Ø neto **−0,15 %** (bruto +0,03 %), p 0,86, win 55 %,
PF 0,96, polovice +0,29 / −0,60 %, bez top 5 −0,26 %, kontrola Ø −0,34 / p95 −0,10 %, t+1 −0,48 %; godine 2018 −3,5,
2019 +0,8, 2020 −0,1, 2021 +1,6, 2022 −3,4, 2023 +0,8, 2024 +0,1, 2025 −1,8, 2026 −1,9 % (4 od 9 > 0). Slabo
zatvaranje dnevne svijeće na kriptu nema povratnog učinka koji pokriva troškove.

## Krug 108 — funding carry pravilo B (krug 59) na 13 altcoina, Deribit USDC perpetuali (predregistrirano 2026-12-10)
Carry na BTC/ETH (krug 59, pravilo B) prošao je i radi papirnato. Replikacija/proširenje bez ikakve promjene pravila na
13 altcoina iz kruga 96 (ADA, ALGO, AVAX, BCH, DOGE, DOT, LINK, LTC, NEAR, SOL, TRX, UNI, XRP; `{COIN}_USDC-PERPETUAL`).
Podaci: Deribit javni API (funding `interest_1h` i `index_price` iz cachea kruga 96, cijena perpetuala iz
`get_tradingview_chart_data` 60 min), 2022-03 → 2026-11, ≤ 1 zahtjev/s.
- Pravilo B točno kao krug 59: otvori na početku dana ako je 7-dnevni prosjek fundinga > 10 % godišnje, zatvori kad je
  3-dnevni < 0. Pozicija long spot + short perp jednake vrijednosti; satni PnL = spot + short perp + funding.
- **Trošak 0,2 % po strani** (spot 0,1 % + perp 0,1 %, više nego za BTC/ETH zbog slabije likvidnosti) → 0,4 % po krugu.
- Mjera: mjesečni neto prinos, jednaka težina coinova koji taj mjesec imaju podatke (bez pozicije = 0).
**Prolaz:** Ø mjesečni > 0, jednostrani p < 0,025, obje polovice > 0, ≥ 2 od 3 pune godine (2023–2025) > 0, godišnje
neto ≥ 4 %, najgori mjesec > −5 %, i ≥ 8 od 13 coinova s Ø > 0. Prolaz → carry bot proširen na altcoine (NEPOTVRĐENO).
Ograničenja: rizik burze, likvidnost USDC perpetuala na Deribitu (mali volumen), index_price kao spot.

**Ishod kruga 108 (2026-12-10): PADA (druga polovica −0,05 %/mj.).** 58 mjeseci, Ø **+1,03 %/mj.**, p 0,004,
godišnje 12,5 %, najgori mjesec −3,1 %, 12 od 13 coinova Ø > 0 (samo ALGO negativan), pune godine 2023 +55 %,
2024 +23 %, 2025 −4,1 % (2 od 3), 2022 −2,2 %, 2026 −1,6 %. Polovice **+2,10 / −0,05 %**.
- Sva dobit je iz 2023–2024 (bikovsko tržište altcoina, visok funding; NEAR sam Ø +6,8 %/mj.). Od 2025 funding na
  altcoinima je pao i carry nakon troška 0,4 % po krugu gubi. Pojedinačni coinovi imaju mjesece do −23 % (ALGO) —
  "neutralna" pozicija na nelikvidnim USDC perpetualima nije neutralna.
- Usporedba: BTC/ETH carry (krug 59, papirnato) godine 2025 +0,8 %, 2026 −0,1 % — isti pad prinosa. Carry ostaje u
  papirnatom praćenju, ali očekivanje treba spustiti: premija je ciklička i trenutno je blizu nule.

## Krug 109 — "Halloween" / Sell in May (Bouman i Jacobsen 2002), samo poslije objave, predregistrirano 2026-12-10
Tvrdnja: dionice zarađuju studeni–travanj ("zima"), a svibanj–listopad ("ljeto") ≈ 0. Rad objavljen 2002 → test samo
ciklusi **2002-11 → 2026-10 (24 godine)**. Tržišta (FRED, cjenovni indeksi, lokalna valuta): NASDAQ100, NIKKEI225 i 8
Nasdaq indeksa (NQDE, NQGB, NQFR, NQHK, NQAU, NQCA, NQCH, NQKR) = 10. Mjesečna zatvaranja = zadnje dostupno u mjesecu.
- Za svaku godinu ciklusa g i tržište: razlika D = povrat zime (kraj listopada → kraj travnja) − povrat ljeta (kraj
  travnja → kraj listopada). Strategija: long zimi, gotovina ljeti (signal 2× godišnje).
- Glavna mjera: D̄_g = prosjek D preko 10 tržišta po godini (24 opažanja).
**Prolaz:** Ø D̄ > 0, jednostrani p < 0,05, ≥ 60 % godina D̄ > 0, obje polovice (2002–2013 / 2014–2025) Ø > 0, bez 3
najbolje godine Ø > 0, ≥ 8 od 10 tržišta Ø D > 0, i Sharpe (godišnji, 2 polugodišta) strategije "samo zima" ≥ Sharpe
kupi-i-drži na prosjeku tržišta. Prolaz → papirnati polugodišnji signal (NEPOTVRĐENO).

**Ishod kruga 109 (2026-12-10): PADA (p 0,10).** 24 godine × 10 tržišta: Ø razlika zima − ljeto **+4,2 pp**, p 0,104,
71 % godina > 0, polovice +2,9 / +5,5 pp, bez 3 najbolje +0,7 pp, 9 od 10 tržišta > 0 (NASDAQ100 −1,6 pp), zima Ø
+6,9 %, ljeto +2,6 %, Sharpe "samo zima" 0,60 vs kupi-i-drži 0,53. Smjer je dosljedan s tvrdnjom, ali godišnja razlika
je jako bučna (2002 −23, 2008 −28, 2019 −21, 2024 −23 pp) pa p ne prolazi 0,05. Ljeto nije ≈ 0 nego +2,6 %, pa
izlazak ljeti gubi dio prinosa (Sharpe se popravlja samo malo).

## Krug 110 — Faber (2007) 10-mjesečni SMA timing na indeksima, samo poslije objave, predregistrirano 2026-12-10
Najcitiraniji "tactical asset allocation" signal: na kraju mjeseca, ako je zatvaranje indeksa > prosjek zadnjih 10
mjesečnih zatvaranja → drži idući mjesec, inače gotovina. Tvrdnja nije veći prinos nego **sličan prinos uz mnogo manji
pad**. Rad objavljen 2007 → test **2007-11 → 2026-11**. Isti 10 tržišta kao krug 109 (NASDAQ100, NIKKEI225, 8 Nasdaq
lokalnih indeksa), cjenovni povrati, gotovina = 0 (konzervativno za timing). Trošak 0,1 % po promjeni pozicije.
- Portfelj: jednaka težina 10 tržišta (mjesečno rebalansirano), i timing i kupi-i-drži.
**Prolaz (sve):** (1) Sharpe timinga > Sharpe kupi-i-drži; (2) max DD timinga ≤ 0,6 × max DD kupi-i-drži; (3) godišnji
prinos timinga ≥ 0,8 × kupi-i-drži; (4) ≥ 7 od 10 tržišta pojedinačno Sharpe timinga > kupi-i-drži; (5) razlika Sharpea
iznad 95. percentila kontrole (500 × nasumično uloženi mjeseci s istim udjelom po tržištu); (6) obje polovice razdoblja
Sharpe timinga ≥ kupi-i-drži − 0,1. Prolaz → papirnati mjesečni "risk-on/off" signal po indeksu (NEPOTVRĐENO).

**Ishod kruga 110 (2026-12-10): PADA (2 od 10 tržišta, razlika Sharpea ispod kontrole).** 229 mjeseci, portfelj 10
indeksa: Sharpe timing **0,36** vs kupi-i-drži 0,32, max DD **−21,6 %** vs −55,0 % (prolazi), godišnje 3,1 % vs 4,2 %
(0,74× — pada na ≥ 0,8×), tržišta s boljim Sharpeom **2 od 10** (NQKR, NQDE jedva), razlika Sharpea +0,04 < kontrola
p95 +0,08, polovice timing 0,15 / 0,56 vs 0,10 / 0,58. Faberov timing poslije objave smanjuje pad kapitala (gotovo
samo zbog 2008), ali ne popravlja omjer prinosa i rizika i košta četvrtinu prinosa. Ne prolazi.

## Krug 111 — VIX term structure: inverzija VIX/VIX3M ≥ 1 kao signal za kupnju (predregistrirano 2026-12-10)
Tvrdnja (česta na YouTubeu i u blogovima o volatilnosti): kad kratkoročni strah nadmaši tromjesečni (VIX ≥ VIX3M,
"backwardation"), tržište je u panici i idućih tjedana se oporavlja. Podaci FRED: VIXCLS, VXVCLS (VIX3M od 2007-12),
NASDAQ100, SP500 i DJIA (od 2016-12). Signal i cijena na istom dnevnom zatvaranju.
- **Pravilo (bez podešavanja):** ulaz long na zatvaranju prvog dana kad je VIX/VIX3M ≥ 1,00, a dan prije nije bio;
  drži **20 trgovinskih dana**, izlaz na zatvaranju. Dok je pozicija otvorena, novi signali se ignoriraju.
  Trošak kao krug 81: 0,03 % po krugu + 0,02 % po kalendarskoj noći.
- **Glavni:** NASDAQ100 2008-01 → 2026-11. **Replikacija:** SP500 i DJIA 2016-12 → 2026-11 (Ø neto > 0 na oba).
**Prolaz:** n ≥ 30, Ø neto > 0, jednostrani p < 0,05, obje polovice > 0, bez 3 najbolja > 0, Ø iznad 95. percentila
kontrole (1000 × nasumični ulazi bilo koji dan, isto trajanje 20 dana, isti broj), ulaz t+1 Ø > 0, plato praga
0,95 / 1,00 / 1,05 / 1,10 ≥ 3 od 4 Ø > 0, replikacija. Izvještava se preklapanje s krugom 93 i RSI(2) (krug 81).
Prolaz → papirnati signal (NEPOTVRĐENO).

**Ishod kruga 111 (2026-12-10): PADA — nema prednosti nad nasumičnim ulazom.** NDX 2008–2026: n 64, Ø neto **+0,71 %**
po 20 dana, p 0,16, win 63 %, PF 1,40, polovice +0,56 / +0,86 %, bez top 3 +0,18 % (bez top 5 −0,03 %), **kontrola
(nasumični dani) Ø +0,72 % / p95 +1,84 %**, t+1 +1,00 %, plato 0,95–1,10 sve > 0, replikacija SPX +0,80 % i DJIA
+0,86 % (n 27). Kupnja nakon inverzije VIX/VIX3M zarađuje točno onoliko koliko i kupnja bilo kojeg dana — to je drift
indeksa, ne signal.

## Krug 112 — nagib krivulje prinosa kao signal za obveznice (Fama-Bliss 1987, Campbell-Shiller 1991), predregistrirano 2026-12-10
Teorija: strmija krivulja (dugi prinos − kratki) predviđa veći višak prinosa dugih obveznica. Podaci i mjesečni višak
prinosa kao krug 106 (par-obveznica, FRED DGS10 / DGS5 / DGS30, gotovina DTB3).
- Nagib_t = DGS10 − DTB3 na kraju mjeseca. **Pravilo:** long 10Y idući mjesec ako je nagib > medijan nagiba zadnjih 120
  mjeseci (bez tekućeg), inače gotovina (višak 0). Trošak 0,05 % po strani.
- **Glavni period 1992-01 → 2026-11** (poslije objave), informativno 1972–1991.
**Prolaz:** razlika Ø viška u "on" mjesecima − "off" mjesecima > 0 s jednostranim p < 0,05 (Welch), Sharpe strategije >
Sharpe kupi-i-drži 10Y, Ø neto strategije > 0, obje polovice razlika > 0, replikacija razlika > 0 za DGS5 i DGS30 (isti
nagib prema DTB3 s vlastitim dugim prinosom). Prolaz → papirnati mjesečni signal (NEPOTVRĐENO).

**Ishod kruga 112 (2026-12-10): PADA (p 0,14).** DGS10 1992–2026 (419 mj., "on" 38 %): Ø višak on +0,32 % vs off
+0,08 %/mj., razlika +0,24 pp, p 0,14, polovice +0,06 / +0,38 pp, Sharpe strategije 0,28 = kupi-i-drži 0,28.
Replikacija: DGS5 razlika +0,03 pp (p 0,41), DGS30 +0,65 pp (p 0,053). Prije objave (1972–1991) DGS10 razlika
+0,56 pp (p 0,053) — učinak je bio jači prije objave i poslije slabi; smjer dosljedan, ali neznačajan.

## Krug 113 — ETH/BTC omjer: povratak prema prosjeku (pairs trading), predregistrirano 2026-12-10
Popularna "statistička arbitraža" na YouTubeu/GitHubu. Podaci: Binance dnevno (`survivor51/d`, ETHUSDT i BTCUSDT),
2018-01 → 2026-11. x = ln(ETH/BTC); z = (x − SMA20(x)) / std20(x).
- **Pravilo (bez podešavanja):** z < −2 → long ETH / short BTC (jednake USD vrijednosti) na zatvaranju; z > +2 →
  short ETH / long BTC. Izlaz na prvom zatvaranju gdje z prijeđe 0, ili nakon najviše 20 dana. Jedna pozicija.
  Povrat = ln-promjena omjera u smjeru pozicije. Trošak 0,36 % po krugu (dvije noge po 0,18 %).
**Prolaz:** n ≥ 40, Ø neto > 0, jednostrani p < 0,05, obje polovice > 0, ≥ 5 od 9 godina > 0, bez 5 najboljih > 0,
Ø iznad 95. percentila kontrole (1000 × nasumični ulazi s nasumičnim smjerom i istim trajanjima), ulaz t+1 Ø > 0.
Prolaz → papirnati signal (NEPOTVRĐENO).

**Ishod kruga 113 (2026-12-10): PADA jako.** n 118, Ø neto **−3,26 %** po tradeu (bruto −2,90 %), p 0,9995, PF 0,40,
polovice −6,2 / −0,4 %, 3 od 9 godina > 0, kontrola Ø −0,37 / p95 +1,18 %, t+1 −2,79 %. Omjer ETH/BTC se nakon
ekstremnog odmaka **nastavlja** kretati u istom smjeru (trend), ne vraća se. Napomena: obrnuto pravilo (momentum) ovdje
bi bilo pozitivno, ali to je opažanje na istim podacima — smije se testirati samo kao nova predregistracija na
drugim parovima, ne ovdje.

## Krug 114 — FX tokovi rebalansiranja na kraju mjeseca (Melvin i Prins 2015), predregistrirano 2026-12-10
Povod: korisnik želi strategiju koja radi i na forexu; sve dosadašnje FX ideje (trend, carry, vrijednost, momentum, RSI2,
makro bias) nakon objave ≈ 0. Ova ideja ima mehanički razlog: strani investitori koji hedgiraju američke dionice
moraju na kraju mjeseca **prodati USD** kad su američke dionice tijekom mjeseca nadmašile domaće (i obrnuto).
Podaci FRED: tečajevi (noon NY) EUR, GBP, JPY, CHF, CAD, AUD (kao krug 73) i KRW (DEXKOUS); indeksi NASDAQ100 (SAD) i
lokalni: EUR = prosjek NQDE i NQFR, GBP = NQGB, JPY = NIKKEI225, CHF = NQCH, CAD = NQCA, AUD = NQAU, KRW = NQKR.
- Za mjesec s FX danima d_1…d_N: rel = povrat NASDAQ100 − povrat stranog indeksa od zadnjeg dana prošlog mjeseca do
  d_{N−3} (zatvaranja na taj dan ili prije). **rel > 0 → long strana valuta / short USD** od d_{N−2} do d_N (2 dana);
  rel < 0 → short strana valuta. Trošak 0,02 % po krugu (KRW 0,05 %).
- **Glavni period 2015-07 → 2026-11** (poslije objave), informativno 2002–2015-06.
**Prolaz:** skupno (svi parovi-mjeseci) Ø neto > 0, jednostrani p < 0,05; obje polovice > 0; ≥ 5 od 7 valuta Ø > 0;
bez 5 najboljih > 0; ≥ 60 % godina > 0; Ø iznad 95. percentila kontrole (1000 × nasumični predznak, isti dani).
Prolaz → papirnati mjesečni FX signal (NEPOTVRĐENO).

**Ishod kruga 114 (2026-12-10): PADA.** 2015-07 → 2026-11: n 959 (7 valuta × mjeseci), Ø neto **−0,011 %** po 2 dana,
p 0,69, win 48 %, PF 0,96, polovice −0,016 / −0,006 %, valute > 0: 4 od 7 (CHF, EUR, GBP, JPY; AUD i KRW −0,12 %),
42 % godina > 0, kontrola p95 +0,016 %. Prije objave (2002–2015, info): −0,027 %, n 1134 — učinka nema ni prije.
Ograničenja: FRED noon tečajevi (ne London 16:00 fix), NASDAQ100 kao zamjena za MSCI SAD; ako učinak postoji, živi
unutar fixing prozora i nije dohvatljiv dnevnim podacima.

## Krug 115 — CFTC COT: suprotno od malih trgovaca (forex, zlato, indeksi), predregistrirano 2026-12-10
Povod: korisnik želi strategiju za forex, indekse i zlato i predložio je praćenje kako trguju drugi (Myfxbook). Myfxbook
nije dostupan besplatno ni bez prijave, a CFTC tjedno objavljuje pozicije **malih (nereportabilnih) trgovaca** na
futuresima, što je najbliža javna i besplatna mjera "retail" pozicioniranja. Izvor: CFTC Public Reporting API
(`publicreporting.cftc.gov`, Legacy Futures Only `6dca-aqww`); www.cftc.gov vraća Cloudflare provjeru → ne koristi se.
- Tržišta (8): EUR 099741, GBP 096742, JPY 097741, CHF 092741, CAD 090741, AUD 232741 (cijene FRED, kao krug 73);
  zlato COMEX 088691 (cijena Binance PAXGUSDT dnevno, od 2019-09); Nasdaq-100 e-mini 209742 (FRED NASDAQ100).
- Neto mali trgovci = (nonrept long − nonrept short) / open interest; z = (neto − prosjek 156 tjedana) / std 156
  tjedana (samo prošli izvještaji). Izvještaj je za utorak, objava petak → **ulaz na zatvaranju prvog trgovinskog dana
  nakon petka objave (obično ponedjeljak), drži do idućeg takvog dana** (tjedan).
- **Pravilo:** z > +1 (mali trgovci jako long) → short; z < −1 → long; inače bez pozicije.
- Trošak po tjednom tradeu: FX 0,02 % + 0,01 %/noć; zlato 0,18 %; Nasdaq 0,03 % + 0,02 %/noć.
- Razdoblje: 2006-01 → 2026-11 (zlato od 2019-10).
**Prolaz:** skupno n ≥ 300, Ø neto > 0, jednostrani p < 0,05, obje polovice > 0, ≥ 5 od 8 tržišta Ø > 0, bez 5
najboljih > 0, ≥ 60 % godina > 0, Ø iznad 95. percentila kontrole (1000 × nasumični predznak u istim tjednima).
Prolaz → papirnati tjedni signal (NEPOTVRĐENO).

**Ishod kruga 115 (2026-12-10): PADA — mali trgovci nisu "pogrešna strana".** n 2977 tjednih tradeova, Ø neto
**−0,16 %**, p ≈ 1, win 47 %, PF 0,78, polovice −0,19 / −0,13 %, **0 od 8 tržišta > 0** (EUR −0,23, JPY −0,23, AUD −0,18,
CAD −0,16, GBP −0,13, NDX −0,09, zlato −0,09 (n 143, od 2019-10), CHF −0,08 %), 19 % godina > 0, kontrola Ø −0,11 % /
p95 −0,05 %. Bruto: trgovanje suprotno od malih trgovaca ≈ −0,05 % tjedno, a praćenje njih ≈ +0,05 % (neto −0,05 %).
Mali trgovci na futuresima u prosjeku su blago u pravu (prate trend), pa "fade the retail" ne radi; ni praćenje ne
pokriva troškove. Napomena: prvi izračun imao je grešku (izvještaji o zlatu prije početka PAXG cijena padali su na prvi
dan cijene); popravljeno prije upisa ishoda, zaključak isti (prije −0,21 %).

## Krug 116 — botovi koje su predložili Grok i Gemini (predregistrirano 2026-12-10)
Korisnik je zalijepio dva bota iz drugih AI asistenata uz tvrdnju da "rade". Kod se **ne pokreće**; pravila su ručno
prepisana točno kako su opisana. Podaci: Binance spot (`data-api.binance.vision`), BTC, ETH, SOL, BNB / USDT,
**2021-01-01 → 2026-11-30** (njihovi primjeri: 52 dana odnosno 365 dana). Troškovi kako su ih sami naveli.
- **G1 Grok — Supertrend(10, 3) + EMA200, 1h:** ATR = SMA(TR, 10); Supertrend točno po njihovoj petlji. Long kad smjer
  prijeđe −1 → +1 i zatvaranje > EMA200; short obrnuto; ulaz na zatvaranju; izlaz na zatvaranju kad smjer prijeđe
  ili zatvaranje prijeđe liniju. Trošak 0,1 % po strani. Mjera: neto % po tradeu.
- **G2–G4 Gemini, 15m, ulaz na otvaranju sljedeće svijeće, SL/TP = množitelj × ATR(14, Wilder), SL prije TP-a unutar
  svijeće, trošak 0,1 % po strani + slippage 0,02 % po strani, long i short.** Mjera: neto R po tradeu (R = SL
  udaljenost).
  - G2 BB(20, 2) + RSI(14) povratak: zatvaranje se vraća unutar pojasa, RSI < 38 (long) / > 62 (short), ADX < 30;
    SL 1,5 / TP 2,1 ATR.
  - G3 Donchian(20) + ADX > 22 + volumen > 1,1 × SMA20: proboj; SL 2,0 / TP 5,0 ATR.
  - G4 MACD(12, 26, 9) križanje ispod/iznad nule + EMA200 + volumen > 0,8 × SMA20; SL 1,5 / TP 3,0 ATR.
K = 4 → α = 0,0125. **Prolaz (po botu):** n ≥ 200, Ø neto > 0, jednostrani p < α, obje polovice > 0, ≥ 3 od 4 coina
Ø > 0, ≥ 4 od 6 godina Ø > 0, bez 5 najboljih > 0. Uz to se izvještava PF (njihova tvrdnja: 1,3–1,8) i win.
Prolaz → papirnati signali (NEPOTVRĐENO).

## Krug 117 — Freqtrade strategije (MultiMa, AverageStrategy, ReinforcedAverageStrategy, Supertrend) + Grok Supertrend 4h (predregistrirano 2026-12-10)
Korisnik je zalijepio Grokov savjet (Freqtrade "najbolje strategije iz javnih testova", MultiMa "winrate ~67 %, PF ~2,4").
Izvor pravila: `freqtrade/freqtrade-strategies` (javni repo, samo čitano; kod se **ne pokreće**, pravila su ručno
prepisana; autor AverageStrategy i ReinforcedAverageStrategy u kodu sam piše "doesn't really perform that well and its
just a proof of concept"). Podaci kao krug 116: Binance spot BTC, ETH, SOL, BNB, 2021-01 → 2026-11; 4h = 1h svijeće
spojene u UTC 4-satne blokove. Samo long (kao u strategijama). Mehanika Freqtrade backtesta: signal na zatvaranju,
ulaz i izlaz po signalu na otvaranju sljedeće svijeće; stoploss i ROI tablica provjeravaju se unutar svijeće (prvo
stoploss); trošak 0,1 % po strani.
- **F1 MultiMa 4h** (spremljeni hyperopt parametri): ulaz TEMA15 > TEMA30 > TEMA45; izlaz kad je bilo koji TEMA(68·k) >
  TEMA(68·(k−1)) za k = 2…11; ROI {0: 52,3 %, 1553 min: 12,3 %, 2332: 7,6 %, 3169: 0}; stop −34,5 %.
- **F2 AverageStrategy 4h:** ulaz EMA8 prijeđe iznad EMA21; izlaz EMA21 prijeđe iznad EMA8; ROI 50 %; stop −20 %.
- **F3 ReinforcedAverageStrategy 4h:** kao F2 + zatvaranje > SMA50 na 48h svijećama (zadnja zatvorena 48h svijeća);
  ROI 50 %; stop −20 %.
- **F4 Supertrend 1h** (spremljeni parametri): ulaz kad su tri Supertrenda (m, p) = (4, 8), (7, 9), (1, 8) "up";
  izlaz kad su (1, 16), (3, 18), (6, 18) "down"; ROI {0: 8,7 %, 372: 5,8 %, 861: 2,9 %, 2221: 0}; stop −26,5 %,
  trailing 5 % nakon +14,4 %. Supertrend standardni (Wilder ATR, konačne granice).
- **G5 Grok Supertrend(10, 3) 4h, samo long, EMA200:** pravila kao G1 iz kruga 116, samo long; izlaz kad smjer −1.
K = 5 → α = 0,01. Mjera: neto % po tradeu. **Prolaz (po strategiji):** n ≥ 100, Ø neto > 0, jednostrani p < α, obje
polovice > 0, ≥ 3 od 4 coina Ø > 0, ≥ 4 od 6 godina Ø > 0, bez 5 najboljih > 0, Ø iznad 95. percentila kontrole (200 ×
nasumični ulazi na istim coinovima s istim trajanjima). Izvještava se win i PF (tvrdnja za MultiMa: 67 % / 2,4).

**Ishod kruga 116 (2026-12-10): G1 (Grok Supertrend + EMA200, 1h) formalno PROLAZI, ali je krhak; G2–G4 (Gemini) jako padaju.**
| Bot | n | Ø neto | p | win | PF | polovice | coinovi > 0 | godine > 0 | tradeova/god. |
|---|---|---|---|---|---|---|---|---|---|
| G1 Grok Supertrend+EMA200 1h (%) | 2779 | **+0,28 %** | 0,0105 | 35 % | 1,18 | +0,50 / **+0,06 %** | 4/4 | 5/6 (2025 −0,14 %) | 469 |
| G2 Gemini BB+RSI povratak 15m (R) | 10660 | **−0,44 R** | 1,0 | 39 % | 0,48 | −0,37 / −0,52 | 0/4 | 0/6 | 1801 |
| G3 Gemini Donchian+ADX 15m (R) | 14789 | **−0,22 R** | 1,0 | 30 % | 0,75 | −0,19 / −0,26 | 0/4 | 0/6 | 2498 |
| G4 Gemini MACD nula 15m (R) | 7130 | **−0,45 R** | 1,0 | 33 % | 0,53 | −0,41 / −0,50 | 0/4 | 0/6 | 1204 |
- Gemini botovi na 15m gube 0,2–0,45 R po tradeu: troškovi (0,24 % po krugu) veći su od cijelog 15-minutnog pokreta.
  S 1 % rizika po tradeu i ~1800 tradeova godišnje to je potpuni gubitak računa. Tvrdnje "winrate 55–65 %" ne vrijede.
- **Provjera G1 (informativno, nakon izračuna):** ulaz i izlaz na otvaranju sljedeće svijeće umjesto na zatvaranju
  signalne → Ø **+0,13 %, p 0,12** (pola prednosti nestaje jednu svijeću kasnije); po godinama 2021 +0,81 %, 2022–2026
  +0,03 / +0,14 / +0,06 / −0,24 / +0,04 %; long +0,49 %, short −0,23 %. Dakle gotovo sva dobit je iz 2021 (bikovsko
  tržište) i iz izvršenja točno na zatvaranju. Po predregistraciji G1 prolazi → papirnato praćenje (NEPOTVRĐENO,
  **slab i krhak dokaz**); vjerojatno se preklapa s kriptotrendom (krug 51) koji već radi.

**Ishod kruga 117 (2026-12-10): 0 od 5 prolazi.**
| Strategija | n | Ø neto | p | win | PF | polovice | godine > 0 | kontrola Ø / p95 | razlog pada |
|---|---|---|---|---|---|---|---|---|---|
| F1 MultiMa 4h | 8717 | **−0,10 %** | 1,0 | 40 % | 0,85 | −0,02 / −0,17 % | 1/6 | −0,16 / −0,12 % | gubi (tvrdnja "win 67 %, PF 2,4" ne vrijedi) |
| F2 AverageStrategy 4h | 1199 | +0,50 % | 0,025 | 28 % | 1,24 | +0,96 / +0,04 % | 3/6 | +0,41 / +0,86 % | p, godine, ispod kontrole |
| F3 ReinforcedAverage 4h | 612 | +0,31 % | 0,18 | 27 % | 1,15 | −0,04 / +0,66 % | 3/6 | +0,35 / +1,02 % | p, polovica, ispod kontrole |
| F4 Supertrend 1h | 2730 | +0,17 % | 0,021 | 53 % | 1,11 | +0,34 / −0,00 % | 3/6 | +0,06 / +0,22 % | p, druga polovica, godine |
| G5 Grok Supertrend 4h long | 329 | +3,13 % | **0,0127** | 35 % | 2,03 | +4,70 / +1,57 % | 4/6 | +1,06 / +2,49 % | p > 0,01 (za dlaku) |
- Sve long strategije na kriptu "zarađuju" uglavnom zato što je kripto 2021–2026 rastao: nasumični long ulazi s istim
  trajanjima (kontrola) daju sličan prosjek. Jedino G5 je iznad kontrole, ali p 0,0127 ne prolazi α 0,01; dobit je
  skoro sva iz 2021 (+10,9 %/trade), 2022 −2,5 %. PF > 2 (G5): provjereno — EMA200 i Supertrend koriste samo zatvorene
  svijeće, ulaz na zatvaranju signalne; visok PF dolazi od nekoliko velikih trendova u 2021 (bez top 5 +0,89 %).
- MultiMa parametri su hyperopt na prošlim podacima (prenaučeni); na 2021–2026 gubi na sva 4 coina.
- **Forward test G1 (predregistrirano 2026-12-10, prije prvog signala):** `app/services/supertrend_1h.py`, BTC/ETH/SOL/BNB
  Binance 1h, svaki sat nakon zatvaranja (radnik u :02), tradeovi s ulazom od 2026-12-11 00:00 UTC. Pravilo identično
  `lab/aibots116.py` (test ekvivalencije). Prolaz: ≥ 100 zatvorenih tradeova, Ø neto > 0, p < 0,05. Samo push, bez naloga.

## Krug 118 — premija volatilnosti (VRP): prodaja 30-dnevnog straddlea na BTC/ETH (predregistrirano 2026-12-10)
Teorija: implicirana volatilnost opcija u prosjeku je veća od kasnije ostvarene (premija za osiguranje; Carr i Wu
2009; za kripto Alexander i Imeraj 2021 i dr.). Ovo nije predviđanje smjera nego naplata premije — s rizikom repa.
Podaci: Deribit DVOL (30-dnevna implicirana vol, dnevno od 2021-03-24, cache kruga 101), cijene Binance dnevno
(`survivor51/d`). Ekonomska aproksimacija tradea (bez povijesnih cijena opcija, koje nisu besplatno dostupne):
- **Kratki ATM straddle na 30 dana, bez delta-hedgea**, otvoren na dnevnom zatvaranju dana t: premija ≈ 0,8 · S · σ ·
  √(30/365) (Brenner–Subrahmanyam), gdje je σ = (DVOL − **2 vol boda** umanjenja za skew, jer je DVOL indeks tipa VIX,
  viši od ATM vol). Isplata na kraju = |S_{t+30} − S_t|. Neto povrat po tradeu u % od S = premija − isplata −
  **0,20 %** (naknade i spread za dvije opcije, konzervativno).
- **V1 (uvijek):** novi straddle svakih 30 dana (nepreklapajući), početak 2021-04-01.
- **V2 (filtar):** isti kalendar, ali se prodaje samo ako je DVOL − 2 > ostvarena vol zadnjih 30 dana (godišnja, iz
  dnevnih log-povrata); inače bez pozicije.
- K = 2 → α = 0,025. BTC i ETH skupno.
**Prolaz (po varijanti):** n ≥ 60, Ø neto > 0, jednostrani p < α, oba coina Ø > 0, obje polovice > 0, ≥ 4 od 6 godina
Ø > 0, bez 3 najbolja > 0. Izvještava se najgori trade (rizik repa) i win. Informativno: dnevni preklapajući početci.
Prolaz → papirnati signal "prodaj volatilnost" (NEPOTVRĐENO), s jasnim upozorenjem o neograničenom riziku.

**Ishod kruga 118 (2026-12-10): 0 od 2 prolazi.** V1 (uvijek): n 136, Ø **+0,81 %** od S po 30 dana, p 0,23, win 61 %,
PF 1,17, polovice +2,33 / **−0,71 %**, BTC +1,38 / ETH +0,24 %, godine 2021 +1,4, 2022 +2,2, 2023 +3,2, 2024 +1,0,
**2025 −1,8, 2026 −1,5 %**, najgori trade **−53 %** (2025-04). V2 (filtar IV > RV): n 96, +0,28 %, p 0,41, polovice
+3,0 / −2,5 %. Dnevni preklapajući početci (info): −0,12 %. Premija je postojala 2021–2024, a od 2025 nestaje (isto
kao funding carry); uz rizik repa (pojedinačni gubici −30 do −73 %) to nije strategija za bota.

## Krug 119 — tjedni time-series momentum BTC/ETH (Liu i Tsyvinski, RFS 2021), samo poslije objave, predregistrirano 2026-12-10
Rad: povrat prošlog tjedna predviđa povrat idućih tjedana za BTC (uzorak do 2018). Test **2019-01 → 2026-11**, Binance
dnevno (`survivor51/d`), tjedni ciklus na zatvaranju nedjelje (UTC).
- **M1 long/flat:** povrat zadnjih 7 dana > 0 → drži idući tjedan, inače gotovina. **M2 long/short:** < 0 → short.
- Trošak 0,18 % po promjeni pozicije (short preko perpetuala; funding nije uračunat). K = 2 → α = 0,025.
**Prolaz (po varijanti, BTC+ETH skupno po tjednima):** Ø tjedni neto > 0, jednostrani p < α, oba coina Ø > 0, obje
polovice > 0, ≥ 5 od 8 godina > 0, Sharpe > Sharpe kupi-i-drži (za M1), Ø iznad 95. percentila kontrole (1000 ×
nasumična izloženost s istim udjelom tjedana u poziciji). Prolaz → papirnati tjedni signal (NEPOTVRĐENO).

**Ishod kruga 119 (2026-12-10): M1 PROLAZI (7/7), M2 pada.** M1 long/flat: 413 tjedana BTC+ETH, Ø **+0,81 %** neto
tjedno, p **0,0048**, BTC +0,64 / ETH +0,98 %, polovice +1,20 / +0,43 %, godine 2019 +28, 2020 +108, 2021 +121,
**2022 −10**, 2023 +46, 2024 +51, 2025 +10, **2026 −19 %** (6/8 > 0), Sharpe 0,92 vs 0,88 kupi-i-drži, izloženost 52 %,
najveći pad −36 %; kontrola (nasumična izloženost) Ø 0,49 %, 95. percentil 0,77 % → M1 je **tek malo** iznad.
M2 long/short: +0,53 %, p 0,09, Sharpe 0,47 → pada. Robusnost (info, nakon prolaza): isto pravilo s tjednom koji
završava bilo kojim danom: Ø +0,44 do +0,83 %, sve 7 > 0, p 0,005–0,10, druga polovica uvijek > 0 → nije artefakt
nedjelje. Ocjena: stvaran, ali skroman učinak koji uglavnom dolazi od izbjegavanja dijela medvjeđih tjedana; srodan
kripto trendu iz kruga 51 (nije neovisan izvor zarade). **NEPOTVRĐENO.**

### Forward test kruga 119 M1 (predregistrirano 2026-12-10, prije prvog signala)
`app/services/tsmom_weekly.py`, pravilo nepromijenjeno; prvi držani tjedan 2026-12-14 → 12-20 (odluka na zatvaranju
nedjelje 12-13), trošak 0,18 % po promjeni. Mjera: Ø dnevno BTC+ETH neto po tjednu. **Prolaz:** ≥ 52 tjedna, Ø > 0,
jednostrani p < 0,05. **Pad:** Ø ≤ 0 nakon 52 tjedna. Samo push, nikakvi nalozi.

## Krug 120 — isto tjedno pravilo (krug 119) na indeksima, forexu i zlatu, predregistrirano 2026-12-10
Korisnik: „nađi i za forex i za indekse“. Pravilo **nepromijenjeno**: povrat zadnjeg tjedna > 0 → drži idući tjedan.
- **Indeksi (long/flat, tjedan do petka):** NASDAQ100, SP500, DJIA, NIKKEI225, Nasdaq DE/GB/FR/HK/AU/CA/CH/KR (FRED).
  Trošak 0,03 % po promjeni; CFD swap (0,02 %/noć × 7) samo kao info.
- **Forex (long/short, tjedan do petka):** EUR, GBP, JPY, CHF, CAD, AUD, NZD, SEK, NOK prema USD (FRED, samo cjenovni
  povrat). Trošak 0,02 % po jedinici promjene.
- **Zlato (long/flat, nedjelja):** PAXGUSDT Binance od 2019-09, trošak 0,1 %.
Razdoblje: sve dostupno od 2000-01 do 2026-11. K = 3 grupe → α = 0,0167.
**Prolaz (po grupi, tjedni prosjek jednakih težina):** Ø > 0, p < α, ≥ 60 % tržišta Ø > 0, obje polovice > 0,
≥ 60 % godina > 0, Ø iznad 95. percentila kontrole (1000 × nasumična izloženost istog udjela; FX nasumični predznak),
za indekse i zlato Sharpe > kupi-i-drži. Prolaz → dodaje se u tjednog bota (NEPOTVRĐENO).

**Ishod kruga 120 (2026-12-10): 0 od 3 prolazi.** Indeksi (12, 1404 tjedna): Ø +0,015 % tjedno, p 0,35, prva
polovica −0,03 %, Sharpe 0,08 vs 0,30 kupi-i-drži, ispod kontrole (p95 0,074 %); s CFD swapom −0,06 %. Forex long/short
(9 valuta): −0,039 %, p 0,96, 8/9 valuta < 0 (tjedni FX povrati se blago **vraćaju**, ne nastavljaju). Zlato PAXG:
+0,12 %, p 0,12, Sharpe 0,47 vs 0,67 kupi-i-drži. Tjedni momentum je kripto-specifičan; na indeksima i FX ne postoji.

## Krug 121 — supply/demand zone (RBR/DBR/RBD/DBD, „svježa zona, prvi povratak“), predregistrirano 2026-12-10
Korisnik: „probaj i supply demand zone … sve živo“. Mehanička definicija prema uobičajenom opisu (Seiden / Online
Trading Academy i javni TradingView indikatori), **bez podešavanja**:
- ATR(14). **Eksplozivna svijeća:** |tijelo| ≥ 50 % raspona i raspon ≥ 1 × ATR. **Baza:** 1–4 uzastopne svijeće s
  |tijelom| < 50 % raspona, prije nje eksplozivna svijeća (leg-in, bilo koji smjer), poslije nje eksplozivna leg-out.
- **Demand** (leg-out gore): proksimalno = najviši vrh tijela baze, distalno = najniži low baze. **Supply** zrcalno.
  Visina zone ≤ 1,5 × ATR. Zona vrijedi do prvog dodira, najviše 100 svijeća.
- **Ulaz:** limit na proksimalnoj liniji pri prvom povratku (na svijeći punjenja vrijedi samo stop). Stop = distalno ∓
  0,1 × ATR, cilj 2R, najdulje 100 svijeća pa izlaz na zatvaranju. Jedna pozicija po tržištu.
- **Z1** sve zone; **Z2** samo u smjeru trenda (demand ako je leg-out zatvaranje iznad EMA200, supply ispod).
- Okviri **H1 i H4** → K = 4, α = 0,0125.
- **Tržišta:** EURUSD, GBPUSD, XAUUSD, US100, US500 (HistData M1 2022–2025, troškovi `engine.costs`) i BTC, ETH, SOL,
  BNB (Binance 1h 2021–2026, 0,18 % po krugu). Kontrola: isti ulaz/stop/cilj s nasumičnim smjerom.
**Prolaz (po varijanti, svi tradeovi skupa):** n ≥ 200, Ø R > 0, p < α, ≥ 6/9 tržišta Ø > 0, obje vremenske polovice
> 0, Ø > Ø kontrole, Ø bez top 5 > 0. **Zasebno „forex+indeksi+zlato“:** isti kriteriji na 5 HistData tržišta
(≥ 4/5 > 0). Napomena: HistData 2022–2025 već je korišten u mnogo krugova → prolaz na njemu je samo kandidat za
potvrdu na 2012–2021 ili forward testu. PF > 2 ili win > 70 % → ručna provjera.

**Ishod kruga 121 (2026-12-10): 0 od 4 prolazi (ni za forex/indekse/zlato ni za kripto).** Ø R po tradeu (sva
tržišta): Z1 H1 −0,27 (n 9471), Z2 H1 −0,20 (n 5662), Z1 H4 −0,09 (n 2253), Z2 H4 −0,03 (n 1346, p 0,80).
Forex+indeksi+zlato: Z1 H1 −0,21, Z2 H1 −0,14, Z1 H4 −0,14, Z2 H4 −0,11 (samo US500 i GBPUSD malo > 0); kripto Z2 H4
+0,002 (p 0,48, druga polovica −0,09). Win 31–38 % uz cilj 2R → ispod praga isplativosti (33 % bez troškova, više s
njima). Napomena: kontrola s nasumičnim smjerom je ovdje **pristrana** (na svijeći punjenja suprotni stop je često već
probijen), pa „iznad kontrole“ nije dokaz smjera. Svježe S/D zone s ulazom na prvom povratku ne daju prednost.

## Krug 122 — volatilnošću upravljani indeksi (Moreira i Muir, JF 2017), samo nakon objave, predregistrirano 2026-12-10
Pravilo iz rada bez podešavanja: na kraju mjeseca izloženost za idući mjesec w = σ_cilj / σ_RV, σ_RV = anualizirana
std dnevnih povrata zadnjih 21 trgovinskih dana, σ_cilj = std dnevnih povrata od početka podataka do tog dana (bez
pogleda unaprijed), w ograničen na [0, 2]. Trošak 0,03 % × |Δw|; financiranje poluge nije uračunato (futures logika).
Tržišta: NASDAQ100, NIKKEI225, Nasdaq DE/GB/FR/HK/AU/CA/CH/KR (FRED, lokalna valuta). **Test 2017-08 → 2026-11**
(nakon objave), prije toga samo info.
**Prolaz:** razlika Sharpe (upravljano − kupi-i-drži), jednaki ponderi tržišta po mjesecima: > 0 i blok-bootstrap
(12 mj., 2000×) jednostrani p < 0,05; ≥ 60 % tržišta razlika > 0; razlika > 0 u obje polovice testa; najveći pad
upravljanog portfelja manji od kupi-i-drži. Prolaz → dodaje se kao pravilo veličine pozicije (NEPOTVRĐENO).

**Ishod kruga 122 (2026-12-10): pada.** Test 2017-08 → 2026-11 (112 mjeseci): Sharpe upravljano 0,40 vs kupi-i-drži
0,55 (razlika −0,15, bootstrap p 0,99); samo NDX (+0,07) i N225 (+0,02) > 0, 8/10 tržišta < 0; polovice −0,19 / −0,09;
najveći pad −36 % vs −27 % (gore). Prije objave (info) razlika je bila > 0 na **svih 10** tržišta (+0,01 do +0,18) →
još jedan primjer da objavljena anomalija nakon objave nestaje (McLean i Pontiff).

## Krug 123 — unutardnevna sezonalnost valuta (Breedon i Ranaldo, JFQA 2013), predregistrirano 2026-12-10
Rad: valute u prosjeku **slabe tijekom radnog vremena vlastite zemlje**, a jačaju tijekom američkog radnog vremena.
Pravila (svaki radni dan, jedan trade, troškovi `engine.costs`, HistData M1 2022–2025):
- **R1:** SHORT EURUSD i GBPUSD 08:00 → 12:00 London (europsko jutro).
- **R2:** LONG EURUSD i GBPUSD 09:00 → 16:00 New York (američki dan).
- Info (ne broji se): XAUUSD u istim prozorima; bruto bez troškova.
K = 2 → α = 0,025. **Prolaz (po pravilu, oba para skupa):** Ø neto > 0, jednostrani p < α, oba para Ø > 0, obje
polovice > 0, ≥ 3/4 godine > 0. HistData 2022–2025 je već korišten → prolaz je samo kandidat za forward test.

**Ishod kruga 123 (2026-12-10): 0 od 2 prolazi.** R1 (short EUR/GBP u londonsko jutro): n 2038, Ø −0,021 % neto
(bruto −0,003 %, efekt je u 2022–25 obrnut), 0/4 godine > 0. R2 (long u američki dan): n 1933, −0,012 % neto (bruto
+0,006 %, trošak 0,017 % ga pojede), p 0,93. Zlato (info): R2 bruto +0,02 %, neto −0,004 %. Učinak iz rada je ili
nestao ili je manji od spreada.

## Krug 124 — dionice ↔ valute (Hau i Rey 2006) i presječni momentum država (Asness, Moskowitz, Pedersen 2013), predregistrirano 2026-12-10
Mjesečno, FRED, cjenovni povrati, samo nakon objave.
- **C1 Hau–Rey (FX):** za EUR (prosjek DE i FR), GBP (GB), CHF (CH), AUD (AU), CAD (CA), JPY (N225), KRW (KR):
  ako je lokalni indeks prošli mjesec nadmašio NASDAQ100 (oboje u lokalnoj valuti), **short** tu valutu prema USD
  idući mjesec, inače **long** (rad: priljev u bolje dionice se zaštićuje prodajom valute → valuta slabi). Trošak
  0,02 % po promjeni (KRW 0,1 %). Test **2007-01 → 2026-11**.
- **C2 momentum država (indeksi):** 10 indeksa (NDX, N225, DE, GB, FR, HK, AU, CA, CH, KR, lokalna valuta), povrat
  12 mjeseci bez zadnjeg; long top 3, short bottom 3, jednaki ponderi, mjesečno; trošak 0,03 % po promjeni.
  Test **2014-01 → 2026-11** (nakon objave).
K = 2 → α = 0,025. **Prolaz (po pravilu):** Ø mjesečno > 0, jednostrani p < α, obje polovice > 0, ≥ 60 % godina > 0,
Ø iznad 95. percentila kontrole (1000 × nasumični predznak / nasumičan izbor 3+3), C1: ≥ 5/7 valuta Ø > 0.

**Ishod kruga 124 (2026-12-10): 0 od 2 prolazi.** C1 Hau–Rey: −0,15 % mjesečno, p 0,94, 6/20 godina > 0, 5/7 valuta
< 0 → u 2007–2026 vrijedi **suprotno** od rada (valuta prati vlastite dionice); obrnuto pravilo se ne smije uzeti s
istih podataka (bilo bi namještanje). C2 momentum država: +0,26 % mjesečno, p 0,21, Sharpe 0,22, 6/13 godina, ispod
kontrole (p95 0,36 %).

## Krug 125 — Antonacci „Global Equities Momentum“ (dual momentum, 2014), samo nakon objave, predregistrirano 2026-12-10
Mjesečno: ako je 12-mjesečni povrat NASDAQ100 > 12-mjesečni povrat T-billa (DTB3), drži bolji od {NASDAQ100,
prosjek 8 stranih Nasdaq indeksa (lokalna valuta)} po 12-mjesečnom povratu; inače 10-godišnju obveznicu (DGS10,
ukupni povrat kao krug 106). Trošak 0,05 % po zamjeni. Usporedba: kupi-i-drži NASDAQ100 (cjenovno, isto kao GEM).
Test **2014-06 → 2026-11**. **Prolaz:** Sharpe GEM > Sharpe kupi-i-drži uz blok-bootstrap p < 0,05, najveći pad
manji, razlika Sharpea > 0 u obje polovice.

**Ishod kruga 125 (2026-12-10): pada.** 150 mjeseci: GEM Sharpe 0,83 vs NASDAQ100 0,96 (p 0,83), godišnje 13,8 % vs
17,6 %; najveći pad −28 % vs −33 % (jedino bolje); razlika Sharpea u polovicama −0,27 / −0,04. Dual momentum je
smanjio pad, ali je izgubio više povrata nego što je uštedio.

## Krug 126 — „dollar carry“ (Lustig, Roussanov, Verdelhan, JFE 2014), samo nakon objave, predregistrirano 2026-12-10
Mjesečno: signal = prosjek 3-mj. kamatnih stopa 9 zemalja (EZ, GB, JP, CH, CA, AU, NZ, SE, NO; FRED IR3TIB01) minus
američka, **vrijednost od prethodnog mjeseca** (kašnjenje objave). Signal > 0 → long košara 9 valuta prema USD idući
mjesec, < 0 → short (long USD). Povrat = spot + kamatna razlika/12 (FX terminski ekvivalent). Trošak 0,02 % po
jedinici promjene. Test **2014-01 → 2026-11**. **Prolaz:** Ø > 0, jednostrani p < 0,05, obje polovice > 0, ≥ 60 %
godina > 0, Ø iznad 95. percentila kontrole (1000 × nasumični predznak, ista učestalost promjena nije uvjet).

**Ishod kruga 126 (2026-12-10): pada.** 152 mjeseca: Ø +0,024 % mjesečno (0,3 % godišnje), p 0,45, Sharpe 0,04,
polovice −0,05 / +0,10 %, 7/13 godina > 0, kontrola p95 0,29 %. Signal je 80 % vremena bio „long USD“.

## Krug 127 — premija volatilnosti na indeksima, forexu, zlatu i nafti (CBOE indeksi volatilnosti), predregistrirano 2026-12-10
Isto kao krug 118, ali tradicionalna tržišta (Carr i Wu 2009: implicitna > ostvarena volatilnost). Svakih 30
kalendarskih dana (bez preklapanja) prodaja 30-dnevnog ATM straddlea: premija = 0,8 × σ × √(30/365), σ = **0,93 ×**
indeks volatilnosti (ATM je ispod razine indeksa zbog skewa), isplata = |S30/S0 − 1|, trošak **0,15 %** od S.
Izlaz na prvom zatvaranju na ili nakon +30 dana. Parovi (FRED): NASDAQ100/VXN (2001+), SP500/VIX i DJIA/VXD (2016+),
EURUSD/EVZ (2007–2025), WTI/OVX (2007+, samo S0 > 5), zlato PAXG/GVZ (2019+).
Grupe: **indeksi** (NDX, SPX, DJIA), **forex** (EUR), **robe** (zlato, nafta) → K = 3, α = 0,0167.
**Prolaz (po grupi):** n ≥ 40, Ø > 0, jednostrani p < α, svako tržište grupe Ø > 0, obje polovice > 0, ≥ 60 % godina
> 0, Ø bez top 3 > 0. Najgori trade i najveći pad (1× nominala) se objavljuju. Prolaz → papirnati signal
(NEPOTVRĐENO), uz upozorenje o riziku repa.

**Ishod kruga 127 (2026-12-10): indeksi PROLAZE (7/7), forex i robe padaju.**
- **Indeksi:** n 550, Ø **+0,39 % od S** po 30 dana (premija Ø 4,7 %), p **0,0051**, win 61 %, PF 1,37 (provjereno:
  realno za kratke opcije — mnogo malih dobitaka, rijetki veliki gubici), NDX +0,23 / SPX +0,62 / DJIA +0,57 %,
  polovice +0,24 / +0,54 %, 19/26 godina > 0, bez top 3 +0,34 %, najgori trade **−26,6 %** (NDX, 2001-04), najveći pad
  ≈ −16 % (1/3 nominala po tržištu).
- **Forex (EUR/EVZ):** −0,04 %, p 0,64. **Robe:** nafta −0,32 %, zlato −0,34 %, najgori −41 % (nafta 2020).
- **Osjetljivost (info, nakon prolaza, ne mijenja odluku):** σ = 0,90 × indeks → +0,24 %, p 0,06; 0,85 × → −0,02 %;
  trošak 0,30 % → +0,24 %, p 0,06. NDX sam p 0,16; SPX i DJIA su gotovo isti trade (od 2016.) pa je stvarna
  neovisnost manja nego što n sugerira. **Ocjena:** formalni prolaz, ali **krhak** — ovisi o tome koliko je stvarna
  ATM cijena ispod indeksa volatilnosti i o trošku. Bez stvarnih cijena opcija to je model, ne dokaz. NEPOTVRĐENO.

### Forward test kruga 127 (predregistrirano 2026-12-10, prije prvog ciklusa)
`app/services/index_vrp.py`, pravilo nepromijenjeno (σ = 0,93 × VXN/VIX/VXD, trošak 0,15 %). Ciklusi od prvog
zatvaranja na ili nakon 2026-12-11, zatim svakih 30 dana, NDX, SPX, DJIA. **Prolaz:** ≥ 36 zatvorenih ciklusa
(skupno), Ø > 0, p < 0,05. **Pad:** Ø ≤ 0 nakon 36. Samo signal i push, nikakvi nalozi.

## Krug 128 — carry valuta tržišta u razvoju (MXN, ZAR, KRW), samo nakon objave, predregistrirano 2026-12-10
Krug 73 R3 (G10 carry) je pao. Literatura (Burnside i sur. 2011; Lustig, Roussanov, Verdelhan 2011) nalazi veći carry
kod valuta u razvoju. Mjesečno: za svaku valutu, ako je njezina 3-mj. stopa (FRED IR3TIB01, vrijednost prošlog
mjeseca) > američke → long valuta prema USD idući mjesec, inače short. Povrat = spot + razlika stopa/12. Trošak 0,05 %
po jedinici promjene + 0,02 % mjesečno (roll/swap spread). Košara jednakih pondera. Test **2014-01 → 2026-11**.
**Prolaz:** Ø > 0, jednostrani p < 0,05, ≥ 2/3 valute Ø > 0, obje polovice > 0, ≥ 60 % godina > 0, Sharpe > 0,3.

**Ishod kruga 128 (2026-12-10): pada.** 155 mjeseci: Ø +0,11 % mjesečno (1,4 % godišnje), p 0,26, Sharpe 0,18;
MXN +0,18 / ZAR +0,10 / KRW +0,06 %; polovice −0,03 / +0,25 %; 7/13 godina > 0; najgori mjesec −8,9 %.

## Krug 129 — forex: carry samo u mirnom tržištu (VIX filtar) i trend dolarske košare, predregistrirano 2026-12-10
Korisnik: „nastavi tražiti za forex“. Dva nova pravila, 9 G10 valuta prema USD (FRED), test **2013-01 → 2026-11**.
- **K1 carry + VIX** (Menkhoff, Sarno, Schmeling, Schrimpf 2012: carry gubi kad volatilnost skoči): na kraju mjeseca
  rang po 3-mj. stopi (vrijednost prošlog mjeseca); long top 3, short bottom 3 (USD kao 10. valuta s povratom 0),
  povrat = spot + razlika stopa/12. Drži se **samo ako je VIX na kraju mjeseca ispod medijana zadnjih 252 dana**,
  inače gotovina. Trošak 0,02 % po jedinici promjene.
- **K2 trend dolara:** indeks = jednako ponderirana košara 9 valuta (USD po valuti); dnevno: ako je zatvaranje
  košare ispod SMA200 → short košara (long USD) idući dan, iznad → long košara. FRED tečaj je podnevni NY, signal se
  primjenjuje od idućeg dana. Trošak 0,02 % po jedinici promjene.
K = 2 → α = 0,025. **Prolaz:** Ø > 0, jednostrani p < α (mjesečni povrati), obje polovice > 0, ≥ 60 % godina > 0,
Ø iznad 95. percentila kontrole (K1: ista izloženost u nasumičnim mjesecima; K2: 1000 × nasumični predznak po
mjesecima), Sharpe > 0,3.

**Ishod kruga 129 (2026-12-10): 0 od 2 prolazi.** K1 carry + VIX: −0,09 % mjesečno, p 0,86, 5/14 godina (carry bez
filtra +0,01 %: u 2013–26 G10 carry ne postoji, filtar ga ne spašava). K2 trend dolara: −0,01 %, p 0,52, polovice
+0,20 / −0,22 %.

## Krug 130 — prelijevanje s dionica i nafte na valute sljedeći dan (dnevno, FRED), predregistrirano 2026-12-10
Zatvaranje NASDAQ100 i WTI (16:00 / 14:30 NY) poznato je prije podnevnog NY tečaja sljedećeg dana (FRED H.10).
- **L1 rizik:** ako je NDX dnevni povrat dana t > 0 → long AUDJPY (DEXUSAL × DEXJPUS) od podneva t+1 do podneva
  t+2, inače short.
- **L2 nafta:** ako je WTI dnevni povrat dana t > 0 → long CAD prema USD od podneva t+1 do podneva t+2, inače short.
Trošak 0,02 % po jedinici promjene pozicije (cross 0,03 %). Test **2013-01 → 2026-11**. K = 2 → α = 0,025.
**Prolaz (po pravilu, mjesečni zbroj):** Ø > 0, jednostrani p < α, obje polovice > 0, ≥ 60 % godina > 0, Sharpe > 0,3,
Ø iznad 95. percentila kontrole (nasumični dnevni predznak).

**Ishod kruga 130 (2026-12-10): 0 od 2 prolazi.** L1 NDX → AUDJPY: −0,71 % mjesečno neto (bruto −0,08 %), p 0,998;
L2 WTI → CAD: −0,54 % neto (bruto −0,13 %). Prelijevanja sljedeći dan nema (bruto ≈ 0 ili blago negativno), a
dnevna promjena pozicije košta ~0,6 % mjesečno.

## Krug 131 — prediktori iz krivulje prinosa za valute (Ang i Chen 2010), predregistrirano 2026-12-10
Rad nije dostupan za čitanje iz ovog okruženja (host blokiran), pa je **smjer određen ekonomskom logikom prije
izračuna**: rast kratke stope (jastrebovska centralna banka) → valuta jača; ravna krivulja (visoka kratka stopa u
odnosu na dugu) ide uz carry → valuta jača. Mjesečno, 10 valuta (9 G10 + USD s nultim spot povratom), vrijednosti
stopa s kašnjenjem od jednog mjeseca, povrat = spot + razlika 3-mj. stopa/12, long top 3, short bottom 3.
- **Y1:** sortiranje po promjeni 3-mj. stope zadnja 3 mjeseca (long najveći rast).
- **Y2:** sortiranje po nagibu (10 g. − 3 mj.; long najniži nagib).
Trošak 0,02 % po jedinici promjene. Test **2013-01 → 2026-11**. K = 2 → α = 0,025. Prolaz kao krug 129 (Ø > 0,
p < α, obje polovice > 0, ≥ 60 % godina > 0, iznad 95. percentila kontrole s nasumičnim 3+3, Sharpe > 0,3).

**Ishod kruga 131 (2026-12-10): 0 od 2 prolazi (Y1 blizu).** Y1 promjena stope: +0,19 % mjesečno (2,2 % god.),
p **0,051** (prag 0,025), Sharpe 0,44, iznad kontrole (p95 0,16 %), ali 8/14 godina (57 % < 60 %) i druga polovica
samo +0,01 % → ne prolazi; nema neovisnih podataka za ponovnu provjeru. Y2 ravna krivulja: +0,03 %, p 0,40.

## Krug 132 — preokret oko londonskog fiksinga (WM/R 16:00, Evans 2018; Melvin i Prins 2015), predregistrirano 2026-12-10
Svaki radni dan (ne samo kraj mjeseca kao krug 114). HistData M1 2022–2025, troškovi `engine.costs`.
- **F1 FX:** EURUSD i GBPUSD: pomak 15:30 → 15:59 London; na 16:01 ulaz suprotno od tog pomaka, izlaz 17:00 London.
  Samo ako je |pomak| ≥ 0,05 %.
- **F2 zlato:** XAUUSD isto oko LBMA PM aukcije (15:00 London): pomak 14:30 → 14:59, ulaz 15:01 suprotno, izlaz 16:00.
K = 2 → α = 0,025. **Prolaz:** n ≥ 200, Ø neto > 0, p < α, (F1: oba para > 0), obje polovice > 0, ≥ 3/4 godine > 0.
HistData već korišten → prolaz je samo kandidat za forward test.

**Ishod kruga 132 (2026-12-10): 0 od 2 prolazi.** F1 FX fiksing: n 1049, −0,018 % neto (bruto ≈ 0), 0/4 godine.
F2 zlato PM aukcija: n 690, −0,005 % neto (bruto +0,019 %, trošak ga pojede), 2/4 godine.

## Krug 133 — pairs trading srodnih valuta (AUD/NZD, CAD/NOK, SEK/NOK), dnevno FRED, predregistrirano 2026-12-10
Valute sličnih gospodarstava (robne, skandinavske) kreću se zajedno; odstupanje omjera bi se trebalo vratiti.
Omjer = USD vrijednost valute A / USD vrijednost valute B (FRED podnevni). z = (log omjer − SMA60) / std60.
Ulaz idući dan kad |z| ≥ 2 (short skupa strana omjera), izlaz idući dan nakon što z prijeđe 0 ili nakon 20 dana.
Trošak 0,06 % po krugu (cross). Test **2013-01 → 2026-11**.
**Prolaz (sva 3 para skupa, po tradeu):** n ≥ 60, Ø > 0, p < 0,05, svaki par Ø > 0, obje polovice > 0, ≥ 60 % godina
> 0, Ø bez top 5 > 0.

**Ishod kruga 133 (2026-12-10): pada.** n 211, Ø −0,09 % po tradeu, p 0,76; AUDNZD −0,11, CADNOK +0,12, SEKNOK
−0,28 %; 6/14 godina. Omjeri srodnih valuta se nakon 2σ odstupanja ne vraćaju pouzdano.

## Krug 134 — strojno učenje na forexu: walk-forward ridge model, 9 G10 valuta dnevno, predregistrirano 2026-12-10
„AI bot“ pristup, jedan unaprijed zaključan model (bez biranja). Cilj: sutrašnji povrat valute prema USD (podne →
podne). Značajke (poznate prije podneva t+1, standardizirane na trening skupu): povrat valute 1/5/20/60 dana,
razlika 3-mj. stopa i njezina promjena 3 mj. (mjesečno, s kašnjenjem), VIX razina i promjena 5 dana, NDX povrat
1/5 dana, WTI povrat 5 dana, dan u tjednu (4 dummyja). Jedan zajednički (panel) ridge model, λ = 10 × broj uzoraka
× 1e-3, učenje na svim podacima od 2000. do kraja prethodne godine, ponovno učenje svake godine.
Pozicija: sign(predikcija) ako |predikcija| > 20. percentil |predikcija| treninga, inače bez pozicije.
Trošak 0,02 % po jedinici promjene. Test **2013-01 → 2026-11**.
**Prolaz (portfelj 9 valuta, mjesečno):** Ø > 0, p < 0,05, obje polovice > 0, ≥ 60 % godina > 0, Sharpe > 0,3,
≥ 6/9 valuta Ø > 0.

**Ishod kruga 134 (2026-12-10): pada.** Walk-forward ridge 2013–2026: −0,37 % mjesečno (−4,5 % god.), p 0,998,
Sharpe −0,79, 3/14 godina, pogodak smjera 49,2 %, svih 9 valuta < 0. Model ne nalazi ništa iznad šuma; troškovi
dnevnog trgovanja ga guraju u minus.

## Krug 135 — SVJEŽI podaci: sve dosadašnje FX/zlato strategije na 2021. i 2026. (Binance), predregistrirano 2026-12-10
Korisnik je pristao na test na neiskorištenim podacima. Binance spot EURUSDT (≈ EURUSD; likvidan od kraja 2020.),
GBPUSDT (od 2023-10) i PAXGUSDT (≈ zlato), 1-min svijeće skinute s data-api.binance.vision. **Razdoblja koja ni jedan
krug nije vidio:** 2021-01-01 → 2021-12-31 i 2026-01-01 → 2026-11-30 (HistData je 2022–2025). Vikendi se izbacuju
(`engine.data.drop_weekend`), troškovi kao za FX brokera: EURUSD/GBPUSD/XAUUSD iz `engine.costs` (ne Binance naknade).
Tržišta: EURUSD 2021 i 2026, GBPUSD 2026, XAUUSD 2021 i 2026. SMT par EURUSD↔GBPUSD samo 2026 (2021 bez para →
konfiguracije koje traže SMT tamo nemaju signala).
**Ispravak prije ikakvog računa (2026-12-10, dostupnost podataka):** GBPUSDT je na Binanceu postojao 2021. (524 607 min), a 2026. ga više nema (0 svijeća). Zato: GBPUSD **2021** umjesto 2026, a SMT par EURUSD↔GBPUSD samo 2021. (2026. bez para). Kriteriji prolaza se ne mijenjaju.
**Blokovi (sve konfiguracije, bez biranja):**
- **A:** svih 985 konfiguracija motora iz krugova 1–23 (Markova strategija sve verzije, Quarterly Theory, ICT combo,
  ICT 2022, Silver Bullet, Judas, CRT, ORB, Donchian, Bollinger …).
- **B:** 174 ICT modela kruga 66 (M5). **C:** 2 664 konfiguracije kruga 70 (Markov HTF bias × ICT ulazi).
**Prolaz konfiguracije:** n ≥ 50 (sva tržišta zajedno), Ø neto R > 0, BH-FDR q = 0,10 unutar bloka (jednostrani p),
Ø > 0 u **obje** godine (2021 i 2026), Ø bez 5 najboljih > 0; B i C još Ø > Ø kontrole (zrcaljeni smjer).
PF > 2 ili win > 70 % → ručna provjera. Prolaz → papirnati signal (NEPOTVRĐENO).

## Krug 136 — tjedno pravilo kruga 119 na altcoinima bez pristranosti preživljavanja (predregistrirano 2026-12-10)
Povod: noćna potraga (korisnik traži puno strategija). Ako je tjedni time-series momentum stvaran, mora raditi i na
coinovima koje krug 119 nije vidio. Svemir **iz kruga 51** (715 Binance USDT spot parova, 192 ugašena; svaki dan top 50
po 30-dnevnom prometu, ≥ 120 dana povijesti), **bez BTCUSDT i ETHUSDT**. Ugašeni coin zatvara se na zadnjoj cijeni.
- Svake nedjelje (zatvaranje UTC), za svaki coin u svemiru: povrat zadnjih 7 dana > 0 → drži idući tjedan, inače
  gotovina. Portfelj: težina 1/N po coinu u svemiru (dio koji je "gotovina" ne zarađuje). Trošak 0,09 % po strani na
  stvarni promet težina.
- Mjerilo: isti svemir jednako ponderiran, uvijek uložen (bez troška).
- Period **2019-01-06 → 2026-11-29** (isti kao 119), jedan test (K = 1).
**Prolaz (sve):** Ø tjedni neto > 0, jednostrani p < 0,05, Sharpe neto > Sharpe mjerila, obje polovice > 0, ≥ 5 od 8
godina > 0, bez 5 najboljih tjedana Ø > 0, Ø iznad 95. percentila kontrole (500 × nasumično držanje svakog coina s
istim udjelom držanih coinova taj tjedan). Informativno: long/short varijanta, najveći pad. Prolaz → papirnati tjedni
signal (NEPOTVRĐENO).

**Ishod kruga 136 (2026-12-10): PADA.** 412 tjedana, Ø ≈ 45 altcoina u svemiru, izloženost 47 %: Ø neto **+0,49 %**
tjedno, p 0,069 (> 0,05), Sharpe 0,53 vs 0,24 mjerilo, polovice +1,10 / **−0,13 %**, godine 2019 +16, 2020 +120,
2021 +160, **2022 −68**, 2023 +29, 2024 +47, **2025 −44, 2026 −57 %** (5/8 > 0), bez top 5 +0,14 %, kontrola
(nasumično držanje s istim udjelom) Ø +0,47 % / p95 +0,56 % → pravilo **nije bolje od nasumičnog smanjenja
izloženosti**; najveći pad −79 % (mjerilo −98 %). Long/short (info) +0,58 %, p 0,058. Zaključak: na altcoinima
tjedni signal ne bira tjedne bolje od slučaja; prednost kruga 119 ostaje ograničena na BTC/ETH.

## Krug 137 — noćni skup 6 novih hipoteza (indeksi, forex, kripto, zlato), predregistrirano 2026-12-10, prije izračuna
Povod: korisnik traži strategije za sve klase. Svaka hipoteza je **nova** (nije bila u krugovima 1–136), pravila su
fiksna, bez podešavanja. Glavni p svih 6 ide u **BH-FDR q = 0,05**; prolaz = BH prolaz + sve dodatne provjere.
- **H1 indeksi — "Turnaround Tuesday":** NASDAQ-100 (FRED) 2009-01 → 2026-11. Ponedjeljak zatvara ispod prethodnog
  trgovinskog dana → long od zatvaranja ponedjeljka do zatvaranja utorka (samo kad je sljedeći trgovinski dan utorak).
  Trošak 0,03 % + 0,02 % noć. Dodatno: n ≥ 100, obje polovice > 0, bez 5 najboljih > 0, Ø iznad 95. percentila
  kontrole (1000 × isti broj nasumičnih jednodnevnih drži), S&P 500 2017–2026 Ø > 0.
- **H2 forex — tjedni presječni preokret:** 9 valuta prema USD (FRED, krug 73), petak → petak, long 3 najveća gubitnika
  prošlog tjedna, short 3 najveća dobitnika; povrat = promjena tečaja + razlika kamata / 52; trošak 0,02 % po strani na
  promet. 2013-01 → 2026-11. Dodatno: Sharpe > 0,3, polovice > 0, bez 5 najboljih > 0, iznad 95. percentila 200
  nasumičnih rangiranja.
- **H3 forex — kombinacija carry + momentum + vrijednost** (Asness, Moskowitz, Pedersen 2013; Kroencke i sur. 2014):
  mjesečno, težina = prosjek rang-težina (zbroj 0) triju signala: razlika kamata, 12-mjesečni ukupni povrat, −5-godišnja
  promjena log realnog tečaja (CPI s 2 mj. kašnjenja, kao krug 82). Povrat i troškovi kao krug 98 (0,02 % po strani +
  0,5 %/god. na bruto izloženost). Test 2013-01 → 2025-03; trening do 2012 samo Sharpe > 0. Dodatno: Sharpe > 0,3,
  ≥ 7/12 godina > 0, bez 5 najboljih > 0, iznad 95. percentila 200 permutacija.
- **H4 kripto — BTC vodi altcoine:** svemir kruga 136 (top 50 bez BTC/ETH, ugašeni uključeni). Ako je BTC dan t zatvorio
  iznad dana t−1 → drži jednako ponderiranu košaru altcoina od zatvaranja t do t+1, inače gotovina. Trošak 0,09 % po
  strani na promet. 2019-01 → 2026-11. Dodatno: Sharpe > Sharpe košare, polovice > 0, ≥ 5/8 godina > 0, bez 5 najboljih
  > 0, iznad 95. percentila kontrole (500 × nasumični dani s istim udjelom).
- **H5 kripto — volatilnošću upravljan BTC i ETH** (Moreira i Muir 2017, na kriptu neisprobano): težina dana t+1 =
  min(2, medijan dosadašnje 30-dnevne varijance / trenutna 30-dnevna varijanca); trošak 0,09 % po strani na |Δtežine|,
  financiranje 10 %/god. na dio iznad 1. 2019-01 → 2026-11. Glavni p = blok-bootstrap p (Sharpe upravljan − Sharpe
  kupi-i-drži > 0, BTC+ETH prosjek). Dodatno: razlika Sharpea > 0 na oba coina i u obje polovice.
- **H6 zlato — realni prinosi:** PAXG (Binance dnevno, od 2020-09) do 2026-11. Ako je 10-godišnji realni prinos (FRED
  DFII10) pao u zadnjih 20 trgovinskih dana → drži zlato idući dan, inače gotovina. Trošak 0,05 % po strani.
  Dodatno: Sharpe > kupi-i-drži, polovice > 0, bez 5 najboljih > 0, iznad 95. percentila kontrole (500 × nasumični dani).
Svaki prolaz → papirnato praćenje (NEPOTVRĐENO). PF > 2 ili win > 70 % → ručna provjera.

**Ishod kruga 137 (2026-12-10): 0 od 6 prolazi** (BH-FDR q 0,05; nijedan p_adj < 0,05).
| H | rezultat | p (p_adj) | zašto pada |
|---|---|---|---|
| H1 Turnaround Tuesday NDX 2009–26 | n 351, Ø +0,13 %, win 53 %, S&P 500 +0,22 % | 0,043 (0,26) | BH; ispod kontrole (p95 +0,14 %) — samo drift indeksa |
| H2 FX tjedni preokret 2013–26 | 726 tj., Ø −0,02 %, Sharpe −0,20 | 0,77 | negativno |
| H3 FX carry+mom+vrijednost 2013–25 | 103 mj., Ø −0,06 %, Sharpe −0,21 (trening +0,17), 3/9 god. | 0,73 | negativno nakon objave |
| H4 BTC vodi altcoine | 2890 dana, Ø −0,14 %/dan, Sharpe −0,88 vs košara 0,25 | 0,99 | promet pojede sve, i bruto slabo |
| H5 vol-upravljan BTC/ETH | Sharpe 0,79 vs 0,88 kupi-i-drži | 0,71 | gori od kupi-i-drži na oba coina |
| H6 zlato kad realni prinosi padaju | 2282 dana, Ø +0,017 %/dan, Sharpe 0,50 vs 0,60 kupi-i-drži | 0,10 (0,31) | BH; Sharpe ispod kupi-i-drži |
Napomena: H3 ima 103 mjeseca testa (ne 147) jer kombinacija traži sva tri signala za sve valute (JPY CPI zastario).

## Krug 138 — noćni lov: 1 800 nasumičnih dnevnih pravila na indeksima, forexu i kriptu (predregistrirano 2026-12-10, prije izračuna)
Povod: korisnik traži "kombiniraj, pokušavaj" cijelu noć. Gramatika Lova na strategije (krug 38, `lab/hunt.py`):
1–3 uvjeta iz {proboj n, EMA trend, RSI ispod, RSI iznad, momentum, squeeze, pullback}, smjer long / short / oba
(zrcalno), stop 1–4 × ATR(14), cilj 0 / 1,5 / 2 / 3 R, vremenski izlaz 3–60 dana; ulaz na idućem otvaranju.
Ideje generira **samo** nasumični generator (sjeme 138), **600 po klasi**, dnevne svijeće:
- **Indeksi** (FRED, samo zatvaranje → O = H = L = C, ATR iz promjena zatvaranja; ulaz/izlaz na zatvaranju):
  NASDAQ-100 (1986+), S&P 500 (2016+), DJIA, Nikkei 225, 8 Nasdaq indeksa zemalja (2001+). Trošak 0,03 % po krugu +
  0,02 % po kalendarskoj noći. Podjela: trening < 2010, validacija 2010–2017, **test 2018-01 → 2026-11**.
- **Forex** (FRED, 9 valuta prema USD, od 1990., samo zatvaranje kao gore): trošak 0,02 % + 0,01 %/noć, ista podjela.
- **Kripto** (Binance dnevni OHLC, 15 coinova s poviješću od 2017./18., uklj. ugašeni EOS): trošak 0,18 % po krugu,
  funding se ne modelira. Podjela: trening < 2021, validacija 2021–2022, **test 2023-01 → 2026-11**.
- **Zlato:** dugi dnevni podaci nisu dostupni (PAXG tek od 2020.) → **ne testira se**.
**Sito (kao krug 38/43):** trening n ≥ 100 i Ø neto R > 0 → validacija n ≥ 50 i Ø > 0 → stabilnost (≥ 2/3 susjeda
±20 % parametara Ø > 0 na treningu + validaciji) → sreća (200 premještanja signala u validaciji, p < 0,05) → **test:
n ≥ 50, Ø > 0, BH-FDR q = 0,05 preko svih ideja te klase koje su stigle do testa**. PF > 2 ili win > 70 % → ručna
provjera. Prolaz → papirnato praćenje, NEPOTVRĐENO. Sve ideje i rezultati u `lab/output/hunt138/`.

## Krug 139 — noćni lov 2: proširena gramatika, 3 000 pravila po klasi (predregistrirano 2026-12-10, prije izračuna)
Isto kao krug 138 (podaci, troškovi, podjele, sito), ali: gramatika dodaje **4 nova uvjeta** — n (2–6) uzastopnih
nižih zatvaranja, zatvaranje = najniže zatvaranje zadnjih n (5–60) dana, zatvaranje iznad SMA n (20–250), dan u tjednu
signala (pon–pet); sve zrcalno za short. **3 000 ideja po klasi** (indeksi, forex; kripto 1 500 jer je sporiji),
sjeme 139. **BH-FDR q = 0,05 kumulativno** preko svih ideja te klase koje su stigle do testa u krugovima 138 i 139
(test razdoblje se ponovno koristi, pa se popravak računa na cijelom bazenu, ne samo unutar kruga). Ostalo isto:
n ≥ 50 na testu, Ø > 0; PF > 2 ili win > 70 % → ručna provjera; prolaz → papirnato, NEPOTVRĐENO.

## Krug 140 — lov na 4-satnim svijećama: zlato (PAXG) i forex (EURUSDT, GBPUSDT), predregistrirano 2026-12-10, prije izračuna
Zlato i forex nemaju duge dnevne OHLC podatke, ali Binance ima 4-satne svijeće PAXGUSDT (od 2020-08), EURUSDT (od
2020-01) i GBPUSDT (2020-07 → 2023-12, ugašen). Subote i nedjelje (UTC) se izbacuju (broker je zatvoren).
Gramatika i sito kao krug 139 (11 uvjeta, stop 1–4 × ATR(14), cilj 0/1,5/2/3 R, max 3–60 svijeća, ulaz na idućem
otvaranju). Troškovi kao broker (`engine.costs`): zlato 0,025 % po krugu + 0,02 % po noći, EUR/GBP 0,016 % + 0,01 % po
noći. Podjela: trening < 2023, validacija 2023–2024, **test 2025-01 → 2026-11** (GBP samo trening/validacija).
Klase: **zlato** (PAXG) i **forex** (EUR + GBP), **2 000 ideja po klasi**, sjeme 140; minimum tradeova 100 / 50 / 50;
BH-FDR q = 0,05 preko ideja klase koje stignu do testa. PF > 2 ili win > 70 % → ručna provjera. Prolaz → papirnato,
NEPOTVRĐENO. Napomena: HistData 2022–25 (XAUUSD, EURUSD) je u ranijim krugovima korišten za druga pravila; nasumična
pravila ovdje su nova, ali test 2025 nije potpuno "neviđeno" razdoblje.

## Krug 141 — lov na valutama tržišta u razvoju, dnevno (predregistrirano 2026-12-10, prije izračuna)
Gramatika, sito i podjela kao krug 139 (trening < 2010, validacija 2010–2017, **test 2018-01 → 2026-11**). Tržišta:
9 valuta prema USD iz FRED-a od 1995. (BRL, INR, MYR, MXN, ZAR, SGD, TWD, THB, KRW; HKD isključen jer je vezan),
cijena = USD po jedinici lokalne valute (long = jača lokalna valuta), samo zatvaranje kao krug 138. Trošak 0,05 % po
krugu + 0,02 % po kalendarskoj noći (konzervativno, carry se ne uračunava). **2 000 ideja**, sjeme 141, BH-FDR
q = 0,05 preko ideja koje stignu do testa. Prolaz → papirnato, NEPOTVRĐENO.

**Ishod kruga 140 (2026-12-10): zlato 2 prolaza, forex 0.**
- **Zlato (PAXG H4), 2 000 ideja:** 1 969 palo na treningu (premalo tradeova na jednom tržištu), 4 do testa.
  - **#186 PROLAZI:** LONG kad je EMA10 iznad EMA95; stop 3,67 × ATR, cilj 1,5 R, max 8 svijeća (≈ 1,3 dana trgovanja).
    Trening n 200, Ø +0,001 R; validacija n 224, +0,042 R; **test 2025–26 n 212, Ø +0,094 R, p 0,0074**, win 53 %,
    PF 1,56; stabilnost 10/10 susjeda, sreća p 0,010.
  - **#993 PROLAZI nakon ručne provjere** (PF 2,28 > 2): LONG i SHORT na proboj najvišeg high-a / najnižeg low-a
    zadnjih 22 svijeće; stop 3,96 × ATR, cilj 1,5 R, max 8 svijeća. Trening +0,004 R (n 123); validacija +0,073 R
    (n 118); **test n 134, Ø +0,166 R, p 0,0001**, win 61 %. Provjera: razina proboja je iz svijeća prije signala,
    ulaz na idućem otvaranju, SL prije TP-a u istoj svijeći → nema budućih podataka; long +0,20 R (79), short +0,12 R (55).
  - Kontrola u testu (informativno, nakon presude): premještanje signala unutar 2025–26, 300 ×: #186 kontrola Ø +0,033 /
    p95 +0,054 R (p 0,003); #993 kontrola −0,004 / p95 +0,059 R (p 0,003) → bolje od slučajnog tajminga, ne samo drift.
  - **Upozorenje:** jedno tržište, test u izrazito trendovskom razdoblju (PAXG +37 % u testu); na treningu 2020–22
    obje su ≈ 0 R. Oba pravila su ista obitelj (praćenje trenda zlata na H4). NEPOTVRĐENO, samo papirnato.
- **Forex (EURUSDT + GBPUSDT H4), 2 000 ideja:** 49 do testa, **0 prolaza** (najbolji p 0,095).

## Krug 142 — lov na 1-satnim svijećama: zlato (PAXG) i forex (EUR, GBP, AUD prema USDT), predregistrirano 2026-12-11, prije izračuna
Kao krug 140, ali 1-satne svijeće (max 3–60 svijeća) i forex s tri para (EURUSDT 2020-01+, GBPUSDT 2020-07 → 2023-12,
AUDUSDT 2020-08 → 2023-06; ugašeni parovi samo trening/validacija). Subote i nedjelje izbačene; troškovi kao krug 140.
Podjela: trening < 2023, validacija 2023–2024, **test 2025-01 → 2026-11**. **2 000 ideja po klasi**, sjeme 142.
**BH-FDR q = 0,05 kumulativno** s krugom 140 iste klase (zlato H1 + H4; forex H1 + H4), jer se isto test razdoblje
ponovno koristi. Prolaz → papirnato, NEPOTVRĐENO.

**Ishod kruga 138 (2026-12-11): indeksi 0 / 600, forex 0 / 600, kripto 22 / 600 (21 prolaz + 1 nakon ručne provjere).**
- Indeksi: 8 ideja do sreće/testa, 4 do testa, sve pale. Forex: 2 do testa, obje pale.
- Kripto (test 2023-01 → 2026-11, 15 coinova): **svih 22 su ista obitelj — praćenje trenda / momentum, uglavnom LONG**
  (rast zadnjih n dana > x %, RSI(8–15) iznad 58–74, proboj najvišeg high-a 15–79 dana, EMA17 > EMA33, niska
  volatilnost). Najbolji po testu: #157 LONG kad je rast zadnjih 32 dana > 6,7 % (test n 507, +0,68 R, p 0,002,
  win 24 %, PF 1,88); #27 LONG kad je RSI(13) > 70 (n 272, +0,56 R, p 3·10⁻⁷, PF 2,0); #417 proboj 35-dnevnog high-a
  (n 224, +0,38 R, p 0,0007); #387 EMA17 > EMA33 (n 987, +0,07 R, p 0,0001). Popis svih: `lab/output/hunt138/kripto.json`.
- #169 (PF 2,36) ručna provjera: momentum, proboj i EMA koriste samo svijeće ≤ t, ulaz na otvaranju t+1 → bez budućih
  podataka → prolaz.
- Ocjena: potvrđuje krug 51 (kripto trend) s drugim pravilima; to **nije 22 neovisne strategije** nego jedna pojava.
  Kontrola tajminga u testu: vidi noćni pregled (`lab/output/night_report.json`).

**Ishod kruga 139 (indeksi, forex): 0 / 3 000 i 0 / 3 000.** Indeksi: 73 ideje do testa u bazenu 138+139, nijedna
ne prolazi BH; forex 19 do testa, nijedna. (Kripto 139 se još računa.)

**Ishod kruga 141 (EM valute): 0 / 2 000** (1 ideja do testa, pala).

## Krugovi 143 i 144 — lov s vanjskim uvjetima (indeksi + indeks volatilnosti; forex + VIX, carry, dionice), predregistrirano 2026-12-11, prije izračuna
Gramatika kruga 139 + novi uvjeti (X = vanjska serija poznata na zatvaranju dana t):
- `x_above` / `x_below`: X iznad / ispod svoje SMA(n), n 5–100 (isti za long i short — filtar režima);
- `x_z_high` / `x_z_low`: z-vrijednost X u prozoru n (20–250) iznad z / ispod −z, z 0,5–3 (filtar režima);
- samo forex: `carry` — smjer pozicije prema razlici 3-mj. kamata (long ako je strana kamata > USD, short ako je
  manja; IR3TIB01 mjesečno, poznata od idućeg mjeseca); `eq_mom` — NASDAQ Composite rast zadnjih n (5–120) dana > 0.
- **Krug 143, indeksi:** NDX + VXN (2001+), S&P 500 + VIX (2016+), DJIA + VXD (2016+); X = vlastiti indeks
  volatilnosti. Troškovi kao krug 138. Podjela: trening < 2012, validacija 2012–2018, **test 2019-01 → 2026-11**.
- **Krug 144, forex:** 9 valuta kao krug 138 (1990+), X = VIX. Podjela kao krug 138 (test 2018–2026).
- **2 000 ideja po krugu**, sjeme 143 / 144; sito kao krug 139; **BH-FDR q = 0,05 kumulativno** s ranijim bazenom iste
  klase (indeksi: 138 + 139 + 143; forex: 138 + 139 + 144). Prolaz → papirnato, NEPOTVRĐENO.

**Ishod kruga 135 (2026-12-11): 0 prolaza u sva tri bloka** (EURUSD 2021 + 2026, GBPUSD 2021, XAUUSD/PAXG 2021 + 2026).
| Blok | konfiguracija izvršeno | tradeova | s n ≥ 50 | od toga Ø > 0 | Ø R svih tradeova | prolaz |
|---|---|---|---|---|---|---|
| A motor (Markova strategija sve verzije, QT, ICT, ORB, CRT, Donchian …) | 927 od 985 (58 bez signala / greška podataka) | 507 101 | 687 | 46 (7 %) | **−0,19 R** | 0 |
| B ICT zoo kruga 66 | 198 | 81 871 | 193 | **0** | **−0,35 R** | 0 |
| C Markov bias × ICT ulazi (krug 70) | 2 661 | 427 210 | 1 711 | 122 (7 %) | **−0,34 R** | 0 |
- Najbolji po p (ne prolaze BH): A `daily_mr` n 19 (+0,28 R, p 0,035), `ma_cross` n 40; C `h4|fvg_last|any|m15|breaker|kz|liq`
  n 62, +0,45 R, p 0,006 (BH treba ≈ 0,00004 za 2 661 konfiguraciju). Udio pozitivnih (7 %) manji je nego što bi dao
  čisti slučaj uz trošak — strategije u prosjeku gube i na neviđenim godinama.
- **Zaključak:** na podacima koje nitko nije vidio (2021. i 2026.) potvrđeno je ono što su pokazali krugovi 1–134 —
  Markova strategija, ICT/SMC modeli i Quarterly Theory na forexu i zlatu nemaju prednost nakon troškova.

### Forward test noćnih pobjednika (predregistrirano 2026-12-11, prije prvog signala)
`app/services/night_hunt.py` prati **svako** pravilo s popisa `lab/output/night_winners.json` (generira
`lab/night_winners.py` iz krugova 138–144; samo pravila na Binance podacima — kripto dnevno, PAXG i EURUSDT 4 h / 1 h),
pravila nepromijenjena, troškovi kao u lovu. Papirnati tradeovi od signala na ili nakon **2026-12-12**; svaki sat u :11.
**Prolaz po pravilu:** ≥ 30 zatvorenih papirnatih tradeova, Ø neto R > 0, jednostrani p < 0,05; **pad:** Ø ≤ 0 nakon 30.
Push: jedan zbirni po klasi i svijeći. Samo signal i push, nikakvi nalozi. NEPOTVRĐENO.

**Ishod kruga 142 — zlato H1: 0 / 2 000** (19 do testa; kumulativni BH bazen s H4 = 23, nijedna nova ne prolazi).
(Forex H1 se još računa.)

**Ishod kruga 143 — indeksi s indeksom volatilnosti: 0 / 2 000.** 75 ideja palo na testu sreće, 10 do testa; u
kumulativnom bazenu (138 + 139 + 143 = 83) nijedna ne prolazi BH.
**Ishod kruga 144 — forex s VIX-om, carryjem i NASDAQ trendom: 0 / 2 000.** 35 do testa, bazen 54, nijedna ne prolazi.
→ Zbirno za indekse: 5 600 nasumičnih dnevnih pravila (138, 139, 143), 0 novih prolaza. Za forex: 9 600 dnevnih
(138, 139, 141, 144) + 2 000 H4 (140), 0 prolaza.

## Krug 145 — prodaja puta (= pokriveni call) na indeksima, model kao krug 127 (predregistrirano 2026-12-11, prije izračuna)
Povod: indeksi imaju samo RSI(2) i VRP; ovo je drugačiji profil (bikovski, premija + rast indeksa). Svakih 30
kalendarskih dana (bez preklapanja) prodaja 30-dnevnog ATM puta: premija = 0,4 × σ × √(dani/365), σ = 0,93 × indeks
volatilnosti (kao 127), isplata = max(0, 1 − S30/S0), trošak 0,10 % od S po ciklusu. Pokriveni call (long indeks +
kratki ATM call) ima istu isplatu (put-call paritet, bez kamata i dividendi) → jedan test (K = 1). Kamata na kolateral
se ne računa (konzervativno). Tržišta: NDX/VXN (2001+), SPX/VIX i DJIA/VXD (2016+), skupno po ciklusima.
**Prolaz (sve):** n ≥ 40, Ø > 0, jednostrani p < 0,05, svako tržište Ø > 0, obje polovice > 0, ≥ 60 % godina > 0,
bez 3 najbolja > 0, **Sharpe po ciklusu > Sharpe kupi-i-drži istog indeksa u istim ciklusima**, i robusnost: uz
σ = 0,90 × indeks i trošak 0,15 % Ø i dalje > 0. Najgori ciklus i najveći pad se objavljuju. Prolaz → papirnato
(NEPOTVRĐENO), uz upozorenje o riziku repa.

**Ishod kruga 145 (2026-12-11): PROLAZI (9/9) nakon ručne provjere (win 78 % > 70 %).** 550 ciklusa (NDX 2001–2026,
SPX i DJIA 2016–2026): Ø **+0,66 % od S** po 30 dana (premija Ø 2,4 %), p 1,4·10⁻⁶, win 78 %, PF 1,73; NDX +0,59 /
SPX +0,82 / DJIA +0,70 %; polovice +0,50 / +0,83 %; 22/26 godina > 0; bez 3 najbolja +0,63 %; Sharpe po ciklusu
**0,20 vs 0,17 kupi-i-drži** (indeksi u istim ciklusima Ø +1,01 / +1,07 / +0,87 %); robusnost (σ 0,90 ×, trošak
0,15 %) +0,54 %; najgori ciklus **−21,7 %** (NDX, ožujak 2001.), najveći pad (1/3 nominala po tržištu) −15,5 %.
- Ručna provjera: premija iz indeksa volatilnosti i cijene na zatvaranju t0, isplata iz cijene na t0 + 30 dana → nema
  budućih podataka; visok win je svojstvo kratkih opcija (mnogo malih dobitaka, rijetki veliki gubici), ne greška.
- **Ocjena:** to je uglavnom **izloženost indeksu** (beta) uz premiju volatilnosti: manji prosječni povrat od samog
  indeksa, ali nešto bolji omjer povrata i rizika. Nije neovisno od kruga 127 (ista premija). Model cijene opcije, ne
  stvarne cijene → NEPOTVRĐENO.

## Krug 146 — prodaja puta na zlatu i EUR/USD (isti model kao 145), predregistrirano 2026-12-11, prije izračuna
Pravilo, premija (0,4 × 0,93 × indeks volatilnosti × √(dani/365)), trošak 0,10 % i provjere **identični krugu 145**,
zasebno po tržištu, K = 2 → α = 0,025: **zlato** = PAXG (Binance dnevno, 2020-09+) s GVZ (FRED GVZCLS); **EUR/USD** =
FRED DEXUSEU s EVZ (EVZCLS, 2007–2025). Kriterij "svako tržište" otpada (jedno tržište po testu). Prolaz →
papirnato, NEPOTVRĐENO.

**Ishod kruga 146 (2026-12-11): oba padaju.** Zlato (75 ciklusa 2020–26): Ø +0,30 %, p 0,18, Sharpe 0,11 vs 0,17
kupi-i-drži (zlato je samo raslo Ø +0,99 %/ciklus) → prodaja puta lošija od držanja. EUR/USD (208 ciklusa 2007–25):
Ø −0,10 %, p 0,82 — premija na EVZ ne pokriva kretanja (isto kao krug 127).

### Forward test kruga 145 (predregistrirano 2026-12-11, prije prvog ciklusa)
U `app/services/index_vrp.py` uz straddle se prati i **samo put** u istim ciklusima (od 2026-12-11, NDX/SPX/DJIA,
σ = 0,93 × indeks, trošak 0,10 %). **Prolaz:** ≥ 36 zatvorenih ciklusa, Ø > 0, p < 0,05; **pad:** Ø ≤ 0 nakon 36.
Samo signal i push, nikakvi nalozi.

**Ishod kruga 142 — forex H1 (EUR, GBP, AUD): 0 / 2 000** (106 do testa; kumulativni bazen s H4 = 155, nijedna ne
prolazi BH). Zbirno forex noćas: **13 600 pravila, 0 prolaza**.

## Krug 147 — lov na 4-satnim svijećama: kripto (15 coinova kruga 138), predregistrirano 2026-12-11, prije izračuna
Gramatika i sito kruga 139 (trening n ≥ 100 i Ø > 0 → validacija n ≥ 50 i Ø > 0 → stabilnost ≥ 2/3 susjeda → sreća
200 miješanja, p < 0,05 → test), H4 svijeće s Binance data-api (2019-01 → 2026-11, samo zatvorene), 15 coinova kao
krug 138 (gdje postoji par). Trošak 0,18 % po krugu (kao kripto dnevno), bez swapa. Podjela kao kripto 138: trening
< 2021, validacija 2021–2022, **test 2023-01 → 2026-11**. **600 ideja** (H4 je 6× sporiji od dnevnog), sjeme 147. **BH-FDR q = 0,05 kumulativno**
s kriptom 138 i 139 (isto test razdoblje, isti coinovi). PF > 2 ili win > 70 % → ručna provjera. Prolaz →
papirnato, NEPOTVRĐENO. Unaprijed očekivanje: prolazi, ako ih bude, bit će ista trend obitelj kao 138 (nije neovisno).

## Krug 148 — tjedni lov: forex (9 G10 valuta, FRED) i indeksi (12 indeksa kruga 138), predregistrirano 2026-12-11, prije izračuna
Iste serije kao krug 138, pretvorene u **tjedne svijeće** (zatvaranje petka, O=H=L=C jer FRED daje samo zatvaranje;
signal na zatvaranju tjedna t, ulaz po cijeni svijeće t+1, tj. zatvaranje sljedećeg tjedna — isti mehanizam kao krug 138). Gramatika i sito kruga 139, max 3–60 tjedana.
Forex: 1990+ (kao krug 138; EUR 1999+), trošak 0,02 %, swap 0,01 %/noć; podjela trening < 2008, validacija 2008–2015, **test 2016-01 → 2026-11**.
Indeksi: trošak 0,03 %, swap 0,02 %/noć; podjela trening < 2008, validacija 2008–2015, **test 2016-01 → 2026-11**.
**1 500 ideja po klasi**, sjeme 148, BH-FDR q = 0,05 unutar klase. Prolaz → papirnato, NEPOTVRĐENO.

**Napomena (2026-12-11):** prije predregistracije testa "zlato raste u azijskim satima" pogledao sam prosječni povrat
PAXG po satu (H1, 2020-08 → 2026-12). Taj uzorak je time potrošen za sezonalnost po satu; test sezonalnosti zlata po
satu na tim podacima **se ne radi** (bio bi prilagođen već viđenom).

**Ishod kruga 148 (2026-12-11): forex tjedno 0 / 1 500, indeksi tjedno 0 / 1 500.** Forex: 1 ideja do testa
(Ø −0,37 R). Indeksi: 10 do testa, najbolja LONG nakon rasta 12 tjedana > 9,7 % (n 276, +0,015 R, p 0,45), ostale
negativne. Tjedne svijeće ne mijenjaju sliku: na zatvaranjima iz FRED-a ni forex ni indeksi nemaju nasumično
pronađeno pravilo koje drži izvan uzorka.

## Krug 149 — tjedan isteka opcija na indeksima (OpEx tjedan), predregistrirano 2026-12-11, prije izračuna
Literatura: Stivers i Sun (2013, *Returns and option activity over the option-expiration week*) — povrati u tjednu
isteka mjesečnih opcija viši, tjedan nakon niži. Datum isteka = treći petak u mjesecu (ako nije trgovinski dan,
zadnji trgovinski dan prije njega). Podaci FRED zatvaranja.
- **O1 long OpEx tjedan:** ulaz na zatvaranju zadnjeg trgovinskog dana ≤ (treći petak − 7 dana), izlaz na zatvaranju
  dana isteka.
- **O2 short tjedan nakon:** ulaz na zatvaranju dana isteka, izlaz na zatvaranju zadnjeg trgovinskog dana ≤ (treći
  petak + 7 dana).
Glavni test **NASDAQ-100 2014-01 → 2026-11** (nakon objave); replikacija S&P 500 i DJIA (FRED, 2016-12+) mora imati
Ø > 0 (skupno). Trošak kao krug 82: 0,03 % + 0,02 %/kalendarska noć. α = 0,05/2 = 0,025.
**Prolaz:** n ≥ 100, Ø neto > 0, jednostrani p < 0,025, obje vremenske polovice > 0, bez 5 najboljih > 0, Ø iznad 95.
percentila kontrole (1 000 × isti broj nasumičnih tjedana istog smjera i trajanja u istom razdoblju), replikacija
Ø > 0. Win > 70 % ili PF > 2 → ručna provjera. Prolaz → papirnato, NEPOTVRĐENO.

**Ishod kruga 149 (2026-12-11): oba padaju.** O1 long OpEx tjedan NDX 2014–26: n 155, Ø neto −0,05 %, p 0,57,
polovice +0,27 / −0,36 %, nasumični tjedni Ø +0,17 % (OpEx tjedan je čak lošiji); replikacija SPX+DJIA −0,31 %.
O2 short tjedan nakon: Ø −0,78 %, p 1,0 (tjedan nakon isteka nije slab — short gubi više od nasumičnog shorta −0,51 %).
Efekt iz literature (dionice pojedinačno, prije 2013.) na indeksima nakon objave ne postoji.

## Krug 150 — nastavak lova na H4: zlato i forex, još 3 000 pravila po klasi (predregistrirano 2026-12-11, prije izračuna)
Isto kao krug 140 (PAXGUSDT; EURUSDT + GBPUSDT, H4, vikendi izbačeni, troškovi, podjela trening < 2023, validacija
2023–2024, test 2025-01 → 2026-11, gramatika i sito kruga 139), novo sjeme 150, **3 000 ideja po klasi**. Jer se isto
test razdoblje koristi ponovno, **BH-FDR q = 0,05 kumulativno nad svim idejama iste klase koje su došle do testa**:
zlato = 140 + 142 (H1) + 150; forex = 140 + 142 (H1) + 150. Prolazi iz 140 se ne preračunavaju (njihova presuda
ostaje), ali novi prolaz mora preživjeti veći bazen. Prolaz → papirnato, NEPOTVRĐENO.

## Krug 151 — lov na indeksima s kreditnim rasponom i nagibom krivulje (predregistrirano 2026-12-11, prije izračuna)
Literatura: kreditno tržište prednjači dioničkom (Norden i Weber 2009; Gilchrist i Zakrajšek 2012), nagib krivulje
prinosa i recesije (Estrella i Mishkin 1998). Mehanika kruga 143 (gramatika 139 + x_above / x_below / x_z_high /
x_z_low; svaka ideja ima barem jedan vanjski uvjet), X **pomaknut za 1 trgovinski dan** (konzervativno, objava FRED-a).
- **indeksi_kredit:** X = BAA10Y (Moodyjev Baa prinos − 10g državna, FRED, 1986+).
- **indeksi_krivulja:** X = T10Y2Y (10g − 2g, FRED).
Tržišta NDX (FRED NASDAQ100, 1990+), SPX i DJIA (2016-12+). Trošak 0,03 % + 0,02 %/noć. Podjela kao 143: trening
< 2012, validacija 2012–2018, **test 2019-01 → 2026-11**. **1 500 ideja po klasi**, sjeme 151. **BH-FDR q = 0,05
kumulativno** s indeksima 138, 139 i 143 i s drugom klasom ovog kruga. Prolaz → papirnato, NEPOTVRĐENO.

**Ishod kruga 139 — kripto (2026-12-11): 68 / 1 500 prolazi (60 + 8 nakon ručne provjere).** BH bazen 138+139 = 324
ideje do testa. Opet **ista obitelj: praćenje trenda / momentum, gotovo sve LONG** — RSI(n) iznad praga (11), cijena
iznad SMA(n) (10), proboj najvišeg high-a (6), EMA trend (4), kombinacije; 1 rijetkiji tip: niska volatilnost (ATR %
ispod 18. percentila 145 dana) long i short, test n 417, +0,62 R. Najbolji po testu: #1353 SMA86 + RSI(6) > 78 (n 308,
+1,31 R, PF 2,63), #1013 RSI(8) > 71,6 (n 380, +1,08 R), #234 proboj 20-dnevnog high-a (n 301, +1,06 R, p 3·10⁻⁵),
#236 iznad SMA64 (n 373, +0,42 R, PF 1,85).
- **Ručna provjera 8 sumnjivih (PF 2,1–2,6, win 22–48 %):** proboj koristi high[t−n..t−1], RSI/SMA/EMA/momentum samo
  zatvaranja ≤ t, dan u tjednu je oznaka svijeće t, ulaz na otvaranju t+1 → nema budućih podataka. Visok PF je
  svojstvo trenda bez cilja (mali gubici na stopu, rijetki veliki dobici u bikovskim fazama 2023–2024) → prolaz.
- Ocjena: to je **ista pojava kao krug 51 i 138**, ne 68 neovisnih strategija. Test 2023–2026 uključuje snažno
  bikovsko tržište; LONG trend pravila tu prirodno izgledaju dobro.

**Ishod kruga 150 — forex H4: 0 / 3 000** (49 do testa; kumulativni BH bazen 204, nijedna ne prolazi).
Zbirno forex noćas: **18 100 pravila (dnevno, tjedno, H4, H1, EM), 0 prolaza.**

**Ishod kruga 150 — zlato H4: 1 / 3 000 prolazi** (kumulativni BH bazen 28). #801 LONG kad je zatvaranje iznad SMA107
i RSI(11) > 57,9; stop 2,4 ATR, cilj 2 R, max 8 svijeća: test n 157, +0,20 R, p 0,0028, win 55 %, PF 1,76. Ista
obitelj kao zlato 140 (#186 EMA trend, #993 proboj): LONG trend u razdoblju snažnog rasta zlata 2025–2026 — ne
neovisna potvrda, nego treće pravilo iste pojave.

## Krug 152 — kripto prolazi (138 + 139) na DRUGIM coinovima, svemir bez preživljavanja (predregistrirano 2026-12-11, prije izračuna)
Pitanje: vrijede li dnevna kripto pravila koja su prošla na 15 velikih coinova i na coinovima na kojima nisu
pronađena? Pravila: svih 90 dnevnih prolaza krugova 138 (22) i 139 (68), **bez ikakve promjene**. Svemir: Binance USDT
spot iz kruga 51 (uključeni ugašeni coinovi), svaki dan top 50 po prometu zadnjih 30 dana (poznato tog dana), **bez
15 coinova lova** (BTC, ETH, BNB, XRP, LTC, ADA, TRX, ETC, XLM, NEO, EOS, QTUM, IOTA, ONT, VET). Trade se broji samo
ako je coin u svemiru na dan signala; ugašen coin zatvara se na zadnjoj cijeni. Motor, trošak (0,18 % po krugu) i
izlazi isti kao u lovu. Razdoblje **2023-01 → 2026-11** (test razdoblje lova; indikatori iz podataka od 2022-01).
Zbog korelacije među coinovima p se računa iz **mjesečnih prosjeka R** (svaki mjesec = Ø R tradeova sa signalom u tom
mjesecu), jednostrano. **Prolaz po pravilu:** n ≥ 100 tradeova, Ø R > 0, BH-FDR q = 0,05 preko 90 pravila.
Informativno: udio pravila s Ø R > 0, razdoblje 2019–2022 na istom svemiru. Prolaz → pravilo dobiva oznaku "drži i
na drugim coinovima" (i dalje NEPOTVRĐENO); pad → pravilo vrijedi samo za svojih 15 coinova.

**Ishod kruga 151 (2026-12-11): 0 / 1 500 i 0 / 1 500.** Kreditni raspon: 28 do testa, najbolja n 194, +0,32 R,
p 0,046; krivulja: 45 do testa, najbolja n 674, +0,15 R, p 0,034 — u kumulativnom BH bazenu (≈ 300 ideja) nijedna ne
prolazi. Zbirno indeksi kroz nasumični lov noćas: **≈ 12 000 pravila, 0 prolaza** (vrijede samo posebni testovi 81,
127, 145).

## Krug 153 — lov na dnevnom zlatu (PAXG), predregistrirano 2026-12-11, prije izračuna
PAXGUSDT dnevno (Binance, 2020-08-28 → 2026-11), subote i nedjelje izbačene, trošak i swap kao zlato 140 (0,025 % +
0,02 %/noć), gramatika i sito kruga 139, podjela trening < 2023, validacija 2023–2024, **test 2025-01 → 2026-11**.
**1 500 ideja**, sjeme 153. **BH-FDR q = 0,05 kumulativno** sa svim zlatnim bazenima (140, 142, 150). Prolaz →
papirnato, NEPOTVRĐENO.

**Ishod kruga 152 (2026-12-11): 0 / 90 — dnevna kripto pravila NE prolaze na drugim coinovima po predregistriranom
kriteriju.** 2023-01 → 2026-11, ≈ 130–290 drugih coinova po pravilu: 73 / 90 pravila ima Ø R po tradeu > 0 (medijan
+0,05 R, na 15 coinova lova u testu +0,07 do +1,31 R), ali **nijedno nema mjesečni p < 0,05** (najbolje #139-763
p 0,052, #139-334 p 0,11). Uzrok: dobitak dolazi iz nekoliko bikovskih mjeseci s mnogo signala (npr. kraj 2023.,
početak 2024.), u većini ostalih mjeseci Ø R ≤ 0. Informativno 2019–2022 (isti svemir): 90 / 90 > 0, medijan
+0,22 R, 14 s p < 0,05 → trend na altcoinima je radio ranije, a nakon 2023. je oslabio (u skladu s krugovima 136 i
51: 2024 −0,22 R).
- Posljedica: noćna kripto pravila vrijede (NEPOTVRĐENO) **samo za svojih 15 velikih coinova**; ne širiti ih na
  ostale altcoine.

**Ishod kruga 153 (2026-12-11): 0 / 1 500 — sve pale već na treningu.** Trening PAXG dnevno 2020-09 → 2022-12 ima
≈ 600 radnih dana, pa gotovo nijedno pravilo ne doseže n ≥ 100 tradeova (uvjet sita). To je **premalo podataka**, ne
dokaz da dnevna pravila na zlatu ne rade; za zlato vrijede H4 prolazi (140 #186, #993; 150 #801).

## Krug 154 — lov na 1-satnim svijećama: BTC i ETH (predregistrirano 2026-12-11, prije izračuna)
BTCUSDT i ETHUSDT H1 (Binance data-api, 2019-01 → 2026-11, samo zatvorene svijeće), gramatika i sito kruga 139
(max 3–60 svijeća), trošak 0,18 % po krugu (kao kripto lov), bez swapa, podjela trening < 2021, validacija 2021–2022,
**test 2023-01 → 2026-11**. **600 ideja**, sjeme 154. **BH-FDR q = 0,05 kumulativno** s kripto bazenima 138, 139 i
147. Prolaz → papirnato, NEPOTVRĐENO.

### Dodatak forward testu noćnih pobjednika (2026-12-11, prije prvog signala 2026-12-12)
Popis se proširuje na prolaze krugova **138–154** (kripto dnevno i H4/H1, zlato H4); pravila i troškovi nepromijenjeni.
Jer se prati ≈ 100 pravila, oko 5 bi uživo "prošlo" slučajno → **pooštrenje:** forward prolaz pravila traži ≥ 30
zatvorenih tradeova, Ø R > 0 i da njegov p preživi **BH-FDR q = 0,05 preko svih pravila s ≥ 30 tradeova**. Pad ostaje
Ø ≤ 0 nakon 30.

**Ishod kruga 154 — BTC/ETH H1: 0 / 600.** 500 pada već na treningu (trošak 0,18 % po krugu pojede kratke satne
tradeove), 17 do testa, nijedna ne prolazi BH (kumulativni kripto bazen 386). Satni kripto ostaje samo krug 116
(Supertrend + EMA200, krhak).

**Ishod kruga 147 — kripto H4 (2026-12-11): 15 / 600 prolazi (14 + 1 nakon ručne provjere).** Kumulativni kripto BH
bazen 459. Opet **trend / momentum, gotovo sve LONG** (RSI(10–21) iznad 60–88, cijena iznad SMA, EMA trend,
proboj); dva SHORT zrcalna pravila. Najbolji: #567 RSI(11) > 78 i EMA13 > EMA146 (test n 493, +0,35 R, p 9·10⁻⁷,
PF 1,84); #57 iznad SMA198 + RSI(16) > 61 + proboj 22 svijeće (n 1 052, +0,33 R, p 3·10⁻⁵); #49 EMA38 > EMA88 + iznad
SMA34 + RSI(21) > 70,5 (n 565, +0,18 R, p 1,4·10⁻⁵).
- Ručna provjera #515 (RSI(10) > 87,7, PF 2,33, win 34 %): isti uvjeti kao provjereni u 139 (RSI iz zatvaranja ≤ t,
  ulaz na otvaranju t+1) → nema budućih podataka; visok PF je trend bez cilja → prolaz.
- Ocjena: ista pojava kao 138/139 na drugom vremenskom okviru, ne neovisna strategija.

## Krug 155 — kombinacije tržišta: vanjski uvjet iz drugog tržišta (predregistrirano 2026-12-11, prije izračuna)
Mehanika kruga 143 (gramatika 139 + x_above / x_below / x_z_high / x_z_low; svaka ideja ima barem jedan vanjski
uvjet), X poravnat po vremenu svijeće (zatvaranje iste svijeće, poznato na zatvaranju t), ulaz na otvaranju t+1.
- **zlato_x:** PAXGUSDT H4, X = EURUSDT (slabiji dolar → jače zlato). Troškovi i podjela kao zlato 140 (test
  2025-01 → 2026-11). BH kumulativno sa svim zlatnim bazenima (140, 142, 150, 153).
- **forex_x:** EURUSDT i GBPUSDT H4, X = PAXGUSDT. Troškovi i podjela kao forex 140. BH kumulativno sa svim
  forex H4/H1 bazenima (140, 142, 150).
- **kripto_x:** 14 coinova kruga 138 bez BTC-a, dnevno, X = BTCUSDT (režim tržišta). Troškovi i podjela kao kripto
  138 (test 2023-01 → 2026-11). BH kumulativno sa svim kripto bazenima (138, 139, 147, 154).
**1 500 ideja po klasi**, sjeme 155. Prolaz → papirnato, NEPOTVRĐENO.

**Ishod kruga 155 — zlato_x (zlato | EURUSD): 0 / 1 500; forex_x (EUR, GBP | zlato): 0 / 1 500.** Zlato: 6 do
testa, BH bazen 34; forex: 8 do testa, bazen 212 — nijedna ne prolazi. (kripto_x se još računa.)

**Noćni pregled kontrola (`lab/output/night_report.json`, informativno):** za 108 prolaza (kripto 138/139/147, zlato
140/150) isti signali nasumično premješteni unutar test razdoblja (300 ×): 105 / 108 su iznad kontrole s p < 0,05
(kripto H4 sva 15, zlato sva 3 s p 0,003) → rezultat dolazi od tajminga signala, ne samo od toga što je tržište
raslo. Tri ispod praga su dnevna kripto pravila 139 #479 (iznad SMA216), #644 (EMA21 > EMA22), #1286 (proboj 54
dana): spori filtri koji su gotovo stalno uključeni, pa im je rezultat skoro isti kao kod nasumičnog ulaza → slabiji
kandidati.

**Ishod kruga 155 — kripto_x (altcoini | BTC): formalno 161 / 1 500 (125 + 36 sumnjivih), ali ručna provjera ih
ruši.** Gotovo sva su "LONG altcoine kad je BTC z-vrijednost visoka / BTC iznad SMA" (p po tradeu do 10⁻¹⁵, PF do 5,5).
Ručna provjera (PF > 2): nema budućih podataka (BTC i altcoin zatvaraju u istoj minuti, ulaz t+1), ali **jedan BTC
signal otvara trade na 14 coinova istog dana** (npr. #401: 161 trade u samo 14 dana) → tradeovi nisu neovisni i p je
napuhan. Uz ispravku kao u krugu 152 (p iz mjesečnih prosjeka R, BH preko 161): **0 / 161**; uz blažu ispravku po danu
signala 91 / 161 (i dalje optimistično, tradeovi se preklapaju do 60 dana). **Presuda: ne ulazi na popis pobjednika**
(sumnja na napuhan p). Detalji: `lab/output/hunt155/kripto_x_cluster.json`.
- Posljedica: ista provjera klastera radi se informativno i za sve ostale kripto prolaze (138, 139, 147) u rang-listi.

### Provjera klastera za sve noćne prolaze (informativno, nakon testa; presude se ne mijenjaju, ali se ocjena mijenja)
Povod: kripto_x (krug 155) je pokazao da p po tradeu može biti jako napuhan kad isti dan trguje više coinova.
`lab/cluster_check.py`: p iz **mjesečnog zbroja R** portfelja (jednaki rizik po tradeu, mjeseci bez tradea = 0),
test razdoblje, BH unutar klase. (Prosjek mjesečnih prosjeka iz `night_rank` daje svakom mjesecu istu težinu bez
obzira na broj tradeova, pa je za ovu svrhu preoštar; zato je mjerodavan mjesečni zbroj.)

| Klasa | Pravila | p < 0,05 | BH | Medijan Ø R / mjesec | Medijan udio pozitivnih mjeseci | Medijan p |
|---|---|---|---|---|---|---|
| Kripto dnevno (138 + 139) | 90 | 4 | **0** | +1,64 R | 36 % | 0,13 |
| Kripto H4 (147) | 15 | 2 | **0** | +2,96 R | 38 % | 0,08 |
| Kripto_x (155) | 161 | 21 | **0** | | | |
| **Zlato H4 (140 + 150)** | 3 | 3 | **3** | +0,96 R | 61 % | < 0,001 – 0,013 |

- **Zlato** drži i na razini portfelja: #993 (proboj 22, 78 % pozitivnih mjeseci, p < 0,001), #801 (p 0,004), #186
  (p 0,013).
- **Kripto:** očekivanje je pozitivno (Ø +1,6 do +3 R mjesečno), ali dobitak dolazi iz malo velikih bikovskih mjeseci
  (pozitivno samo ≈ 36 % mjeseci), pa na 47 mjeseci **nije statistički dokazano** na razini portfelja. Najbliže:
  139 #334 (p 0,027), 138 #68 (p 0,030), 138 #27 (p 0,041), 139 #234 (p 0,042), 147 #567 (p 0,024), 147 #49 (p 0,026).
- Ocjena: noćni kripto prolazi su **slabiji dokaz nego što p po tradeu kaže**; isto vjerojatno vrijedi za krug 51
  (p po tradeu na do 50 coinova), čiji je jači dokaz 7 / 9 pozitivnih godina. Prati se i dalje papirnato.

## Krug 156 — kripto lov na NOVOM svemiru coinova, presuda na razini portfelja (predregistrirano 2026-12-11, prije izračuna)

Povod: provjera klastera pokazala je da p po tradeu za više coinova precjenjuje dokaz. Ovaj krug od početka
presuđuje po **mjesečnom zbroju R portfelja**, na coinovima koji nikad nisu korišteni za izbor pravila.
- **Svemir:** svi coinovi iz `survivor51/d` (Binance spot /USDT, uključujući kasnije delistane) **osim 15 coinova
  lova 138/139/147**, s prvim danom prije 2020-07-01 i ≥ 730 dnevnih svijeća; bez stablecoina i fiat parova.
  Delistani coinovi ostaju do zadnjeg dana podataka (manja pristranost preživljavanja).
- Dnevne svijeće, gramatika i mehanika kruga 139 (signal na zatvaranju, ulaz na otvaranju sljedećeg dana, ATR stop),
  **trošak 0,25 % po tradeu** (manji coinovi, širi spread; strože od 0,18 % kruga 138), swap 0.
- Podjela: trening < 2021-01-01, validacija 2021–2022, **test 2023-01-01 → 2026-11-30**.
- Sito: trening n ≥ 100 i Ø > 0 → validacija n ≥ 50 i Ø > 0 → stabilnost (≥ 2/3 susjeda) → sreća (200
  premještanja, p < 0,05) → test.
- **Presuda testa (novo):** test n ≥ 50 i Ø R > 0 **i** p iz mjesečnog zbroja R (mjeseci bez tradea = 0, 47 mjeseci)
  prolazi BH-FDR q = 0,05 među svim idejama koje su stigle do testa u ovom krugu. PF > 2 ili win > 70 % → ručna
  provjera. 1 500 ideja, sjeme „156“.
- Prolaz → papirnato praćenje, NEPOTVRĐENO. Neuspjeh se objavljuje.

**Ishod kruga 156 (2026-12-11): 0 / 1 500 po predregistriranoj presudi.** 87 coinova (45 se još trguje), 140 ideja
do testa. Na razini tradea izgleda jako: 121 / 140 ima Ø R > 0 (medijan +0,085 R), 96 / 140 p po tradeu < 0,05.
Na razini portfelja (mjesečni zbroj R, 47 mjeseci) samo 2 / 140 imaju p < 0,05 (najmanji 0,034, medijan 0,24);
BH: 0. Najbliže: #382 LONG i SHORT nakon rasta 11 dana > 11 % (n 3 419, +0,17 R, p mjesečno 0,034) i #1179 iznad
SMA45 (p mjesečno 0,048). Zaključak: trend na kriptu **replicira se po predznaku** na coinovima koji nikad nisu
korišteni za izbor (to podupire obitelj trend pravila), ali 4 godine testa nisu dovoljne da se dobit portfelja
razlikuje od sreće, jer dolazi iz malo bikovskih mjeseci.

**Provjera klastera za krug 51 (glavna kripto strategija, informativno, presuda se ne mijenja):** `lab/cluster51.py`.
Isti 2 734 tradea, mjesečni zbroj R 2018-01 → 2026-11 (107 mjeseci): Ø +2,5 R / mjesec, 50 % pozitivnih mjeseci,
**p 0,042** (p po tradeu bio je 0,00004). 2018–2021: p 0,027; **2022–2026: p 0,24**. Dokaz je stvaran, ali
granični i slabiji u zadnjih 5 godina — rizik po tradeu treba držati malim.

## Krug 157 — treći nastavak lova na H4: zlato i forex, još 3 000 pravila po klasi (predregistrirano 2026-12-11, prije izračuna)
Identično krugu 150 (PAXGUSDT; EURUSDT + GBPUSDT, H4, bez vikenda, isti troškovi, podjela trening < 2023,
validacija 2023–2024, test 2025-01 → 2026-11, gramatika i sito kruga 139), **sjeme 157, 3 000 ideja po klasi**.
**BH-FDR q = 0,05 kumulativno** nad svim idejama iste klase koje su došle do testa: zlato = 140 + 142 (H1) + 150 +
157; forex = 140 + 142 (H1) + 150 + 157. Presude ranijih krugova ostaju. Prolaz → papirnato, NEPOTVRĐENO.

**Ishod kruga 157 (2026-12-11): zlato 0 / 3 000, forex 0 / 3 000.** Zlato: nijedna ideja nije stigla do testa
(2 961 palo na treningu < 2023, 20 na testu sreće) — novi nasumični uzorci ne nalaze ništa izvan tri postojeća
zlatna prolaza. Forex: 65 do testa, kumulativni BH bazen 269, najmanji p 0,088 (n 32) → 0 prolaza. Forex H4 sada
ukupno 8 000 nasumičnih pravila bez ijednog prolaza.

## Krug 158 — robusnost 3 zlatna H4 prolaza na pomaknutim svijećama (predregistrirano 2026-12-11, prije izračuna)
Ako je učinak stvaran, ne smije ovisiti o tome počinje li 4-satna svijeća u 00:00 ili u 01:00 UTC. Iz PAXGUSDT H1
(isti izvor) grade se H4 svijeće s pomakom **+1 h, +2 h i +3 h** (vikendi izbačeni kao u krugu 140), a pravila
140 #993, 140 #186 i 150 #801 se puštaju **nepromijenjena** (isti parametri, trošak 0,025 %, swap 0,02 %) na test
razdoblju 2025-01 → 2026-11. Pomak 0 iz H1 služi samo kao provjera ispravnosti (mora približno ponoviti original).
- **Kriterij po pravilu: Ø R > 0 na sva tri pomaka** → „robusno na poravnanje svijeća“; inače „ovisi o poravnanju“
  (oznaka u pregledu, pravilo se ne briše).
- Informativno, NEPOTVRĐENO.

**Ishod kruga 158: sva 3 zlatna pravila ROBUSNA na poravnanje svijeća.** Pomak +0 h iz H1 točno ponavlja original
(n i Ø R identični → kod ispravan).

| Pravilo | Original (test) | +1 h | +2 h | +3 h |
|---|---|---|---|---|
| 140 #993 proboj 22, zrcalno | n 134, +0,166 R | n 144, +0,143 R, p 0,0003 | n 138, +0,153 R, p 0,0003 | n 137, +0,183 R, p < 0,0001 |
| 140 #186 EMA10 > EMA95 | n 212, +0,094 R | n 217, +0,071 R, p 0,031 | n 217, +0,081 R, p 0,020 | n 221, +0,054 R, p 0,083 |
| 150 #801 SMA107 + RSI(11) | n 157, +0,198 R | n 159, +0,188 R, p 0,004 | n 159, +0,158 R, p 0,013 | n 157, +0,164 R, p 0,010 |

#993 i #801 su najčvršći; #186 je slabiji (+3 h p 0,08), ali pozitivan svuda.

## Krug 159 — robusnost 15 kripto H4 prolaza (krug 147) na pomaknutim svijećama (predregistrirano 2026-12-11, prije izračuna)
Isti postupak kao krug 158: H1 svijeće 15 coinova kruga 147 (Binance, javni API, od 2019-01), H4 svijeće s pomakom
+1 h, +2 h, +3 h (i +0 h kao provjera ispravnosti), pravila nepromijenjena, trošak 0,18 %, test 2023-01 → 2026-11.
- **Kriterij po pravilu: Ø R > 0 na sva tri pomaka** → „robusno na poravnanje svijeća“; inače „ovisi o poravnanju“.
- Informativno, NEPOTVRĐENO.

**Ishod kruga 159: 15 / 15 kripto H4 pravila robusno na poravnanje svijeća** (Ø R > 0 na +1, +2 i +3 h; +0 h točno
ponavlja original). Ali prosjek na pomacima je u medijanu **73 % originala** (raspon 50–116 %): dio originalnog
rezultata bio je sreća poravnanja, pa je realnije očekivanje ≈ ¾ objavljenog Ø R. Najveće skupljanje: #515
(+0,91 → +0,44…0,71 R), #59 (+0,13 → +0,05…0,08 R), #490, #387. Za zlato (krug 158) omjer je 96 % (#993), 86 % (#801),
73 % (#186).

## Krug 160 — robusnost 90 dnevnih kripto prolaza (138 + 139) na pomaknutom početku dana (predregistrirano 2026-12-11, prije izračuna)
Dnevne svijeće 15 coinova grade se iz Binance H1 (od 2019-01, cache kruga 159) s početkom dana u **06, 12 i 18 h
UTC** (i 00 h kao provjera ispravnosti — mora približno ponoviti original, uz razliku jer H1 počinje 2019. a original
2017./2018.). Pravila nepromijenjena (gramatika 138 ili 139 prema krugu), trošak 0,18 %, test 2023-01 → 2026-11.
- **Kriterij po pravilu: Ø R > 0 na sva tri pomaka** → „robusno na početak dana“; inače „ovisi o početku dana“.
- Izvještava se i medijan omjera Ø R na pomacima prema originalu. Informativno, NEPOTVRĐENO.

**Ishod kruga 160: 89 / 90 dnevnih kripto pravila robusno na početak dana**, medijan omjera Ø R na pomacima prema
originalu **0,98**. Pada samo 139 #1173 (LONG četvrtkom uz EMA28 > EMA65: +0,019 / +0,007 / −0,000 R) — pravilo s
danom u tjednu prirodno ovisi o tome kad dan počinje; označeno „ovisi o poravnanju svijeća“. +0 h ponavlja original.
**Napomena o grešci:** prvo pokretanje dalo je identične brojke za sve pomake jer pandas za dnevni `resample`
ignorira `offset`; ispravljeno ručnim pomakom indeksa i izbacivanjem nepotpunih rubnih svijeća, pa ponovno pokrenuto
(kriterij nepromijenjen). H4 krugovi 158/159 nisu imali taj problem (n se razlikuje po pomacima).

## Krug 161 — otpornost pobjednika na parametre U TESTU (predregistrirano 2026-12-11, prije izračuna)
Stabilnost u situ (krug 139) mjerena je na treningu + validaciji. Ovdje: za svaki od 108 pobjednika (kripto dnevno
90, kripto H4 15, zlato H4 3) uzmu se isti susjedi (svaki parametar × 0,8 i × 1,2, funkcija `neighbours` gramatike
pravila) i izračuna se njihov Ø R **u test razdoblju** pravila (isti podaci, troškovi, mehanika).
- **Kriterij po pravilu: ≥ 2/3 susjeda ima test Ø R > 0** → „robusno na parametre“; inače „uski vrh“ (oznaka).
- Izvještava se i medijan omjera Ø R susjeda prema pravilu. Informativno, NEPOTVRĐENO.

**Ishod kruga 161: 108 / 108 robusno na parametre.** Najmanji udio pozitivnih susjeda u testu 0,90 (147 #83,
147 #387); medijan omjera Ø R susjeda prema pravilu: kripto dnevno 0,99, kripto H4 0,95, zlato 1,02. Najniži omjeri:
138 #27 (0,76), 147 #490 (0,77), 147 #59 (0,78). Tumačenje: pobjednici nisu slučajni „šiljci“ jednog skupa parametara,
nego leže u širokom području koje radi — ali to je isto područje (trend), pa ovo **ne rješava** slabost na razini
mjeseci (provjera klastera); samo pokazuje da točni brojevi nisu presudni.

## Krug 162 — kripto H4 lov na novom svemiru (87 coinova kruga 156), presuda po mjesečnom zbroju (predregistrirano 2026-12-11, prije izračuna)
Isti svemir, troškovi (0,25 %), podjela (trening < 2021, validacija 2021–2022, test 2023-01 → 2026-11), sito i
**presuda kao krug 156** (test n ≥ 50, Ø R > 0, p iz mjesečnog zbroja R prolazi BH q = 0,05 među idejama do testa u
ovom krugu), ali na **4-satnim** svijećama (Binance javni API, od 2019-01; coin bez H4 podataka se preskače),
gramatika 139 s max 3–60 svijeća. **600 ideja**, sjeme „162“. Prolaz → papirnato, NEPOTVRĐENO.

**Ishod kruga 162 (2026-12-11): 1 / 600 prolazi.** 87 coinova, 58 ideja do testa (samo 27 s Ø R > 0, medijan p
mjesečno 0,51 — na H4 novim coinovima trend ne nosi kao na dnevnim). Prolaz: **#418 LONG i SHORT (zrcalno): četvrtak
i zatvaranje iznad najvišeg high-a zadnjih 13 svijeća i volatilnost (ATR %) ispod 21. percentila zadnjih 141
svijeća; stop 3,78 ATR, cilj 2 R, max 10 svijeća (H4)** — test n 1 286, Ø +0,155 R, p 6,5·10⁻¹⁸, PF 1,92, win 58 %,
**p mjesečno 0,00005, 72 % pozitivnih mjeseci**. PF < 2 i win < 70 %, pa ručna provjera nije obavezna; napravljena je
ipak (informativno, presuda ostaje „prošao“):
- Svaka godina testa > 0 (2023 +0,12; 2024 +0,15; 2025 +0,17; 2026 +0,16 R); LONG +0,21 R (767), SHORT +0,08 R
  (519); 64 / 79 coinova > 0; bez 10 najboljih tradeova +0,14 R; bez 5 najboljih coinova +0,13 R; delistani +0,11 R,
  živi +0,17 R; sve H4 svijeće dana > 0.
- **Upozorenje:** isti uvjet ostalim danima daje ≈ 0 ili gubitak (pon −0,02, uto −0,09, sri +0,01, pet −0,02,
  sub −0,00, ned −0,07 R), bez uvjeta dana −0,01 R. Na treningu + validaciji 2019–2022 samo +0,03 R. Na 15 coinova
  lova 138 isto: 2023–26 +0,16 R (p 5·10⁻⁵), 2019–22 −0,01 R. Dakle to je **učinak četvrtka u 2023.–2026.**, zajednički
  cijelom kripto tržištu — stvaran u testu, ali mogući prolazni režim (bez poznatog uzroka). Prati se papirnato s
  oznakom „ovisi o danu; prije 2023 ≈ 0“. Kratka napomena: SHORT na malim spot coinovima u praksi često nije izvediv.

## Krug 163 — nastavak kruga 162 (kripto H4, novi svemir), još 900 ideja (predregistrirano 2026-12-11, prije izračuna)
Identično krugu 162 (87 coinova, trošak 0,25 %, podjela, sito, presuda po mjesečnom zbroju R), **sjeme „163“, 900
ideja**. Jer se isti test ponovno koristi, **BH q = 0,05 kumulativno** nad mjesečnim p svih ideja koje su stigle do
testa u krugovima 162 + 163. Presuda #418 iz kruga 162 se ne preračunava. Prolaz → papirnato, NEPOTVRĐENO.

**Ishod kruga 163 (2026-12-11): 0 / 900.** 72 ideje do testa, samo 36 s Ø R > 0, najmanji p mjesečno 0,12 (medijan
0,50) — kumulativni BH (162 + 163, bazen 130) ne pušta ništa novo. #418 iz kruga 162 ostaje jedini H4 prolaz na novom
svemiru; u 1 500 H4 ideja nijedna druga nema ni p mjesečno < 0,05.

**Kraj noćnog lova (2026-12-11 ≈ 05:15 UTC).** Ukupno noćas (krugovi 147–163): ≈ 27 000 nasumičnih pravila +
posebni testovi i provjere robusnosti. Novi prolazi: kripto H4 15 (147), zlato H4 1 (150 #801), kripto H4 novi svemir
1 (162 #418). Provjere: klasteri (zlato drži, kripto slabo), pomaci svijeća (158–160), susjedi u testu (161).
Pregled za izbor: `docs/NOCNI_LOV.md`.

## Krug 164 — forex: lov na KROS-PAROVIMA (dnevno, FRED), presuda po mjesečnom zbroju (predregistrirano 2026-12-11, prije izračuna)
Kros-parovi nikad nisu lovljeni kao zaseban skup (krug 133 testirao je samo pairs trading AUD/NZD, CAD/NOK, SEK/NOK).
- **Instrumenti (15):** EURJPY, GBPJPY, AUDJPY, NZDJPY, CADJPY, CHFJPY, EURGBP, EURCHF, EURAUD, EURCAD, GBPCHF,
  AUDNZD, AUDCAD, EURNOK, EURSEK — izračunati iz FRED dnevnih tečajeva prema USD (cache `fred73`, isti dan, kros =
  USD vrijednost valute A / USD vrijednost valute B), od 1990. (EUR od 1999.). Samo zatvaranja (kao krug 138).
- Gramatika, mehanika i sito kruga 139 (dnevno), **trošak 0,03 %** po tradeu (kros je skuplji od glavnih parova),
  swap 0,01 %/noć. Podjela: trening < 2010, validacija 2010–2017, **test 2018-01 → 2026-11**.
- **Presuda:** test n ≥ 50, Ø R > 0 i p iz mjesečnog zbroja R portfelja (mjeseci bez tradea = 0) prolazi BH-FDR
  q = 0,05 među svim idejama koje su stigle do testa. PF > 2 ili win > 70 % → ručna provjera. **3 000 ideja**, sjeme „164“.
- Kros-parovi su linearna kombinacija USD parova koji su već lovljeni (138/139/148), pa nisu potpuno nov skup;
  prolaz → papirnato, NEPOTVRĐENO. Neuspjeh se objavljuje.

**Ishod kruga 164 (2026-12-11): 0 / 3 000.** 2 962 ideje pale na treningu (samo 6 % ima Ø R > 0 na treningu
1990–2009, prema 16 % kod glavnih parova u krugu 139 — kros je skuplji i „mirniji“), 2 do testa, obje negativne
(−0,04 R i −0,45 R). Provjereno da nije greška u podacima: medijan broja tradeova na treningu 611 (krug 139: 480).

## Krug 165 — prijenos 3 zlatna H4 pravila na forex H4 (predregistrirano 2026-12-11, prije izračuna)
Hipoteza: ako zlatna pravila (140 #993, 140 #186, 150 #801) hvataju opći trend u 2025.–26., trebala bi raditi i na
valutama prema dolaru u istom razdoblju (dolar je slabio). Pravila **nepromijenjena** (isti parametri), na
**EURUSDT, GBPUSDT i AUDUSDT H4** (Binance, cache kruga 140/142, bez vikenda), trošak 0,016 %, swap 0,01 %/noć,
test 2025-01 → 2026-11 (isto razdoblje kao zlato; trening/validacija se ne koriste jer se pravila ne biraju).
- 9 testova (3 pravila × 3 para), **BH-FDR q = 0,05 nad 9 p-vrijednosti po tradeu**, uz n ≥ 30 i Ø R > 0; za prolaz
  i p iz mjesečnog zbroja < 0,05.
- Prolaz → papirnato, NEPOTVRĐENO. Neuspjeh se objavljuje.

**Ishod kruga 165: 0 / 9 (efektivno 0 / 3).** GBPUSDT i AUDUSDT Binance je delistao 2023. (H4 podaci završavaju
2023-12-29 i 2023-06-01), pa za test 2025–26 **nema podataka** — 6 testova bez tradeova. EURUSDT: #993 n 124,
+0,035 R, p 0,24; #186 n 193, −0,031 R; #801 n 134, −0,027 R. Zlatna pravila se ne prenose na EUR/USD: učinak je
specifičan za zlato, a ne opći trend slabijeg dolara.
Napomena: isto znači da su forex H4 lovovi 140/150/157 u testu imali samo EURUSD (GBP bez podataka nakon 2023.).

## Krug 166 — RSI(2) na 8 međunarodnih indeksa (predregistrirano 2026-12-11, prije izračuna)
Krug 81 (RSI(2)) prošao je na SAD indeksima, krug 92 pao na Nikkeiju. Ovdje: **identično pravilo i kriteriji kruga 81**
(`lab.rsi81.evaluate`: long kad je zatvaranje > SMA200 i RSI(2) < 10, ulaz na zatvaranju, izlaz na prvom zatvaranju
iznad SMA5; trošak 0,03 %, swap 0,02 %/noć; 2009-01 → 2026-11; kontrola nasumičnim ulazima, polovice, bez top 5,
t+1, plato pragova) na NASDAQ indeksima država u lokalnoj valuti (FRED `NASDAQNQ{AU,CA,CH,DE,FR,GB,HK,KR}LC`).
- Po indeksu „prolaz“ = svi kriteriji kruga 81 osim praga p, koji se zamjenjuje s **BH-FDR q = 0,05 nad 8 p**.
  n ≥ 40.
- Skupno (informativno): Ø svih tradeova i p iz mjesečnog zbroja.
- Prolaz indeksa → dodaje se u papirnati RSI(2) bot, NEPOTVRĐENO. Neuspjeh se objavljuje.

## Krug 167 — opcije s ograničenim rizikom na indeksima: put spread, iron condor, strangle (predregistrirano 2026-12-11, prije izračuna)
Krugovi 127 (straddle) i 145 (put) prošli su, ali imaju neograničen rizik repa (najgori ciklus −22 do −27 %). Ovdje
iste premije (premija volatilnosti) uz definirani rizik. Svakih 30 kalendarskih dana, bez preklapanja, NDX/VXN
(2001+), SPX/VIX i DJIA/VXD (2016+), isti podaci kao 145. Cijene Black-Scholes (r = 0, bez dividendi), σ iz indeksa
volatilnosti, **konzervativni skew**: prodani put σ = 0,93 × IV, prodani call σ = 0,85 × IV, kupljeni put
σ = 1,15 × IV, kupljeni call σ = 0,93 × IV. Trošak 0,05 % od S po nozi. Rezultat u % od S.
- **V1 put spread:** prodaj put K = 0,97 S, kupi put K = 0,92 S (najveći gubitak ≈ 5 % − premija).
- **V2 iron condor:** prodaj put K = S·(1 − σ√T) i call K = S·(1 + σ√T), kupi krila na 2σ√T (σ = IV/100, T = 30/365).
- **V3 short strangle 1σ:** prodaj put i call na S·(1 ∓ σ√T), bez krila (neograničen rizik, informativna usporedba).
- **Prolaz po varijanti (sve):** n ≥ 40, Ø > 0, p (jednostrani) prolazi **BH q = 0,05 nad 3 varijante**, svako tržište
  Ø > 0, obje polovice > 0, ≥ 60 % godina > 0, bez 3 najbolja > 0, robusnost (prodani σ × 0,97, kupljeni × 1,03,
  trošak × 1,5) Ø > 0. Najgori ciklus i najveći pad (1/3 nominala po tržištu) se objavljuju.
- Prolaz → papirnato, NEPOTVRĐENO, uz upozorenje da je model (nema stvarnih cijena opcija).

**Ishod kruga 166 (2026-12-11): 0 / 8.** RSI(2) po indeksu (2009–2026, n 106–136): AU −0,49 %, CA +0,03 %,
CH −0,18 %, **DE +0,34 % (p 0,028)**, FR +0,22 % (p 0,10), **GB +0,29 % (p 0,040)**, HK −0,06 %, **KR +0,62 %
(p 0,039)**; win 54–68 %. BH nad 8 p (najmanji 0,028 > 0,00625): nijedan; ni jedan ne zadovoljava ni ostale
kriterije kruga 81. Skupno 981 trade, Ø +0,10 %, p iz mjesečnog zbroja 0,19. Zajedno s Nikkeijem (krug 92):
RSI(2) radi na SAD indeksima, a izvan SAD-a je slab i nedosljedan — ostaje samo US100/US500.

**Ishod kruga 167 (2026-12-11): 0 / 3.** 547 ciklusa (NDX 2001+, SPX i DJIA 2016+).
| Varijanta | Ø / ciklus | p | win | PF | najgori | najveći pad | robusnost |
|---|---|---|---|---|---|---|---|
| V1 put spread 0,97/0,92 | −0,03 % | 0,72 | 85 % | 0,92 | −4,7 % | −14 % | −0,19 % |
| V2 iron condor 1σ/2σ | −0,07 % | 0,85 | 83 % | 0,83 | −17,2 % | −12 % | −0,27 % |
| V3 short strangle 1σ | +0,10 % | 0,11 | 85 % | 1,23 | −19,6 % | −9 % | −0,02 % |
S konzervativnim skewom (kupljeni zaštitni put skuplji, prodani call jeftiniji) premija volatilnosti **ne preživljava
kupnju zaštite**: definirani rizik pojede prednost. Premija ostaje samo u ATM varijantama (127, 145) s punim rizikom
repa. NDX je negativan u V1/V2 (velika volatilnost 2001–2002).

## Krug 168 — RSI(2) na 9 američkih sektorskih indeksa (predregistrirano 2026-12-11, prije izračuna)
RSI(2) radi na SAD indeksima (81), ne izvan SAD-a (92, 166). Provjera unutar SAD-a na neovisnim serijama: FRED Nasdaq US
Benchmark sektori NASDAQNQUSB{10,15,20,30,35,50,55,60,65} (od 2011-05; 40 i 45 imaju premalo povijesti), **identično
pravilo i kriteriji kruga 81** (`lab.rsi81.evaluate`), razdoblje od 2012-03 (nakon SMA200) do 2026-11, trošak 0,03 %,
swap 0,02 %/noć. Prag p zamijenjen s **BH q = 0,05 nad 9 p**; n ≥ 40. Skupno informativno (mjesečni zbroj).
Prolaz sektora → informativno (sektori nisu u aplikaciji kao instrumenti), jača dokaz za RSI(2) na SAD indeksima.

## Krug 169 — lov s novim vanjskim uvjetima: sektori, robne valute | nafta, valute | prinos, zlato | GVZ, zlato | realni prinos (predregistrirano 2026-12-11, prije izračuna)
Mehanika i gramatika kruga 143 (gramatika 139 + uvjeti na x: iznad/ispod SMA, z-vrijednost), sito kruga 139,
**presuda po mjesečnom zbroju R portfelja** (test n ≥ 50, Ø R > 0, BH q = 0,05 nad mjesečnim p svih ideja klase koje
su stigle do testa), **1 500 ideja po klasi**, sjeme „169-klasa“. Vanjska serija x je **pomaknuta 1 dan** (poznata
prije signala; FRED tečajevi su podnevni NY, nafta i prinosi kasnije).
- **sektori:** 9 sektora gore, dnevno, trošak 0,03 %, swap 0,02 %, trening < 2017, validacija 2017–2020,
  test 2021-01 → 2026-11, bez x (samo gramatika 139).
- **forex_nafta:** AUD, NZD, CAD, NOK prema USD (FRED, 1990+), x = WTI (DCOILWTICO, 1986+), trošak 0,02 %, swap
  0,01 %, trening < 2010, validacija 2010–2017, test 2018-01 → 2026-11.
- **forex_prinos:** EUR, GBP, JPY, CHF, x = US 10-godišnji prinos (DGS10), isti troškovi i podjela.
- **zlato_gvz:** PAXG H4 (kao krug 140), x = GVZ (GVZCLS, dnevno → H4 posljednja poznata vrijednost), troškovi i
  podjela kruga 140 (test 2025-01 → 2026-11).
- **zlato_realni:** isto, x = 10-godišnji realni prinos (DFII10).
Prolaz → papirnato, NEPOTVRĐENO. PF > 2 ili win > 70 % → ručna provjera. Neuspjeh se objavljuje.

### Krug 168 — ishod
| Sektor (ICB) | n | Ø % neto | p | win | BH | kriteriji 81 (bez praga p) |
|---|---|---|---|---|---|---|
| 10 tehnologija | 128 | +0,38 | 0,010 | 69 % | da | **ne** — kontrola p95 0,45 > 0,38 (jaki drift sektora) |
| 15 telekom | 101 | −0,00 | 0,51 | 57 % | ne | ne |
| 20 zdravstvo | 121 | +0,34 | 0,005 | 69 % | da | **da** |
| 30 financije | 134 | +0,25 | 0,053 | 71 % | ne | ne |
| 35 nekretnine | 96 | −0,08 | 0,65 | 66 % | ne | ne |
| 50 industrija | 133 | +0,34 | 0,006 | 75 % | da | **da** (win > 70 % → ručna provjera) |
| 55 sirovine | 106 | −0,15 | 0,74 | 58 % | ne | ne |
| 60 energija | 103 | +0,28 | 0,12 | 66 % | ne | ne |
| 65 komunalije | 97 | −0,12 | 0,72 | 68 % | ne | ne |

Skupno (9 sektora, mjesečni zbroj): n 1019, Ø +0,16 %, **p 0,051 — nije značajno**.
**Prolaze 2/9 (zdravstvo, industrija)**, informativno — sektori nisu instrumenti u aplikaciji.
Ručna provjera industrije (win 75 %): RSI(2) nema stop, izlaz na zatvaranju iznad SMA5, pa je visok win svojstven pravilu
(i krug 81 ga ima). PF 1,76 < 2, lag-1 +0,38 %, kontrola p95 0,24 %, polovice +0,41/+0,26 → nema znaka greške.
Zaključak: RSI(2) radi na širokim i defanzivnijim/cikličkim SAD sektorima, ne na sirovinama, nekretninama i komunalijama;
skupni dokaz je granični. Ne mijenja ništa u aplikaciji (US100/US500 RSI(2) već su u njoj).

## Krug 170 — lov na indeksima s naftom i prinosom kao vanjskim uvjetom (predregistrirano 2026-12-11, prije izračuna)
12 indeksa kruga 138 (NDX, SPX, DJIA, Nikkei, 8 NASDAQ država), dnevno, troškovi i podjela kruga 138 (trening < 2010,
validacija 2010–2017, test 2018-01 → 2026-11). Mehanika, gramatika, sito i presuda **identični krugu 169** (mjesečni
zbroj R, BH q = 0,05 unutar klase, 1 500 ideja, sjeme „170-klasa“), x pomaknut 1 dan:
- **indeksi_nafta:** x = WTI (DCOILWTICO).
- **indeksi_prinos:** x = US 10-godišnji prinos (DGS10).
Prolaz → papirnato, NEPOTVRĐENO.

### Krug 169 — ishod: 0 prolaza u svih 5 klasa (7 500 pravila)
| Klasa | trening n ≥ 100, Ø > 0 | do testa | test Ø > 0 | najmanji mjesečni p | prolaz |
|---|---|---|---|---|---|
| sektori | 103/801 | 21 | 19 | 0,077 | 0 |
| forex_nafta | 147/961 | 18 | 3 | 0,36 | 0 |
| forex_prinos | 242/929 | 37 | 3 | 0,21 | 0 |
| zlato_gvz | 21/249 | 6 | 6 | 0,067 | 0 |
| zlato_realni | 24/241 | 4 | 4 | 0,13 | 0 |

- Sektori: 19/21 pozitivno u testu, ali su to dugi „kupi pad“ obrasci (beta tržišta 2021–26), nijedan nije značajan
  na razini mjeseci nakon BH.
- Forex: s naftom i prinosima kao uvjetom samo 3 od 55 pravila koja su stigla do testa ostaju pozitivna — isti nalaz
  kao krugovi 141, 148, 157, 164: na dnevnom G10 forexu nakon troškova nema ruba koji preživi 2018–2026.
- Zlato: svih 10 do testa pozitivno (trend zlata 2025–26), najbolje p 0,067 (GVZ iznad SMA39) — nije prošlo BH.
Negativan rezultat objavljen. Ništa se ne dodaje u aplikaciju.

## Krug 171 — sezonalnost po satu u danu (londonsko vrijeme): EUR/USD i zlato, H1 (predregistrirano 2026-12-11, prije izračuna)
Literatura: povrati FX-a i zlata imaju obrazac po satu (Ranaldo 2009 — domaća valuta slabi u domaćim satima;
Krohn, Mueller, Whelan 2024 — dolar oko londonskog fiksa u 16 h; Caminschi i Heaney 2014 — zlato oko LBMA fiksa).
Umjesto pogađanja točnih sati, sati se biraju samo na treningu:
- Podaci: Binance H1 EURUSDT i PAXGUSDT, samo pon–pet, sat svijeće u **londonskom vremenu** (Europe/London, prati DST).
- Trening 2020-09 → 2023-12, test 2024-01 → 2026-11.
- Za svaki od 24 sata: Ø log-povrata svijeće (zatvaranje − otvaranje) na treningu i t-vrijednost (Newey-West nije
  potreban, svijeće se ne preklapaju; običan t). Odabrani sati: |t| ≥ 2,5.
- Susjedni odabrani sati istog predznaka spajaju se u blok; trejd = otvaranje prvog sata bloka → zatvaranje zadnjeg,
  smjer = predznak; trošak po trejdu EUR 0,016 %, zlato 0,025 % (kao krugovi 140/155); bez swapa (unutar dana).
- Presuda po instrumentu: test Ø neto > 0 i mjesečni zbroj neto povrata p < 0,05 nakon **BH nad 2** instrumenta;
  ako nijedan sat ne prođe |t| ≥ 2,5 → „nema kandidata“. PF > 2 ili win > 70 % → ručna provjera.
Prolaz → papirnato, NEPOTVRĐENO.

### Krug 171 — ishod: **pao**
- EUR/USD: odabrani sati (London) 0 h long (t 3,2), 9–10 h short (t −3,3/−2,9), 23 h long (t 6,0) → blokovi 0–1 h long,
  9–11 h short, 23–24 h long. Već na treningu neto je samo +0,28 bp po trejdu (bruto obrasci od 1–2 bp jedva pokrivaju
  trošak 1,6 bp). Test 2024–26: n 2283, **−0,88 bp** po trejdu, win 40 %, PF 0,75, mjesečni p 0,998; svaka godina negativna,
  i blok 9–11 h (jedini neto pozitivan na treningu, +1,5 bp) u testu −0,4 bp.
- Zlato: nijedan sat nema |t| ≥ 2,5 na treningu → „nema kandidata“.
Zaključak: satni obrasci FX-a postoje bruto (u skladu s literaturom), ali su manji od troška; za maloprodaju neiskoristivi.

## Krug 172 — H4 lov na zlatu i EUR/USD s dionicama, VIX-om i kratkim prinosom kao vanjskim uvjetom (predregistrirano 2026-12-11, prije izračuna)
Mehanika, gramatika, sito i presuda **identični krugu 169** (x pomaknut 1 dan, x dnevni → H4 posljednja poznata
vrijednost od 00:00 UTC sljedećeg dana; mjesečni zbroj R, BH q = 0,05 unutar klase; 1 500 ideja; sjeme „172-klasa“).
Zlato: PAXG H4, troškovi i podjela kruga 140 (test 2025-01 → 2026-11). EUR: EURUSDT H4 (Binance), trošak 0,016 %, swap
0,01 %, podjela kruga 155 (trening < 2023, validacija 2023–2024, test 2025-01 → 2026-11).
- **zlato_nasdaq:** x = NASDAQ Composite (NASDAQCOM).
- **zlato_vix:** x = VIX (VIXCLS).
- **eur_prinos2:** x = US 2-godišnji prinos (DGS2).
- **eur_vix:** x = VIX.
Prolaz → papirnato, NEPOTVRĐENO.

### Krug 170 — djelomični ishod (indeksi_nafta) i napomena o sjemenu
- indeksi_nafta: **0/1500**; do testa 69, od toga samo 8 pozitivno u testu (2018–26), najmanji mjesečni p 0,17.
- Napomena: krug 170 pokrenut je sa sjemenom „169-klasa“ (kod kruga 169 nije primao sjeme), ne „170-klasa“ kako piše u
  predregistraciji. Sjeme samo bira nasumične ideje i ne ovisi o rezultatima, pa ne utječe na valjanost; ispravljeno od
  kruga 172 (`hunt169.SEED`).

## Krug 173 — H4 lov na zlatu i EUR/USD s BTC-om kao vanjskim uvjetom (predregistrirano 2026-12-11, prije izračuna)
Kao krug 172, ali x = BTCUSDT H4 zatvaranje **iste** svijeće (zatvara se u isto vrijeme kao svijeća instrumenta, dakle
poznato u trenutku signala; isto kao krug 155 za EUR → zlato). Sjeme „173-klasa“, 1 500 ideja po klasi.
- **zlato_btc:** PAXG H4, troškovi i podjela kruga 140.
- **eur_btc:** EURUSDT H4, troškovi i podjela kruga 172.
Presuda: mjesečni zbroj R, BH q = 0,05 unutar klase. Prolaz → papirnato, NEPOTVRĐENO.

### Krug 170 — ishod: **0/3000**
| Klasa | do testa | test Ø > 0 | najmanji mjesečni p | prolaz |
|---|---|---|---|---|
| indeksi_nafta | 69 | 8 | 0,17 | 0 |
| indeksi_prinos | 127 | 69 | 0,023 (BH prag nad 127 ≈ 0,0004) | 0 |
- Ponavljajući motiv u indeksi_prinos: „prinos 10g naglo pao (z < −2) → long indeksi“ (#1305, #510, #847, p 0,05–0,08);
  nije značajno nakon BH i nije zaseban test → ne dodaje se. Moguća buduća predregistrirana hipoteza.

### Krug 172 — ishod: **0/6000**
| Klasa | trening n ≥ 100 (Ø > 0) | do testa | test Ø > 0 | najmanji mjesečni p |
|---|---|---|---|---|
| zlato_nasdaq | 244 (11) | 2 | 2 | 0,19 |
| zlato_vix | 264 (22) | 0 | — | — |
| eur_prinos2 | 371 (38) | 4 | 1 | 0,49 |
| eur_vix | 357 (28) | 1 | 1 | 0,37 |
Napomena o izvođenju: čekač za pokretanje nakon kruga 170 vrtio se jer je `pgrep -f` pronalazio vlastitu naredbu;
ubijen i krug pokrenut ručno — nema utjecaja na rezultate.

### Krug 173 — ishod: **0/3000**
| Klasa | trening n ≥ 100 (Ø > 0) | do testa | test Ø > 0 | najmanji mjesečni p |
|---|---|---|---|---|
| zlato_btc | 258 (30) | 4 | 3 | 0,18 |
| eur_btc | 412 (38) | 9 | 5 | 0,08 |

**Zbroj krugova 169–173: 0 prolaza na 19 500 nasumičnih pravila za forex, zlato i indekse** s vanjskim uvjetima
(nafta, prinosi, realni prinos, GVZ, VIX, NASDAQ, BTC). Već na treningu samo ≈ 10 % pravila s dovoljno trejdova je
pozitivno nakon troškova.

## Krug 174 — povratak omjera parova indeksa (statistička arbitraža), predregistrirano 2026-12-11, prije izračuna
Drugačija obitelj od nasumičnih pravila: tržišno neutralni parovi (Gatev, Goetzmann, Rouwenhorst, RFS 2006; na
indeksima država npr. Balvers, Wu, Gilliland 2000 — povratak relativnih cijena indeksa).
- Indeksi: NDX, Nikkei i 8 NASDAQ država (AU, CA, CH, DE, FR, GB, HK, KR) → 45 parova (SPX/DJIA isključeni, tek od 2016).
- Odabir parova **samo na treningu 2002-01 → 2013-12**: korelacija tjednih log-povrata ≥ 0,7.
- Signal na zatvaranju d: r = log(A/B), z = (r − SMA_L(r)) / σ_L(r). z > k → short A / long B; z < −k → long A / short B.
  **Ulaz na zatvaranju d+1** (izbjegava asinkrona zatvaranja). Izlaz na zatvaranju kad z prijeđe 0 ili nakon 20 dana.
- Povrat = rA − rB (po 1 jedinica nominale po nozi); trošak 0,06 % po trejdu (2 × 0,03 %), swap 0,04 % po noći (2 × 0,02 %).
- Primarno: **L = 20, k = 2**. Test **2014-01 → 2026-11**.
- Prolaz: portfelj svih odabranih parova, mjesečni zbroj neto povrata, Ø > 0 i p < 0,05; n ≥ 100; obje polovice testa
  (2014–19, 2020–26) Ø > 0; robusnost L ∈ {10, 20, 60} × k ∈ {1,5, 2, 2,5}: ≥ 6/9 s Ø neto > 0 u testu. Win > 70 % ili
  PF > 2 → ručna provjera. Prolaz → papirnato, NEPOTVRĐENO (parovi traže dvije pozicije).

### Krug 174 — ishod: **pao** (0/9 konfiguracija pozitivno u testu)
- Odabrano 16 parova (trening, korelacija tjednih povrata ≥ 0,7): uglavnom Europa/Kanada/Australija (DE/FR 0,93).
- Primarno L20 k2: test n 2103, **Ø neto −0,31 %**, win 55 %, PF 0,74, mjesečni p 0,99; polovice +0,02 / −0,60 %.
- Bruto (bez troška i swapa): 2014–19 +0,66 %, 2020–26 **+0,06 %** po trejdu → efekt je gotovo nestao nakon 2020., a
  prosječno držanje 14,8 dana nosi ≈ 0,65 % troška financiranja dviju nogu.
- Nijedna od 9 konfiguracija nije pozitivna u testu. Negativan rezultat objavljen.

## Krug 175 — četvrti nastavak H4 lova: zlato i forex, još 3 000 pravila po klasi (predregistrirano 2026-12-11, prije izračuna)
Identično krugu 157 (gramatika 139, podaci i troškovi kruga 140, sito, presuda po p trejdova), sjeme „175-klasa“.
**BH kumulativno** sa svim prethodnim krugovima iste klase: zlato 140 + 142 (H1) + 150 + 157; forex_h4 140 + 142 (H1) +
150 + 157. Prag je dakle stroži nego u 157. Prolaz → papirnato, NEPOTVRĐENO; PF > 2 ili win > 70 % → ručna provjera.

### Krug 175 — ishod: **zlato 1 / 3000 prolazi (175-1963), forex 0 / 3000**
- Forex H4: do testa 66, BH bazen 335 (kumulativno) → 0.
- Zlato H4: BH bazen 36 (kumulativno 140, 142, 150, 157, 175) → **#1963 prolazi**:
  *LONG kad je zatvaranje iznad SMA135 i RSI(3) > 80; stop 3,73 ATR, cilj 2 R, najviše 4 svijeće (16 h).*
  Trening (2020-09 → 2022) n 140, **+0,007 R** (p 0,38); validacija (2023–24) n 163, +0,048 R; **test (2025-01 → 2026-11)
  n 164, +0,104 R, p 0,0011, PF 1,93, win 60 %**; sreća p 0,005; stabilnost 12/12.
- Ručna provjera (`lab/check175.py`, `lab/output/check175.json`, `shift175.json`):
  - mjesečni zbroj R: **p 0,013**, 65 % pozitivnih mjeseci (23 mj.); 2025 +0,093 R (n 116), 2026 +0,131 R (n 48);
  - pomaknute H4 svijeće +1/+2/+3 h: +0,091 / +0,117 / +0,079 R (sve p < 0,01) → robusno, omjer ≈ 0,92;
  - 12 susjeda u testu: **12/12 pozitivno** (+0,065 … +0,120 R);
  - bez RSI uvjeta (samo iznad SMA135): +0,055 R → RSI(3) > 80 udvostručuje rub;
  - nasumični LONG ulazi (isti izlazi, isti broj, test razdoblje, 1000 ×): Ø +0,019 R, p95 +0,069 → **p 0,003**;
  - preklapanje s postojećim zlatnim pravilima: 140-993 19 %, 140-186 16 %, 150-801 22 %.
  - PF 1,93 < 2, win 60 % → nema znaka greške (na pomaku +2 h PF 2,06 — granično, provjereno: isti signal, druga svijeća).
- **Upozorenje:** na treningu 2020–22 (zlato bez trenda) pravilo je ≈ 0. Rub se pojavio s uzlaznim trendom zlata 2024–26
  — to je obrazac „momentum u trendu“, pa u bočnom ili padajućem zlatu očekujem ≈ 0 ili gubitak. Dodano u noćni popis s
  napomenom. Papirnato, NEPOTVRĐENO.
- Nakon ugradnje u lanac: mjesečni BH unutar zlata 4/4 (cluster_check); kontrola premještanja u testu p 0,003; rang
  max pad −2,3 R. **Korelacija mjesečnih rezultata s postojećim zlatnim pravilima je visoka** (993: 0,61; 801: 0,80;
  186: 0,78) iako se trejdovi preklapaju samo ≈ 20 % → isti režim (trend zlata), nije neovisan izvor povrata. Ako se
  prati uz 801, smanjiti rizik po pravilu.

## Krug 176 — peti nastavak H4 lova na zlatu, još 3 000 pravila (predregistrirano 2026-12-11, prije izračuna)
Identično krugu 175 (gramatika 139, podaci/troškovi kruga 140, sito, presuda po p trejdova), sjeme „176-zlato“,
**BH kumulativno** s 140 + 142 (H1) + 150 + 157 + 175. Prolaz → ručna provjera kao `check175` (mjesečni p, pomaknute
svijeće, susjedi, nasumični long, preklapanje); prolaz ručne provjere → noćni popis, NEPOTVRĐENO.

### Krug 176 — ishod: **0 / 3000** (do testa 9, BH bazen 45). Negativan rezultat objavljen.

## Krug 177 — nastavak 1-satnog lova na zlatu, 3 000 pravila (predregistrirano 2026-12-11, prije izračuna)
Kao krug 142 za klasu zlato_h1 (PAXG H1, troškovi 0,025 % + swap 0,02 %, podjela 2023/2025/2026-12, gramatika 139,
sito i presuda po p trejdova), sjeme „177-zlato_h1“, **BH kumulativno sa svim zlatnim krugovima** (140, 142, 150, 157,
175, 176). Prolaz → ručna provjera kao `check175` → noćni popis, NEPOTVRĐENO.

### Krug 177 — ishod: **0 / 3000** (do testa 29, od toga 20 pozitivno; najbolji #964 p 0,006, BH bazen 74 → ne prolazi).

## Krugovi 178–185 — serija nastavaka lova na zlatu i forexu (predregistrirano 2026-12-11, prije izračuna)
Korisnik traži da se lov ne zaustavlja. Serija se izvodi redom, automatski, s pravilima zaključanima ovdje:
- **Nasumični H4 lov (gramatika 139, podaci/troškovi kruga 140, sito, presuda po p trejdova; kao krug 175):**
  178 zlato (sjeme „178-zlato“), 179 forex_h4 („179-forex_h4“), 182 zlato („182-zlato“), 183 forex_h4
  („183-forex_h4“), 184 zlato („184-zlato“), 185 forex_h4 („185-forex_h4“); 3 000 ideja po krugu.
  **BH kumulativno** sa SVIM prethodnim krugovima iste imovine (zlato: 140, 142 H1, 150, 157, 175, 176, 177 H1 i
  prethodni krugovi serije; forex: 140, 142 H1, 150, 157, 175 i prethodni krugovi serije).
- **Viši timeframe kao vanjski uvjet (gramatika 143, presuda po mjesečnom zbroju R kao krug 169, 1 500 ideja):**
  180 zlato_mtf (PAXG H4, x = dnevno zatvaranje PAXG-a **prethodnog** UTC dana), 181 eur_mtf (EURUSDT H4, x = dnevno
  zatvaranje EURUSDT-a prethodnog dana; troškovi i podjela kruga 172). Sjeme „180-zlato_mtf“, „181-eur_mtf“.
- Svaki prolaz → ručna provjera kao `check175` (mjesečni p < 0,05, pomaci svijeća +1/+2/+3 h svi > 0, ≥ 2/3 susjeda
  > 0 u testu, Ø iznad p95 nasumičnih long/short ulaza). Prolaz ručne provjere → noćni popis, NEPOTVRĐENO.
  Ručna provjera je dodatno sito: pravilo koje je padne ostaje zapisano kao „prošlo BH, palo ručnu provjeru“.

## Krugovi 186–187 — rizik-barometar AUD/JPY kao vanjski uvjet (predregistrirano 2026-12-11, prije izračuna)
AUD/JPY je klasični pokazatelj sklonosti riziku. Mehanika, gramatika 143, sito i presuda **kao krug 169** (mjesečni
zbroj R, BH q = 0,05 unutar klase, 1 500 ideja), x = AUD/JPY (FRED, AUD/USD ÷ JPY/USD) **prethodnog dana**.
- **186 indeksi_audjpy:** 12 indeksa kruga 138, troškovi i podjela kruga 138 (test 2018-01 → 2026-11). Sjeme „186-…“.
- **187 forex_audjpy:** EUR, GBP, CHF, CAD, NOK, SEK, NZD prema USD (bez AUD i JPY koji čine x), troškovi i podjela
  kruga 169 forex (test 2018-01 → 2026-11). Sjeme „187-…“.
Prolaz → ručna provjera (mjesečni p, polovice testa, susjedi), NEPOTVRĐENO.

## Krugovi 188–189 — H4 lov s price action gramatikom: zlato i forex (predregistrirano 2026-12-11, prije izračuna)
Novi prostor pravila koji nasumični lov dosad nije imao. Gramatika 139 + 9 price action uvjeta (svaka ideja ima barem
jedan): inside bar, engulfing, pin bar (fitilj ≥ w raspona), IBS (zatvaranje u donjih t raspona), rastezanje
(≥ k ATR ispod SMA n), sat svijeće (UTC 0/4/…/20), najuža svijeća zadnjih n, gap (≥ g ATR), ispod donje Bollinger
trake (n, k); sve zrcalno za SHORT. `lab/hunt188.py`.
- **188 zlato** (PAXG H4), **189 forex_h4** (EURUSDT + GBPUSDT H4), podaci/troškovi/podjela kruga 140, sito i presuda
  po p trejdova, 3 000 ideja, sjeme „188-zlato-pa“, „189-forex_h4-pa“.
- **BH kumulativno** sa svim prethodnim lovovima iste imovine (kao serija 178–185, uključujući sve krugove serije).
- Prolaz → ručna provjera kao `check_rule` (mjesečni p < 0,05, pomaci +1/+2/+3 h > 0, ≥ 2/3 susjeda > 0, iznad p95
  nasumičnih ulaza) → noćni popis, NEPOTVRĐENO.

## Krugovi 190–191 — dnevni lov s gramatikom za podatke samo sa zatvaranjem: indeksi i G10 forex (predregistrirano 2026-12-11, prije izračuna)
Gramatika 139 + 5 novih uvjeta (svaka ideja ima barem jedan): pad ≥ d od najvišeg zatvaranja zadnjih n dana;
z-vrijednost n-dnevnog povrata (prozor w) ispod −z; zatvaranje ≥ z σ ispod SMA n; dio mjeseca (1.–10., 11.–20.,
21.+); n tjedana zaredom pad (tjedan poznat tek od idućeg ponedjeljka). Sve zrcalno za SHORT. `lab/hunt190.py`.
- **190 indeksi_cl:** 12 indeksa kruga 138, troškovi i podjela kruga 138 (test 2018-01 → 2026-11).
- **191 forex_cl:** 9 G10 valuta (FRED), trošak 0,02 %, swap 0,01 %, podjela 2010/2018/2026-12.
- 3 000 ideja po klasi, sjeme „190-indeksi_cl“, „191-forex_cl“; sito kruga 139; **presuda po mjesečnom zbroju R, BH
  q = 0,05 unutar klase** (kao krug 169).
Prolaz → ručna provjera (polovice testa, susjedi, kontrola nasumičnim ulazima) → NEPOTVRĐENO.

### Krugovi 178–187 — ishod: **0 prolaza** (zlato 9 000 + forex 9 000 + MTF 3 000 + AUD/JPY 3 000 pravila)
| Krug / klasa | do testa | test Ø > 0 | najmanji p (H4: p trejdova; MTF/AUD-JPY: mjesečni) | prolaz |
|---|---|---|---|---|
| 178_zlato | 3 | 3 | 0.00288 | 0 |
| 179_forex_h4 | 66 | 21 | 0.107 | 0 |
| 182_zlato | 4 | 3 | 0.0286 | 0 |
| 183_forex_h4 | 59 | 21 | 0.0583 | 0 |
| 184_zlato | 6 | 4 | 0.0269 | 0 |
| 185_forex_h4 | 59 | 10 | 0.13 | 0 |
| eur_mtf | 4 | 2 | 0.229 | 0 |
| zlato_mtf | 4 | 3 | 0.0239 | 0 |
| forex_audjpy | 19 | 3 | 0.375 | 0 |
| indeksi_audjpy | 57 | 16 | 0.0685 | 0 |
- Zlato 178 #najbolji p 0,003 nije prošao kumulativni BH (bazen 77). Forex H4: od 184 pravila koja su stigla do testa
  samo 52 pozitivna (28 %) — na H4 EUR/GBP pravila s treninga 2020–22 u testu 2025–26 uglavnom gube.

### Krugovi 188–191 — ishod: **0 prolaza** (12 000 pravila)
| Krug / klasa | do testa | test Ø > 0 | najmanji p | prolaz |
|---|---|---|---|---|
| 188 zlato (price action) | 4 | 3 | 0,049 (p trejdova; NR8 long) | 0 |
| 189 forex_h4 (price action) | 47 | 10 | 0,092 | 0 |
| 190 indeksi_cl | 138 | 43 | 0,0057 (mjesečni) | 0 |
| 191 forex_cl | 18 | 8 | 0,024 (mjesečni) | 0 |
- Ponavljajući motiv u 190: **„n tjedana zaredom pad → long indeks“** (#964 n 201, +0,51 R, p 0,006; #1833 5 tjedana,
  p 0,011). Ne prolazi BH nad 138. Kao hipoteza ide u krug 192 na NEVIĐENIM podacima.
- Ispravak teksta iznad (krugovi 178–187): „Zlato 178 #najbolji p 0,003“ = najbolje pravilo kruga 178 imalo je p 0,003.

## Krug 192 — „tjedni niz padova → long“ na neviđenim američkim sektorima (predregistrirano 2026-12-11, prije izračuna)
Hipoteza iz kruga 190 (otkrivena na testu 2018–26 indeksa, dakle **mora** se provjeriti na drugim podacima): 9 NASDAQ
US sektorskih indeksa (fred103, od 2011; nisu korišteni u krugu 190), dnevno, mehanika kruga 138 (signal na
zatvaranju, ulaz sljedeće otvaranje = zatvaranje, ATR stop), trošak 0,03 %, swap 0,02 %.
- Signal: prvi trgovinski dan nakon što je **n tjedana zaredom** (petak → petak) završilo padom. LONG, stop 2 ATR,
  cilj 1,5 R, najviše 30 dana. **Primarno n = 3**, sekundarno n = 4 (informativno).
- Razdoblje 2012-01 → 2026-11, jedan test (nema odabira).
- Prolaz: portfelj 9 sektora, mjesečni zbroj R, Ø > 0 i p < 0,05; n ≥ 100; obje polovice (2012–18, 2019–26) Ø > 0;
  ≥ 6/9 sektora Ø > 0; Ø iznad p95 nasumičnih long ulaza (isti broj, isti izlazi, 500 ×). Prolaz → podrška za
  isto pravilo na US100/US500 (NEPOTVRĐENO), papirnato.

## Krug 193 — ORDER FLOW, FOOTPRINT i LIKVIDNOST na zlatu i EUR/USD sa STVARNIM taker volumenom (predregistrirano 2026-12-11, prije izračuna)
Korisnik traži order flow / footprint / liquidity strategije. Krugovi 44 i 84 imali su stvarni flow samo za BTC/ETH;
za zlato i forex „nema volumena“. **Novo:** Binance PAXGUSDT (zlato) i EURUSDT (EUR/USD) imaju 1-min svijeće s
**taker-buy volumenom** (agresivni kupci; prodavači = volumen − taker buy) → delta, CVD, VWAP, volume profile i
footprint (procjena: 1-min volumen pripisan cjenovnom razredu zatvaranja minute) su stvarni **za to tržište**
(Binance spot, ne cijeli FX/zlato market — ograničenje). Podaci 2020-09 → 2026-11 (`lab/of193_fetch.py`).
**Timeframe:** M15 i H1 (iz 1-min). **Trening 2020-09 → 2023-12, test 2024-01 → 2026-11.** Troškovi: zlato 0,025 %,
EUR 0,016 % po trejdu (kao krug 140). Ulaz na otvaranju sljedeće svijeće, SL/TP unutar svijeće (SL prvi), najviše
32 svijeće. Jedini parametar koji se bira na treningu: TP ∈ {1,5; 2; 3} R. LONG; SHORT zrcalno.
**Modeli (7):**
- **OF1 CVD divergencija + sweep:** low svijeće < najniži low prethodnih 24, zatvaranje iznad te razine, a CVD
  (od 00:00 UTC) viši nego na svijeći prethodnog najnižeg low-a. SL ispod low-a − 0,1 ATR.
- **OF2 apsorpcija:** svijeća je novi 24-svijećni low, delta z (96) < −2 (jaka prodaja), a zatvaranje u gornjoj
  polovici svijeće. SL ispod low-a − 0,1 ATR.
- **OF3 proboj s deltom:** zatvaranje > najviši high prethodnih 24, delta z > 1,5 i CVD rast zadnjih 24 > 0. SL 1,5 ATR.
- **OF4 footprint složeni imbalance:** u svijeći ≥ 3 uzastopna cjenovna razreda (zlato 0,05 %, EUR 0,02 %) gdje
  kupnja ≥ 3 × prodaja, u donjoj polovici svijeće, i svijeća zatvori gore. SL ispod low-a − 0,1 ATR.
- **OF5 VWAP povratak s deltom:** zatvaranje prijeđe iznad dnevnog VWAP-a, delta z > 1, zatvaranje iznad POC-a
  prethodnog dana. SL 1,5 ATR.
- **LQ1 sweep PDL (likvidnost prethodnog dana):** low ispod low-a prethodnog dana, zatvaranje natrag iznad, delta
  svijeće > 0. SL ispod low-a − 0,1 ATR.
- **LQ2 sweep jednakih low-ova:** dva fraktalna swing low-a (3 svijeće) u zadnjih 48 unutar 0,1 ATR; svijeća ide
  ispod oba i zatvori iznad; SL ispod low-a − 0,1 ATR.
**K = 14** (7 modela × M15/H1; zlato + EUR zajedno). **Prolaz:** trening Ø > 0 (uz odabrani TP); test n ≥ 50,
Ø neto R > 0, p < 0,05/14; obje polovice testa (2024, 2025–26) Ø > 0; Ø iznad p95 kontrole (isti ulazi, nasumičan
smjer, 500 ×). PF > 2 ili win > 70 % → ručna provjera. Informativno: po instrumentu, bez troškova.
Prolaz → papirnato, NEPOTVRĐENO. Neuspjeh se objavljuje.

## Krug 192 — izvođenje
Pokreće se zajedno s 193 (jeftin test), pravila zaključana iznad.

### Krug 192 — ishod: **prolazi na sektorima (n = 3), ali NE na US100/US30 → informativno, ne ide u aplikaciju**
- **n = 3 (primarno):** 9 sektora 2012–2026: n 323, **+0,27 R**, win 56 %, PF 1,39, **mjesečni p 0,023**, polovice
  +0,32 / +0,23 R, 8/9 sektora > 0, nasumični long ulazi Ø −0,02, p95 +0,14 → **svi kriteriji prolaza ispunjeni.**
- n = 4 (sekundarno): n 117, +0,23 R, p 0,11, ispod p95 kontrole → ne prolazi.
- Informativno, isto pravilo (n = 3, stop 2 ATR, 1,5 R, 30 dana) na trgovanim indeksima:
  NDX 1986–2017 n 72, −0,06 R; **NDX 2018–26 n 22, −0,40 R**; SPX 2018–26 n 20, +0,36 R; DJIA 2018–26 n 23, −0,26 R;
  od 2025. sva tri negativna (n 3–5).
- Zaključak: efekt postoji na širem skupu sektora, ali na US100 i US30 (ono što korisnik trguje) ne radi; uzorak na
  indeksima je malen (≈ 2–3 signala godišnje). **Ne dodaje se kao signal**; ostaje zapisano kao NEPOTVRĐENO.

## Krug 194 — GitHub roboti (predregistracija, prije računanja)
Korisnik: „pretraži GitHub, ako netko ima trading bota koji radi, prekopiraj ga i istestiraj“. Pretraga GitHub API
(forex/xauusd/gold/mt5/EA, sortirano po zvjezdicama). Kod se **samo čita** (klon u scratchpad), ne pokreće; pravila
se ručno prenose u `lab/gh194.py`. Podaci: Binance PAXGUSDT 1m (isti kao krug 193), 2020-09 → 2026-11, radni dani.
Trošak 0,025 % po trejdu (round trip), cijene u $ kao zlato (PAXG ≈ XAU).

**Nije testirano, informativno:** geraked/metatrader5 (727 ★, 11 EA). Autor u svakom izvještaju sam piše da
„čista“ strategija dugoročno nije bila profitabilna i da je profitabilna tek s grid tehnikom (doplaćivanje protiv
trenda = skriveni rizik repa). Grid se ne testira i ne preporučuje.

Tri robota za zlato s jasnim pravilima (doslovni prijenos, parametri autora, ništa se ne optimizira):
- **B1 Sunrise Ogle** (ilahuerta-IA/backtrader-pullback-window-xauusd, 83 ★; autorov test 2020-07 → 2025-07,
  175 trejdova, PF 1,64, bez troškova). M5, samo long: EMA(1) prijeđe iznad EMA14/EMA14/EMA24 (bilo koje), close >
  EMA100, ATR(10) ≤ 2,0 $; zatim točno 3 uzastopne crvene svijeće (zelena prije toga poništava); ako ATR porastao od
  signala, porast mora biti 0,2–1,6 $; prozor 1 svijeća: high ≥ high zadnje crvene (+0,001 × raspon) → ulaz na
  otvaranju sljedeće; low ≤ low zadnje crvene → natrag na čekanje povlačenja. SL 4,5 ATR, TP 6,5 ATR.
- **B2 FvgGold** (foeed/FvgGold-EA, 73 ★; autorov test samo 2026-01 → 2026-07). M15, H1 EMA50/200 smjer, FVG ≥ 0,25 $,
  starost 2–20 svijeća, ocjena (veličina/ATR × 30 + tijelo/raspon × 30 + 20 smjer + svježina × 10 + 10 ako
  diskont/premija prema H1 EMA50 + 20 ako OB) ≥ 50; killzone 7–10 i 12–21 GMT; limit na rub FVG ± 1,5 $, SL 3 $ iza
  ruba, TP 1,5 R, break-even na +0,5 ATR; najviše 1 nalog/pozicija; FVG nestaje kad cijena prijeđe sredinu.
- **B3 GOLD_ORB** (yulz008/GOLD_ORB, 356 ★, 2022., bez objavljenog testa). Pojednostavljeno: raspon = high/low prve
  3 H1 svijeće dana (od 23:00 UTC ≈ 01:00 server), zatvaranje H1 iznad/ispod → ulaz na sljedećem otvaranju, SL 4 $,
  TP 12 $, najviše 2 trejda dnevno, izlaz do kraja dana. (Trailing i „candle composition“ izostavljeni → oznaka
  „pojednostavljeno“.)

**Primarni test = razdoblje izvan autorovog testa** (pravi OOS): B1 2025-08 → 2026-11; B2 2020-09 → 2025-12 i
2026-08 → 2026-11; B3 2023-01 → 2026-11. **K = 3.** Prolaz: OOS n ≥ 30, Ø neto R > 0, jednostrani t-test p < 0,05/3,
obje polovice OOS-a Ø > 0. Informativno: cijelo razdoblje, bez troškova, po godinama. PF > 2 ili win > 70 % → ručna
provjera. Prolaz → papirnato, NEPOTVRĐENO. Neuspjeh se objavljuje.

## Krug 195 — Monte Carlo (GBM) predikcija smjera (predregistracija, prije računanja)
Korisnik: „ima neka Monte Carlo strategija, isprobaj je“. GitHub: je-suis-tm/quant-trading (11 tisuća ★) „Monte Carlo
project“ — autor sam zaključuje da GBM Monte Carlo ne predviđa cijenu; YQTS (XAU) koristi MC samo za rizik. Testira se
uobičajena „MC predikcija“: na zatvaranju t iz zadnjih L log-povrata procijeni μ, σ; simuliraj 10 000 GBM putanja H
svijeća naprijed; p_up = udio putanja iznad S_t. **Long ako p_up ≥ θ, short ako p_up ≤ 1 − θ.** Ulaz na zatvaranju
t+1, izlaz na zatvaranju t+1+H, bez preklapanja (sljedeći signal tek nakon izlaza).
Napomena: uz 10 000 putanja p_up ≈ Φ(μ·√H/σ) (provjerava se na uzorku), tj. to je filtar trenda.
Mreža: L ∈ {20, 60, 120}, H ∈ {5, 20}, θ ∈ {0,55, 0,60} = 12 po klasi. Klase: zlato H4 (PAXG 2020-09 → 2026-11),
forex D (EUR, GBP, JPY, CHF, AUD, NZD, CAD, NOK; FRED 1990 → 2026-11), indeksi D (NDX, SPX, DJIA, FRED). **K = 36.**
Trošak po trejdu: zlato 0,025 %, forex 0,01 %, indeksi 0,02 %. Test = zadnjih 40 % vremena po klasi.
Prolaz: test Ø neto povrat > 0, p < 0,05/36 (mjesečni zbroj povrata, jednostrani t), obje polovice testa Ø > 0.
Informativno: godišnji povrat bez poluge (CAGR), cijelo razdoblje. Prolaz → papirnato, NEPOTVRĐENO.

### Krug 195 — ishod: **0 / 36 prolaza**
- Provjera: analitički p_up = doslovni MC s 10 000 putanja (najveća razlika 0,0097) → „MC predikcija“ = filtar trenda.
- Zlato H4 (test ≈ 2024-07 → 2026-11): sve 12 kombinacija Ø > 0 (trend zlata), najbolje L120/H20 θ 0,55: n 174,
  +0,33 %/trejd, p 0,037, ~23 % god.; θ 0,60: p 0,032 — sve iznad praga 0,05/36 = 0,0014 → ne prolazi.
- Forex D: svih 12 negativno (−1 do −17 % god.). Indeksi D: 0 značajnih (najbolje L120/H20 θ 0,60 p 0,031).
- Zaključak: Monte Carlo (GBM) ne daje predikciju iznad onoga što daje obični trend filtar; isti zaključak kao autor
  je-suis-tm. Neuspjeh objavljen. Informativno, nije financijski savjet.

## Krug 196 — je-suis-tm London Breakout i Dual Thrust (predregistracija, prije računanja)
Izvor: je-suis-tm/quant-trading (11 tisuća ★), skripte pročitane, ne pokrenute; pravila ručno u `lab/jstm196.py`.
Podaci: Binance EURUSDT i PAXGUSDT 1m (krug 193), 2020-09 → 2026-11, radni dani, cijena = zatvaranje minute.
- **LB London Breakout:** raspon = high/low minuta 07:00–07:59 GMT; 08:00–08:29: cijena > gornja → long, < donja →
  short (jedan ulaz dnevno), osim ako je proboj > 0,9 % cijene (autorovih 0,01 na GBPUSD); izlaz na ±0,45 % od ulaza
  (autorovih 50 pipsa) ili u 17:00 GMT.
- **DT Dual Thrust:** dnevne svijeće sesije 08:00–17:00 GMT; range = max(HH − LC, HC − LL) zadnjih 5 sesija; u 08:00
  gornja = open + 0,5·range, donja = open − 0,5·range; iznad gornje long, ispod donje short, okretanje dopušteno,
  zatvaranje u 17:00.
Trošak po ulazu/izlazu (round trip): EUR 0,016 %, zlato 0,025 %. **K = 4** (2 strategije × 2 instrumenta).
Prolaz: n ≥ 100, Ø neto > 0, p (mjesečni zbroj) < 0,05/4, obje polovice razdoblja Ø > 0. Informativno: CAGR bez poluge.

## Krug 197 — TradingSignalBot TradingView strategije (predregistracija, prije računanja)
Izvor: TradingSignalBot/tradingview-strategies (Pine v6, autor kaže da nisu testirane). Pine pročitan, pravila ručno u
`lab/tsb197.py`, zadane postavke autora. Ulaz na zatvaranju signalne svijeće, SL autora, **TP2 = 2R** (primarno), izlaz
najkasnije nakon 20 svijeća („Levels run for 20“); SL prije TP u istoj svijeći. Trošak kao krug 193.
- **ORB** M5: raspon 9:30–9:45 NY; prvo zatvaranje izvan do 12:00 NY; SL druga strana raspona.
- **LDN** M15: azijski raspon 19:00 NY → otvaranje Londona 08:00 London; proboj zatvaranjem do 11:00 London; preskoči ako
  raspon > 0,6 × prosječni dnevni raspon (14); SL druga strana.
- **SWEEP** M15: PDH/PDL; 3:00–12:00 NY probijanje pa zatvaranje natrag unutar ≤ 4 svijeće; SL iza ekstrema + 0,1 ATR.
- **ST** H1: Supertrend(10, 3) promjena smjera; SL na liniji.
- **EMA** M15: EMA9 × EMA21, filtar EMA200; SL najniži low/najviši high 10 svijeća (min 0,5 ATR).
- **MACD** M15: MACD(12,26,9) križanje ispod/iznad nule, filtar EMA200; SL kao EMA.
Instrumenti: PAXGUSDT, EURUSDT 2020-09 → 2026-11. **K = 12.** Prolaz: n ≥ 100, Ø neto R > 0, p (mjesečni zbroj R)
< 0,05/12, obje polovice razdoblja Ø > 0. Informativno: TP1/TP3. Prolaz → papirnato, NEPOTVRĐENO.

## Krug 198 — revizija motora (predregistracija, prije računanja)
Korisnik pita: „jesi li se zapitao da možda zbog tebe (koda) strategije ne prolaze?“ Provjera `lab/audit198.py`:
1. **Nulti test:** slučajni hod (700 dana minuta, bez ruba), trošak 0 → svih 6 strategija kruga 197: Ø bruto R mora
   biti ≈ 0 (95 % CI sadrži 0 ili je |Ø| < 0,05 R).
2. **Ugrađeni rub:** isti slučajni hod, nakon svakog EMA signala cijena kroz 20 svijeća ode 1 ATR u smjeru signala →
   simulator mora pokazati jasno pozitivan Ø R (donja granica CI > 0,2 R).
3. **ICT zoo (kod kruga 66) na slučajnom hodu:** bruto R i kontrola slučajnog smjera ≈ 0 po ulazu (CI sadrži 0 ili
   |Ø| < 0,05 R; dopušten mali minus od pravila „SL prije TP“).
4. **„SL prije TP“ u istoj svijeći:** na stvarnom PAXG 2022 svaki takav trejd razriješiti 1-minutnim podacima;
   pristranost po trejdu < 0,03 R → pravilo nije uzrok neuspjeha.
Ako ijedna točka padne: to je bug, popravlja se i ponovno pokreću zahvaćeni krugovi (novi brojevi krugova).

## Krug 199 — Seasonal tendencies (sezonalnost mjeseca u godini), walk-forward (predregistracija, prije računanja)
Korisnik: „Seasonal tendencies“. Ranije testirano: prijelaz mjeseca, dan prije praznika, sat u danu, dan u tjednu —
nije testirano: **mjesec u godini** (seasonax stil). Pravilo bez gledanja unaprijed: za godinu Y i mjesec m uzmi povrate
mjeseca m u svim godinama < Y (najmanje 15 godina); t-statistika ≥ 1,0 → long cijeli mjesec m, ≤ −1,0 → short, inače
ništa. Trošak 1 round trip po mjesecu (FX 0,01 %, indeksi 0,02 %). Podaci FRED dnevno (mjesečni zbroj log-povrata):
forex 8 valuta (1971/1990 →), indeksi NDX, SPX, DJIA. **K = 2** (forex, indeksi skupno). Test: sve godine od kad
ima ≥ 15 godina povijesti do 2026-11. Prolaz: Ø mjesečni neto > 0, jednostrani p < 0,025, obje polovice razdoblja > 0,
Ø > Ø slučajnog smjera (1000 ×, p95). Informativno: godišnji povrat bez poluge, najbolji mjeseci.

### Krug 199 — ishod: **0 / 2**
- Forex (8 valuta, od 1986): 409 mjeseci, Ø −0,03 %/mj., p 0,60, polovice −0,11 / +0,05 % → ne prolazi.
- Indeksi (od 2001): 124 mjeseca, Ø +0,70 %/mj., p 0,105, prva polovica −0,82 %, ispod p95 kontrole (0,89 %) →
  ne prolazi. Sezonalnost mjeseca u godini nije stabilna izvan uzorka. Informativno, nije financijski savjet.

### Krug 198 — ishod revizije
- Nove strategije (197): nulti test u redu (5/6 CI sadrži 0; EMA −0,07, CI do −0,004 — granično, šum uz 14 testova);
  ugrađeni rub prepoznat (+0,18 R, CI 0,11–0,25). „SL prije TP u istoj svijeći“ na PAXG 2022: 0 takvih trejdova.
- **ICT simulator kruga 66 ima dvije slabosti:** (1) u svijeći ulaza broji se stop, a cilj ne → pesimizam ≈ −0,05 R
  za limit ulaze (nulti test: fvg_ce −0,07, ote −0,07; kontrola ote −0,18); (2) nema minimalnog stopa → R repovi
  (jedan turtle trejd na slučajnom hodu +1914 R), pa su prosjeci nestabilni.
- Na stvarnim Binance podacima 2021–26 ICT ulazi su **bruto** ≈ 0 (PAXG ukupno −0,07 R, najbolji OTE +0,03, FVG
  +0,01; EUR −0,01) → slabosti ne objašnjavaju neuspjeh, ali se ispravljaju u krugu 200.

## Krug 200 — ICT zoološki vrt s ispravljenim simulatorom (1 min) i korisnikovim upravljanjem (predregistracija)
Korisnik: „u svaki backtest ulaziš 1 % i imaš minimalno 1:2 RR; prvo fiksni 1:2, pa na 1:2 skini 50 % i ostavi do
kraja take profita; vidi što bolje prolazi“. Signali = kod kruga 66 (8 ICT ulaza + Silver Bullet; sesije london,
ny_am, ny_pm, all; bias none/sma20/midnight), M5 iz Binance 1m, PAXGUSDT + EURUSDT 2020-09 → 2026-11.
**Ispravljeni simulator** (`lab/ict200.py`): ispuna i izlaz minutu po minutu; u minuti ispune limita broje se samo
razine s druge strane smjera dolaska (one sigurno nakon ispune); tržišni ulaz broji cijelu minutu; SL prije TP u istoj
minuti; izlaz najkasnije 16:00 NY; trošak = 0,025 % (zlato) / 0,016 % (EUR) cijene po trejdu, u R.
**Izlazi:** **A** fiksni TP 2R. **B** 50 % na 2R, ostatak do cilja likvidnosti (ako nije ≥ 2R dalje od 2R razine →
4R), nakon 2R stop ostatka na ulaz. B0 (isto bez break-evena) samo informativno.
Konfiguracije: 99 × {A, B} = 198. Trening 2020-09 → 2023-12: n ≥ 100, Ø > 0, BH q 0,10; validacija 2024: Ø > 0,
p < 0,05; test 2025-01 → 2026-11: n ≥ 100, Ø > 0, p < 0,05/k (k = preživjeli), bez 5 najboljih > 0, Ø > kontrole
(slučajni smjer). PF > 2 ili win > 70 % → ručna provjera. **Informativno za sve:** godišnji povrat i najveći pad uz
1 % rizika po trejdu (složeno), A vs B. Prolaz → papirnato, NEPOTVRĐENO.
**Dopuna kruga 200 prije pokretanja na stvarnim podacima:** nulti test novog simulatora pokazao je da sićušni stopovi
(nekoliko centi) uz izlaz u 16:00 daju R repove → **minimalni stop = 0,5 × ATR(14, M5)** (stop se udaljava, trejd ostaje).
Provjera nakon dopune (slučajni hod, 3 sjemena): R ograničen na [−1, 2]; turtle 1:2 pogađa TP 33,3 %, SL 65,2 %,
vrijeme 1,6 % = točno teorija bez ruba (2·⅓ − ⅔ ≈ 0); svi ulazi zajedno Ø 0,006 / −0,007 / 0,016 R (±0,035).

### Krug 196 — ishod: **0 / 4**
| | n | Ø %/trejd | p (mj.) | god. | polovice |
|---|---|---|---|---|---|
| London Breakout EUR | 1070 | +0,004 | 0,37 | +0,5 % | +0,009 / −0,001 |
| Dual Thrust EUR | 344 | −0,036 | 0,86 | −2,1 % | −0,03 / −0,04 |
| London Breakout zlato | 1019 | −0,062 | 1,00 | −9,7 % | −0,10 / −0,03 |
| Dual Thrust zlato | 287 | −0,028 | 0,73 | −1,4 % | −0,07 / +0,03 |
Neuspjeh objavljen. Informativno, nije financijski savjet.

### Krug 194 — ishod: **0 / 3** (GitHub roboti za zlato)
- **B1 Sunrise Ogle** (autor: PF 1,64 na 2020-07 → 2025-07): OOS 2025-08 → 2026-11 samo n 13 (filtar ATR ≤ 2 $ je
  vezan za cijenu zlata ~1800–2000 $; na 4000 $ gotovo nikad ne propušta), Ø −1,16 R; cijelo razdoblje n 60, −0,32 R.
  Autorov rezultat se na našim podacima ne ponavlja ni u njegovom razdoblju.
- **B2 FvgGold** (autor: +48,7 % u 6 mj. 2026): 2020-09 → 2025-12 n 302, bruto +0,02 R, neto −0,09 R, p 0,96. Varijanta
  s istekom naloga (info): n 2763, −0,11 R.
- **B3 GOLD_ORB (pojednostavljeno):** OOS n 1884, −0,37 R; cijelo n 3002, −0,41 R.

### Krug 197 — ishod: **0 / 12** (TradingSignalBot)
Sve 12 kombinacija negativne (TP 2R): ORB −0,14 / −0,11 R, London −0,06 / −0,02, Sweep −0,12 / −0,03, Supertrend
−0,02 / −0,10, EMA −0,24 / −0,23, MACD −0,29 / −0,32 (zlato / EUR); n 547–3279. Neuspjeh objavljen.

### Krug 200 — ishod: **0 / 198** (trening BH 0 → validacija 0 → test 0)
Ispravljeni 1-min simulator, PAXG + EUR 2020-09 → 2026-11, „all“ sesija bez biasa, neto R / god. uz 1 % rizika / najveći pad:
| ulaz | A fiksni 1:2 | B 50 % na 2R + BE | kontrola (slučajni smjer, A) |
|---|---|---|---|
| fvg | −0,21 R / −51 % / −99 % | −0,24 R | −0,23 |
| fvg_ce | −0,30 | −0,32 | −0,34 |
| ote | −0,36 | −0,42 | −0,38 |
| ob | −0,23 | −0,27 | −0,24 |
| breaker | −0,22 | −0,24 | −0,21 |
| unicorn | −0,20 | −0,26 | −0,21 |
| ifvg | −0,29 | −0,31 | −0,37 |
| turtle | −0,32 | −0,33 | −0,37 |
| silver bullet | −0,21 | −0,24 | −0,28 |
- Svaki ulaz ≈ kontroli slučajnog smjera → **nema smjernog ruba**; gubitak ≈ trošak (spread na M5 stopovima ≥ 0,5 ATR).
- **A (fiksni 1:2) je u svih 9 ulaza bolji od B** (50 % na 2R + ostatak); B0 bez BE između.
- Najbolji na treningu: ote | ny_pm | sma20 A, n 141, +0,12 R, p 0,16 — daleko od praga.
Zaključak: ni s ispravljenim simulatorom ni s korisnikovim upravljanjem ICT ulazi na M5 nisu profitabilni nakon troškova.
Informativno, nije financijski savjet.

### Krug 193 — ishod: **0 / 14** (order flow, footprint, likvidnost; stvarni Binance taker volumen)
Test 2024-01 → 2026-11, PAXG + EUR, neto R (bruto u zagradi): OF1 CVD divergencija + sweep M15 −0,33 (+0,01), H1 −0,23;
OF2 apsorpcija −0,24 / −0,07; OF3 proboj s deltom −0,14 (+0,04) / −0,06 (+0,01); OF4 footprint složeni imbalance −0,19 /
−0,15; OF5 VWAP + delta −0,25 / −0,08; LQ1 sweep PDL −0,29 / −0,23; LQ2 sweep jednakih low-ova −0,31 / −0,13.
Trening negativan u svih 14; bruto ≈ 0 (−0,11 … +0,04) → stvarni podaci o kupnji/prodaji ne daju smjerni rub na
zlatu i EUR. Neuspjeh objavljen. Informativno, nije financijski savjet.

### Informativno (2026-12-11): pravilo 175-1963 (zlato H4) uz 1 % rizika po trejdu, složeno
| razdoblje | n | Ø R | god. % | najveći pad |
|---|---|---|---|---|
| trening 2020–22 | 140 | +0,007 | +0,3 % | −3,5 % |
| validacija 2023–24 | 163 | +0,048 | +3,9 % | −1,9 % |
| test 2025–26 | 164 | +0,104 | +9,2 % | −2,3 % |
Rub raste s uzlaznim trendom zlata; nije jamstvo. Bez promjene kriterija. Informativno, nije financijski savjet.

## Krug 201 — dolarski tok zaštite tečaja na kraju mjeseca (Melvin i Prins, JIMF 2015) (predregistracija, prije računanja)
Ideja (objavljena): strani fondovi koji drže američke dionice zaštićuju tečaj; ako su američke dionice tijekom mjeseca
nadmašile domaće, na kraju mjeseca moraju **prodati USD** (i obrnuto) → USD slabi oko londonskog fixinga zadnjeg dana.
Pravilo: T = zadnji radni dan mjeseca (FRED H.10, podnevni tečaj NY ≈ nakon fixinga), S = T − 3. rel = povrat US
dionica (NASDAQ Composite, FRED) od kraja prošlog mjeseca do S − povrat domaćeg indeksa u lokalnoj valuti (NASDAQNQ
DE+FR prosjek za EUR, GB, CH, CA, AU; Nikkei za JPY). rel > 0 → long strana valuta, rel < 0 → short; ulaz tečaj T − 2,
izlaz tečaj T. Trošak 0,01 % po trejdu. Razdoblje 2001-05 → 2026-11, 6 valuta skupno (Ø po mjesecu). **K = 1.**
Prolaz: Ø mjesečni neto > 0, jednostrani p < 0,05, obje polovice > 0 i razdoblje nakon objave (2015-07 →) > 0.
Informativno: po valuti, izlaz T + 1, godišnje uz 1 % rizika nije primjenjivo (nema stopa) → povrat bez poluge.

### Krug 201 — ishod: **ne prolazi**
308 mjeseci, Ø −0,011 %/mj., p 0,66, pogodak 50 %; polovice −0,03 / +0,01 %; nakon objave (2015-07 →) +0,018 %, p 0,31.
Po valuti: GBP +0,06, JPY +0,03, ostale negativne. Izlaz T + 1: −0,006 %. Na dnevnim podnevnim tečajevima efekt se ne vidi.

## Krug 202 — presječni momentum valuta (Menkhoff, Sarno, Schmeling, Schrimpf, JFE 2012) (predregistracija)
Nije testirano za FX (samo kripto). Svaki kraj mjeseca rang 9 G10 valuta prema USD (EUR/DEM do 1998. nema → EUR od
1999.; ostale od 1971., FRED H.10) po povratu zadnjih F mjeseci; **long 3 najjače, short 3 najslabije**, jednake težine,
drži 1 mjesec. F ∈ {1, 3, 12} → **K = 3**. Trošak 0,02 % po promijenjenoj poziciji (promet). Razdoblje 1972 → 2026-11.
Prolaz: Ø mjesečni neto > 0, p < 0,05/3, obje polovice > 0, nakon objave (2012-07 →) > 0. Informativno: god. %, Sharpe,
najveći pad bez poluge. Bez kamatnog diferencijala (spot) — konzervativno za momentum.

### Krug 202 — ishod: **0 / 3**
F1: 668 mj., +0,074 %/mj., p 0,19, polovice +0,31 / −0,16, nakon 2012. −0,22 %; F3: +0,07, p 0,21, nakon 2012. −0,31;
F12: +0,05, p 0,29, nakon 2012. −0,11. Momentum valuta radio je 1970-ih–90-ih, a od 2000-ih je negativan (pad do −66 %).

## Krug 203 — neisprobano iz RitOnchain/awesome-claude-trading: valutna vrijednost (PPP), vrijednost + momentum, 52-tjedni vrh (predregistracija, 2026-12-11, prije izračuna)
Repo je tečaj s 44 strategije iz literature; kod repoa se **ne pokreće**, pravila su ručno prepisana. Već testirano u
ranijim krugovima (ne ponavlja se): TS momentum i carry (48, 73), prijelaz mjeseca (u 47), Halloween (109), Faber 10-mj.
SMA (110), ciljanje volatilnosti (122), dual momentum (125), pairs valuta (133), tjedni preokret, overnight drift (u 47),
presječni FX momentum (202). Neisprobano za forex/indekse, 4 testa → **K = 4**:
- **V valutna vrijednost** (Asness, Moskowitz, Pedersen JF 2013; Menkhoff i sur. 2017): realni tečaj
  q = ln(USD po valuti) + ln CPI_strani − ln CPI_US; signal = −(q_t − q_{t−60 mj.}). CPI s kašnjenjem 3 mj. (AU/NZ
  tromjesečni, 6 mj.); kad serija završi (OECD MEI na FRED-u: JP 2021-06, ostale 2025), CPI se produžuje zadnjom
  12-mj. stopom inflacije (samo prošli podaci). Long 3 najjeftinije, short 3 najskuplje od 9 G10 prema USD, mjesečno.
- **VM vrijednost + momentum 50/50** (AMP 2013): prosjek rangova V i momentuma 12−1 mj.; long 3 / short 3.
- **HF 52-tjedni vrh, FX** (George i Hwang JF 2004): omjer = cijena / najviša dnevna cijena 252 dana; long 3 najbliže
  vrhu, short 3 najdalje.
- **HI 52-tjedni vrh, indeksi**: isto na 10 indeksa (NDX, NIKKEI, AU, CA, CH, DE, FR, GB, HK, KR, lokalna valuta), long 3
  / short 3.
Trošak: FX 0,02 %, indeksi 0,05 % po promijenjenoj poziciji (promet). Spot, bez kamata. Podaci FRED do 2026-11.
Prolaz: Ø mjesečni neto > 0, p < 0,05/4, obje polovice > 0 i nakon objave > 0 (V i VM od 2013-07, HF i HI od 2004-10).
Informativno: god. %, Sharpe, najveći pad bez poluge. Zlato nema presjek pa ovdje nije uključeno.

### Krug 203 — ishod: **0 / 4**
- V (PPP vrijednost): 609 mj. od 1976., +0,19 %/mj., p 0,0135 (prag 0,0125), polovice +0,19 / +0,19, ali **nakon objave
  2013. samo +0,01 %/mj.**; ~2 %/god. bez poluge, Sharpe 0,31, pad −37 %. Najbliže prolazu, ali efekt je nakon objave nestao.
- VM (vrijednost + momentum): +0,15 %/mj., p 0,024, nakon 2013. +0,09 %; 1,6 %/god., pad −24 %. Ne prolazi.
- HF (52-tj. vrh, FX): +0,09 %/mj., p 0,16, druga polovica i nakon 2004. negativno. Ne prolazi.
- HI (52-tj. vrh, indeksi): −0,24 %/mj., pad −73 %. Ne prolazi.
Zaključak: iz repoa awesome-claude-trading nijedna neisprobana strategija za forex/indekse ne prolazi; ostale su već
ranije pale (popis u predregistraciji). Repo sam priznaje da su to akademski premiji s malim prinosom (Sharpe 0,2–0,5).

## Krug 204 — neovisna provjera 4 zlatna H4 prolaza na OANDA XAUUSD 2007–2020 (predregistracija, 2026-12-11, prije izračuna)
Pravila **bez promjene**: 140-186 (EMA10 > EMA95 long), 140-993 (proboj 22 svijeće, oba smjera), 150-801 (SMA107 + RSI11
long), 175-1963 (SMA135 + RSI3 > 80 long). Nađena su na PAXG 2020-09 → 2026-11. Novi podaci: OANDA XAUUSD H1 s
HuggingFacea (bunqi/OANDA_XAUUSD_Gold, licenca nenavedena → samo istraživanje, podaci se ne commitaju), H4 kao u krugu 140
(UTC 4 h, radni dani). Razdoblje **2007-01 → 2020-08** (prije PAXG-a, nikad viđeno; 2006 izostavljen zbog rijetkih
svijeća). Isti motor (`hunt139.signals`, `hunt138.trade_list`), troškovi klase zlato (0,025 % + swap 0,02 %/noć).
Prolaz po pravilu (K = 4): n ≥ 100, Ø neto R > 0, p (jednostrani, po tradeu) < 0,0125, obje polovice (2007–2013,
2014–2020) > 0 **i** Ø iznad p95 nasumičnih ulaza istog smjera (isti izlazi, isti broj, 1000 ×; kontrola za bikovsko
tržište zlata). Informativno: OANDA 2020-09 → 2026-11 naspram PAXG (isti period, provjera podataka).

### Krug 204 — ishod: **0 / 4 — zlatni H4 prolazi se ne potvrđuju na 2007–2020**
| Pravilo | n | Ø R | p | PF | 2007–13 / 2014–20 | nasumično p95 | OANDA / PAXG 2020–26 |
|---|---|---|---|---|---|---|---|
| 140-186 EMA trend | 1425 | +0,006 | 0,35 | 1,03 | +0,005 / +0,006 | +0,008 | +0,021 / +0,046 |
| 140-993 proboj 22 | 993 | +0,008 | 0,32 | 1,04 | +0,013 / +0,002 | 0,000 | +0,028 / +0,083 |
| 150-801 SMA107+RSI11 | 1059 | +0,018 | 0,23 | 1,06 | +0,032 / +0,003 | +0,016 | +0,067 / +0,099 |
| 175-1963 SMA135+RSI3 | 1079 | +0,020 | 0,040 | 1,16 | +0,015 / +0,026 | +0,009 | +0,044 / +0,055 |
Na 14 godina neviđenih podataka rub je 4–10 × manji nego u testu 2025–26 i nije značajan. 175-1963 je najbliže
(obje polovice > 0, iznad nasumičnih ulaza), ali p 0,04 > 0,0125. Zaključak: 4 zlatna pravila bila su većinom posljedica
snažnog rasta zlata 2025–26; ostaju samo papirnato, **NEPOTVRĐENO**, i ne smiju se prikazivati kao dokazana. Na istom
razdoblju 2020–26 OANDA daje manji rub od PAXG-a (razlika podataka/spreada), smjer isti.

## Krug 205 — veliki H4 lov na 20 godina OANDA podataka, test na NAJSTARIJEM neviđenom razdoblju (predregistracija, 2026-12-11, prije izračuna)
Krug 204 je pokazao da prolazi nađeni samo na 2020–26 mogu biti posljedica jednog režima. Zato: OANDA H1 → H4 (UTC 4 h,
radni dani) s HuggingFacea (bunqi, licenca nenavedena, samo istraživanje, podaci se ne commitaju). Klase:
- **zlato**: XAUUSD; **forex**: EURUSD, GBPUSD, USDJPY, AUDUSD, USDCAD, USDCHF, NZDUSD;
- **indeksi**: SPX500, NAS100, US30, DE30, UK100, JP225.
Podjela (obrnuta, jer je 2020–26 već iscrpljen ranijim lovovima): **trening 2014-01 → 2019-12, validacija 2020-01 →
2026-11, test 2005-01 → 2013-12** (H4 tog razdoblja nikad nije gledan ni za jednu klasu). Gramatika 139 (H4), 3 000
nasumičnih pravila po klasi, sjeme „205-{klasa}“. Isto sito kao 140 (trening n ≥ 100 i Ø > 0; validacija n ≥ 50 i Ø > 0;
stabilnost ≥ 2/3 susjeda; sreća p < 0,05 na validaciji). Troškovi: zlato 0,025 % + 0,02 %/noć, forex 0,016 % + 0,01 %/noć,
indeksi 0,03 % + 0,02 %/noć. **Prolaz:** BH-FDR q = 0,05 na test p (bazen samo ovog kruga, po klasi), test n ≥ 50,
Ø > 0, PF ≤ 2 i win ≤ 70 % (inače ručna provjera). **Nova strategija** = prolaz + ručna provjera kao `check_rule`
(pomaci H4 +1/+2/+3 h svi > 0 na testu, ≥ 2/3 susjeda > 0 na testu, Ø iznad p95 nasumičnih ulaza istog smjera na testu).
Cilj korisnika: 5 novih, pokriveni forex, zlato i indeksi. Ishod se objavljuje kakav god bude.

## Krug 206 — Bookmap i DeepChart signali iz stvarnih trgovina (predregistracija, 2026-12-11, prije izračuna)
Korisnik traži backtest Bookmapa i DeepCharta. Njihova srž je **heatmapa order booka (L2), icebergi i stop-ovi** — za to
povijesni podaci dubine za forex/zlato/indekse nisu besplatno dostupni, pa se **ne mogu testirati** (nema podataka).
Dio koji se može izvesti iz trgovina: Bookmap „volume dots“ (velike agresivne trgovine), DeepChart „big trades“ i
„absorption“. Delta/CVD/footprint/sweep već su pali u krugu 193 (0/14) i ne ponavljaju se. **Novo:** broj trgovina po
minuti (Binance `count`) → prosječna veličina trgovine = volumen / broj; to je proxy za velike igrače.
Podaci: Binance PAXGUSDT (zlato), EURUSDT (EUR/USD), 1 min, 2020-09 → 2026-11 (`lab/of206_fetch.py`).
**Velika minuta:** prosječna veličina trgovine ≥ 99,5. percentil prethodnih 30 dana **i** volumen ≥ 95. percentil
prethodnih 30 dana; smjer d = predznak delte (2·taker_buy − volumen). Ulaz na otvaranju sljedeće minute, SL 1 × ATR14
(M15), TP 2 R, najviše 4 h, SL prvi unutar minute, jedan trejd u isto vrijeme po instrumentu. Troškovi kao 193.
**Modeli (K = 3, zlato + EUR zajedno):**
- **BM1 volume dots nastavak:** velika minuta, |delta|/volumen ≥ 0,3, zatvaranje minute pomaknuto u smjeru d → trejd d.
- **BM2 apsorpcija / iceberg proxy:** velika minuta, |delta|/volumen ≥ 0,5, a cijena se u smjeru d pomakla ≤ 0,1 ATR ili
  suprotno → trejd −d (pasivna strana je upila agresivnu).
- **BM3 velike trgovine na ekstremu:** velika minuta s high-om iznad najvišeg high-a zadnja 4 h (kupnja) ili low-om ispod
  najnižeg low-a (prodaja), a zatvaranje natrag unutar raspona → trejd suprotno.
Trening 2020-09 → 2023-12 (ništa se ne bira), test 2024-01 → 2026-11. **Prolaz:** trening Ø > 0, test n ≥ 50, Ø > 0,
p < 0,05/3, obje polovice testa > 0, Ø iznad p95 kontrole (isti ulazi, nasumičan smjer, 500 ×). PF > 2 ili win > 70 % →
ručna provjera.

### Krug 206 — ishod: **0/3, Bookmap/DeepChart proxy signali ne prolaze**
Binance 1 min 2020-09 → 2026-11, PAXG + EUR, neto R (`lab/output/bm206.json`; velikih minuta: PAXG 6588, EUR 9903):
| | trening n / Ø R | test n / Ø R | p | win | polovice testa | kontrola p95 |
|---|---|---|---|---|---|---|
| BM1 volume dots nastavak | 2935 / −0,25 | 2950 / −0,24 | 1,0 | 35 % | −0,20 / −0,27 | −0,20 |
| BM2 apsorpcija | 2675 / −0,20 | 2360 / −0,29 | 1,0 | 35 % | −0,33 / −0,25 | −0,24 |
| BM3 velike trgovine na ekstremu | 167 / +0,00 | 101 / −0,15 | 0,85 | 37 % | +0,26 / −0,39 | +0,01 |
Ni jedan model nije bolji od nasumičnog smjera na istim ulazima (BM1 i BM2 su čak ispod kontrole): velike agresivne
trgovine ne nose smjer, a uz SL 1 ATR M15 troškovi pojedu ≈ 0,2 R po trejdu. Heatmapa/icebergi (L2) i dalje „nema
podataka“. Zaključak: Bookmap/DeepChart signali iz trgovina **ne rade** — negativan rezultat, objavljeno.

## Krug 207 — Donchian A-H4 i A-D1 (krug 35, najbliži promašaj) na neviđenim OANDA podacima 2005–2021 (predregistracija, 2026-12-11, prije izračuna)
A-H4 je u krugu 35 (HistData 2022–2025) bio pozitivan na svih 7 tržišta, ali p 0,0097 > 0,0083. Sada se **isti kod bez
promjene** (`lab/spec5/donchian.py`, `config.toml` [donchian]/[common]: Donchian 20, EMA 50/200, ATR14, 2 × ATR početni
i trailing stop, bez TP-a; `common.run_engine`, troškovi `engine.costs` u cijeni — za 2005–2012 konzervativno jer je
cijena bila niža) pokreće na OANDA H1 → H4 i D (`engine.data.resample`, NY rollover) za **iste instrumente**: EURUSD,
GBPUSD, XAUUSD, US500 (= SPX500), US100 (= NAS100). Razdoblje signala **2005-01 → 2021-12** (prije HistData 2022–2025,
nikad viđeno za ovo pravilo). **Primarni test (K = 2: A-H4, A-D1, svih 5 spojeno):** n ≥ 30, Ø neto R > 0, p < 0,025,
Ø s udvostručenim troškovima > 0, obje polovice (2005–2012, 2013–2021) > 0. **Po klasi** (forex = EUR+GBP, zlato,
indeksi = US500+US100; K = 6): isti uvjeti s p < 0,0083 → „potvrđeno za klasu“. PF > 2 / win > 70 % → ručna provjera.
Prolaz → strategija ostaje papirnato, NEPOTVRĐENO do forward testa.

### Krug 207 — ishod: **zlato A-H4 PROLAZI (potvrđeno za klasu); spojeno, forex i indeksi ne prolaze**
OANDA 2005–2021, neto R (`lab/output/donch207.json`):
| | n | Ø R | p | PF | 2005–12 / 2013–21 | troškovi × 2 |
|---|---|---|---|---|---|---|
| A-H4 svih 5 | 3339 | −0,019 | 0,86 | 0,95 | −0,04 / +0,00 | −0,07 |
| **A-H4 zlato** | **588** | **+0,121** | **0,0066** | 1,35 | **+0,110 / +0,132** | **+0,077** |
| A-H4 forex | 1339 | +0,035 | 0,11 | 1,10 | +0,05 / +0,02 | +0,01 |
| A-H4 indeksi | 1412 | −0,128 | 1,00 | 0,69 | −0,21 / −0,06 | −0,21 |
| A-D1 svih 5 | 648 | +0,038 | 0,16 | 1,11 | +0,03 / +0,04 | +0,02 |
| A-D1 zlato / forex / indeksi | 118 / 274 / 256 | +0,133 / −0,025 / +0,060 | 0,08 / 0,67 / 0,15 | | | |
**Zlato A-H4** (Donchian 20, EMA 50/200, 2 × ATR početni i trailing stop, bez TP-a) ispunjava sve predregistrirane
uvjete za klasu: n ≥ 30, Ø > 0, p 0,0066 < 0,0083, × 2 troškovi > 0, obje polovice > 0; PF 1,35, win 41 % (normalno).
Ovo je **neovisna potvrda**: pravilo je zadano prije podataka (krug 35), bilo pozitivno na HistData 2022–2025, a sada i
na 17 godina neviđenih OANDA podataka. Informativno, OANDA po razdobljima: 2006–12 +0,110 R (40 trejdova/god.),
2013–21 +0,132 R, 2022–26 +0,164 R. Uz 1 % rizika to je ≈ 4–6 R ≈ **4–6 % godišnje** — stvaran, ali malen rub,
daleko od 40 %. Indeksi na H4 su jasno negativni (trend se na indeksima na H4 ne isplati), forex ≈ 0.
Status: zlato A-H4 → papirnato praćenje (krug 36 već prati A-H4), **NEPOTVRĐENO uživo** dok forward ne prođe.

## Krug 208 — IBS i Connors „Double 7s“ na dnevnim OHLC indeksima (OANDA 2005–2026) (predregistracija, 2026-12-11, prije izračuna)
Dosad su indeksi imali samo dnevna zatvaranja (FRED), pa pravila koja trebaju high/low nisu bila moguća. OANDA H1 →
D (NY rollover 17:00, `engine.data.resample`) za SPX500, NAS100, US30, DE30, UK100, JP225, **2005-01 → 2026-11**.
Ulaz i izlaz na zatvaranju dnevne svijeće (CFD se trguje oko ponoći NY, pa je MOC izvediv). Samo LONG.
- **IBS** (Pagonidis 2014, „The IBS effect“): IBS = (C − L)/(H − L) < 0,2 → long, izlaz na sljedećem zatvaranju.
- **D7 Double 7s** (Connors i Alvarez 2009): C > SMA200 i C = najniže zatvaranje zadnjih 7 → long; izlaz kad je C =
  najviše zatvaranje zadnjih 7 (ili najviše 20 dana).
Trošak 0,03 % po krugu + 0,02 % po noći. **K = 2** (6 indeksa spojeno po trejdu). Prolaz: n ≥ 100, Ø neto % > 0,
p < 0,025, obje polovice (2005–2015, 2016–2026) > 0, ≥ 4/6 indeksa > 0, i Ø iznad p95 nasumičnih long ulaza
(isti broj, isto držanje, 1000 ×; kontrola za rast indeksa). Informativno: isto na forexu (7 parova) i zlatu, god. %
uz 1 × izloženost, preklapanje s RSI(2) (krug 81).

### Krug 208 — ishod: **IBS na indeksima PROLAZI; Double 7s ne prolazi**
| | n | Ø neto % | p | win | 2005–15 / 2016–26 | indeksa > 0 | nasumično p95 |
|---|---|---|---|---|---|---|---|
| **IBS < 0,2, indeksi** | **5114** | **+0,117** | **< 10⁻⁶** | 55 % | **+0,142 / +0,092** | **6/6** | +0,011 |
| D7, indeksi | 1331 | +0,091 | 0,15 | 69 % | +0,19 / −0,01 | 4/6 | +0,189 |
| IBS forex (info) | 7110 | −0,054 | 1,00 | 45 % | | 0/7 | |
| IBS zlato (info) | 794 | −0,027 | 0,74 | 52 % | | | |
IBS po indeksu: SPX +0,144 %, NAS +0,195 %, US30 +0,124 %, DAX +0,064 %, FTSE +0,078 %, Nikkei +0,096 % po trejdu.
≈ 4,6 % godišnje po indeksu uz 1 × izloženost (bez poluge), u tržištu ~24 % dana.
**Ručne provjere:** (1) bez gledanja unaprijed — ulaz na *otvaranju sljedećeg dana* (ne na zatvaranju iz kojeg se
računa IBS), izlaz na zatvaranju tog dana: n 5995, **+0,132 %**, p < 10⁻⁶, svih 6 > 0; (2) preklapanje s RSI(2) < 10
(krug 81): 29 % IBS signala → većinom **novi** signali. Efekt je slabiji u drugoj polovici (+0,09 % naspram +0,14 %), ali
i dalje jasno pozitivan. Na forexu i zlatu IBS ne radi (povratak prema prosjeku je obilježje dioničkih indeksa).
Status: IBS indeksi → nova strategija, papirnato, **NEPOTVRĐENO uživo**.

### Krug 205 — djelomični ishod: zlato **0 / 3000**, indeksi **0 / 3000**
Zlato: 67 do testa (2006–2013), najbolji p 0,013 (BH ne prolazi). Indeksi: 15 do testa, 0 prolaza. Nasumično generirana
H4 pravila ni na 20 godina ne nalaze ništa; jednostavna pravila zadana unaprijed (krugovi 207, 208) prolaze. Forex se vrti.

## Krug 209 — FX unutardnevna sezonalnost „valuta slabi u svojim radnim satima“ (Breedon i Ranaldo, JMCB 2013) (predregistracija, 2026-12-11, prije izračuna)
OANDA H1 2005-01 → 2026-11 (UTC). Prozori bez preklapanja: Europa 07:00–12:00, SAD 16:00–21:00, Azija 23:00–06:00 UTC.
- EUR/USD, GBP/USD, USD/CHF (europske valute): **short strane valute 07–12**, **long strane valute 16–21**.
- USD/JPY, AUD/USD, NZD/USD (azijsko-pacifičke): **short strane valute 23–06**, **long strane valute 16–21**.
(USD/CAD isključen: iste radne sate kao USD. Za USD/xxx parove smjer se okreće.) Ulaz na otvaranju prve H1 svijeće
prozora, izlaz na zatvaranju zadnje. Trošak 0,016 % po trejdu (+ 0,01 % ako prozor prelazi ponoć UTC).
**K = 1** (6 parova, svi prozori spojeno). Prolaz: n ≥ 1000, Ø neto > 0, p < 0,05, obje polovice (2005–15, 2016–26) > 0,
nakon objave (2013-07 →) > 0, ≥ 5/6 parova > 0. Informativno: bruto, po prozoru, god. % uz 1 × izloženost.

### Krug 209 — ishod: **ne prolazi**
64 725 prozora, bruto +0,0056 % po prozoru (Europa +0,013 %, SAD +0,008 %, Azija −0,009 %), neto **−0,013 %**, p 1,0;
obje polovice i nakon objave negativno; 1/6 parova > 0 (EUR ≈ 0). Obrazac postoji u europskim satima, ali je manji od
spreada (≈ 0,016 %). Ne prolazi.

## Krug 210 — Donchian A-H4 / A-D1 na 5 drugih FX parova (nikad testirano tim pravilom) (predregistracija, 2026-12-11, prije izračuna)
Isti kod kao krug 207 (bez promjene pravila) na USDJPY, AUDUSD, USDCAD, USDCHF, NZDUSD, OANDA **2005-01 → 2026-11**
(za ove parove A pravilo nikad nije pokrenuto). Troškovi: USDJPY iz `engine.costs`; za ostale (nema ih u
`engine.costs`) konzervativno spread + 2 × slippage = AUDUSD 2,2 pipsa, USDCAD 2,6, USDCHF 2,6, NZDUSD 2,6.
**K = 2.** Prolaz: n ≥ 30, Ø neto R > 0, p < 0,025, × 2 troškovi > 0, obje polovice (2005–15, 2016–26) > 0,
≥ 3/5 parova > 0. Prolaz → forex strategija papirnato, NEPOTVRĐENO.

### Krug 210 — ishod: **ne prolazi**
A-H4: n 4354, −0,046 R (bruto −0,004), 0/5 parova > 0. A-D1: n 828, −0,040 R; 2005–15 +0,04, 2016–26 −0,15.
Trend na H4/D na FX parovima nema bruto ruba; potvrda iz kruga 207 vrijedi samo za zlato.

## Krug 211 — USD/JPY „gotobi“ i tokijski fix u 9:55 (predregistracija, 2026-12-11, prije izračuna)
Literatura (Ito i Yamada 2017, „Puzzles in the Tokyo fixing“; Bessho i sur.): japanski uvoznici kupuju USD prije fixa
u 9:55 JST, posebno na „gotobi“ dane (5., 10., 15., 20., 25., 30. u mjesecu i zadnji radni dan; ako pada na vikend →
prethodni petak) → USD/JPY raste prije fixa i djelomično se vraća poslije. OANDA M5 USD/JPY, **2005-01 → 2026-11**
(JST = UTC + 9, bez DST-a). Radni dani pon–pet.
- **G1:** na gotobi dane **long** USD/JPY od otvaranja M5 svijeće 08:00 JST do zatvaranja svijeće 09:50 JST (= 09:55).
- **G2:** na gotobi dane **short** od 09:55 JST do 11:00 JST (povratak nakon fixa).
Trošak: `engine.costs` USDJPY (1,4 + 2 × 0,3 pipsa = 2,0 pipsa po krugu). **K = 2.** Prolaz: n ≥ 500, Ø neto > 0,
p < 0,025, obje polovice (2005–15, 2016–26) > 0, nakon objave (2017-07 →) > 0, i gotobi Ø > Ø istog prozora na
ne-gotobi dane (kontrola). Informativno: ne-gotobi dani, bruto u pipsima, god. % uz 1 × izloženost.

### Krug 211 — ishod: **G2 (povratak nakon tokijskog fixa na gotobi dane) PROLAZI; G1 ne prolazi**
| | n | Ø neto pips | p | 2005–15 / 2016–26 | nakon 2017-07 | ne-gotobi (kontrola) | bruto |
|---|---|---|---|---|---|---|---|
| G1 long 08:00→09:55 | 1673 | +0,02 | 0,48 | +0,10 / −0,06 | −0,11 | −1,77 | 2,0 pipsa |
| **G2 short 09:55→11:00** | **1673** | **+0,96** | **0,0079** | **+0,35 / +1,59** | **+1,50** | −0,91 | **2,96 pipsa (0,026 %)** |
G2 ispunjava sve predregistrirane uvjete; efekt je jači u novijem razdoblju. Rast prije fixa (G1) je bruto samo 2 pipsa
i nakon troška nestaje. **Upozorenje:** rub je malen u odnosu na trošak (bruto ≈ 3 pipsa, trošak 2 pipsa) — ovisi o
izvršenju u točno 9:55 JST i spreadu ≤ 2 pipsa. ≈ 80 trejdova godišnje; uz stop 15 pipsa ≈ +0,06 R po trejdu ≈ 5 R/god.
Status: forex G2 → papirnato, **NEPOTVRĐENO uživo**.

### Krug 205 — ishod forex: **0 / 3000** (3 do testa). Ukupno krug 205: 0 / 9000.

## Krug 212 — prijelaz mjeseca i „noćni“ drift na 6 indeksa, OANDA 2005–2026 (predregistracija, 2026-12-11, prije izračuna)
Ranije (krug 47) samo US500 2022–25 (n 82, ne prolazi). Sada 6 indeksa × 22 godine, pravila iz literature bez izmjena:
- **TOM** (Lakonishok i Smidt 1988; McConnell i Xu 2008): long od zatvaranja predzadnjeg trgovinskog dana u mjesecu
  do zatvaranja 3. trgovinskog dana novog mjeseca (dnevne svijeće, NY rollover).
- **ON** (Kelly i Clark 2011; Lou, Polk, Skouras 2019) samo US indeksi (SPX500, NAS100, US30): long od 16:00 NY
  (H1 svijeća koja počinje u 16:00 → otvaranje) do 09:00 NY sljedećeg radnog dana (otvaranje H1 svijeće 09:00, jer H1
  nema 09:30); radni dani.
Trošak 0,03 % po krugu + 0,02 % po noći. **K = 2.** Prolaz: n ≥ 100 (TOM) / 1000 (ON), Ø neto > 0, p < 0,025,
obje polovice (2005–15, 2016–26) > 0, ≥ 2/3 instrumenata > 0, i Ø iznad p95 nasumičnih long razdoblja iste duljine
(1000 ×; kontrola za rast indeksa). Informativno: god. % uz 1 × izloženost, preklapanje s IBS.

### Krug 212 — ishod: **0 / 2**
TOM: n 1578, +0,018 % po trejdu, p 0,38, ispod nasumične kontrole (p95 +0,106 %); US30 i Nikkei negativni.
ON (noćni drift, US): n 16 300, −0,026 % neto (trošak + swap pojedu ~0,03 % bruto). Ne prolaze.

## Krug 213 — povratak nakon londonskog fixa u 16:00 (WMR) i zlatnog PM fixa (predregistracija, 2026-12-11, prije izračuna)
Literatura: Evans (2018, „Forex trading and the WMR fix“), Melvin i Prins (2015): cijena se pred fix pomiče zbog naloga
„po fixu“ (najjače na kraju mjeseca), a nakon fixa se djelomično vraća. Zlato: Caminschi i Heaney (2014) — pomaci oko
londonskog PM fixa (15:00). OANDA M5 2005-01 → 2026-11, vrijeme Europe/London (DST automatski), radni dani.
- **F1 (kraj mjeseca):** zadnji radni dan u mjesecu; pomak prije fixa = otvaranje 15:00 → zatvaranje 15:55 (= 16:00);
  u 16:00 ulaz **suprotno** predznaku tog pomaka, izlaz na zatvaranju 16:55. EURUSD, GBPUSD, AUDUSD, NZDUSD, USDCHF,
  USDCAD.
- **F2 (svaki dan):** isto pravilo svaki radni dan, istih 6 parova.
- **P (zlato):** svaki radni dan; pomak 14:00 → 15:00 (PM fix), ulaz suprotno u 15:00, izlaz 16:00.
Troškovi po krugu: EUR 1,8, GBP 2,4, AUD 2,2, NZD/CAD/CHF 2,6 pipsa (kao krugovi 207/210), zlato 0,55 USD.
**K = 3.** Prolaz: n ≥ 500 (F1) / 1000 (F2, P), Ø neto > 0, p < 0,0167, obje polovice (2005–15, 2016–26) > 0,
nakon 2018-01 > 0, ≥ 2/3 instrumenata > 0 (F1, F2). Informativno: bruto, po godinama, god. % uz 1 × izloženost.

## Krug 214 — dnevni ciklus zlata: azijski sati long, američki sati short (predregistracija, 2026-12-11, prije izračuna)
Hipoteza iz literature i prakse o zlatu (povrat nastaje dok rade azijska tržišta, a pritisak prodaje dolazi u
londonsko-njujorškim satima). OANDA H1 XAUUSD, **2007-01 → 2026-11**, UTC, radni dani (pon–pet).
- **N1:** long od otvaranja H1 svijeće 23:00 UTC do zatvaranja svijeće 06:00 UTC (= 07:00), svaki radni dan (bez
  prelaska rollovera → bez swapa).
- **N2:** short od otvaranja 13:00 UTC do zatvaranja svijeće 19:00 UTC (= 20:00).
Trošak 0,55 USD po krugu (`engine.costs` XAUUSD). **K = 2.** Prolaz: n ≥ 1000, Ø neto > 0, p < 0,025, obje
polovice (2007–16, 2017–26) > 0, ≥ 15/20 godina bruto > 0 i Ø iznad p95 nasumičnog smjera (isti prozori, 1000 ×).
Informativno: god. % uz 1 × izloženost.

### Krug 214 — ishod: **0 / 2**
N1 (zlato long 23–07 UTC): n 4111, **bruto +0,034 % po noći, pozitivno 18/20 godina** — efekt postoji i stabilan je,
ali trošak 0,55 USD (≈ 0,039 %) ga pojede: neto −0,006 %, p 0,78. Ne prolazi (kriterij se ne mijenja). Informativno:
prolaz bi tražio trošak po krugu < ~0,03 % (≈ 0,45 USD pri cijeni 1500) — to je pitanje brokera, ne pravila.
N2 (short 13–20 UTC): bruto +0,003 %, 9/20 godina → nema efekta.

## Krug 215 — „Turnaround Tuesday“ na 6 indeksa (predregistracija, 2026-12-11, prije izračuna)
Pravilo (Connors i Raschke / Connors i Alvarez, opisano kao „Turnaround Tuesday“): ako je ponedjeljak zatvorio niže od
petka (dnevne svijeće OANDA, NY rollover), long na zatvaranju ponedjeljka, izlaz na zatvaranju utorka. SPX500, NAS100,
US30, DE30, UK100, JP225, **2005-01 → 2026-11**. Trošak 0,03 % + 0,02 %/noć. **K = 1.** Prolaz: n ≥ 300, Ø neto > 0,
p < 0,05, obje polovice (2005–15, 2016–26) > 0, ≥ 4/6 indeksa > 0, Ø iznad p95 nasumičnih jednodnevnih long trejdova
(isti broj, 1000 ×). Informativno: preklapanje s IBS (krug 208) — ako je > 70 %, to nije nova strategija nego IBS.

### Krug 215 — ishod: **Turnaround Tuesday PROLAZI**
n 2892, **+0,108 % po trejdu**, p 5 × 10⁻⁵, win 52 %; 2005–15 +0,150 %, 2016–26 +0,061 %; **6/6 indeksa > 0** (DAX +0,110,
Nikkei +0,126, NAS +0,120, SPX +0,110, FTSE +0,156, US30 +0,029 %); nasumični p95 +0,019 %. Preklapanje s IBS 33 % →
većinom drugi trejdovi, nova strategija. ≈ 2,4 % godišnje po indeksu uz 1 × izloženost (≈ 22 trejda godišnje po indeksu).
**Ručna provjera bez gledanja unaprijed:** ulaz na otvaranju utorka (ne na zatvaranju ponedjeljka): +0,100 %, p 5 × 10⁻⁵,
6/6 > 0. Efekt je u drugoj polovici upola manji — oprez. Status: papirnato, **NEPOTVRĐENO uživo**.

### Krug 213 — ishod: **0 / 3**
F1 (kraj mjeseca, povratak nakon fixa u 16:00): n 1570, bruto +0,023 %, neto −0,001 %, p 0,61; nakon 2018. negativno.
F2 (svaki dan): n 33 825, bruto +0,004 %, neto −0,021 %. P (zlato, PM fix): bruto −0,004 %, neto −0,045 %.
Povratak nakon fixa na kraju mjeseca postoji bruto (≈ 2 pipsa), ali je manji od spreada. Ne prolaze.

## Krug 216 — zatvaranje vikend gapa (NWOG) na otvaranju tjedna, OANDA H1 2005–2026 (predregistracija, 2026-12-11, prije izračuna)
Krug 65D: CE vikend gapa (NWOG) se statistički češće dodiruje od zrcalne razine (2022–25), ali nije unovčeno. Sada
jednostavno pravilo na 22 godine: gap = prvo otvaranje tjedna − zadnje zatvaranje petka (H1, razmak ≥ 40 h). Ako je
|gap| ≥ 0,25 × ATR14 (dnevni, do petka), ulaz na otvaranju prve svijeće tjedna **prema zatvaranju petka**; cilj =
zatvaranje petka (puno zatvaranje), stop = ista udaljenost na drugu stranu (1 : 1, R = |gap|); izlaz najkasnije na
zatvaranju 24. H1 svijeće. SL prvi unutar svijeće. Troškovi **× 2** (široki spreadovi na otvaranju tjedna): forex
2 × 0,016 %, zlato 2 × 0,025 %, indeksi 2 × 0,03 % cijene.
Klase (zasebni testovi, **K = 3**): forex (7 parova), zlato (XAUUSD), indeksi (6). Prolaz po klasi: n ≥ 100, Ø neto R > 0,
p < 0,0167, obje polovice (2005–15, 2016–26) > 0, ≥ 2/3 instrumenata > 0 (forex, indeksi), win ≤ 70 % i PF ≤ 2 (inače
ručna provjera). Kontrola: isti ulazi i udaljenosti, nasumičan smjer (1000 ×), Ø mora biti iznad p95.

### Krug 216 — ishod: **forex PROLAZI formalno (uz veliko upozorenje); zlato i indeksi ne prolaze**
| klasa | n | Ø neto R | p | win | PF | 2005–15 / 2016–26 | instrumenata > 0 | nasumično p95 |
|---|---|---|---|---|---|---|---|---|
| **forex** | **661** | **+0,189** | **< 10⁻⁶** | 65,5 % | 1,55 | **+0,29 / +0,15** | **7/7** | −0,055 |
| zlato | 74 | −0,133 | 0,90 | 47 % | 0,73 | | | |
| indeksi | 1381 | −0,096 | 1,00 | 51 % | 0,81 | | 0/6 | |
**Ručna provjera izvršivosti (forex):** troškovi × 4 (umjesto × 2): +0,077 R, p 0,013; **ulaz 1 h kasnije: −0,003 R**,
2 h kasnije −0,13 R (× 4); troškovi × 8: −0,15 R. Dakle rub postoji **samo u prvim trenucima otvaranja tjedna**, kada
su spreadovi najširi i kotacije nepouzdane (OANDA svijeće su indikativne; stvarno punjenje u nedjelju 22:00 može biti
lošije). Predregistrirani kriterij je ispunjen, ali strategija je **najkrhkija od svih** i vrijedi samo ako broker
nudi spread na otvaranju ≤ ~2 × normalnog. Status: papirnato **uz bilježenje stvarnog spreada na otvaranju**,
NEPOTVRĐENO.

## Pregled (2026-12-11): 5 novih strategija koje prolaze predregistrirane kriterije na neviđenim podacima
Sve NEPOTVRĐENO uživo; samo signali/papirnato. Informativno, nije financijski savjet.
| # | Klasa | Strategija (točno pravilo) | Dokaz | Robusnost |
|---|---|---|---|---|
| 1 | Zlato | **Donchian A-H4**: EMA50 > EMA200, zatvaranje > EMA50 i > najviši high zadnjih 20 H4 svijeća → long (zrcalno short); stop 2 × ATR14, trailing 2 × ATR, bez TP-a (krug 35/207) | OANDA 2005–21: n 588, +0,121 R, p 0,0066; 2022–26 +0,16 R | dobra (× 2 troškovi +0,08 R) |
| 2 | Indeksi | **IBS**: (C − L)/(H − L) < 0,2 na dnevnoj svijeći → long, izlaz sljedeće zatvaranje (krug 208) | 6 indeksa 2005–26: n 5114, +0,117 %, 6/6 | dobra (ulaz na sljedećem otvaranju +0,13 %) |
| 3 | Indeksi | **Turnaround Tuesday**: ponedjeljak zatvori niže od petka → long na zatvaranju ponedjeljka, izlaz zatvaranje utorka (krug 215) | n 2892, +0,108 %, p 5e-5, 6/6 | dobra (ulaz na otvaranju utorka +0,10 %); 2016–26 upola slabije |
| 4 | Forex | **USD/JPY gotobi poslije fixa**: na gotobi dane short USD/JPY 09:55 → 11:00 JST (krug 211) | 2005–26: n 1673, +0,96 pipsa neto, p 0,008 | srednja (bruto 3 pipsa, ovisi o spreadu ≤ 2 pipsa) |
| 5 | Forex | **Vikend gap**: gap otvaranja tjedna ≥ 0,25 ATR → prema zatvaranju petka, TP zatvaranje petka, SL 1 : 1, max 24 h (krug 216) | 7 parova 2005–26: n 661, +0,19 R, 7/7 | **slaba** (s ulazom 1 h kasnije rub nestaje) |
Okvirno uz 1 % rizika ili 1 × izloženost: #1 ≈ 4–6 %/god., #2 ≈ 4,6 %/god. po indeksu, #3 ≈ 2,4 %/god. po indeksu,
#4 ≈ 5 R/god., #5 ≈ 4 R/god. (prije realnih spreadova na otvaranju). **Ni jedna ne daje 40 % godišnje.**

### Informativno (2026-12-11): portfelj strategija 1 + 2 + 3 + 5 zajedno, mjesečno, 2007-01 → 2026-11
Pojedinačno (god. % / najveći pad): zlato Donchian 4,8 / −20,7; IBS 4,5 / −9,6; TT 2,7 / −11,9; vikend gap 6,1 / −10,6.
Korelacije mjesečnih povrata −0,07 … 0,34. **Zajedno: +19,0 %/god., najveći pad −18,0 %**; × 2 rizik: +38,8 % / −34,3 %;
× 3: +58,8 % / −48,8 %. Negativne godine: 2018 −0,8 %, 2022 −3,3 %, 2023 −9,7 %. Gotobi izostavljen (pad/povrat loš).
Nije predregistrirano kao portfelj — samo zbroj već potvrđenih strategija; NEPOTVRĐENO uživo.
Dopuna (`lab/pregled5.py`, `pregled5.json`): mjesečno 62 % pozitivnih mjeseci, Ø dobitni mjesec +3,8 %, Ø gubitni −2,2 %,
zbroj dobitnih / zbroj gubitnih mjeseci = 2,86, najgori mjesec −8,5 %, 16/20 pozitivnih godina (najgore 2023 −9,4 %).
Pola veličine: 9,4 %/god., pad −9,1 %, najgori mjesec −4,2 %. Mjesečni PF 2,86 > 2 provjeren ručno: na razini trejda PF
komponenti je 1,2–1,6 (normalno); viši mjesečni omjer dolazi od zbrajanja 4 nekorelirana izvora po mjesecu, nije bug.
Izbaci jednu (puna veličina, informativno, odabir nakon gledanja = rizik prenaučenosti):
| izbačeno | god. % | pad % | god./pad | mjesečni PF | + godina |
|---|---|---|---|---|---|
| ništa (sve 4) | 19,0 | −18,0 | 1,06 | 2,86 | 16/20 |
| zlato | 13,7 | −10,9 | 1,26 | 2,57 | 19/20 |
| IBS | 14,2 | −20,2 | 0,70 | 2,55 | 17/20 |
| TT | 16,1 | −16,0 | 1,01 | 2,90 | 17/20 |
| vikend gap | 12,1 | −23,2 | 0,52 | 2,28 | 14/20 |

## Krug 217 — papirni (forward) test portfelja bez zlata: IBS + Turnaround Tuesday + vikend gap (predregistracija, 2026-12-11, prije prvog signala)
Korisnik je odabrao portfelj bez zlata (vidi „izbaci jednu“ gore). Samo signali + push + papirnato, **nikad nalozi**;
live ostaje isključen. Zlato A-H4 i dalje se prati odvojeno (krug 36) kao usporedba. Kod: `app/services/paper217.py`.
**Podaci:** H1 svijeće iz konfiguriranog live izvora (OANDA, samo zatvorene svijeće, bid), dnevne svijeće = H1 → D s NY
rolloverom (`engine.data.resample`, isto kao backtest). DEMO podaci se nikad ne broje; bez izvora → „nema podataka“.
**Pravila (iz backtesta, bez promjene osim izvedivog ulaza):**
- **IBS** na US500, US100, US30, DE40, UK100, JP225: dan zatvori s (C − L)/(H − L) < 0,2 → long na **otvaranju
  sljedećeg dana** (provjereno u 208: +0,132 %), izlaz na zatvaranju tog dana; trošak 0,03 % + swap 0,02 %/noć.
  Jedan trejd odjednom po indeksu. Veličina: 1/6 računa po indeksu, bez poluge.
- **TT** na istih 6: ponedjeljak zatvori ispod petka → long na **otvaranju utorka** (provjereno u 215: +0,100 %), izlaz na
  zatvaranju utorka; isti troškovi i veličina.
- **Vikend gap** na EURUSD, GBPUSD, USDJPY, AUDUSD, USDCAD, USDCHF, NZDUSD: prva H1 svijeća tjedna otvori ≥ 0,25 × ATR14
  (dnevni) od petkovog zatvaranja → trejd prema zatvaranju gapa, ulaz na otvaranju, TP = petkovo zatvaranje, SL na istoj
  udaljenosti s druge strane, najviše 24 H1 svijeće; trošak 0,032 %. Rizik 1 % računa po trejdu. Push s razinama šalje
  se prije otvaranja (petak navečer / vikend), jer je ulaz 1 h kasnije u testu bio ≈ 0.
**Start:** signali od 2026-12-12. **Ocjena** (ne mijenja se): najranije nakon 6 mjeseci **i** ≥ 100 zatvorenih trejdova
IBS + TT zajedno; vikend gap se ocjenjuje zajedno s njima u portfelju.
**Prolaz:** zbroj portfelja (% računa) > 0 **i** najveći pad portfelja (po zatvorenim trejdovima) ne gori od −12 % **i**
svaka od 3 strategije Ø ≥ −0,05 % računa po trejdu (IBS/TT) odnosno Ø ≥ −0,05 R (gap). Inače **pad** → ne ide uživo.
Prolaz znači samo da se smije razgovarati o malom pravom računu; i dalje NEPOTVRĐENO dok se ne provjeri i taj korak.
Provjera koda (prije starta, OANDA 2005–2026, isti podaci kao backtest): `paper217` daje vikend gap n 661, +0,189 R,
win 65,5 % (isto kao 216); TT n 2892, +0,080 %; IBS n 5115, +0,122 % po trejdu (s ulazom na otvaranju i 1 noć swapa).

### Informativno (2026-12-11): portfelj krug 217 pod tipičnim prop pravilima (`lab/prop217.py`)
Dnevni P&L po zatvaranju (bez plutajućeg unutardnevnog pada), 2007–2026, start svaka 3 dana s trejdom. Najgori dan na 1×:
−7,4 % (2020-03-12), −6,4 % (2020-03-09). Izazov = +10 % prije −10 % ukupno / −5 % dnevno; funded = preživi 12 mj.
| veličina | izazov prođe | pad | medijan do +10 % | funded preživi 12 mj | najgori dan |
|---|---|---|---|---|---|
| 0,5× | 97 % | 0 % | 17,6 mj | 100 % | −3,7 % |
| 0,6× | 97 % | 0 % | 14,2 mj | 100 % | −4,4 % |
| 0,75× | 93 % | 5 % | 11,0 mj | 95 % | −5,5 % |
| 1× | 92 % | 6 % | 8,0 mj | 84 % | −7,4 % |
| 1,5× | 75 % | 23 % | 3,7 mj | 42 % | −11,1 % |
| 2× | 65 % | 33 % | 2,6 mj | 19 % | −14,8 % |
Nije predregistrirano; NEPOTVRĐENO. Pravila firmi se razlikuju (vikend gap / trgovanje na otvaranju može biti zabranjeno).

## Krug 218 — rotacija kapitala („capital rotation“): kripto BTC → ETH → altovi i risk-on/risk-off (predregistracija, 2026-12-13, prije izračuna)
Korisnik: „testiraj capital rotation i ako valja ubaci u aplikaciju“. Već testirani i pali srodni oblici: momentum
država (124 C2), dual momentum GEM (125), kripto presječni momentum (60). Ovdje dva oblika koja se najčešće opisuju
kao „rotacija kapitala“, **bez podešavanja** (jedan prozor, jedan prag):

- **R1 kripto faze (tjedno, nedjelja 00:00 UTC zatvaranje, drži 7 dana).** Svemir kruga 51 (top 50 po volumenu tog
  dana, s delistanima). 28-dnevni povrati: rB = BTC, rE = ETH/BTC omjer, rA = prosjek povrata svih prihvatljivih
  altova (bez BTC i ETH) − rB. Faza: rB ≤ 0 → **gotovina**; inače rA > 0 i rE > 0 → **altovi** (jednake težine
  svih prihvatljivih altova); inače rE > 0 → **ETH**; inače → **BTC**. Trošak 0,1 % po strani za BTC/ETH,
  0,2 % po strani za altove (na promet težina). Razdoblje 2019-01-06 → 2026-11-29.
  Usporedba: **(b) BTC s istim filtrom** (BTC kad rB > 0, inače gotovina) — mjeri dodaje li sama rotacija išta;
  i BTC kupi-i-drži. **Prolaz:** Ø tjedne razlike R1 − (b) > 0 uz jednostrani p < α; obje polovice > 0; ≥ 60 %
  godina > 0; Sharpe R1 > Sharpe BTC kupi-i-drži; Ø razlike iznad 95. percentila kontrole (1000 × nasumično
  dodijeljena faza BTC/ETH/altovi u risk-on tjednima, iste učestalosti); Ø razlike bez 5 najboljih tjedana > 0.
- **R2 risk-on / risk-off (mjesečno, FRED).** Na kraju mjeseca: AUD/JPY (DEXUSAL × DEXJPUS) 3-mjesečna promjena > 0
  → idući mjesec **NASDAQ100** (cjenovni povrat), inače **10-godišnja obveznica** (ukupni povrat konstantne
  ročnosti kao krug 106 = višak + T-bill). Trošak 0,05 % po zamjeni. Razdoblje 1987-01 → 2026-11.
  Usporedbe: NASDAQ100 kupi-i-drži i statični 60/40 (mjesečno rebalansiranje). **Prolaz:** Sharpe R2 > Sharpe obiju
  usporedbi; blok-bootstrap (12 mj., 2000×) p < α za razliku Sharpea prema boljoj usporedbi; razlika > 0 u obje
  polovice; najveći pad manji od NASDAQ100; Sharpe iznad 95. percentila kontrole (1000 × kružni pomak signala).
  Napomena: NASDAQ100 bez dividendi (≈ 1 %/god. na štetu dionica, tj. u korist R2 ako je R2 češće u obveznicama).

K = 2 → α = 0,025. PF > 2 ili win > 70 % → ručna provjera. Prolaz → u aplikaciju kao papirni signal
(NEPOTVRĐENO) dok forward test ne prođe; pad → objavljuje se negativni rezultat, ništa se ne dodaje.

**Ishod kruga 218 (2026-12-13): 0 od 2 prolazi — rotacija kapitala ne dodaje ništa; ništa se ne dodaje u aplikaciju.**
- **R1 kripto faze (412 tjedana 2019–2026):** gotovina 183, BTC 116, ETH 10, altovi 103 tjedna. Ø tjedne razlike
  prema „BTC s istim filtrom“ **+0,02 %**, p 0,46; polovice +0,51 % / **−0,47 %**; 5/8 godina > 0, ali 2023, 2024 i
  2026 jako < 0 (−26 %, −37 %, −36 % zbroj tjedana); bez 5 najboljih tjedana **−0,22 %**; ispod kontrole (p95
  +0,07 %). Sharpe: rotacija 1,11, sam BTC filtar **1,35**, BTC kupi-i-drži 0,88; najveći pad −56 % vs −44 % (filtar).
  Faza „altovi“ je zaradila samo u 2019–2021; od 2023. altovi zaostaju za BTC-om i rotacija u njih gubi. Ono što
  radi je samo BTC trend filtar (već poznato iz kruga 119), ne rotacija.
- **R2 risk-on/off AUD/JPY (479 mjeseci 1987–2026):** Sharpe 0,59 vs NASDAQ100 0,68 i 60/40 0,82; p 0,92; godišnje
  8,9 % vs 14,1 % / 11,2 %; razlika Sharpea u obje polovice < 0; ispod kontrole (p95 0,79). Dionice su u „risk-off“
  mjesecima prosječno rasle **više** (+1,6 %) nego u „risk-on“ (+1,1 %) — AUD/JPY ne predviđa idući mjesec dionica.
Kod: `backend/lab/rotation218.py`, rezultat `backend/lab/output/rotation218/result.json`.
