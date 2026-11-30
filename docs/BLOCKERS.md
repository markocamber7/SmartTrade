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
