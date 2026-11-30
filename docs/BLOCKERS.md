# Blokade (što Marko mora napraviti)

Ništa od ovoga ne zaustavlja rad — aplikacija radi u DEMO načinu bez ključeva.

## B1 — mreža razvojnog okruženja
U okruženju u kojem je aplikacija razvijana dopušteni su samo registri paketa. Stvarni izvori (Binance, Twelve Data,
OANDA, Finnhub, RSS feedovi, Forex Factory kalendar) nisu se mogli provjeriti uživo. Adapteri su napisani prema
službenoj dokumentaciji i pokriveni testovima s mock odgovorima. **Što napraviti:** pokreni `make up` na svom računalu
i otvori `/api/sources` (ili ekran Postavke) — vidi se status svakog izvora.
