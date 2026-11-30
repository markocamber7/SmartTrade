# Izvještaj o traženju strategije

*Generirano: 2026-11-30 15:06 UTC, `python -m lab.report write`. Predregistracija: `docs/EXPERIMENTS.md`.*

## Sažetak

**Nijedna strategija nije prošla predregistrirani protokol.** Od 422 isprobanih konfiguracija (3 kruga), **0** je ispunilo osnovni kriterij (pozitivan prosjek R nakon troškova na oba instrumenta u train i validaciji, n ≥ 30), a **0** ga je ispunilo i nakon Benjamini–Hochberg korekcije. To je legitiman, negativan rezultat: uz konzervativne troškove i bez gledanja u test godinu, nijedna od testiranih ICT/SMC ideja ni vlastitih prijedloga nema dokazivo pozitivnu očekivanu vrijednost na EURUSD/GBPUSD 2022–2024.

Aplikacija zato isporučuje Markovu ICT strategiju s oznakom **NEPOTVRĐENO** i uz svaki signal prikazuje njenu backtest statistiku (pravilo 3.3).

## Postav

| | |
|---|---|
| Podaci | HistData M1 bid, EURUSD i GBPUSD, 2022–2025, EST→UTC |
| Podjela | train 2022–2023 · validacija 2024 · test 2025 (otvoren jednom: 2026-11-30T15:05 UTC) |
| Troškovi | EURUSD 1,2 + 0,3 pipa; GBPUSD 1,6 + 0,4 pipa (spread + slippage po market/stop izvršenju) |
| Konfiguracija | krug 1: 302, krug 2: 80, krug 3: 40 — ukupno 422 |
| Kriterij | n ≥ 30 i Ø R > 0 u svakoj ćeliji (2 instrumenta × train/val) + BH-FDR q = 0,05 |

## Kontrola lažnih otkrića (random walk)

Isti postupak na random walku (stvarna vremenska mreža, stvarna volatilnost po minuti u tjednu, 32 pod-koraka):

| Skup | Konfiguracija | Prolaz osnovnog kriterija (naivno) | Prolaz nakon BH-FDR |
|---|---|---|---|
| Random walk, bez troškova | 422 | 27 | 0 |
| Random walk, s troškovima | 422 | 1 | 0 |
| **Stvarni podaci** | 422 | 0 | 0 |

Bez korekcije bi na čistom šumu (bez troškova) "pobijedilo" 27 konfiguracija (6.4 %) — to je stopa lažnih otkrića naivnog pristupa. FDR korekcija ih svodi na 0, što znači da laboratorij ne proizvodi lažne pobjednike iznad očekivanog.

Napomena o diskretizaciji: s grubim generatorom (4 pod-koraka po minuti) zero-cost random walk je davao +0,01…+0,04 R jer se stop izvršava točno na razini dok diskretni put "preskoči" razinu. Kontrolirani test (`tests/test_null_drift.py`): +0,0375 R (5,7 SE) s 4 pod-koraka naspram +0,008 R (1,2 SE) sa 64. U stvarnim podacima isti efekt pokriva modelirani slippage.

## Najbolje konfiguracije na train + validaciji

Rangirano po donjoj granici 95 % intervala pouzdanosti prosjeka R (spojeno, oba instrumenta).

