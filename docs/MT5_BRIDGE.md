# MT5 most — demo račun, samo čitanje

SmartTrade **ne šalje naloge** i ne spaja se na brokera radi trgovanja. Most samo čita M1 svijeće i spread s
**MT5 DEMO** računa (npr. OANDA, IC Markets, Pepperstone, Exness) na tvom Windows računalu i šalje ih serveru.

Svrha:
- **chart, signali, BIAS i SMT koriste cijene tvog brokera** za simbole koje most šalje (EURUSD, GBPUSD, USDJPY,
  AUDUSD, NZDUSD, USDCAD, USDCHF, XAUUSD, XAGUSD, USOIL, US500, US100, US30, DE40, UK100, JP225) — tako indeksi
  više nisu DEMO. Ako most stane (nema nove svijeće 3 h radnim danom), aplikacija se sama vrati na sljedeći izvor
  (Twelve Data / OANDA / DEMO);
- usporedba stvarnog spreada brokera s troškom koji koriste backtestovi (`engine/costs.py`).

Zaštite:
- Most koristi samo funkcije za čitanje (`initialize`, `account_info`, `symbols_get`, `symbol_select`, `symbol_info`,
  `symbol_info_tick`, `copy_rates_range`, `shutdown`). Test `backend/tests/test_mt5_bridge.py` pada ako se doda bilo
  što drugo.
- Ako terminal nije prijavljen na DEMO račun, most se odmah zaustavlja; server odbija podatke koji nisu s demo računa.
- Zaporka MT5 računa nije potrebna mostu i ne ide nigdje (terminal mora već biti prijavljen).
- Server prima podatke samo uz tajni token (`MT5_INGEST_TOKEN`).

## Postavljanje (Windows, aplikacija u Dockeru na istom računalu)

1. **MetaTrader 5** — instaliraj MT5 i prijavi se na svoj **demo** račun (npr. OANDA demo: u MT5 *File → Login to
   Trade Account*, server s "Demo" u imenu). U *Market Watch* desni klik → *Show All*.
2. **Token** — u mapi SmartTrade generiraj tajni niz:
   ```bash
   python -c "import secrets; print(secrets.token_urlsafe(32))"
   ```
   Upiši ga u `.env` kao `MT5_INGEST_TOKEN=<niz>` i ponovno pokreni: `docker compose up -d --force-recreate api worker`.
3. **Python** — instaliraj Python 3.11+ (python.org, označi *Add to PATH*), pa:
   ```bash
   py -m pip install MetaTrader5 requests
   ```
4. **Postavke mosta** — u mapi `scripts` kopiraj `mt5_bridge.env.example` u `mt5_bridge.env` i upiši isti token.
   `MT5_SYMBOLS=auto` sam nađe nazive simbola kod brokera (npr. `SPX500` → US500), a `MT5_SERVER_UTC_OFFSET=auto`
   sam izračuna vremensku zonu servera (i ljetno/zimsko vrijeme). Ako auto ne nađe neki simbol, upiši ga ručno:
   `MT5_SYMBOLS=EURUSD=EURUSD.pro,US500=SPX500`.
5. **Pokreni** (MT5 mora biti otvoren i prijavljen):
   ```bash
   py scripts\mt5_bridge.py
   ```
   Prvo pošalje zadnjih 180 dana M1 svijeća (može trajati nekoliko minuta), zatim svake minute nove. Prozor ostavi
   otvoren; zaustavljanje: Ctrl+C.

Rezultat se vidi na ekranu **Zdravlje sustava → MT5 demo podaci**: broj svijeća, zadnja svijeća, medijan i p90
spreada zadnjih 30 dana i omjer prema spreadu iz backtesta (omjer > 1 = backtest je bio preoptimističan).

Napomena: spread iz M1 svijeća je spread koji MT5 zapisuje uz svijeću (u bodovima), ne svaki tick; za vijesti i
otvaranje tržišta stvarni spread može biti veći (zato se prikazuje i p90). Informativno, nije financijski savjet.
