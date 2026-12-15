# SmartTrade

Mobilna web aplikacija (PWA) za praćenje tržišta, push obavijesti i trading signale — završni rad, FESB.
**Informativno, nije financijski savjet.** Aplikacija nikad ne šalje naloge.

## Pokretanje u 5 koraka
1. Instaliraj Docker (s Compose pluginom) i kloniraj repo: `git clone … && cd SmartTrade`
2. `cp .env.example .env` i postavi barem `API_TOKEN` (npr. `python3 -c "import secrets;print(secrets.token_urlsafe(32))"`).
   Ključevi izvora su opcionalni — bez njih aplikacija radi s oznakom **DEMO PODACI**.
3. `make up` — diže db (TimescaleDB), redis, api, worker i web.
4. Otvori <http://localhost:8080>, idi na ⚙︎ Postavke i upiši token.
5. (opcionalno) `bash scripts/demo.sh` napuni primjer portfelja i jednom pokrene sve poslove.

Push na telefonu: `make vapid`, HTTPS adresa i instalacija na početni zaslon — vidi `docs/BLOCKERS.md` (B2).

## Razvoj
```bash
cd backend && uv venv -p 3.12 .venv && uv pip install -p .venv -e ".[dev]"
```
```bash
make test        # pytest + ESLint + tsc + vitest
```
```bash
make lint        # ruff, ruff format, mypy, eslint, tsc
```
Backtest laboratorij: `cd backend && .venv/bin/python -m lab.run --help` (vidi `docs/EXPERIMENTS.md`).

## Dokumentacija
- `docs/README_ZA_MARKA.md` — sažetak za povratak (počni ovdje)
- `docs/ARCHITECTURE.md` · `docs/DECISIONS.md` · `docs/PROGRESS.md` · `docs/BLOCKERS.md`
- `docs/EXPERIMENTS.md` (predregistracija) · `docs/STRATEGY_REPORT.md` (rezultat traženja strategije)

## Računi i DEMO za posjetitelje
- Bez prijave stranica prikazuje **DEMO** snimku (`frontend/public/demo/snapshot.json`): sintetičke cijene iz DEMO
  načina, bez live izvora, admin podataka i baze znanja. Gost ništa ne šalje serveru.
- Snimku ponovno izradi s `bash scripts/demo_snapshot/make_snapshot.sh` (backend u DEMO načinu, bez mreže, privremena baza).
- Prijava e-mailom i lozinkom (`/prijava`); `ALLOW_SIGNUP=false` u `.env` gasi otvaranje računa.

## MT5 most (demo, samo čitanje)
- `scripts/mt5_bridge.py` na Windows računalu čita M1 svijeće i spread s MT5 **demo** računa i šalje ih serveru
  (`POST /api/mt5/ingest`, token `MT5_INGEST_TOKEN`). Bez naloga; most staje ako račun nije demo. Ekran Zdravlje
  sustava prikazuje spread brokera naspram troška iz backtesta. Upute: `docs/MT5_BRIDGE.md`.

## Krug 59 — funding carry BTC/ETH na Deribitu: prolazi (ekran /carry)

Delta-neutralno (coin spot + short perpetual iste vrijednosti), zarada je funding, ne smjer cijene. Pravilo fiksirano
prije testa: otvori kad je funding zadnjih 7 dana > 10 % godišnje, zatvori kad je zadnja 3 dana < 0. Backtest
2019–2026 s troškovima: ~6 % godišnje, najgori mjesec −0,4 %, 5/6 godina u plusu; 2025.–2026. ispod nerizične kamate.
Servis `app/services/funding_carry.py` svaki dan u 00:19 UTC šalje signal i vodi papirnato praćenje — nikad nalog.
Krugovi 58 (claude-trader bot s GitHuba) i 60 (kripto momentum iz JF 2022) nisu prošli. Informativno, nije financijski savjet.

## Krug 51 — kripto dnevni trend bez pristranosti preživljavanja: prolazi
- `backend/lab/survivor51.py`: svih 715 Binance USDT parova (192 ugašena), svaki dan top 50 po prometu, 2018–2026.
  n = 2734, Ø +0,098 R, p = 0,00004, 7/9 godina pozitivno; plato parametara i suprotno pravilo prolaze. 2024. je bila
  loša (−0,22 R/trade). Papirnato praćenje (`crypto_trend`) sada svaki dan koristi isti svemir top 50.

## Krug 52 — svi jednoznačni botovi iz freqtrade-strategies
- `backend/lab/freqtrade52.py`: 20 strategija iz službenog freqtrade repozitorija, pravila ručno prepisana, BTC/ETH
  2023-02 → 2026-11, trošak 0,24 % po round-tripu. **Ishod: 0 od 20 prolazi.** Botovi s ≥ 20 tradeova mjesečno su
  svi negativni nakon troškova, iako neki imaju win rate 75–93 %. Detalji u `docs/EXPERIMENTS.md`.

## Dvadeset sedma runda — EMA + VWAP s videa (krug 46) i order flow (krug 44)
- **Krug 46 (EMA + VWAP cross, M3)**: BTC i ETH 2023–2026, ~45 000 tradeova. **Ne prolazi**: test Ø −3,8 R po tradeu
  nakon troškova. Stop na fitilju je ~0,09 %, a trošak 0,18 %, pa svaki trade plati ~2 R. Bez troškova +0,18 R —
  nedostižno u praksi. Rezultat je na ekranu Donchian (panel „Video EMA+VWAP“).
- **Krug 44 (order flow)**: `lab/orderflow44.py`, ekran „Order flow istraživanje“ (`/orderflow`), model E uživo
  papirnato svake minute (`orderflow_e`, bez pusha, bez naloga). **Ishod: 0 od 9 modela prolazi** (OOS svi
  negativni nakon troškova; bez troškova oko nule). Detalji u `docs/EXPERIMENTS.md`.