| # | Konfiguracija | n | Win | Ø R | 95 % CI | Max DD (R) | p | p (BH) | ćelije > 0 |
|---|---|---|---|---|---|---|---|---|---|
| 1 | `tsmom(be=False, exit=time, hold=3, lookback=20, stop_atr=5.0)` | 506 | 0.51 | +0.007 | [-0.01, +0.03] | 2.6 | 0.248 | 1.00 | 3/4 |
| 2 | `tsmom(be=False, exit=time, hold=3, lookback=60, stop_atr=5.0)` | 480 | 0.48 | +0.005 | [-0.01, +0.02] | 4.5 | 0.310 | 1.00 | 2/4 |
| 3 | `tsmom(be=False, exit=time, hold=1, lookback=10)` | 1522 | 0.49 | -0.004 | [-0.02, +0.01] | 9.0 | 0.698 | 1.00 | 1/4 |
| 4 | `tsmom(be=False, exit=time, hold=5, lookback=60, stop_atr=5.0)` | 288 | 0.50 | +0.013 | [-0.02, +0.05] | 4.0 | 0.230 | 1.00 | 3/4 |
| 5 | `tsmom(be=False, exit=time, hold=3, lookback=10)` | 506 | 0.53 | +0.024 | [-0.02, +0.07] | 5.5 | 0.164 | 1.00 | 3/4 |
| 6 | `tsmom(be=False, exit=time, hold=1, lookback=20)` | 1520 | 0.47 | -0.010 | [-0.03, +0.01] | 16.8 | 0.880 | 1.00 | 1/4 |
| 7 | `tsmom(be=False, exit=time, hold=3, lookback=20)` | 506 | 0.51 | +0.018 | [-0.03, +0.06] | 6.1 | 0.230 | 1.00 | 3/4 |
| 8 | `tsmom(be=False, exit=time, hold=5, lookback=20, stop_atr=5.0)` | 304 | 0.48 | +0.004 | [-0.03, +0.04] | 3.0 | 0.414 | 1.00 | 2/4 |
| 9 | `tsmom(be=False, exit=time, hold=1, lookback=5)` | 1522 | 0.47 | -0.015 | [-0.03, +0.00] | 27.3 | 0.965 | 1.00 | 0/4 |
| 10 | `tsmom(be=False, exit=time, hold=3, lookback=60)` | 480 | 0.48 | +0.009 | [-0.04, +0.06] | 11.0 | 0.352 | 1.00 | 2/4 |
| 11 | `daily_mr(be=False, exit=time, filter=none, hold=2)` | 471 | 0.50 | -0.003 | [-0.04, +0.04] | 7.6 | 0.566 | 1.00 | 2/4 |
| 12 | `tsmom(be=False, exit=time, hold=2, lookback=20)` | 760 | 0.46 | -0.011 | [-0.04, +0.02] | 9.5 | 0.731 | 1.00 | 2/4 |
| 13 | `tsmom(be=False, exit=time, hold=5, lookback=10)` | 304 | 0.54 | +0.032 | [-0.05, +0.11] | 7.4 | 0.215 | 1.00 | 2/4 |
| 14 | `tsmom(be=False, exit=time, hold=3, lookback=40)` | 492 | 0.48 | -0.006 | [-0.05, +0.04] | 20.7 | 0.589 | 1.00 | 2/4 |
| 15 | `tsmom(be=False, exit=time, hold=2, lookback=10)` | 760 | 0.46 | -0.021 | [-0.05, +0.01] | 18.2 | 0.887 | 1.00 | 1/4 |

### Po obiteljima (train + val, nakon troškova)

| Obitelj | Konfiguracija | Najbolji Ø R | Medijan Ø R |
|---|---|---|---|
| ma_cross | 10 | +0.324 | +0.062 |
| tsmom | 22 | +0.032 | -0.005 |
| donchian | 26 | +0.200 | -0.018 |
| daily_mr | 4 | -0.003 | -0.022 |
| pdhl_sweep | 40 | +0.176 | -0.074 |
| asia_dir | 4 | -0.011 | -0.109 |
| orb | 16 | -0.096 | -0.125 |
| nr7 | 19 | +0.133 | -0.128 |
| asia_breakout | 6 | -0.046 | -0.131 |
| asia_sweep | 32 | -0.078 | -0.151 |
| sweep_cisd | 48 | -0.010 | -0.154 |
| bollinger | 16 | -0.059 | -0.158 |
| silver_bullet | 16 | -0.079 | -0.169 |
| ict_combo | 51 | +0.002 | -0.191 |
| fvg_trend | 52 | -0.040 | -0.202 |
| crt | 24 | -0.062 | -0.243 |
| smt_sweep | 16 | -0.045 | -0.274 |
| turtle_soup | 16 | -0.143 | -0.297 |

