# PROVJERA redizajna (2026-12-02)

Što je napravljeno prema `PROMPT_REDIZAJN_ZA_CLAUDE_CODE.md` i dodatku „Vijesti desk“, kako je provjereno i što odstupa.
Screenshotovi su u `docs/design/provjera/`:
- `<ekran>_1440.png` (1440×900);
- `<ekran>_1280.png` (1280×800);
- `<ekran>_390.png` (mobitel 390×844).

Snimljeni su Playwrightom na lokalno pokrenutoj aplikaciji (FastAPI + Postgres + Redis + Vite).

## Kako je provjereno
1. Prije kodiranja su otvorene slike `ref1`–`ref7` i prototipi D1, D2, D3, F4, G (te E2, E3 za raspored).
2. Svaki ekran je snimljen u 1440×900, 1280×800 i 390×844. Automatski je provjereno da nema horizontalnog skrolanja i da u konzoli nema grešaka. Rezultat: 0 grešaka i nema horizontalnog skrolanja ni na jednoj veličini.
3. Snimke su uspoređene s referencom (tablica dolje), a uočene razlike su ispravljene:
   - razmak panela u mreži;
   - prelamanje brojki u stanicama laboratorija;
   - pretrpane oznake sweep/CISD;
   - preciznost cijene na chartu;
   - nekonzistentni demo podaci između timeframeova;
   - mobilni raspored.
4. Testovi:
   - backend `pytest`: **88 passed**, uključujući nove `test_sizing.py` (11) i `test_news_desk.py` (8);
   - frontend `vitest`: 2 passed;
   - `eslint`, `tsc`, `ruff`, `mypy`: čisto;
   - `vite build`: uspješan.

## Vizualni jezik (§2)
| Zahtjev | Stanje |
|---|---|
| Tokeni u jednom `tokens.css` | `frontend/src/styles/tokens.css` (sve boje iz §2) |
| Inter + JetBrains Mono, tabularne brojke | lokalno preko `@fontsource` (bez Google Fonts, radi i offline u PWA) |
| Panel 4px, okvir 1px, zaglavlje `▪ NASLOV · podnaslov` | komponenta `Panel` (`components/Shell.tsx`) |
| Gornja traka 36px | Sadrži: logo `SMARTTRADE // SEKCIJA`, čipove `IZVORI x/y`, `PAPIRNATO d/30`, `RIZIK DANAS`, `AI`, desno broj konfiguracija, `ODLUKE` i sat (CET). |
| Ticker s `● LIVE` | Događaji (VIJEST, KALENDAR, SIGNAL, PUSH, GREŠKA, TEST) iz baze. Pauzira na hover, a s `prefers-reduced-motion` stoji. |
| Lijeva navigacija 232px s grupama | `PREGLED / MARKET / LAB / NOVAC / SUSTAV`, aktivna stavka ima jantarnu lijevu crtu |
| Bez gradijenata i sjena, glow samo na kugli i aktivnom elementu | da (slab glow na odabranoj kartici i stanici) |
| `prefers-reduced-motion` | Kugla, čestice, puls i ticker se zaustavljaju. |

