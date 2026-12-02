# SmartTrade: koraci za Claude Code (redizajn)

## Što je u paketu (SmartTrade_redizajn_paket.zip, mapa docs/design/)
- PROMPT_REDIZAJN_ZA_CLAUDE_CODE.md: glavni zadatak (izgled, ekrani, pravila)
- SmartTrade_prompt_BEZ_MENE.md: stari glavni prompt (logika, backtest, rizik)
- ref_video.mp4, ref1-3.png (tvoji screenshotovi), ref4-6.png (stopirani kadrovi videa), ref7_grok_desk.png (raspored za Signale)
- D1 Pregled, D2 Laboratorij, D3 Krivulje: prototipi u stilu videa
- F4_Instrument_HUD.dc.html: Tržišta, detalj instrumenta
- G_signali_desk.html: Signali (hub + kartice + radar + log)
- E1-E4 .dc.html: samo raspored i sadržaj
- A, B, C .html: mobilni prikazi (push i brzi pregled)

## Koraci
1. Raspakiraj zip u korijen repozitorija SmartTrade (nastane docs/design/).
2. U terminalu: git add docs/design && git commit -m "Dizajn reference" && git push
3. Otvori Claude Code u repozitoriju i zalijepi:

   Pročitaj docs/design/PROMPT_REDIZAJN_ZA_CLAUDE_CODE.md i napravi sve prema njemu. Prvo otvori slike ref1 do ref7 i prototipe D1, D2, D3, F4 i G. Radi redoslijedom iz odjeljka 6 i na kraju napiši docs/design/PROVJERA.md.

4. Pusti ga da radi do kraja. Ne mijenjaj mu zadatak usred posla, osim ako izgled očito odstupa.
5. Kad završi, pokreni aplikaciju (npr. npm run dev) i usporedi svaki ekran s prototipom.
6. Pošalji meni: PROVJERA.md, screenshotove ekrana i ispis testova. Ja provjerim izgled i točnost izračuna rizika.

## Provjera da je dobro
- Izgled: tamna tema, jantar detalji, mono mikro-oznake, kugla i hub s česticama kao u prototipima.
- Klik na par/ETF/dionicu otvara detalj (rizik, razlozi, fundamenti, vijesti).
- Signali: hub, kartice, ljestvica, radar, log.
- Chart radi i crta, bez izmišljenih brojki (demo je označen).
- Testovi za lot, stop i dnevne limite prolaze.
- Nigdje nema izvršavanja naloga ni Telegrama.
