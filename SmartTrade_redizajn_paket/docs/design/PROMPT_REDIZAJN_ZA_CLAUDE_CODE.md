# ZADATAK: Redizajn SmartTrade aplikacije u stil iz referentnog videa + ekran "Tržišta" (detalj instrumenta)

Ovo je dodatak postojećem `SmartTrade_prompt_BEZ_MENE.md` (odjeljci 8 i 8b). Ako se išta kosi, vrijedi ovaj dokument za IZGLED, a stari prompt za logiku, backtest i pravila rizika. Ne mijenjaj backtest, pravila rizika ni integritet testova.

## 0. Što korisnik želi (njegovim riječima)
- Aplikacija mora izgledati kao u videu `ref_video.mp4` i slikama `ref1` do `ref6` (tamna "kontrolna soba": mono mikro-oznake, tanki okviri, kugla od točkica, tok laboratorija, krivulje kapitala IS/OOS).
- Desktop-first (laptop/monitor). Mobitel samo za push obavijesti i brzi pregled signala.
- U aplikaciji mora biti sve na jednom mjestu: **signali, vijesti, fundamenti, tehnika**.
- **Kad korisnik klikne bilo koji par, valutu, ETF, dionicu ili sirovinu, otvara se detalj** s: koliki je rizik uložiti, zašto, kako, najnovije vijesti i sve ostalo (odjeljak 3).
- Chart unutar aplikacije za analizu (odjeljak 4).
- Aplikacija samo šalje signale i push, nikad ne izvršava naloge.

## 1. Referentni materijal (u `docs/design/`)
| Datoteka | Za što |
|---|---|
| `ref_video.mp4`, `ref1.png` do `ref3.png` | Original: izgled koji ciljamo |
| `ref4_pregled_kugla.png` | Pregled: gornja traka, ticker, KPI traka, kugla izvora |
| `ref5_laboratorij_tok.png` | Laboratorij: stanice toka + desni detalj stanice |
| `ref6_krivulje_kapitala.png` | Krivulje kapitala IS/OOS, legenda, tooltip |
| `D1_desktop_pregled.html`, `D2_desktop_laboratorij.html`, `D3_desktop_krivulje.html` | Gotovi prototipi u tom stilu: **preuzmi izgled odavde** |
| `F4_Instrument_HUD.dc.html` | Prototip ekrana Tržišta/detalj instrumenta (raspored i sadržaj) |
| `E1_Pregled`, `E2_Chart`, `E3_Ulaganja`, `E4_Instrument` (`.dc.html`) | SAMO raspored i sadržaj (što ide gdje). Njihov "čisti moderni" izgled NE koristi, vizualni jezik je ispod |
| `G_signali_desk.html`, `ref7_grok_desk.png` | Signal Desk: izgled i raspored ekrana Signali |
| `A_trading_signal.html`, `B_izvori.html`, `C_analiza_instrumenta.html` | Mobilni prikazi za push i brzi pregled |

Otvori slike i HTML-ove prije kodiranja. Kodiraj prema slikama, ne prema opisu.

## 2. Vizualni jezik (obavezno)
**Boje (tokeni u jednom `tokens.css`):**
- Pozadina `#090B0E`, paneli `#0D1014`, okviri `#1A1F26`, hover `#12161B`
- Tekst `#E9ECEF`, prigušeni `#8A93A1`, sekundarni `#B4BCC8`
- Naglasak jantar `#E9A94A` (aktivno, odabrano, oznake sekcija), zelena `#6EE7A0` (dobro/long/prošlo), crvena `#FB7185` (loše/short/pad), plava `#4F8FD6` (informacija)
- Bez gradijenata po pozadini, bez velikih sjena. Dubina samo kroz tanke okvire. Glow samo na kugli i aktivnoj stanici.

**Tipografija:** Inter (naslovi i tekst), JetBrains Mono (brojke, mikro-oznake, tablice, ticker). Sve brojke `font-variant-numeric: tabular-nums`.

