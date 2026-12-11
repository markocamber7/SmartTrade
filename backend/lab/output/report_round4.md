## Krug 4 — Markova strategija v2 (iz intervjua, nakon završetka traženja)

Pravila (EXPERIMENTS.md, Krug 4): najnoviji FVG na W/D/H4/H1 u smjeru SMA50 trenda → cijena uđe u zonu → na M5/M15 sweep + SMT (EURUSD↔GBPUSD) + CISD → limit na CISD razini, SL iza sweepa, TP najbliža HTF likvidnost s RR ≥ 2, 09–16 Zagreb, držanje preko noći. Simulacija uz **1 % rizika po tradeu** (složeno), s troškovima.

⚠️ 2025 je već bila otvorena u krugu 3, pa stupac 2025 **nije čisti test** izvan uzorka.

| Konfiguracija | Razdoblje | n | Win | Planirani RR | Ø dobitak | Ø gubitak | Ø R | 95 % CI | Račun (1 %) | Max DD |
|---|---|---|---|---|---|---|---|---|---|---|
| `(be=False, exit=htf_liq, session=zg, tf=M5, zones=all)` | 2022–23 | 242 | 19.8 % | 1 : 4.57 | +4.10 R | -1.06 R | -0.035 | [-0.33, +0.29] | -14.1 % | 35.2 % |
| `(be=False, exit=htf_liq, session=zg, tf=M5, zones=all)` | 2024 | 115 | 16.5 % | 1 : 4.90 | +4.17 R | -1.05 R | -0.187 | [-0.55, +0.21] | -21.3 % | 35.0 % |
| `(be=False, exit=htf_liq, session=zg, tf=M5, zones=all)` | 2025 (viđena) | 127 | 17.3 % | 1 : 4.93 | +3.79 R | -1.15 R | -0.294 | [-0.70, +0.12] | -33.4 % | 40.4 % |
| `(be=False, exit=htf_liq, session=zg, tf=M5, zones=all)` | **sve** | 484 | 18.4 % | 1 : 4.74 | +4.04 R | -1.08 R | -0.139 | [-0.34, +0.07] | -55.0 % | 58.6 % |
| | bruto (bez troškova), sve | | | | | | +0.006 | | | |
| `(be=False, exit=htf_liq, session=zg, tf=M5, zones=h4h1)` | 2022–23 | 194 | 18.6 % | 1 : 4.15 | +3.46 R | -1.06 R | -0.223 | [-0.48, +0.05] | -37.2 % | 45.2 % |
| `(be=False, exit=htf_liq, session=zg, tf=M5, zones=h4h1)` | 2024 | 89 | 15.7 % | 1 : 4.72 | +3.98 R | -1.05 R | -0.258 | [-0.65, +0.19] | -21.9 % | 32.5 % |
| `(be=False, exit=htf_liq, session=zg, tf=M5, zones=h4h1)` | 2025 (viđena) | 100 | 18.0 % | 1 : 4.71 | +3.21 R | -1.04 R | -0.280 | [-0.59, +0.07] | -25.5 % | 34.2 % |
| `(be=False, exit=htf_liq, session=zg, tf=M5, zones=h4h1)` | **sve** | 383 | 17.8 % | 1 : 4.43 | +3.50 R | -1.05 R | -0.246 | [-0.43, -0.05] | -63.5 % | 64.2 % |
| | bruto (bez troškova), sve | | | | | | -0.115 | | | |
| `(be=False, exit=htf_liq, session=zg, tf=M15, zones=all)` | 2022–23 | 146 | 21.9 % | 1 : 3.88 | +3.13 R | -1.03 R | -0.115 | [-0.40, +0.19] | -17.3 % | 25.5 % |
| `(be=False, exit=htf_liq, session=zg, tf=M15, zones=all)` | 2024 | 63 | 19.0 % | 1 : 3.98 | +3.15 R | -1.04 R | -0.237 | [-0.63, +0.19] | -14.6 % | 16.9 % |
| `(be=False, exit=htf_liq, session=zg, tf=M15, zones=all)` | 2025 (viđena) | 73 | 23.3 % | 1 : 3.60 | +2.56 R | -1.03 R | -0.194 | [-0.54, +0.18] | -14.0 % | 20.6 % |
| `(be=False, exit=htf_liq, session=zg, tf=M15, zones=all)` | **sve** | 282 | 21.6 % | 1 : 3.83 | +2.98 R | -1.03 R | -0.163 | [-0.35, +0.04] | -39.3 % | 45.2 % |
| | bruto (bez troškova), sve | | | | | | -0.028 | | | |
| `(be=False, exit=htf_liq, session=zg, tf=M15, zones=h4h1)` | 2022–23 | 118 | 24.6 % | 1 : 3.88 | +3.03 R | -1.03 R | -0.030 | [-0.35, +0.32] | -5.3 % | 18.1 % |
| `(be=False, exit=htf_liq, session=zg, tf=M15, zones=h4h1)` | 2024 | 45 | 13.3 % | 1 : 4.02 | +3.10 R | -1.04 R | -0.486 | [-0.86, -0.02] | -20.0 % | 22.7 % |
| `(be=False, exit=htf_liq, session=zg, tf=M15, zones=h4h1)` | 2025 (viđena) | 63 | 23.8 % | 1 : 3.49 | +2.51 R | -1.03 R | -0.189 | [-0.54, +0.19] | -11.9 % | 19.5 % |
| `(be=False, exit=htf_liq, session=zg, tf=M15, zones=h4h1)` | **sve** | 226 | 22.1 % | 1 : 3.80 | +2.88 R | -1.03 R | -0.165 | [-0.38, +0.06] | -33.3 % | 40.4 % |
| | bruto (bez troškova), sve | | | | | | -0.021 | | | |

Zaključak kruga 4: nijedna od 4 varijante nije pozitivna ni u train ni u validaciji na oba para (0 prolaza, kumulativno 426 konfiguracija). Varijanta M5 sa svim zonama je **bruto na nuli** (+0,006 R) — najbliže od svih testiranih ICT pravila — ali s win rateom ~18 % uz RR ~1 : 4,7 troškovi (≈ 0,15 R po tradeu) je guraju u minus. Aplikacija od sada isporučuje ovu verziju kao **NEPOTVRĐENO**.
