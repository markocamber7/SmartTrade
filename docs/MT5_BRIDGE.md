# MT5 most — demo račun, samo čitanje

SmartTrade **ne šalje naloge** i ne spaja se na brokera radi trgovanja. Most samo čita M1 svijeće i spread s
**MT5 DEMO** računa (npr. Exness) na tvom Windows računalu i šalje ih serveru. Svrha: usporediti stvarni spread
brokera s troškom koji koriste backtestovi (`engine/costs.py`) i kasnije ponoviti FX/indeksne testove na brokerovim
podacima.

Zaštite:
- Most koristi samo funkcije za čitanje (`initialize`, `account_info`, `symbol_select`, `symbol_info`,
  `copy_rates_range`, `shutdown`). Test `backend/tests/test_mt5_bridge.py` pada ako se doda bilo što drugo.
- Ako terminal nije prijavljen na DEMO račun, most se odmah zaustavlja; server odbija podatke koji nisu s demo računa.
- Zaporka MT5 računa nije potrebna mostu i ne ide nigdje (terminal mora već biti prijavljen).
- Server prima podatke samo uz tajni token (`MT5_INGEST_TOKEN`), i to samo za EURUSD, GBPUSD, USDJPY, XAUUSD, USOIL,
  US500 i US100.

## Postavljanje

1. **Server** — u `.env` dodaj dugi nasumični token i ponovno pokreni:
   ```bash
   python3 -c "import secrets; print(secrets.token_urlsafe(32))"
   ```
   ```bash
   docker compose up -d --build
   ```
   (`MT5_INGEST_TOKEN=<taj niz>` u `.env`; token ne ide u repozitorij ni u chat.)
2. **Windows računalo** — instaliraj Python 3.11+ i MetaTrader 5, prijavi se na **demo** račun.
3. Kopiraj `scripts/mt5_bridge.py` u neku mapu i pokraj njega napravi `mt5_bridge.env`:
   ```
   SMARTTRADE_URL=https://tvoj-server
   MT5_INGEST_TOKEN=<isti niz kao na serveru>
   MT5_SYMBOLS=EURUSD=EURUSDm,GBPUSD=GBPUSDm,XAUUSD=XAUUSDm,US500=US500m,US100=USTECm
   MT5_SERVER_UTC_OFFSET=0
   MT5_BACKFILL_DAYS=90
   ```
   Desno od `=` je naziv simbola kod tvog brokera (vidi Market Watch u MT5; Exness često dodaje `m` ili koristi
   `USTEC` za Nasdaq 100). `MT5_SERVER_UTC_OFFSET` je razlika vremena servera brokera i UTC-a u satima.
4. Pokreni:
   ```bash
   py -m pip install MetaTrader5 requests
   ```
   ```bash
   py mt5_bridge.py
   ```
   Prvo pošalje zadnjih 90 dana, zatim svake minute nove svijeće. Zaustavljanje: Ctrl+C.

Rezultat se vidi na ekranu **Zdravlje sustava → MT5 demo podaci**: broj svijeća, zadnja svijeća, medijan i p90
spreada zadnjih 30 dana i omjer prema spreadu iz backtesta (omjer > 1 = backtest je bio preoptimističan).

Napomena: spread iz M1 svijeća je spread koji MT5 zapisuje uz svijeću (u bodovima), ne svaki tick; za vijesti i
otvaranje tržišta stvarni spread može biti veći (zato se prikazuje i p90). Informativno, nije financijski savjet.
