# Noćni lov — sve strategije koje su prošle

**NEPOTVRĐENO. Informativno, nije financijski savjet.** Sve ispod prošlo je predregistrirane testove na povijesnim
podacima (detalji i kriteriji u `docs/EXPERIMENTS.md`). Prošlost ne jamči budućnost; svaka strategija je u
papirnatom praćenju i tek forward test pokazuje radi li uživo. Nema automatskih naloga.

## 0. Ukratko

- **Ukupno prošlo: 8 posebnih strategija + 110 pravila iz noćnog lova** (zlato 4, kripto 106). Indeksi: 3 posebne
  strategije (RSI(2), premija volatilnosti, prodaja puta). **Forex: 0** — ništa nije prošlo ni nakon > 40 000 pravila.
- **Najjači dokaz u noćnom lovu: zlato H4 #993 i #801** — drže na razini mjeseci (p ≤ 0,004), na pomaknutim
  svijećama (krug 158) i sa susjednim parametrima (krug 161); međusobna korelacija 0,59, pa se mogu pratiti zajedno.
- **Kripto:** puno pravila, sva iste obitelji (trend, uglavnom LONG). Robusna na pomak svijeća (89/90 dnevno, 15/15 H4)
  i na parametre (105/105), trend se ponavlja i na 87 neviđenih coinova (krug 156) — ali **na razini mjeseci dokaz je
  slab** (dobitak iz malo bikovskih mjeseci; 0 / 105 prolazi BH na mjesečnom zbroju). Biraj 1–2 i drži mali rizik.
- **Novo pred jutro (krug 162): 162-418** — kripto H4 na 87 neviđenih coinova, proboj iz mirnog tržišta **četvrtkom**,
  oba smjera: n 1 286, +0,15 R, p mjesečno 0,00005, 72 % pozitivnih mjeseci, svaka godina > 0. Jedino kripto pravilo
  koje drži na razini mjeseci — ali radi samo četvrtkom i tek od 2023. (prije ≈ 0), pa je moguć prolazni režim.
- **Novo (krug 175): zlato 175-1963** — LONG iznad SMA135 kad je RSI(3) > 80, H4, izlaz za najviše 16 h: test n 164,
  +0,10 R, p mjesečno 0,013, robusno na pomak svijeća i susjede (12/12), bolje od nasumičnih long ulaza (p 0,003);
  ali na treningu 2020–22 ≈ 0 → radi u uzlaznom trendu zlata.
- **Prijedlog za praćenje (ne savjet):** zlato #993 + #801; indeksi RSI(2) (krug 81) i prodaja puta (krug 145);
  kripto jedno pravilo s kratke liste (npr. 147-567 ili 139-334) uz glavni dnevni trend (krug 51).

## 1. Glavne strategije (posebni testovi, jedna po jedna)

| # | Tržište | Strategija | Ključni rezultat (neto, nakon troškova) | Napomena | Gdje u aplikaciji |
|---|---|---|---|---|---|
| 1 | Indeksi (US100, US500) | **RSI(2) povratak** (krug 81): long kad je RSI(2) nizak iznad SMA200, izlaz na odskoku | NDX 2009–26: n 159, Ø +0,43 %/trade, p 0,001, win 68 %; S&P 500 +0,30 % | ≈ 9 tradeova/god.; Cumulative RSI (krug 82) je 86 % isti tradeovi | Točnost → „RSI(2) povratak na indeksima“ |
| 2 | Indeksi | **Prodaja straddlea, premija volatilnosti** (krug 127) | n 550 ciklusa, Ø +0,39 % od nominala / 30 dana, p 0,005, 19/26 god. > 0 | najgori ciklus −26,6 %; model cijene opcije | Točnost → „Premija volatilnosti indeksa“ |
| 3 | Indeksi | **Prodaja puta / pokriveni call** (krug 145) | n 550, Ø +0,66 %/ciklus, p 1,4·10⁻⁶, win 78 %, Sharpe 0,20 vs 0,17 | uglavnom izloženost indeksu + premija; najgori −21,7 % | Točnost → „Premija volatilnosti indeksa“, red „Samo put“ |
| 4 | Kripto (top 50 coinova) | **Dnevni trend** (krug 51, cvd_trend n 60) | 2018–26 bez pristranosti preživljavanja: n 2 734, +0,098 R, p 0,00004, 7/9 god. > 0 | 2024 −0,22 R; na razini mjeseci (portfelj) p 0,042, 2022–26 p 0,24 → granično | Točnost → „Portfelj bot“ i „Bot danas“ |
| 5 | Kripto BTC+ETH | **Funding carry** (krug 59, cash-and-carry na Deribitu) | ~6 %/god., p < 0,00001, najgori mjesec −0,38 % (B) | tržišno neutralno, mali povrat | Točnost → „Portfelj bot“ i „Bot danas“ |
| 6 | Kripto BTC+ETH | **Tjedni TSMOM long/flat** (krug 119) | 413 tjedana, Ø +0,81 %/tjedan, p 0,005, Sharpe 0,92 vs 0,88 | 2022 −10 %, 2026 −19 %; tek malo iznad kontrole | Točnost → „Tjedni momentum BTC/ETH“ |
| 7 | Kripto BTC+ETH | **DVOL stretch** (krug 101) | n 74, Ø +1,02 %/trade, p 0,023, PF 2,05 | malo tradeova → slab dokaz | Točnost → „DVOL stretch BTC/ETH“ |
| 8 | Kripto BTC/ETH/SOL/BNB 1h | **Supertrend + EMA200** (krug 116, Grok) | n 2 779, +0,28 %/trade, p 0,01 | krhak: druga polovica +0,06 % | Točnost → „Supertrend + EMA200 1h kripto“ |

## 2. Noćni lov (krugovi 138–175): nasumična pravila koja su prošla sito

