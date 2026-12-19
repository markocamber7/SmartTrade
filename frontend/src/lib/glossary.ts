/** Plain-language glossary for beginners. Every hard word on screen can point here (component <Term k="…">). */
export interface GTerm {
  term: string;
  group: string;
  short: string; // one sentence, shown in the pop-up
  long?: string; // optional longer explanation / example for the Rječnik page
}

export const GROUPS = ["Osnove trgovanja", "Rizik i rezultati", "ICT / price action", "Fundamentalna analiza", "Testiranje strategija", "Ova aplikacija"];

export const GLOSSARY: Record<string, GTerm> = {
  // ---------- osnove
  long: { term: "Long (kupnja)", group: "Osnove trgovanja", short: "Kupuješ jer očekuješ da će cijena rasti.", long: "Zaradiš ako cijena poraste iznad tvog ulaza, gubiš ako padne." },
  short: { term: "Short (prodaja)", group: "Osnove trgovanja", short: "Prodaješ jer očekuješ da će cijena pasti.", long: "Kod forexa i CFD-ova možeš zaraditi i na padu: prodaš sad, kupiš natrag niže." },
  ulaz: { term: "Ulaz (entry)", group: "Osnove trgovanja", short: "Cijena na kojoj otvaraš trejd." },
  sl: { term: "Stop loss (SL)", group: "Osnove trgovanja", short: "Cijena na kojoj trejd automatski zatvaraš s malim, unaprijed određenim gubitkom.", long: "Štiti račun: ako tržište ode protiv tebe, gubiš samo onoliko koliko si planirao (npr. 1 % računa)." },
  tp: { term: "Take profit (TP)", group: "Osnove trgovanja", short: "Cijena na kojoj zatvaraš trejd i uzimaš dobit." },
  pip: { term: "Pip", group: "Osnove trgovanja", short: "Najmanji uobičajeni pomak cijene valutnog para, npr. EURUSD s 1,1000 na 1,1001.", long: "Kod parova s jenom (USDJPY) pip je druga decimala (150,00 → 150,01)." },
  spread: { term: "Spread", group: "Osnove trgovanja", short: "Razlika između cijene kupnje i prodaje; to je trošak koji platiš pri svakom trejdu." },
  lot: { term: "Lot", group: "Osnove trgovanja", short: "Veličina pozicije. 1 lot na forexu = 100 000 jedinica valute; 0,01 lot je mikro lot." },
  svijeca: { term: "Svijeća", group: "Osnove trgovanja", short: "Jedan stupić na grafu: pokazuje otvaranje, najvišu, najnižu i zatvaranje cijene u tom razdoblju.", long: "Zelena (ili šuplja) svijeća: zatvorila je više nego što je otvorila. Crvena: zatvorila je niže." },
  tf: { term: "Timeframe (W, D, H4, H1, M15, M5)", group: "Osnove trgovanja", short: "Koliko vremena predstavlja jedna svijeća: W = tjedan, D = dan, H4 = 4 sata, H1 = 1 sat, M15 = 15 minuta, M5 = 5 minuta.", long: "Veći timeframe (W, D) pokazuje veliku sliku, manji (M15, M5) služi za precizan ulaz." },
  sesija: { term: "Sesija", group: "Osnove trgovanja", short: "Dio dana kad je otvorena neka velika burza: Azija (Tokio), London i New York.", long: "Najviše kretanja je obično kad su otvoreni London i New York." },
  killzona: { term: "Killzona", group: "ICT / price action", short: "Kratki dio sesije u kojem ICT trgovci traže ulaze jer tada obično ima najviše kretanja (npr. London 02–05 i New York 07–10 po njujorškom vremenu)." },
  cfd: { term: "CFD", group: "Osnove trgovanja", short: "Ugovor kojim trguješ na razliku u cijeni (npr. indeksa) bez da stvarno kupiš dionice; noćno držanje ima trošak (swap)." },
  swap: { term: "Swap", group: "Osnove trgovanja", short: "Mali trošak (ili dobitak) za držanje pozicije preko noći." },
  indeks: { term: "Indeks (US500, US100, US30…)", group: "Osnove trgovanja", short: "Košara dionica: US500 = 500 velikih američkih tvrtki, US100 = 100 tehnoloških (Nasdaq), US30 = 30 velikih (Dow Jones)." },
  demo: { term: "DEMO podaci", group: "Ova aplikacija", short: "Izmišljene cijene koje aplikacija pokazuje kad nema pravog izvora podataka. Ne trguj po njima.", long: "Kad upišeš ključ izvora (npr. Twelve Data) ili pokreneš MT5 most, DEMO nestaje." },

  // ---------- rizik i rezultati
  r: { term: "R", group: "Rizik i rezultati", short: "Jedinica rizika: 1 R = iznos koji gubiš ako te izbaci stop loss.", long: "Ako riskiraš 100 € i zaradiš 200 €, rezultat je +2 R. Ako te izbaci stop, −1 R. Tako se strategije uspoređuju bez obzira na veličinu računa." },
  rr: { term: "R:R (omjer rizika i dobiti)", group: "Rizik i rezultati", short: "Koliko možeš zaraditi za svaki dio koji riskiraš. 1:2 znači: riskiraš 1, cilj je 2." },
  winrate: { term: "Winrate", group: "Rizik i rezultati", short: "Postotak trejdova koji završe u plusu.", long: "Visok winrate sam po sebi ne znači zaradu: 70 % dobitnih trejdova s malim dobicima i velikim gubicima može biti u minusu. Uvijek gledaj i R:R ili očekivanje." },
  ocekivanje: { term: "Očekivanje (Ø R po trejdu)", group: "Rizik i rezultati", short: "Prosječni rezultat po trejdu u R. Iznad 0 = strategija je u prosjeku zarađivala.", long: "Primjer: +0,2 R znači da je u prosjeku po trejdu zaradila petinu onoga što riskira." },
  dd: { term: "Najveći pad (drawdown)", group: "Rizik i rezultati", short: "Najveći pad računa od vrha do dna u testu. Pokazuje koliko boli najgore razdoblje." },
  rizik: { term: "Rizik po trejdu / dnevni rizik", group: "Rizik i rezultati", short: "Koliki dio računa možeš izgubiti na jednom trejdu (npr. 1 %) i ukupno u jednom danu (ovdje najviše 2 %)." },
  pf: { term: "Profit factor (PF)", group: "Rizik i rezultati", short: "Zbroj dobitaka podijeljen sa zbrojem gubitaka. Iznad 1 = zarada. Iznad 2 ovdje znači: sumnja na grešku, ručna provjera." },
  sharpe: { term: "Sharpe omjer", group: "Rizik i rezultati", short: "Zarada u odnosu na koliko je put bio „klimav“. Veći je bolji; iznad 1 je dobro.", long: "Dvije strategije s istom zaradom: ona s manjim oscilacijama ima veći Sharpe." },
  volatilnost: { term: "Volatilnost", group: "Rizik i rezultati", short: "Koliko cijena prosječno skače gore-dolje. Veća volatilnost = veći pomaci i veći rizik." },
  atr: { term: "ATR", group: "Rizik i rezultati", short: "Prosječni raspon svijeće (od najviše do najniže) zadnjih 14 svijeća. Koristi se za udaljenost stop lossa." },
  prop: { term: "Prop firma (funded račun)", group: "Rizik i rezultati", short: "Tvrtka koja ti da svoj kapital ako poštuješ njihova pravila (npr. najviše 5 % gubitka u danu). Prop pravila u aplikaciji te upozore prije nego ih prekršiš." },

  // ---------- ICT
  bias: { term: "Bias", group: "ICT / price action", short: "Smjer u koji očekuješ da će tržište ići na većem timeframeu (gore ili dolje). Trguješ u smjeru biasa.", long: "Ovdje: svaki timeframe je BULLISH (gore) ili BEARISH (dolje) prema većini stavki: smjer zadnje svijeće (iznad sredine prethodne = prema njenom vrhu), FVG, sweep i premium/discount. Detaljno u Pomoć → Signali." },
  narativ: { term: "Narativ", group: "ICT / price action", short: "Kratka priča zašto bi se cijena trebala pomaknuti: odakle dolazi, gdje je likvidnost i kamo je vjerojatno privučena." },
  entry: { term: "Entry model", group: "ICT / price action", short: "Točno pravilo kad i gdje ulaziš (npr. nakon uzimanja likvidnosti i povratka u FVG), sa stop lossom i ciljem." },
  fvg: { term: "FVG (fair value gap)", group: "ICT / price action", short: "„Rupa“ u cijeni: dio grafa gdje je cijena prebrzo prošla pa se fitilji 1. i 3. svijeće ne preklapaju. Cijena se često vrati u nju.", long: "Bikovski FVG (nastao pri rastu) često služi kao podrška, medvjeđi (pri padu) kao otpor." },
  likvidnost: { term: "Likvidnost", group: "ICT / price action", short: "Mjesta gdje mnogo trgovaca drži stop lossove, npr. iznad prethodnog vrha ili ispod prethodnog dna. Cijena često ide tamo „pokupiti“ te naloge." },
  sweep: { term: "Sweep (uzimanje likvidnosti)", group: "ICT / price action", short: "Cijena nakratko probije prethodni vrh ili dno, pokupi stopove, pa se vrati natrag. Često najava okreta." },
  premium: { term: "Premium / discount", group: "ICT / price action", short: "Gornja polovica raspona je „skupo“ (premium, bolje za prodaju), donja „jeftino“ (discount, bolje za kupnju). 50 % je ravnoteža." },
  smt: { term: "SMT divergencija", group: "ICT / price action", short: "Dva povezana tržišta (npr. EURUSD i GBPUSD) se ne slažu: jedno napravi novo dno, drugo ne. To može biti znak slabosti i mogućeg okreta." },
  cisd: { term: "CISD", group: "ICT / price action", short: "Promjena smjera isporuke: cijena zatvori iznad (ili ispod) otvaranja niza svijeća koje su išle suprotno. Znak da je smjer okrenuo." },
  ifvg: { term: "iFVG", group: "ICT / price action", short: "Inverzni FVG: cijena zatvori kroz FVG pa on promijeni stranu. Medvjeđi FVG zatvoren iznad postaje bikovski (podrška), bikovski zatvoren ispod postaje medvjeđi (otpor)." },
  choch: { term: "CHoCH", group: "ICT / price action", short: "Promjena karaktera: cijena zatvori iznad zadnjeg swing highja nakon pada (ili ispod swing lowa nakon rasta). Prvi znak da se smjer okreće." },
  bos: { term: "BOS", group: "ICT / price action", short: "Probijanje strukture: zatvaranje iza zadnjeg swinga u smjeru dosadašnjeg kretanja. Znak da se trend nastavlja." },
  mss: { term: "MSS / BOS", group: "ICT / price action", short: "Probijanje strukture: cijena probije zadnji važan vrh ili dno, pa se smatra da je trend promijenio ili nastavio smjer." },
  ob: { term: "Order block", group: "ICT / price action", short: "Zadnja suprotna svijeća prije snažnog pomaka; ICT trgovci očekuju da će cijena tamo reagirati pri povratku." },
  pdh: { term: "PDH / PDL / PWH / PWL", group: "ICT / price action", short: "Vrh i dno prethodnog dana (PDH, PDL) i prethodnog tjedna (PWH, PWL). Česte mete likvidnosti." },

  // ---------- fundamentalna analiza
  fa: { term: "Fundamentalna analiza", group: "Fundamentalna analiza", short: "Gleda zašto bi se cijena trebala kretati: ekonomija, kamate, inflacija, vijesti, poslovanje tvrtke. Tehnička analiza gleda samo graf.", long: "U aplikaciji se zbraja nekoliko dijelova (makro, mikro, ton vijesti, COT) u jednu ocjenu od −2 do +2. Ocjena +0,75 ili više = KUPI, −0,75 ili manje = PRODAJ, između = DRŽI. To je opis stanja, ne jamstvo." },
  makro: { term: "Makro", group: "Fundamentalna analiza", short: "Stanje cijele ekonomije: kamate, inflacija, zaposlenost, rast. Na primjer, rast kamata u SAD-u obično jača dolar." },
  mikro: { term: "Mikro", group: "Fundamentalna analiza", short: "Stanje same tvrtke ili coina: prihodi, dobit, dug, rast korisnika." },
  ton: { term: "Ton vijesti", group: "Fundamentalna analiza", short: "Jesu li vijesti o tom tržištu uglavnom pozitivne, negativne ili neutralne (računa se automatski iz naslova)." },
  cot: { term: "COT izvještaj", group: "Fundamentalna analiza", short: "Tjedni izvještaj CFTC-a koliko su veliki igrači (fondovi, banke) kupili ili prodali na terminskim ugovorima. Kasni nekoliko dana." },
  kamate: { term: "Kamatne stope (Fed, ECB…)", group: "Fundamentalna analiza", short: "Cijena novca koju određuje središnja banka. Više kamate obično jačaju valutu, a mogu pritisnuti dionice." },
  inflacija: { term: "Inflacija (CPI)", group: "Fundamentalna analiza", short: "Koliko brzo rastu cijene. CPI je mjesečna objava inflacije; veće iznenađenje često jako pomakne tržište." },
  nfp: { term: "NFP", group: "Fundamentalna analiza", short: "Non-Farm Payrolls: broj novih radnih mjesta u SAD-u, objava prvog petka u mjesecu. Jedna od najjačih objava." },
  fomc: { term: "FOMC", group: "Fundamentalna analiza", short: "Sastanak američke središnje banke (Fed) na kojem se odlučuje o kamatama. Veliko kretanje na svim tržištima." },
  prinos: { term: "Prinos obveznica", group: "Fundamentalna analiza", short: "Kamata koju država plaća na dug. Rast prinosa obično znači skuplji novac: jači dolar, pritisak na zlato i dionice." },
  dxy: { term: "DXY", group: "Fundamentalna analiza", short: "Indeks snage američkog dolara prema košari drugih valuta (najviše euru)." },
  eps: { term: "EPS", group: "Fundamentalna analiza", short: "Dobit po dionici: neto dobit tvrtke podijeljena s brojem dionica." },
  dug: { term: "Dug / kapital", group: "Fundamentalna analiza", short: "Koliko je tvrtka zadužena u odnosu na vlastiti kapital. Iznad 2 znači jako zaduženu tvrtku." },
  marza: { term: "Marža", group: "Fundamentalna analiza", short: "Koliko od svakog eura prihoda ostane kao dobit (npr. 20 % = 20 centi)." },
  gg: { term: "g/g (godina na godinu)", group: "Fundamentalna analiza", short: "Usporedba s istim razdobljem prošle godine." },
  opcije: { term: "Opcije (gdje je cijena privučena)", group: "Fundamentalna analiza", short: "Razine na kojima je otvoreno mnogo opcija; cijena se tamo često lijepi ili odbija. Ovdje samo za BTC i ETH (Deribit)." },
  orderflow: { term: "Order flow", group: "Fundamentalna analiza", short: "Tko je agresivniji, kupci ili prodavači, i na kojim cijenama se najviše trgovalo (profil volumena)." },
  rec: { term: "Preporuka (KUPI / DRŽI / PRODAJ)", group: "Fundamentalna analiza", short: "Sažetak ocjene: +0,75 ili više = KUPI, −0,75 ili manje = PRODAJ, između = DRŽI. Opis stanja, ne savjet." },

  // ---------- testiranje
  backtest: { term: "Backtest", group: "Testiranje strategija", short: "Provjera kako bi strategija radila na prošlim podacima, s troškovima." },
  oos: { term: "Out-of-sample (OOS)", group: "Testiranje strategija", short: "Dio podataka koji strategija nije „vidjela“ dok se slagala. Samo rezultat na njemu nešto znači.", long: "Ovdje se obično 70 % podataka koristi za slaganje, a 30 % za provjeru (70/30)." },
  forward: { term: "Forward test (papirno)", group: "Testiranje strategija", short: "Strategija radi uživo, ali bez pravog novca: aplikacija bilježi svaki signal i rezultat. Tek kad to prođe, strategija je potvrđena." },
  statusi: { term: "Status strategije", group: "Testiranje strategija", short: "Svaka strategija ima jedan status: Backtest (prošla povijesni test), Live test (prati se na novim podacima), Potvrđeno (prošla oboje) ili Backtest: negativan (nije prošla). Prošli rezultati ne jamče buduće." },
  livetest: { term: "Live test", group: "Testiranje strategija", short: "Strategija šalje signale i bilježi papirne trejdove na novim podacima, bez pravog novca. Obično traje najmanje 30 dana ili 30 trejdova." },
  potvrdeno: { term: "Potvrđeno", group: "Testiranje strategija", short: "Strategija je prošla backtest i zatim forward (live) test na novim podacima prema kriterijima zapisanim unaprijed. Ni to nije jamstvo budućih rezultata." },
  pval: { term: "p-vrijednost", group: "Testiranje strategija", short: "Koliko je vjerojatno da je rezultat samo sreća. Manje je bolje; ispod 0,05 se smatra da vjerojatno nije slučajno." },
  kontrola: { term: "Kontrola (nasumični test)", group: "Testiranje strategija", short: "Isti broj trejdova s nasumičnim smjerom ili vremenom. Strategija mora biti bolja od toga, inače je rezultat slučajan." },
  predreg: { term: "Predregistracija", group: "Testiranje strategija", short: "Kriteriji uspjeha zapišu se prije izračuna i ne mijenjaju se poslije. Tako se ne može naknadno „namjestiti“ rezultat." },
  papirno: { term: "Papirni trejd", group: "Ova aplikacija", short: "Trejd koji aplikacija prati na papiru (bez novca) do stop lossa ili cilja i zapiše rezultat. Pravi nalozi su zaključani." },
  push: { term: "Push obavijest", group: "Ova aplikacija", short: "Poruka na mobitel kad strategija pošalje signal." },
  mt5: { term: "MT5 most", group: "Ova aplikacija", short: "Mali program na tvom računalu koji čita cijene s MT5 demo računa i šalje ih aplikaciji. Ne trguje." },
};
