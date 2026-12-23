# SmartTrade: ključevi i izvori podataka (sve na jednom mjestu)

Ključeve upisuješ **samo u `.env`** (u mapi `SmartTrade`), nikad u `.env.example`, chat ili GitHub. Nakon svake promjene:

```bash
docker compose up -d --force-recreate api worker
```

Provjera: u aplikaciji **Postavke → Izvori podataka · status** (radi / greška / nema ključa / čeka prvo čitanje).

## Što radi BEZ ijednog ključa

| Izvor | Što daje | Za što |
|---|---|---|
| Binance (javni podaci) | stvarne cijene 44 kripta | kripto, kripto dnevni trend, Time Machine |
| CoinGecko | kapitalizacija, likvidnost, ponuda | **kripto fundamenti** |
| CFTC COT | pozicije špekulanata (tjedno) | **EUR, GBP, JPY, zlato, srebro, S&P 500, Nasdaq, Dow, BTC, ETH** |
| FRED (javni CSV) | prinosi SAD (2 g.), realni prinosi 10 g., indeks dolara | **makro** za valute, zlato, indekse, dionice |
| RSS središnjih banaka | Fed, ECB, Bank of England | vijesti |
| ForexFactory kalendar | makro događaji tjedna | kalendar, upozorenja prije vijesti |
| House Clerk | objave trgovanja članova Kongresa | Puls tržišta → Kongres |
| HistData (u repou) | EURUSD/GBPUSD M1 2022–2025 | backtest, chart „HistData“ |

## Ključevi (svi imaju besplatnu razinu)

| Ključ u `.env` | Gdje ga dobiti | Što otključava | Cijena |
|---|---|---|---|
| `OANDA_API_KEY` (+ `OANDA_ACCOUNT_ENV=practice`) | oanda.com → otvori **demo (practice)** račun → My Account → Manage API Access → Generate | **stvarne cijene forexa, zlata, srebra i indeksa** (US500, US100, US30, DE40, UK100), signali strategije (EURUSD/GBPUSD), forward test FX | besplatno (demo račun) |
| `TWELVEDATA_API_KEY` | twelvedata.com → Sign up → API key | **stvarne cijene dionica i ETF-ova** (i rezerva za FX/zlato) — potrebno da Prilike za dionice/ETF šalju push | besplatno: 800 poziva/dan, 8/min |
| `FINNHUB_API_KEY` | finnhub.io → Get free API key | **fundamenti dionica** (P/E, rast prihoda, marža, ROE, dug) i **vijesti o tvrtkama** | besplatno: 60 poziva/min |
| `SEC_USER_AGENT` | ne treba registracija: upiši `Ime Prezime tvoj@email.com` | **SEC izvještaji** (zadnji kvartal: prihod g/g, marža, EPS, dug/kapital) za američke dionice | besplatno (SEC traži da se predstaviš) |
| `FRED_API_KEY` *(opcionalno)* | fredaccount.stlouisfed.org → My Account → API Keys | pouzdanije čitanje makro serija (službeni API); bez njega se koristi javni CSV | besplatno |
| `COINGECKO_API_KEY` *(opcionalno)* | coingecko.com → Developers → Demo API | veći limit za kripto fundamente | besplatno |
| `VAPID_PUBLIC_KEY`, `VAPID_PRIVATE_KEY`, `VAPID_SUBJECT` | generiraš sam: `docker compose exec api python -m app.gen_vapid` | **push obavijesti** | besplatno |
| `ANTHROPIC_API_KEY` *(opcionalno)* | console.anthropic.com | Claude sažeci (Ulaganja, Bik/medvjed) — bez ključa ide deterministički tekst | **plaća se po potrošnji**; dnevni limit `AI_DAILY_TOKEN_BUDGET` |
| `ENABLE_OPENBB=true` + `OPENBB_PROVIDER` *(napredno)* | treba `pip install openbb` u backend slici | dodatni izvor cijena dionica/ETF-ova | ovisi o provideru |

`FMP_API_KEY` i `NEWSAPI_API_KEY` trenutačno se **ne koriste**.

**Twelve Data „nestaje“ preko dana?** Besplatni paket ima 800 poziva na dan (dan po UTC-u, novi kreće u 01:00 zimi / 02:00 ljeti).
Aplikacija broji pozive: pozadinsko osvježavanje svih dionica smije potrošiti najviše 60 %, ostatak se čuva za signale i
otvorene chartove, a kod 780 poziva staje sama. Koliko je potrošeno danas vidiš u **Sustav → Pouzdanost podataka →
Izvori → CIJENE** („Twelve Data danas 312/800 poziva“). Ključ ostaje u `.env`; nakon izmjene `.env` pokreni
`docker compose up -d` (samo `restart` ne čita `.env` ponovno).

## Pokrivenost po vrsti imovine (kad su upisani OANDA, Twelve Data, Finnhub i SEC)

| Imovina | Cijene | Fundamenti | Makro | COT | Vijesti |
|---|---|---|---|---|---|
| Forex (EURUSD, GBPUSD) | OANDA | — | FRED (prinosi SAD) | CFTC | RSS (Fed/ECB/BoE), kalendar |
| Zlato / srebro | OANDA | — | FRED (realni prinosi, dolar) | CFTC | RSS, kalendar |
| Indeksi (US500, US100, US30, DE40, UK100) | OANDA | — | FRED | CFTC (SAD indeksi) | RSS, kalendar |
| Dionice | Twelve Data | Finnhub + SEC | FRED | — | Finnhub (tvrtke) |
| ETF-ovi | Twelve Data | — (TER nije spojen) | FRED | CFTC za SPY/VOO/QQQ/GLD/SLV | Finnhub |
| Kripto | Binance | CoinGecko | FRED | CFTC (BTC, ETH) | RSS |

## Što još nije pokriveno (pošteno)
- COT nema za DAX ni FTSE (nisu na američkim burzama), ni za altcoine.
- TER i vrednovanje ETF-ova nemaju besplatan pouzdan izvor.
- Transakcije unutar PDF-ova Kongresa se ne čitaju (samo popis objava).
- Push na mobitel traži HTTPS adresu (Cloudflare Tunnel ili server).

*Informativno, nije financijski savjet. Aplikacija nikad ne izvršava naloge.*