Sito: trening → validacija → stabilnost susjednih parametara → test protiv sreće (200 premještanja) → test
razdoblje s BH korekcijom za višestruko testiranje. Brojke u tablici su **test razdoblje** (nikad korišteno za izbor).
„p mjesečno“ = p iz mjesečnog zbroja R portfelja (strože i poštenije: tradeovi na više coinova istog dana nisu
neovisni). **Kripto pravila uglavnom imaju p mjesečno > 0,05** — dobitak dolazi iz malo velikih bikovskih mjeseci;
zlatna pravila drže (p mjesečno ≤ 0,013) i **drže i na pomaknutim 4-satnim svijećama** (+1/+2/+3 h, krug 158:
Ø R > 0 na svim pomacima; #993 i #801 najčvršći). Svih 15 kripto H4 pravila također ostaje pozitivno na pomacima
(krug 159), ali s ≈ 73 % originalnog Ø R — realno očekuj oko ¾ brojke iz tablice. Dnevna kripto pravila drže i kad
dan počinje u 06/12/18 h UTC (krug 160: 89 / 90, omjer ≈ 0,98); jedino označeno „⚠ ovisi o poravnanju svijeća“ pada.
Susjedni parametri (× 0,8 / × 1,2) su u testu pozitivni za svih 108 pravila (krug 161, najmanje 90 % susjeda) —
točni brojevi nisu presudni, ali sva su pravila ista obitelj (trend).
„Pad“ = najveći pad zbroja R u testu (1 R = rizik do stopa). „2× trošak“ = Ø R s dvostrukim troškom. „12 mj.“ =
Ø R zadnjih 12 mjeseci (n). „Drugi coinovi“ = krug 152 (isto pravilo na coinovima na kojima nije pronađeno; ✔ =
prošlo njegov kriterij — nijedno nije). **Pad u R je zbroj svih tradeova svih coinova pravila** (kripto: do 15 coinova
istodobno): uz rizik 0,25 % kapitala po tradeu pad od −48 R znači ≈ −12 % kapitala, uz 1 % ≈ −48 %. Zato za kripto
pravila rizik po tradeu drži malim.

**Važno:** gotovo sva kripto i zlatna pravila su **ista pojava — praćenje trenda, uglavnom LONG** — u razdoblju
snažnog rasta (kripto 2023–24, zlato 2025–26). To nije N neovisnih strategija; izaberi 1–3 i prati ih.
U aplikaciji: Točnost → „Noćni lov · pobjednici“ (filtar po klasi, poredaj po Ø R / p / padu / zadnjih 12 mj.).


### Najrobusniji kandidati (automatski filtar)

Uvjeti: svaka godina testa Ø R > 0, zadnjih 12 mj. > 0, 2× trošak > 0, p iz mjesečnog zbroja R < 0,05 (ispravka za istovremene tradeove), kod dnevnog kripta i drugi coinovi Ø R > 0; unutar klase poredano po mjesečnom p. Ovo je kratka lista za izbor.

| Klasa | # | Pravilo | Test n | Ø R | p | p mjesečno | Pad |
|---|---|---|---|---|---|---|---|
| Kripto (dnevno) | 139-334 | LONG i SHORT (zrcalno): RSI(8) iznad 55.54; stop 3.11 ATR, bez cilja, max 38 dana | 665 | +0.30 | 2.3e-03 | 0.027 | −26.1 R |
| Kripto (dnevno) | 138-27 | LONG: RSI(13) iznad 70.22 | 272 | +0.56 | 3.3e-07 | 0.041 | −17.7 R |
| Kripto (dnevno) | 139-234 | LONG: zatvaranje iznad najvišeg high-a zadnjih 20 svijeća; stop 1.88 ATR, bez cilja, max 46 dana | 301 | +1.06 | 2.8e-05 | 0.042 | −43.0 R |
| Zlato (4 sata) | 140-993 | LONG i SHORT (zrcalno): zatvaranje iznad najvišeg high-a zadnjih 22 svijeća; stop 3.96 ATR, cilj 1.5 R, max 8 svijeća (H4) | 134 | +0.17 | 1.1e-04 | 0.000 | −2.8 R |
| Zlato (4 sata) | 150-801 | LONG: zatvaranje iznad SMA107 i RSI(11) iznad 57.89; stop 2.4 ATR, cilj 2.0 R, max 8 svijeća (H4) | 157 | +0.20 | 2.8e-03 | 0.004 | −4.5 R |
| Zlato (4 sata) | 140-186 | LONG: EMA10 iznad EMA95; stop 3.67 ATR, cilj 1.5 R, max 8 svijeća (H4) | 212 | +0.09 | 7.4e-03 | 0.013 | −5.0 R |
| Zlato (4 sata) | 175-1963 | LONG: zatvaranje iznad SMA135 i RSI(3) iznad 80.03; stop 3.73 ATR, cilj 2.0 R, max 4 svijeća (H4) ⚠ trening 2020–22 ≈ 0 R — ovisi o uzlaznom trendu zlata (2024–26) | 164 | +0.10 | 1.1e-03 | 0.013 | −2.3 R |
| Kripto (4 sata) | 147-567 | LONG: RSI(11) iznad 78.07 i EMA13 iznad EMA146; stop 3.98 ATR, bez cilja, max 40 svijeća (H4) | 493 | +0.35 | 8.9e-07 | 0.024 | −29.2 R |
| Kripto (4 sata) | 147-49 | LONG: EMA38 iznad EMA88 i zatvaranje iznad SMA34 i RSI(21) iznad 70.52; stop 3.76 ATR, cilj 3.0 R, max 14 svijeća (H4) | 565 | +0.18 | 1.4e-05 | 0.026 | −15.0 R |
| Kripto, novi svemir coinova (4 sata) | 162-418 | LONG i SHORT (zrcalno): dan četvrtak i zatvaranje iznad najvišeg high-a zadnjih 13 svijeća i volatilnost (ATR %) ispod 21. percentila zadnjih 141 svijeća; stop 3.78 ATR, cilj 2.0 R, max 10 svijeća (H4) ⚠ samo četvrtkom; ostali dani i prije 2023 ≈ 0 — moguć prolazni režim | 1286 | +0.15 | 6.5e-18 | 0.000 | −31.4 R |

**Preklapanje (korelacija mjesečnih rezultata u testu, ista klasa):** 139-334 ↔ 138-27: 0.73; 139-334 ↔ 139-234: 0.75; 138-27 ↔ 139-234: 0.96; 140-993 ↔ 150-801: 0.59; 140-993 ↔ 140-186: 0.48; 140-993 ↔ 175-1963: 0.61; 150-801 ↔ 140-186: 0.85; 150-801 ↔ 175-1963: 0.80; 140-186 ↔ 175-1963: 0.78; 147-567 ↔ 147-49: 0.87. Blizu 1 = gotovo ista strategija — biraj par s nižom korelacijom ili jednu iz klase.

### Zlato (4 sata) — 4 pravila

| # | Pravilo | Test n | Ø R | p | p mjesečno | PF | win | Pad | 2× trošak | 12 mj. | Po godinama (Ø R) | Drugi coinovi |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 150-801 | LONG: zatvaranje iznad SMA107 i RSI(11) iznad 57.89; stop 2.4 ATR, cilj 2.0 R, max 8 svijeća (H4) | 157 | +0.20 | 2.8e-03 | 0.004 | 1.76 | 55 % | −4.5 R | +0.17 | +0.09 (62) | 25: +0.23 26: +0.12 | — |
| 140-993 | LONG i SHORT (zrcalno): zatvaranje iznad najvišeg high-a zadnjih 22 svijeća; stop 3.96 ATR, cilj 1.5 R, max 8 svijeća (H4) | 134 | +0.17 | 1.1e-04 | 0.000 | 2.28 | 61 % | −2.8 R | +0.15 | +0.19 (64) | 25: +0.15 26: +0.19 | — |
| 175-1963 | LONG: zatvaranje iznad SMA135 i RSI(3) iznad 80.03; stop 3.73 ATR, cilj 2.0 R, max 4 svijeća (H4) ⚠ trening 2020–22 ≈ 0 R — ovisi o uzlaznom trendu zlata (2024–26) | 164 | +0.10 | 1.1e-03 | 0.013 | 1.93 | 60 % | −2.3 R | +0.09 | +0.13 (56) | 25: +0.09 26: +0.13 | — |
| 140-186 | LONG: EMA10 iznad EMA95; stop 3.67 ATR, cilj 1.5 R, max 8 svijeća (H4) | 212 | +0.09 | 7.4e-03 | 0.013 | 1.56 | 53 % | −5.0 R | +0.07 | +0.06 (83) | 25: +0.12 26: +0.05 | — |

### Kripto (dnevno) — 90 pravila

| # | Pravilo | Test n | Ø R | p | p mjesečno | PF | win | Pad | 2× trošak | 12 mj. | Po godinama (Ø R) | Drugi coinovi |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 139-1353 | LONG: zatvaranje iznad SMA86 i RSI(6) iznad 78.07; stop 1.12 ATR, bez cilja, max 37 dana | 308 | +1.31 | 1.9e-03 | 0.069 | 2.63 | 22 % | −48.3 R | +1.27 | +0.51 (55) | 23: +0.86 24: +2.81 25: +0.34 26: +0.51 | +0.47 R (n 746) |
| 139-1013 | LONG: RSI(8) iznad 71.65; stop 1.4 ATR, bez cilja, max 23 dana | 380 | +1.08 | 1.9e-03 | 0.124 | 2.50 | 29 % | −47.8 R | +1.05 | -0.02 (72) | 23: +0.72 24: +2.93 25: -0.17 26: -0.01 | +0.37 R (n 913) |
| 139-234 | LONG: zatvaranje iznad najvišeg high-a zadnjih 20 svijeća; stop 1.88 ATR, bez cilja, max 46 dana | 301 | +1.06 | 2.8e-05 | 0.042 | 2.61 | 34 % | −43.0 R | +1.04 | +0.41 (59) | 23: +1.19 24: +1.58 25: +0.61 26: +0.44 | +0.40 R (n 695) |
| 139-1290 | LONG: RSI(14) iznad 64.68; stop 1.25 ATR, bez cilja, max 26 dana | 356 | +1.06 | 3.4e-03 | 0.107 | 2.42 | 26 % | −47.5 R | +1.02 | -0.24 (70) | 23: +0.67 24: +2.74 25: +0.32 26: -0.24 | +0.37 R (n 872) |
| 139-1134 | LONG: zatvaranje iznad najvišeg high-a zadnjih 25 svijeća; stop 2.24 ATR, bez cilja, max 33 dana | 286 | +0.79 | 9.7e-04 | 0.095 | 2.35 | 39 % | −36.5 R | +0.77 | -0.07 (59) | 23: +0.41 24: +2.24 25: +0.26 26: -0.05 | +0.39 R (n 609) |
| 139-822 | LONG: zatvaranje iznad najvišeg high-a zadnjih 29 svijeća; stop 2.0 ATR, bez cilja, max 31 dana | 279 | +0.78 | 5.1e-03 | 0.132 | 2.21 | 33 % | −37.2 R | +0.76 | -0.21 (56) | 23: +0.25 24: +2.68 25: +0.02 26: -0.21 | +0.29 R (n 613) |
| 138-157 | LONG: rast zadnjih 32 svijeća veći od 6.74 % | 507 | +0.68 | 2.3e-03 | 0.093 | 1.88 | 24 % | −58.5 R | +0.64 | -0.04 (105) | 23: +0.47 24: +1.72 25: +0.18 26: -0.03 | +0.17 R (n 1522) |
| 139-814 | LONG: zatvaranje iznad najvišeg high-a zadnjih 70 svijeća; stop 2.85 ATR, bez cilja, max 36 dana | 143 | +0.66 | 7.8e-03 | 0.130 | 2.27 | 43 % | −13.6 R | +0.65 | -0.13 (28) | 23: +0.23 24: +1.78 25: +0.25 26: -0.13 | +0.21 R (n 349) |
| 139-830 | LONG i SHORT (zrcalno): volatilnost (ATR %) ispod 18. percentila zadnjih 145 svijeća; stop 1.72 ATR, bez cilja, max 39 dana | 417 | +0.62 | 8.9e-03 | 0.073 | 1.87 | 28 % | −51.9 R | +0.60 | +0.22 (92) | 23: +0.29 24: +1.89 25: -0.03 26: +0.29 | +0.13 R (n 906) |
| 138-27 | LONG: RSI(13) iznad 70.22 | 272 | +0.56 | 3.3e-07 | 0.041 | 2.00 | 44 % | −17.7 R | +0.54 | +0.24 (46) | 23: +0.79 24: +0.68 25: +0.19 26: +0.24 | +0.19 R (n 764) |
| 139-1368 | LONG: RSI(10) iznad 59.09; stop 2.96 ATR, bez cilja, max 44 dana | 384 | +0.52 | 2.0e-03 | 0.065 | 1.94 | 35 % | −49.8 R | +0.51 | +0.08 (85) | 23: +0.72 24: +1.27 25: -0.21 26: +0.13 | +0.13 R (n 925) |
| 138-169 | LONG: rast zadnjih 57 svijeća veći od 16.61 % i zatvaranje iznad najvišeg high-a zadnjih 22 svijeća i EMA7 iznad EMA29 | 187 | +0.51 | 7.6e-03 | 0.169 | 2.36 | 47 % | −20.8 R | +0.50 | -0.15 (34) | 23: +0.28 24: +1.59 25: -0.21 26: -0.15 | +0.19 R (n 493) |
| 139-831 | LONG: dan petak i RSI(18) iznad 58.14; stop 3.63 ATR, bez cilja, max 37 dana | 222 | +0.45 | 2.9e-03 | 0.107 | 2.13 | 48 % | −21.8 R | +0.44 | -0.19 (43) | 23: +0.50 24: +1.19 25: -0.03 26: -0.19 | +0.18 R (n 570) |
| 139-236 | LONG: zatvaranje iznad SMA64; stop 3.3 ATR, bez cilja, max 44 dana | 373 | +0.42 | 9.8e-04 | 0.109 | 1.85 | 40 % | −35.3 R | +0.41 | +0.02 (72) | 23: +0.52 24: +0.91 25: -0.09 26: +0.05 | +0.05 R (n 993) |
| 139-690 | LONG: zatvaranje iznad SMA173; stop 3.19 ATR, bez cilja, max 40 dana | 335 | +0.41 | 7.1e-03 | 0.106 | 1.88 | 41 % | −31.8 R | +0.40 | -0.23 (47) | 23: +0.43 24: +1.23 25: -0.22 26: -0.23 | -0.02 R (n 930) |
| 139-935 | LONG: zatvaranje iznad SMA72 i zatvaranje iznad najvišeg high-a zadnjih 43 svijeća; stop 3.26 ATR, cilj 3.0 R, max 59 dana | 198 | +0.41 | 4.7e-04 | 0.092 | 1.75 | 43 % | −17.6 R | +0.39 | -0.18 (37) | 23: +0.49 24: +0.85 25: +0.09 26: -0.18 | -0.00 R (n 502) |
| 138-506 | LONG: zatvaranje iznad najvišeg high-a zadnjih 79 svijeća | 151 | +0.40 | 2.7e-03 | 0.149 | 1.70 | 43 % | −14.6 R | +0.38 | -0.30 (27) | 23: +0.16 24: +0.93 25: +0.27 26: -0.30 | -0.02 R (n 413) |
| 139-118 | LONG: dan srijeda i zatvaranje iznad SMA160; stop 3.5 ATR, bez cilja, max 45 dana | 258 | +0.39 | 8.6e-03 | 0.112 | 1.89 | 45 % | −22.5 R | +0.38 | -0.18 (38) | 23: +0.33 24: +1.29 25: -0.20 26: -0.19 | -0.04 R (n 751) |
| 139-1008 | LONG: rast zadnjih 53 svijeća veći od 11.54 % i zatvaranje iznad najvišeg high-a zadnjih 88 svijeća; stop 3.19 ATR, cilj 3.0 R, max 46 dana | 131 | +0.38 | 4.6e-03 | 0.161 | 1.72 | 43 % | −12.6 R | +0.37 | -0.47 (20) | 23: +0.29 24: +0.84 25: +0.17 26: -0.47 | +0.02 R (n 370) |
| 138-417 | LONG: zatvaranje iznad najvišeg high-a zadnjih 35 svijeća | 224 | +0.38 | 6.8e-04 | 0.110 | 1.66 | 40 % | −21.3 R | +0.36 | -0.23 (43) | 23: +0.52 24: +0.87 25: -0.03 26: -0.23 | +0.03 R (n 569) |
| 139-936 | LONG: RSI(8) iznad 77.43; stop 3.58 ATR, cilj 1.5 R, max 38 dana | 256 | +0.35 | 3.0e-07 | 0.058 | 1.97 | 54 % | −14.9 R | +0.33 | +0.05 (45) | 23: +0.46 24: +0.56 25: +0.07 26: +0.05 | +0.11 R (n 720) |
| 139-736 | LONG: RSI(20) iznad 73.51; stop 3.24 ATR, cilj 3.0 R, max 22 dana | 98 | +0.34 | 9.8e-03 | 0.176 | 1.86 | 47 % | −11.8 R | +0.33 | -0.17 (12) | 23: +0.39 24: +0.62 25: -0.17 26: -0.17 | +0.18 R (n 299) |
| 138-215 | LONG: RSI(11) iznad 62.31 | 362 | +0.34 | 4.4e-06 | 0.087 | 1.83 | 46 % | −27.9 R | +0.33 | +0.08 (75) | 23: +0.46 24: +0.65 25: -0.07 26: +0.10 | +0.12 R (n 944) |
| 139-821 | LONG: zatvaranje iznad SMA68; stop 3.08 ATR, bez cilja, max 29 dana | 482 | +0.34 | 7.9e-04 | 0.103 | 1.79 | 43 % | −37.8 R | +0.32 | -0.06 (86) | 23: +0.35 24: +0.92 25: -0.14 26: -0.06 | +0.02 R (n 1350) |
| 139-799 | LONG: EMA37 iznad EMA86 i zatvaranje iznad SMA82 i RSI(20) iznad 56.89; stop 3.64 ATR, bez cilja, max 32 dana | 235 | +0.33 | 7.9e-03 | 0.122 | 1.83 | 45 % | −19.5 R | +0.32 | -0.13 (33) | 23: +0.21 24: +1.15 25: -0.28 26: -0.13 | +0.16 R (n 617) |
| 138-187 | LONG i SHORT (zrcalno): RSI(12) iznad 68.87 | 461 | +0.33 | 1.8e-03 | 0.121 | 1.82 | 49 % | −30.6 R | +0.31 | +0.08 (111) | 23: +0.09 24: +1.21 25: -0.05 26: +0.12 | +0.12 R (n 1160) |
| 139-678 | LONG: zatvaranje iznad najvišeg high-a zadnjih 54 svijeća i zatvaranje iznad SMA54; stop 3.38 ATR, cilj 2.0 R, max 43 dana | 199 | +0.32 | 4.9e-04 | 0.121 | 1.67 | 47 % | −16.1 R | +0.31 | +0.02 (37) | 23: +0.51 24: +0.48 25: -0.04 26: +0.02 | +0.04 R (n 516) |
| 138-526 | LONG: volatilnost (ATR %) ispod 20. percentila zadnjih 146 svijeća | 323 | +0.31 | 6.4e-03 | 0.129 | 1.61 | 41 % | −38.3 R | +0.30 | +0.05 (68) | 23: +0.25 24: +0.86 25: -0.03 26: +0.12 | +0.04 R (n 760) |
| 139-797 | LONG: RSI(13) iznad 67.13; stop 2.05 ATR, cilj 3.0 R, max 60 dana | 339 | +0.31 | 1.0e-03 | 0.132 | 1.47 | 35 % | −29.0 R | +0.29 | +0.02 (60) | 23: +0.48 24: +0.49 25: -0.09 26: +0.02 | +0.17 R (n 901) |
| 139-1441 | LONG: zatvaranje iznad SMA108 i EMA21 iznad EMA36 i rast zadnjih 16 svijeća veći od 8.51 %; stop 3.16 ATR, cilj 3.0 R, max 51 dana | 272 | +0.31 | 1.0e-03 | 0.133 | 1.58 | 40 % | −31.8 R | +0.29 | -0.06 (38) | 23: +0.57 24: +0.47 25: -0.11 26: -0.06 | +0.05 R (n 819) |
| 139-334 | LONG i SHORT (zrcalno): RSI(8) iznad 55.54; stop 3.11 ATR, bez cilja, max 38 dana | 665 | +0.30 | 2.3e-03 | 0.027 | 1.71 | 48 % | −26.1 R | +0.28 | +0.23 (161) | 23: +0.21 24: +0.59 25: +0.07 26: +0.27 | +0.10 R (n 1812) |
| 138-241 | LONG i SHORT (zrcalno): RSI(8) iznad 73.83 i volatilnost (ATR %) ispod 14. percentila zadnjih 69 svijeća | 167 | +0.30 | 1.8e-03 | 0.138 | 1.66 | 50 % | −20.1 R | +0.28 | -0.31 (36) | 23: +0.60 24: +0.42 25: +0.24 26: -0.24 | +0.16 R (n 428) |
| 139-996 | LONG: RSI(6) iznad 82.38; stop 3.07 ATR, cilj 1.5 R, max 43 dana | 279 | +0.30 | 1.7e-05 | 0.066 | 1.68 | 52 % | −21.9 R | +0.28 | +0.10 (49) | 23: +0.46 24: +0.34 25: +0.11 26: +0.10 | +0.08 R (n 751) |
| 139-1196 | LONG: RSI(19) iznad 57.51; stop 3.87 ATR, cilj 3.0 R, max 33 dana | 340 | +0.29 | 4.5e-05 | 0.105 | 1.74 | 45 % | −25.3 R | +0.28 | +0.05 (59) | 23: +0.36 24: +0.57 25: -0.05 26: +0.07 | +0.13 R (n 883) |
| 139-900 | LONG: RSI(12) iznad 74.33 i rast zadnjih 10 svijeća veći od 2.18 %; stop 3.08 ATR, cilj 1.5 R, max 45 dana | 226 | +0.28 | 2.2e-04 | 0.102 | 1.62 | 51 % | −17.0 R | +0.27 | +0.16 (34) | 23: +0.42 24: +0.48 25: -0.18 26: +0.16 | +0.10 R (n 631) |
| 139-466 | LONG i SHORT (zrcalno): zatvaranje iznad najvišeg high-a zadnjih 54 svijeća; stop 3.49 ATR, bez cilja, max 31 dana | 351 | +0.28 | 4.4e-03 | 0.119 | 1.70 | 49 % | −24.7 R | +0.27 | +0.13 (95) | 23: +0.10 24: +0.95 25: -0.09 26: +0.21 | +0.11 R (n 911) |
| 138-152 | LONG: rast zadnjih 45 svijeća veći od 0.74 % | 497 | +0.27 | 3.4e-03 | 0.097 | 1.58 | 42 % | −35.8 R | +0.25 | -0.10 (96) | 23: +0.26 24: +0.82 25: -0.15 26: -0.11 | +0.03 R (n 1448) |
| 139-1240 | LONG: zatvaranje iznad najvišeg high-a zadnjih 32 svijeća; stop 2.95 ATR, cilj 2.0 R, max 37 dana | 274 | +0.26 | 7.4e-04 | 0.133 | 1.52 | 46 % | −25.8 R | +0.25 | -0.06 (48) | 23: +0.35 24: +0.50 25: -0.02 26: -0.06 | +0.04 R (n 703) |
| 139-1056 | LONG: zatvaranje iznad SMA37; stop 2.26 ATR, cilj 3.0 R, max 36 dana | 621 | +0.26 | 3.1e-05 | 0.122 | 1.47 | 40 % | −50.8 R | +0.25 | +0.09 (123) | 23: +0.51 24: +0.38 25: -0.05 26: +0.10 | +0.05 R (n 1714) |
| 138-223 | LONG: rast zadnjih 30 svijeća veći od 4.04 % i RSI(3) iznad 89.18 | 303 | +0.26 | 7.7e-04 | 0.123 | 1.48 | 44 % | −24.5 R | +0.25 | +0.04 (60) | 23: +0.29 24: +0.60 25: -0.04 26: +0.00 | +0.14 R (n 805) |
| 139-763 | LONG i SHORT (zrcalno): RSI(8) iznad 59.65; stop 2.77 ATR, bez cilja, max 35 dana | 722 | +0.25 | 1.4e-03 | 0.087 | 1.56 | 46 % | −51.5 R | +0.24 | +0.25 (174) | 23: +0.12 24: +0.55 25: +0.02 26: +0.31 | +0.12 R (n 1951) |
| 138-178 | LONG: zatvaranje iznad najvišeg high-a zadnjih 26 svijeća | 294 | +0.25 | 1.3e-03 | 0.137 | 1.46 | 43 % | −23.6 R | +0.23 | -0.07 (55) | 23: +0.28 24: +0.53 25: +0.05 26: -0.07 | +0.06 R (n 749) |
| 139-883 | LONG: RSI(7) iznad 62.88 i zatvaranje ispod EMA67; stop 2.31 ATR, cilj 2.0 R, max 57 dana | 188 | +0.24 | 1.2e-02 | 0.131 | 1.42 | 42 % | −25.5 R | +0.22 | +0.12 (59) | 23: +0.54 24: -0.21 25: +0.43 26: +0.18 | +0.01 R (n 481) |
| 138-587 | LONG: zatvaranje iznad najvišeg high-a zadnjih 74 svijeća | 175 | +0.23 | 5.6e-03 | 0.156 | 1.50 | 50 % | −13.7 R | +0.21 | -0.32 (33) | 23: +0.29 24: +0.47 25: +0.18 26: -0.32 | -0.05 R (n 502) |
| 139-898 | LONG: volatilnost (ATR %) ispod 27. percentila zadnjih 135 svijeća i RSI(17) iznad 60.75; stop 3.99 ATR, cilj 1.5 R, max 15 dana | 213 | +0.22 | 1.3e-04 | 0.080 | 1.81 | 52 % | −15.1 R | +0.21 | -0.00 (37) | 23: +0.42 24: +0.31 25: +0.10 26: -0.00 | +0.09 R (n 522) |
| 139-473 | LONG: EMA25 iznad EMA34; stop 3.33 ATR, bez cilja, max 22 dana | 522 | +0.22 | 1.6e-03 | 0.152 | 1.62 | 44 % | −43.6 R | +0.21 | -0.12 (89) | 23: +0.24 24: +0.62 25: -0.13 26: -0.12 | -0.03 R (n 1569) |
| 139-1163 | LONG: zatvaranje iznad najvišeg high-a zadnjih 29 svijeća i zatvaranje iznad SMA141; stop 2.67 ATR, cilj 1.5 R, max 57 dana | 266 | +0.21 | 2.6e-03 | 0.155 | 1.42 | 49 % | −27.0 R | +0.20 | -0.10 (38) | 23: +0.23 24: +0.47 25: -0.08 26: -0.10 | +0.04 R (n 677) |
| 139-295 | LONG: zatvaranje iznad najvišeg high-a zadnjih 31 svijeća; stop 2.23 ATR, cilj 2.0 R, max 27 dana | 318 | +0.21 | 3.7e-03 | 0.160 | 1.38 | 43 % | −27.8 R | +0.19 | -0.15 (58) | 23: +0.28 24: +0.40 25: +0.08 26: -0.15 | +0.06 R (n 817) |
| 138-382 | LONG: EMA9 iznad EMA63 i RSI(15) iznad 73.17 | 190 | +0.21 | 1.0e-03 | 0.115 | 1.89 | 48 % | −8.3 R | +0.20 | -0.01 (23) | 23: +0.16 24: +0.47 25: -0.11 26: -0.01 | +0.09 R (n 540) |
| 139-681 | LONG: RSI(3) iznad 75.18 i zatvaranje iznad SMA64; stop 3.68 ATR, cilj 2.0 R, max 60 dana | 342 | +0.21 | 1.8e-03 | 0.128 | 1.43 | 44 % | −30.9 R | +0.19 | +0.00 (59) | 23: +0.30 24: +0.44 25: -0.09 26: -0.01 | -0.03 R (n 995) |
| 139-486 | LONG: dan petak i volatilnost (ATR %) ispod 7. percentila zadnjih 100 svijeća; stop 3.16 ATR, cilj 1.5 R, max 49 dana | 182 | +0.21 | 9.5e-03 | 0.135 | 1.44 | 48 % | −20.0 R | +0.19 | +0.38 (38) | 23: +0.17 24: +0.09 25: +0.24 26: +0.35 | -0.04 R (n 398) |
| 139-1490 | LONG i SHORT (zrcalno): RSI(19) iznad 58.51 i zatvaranje iznad najvišeg high-a zadnjih 59 svijeća; stop 3.8 ATR, cilj 2.0 R, max 53 dana | 312 | +0.20 | 1.3e-03 | 0.090 | 1.47 | 52 % | −22.2 R | +0.19 | +0.16 (82) | 23: +0.18 24: +0.46 25: +0.02 26: +0.13 | +0.08 R (n 832) |
| 139-16 | LONG: zatvaranje iznad SMA79 i RSI(3) iznad 73.41; stop 3.24 ATR, cilj 2.0 R, max 54 dana | 379 | +0.20 | 1.7e-03 | 0.136 | 1.40 | 45 % | −29.5 R | +0.19 | +0.10 (65) | 23: +0.32 24: +0.35 25: -0.13 26: +0.10 | +0.00 R (n 1078) |
| 139-322 | LONG i SHORT (zrcalno): zatvaranje iznad najvišeg high-a zadnjih 77 svijeća i RSI(9) iznad 77.33 i zatvaranje iznad SMA81; stop 3.72 ATR, cilj 2.0 R, max 53 dana | 212 | +0.20 | 5.5e-03 | 0.168 | 1.51 | 54 % | −16.2 R | +0.19 | +0.16 (59) | 23: +0.07 24: +0.44 25: -0.03 26: +0.18 | +0.03 R (n 535) |
| 139-479 | LONG: zatvaranje iznad SMA216; stop 3.49 ATR, cilj 3.0 R, max 49 dana | 316 | +0.18 | 1.1e-02 | 0.171 | 1.39 | 42 % | −40.5 R | +0.17 | -0.29 (36) | 23: +0.24 24: +0.61 25: -0.25 26: -0.29 | -0.05 R (n 852) |
| 138-70 | LONG i SHORT (zrcalno): zatvaranje iznad najvišeg high-a zadnjih 15 svijeća | 685 | +0.17 | 3.6e-03 | 0.155 | 1.27 | 35 % | −48.3 R | +0.15 | +0.39 (145) | 23: +0.12 24: +0.26 25: -0.11 26: +0.43 | +0.09 R (n 1866) |
| 138-456 | LONG: zatvaranje iznad najvišeg high-a zadnjih 16 svijeća i rast zadnjih 23 svijeća veći od 7.22 % | 313 | +0.17 | 5.9e-03 | 0.181 | 1.35 | 47 % | −32.7 R | +0.15 | -0.11 (58) | 23: +0.24 24: +0.29 25: +0.12 26: -0.11 | +0.06 R (n 868) |
| 139-53 | LONG: RSI(5) iznad 65.41 i zatvaranje iznad SMA100; stop 1.74 ATR, cilj 3.0 R, max 20 dana | 616 | +0.17 | 5.7e-03 | 0.214 | 1.27 | 35 % | −55.5 R | +0.14 | +0.04 (92) | 23: +0.23 24: +0.38 25: -0.13 26: +0.04 | +0.00 R (n 1793) |
| 139-849 | LONG: RSI(4) iznad 85.72; stop 2.47 ATR, cilj 2.0 R, max 9 dana | 465 | +0.17 | 4.2e-04 | 0.120 | 1.46 | 46 % | −22.5 R | +0.15 | +0.07 (91) | 23: +0.23 24: +0.33 25: -0.02 26: +0.05 | +0.05 R (n 1174) |
| 139-586 | LONG: RSI(16) iznad 57.25; stop 3.8 ATR, cilj 1.5 R, max 60 dana | 389 | +0.17 | 2.4e-03 | 0.173 | 1.36 | 48 % | −34.4 R | +0.16 | +0.11 (67) | 23: +0.27 24: +0.28 25: -0.12 26: +0.11 | +0.06 R (n 1062) |
| 139-1286 | LONG i SHORT (zrcalno): zatvaranje iznad najvišeg high-a zadnjih 54 svijeća; stop 3.73 ATR, cilj 3.0 R, max 46 dana | 330 | +0.16 | 9.7e-03 | 0.141 | 1.39 | 48 % | −23.2 R | +0.15 | +0.15 (91) | 23: +0.23 24: +0.32 25: -0.06 26: +0.15 | +0.08 R (n 875) |
| 139-1144 | LONG: zatvaranje iznad SMA167; stop 3.72 ATR, cilj 2.0 R, max 32 dana | 441 | +0.15 | 1.9e-03 | 0.143 | 1.40 | 45 % | −24.0 R | +0.14 | -0.09 (59) | 23: +0.21 24: +0.38 25: -0.13 26: -0.09 | -0.01 R (n 1236) |
| 139-691 | LONG i SHORT (zrcalno): EMA22 iznad EMA23 i RSI(3) iznad 77.31; stop 2.64 ATR, cilj 2.0 R, max 45 dana | 700 | +0.15 | 1.0e-03 | 0.105 | 1.30 | 44 % | −39.3 R | +0.14 | +0.20 (163) | 23: +0.16 24: +0.19 25: -0.01 26: +0.26 | +0.06 R (n 2013) |
| 139-7 | LONG: RSI(8) iznad 66.71; stop 3.36 ATR, cilj 1.5 R, max 56 dana | 438 | +0.15 | 3.5e-03 | 0.185 | 1.31 | 47 % | −39.0 R | +0.14 | +0.12 (80) | 23: +0.21 24: +0.21 25: +0.00 26: +0.10 | +0.02 R (n 1212) |
| 139-534 | LONG i SHORT (zrcalno): zatvaranje iznad SMA190 i zatvaranje iznad najvišeg high-a zadnjih 24 svijeća; stop 3.72 ATR, cilj 2.0 R, max 36 dana | 414 | +0.15 | 3.1e-03 | 0.133 | 1.37 | 50 % | −30.5 R | +0.14 | +0.33 (85) | 23: +0.08 24: +0.26 25: -0.10 26: +0.37 | +0.04 R (n 1068) |
| 139-50 | LONG: EMA23 iznad EMA24; stop 2.9 ATR, cilj 1.5 R, max 53 dana | 487 | +0.15 | 2.8e-03 | 0.164 | 1.30 | 47 % | −28.8 R | +0.13 | -0.06 (81) | 23: +0.25 24: +0.22 25: +0.03 26: -0.06 | -0.01 R (n 1530) |
| 138-124 | LONG i SHORT (zrcalno): RSI(13) iznad 58.43 | 845 | +0.15 | 5.0e-03 | 0.159 | 1.23 | 36 % | −58.0 R | +0.13 | +0.32 (186) | 23: +0.17 24: +0.13 25: -0.06 26: +0.38 | +0.07 R (n 2394) |
| 138-150 | LONG i SHORT (zrcalno): zatvaranje iznad najvišeg high-a zadnjih 42 svijeća i rast zadnjih 19 svijeća veći od 16.12 % | 304 | +0.15 | 5.5e-03 | 0.157 | 1.39 | 52 % | −19.6 R | +0.14 | +0.35 (72) | 23: +0.08 24: +0.23 25: -0.13 26: +0.44 | +0.02 R (n 999) |
| 138-586 | LONG: rast zadnjih 37 svijeća veći od 20.78 % i RSI(15) iznad 59.32 | 256 | +0.15 | 7.1e-03 | 0.229 | 1.48 | 45 % | −20.4 R | +0.14 | +0.14 (37) | 23: +0.01 24: +0.50 25: -0.18 26: +0.14 | +0.05 R (n 1074) |
| 139-928 | LONG: zatvaranje iznad SMA43; stop 3.81 ATR, cilj 2.0 R, max 24 dana | 639 | +0.14 | 1.4e-04 | 0.149 | 1.44 | 47 % | −37.9 R | +0.13 | -0.02 (127) | 23: +0.27 24: +0.25 25: -0.03 26: -0.02 | +0.00 R (n 1769) |
| 139-83 | LONG: rast zadnjih 41 svijeća veći od 2.0 %; stop 1.84 ATR, cilj 3.0 R, max 22 dana | 818 | +0.13 | 7.3e-03 | 0.219 | 1.23 | 38 % | −59.3 R | +0.11 | +0.00 (152) | 23: +0.20 24: +0.25 25: -0.07 26: +0.00 | -0.03 R (n 2490) |
| 139-844 | LONG: RSI(20) iznad 58.09 i rast zadnjih 43 svijeća veći od 5.62 %; stop 3.24 ATR, cilj 1.5 R, max 14 dana | 503 | +0.12 | 1.6e-03 | 0.169 | 1.37 | 47 % | −25.0 R | +0.11 | +0.02 (93) | 23: +0.15 24: +0.20 25: +0.02 26: +0.02 | +0.05 R (n 1473) |
| 139-1101 | LONG: zatvaranje iznad SMA44; stop 2.97 ATR, cilj 1.5 R, max 21 dana | 782 | +0.11 | 1.2e-03 | 0.176 | 1.28 | 45 % | −42.1 R | +0.09 | +0.01 (156) | 23: +0.25 24: +0.15 25: -0.07 26: +0.01 | -0.01 R (n 2226) |
| 139-684 | LONG: rast zadnjih 57 svijeća veći od 20.52 %; stop 3.83 ATR, cilj 2.0 R, max 17 dana | 390 | +0.11 | 5.2e-03 | 0.198 | 1.41 | 48 % | −16.1 R | +0.10 | -0.06 (60) | 23: +0.09 24: +0.28 25: -0.03 26: -0.06 | +0.02 R (n 1634) |
| 139-1344 | LONG: zatvaranje iznad SMA183; stop 3.93 ATR, cilj 2.0 R, max 21 dana | 562 | +0.11 | 3.2e-03 | 0.193 | 1.36 | 44 % | −29.6 R | +0.10 | -0.12 (70) | 23: +0.13 24: +0.32 25: -0.10 26: -0.12 | -0.04 R (n 1611) |
| 139-863 | LONG i SHORT (zrcalno): zatvaranje iznad SMA237 i zatvaranje iznad najvišeg high-a zadnjih 80 svijeća; stop 3.63 ATR, cilj 3.0 R, max 7 dana | 350 | +0.10 | 2.7e-03 | 0.126 | 1.51 | 49 % | −11.4 R | +0.09 | +0.06 (98) | 23: +0.05 24: +0.27 25: -0.09 26: +0.11 | +0.04 R (n 883) |
| 139-1278 | LONG i SHORT (zrcalno): rast zadnjih 43 svijeća veći od 2.7 % i zatvaranje iznad SMA49 i RSI(6) iznad 69.27; stop 2.37 ATR, cilj 2.0 R, max 17 dana | 1001 | +0.10 | 1.7e-03 | 0.119 | 1.25 | 45 % | −47.9 R | +0.09 | +0.19 (238) | 23: +0.07 24: +0.11 25: +0.03 26: +0.22 | +0.09 R (n 2664) |
| 139-37 | LONG: EMA45 iznad EMA47 i zatvaranje iznad SMA107 i dan petak; stop 3.79 ATR, cilj 3.0 R, max 14 dana | 453 | +0.10 | 3.9e-03 | 0.189 | 1.43 | 48 % | −21.8 R | +0.09 | -0.10 (61) | 23: +0.10 24: +0.31 25: -0.07 26: -0.10 | +0.01 R (n 1473) |
| 138-68 | LONG i SHORT (zrcalno): zatvaranje iznad najvišeg high-a zadnjih 55 svijeća | 538 | +0.10 | 1.1e-04 | 0.030 | 1.65 | 54 % | −10.9 R | +0.09 | +0.10 (154) | 23: +0.09 24: +0.21 25: -0.05 26: +0.13 | +0.05 R (n 1417) |
| 139-1057 | LONG: EMA6 iznad EMA45; stop 2.55 ATR, cilj 3.0 R, max 10 dana | 1046 | +0.09 | 1.8e-03 | 0.186 | 1.28 | 45 % | −47.3 R | +0.07 | -0.01 (176) | 23: +0.16 24: +0.18 25: -0.07 26: -0.01 | -0.02 R (n 3036) |
| 139-81 | LONG i SHORT (zrcalno): zatvaranje iznad SMA213 i RSI(18) iznad 58.93; stop 2.25 ATR, cilj 2.0 R, max 18 dana | 886 | +0.09 | 1.1e-02 | 0.178 | 1.20 | 46 % | −41.8 R | +0.07 | +0.24 (206) | 23: +0.02 24: +0.11 25: -0.04 26: +0.30 | +0.06 R (n 2199) |
| 139-644 | LONG i SHORT (zrcalno): EMA21 iznad EMA22; stop 3.29 ATR, cilj 3.0 R, max 30 dana | 836 | +0.09 | 1.3e-02 | 0.120 | 1.23 | 47 % | −30.8 R | +0.07 | +0.10 (191) | 23: +0.02 24: +0.15 25: +0.05 26: +0.12 | +0.04 R (n 2369) |
| 138-283 | LONG i SHORT (zrcalno): RSI(9) iznad 71.76 | 823 | +0.08 | 1.1e-02 | 0.204 | 1.22 | 44 % | −41.4 R | +0.07 | +0.13 (204) | 23: +0.10 24: +0.17 25: -0.11 26: +0.15 | +0.02 R (n 2194) |
| 138-387 | LONG: EMA17 iznad EMA33 | 987 | +0.07 | 1.3e-04 | 0.124 | 1.37 | 47 % | −24.8 R | +0.06 | -0.02 (173) | 23: +0.10 24: +0.16 25: -0.02 26: -0.02 | +0.00 R (n 2956) |
| 139-1481 | LONG: zatvaranje iznad SMA150; stop 3.51 ATR, cilj 2.0 R, max 12 dana | 875 | +0.07 | 4.9e-03 | 0.215 | 1.27 | 48 % | −38.1 R | +0.06 | -0.08 (112) | 23: +0.10 24: +0.21 25: -0.09 26: -0.08 | -0.02 R (n 2602) |
| 139-1429 | LONG: EMA21 iznad EMA88; stop 3.08 ATR, cilj 3.0 R, max 10 dana | 945 | +0.07 | 5.6e-03 | 0.229 | 1.27 | 44 % | −44.0 R | +0.05 | -0.14 (120) | 23: +0.09 24: +0.23 25: -0.07 26: -0.14 | -0.02 R (n 2884) |
| 139-1000 | LONG: rast zadnjih 29 svijeća veći od 7.11 %; stop 3.79 ATR, cilj 2.0 R, max 10 dana | 832 | +0.06 | 6.3e-03 | 0.214 | 1.27 | 45 % | −37.0 R | +0.05 | -0.09 (158) | 23: +0.11 24: +0.18 25: -0.05 26: -0.09 | +0.01 R (n 2821) |
| 139-909 | LONG: dan četvrtak i rast zadnjih 22 svijeća veći od 4.85 %; stop 3.87 ATR, cilj 3.0 R, max 5 dana | 990 | +0.04 | 5.3e-03 | 0.239 | 1.29 | 47 % | −33.4 R | +0.03 | -0.03 (183) | 23: +0.06 24: +0.09 25: +0.01 26: -0.03 | +0.02 R (n 3344) |
| 139-80 | LONG i SHORT (zrcalno): RSI(8) iznad 63.03; stop 3.97 ATR, cilj 3.0 R, max 9 dana | 1614 | +0.03 | 8.2e-03 | 0.170 | 1.19 | 47 % | −35.3 R | +0.03 | +0.03 (397) | 23: +0.06 24: +0.07 25: -0.03 26: +0.05 | +0.01 R (n 4524) |
| 139-1173 | LONG: dan četvrtak i EMA28 iznad EMA65; stop 3.03 ATR, cilj 3.0 R, max 4 dana ⚠ ovisi o poravnanju svijeća | 1323 | +0.03 | 6.5e-03 | 0.226 | 1.23 | 46 % | −41.5 R | +0.02 | +0.05 (178) | 23: +0.05 24: +0.10 25: -0.09 26: +0.05 | +0.01 R (n 4208) |

### Kripto (4 sata) — 15 pravila

| # | Pravilo | Test n | Ø R | p | p mjesečno | PF | win | Pad | 2× trošak | 12 mj. | Po godinama (Ø R) | Drugi coinovi |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 147-515 | LONG: RSI(10) iznad 87.74; stop 1.84 ATR, bez cilja, max 60 svijeća (H4) | 137 | +0.91 | 1.3e-03 | 0.057 | 2.33 | 34 % | −17.8 R | +0.85 | +1.31 (28) | 23: +0.02 24: +1.37 25: +1.27 26: +1.39 | — |
| 147-567 | LONG: RSI(11) iznad 78.07 i EMA13 iznad EMA146; stop 3.98 ATR, bez cilja, max 40 svijeća (H4) | 493 | +0.35 | 8.9e-07 | 0.024 | 1.84 | 50 % | −29.2 R | +0.32 | +0.21 (96) | 23: +0.38 24: +0.47 25: +0.24 26: +0.23 | — |
| 147-57 | LONG: zatvaranje iznad SMA198 i RSI(16) iznad 61.41 i zatvaranje iznad najvišeg high-a zadnjih 22 svijeća; stop 2.55 ATR, bez cilja, max 56 svijeća (H4) | 1052 | +0.33 | 2.9e-05 | 0.081 | 1.50 | 33 % | −79.8 R | +0.29 | +0.13 (222) | 23: +0.25 24: +0.67 25: +0.19 26: +0.17 | — |
| 147-95 | LONG i SHORT (zrcalno): RSI(18) iznad 73.05; stop 2.28 ATR, bez cilja, max 50 svijeća (H4) | 774 | +0.32 | 4.9e-04 | 0.080 | 1.49 | 33 % | −73.7 R | +0.27 | +0.38 (166) | 23: +0.42 24: +0.39 25: +0.01 26: +0.47 | — |
| 147-387 | LONG: RSI(20) iznad 73.99; stop 1.82 ATR, cilj 3.0 R, max 41 svijeća (H4) | 442 | +0.29 | 4.7e-04 | 0.071 | 1.43 | 36 % | −27.9 R | +0.23 | +0.47 (84) | 23: +0.09 24: +0.24 25: +0.48 26: +0.49 | — |
| 147-538 | LONG: RSI(13) iznad 74.49; stop 2.04 ATR, bez cilja, max 20 svijeća (H4) | 793 | +0.23 | 7.6e-04 | 0.079 | 1.38 | 39 % | −47.6 R | +0.17 | +0.20 (158) | 23: +0.11 24: +0.27 25: +0.31 26: +0.26 | — |
| 147-49 | LONG: EMA38 iznad EMA88 i zatvaranje iznad SMA34 i RSI(21) iznad 70.52; stop 3.76 ATR, cilj 3.0 R, max 14 svijeća (H4) | 565 | +0.18 | 1.4e-05 | 0.026 | 1.65 | 49 % | −15.0 R | +0.15 | +0.11 (103) | 23: +0.07 24: +0.29 25: +0.20 26: +0.13 | — |
| 147-416 | LONG: RSI(13) iznad 73.58; stop 2.91 ATR, cilj 2.0 R, max 39 svijeća (H4) | 941 | +0.14 | 4.3e-04 | 0.116 | 1.27 | 44 % | −57.5 R | +0.11 | -0.01 (202) | 23: +0.07 24: +0.30 25: +0.15 26: +0.03 | — |
| 147-490 | SHORT (zrcalno od): RSI(2) iznad 82.63 i zatvaranje iznad SMA221 i volatilnost (ATR %) ispod 30. percentila zadnjih 148 svijeća; stop 2.59 ATR, bez cilja, max 57 svijeća (H4) | 1065 | +0.13 | 8.8e-03 | 0.141 | 1.21 | 37 % | −75.3 R | +0.08 | +0.22 (310) | 23: +0.14 24: -0.02 25: +0.15 26: +0.25 | — |
| 147-59 | SHORT (zrcalno od): zatvaranje iznad najvišeg high-a zadnjih 85 svijeća; stop 2.29 ATR, cilj 2.0 R, max 52 svijeća (H4) | 815 | +0.13 | 3.4e-03 | 0.112 | 1.23 | 43 % | −47.8 R | +0.09 | +0.22 (265) | 23: +0.07 24: +0.12 25: +0.05 26: +0.25 | — |
| 147-83 | LONG i SHORT (zrcalno): RSI(17) iznad 72.78; stop 2.09 ATR, cilj 3.0 R, max 31 svijeća (H4) | 1187 | +0.10 | 1.1e-02 | 0.145 | 1.17 | 36 % | −50.8 R | +0.06 | +0.15 (268) | 23: +0.12 24: +0.15 25: -0.05 26: +0.21 | — |
| 147-171 | LONG: zatvaranje iznad SMA177; stop 2.75 ATR, cilj 3.0 R, max 44 svijeća (H4) | 2266 | +0.07 | 8.0e-03 | 0.226 | 1.13 | 39 % | −124.2 R | +0.03 | -0.00 (476) | 23: +0.17 24: +0.11 25: -0.06 26: +0.02 | — |
| 147-143 | LONG: dan petak i zatvaranje iznad SMA94 i zatvaranje iznad najvišeg high-a zadnjih 12 svijeća; stop 3.11 ATR, cilj 3.0 R, max 4 svijeća (H4) | 691 | +0.07 | 3.4e-04 | 0.060 | 1.45 | 52 % | −13.9 R | +0.04 | +0.10 (141) | 23: +0.08 24: +0.06 25: +0.04 26: +0.11 | — |
| 147-84 | LONG i SHORT (zrcalno): RSI(17) iznad 60.26; stop 3.65 ATR, cilj 3.0 R, max 34 svijeća (H4) | 3518 | +0.05 | 4.8e-03 | 0.167 | 1.12 | 44 % | −97.0 R | +0.02 | -0.04 (884) | 23: +0.08 24: +0.14 25: -0.02 26: -0.01 | — |
| 147-98 | LONG i SHORT (zrcalno): zatvaranje iznad SMA236; stop 3.15 ATR, cilj 3.0 R, max 40 svijeća (H4) | 4117 | +0.05 | 5.8e-03 | 0.143 | 1.10 | 43 % | −141.4 R | +0.02 | +0.14 (962) | 23: +0.04 24: -0.01 25: +0.03 26: +0.15 | — |

### Kripto, novi svemir coinova (4 sata) — 1 pravila

| # | Pravilo | Test n | Ø R | p | p mjesečno | PF | win | Pad | 2× trošak | 12 mj. | Po godinama (Ø R) | Drugi coinovi |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 162-418 | LONG i SHORT (zrcalno): dan četvrtak i zatvaranje iznad najvišeg high-a zadnjih 13 svijeća i volatilnost (ATR %) ispod 21. percentila zadnjih 141 svijeća; stop 3.78 ATR, cilj 2.0 R, max 10 svijeća (H4) ⚠ samo četvrtkom; ostali dani i prije 2023 ≈ 0 — moguć prolazni režim | 1286 | +0.15 | 6.5e-18 | 0.000 | 1.92 | 58 % | −31.4 R | +0.12 | +0.12 (276) | 23: +0.12 24: +0.15 25: +0.17 26: +0.16 | — |

## 3. Kako izabrati (prijedlog, ne savjet)

1. **Raznolikost prije broja:** jedno kripto trend pravilo + jedno zlatno + jedna indeksna (RSI(2) ili prodaja puta)
   daju više od pet kripto trend pravila, jer se kripto pravila preklapaju (isti dani, isti coinovi).
2. Biraj iz kratke liste najrobusnijih (svaka godina > 0, 2× trošak > 0, zadnjih 12 mj. > 0).
3. Gledaj **pad**, ne samo Ø R: pravilo s +1,0 R i padom −45 R je teže izdržati od +0,3 R s padom −15 R.
4. Prati papirnato dok forward test ne skupi ≥ 30 tradeova (ekran Noćni lov, stupac „Papirnato“).

## 4. Što NIJE prošlo noćas

- **Forex: ništa.** ≈ 24 100 nasumičnih pravila (dnevno 1990–2026, tjedno, H4, H1, valute u razvoju, uz VIX/carry/
  dionice) + desetci objavljenih strategija (carry, momentum, vrijednost, fiksing, sezonalnost, COT …): nijedno ne
  drži izvan uzorka nakon troškova. Pošteno: na dostupnim besplatnim podacima forex nema pravilo koje bih preporučio.
- Indeksi kroz nasumični lov (dnevno, tjedno, s indeksom volatilnosti, kreditnim rasponom, nagibom krivulje): 0.
  Za indekse vrijede samo posebni testovi iz dijela 1 (RSI(2), VRP, prodaja puta).
- Nakon noći (krugovi 164–167): forex kros-parovi 0 / 3 000; zlatna pravila na EUR/USD 0 / 3; RSI(2) na 8
  međunarodnih indeksa 0 / 8 (DE, GB, KR blizu, ali ne prolaze); opcije s ograničenim rizikom (put spread, iron
  condor, strangle) 0 / 3 — zaštita pojede premiju.
- Krugovi 168–175 (19 500 + 9 000 nasumičnih pravila i 4 ciljana testa): forex s naftom/prinosima/VIX-om/BTC-om 0,
  forex H4 još 3 000 0, satna sezonalnost EUR/USD (manja od troška) 0, indeksi s naftom/prinosom 0 / 3 000, US
  sektori 0 / 1 500, parovi indeksa (statistička arbitraža) 0 / 9, zlato s GVZ/realnim prinosom/VIX/NASDAQ/BTC 0;
  RSI(2) na US sektorima informativno 2 / 9 (zdravstvo, industrija). Jedini novi prolaz: zlato 175-1963.
- Kripto H4 na 87 novih coinova (krugovi 162–163): 1 / 1 500 (samo 162-418, gore); ostalih 1 499 nema ni p mjesečno
  < 0,05. Zlato H4 i forex H4, još 3 000 + 3 000 pravila (krug 157): 0.
- Kripto na 87 NOVIH coinova (krug 156) s presudom po mjesečnom zbroju R: 0 / 1 500 (trend pozitivan u 121 / 140
  slučajeva, ali mjesečno nije dokazan) — podupire obitelj trend pravila, ali ne dodaje nova.
- Kripto uz BTC kao vanjski signal (krug 155, 161 formalni prolaz): **odbačeno** — jedan BTC signal otvara 14
  tradeova istog dana, pa je p po tradeu napuhan; na mjesečnoj razini 0 / 161 prolazi BH. Zlato uz EUR i forex uz
  zlato (krug 155): 0. Zlato dnevno (PAXG, krug 153): premalo podataka, 0. BTC/ETH 1h (krug 154): 0.
- Tjedan isteka opcija (krug 149), prodaja puta na zlatu/EUR (krug 146), tjedni TSMOM na altcoinima (krug 136): pad.

Informativno, nije financijski savjet. NEPOTVRĐENO.