## Ekrani
| Ekran | Referenca | Poklapa se | Odstupa / napomena |
|---|---|---|---|
| **Pregled** | ref4, D1 | KPI traka (aktivni signali, dnevni rizik od 2 %, papirnato d/30, status `NEPOTVRĐENO`, ideje, testirano, prošlo test, prosjek R „čeka 30 tradeova“), aktivni signal s mini chartom, kugla od točkica s izvorima lijevo (sparkline + brojač) i izlazima desno, „Kontekst tržišta“ (W/D/H4/H1 + fundamenti) | Čestice teku samo po linijama koje danas imaju stvarne događaje. U ovom okruženju RSS i kalendar su blokirani mrežnom politikom, pa su te linije mirne. Nema AI proračuna u $ jer se broje tokeni, a ne dolari. |
| **Tržišta** | F4, E4 | Popis s pretragom i karticama Valute/ETF/Dionice/Sirovine/Kripto, oznake `prati`/`demo`. Detalj sadrži zaglavlje (cijena, promjena, ažurirano, `Otvori chart`, `Obavijesti me`), sažetak u jednoj rečenici u boji, rizik ulaganja na skali, rizik po poziciji u % i €, stop u pipsima, veličinu pozicije (lot), R:R i dnevni limit. Tu su i razlozi s obojenim točkama, bias W/D/H4/H1 prema likvidnosti, PDH/PDL/PWH/PWL, FVG H4, ulazni TF (M15 za H4 / M5 za H1), fundamenti s upozorenjem `PROTIV FUNDAMENTALA` i vijesti s izvorom i utjecajem. Prikazana je i preporuka Vijesti deska s poviješću i ishodima. | Kad nema signala, rizik se računa za orijentacijski stop 1,5 × ATR(H1), što je jasno napisano. Oznaka „za/protiv“ uz vijest je `neutralno` dok nema sentimenta. Polja po vrsti imovine su navedena, a vrijednosti se prikazuju samo kad izvor postoji, inače „nema podataka“. |
| **Chart** | E2, §4 | Lightweight Charts (logo i poveznica za atribuciju), instrument, TF M5–W, slojevi FVG/Likvidnost/Sweep i CISD/Sesije/Signali, alati (pokazivač, linija, horizontalna, zona, mjerenje, bilješka). Crteži se spremaju po instrumentu u bazi (`chart_drawings`). PDH/PDL/PWH/PWL su jantarne isprekidane linije, FVG zelene/crvene zone, oznake `S`, `C`, `C1`. Desno su bias, fundamenti i „Provjeri setup“ (Klopi/Ne klopi + bilješka, sprema se u `setup_reviews`, prikazuje slaganje). `Replay` i `Otvori u TradingViewu` rade. Izvor `UŽIVO` ili `HISTDATA` (isti M1 podaci kao backtest) za EURUSD/GBPUSD. | Bez spojenog FX izvora prikazuje se `DEMO`. Oznake S/C/C1 računa jednostavni detektor po Markovim definicijama na prikazanom TF-u. To nije cijela strategija, nego pomoć za učenje. |
| **Signali / Signal Desk** | G, ref7 | Hub sa 12 modula (BIAS W/D, LIKVIDNOST, FVG H4, SWEEP+CISD, SMT, ČUVAR RIZIKA, FUNDAMENTI, MAKRO, COT, VIJESTI, KALENDAR, SIZER) i animiranim česticama. U sredini je odluka LONG/SHORT/NEMA. Klik na modul otvara detalj. Ima red kartica s mini svijećama 15 min i oznakama (`SIGNAL LONG`, `ČEKA ZONU`, `PAZI`, `NEMA SETUPA`, `PRAĆENJE`), a odabrana kartica ima jantarni okvir. Dolje su ljestvica likvidnosti, radar konfluencije i `tail -f signali.log`. Gore desno je račun. | Moduli bez izvora (COT, MAKRO bez FREDA) su isprekidani i sivi. Odluka je `NEMA` dok strategija ne izda signal. |
| **Vijesti desk** (dodatak) | dodatak + G raspored | Hub s 8 modula (Makro, Mikro, Vijesti, COT, Kalendar, Izvještaji, Sentiment, Čuvar rizika) i središnjom preporukom `KUPI/ULOŽI · DRŽI · PRODAJ/IZBJEGAVAJ · NEMA DOVOLJNO PODATAKA`. Kartice nose ocjenu od -2 do +2, a uz njih su komponente s težinama koje mijenjaš ti, provjera preporuka naspram SPY i log vijesti. | Detalji u odjeljku „Vijesti desk“ dolje. |
| **Ulaganja** | E3 | Tablica kandidata (fundamenti, trend, poklapanje, preporuka modela, ocjena) i desni panel: zašto je visoko, na što paziti, makro kontekst, `Dodaj na popis praćenja`, `Chart`. Tu su i `Pokreni skener` te napomena da nije financijski savjet. | Fundamenti dionica su `DEMO` dok nema FMP ključa. Vrednovanje nije zaseban stupac (P/E je među razlozima). |
| **Laboratorij** | ref5, D2 | KPI traka i 7 stanica toka (Podaci 2,9 mln M1 svijeća, Građevni blokovi 26, Red čekanja, Motor 1.210, Provjere, Kontrola 844 testa na nasumičnim podacima, Knjiga strategija 1). Klik na stanicu otvara desni detalj. Tu su i razlozi odbijanja, zadnji događaji i knjiga strategija. | Sve brojke su iz `lab/output/lab_summary.json` (`python -m lab.summary`), ništa izmišljeno. „Brzina /h“ se ne mjeri, pa se prikazuje broj testiranih konfiguracija. |
| **Krivulje kapitala** | ref6, D3 | IS lijevo i OOS desno, sve linije se sastaju u 0 na granici, boja po ishodu ili vrsti ideje, filter tržišta, tooltip, legenda, redak statistike. | Prikazan je Ø R umjesto Sharpea, jer su spremljeni rezultati u R po tradeu. Os X je redni broj tradea, ne vrijeme. `Bez troškova` je onemogućen jer se gross rezultati ne spremaju (ne izmišljam ih). OOS postoji samo za 6 konfiguracija kojima je test otvoren. Kolaps se vidi pošteno: gotovo sve IS linije padaju. |
| **Portfelj i dnevnik** | §3.8 | Račun, rizik po tradeu (1 % / 0,5 %), dnevni 2 % i tjedni 5 % limit s trakama, gubici zaredom (pauza nakon 3), status novog tradea, dnevnik signala, papirnato trgovanje (forward test), pozicije, alokacija i DCA. | — |
| **Postavke** | §3.9 | Veličina i valuta računa (za izračun rizika), status izvora, token, push i instalacija PWA. | — |
| Vijesti i obavijesti, Strategije | — | Postojeći ekrani u novoj temi | Zadržan je stari raspored kartica, ali u novoj paleti. |
| Mobitel (< 768 px) | A, B, C | Donja navigacija (Pregled, Signali, Tržišta, Vijesti, Portfelj), jedan stupac, bez horizontalnog skrolanja | Mobilni prikazi A/B/C nisu zasebno prerađeni po HTML prototipu. Koriste iste komponente u jednom stupcu. |