**Komponente:**
- Panel: radijus 4px, okvir 1px, zaglavlje u obliku `▪ NASLOV · podnaslov` (mono, 11px, uppercase, razmak slova .12em, kvadratić jantar).
- Gornja traka (36px): lijevo logo `SMARTTRADE // MARKET`, statusni čipovi (npr. `● IZVORI 12/12`, `● PAPIRNATO 21/30`), desno sat i broj odluka na čekanju.
- Ticker ispod trake: tekući redak vijesti i događaja s vremenom i vrstom (`VIJEST`, `KALENDAR`, `SIGNAL`), s `● LIVE` oznakom lijevo.
- Lijeva navigacija (232px): grupe `PREGLED / MARKET / LAB / NOVAC / SUSTAV` s mikro-naslovima, aktivna stavka s jantar lijevom crtom.
- KPI traka: veliki mono brojevi, ispod sitni opis, mini progress traka gdje ima smisla.
- Tablice: gusti retci 40–46px, mono brojke, bez zebra pozadine.
- Pomak i animacija: kugla i protok čestica, puls na aktivnoj stanici. Poštuj `prefers-reduced-motion`.

**Gustoća:** onako kako je u videu (puno informacija), ali uredno poravnato na mrežu od 8px. Ništa se ne smije preklapati ni rezati.

## 3. Ekrani (desktop 1440 širina; mora raditi i od 1280)
1. **Pregled** (iz ref4 / D1): KPI traka (aktivni signali, dnevni rizik od 2% limita, papirnato trgovanje x od 30 dana, status strategije `NEPOTVRĐENO` dok backtest ne prođe), pa aktivni signal s mini chartom, pa **kugla izvora** (lijevo ulazni izvori s brojačima i sparklineima: vijesti, FRED, COT, kalendar, ECB/Fed; desno izlazi: signali, upozorenja, fundamentalni rezultati) s animiranim česticama, pa "Kontekst tržišta" (W/D/H4/H1 strelice + fundamentalni rezultat po instrumentu).
2. **Tržišta** (novi, F4/E4): lijevo popis s pretragom i karticama Valute / ETF / Dionice / Sirovine (oznake `signal`, `pazi`). Desno detalj odabranog instrumenta:
   - Zaglavlje: ime, cijena, promjena, vrijeme ažuriranja, gumbi `Otvori chart`, `Obavijesti me`.
   - **Sažetak u jednoj rečenici** (zelen/jantar/crven ovisno o situaciji).
   - **Rizik ulaganja:** razina (nizak/srednji/visok) na skali, rizik po poziciji u % i iznosu (1% zadano, 0,5% kad je protiv višeg TF-a ili protiv fundamenta), stop u pipsima, veličina pozicije, omjer R:R, iskorišteni dnevni limit.
   - **Zašto je rizik takav:** 3–5 razloga s obojenim točkama (sukob timeframeova, nadolazeća vijest visokog utjecaja, fundamenti za/protiv, kvaliteta cilja).
   - **Bias i tehnika:** W / D / H4 / H1 smjer prema najbližoj likvidnosti (PDH/PDL, PWH/PWL, DOL), FVG zona, na kojem TF-u je ulaz (M15 kad je narativ na H4, M5 kad je na H1).
   - **Fundamenti (mikro i makro):** ključni pokazatelji po vrsti imovine, rezultat -2 do +2, i **upozorenje "PROTIV FUNDAMENTALA"** kad se tehnika i fundamenti ne slažu (samo upozorenje, ne blokira).
   - **Najnovije vijesti za taj instrument:** vrijeme, naslov, izvor, oznaka utjecaja (za / protiv / neutralno), poveznica na izvor. Sažetak piše Claude API uz navedene izvore.
   - Isti ekran za valute, ETF-ove, dionice i sirovine; polja se prilagode vrsti imovine (npr. ETF: TER, vrednovanje, trošak; valuta: kamatne stope, COT; dionica: izvještaji, marža, dug).
3. **Chart** (E2): vidi odjeljak 4.
4. **Signali / Signal Desk** (`G_signali_desk.html` je OBAVEZNA referenca za izgled i raspored; korisnik je tražio ovaj raspored u temi videa: tamna, žuti/jantar detalji):
   - **Središnji čvor + 12 modula** (hub-and-spoke s animiranim česticama po linijama): BIAS W/D, LIKVIDNOST, FVG H4, SWEEP+CISD, SMT, ČUVAR RIZIKA, FUNDAMENTI, MAKRO, COT, VIJESTI, KALENDAR, SIZER. U sredini odluka (LONG/SHORT/NEMA) za odabrani instrument. Aktivni modul jantar, upozorenje žuto. Klik na modul otvara njegov detalj.
   - **Red kartica instrumenata** (5 vidljivih, klizi): ime, cijena, promjena, mini svijeće 15 min, oznaka (`SIGNAL LONG`, `ČEKA ZONU`, `PAZI`, `NEMA SETUPA`, `PRAĆENJE`), R:R. Odabrana kartica jantar okvir sa slabim glowom. Klik na karticu mijenja čvor, ljestvicu, radar i log, a gumb vodi na detalj instrumenta (Tržišta).
   - **Donji red:** `LIKVIDNOST · LJESTVICA` (PWH, PDH, FVG, cijena, PDL, PWL), `KONFLUENCIJA · RADAR` (W, D, H4, H1, fundamenti, vijesti, rizik, kalendar, COT; crveno gdje ide protiv), `tail -f signali.log` (živi log signala, upozorenja, vijesti s bojama po vrsti).
   - Gore desno papirnati račun. Referenca ideje je screenshot "Grok Bot Meme Desk" (`ref7_grok_desk.png`): kopiraj RASPORED, ne njegov svijetli izgled ni sadržaj (kripto, meme, whale), samo temu videa.