## Markove pretpostavke (provjera, ne vjerovanje)

Uparene usporedbe konfiguracija koje se razlikuju samo u jednoj osi (train + val, Ø R spojeno):

| Pretpostavka | Ø razlika R | Parova | Udio parova gdje pomaže |
|---|---|---|---|
| Ulaz samo 09–16 Zagreb (vs. cijeli dan) | +0.014 | 86 | 60 % |
| Cilj = najbliža likvidnost RR≥2 (vs. fiksni RR 2) | +0.005 | 134 | 46 % |
| Break-even na 1R (vs. bez) | +0.007 | 155 | 65 % |
| Parcijalni TP 50 % na 1R (vs. bez) | -0.003 | 14 | 43 % |
| Min. FVG zona 0,5×ATR (vs. bez minimuma) | +0.101 | 4 | 100 % |
| Ulaz M15 (vs. M5) | +0.096 | 96 | 93 % |
| Limit ulaz na CISD razini (vs. market) | +0.024 | 11 | 64 % |

**`ICT_USER`** (`ict_combo(be=False, exit=liq, htf=H1, session=zg, tf=M5)`) na train + val: n = 309, win 0.23, Ø R -0.316, 95 % CI [-0.50, -0.13].

| Ćelija | n | Win | Ø R | Max DD |
|---|---|---|---|---|
| EURUSD/train | 107 | 0.26 | -0.221 | 27.4 |
| EURUSD/val | 53 | 0.09 | -0.877 | 46.5 |
| GBPUSD/train | 90 | 0.27 | -0.105 | 26.9 |
| GBPUSD/val | 59 | 0.22 | -0.307 | 29.1 |

### Bruto (bez troškova) — koliko troškovi "pojedu"

Deskriptivno, ne koristi se za odabir: iste konfiguracije na istim train+val podacima bez spreada i slippagea.

| Konfiguracija | n | Ø R bruto | 95 % CI |
|---|---|---|---|
| `ict_combo(be=False, exit=liq, htf=H1, session=zg, tf=M5)` | 321 | -0.133 | [-0.31, +0.06] |
| `tsmom(be=False, exit=time, hold=3, lookback=20, stop_atr=5.0)` | 506 | +0.012 | [-0.01, +0.03] |
| `tsmom(be=False, exit=time, hold=3, lookback=60, stop_atr=5.0)` | 480 | +0.010 | [-0.01, +0.03] |

## Test godina 2025 (otvorena jednom)

Način: **deskriptivno** — descriptive: no configuration passed train+validation; ICT_USER (shipped as NEPOTVRDJENO) + 2 best by lower bootstrap CI

| Konfiguracija | Instrument | n | Win | Ø R | 95 % CI | Max DD | Prolaz |
|---|---|---|---|---|---|---|---|
| `ict_combo(be=False, exit=liq, htf=H1, session=zg, tf=M5)` | EURUSD | 62 | 0.32 | -0.027 | [-0.43, +0.39] | 11.2 | |
| `ict_combo(be=False, exit=liq, htf=H1, session=zg, tf=M5)` | GBPUSD | 58 | 0.28 | -0.305 | [-0.66, +0.08] | 18.6 | |
| ↳ spojeno | oba | 120 | 0.30 | -0.161 | [-0.43, +0.13] | 28.8 | NE (p = 0.867) |
| `tsmom(be=False, exit=time, hold=3, lookback=20, stop_atr=5.0)` | EURUSD | 86 | 0.45 | +0.021 | [-0.03, +0.07] | 0.9 | |
| `tsmom(be=False, exit=time, hold=3, lookback=20, stop_atr=5.0)` | GBPUSD | 86 | 0.51 | -0.001 | [-0.05, +0.04] | 1.6 | |
| ↳ spojeno | oba | 172 | 0.48 | +0.010 | [-0.02, +0.04] | 1.6 | NE (p = 0.277) |
| `tsmom(be=False, exit=time, hold=3, lookback=60, stop_atr=5.0)` | EURUSD | 86 | 0.42 | -0.021 | [-0.07, +0.03] | 2.3 | |
| `tsmom(be=False, exit=time, hold=3, lookback=60, stop_atr=5.0)` | GBPUSD | 86 | 0.43 | -0.031 | [-0.08, +0.02] | 3.3 | |
| ↳ spojeno | oba | 172 | 0.42 | -0.026 | [-0.06, +0.01] | 5.0 | NE (p = 0.939) |