## Izračun rizika (deterministički kod s testovima)
`backend/app/services/sizing.py` sadrži:
- rizik 1 %, odnosno 0,5 % protiv višeg TF-a ili fundamenta;
- pips (JPY 0,01, XAU 0,1);
- preračun valute računa (EUR/USD);
- lot za FX (100.000) i zlato (100 oz), uvijek zaokružen naniže;
- komade za dionice i kripto;
- R:R;
- dnevni 2 % i tjedni 5 % limit;
- pauzu nakon 3 gubitka zaredom;
- limite za dugoročna ulaganja (dionica 10 %, kripto 5 %, ETF jezgra ≥ 50 %).

Sve je pokriveno testovima u `tests/test_sizing.py` i `tests/test_news_desk.py`, a primjeri su provjereni ručno (npr. EURUSD, 10.000 USD, 1 %, 40 pipsa = 0,25 lota).

## Vijesti desk (dodatak)
- **Prikupljanje:** postojeći RSS (ECB, Fed, BoE…), ForexFactory kalendar, Finnhub (s ključem) i FRED (javni CSV, bez ključa). Svaka stavka ima izvor, URL i vrijeme.
- **Povezivanje s instrumentom:** simboli, nazivi i valutne ključne riječi (ECB → EUR, Fed → USD, zlato…).
- **Ocjena od -2 do +2 po komponenti:**
  - makro: FRED DGS2 i DFII10, promjena u 20 dana;
  - mikro: skener fundamenata;
  - vijesti: ton po rječniku, svježina s poluživotom 33 h i pouzdanost izvora.
- **Ukupna ocjena:** ponderirana sredina dostupnih komponenti. Težine se mijenjaju na ekranu (`PUT /api/news-desk/weights`).
- **Preporuka:** ≥ +0,75 KUPI/ULOŽI, ≤ −0,75 PRODAJ/IZBJEGAVAJ, inače DRŽI. Bez ijedne komponente piše „NEMA DOVOLJNO PODATAKA“.
- **Uz preporuku idu:** do 3 razloga s izvorima, „što može poći krivo“, razina sigurnosti i oznaka `NEPOTVRĐENO`.
- **Push:** samo kad ocjena prijeđe prag ili se promijeni za ≥ 1, najviše 5 dnevno, uz poštivanje tihih sati i limita po satu.
- **Provjera (točka 7):**
  - svaka preporuka se bilježi (`news_recs`) s cijenom i SPY-em;
  - radnik nakon 1, 5 i 20 dana upisuje prinos naspram SPY, uvijek iz cijena nakon trenutka preporuke, bez gledanja unaprijed;
  - ekran prikazuje točnost i prosječni višak prinosa;
  - presuda je „nema dokaza“ dok nema ≥ 30 ishoda na 20 dana, a zatim kronološki train/val/test (trećine).
- **Pošteno o backtestu:** arhiva povijesnih vijesti s točnim vremenom objave ne postoji, pa se backtest na povijesnim vijestima radi nad arhivom koja se prikuplja od sada. Ekran to piše.
- **Claude sažetak:** ne koristi se na ovom ekranu jer tekst sastavlja kod iz izvora. Postojeći AI sažeci u Ulaganjima rade samo s ključem i navedenim izvorima.

## Što je još DEMO ili nema podataka (u ovom okruženju)
- **FX, dionice, ETF i XAUUSD cijene su DEMO.** Za FX treba `OANDA_API_KEY` ili `TWELVEDATA_API_KEY`, za dionice i fundamente `FMP_API_KEY`. Kripto cijene su stvarne (Binance).
- **Vijesti i kalendar** u ovom testnom okruženju vraćaju 403, jer mrežna politika ne dopušta te domene. Kod tebe rade bez ključa.
- **FRED** je ovdje istekao (timeout), a kod tebe radi bez ključa.
- **COT** izvor nije spojen. To je otvoreni zadatak (CFTC javni CSV).
- **SEC/EDGAR** traži `SEC_USER_AGENT` u `.env`.
- **Live ticker** se osvježava svakih 20 s (polling), ne preko WebSocketa ni SSE-a.

## Kako pokrenuti
```bash
make up          # Docker: web http://localhost:8080, API http://localhost:8000
```
Lokalno bez Dockera:
```bash
cd backend && .venv/bin/alembic upgrade head && .venv/bin/uvicorn app.main:app --port 8000
cd backend && .venv/bin/arq app.workers.worker.WorkerSettings   # radnik: vijesti, skener, Vijesti desk, forward test
cd frontend && npm run dev                                       # http://localhost:5173
cd backend && .venv/bin/python -m lab.summary                    # osvježi brojke Laboratorija i Krivulja
```