5. **Ulaganja** (E3): kandidati za dugoročno, tablica s ocjenom i desni panel `zašto je visoko / na što paziti / makro kontekst`.
6. **Laboratorij** (ref5 / D2): stanice toka (Podaci, Detektori, Red čekanja, Motor, Provjera, Kontrola, Knjiga strategija) s desnim detaljem stanice.
7. **Krivulje kapitala** (ref6 / D3): IS lijevo, OOS desno, filteri `Boja po ishodu`, `Bez troškova`, tooltip, legenda.
8. **Portfelj i dnevnik:** dnevnik trgovina, rizik, dnevni/tjedni limit, pauza nakon 3 gubitka, papirnato trgovanje.
9. **Postavke:** izvori, ključevi, push, račun (veličina za izračun rizika).

## 4. Chart za analizu
- TradingView **Lightweight Charts** (uključi njihovu atribuciju kako licenca traži).
- Alatna traka: instrument, timeframe (M5, M15, H1, H4, D, W), prekidači slojeva (`FVG zone`, `Likvidnost`, `Sweep i CISD`, `Sesije`, `Signali`).
- Lijeva traka alata za crtanje: pokazivač, linija, horizontalna linija, zona (pravokutnik), mjerenje, bilješka. Crteži se spremaju po instrumentu.
- Oznake na chartu: PDH/PDL/PWH/PWL isprekidane jantar, FVG zelena/crvena prozirna zona, `C1`, `S` (sweep), `C` (CISD), linije ulaz/stop/cilj.
- Desno: bias po TF-u, fundamentalni rezultat, kartica "Provjeri setup" (`Klopi` / `Ne klopi` + bilješka) za učenje.
- `Replay` (pomicanje unatrag po svijećama) i `Otvori u TradingViewu`.
- Podaci: isti izvor kao backtest (HistData M1 agregiran) za povijest, živi izvor prema odluci iz glavnog prompta. Ako živi izvor nije spojen, jasno prikaži `DEMO PODACI`.

## 5. Pravila koja se ne smiju prekršiti
- Aplikacija **ne izvršava naloge** i nema Telegrama. Samo push (Web Push/PWA) i unutar aplikacije.
- Dok backtest nije prošao protokol, sve što dolazi iz strategije nosi oznaku `NEPOTVRĐENO`. Rezultat backtesta se prikazuje pošteno, uključujući negativan. Ne ukrašavati.
- Demo podaci moraju biti vidljivo označeni (`DEMO`). Nikad ne prikazuj izmišljene brojke kao stvarne.
- Izračun rizika i veličine pozicije mora biti deterministički kod s testovima (jedinični testovi za lot, stop, limite), ne tekst modela.
- Vijesti i fundamenti uvijek s izvorom i vremenom. Claude sažetak ne smije izmišljati: ako nema izvora, piše `nema podataka`.
- Ovo nije financijski savjet. Staviti sitnu napomenu u podnožje ekrana Tržišta i Ulaganja.

## 6. Redoslijed rada i provjera
1. Postavi `tokens.css`, fontove, ljusku (gornja traka, ticker, navigacija).
2. Pregled s kuglom (preuzmi iz D1 i B), pa Laboratorij i Krivulje (D2, D3).
3. Tržišta (popis + detalj, F4) povezana na stvarne podatke i izračun rizika.
4. Chart (odjeljak 4).
5. Signali, Ulaganja, Portfelj, Postavke.
6. Za svaki ekran: screenshot u 1440x900 i 1280x800, usporedi s referentnom slikom i ispravi razlike. Pokreni testove. Napiši u `docs/design/PROVJERA.md` što je usporedeno i što odstupa.
Kad je gotovo: sažetak što je napravljeno, što je još demo, i kako pokrenuti.