## Zaključak

1. **Nijedna od 422 predregistrirane konfiguracije nije prošla protokol.** Nijedna nije imala pozitivan prosjek R
   nakon troškova istovremeno na EURUSD i GBPUSD, u train (2022–2023) i u validaciji (2024). Nakon korekcije za
   broj pokušaja (BH-FDR) nema ni jednog kandidata. Test godina 2025 zato je otvorena samo deskriptivno i potvrđuje
   sliku: nijedna od tri konfiguracije nije pozitivna sa značajnošću.
2. **Markova ICT strategija** (H1 FVG zona u trendu → M5 sweep → CISD, 09–16 Zagreb, cilj najbliži swing s RR ≥ 2)
   gubi: −0,32 R po tradeu na train+val (n = 309) i −0,16 R na testu 2025 (n = 120). I **bez troškova** je
   negativna (−0,13 R na train+val), dakle problem nije samo trošak nego pravila nemaju prednost u ovim podacima.
3. **Što od Markovih pretpostavki pomaže** (uparene usporedbe na train+val, nisu dovoljne za profit):
   ulaz na M15 umjesto M5 je u prosjeku +0,10 R bolji (93 % parova) jer troškovi manje teže na većem stopu;
   prozor 09–16 po Zagrebu +0,01 R (60 % parova); break-even +0,01 R; cilj na najbližoj likvidnosti umjesto fiksnog
   RR 2 i parcijalni TP ≈ 0. Nijedna od tih promjena ne pretvara negativan rezultat u pozitivan.
4. **Najbliže nuli** su jednostavni trend/momentum pristupi na dnevnim svijećama (`tsmom`): ≈ +0,01 R na train+val
   i +0,01 R na testu. To je statistički neodvojivo od nule i ekonomski beznačajno.
5. **Kontrola lažnih otkrića radi kako treba.** Na čistom šumu bez troškova naivni kriterij proglasi 27 od 422
   konfiguracije (6,4 %) "pobjednicima", a FDR ih svede na 0. Bez protokola bismo lako "našli" strategiju koja ne
   postoji.
6. **Posljedica za aplikaciju** (pravilo 3.3): Trading modul isporučuje Markovu ICT strategiju s oznakom
   **NEPOTVRĐENO** i uz svaki signal prikazuje ovu backtest statistiku (train, val i test, s troškovima).
   Ništa u aplikaciji ne obećava zaradu.
7. **Što bi bio pošten sljedeći korak** (izvan proračuna ovog rada): više nekoreliranih instrumenata (USDJPY,
   XAUUSD, indeks), duža povijest (10+ godina) i stvarni spread iz tick podataka, pa **novi** predregistrirani krug
   na **novoj** test godini. Ova test godina je potrošena i više se ne smije koristiti za odabir.

## Ograničenja

- Samo dva, jako korelirana instrumenta (EURUSD, GBPUSD); USDJPY, zlato i indeks nisu bili dostupni (BLOCKERS B3). Kriterij "više instrumenata" je zato ispunjen minimalno.
- 4 godine podataka; validacija i test su po jedna godina (~30–90 tradeova po ćeliji za mnoge strategije), pa je snaga testa za male rubove (< 0,1 R) ograničena.
- HistData je bid bez stvarnog spreada; spread/slippage su modelirani konstantno (u vijestima je stvarni spread veći, što bi rezultate dodatno pogoršalo).
- ICT pojmovi nemaju jedinstvenu definiciju; testirane su eksplicitne, razumne definicije iz `EXPERIMENTS.md`. Drugačija definicija je nova hipoteza i treba novi, predregistrirani test na novim podacima.
