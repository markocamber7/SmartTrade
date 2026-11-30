# Blokade (što Marko mora napraviti)

Ništa od ovoga ne zaustavlja rad — aplikacija radi u DEMO načinu bez ključeva.

## B1 — mreža razvojnog okruženja
U okruženju u kojem je aplikacija razvijana dopušteni su samo registri paketa. Stvarni izvori (Binance, Twelve Data,
OANDA, Finnhub, RSS feedovi, Forex Factory kalendar) nisu se mogli provjeriti uživo. Adapteri su napisani prema
službenoj dokumentaciji i pokriveni testovima s mock odgovorima. **Što napraviti:** pokreni `make up` na svom računalu
i otvori `/api/sources` (ili ekran Postavke) — vidi se status svakog izvora.

## B0 — push na GitHub odbijen (403)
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
