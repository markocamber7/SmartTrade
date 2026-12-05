# Blokade (što Marko mora napraviti)

Ništa od ovoga ne zaustavlja rad — aplikacija radi u DEMO načinu bez ključeva.

## B1 — mreža razvojnog okruženja
U okruženju u kojem je aplikacija razvijana dopušteni su samo registri paketa. Stvarni izvori (Binance, Twelve Data,
OANDA, Finnhub, RSS feedovi, Forex Factory kalendar) nisu se mogli provjeriti uživo. Adapteri su napisani prema
službenoj dokumentaciji i pokriveni testovima s mock odgovorima. **Što napraviti:** pokreni `make up` na svom računalu
i otvori `/api/sources` (ili ekran Postavke) — vidi se status svakog izvora.

## B0 — push na GitHub odbijen (403) — ✅ RIJEŠENO (Claude GitHub App instaliran, grana pushana)
`git push` vraća: *"Claude doesn't have GitHub access to markocamber7/SmartTrade for your organization"*.
Sav rad je commitan lokalno na grani `claude/exciting-lovelace-ecv40i` i push se ponovo pokušava nakon svake faze.
**Što napraviti:**
1. Instaliraj Claude GitHub App na repo: https://github.com/apps/claude/installations/select_target
   (odaberi račun `markocamber7` → *Only select repositories* → `SmartTrade`).
2. Ili ponovo poveži GitHub u claude.ai → Settings → Connectors (GitHub).
3. Nakon toga pokreni sesiju ponovo / zatraži push grane i otvaranje pull requesta prema `main`.

## B2 — push na telefon (Web Push)
Ne mogu poslati push na tvoj telefon iz ovog okruženja. **Koraci:**
1. `make vapid` → kopiraj `VAPID_PUBLIC_KEY` i `VAPID_PRIVATE_KEY` u `.env` (privatni ključ nikad u git), postavi
   `VAPID_SUBJECT=mailto:tvoj@email`.
2. Aplikacija mora biti na **HTTPS** adresi da bi push radio na telefonu (localhost radi samo na računalu). Najlakše:
   `cloudflared tunnel --url http://localhost:8080` (besplatno) ili deploy na VPS s Caddyjem. Dodaj tu adresu u `CORS_ORIGINS`.
3. Na iPhoneu (iOS 16.4+): otvori adresu u Safariju → Dijeli → *Dodaj na početni zaslon* → otvori s početnog zaslona.
   Na Androidu: Chrome → *Instaliraj aplikaciju*.
4. U aplikaciji: Pregled → ⚙︎ Postavke → upiši token → *Uključi na ovom uređaju* → *Pošalji test*.

## B3 — više instrumenata za backtest (nije blokiralo M4, ali ograničava zaključak)
U repou su samo EURUSD i GBPUSD (jako korelirani). Za jači test trebaju HistData ASCII M1 ZIP-ovi istog formata
(2022–2025, ili duže) za: **USDJPY, XAUUSD, SPXUSD (ili NSXUSD), EURJPY**. Preuzimanje: histdata.com →
*Download Free Forex Data* → *ASCII* → *1-Minute Bar Quotes* → odaberi par i godinu (stranica traži klik po datoteci;
automatsko preuzimanje nisam radio jer ne želim zaobilaziti njihovu stranicu). Stavi datoteke u `data/histdata/`
s originalnim imenom (npr. `HISTDATA_COM_ASCII_USDJPY_M12022.zip`). Napomena: **test godina 2025 je potrošena** —
novi krug traženja treba novu, nikad gledanu test godinu (npr. 2026 kad bude dostupna).

## B4 — DXY za SMT (čeka 4 para s HistData)
Sintetički DXY (ICE formula) treba M1 za USDJPY, USDCAD, USDSEK, USDCHF (2022–2025) uz postojeće EURUSD/GBPUSD.
Cloud nema pristup histdata.com — preuzimanje je ručno: histdata.com → Download → Generic ASCII ili MetaTrader → M1
→ par → godina. ZIP-ove bez raspakiravanja u `data/histdata/`. Do tada replay piše „nema podataka“ s popisom.

## Alati iz videa (2026-12-02)
- House Clerk (PTR indeks) i SEC EDGAR su u razvojnom okruženju vraćali 403 (mrežna politika); kod je testiran s lažnim
  HTTP odgovorima. Kod tebe: Kongres radi bez ključa; SEC traži `SEC_USER_AGENT="Ime email"` u `.env`.
- OpenBB nije instaliran u slici (velika ovisnost). Za uključivanje: `pip install openbb` u backend slici, `ENABLE_OPENBB=true`,
  `OPENBB_PROVIDER` (fmp/polygon/tiingo traže vlastite ključeve; `yfinance` koristi neslužbeni Yahoo API — provjeri uvjete).
- Transakcije unutar PTR PDF-ova se ne čitaju (samo popis objava s poveznicom).
