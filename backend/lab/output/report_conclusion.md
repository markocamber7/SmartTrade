1. **Nijedna od 426 konfiguracija (422 predregistrirane u 3 kruga + 4 iz Markovog intervjua) nije prošla protokol.** Nijedna nije imala pozitivan prosjek R
   nakon troškova istovremeno na EURUSD i GBPUSD, u train (2022–2023) i u validaciji (2024). Nakon korekcije za
   broj pokušaja (BH-FDR) nema ni jednog kandidata. Test godina 2025 zato je otvorena samo deskriptivno i potvrđuje
   sliku: nijedna od tri konfiguracije nije pozitivna sa značajnošću.
2. **Markova ICT strategija** (H1 FVG zona u trendu → M5 sweep → CISD, 09–16 Zagreb, cilj najbliži swing s RR ≥ 2)
   gubi: −0,32 R po tradeu na train+val (n = 309) i −0,16 R na testu 2025 (n = 120). I **bez troškova** je
   negativna (−0,13 R na train+val), dakle problem nije samo trošak nego pravila nemaju prednost u ovim podacima.
3. **Što od Markovih pretpostavki pomaže** (uparene usporedbe na train+val, nisu dovoljne za profit):
   ulaz na M15 umjesto M5 je u prosjeku +0,10 R bolji (93 % parova) jer troškovi manje teže na većem stopu;
   prozor 09–16 po Zagrebu +0,01 R (60 % parova); break-even +0,01 R; cilj na najbližoj likvidnosti umjesto fiksnog
   RR 2 i parcijalni TP ≈ 0. Nijedna od tih promjena ne pretvara negativan rezultat u pozitivan.
4. **Najbliže nuli** su jednostavni trend/momentum pristupi na dnevnim svijećama (`tsmom`): ≈ +0,01 R na train+val
   i +0,01 R na testu. To je statistički neodvojivo od nule i ekonomski beznačajno.
5. **Kontrola lažnih otkrića radi kako treba.** Na čistom šumu bez troškova naivni kriterij proglasi 27 od 422
   konfiguracije (6,4 %) "pobjednicima", a FDR ih svede na 0. Bez protokola bismo lako "našli" strategiju koja ne
   postoji.
6. **Posljedica za aplikaciju** (pravilo 3.3): Trading modul isporučuje Markovu strategiju (sada v2 iz kruga 4) s oznakom
   **NEPOTVRĐENO** i uz svaki signal prikazuje ovu backtest statistiku (train, val i test, s troškovima).
   Ništa u aplikaciji ne obećava zaradu.
7. **Što bi bio pošten sljedeći korak** (izvan proračuna ovog rada): više nekoreliranih instrumenata (USDJPY,
   XAUUSD, indeks), duža povijest (10+ godina) i stvarni spread iz tick podataka, pa **novi** predregistrirani krug
   na **novoj** test godini. Ova test godina je potrošena i više se ne smije koristiti za odabir.
