import { useEffect, useMemo, useState, type ReactNode } from "react";
import { Link, useLocation } from "react-router-dom";
import { Disclaimer, PageHead, Panel } from "../components/Shell";
import { GLOSSARY, GROUPS } from "../lib/glossary";

const norm = (s: string) => s.toLowerCase().normalize("NFD").replace(/[̀-ͯ]/g, "");

const SCREENS: { id: string; title: string; to: string; body: ReactNode }[] = [
  {
    id: "racun", title: "Račun i prijava", to: "/racun",
    body: (
      <ul>
        <li><b>Bez prijave</b> aplikacija prikazuje <b>DEMO</b> podatke (sintetičke cijene, ne stvarne) da vidiš kako radi. Za live podatke, signale i obavijesti se prijavi.</li>
        <li><b>Novi račun</b>: na stranici Prijava upišeš ime, e-mail i lozinku (barem 8 znakova). Račun je besplatan; paketi i plaćanje još nisu uključeni.</li>
        <li><b>Prijava</b> vrijedi na tom uređaju dok se ne odjaviš ili 30 dana ne otvoriš aplikaciju. Nakon 20 pogrešnih pokušaja s iste adrese prijava je blokirana 15 minuta.</li>
        <li><b>Račun → Moj račun</b> ima sve tvoje na jednom mjestu: <b>Profil</b> (e-mail, lozinka, odjava), <b>Obavijesti</b>, <b>Elementi koje pratiš</b> i <b>Portfelj i dnevnik</b> (trejdovi, ulaganja, dnevnik).</li>
        <li><b>Vlasnik</b> (API_TOKEN iz .env) u Moj račun → Profil može postaviti e-mail i lozinku pa se prijaviti i s mobitela bez tokena.</li>
        <li>Lozinke se spremaju samo kao sažetak (scrypt), nikad u čitljivom obliku.</li>
      </ul>
    ),
  },
  {
    id: "obavijesti", title: "Obavijesti (mobitel, računalo, e-mail)", to: "/obavijesti",
    body: (
      <ul>
        <li><b>Kamo stižu obavijesti</b> (Račun → Moj račun → Obavijesti): za Signale, Ulaganja, Važne vijesti i Sustav biraš <b>mobitel i računalo</b> (push) i/ili <b>e-mail</b>.</li>
        <li><b>Push</b> uključiš na svakom uređaju posebno: Moj račun → Obavijesti → Push obavijesti → Uključi. Na mobitelu aplikaciju prvo dodaj na početni zaslon.</li>
        <li><b>E-mail</b> stiže na e-mail tvog računa (signali, ulaganja i važne vijesti su uključeni odmah). Glavni prekidač <b>Obavijesti na e-mail</b> (Moj račun → Obavijesti) ih sve gasi ili pali; na serveru moraju biti upisane SMTP postavke (.env).</li>
        <li><b>Elementi koje pratiš</b> (npr. NVDA) i dionice iz portfelja: za njih stižu važne vijesti s objašnjenjem što znače i ocjenom KUPI / DRŽI / PRODAJ, te obavijest kad se ocjena promijeni. Ocjena nije dokazana strategija; odluku donosiš ti.</li>
        <li>Obavijesti stižu i kad je laptop ugašen samo ako aplikacija radi na serveru (docs/SERVER_24_7.md). Tihi sati zaustavljaju push, e-mail stiže.</li>
      </ul>
    ),
  },
  {
    id: "pregled", title: "Pregled", to: "/",
    body: (
      <ul>
        <li><b>Rezultati</b>: koliko je ideja zapisano, testirano i koliko ih je prošlo test, te status strategije.</li>
        <li><b>Trenutna strategija</b> i <b>Aktivni signal</b>: što strategija trenutno radi i zadnji signal s ulazom, stop lossom i ciljem.</li>
        <li><b>Povijest signala</b> i <b>Ovaj tjedan</b>: što je strategija javila i kako je završilo. Uz signal možeš zapisati svoju odluku (ušao / preskočio i zašto).</li>
        <li><b>Nadolazeće objave</b>: važne vijesti (npr. CPI, NFP) s odbrojavanjem.</li>
        <li><b>Presjek tržišta</b> (dno stranice): tjedni pregled koji se sam piše u nedjelju navečer i ponedjeljak ujutro. Dolar i prinosi dolaze iz FRED-a, objave iz kalendara visokog utjecaja. Par je „u fokusu” samo kad se bias W/D/H4/H1 stvarnih svijeća slaže (najmanje 3 timeframea) i fundamenti mu ne proturječe. Zona je najbliži otvoreni FVG (H4, inače D) s prave strane cijene, ciljevi su likvidnost (min/max prethodnog dana i tjedna, tjedni i mjesečni min/max), a ideja pada dnevnim zatvaranjem iza zone. Parovi bez jasnog smjera ili gdje se tehnika i fundamenti ne slažu idu pod „izbjegavati”. DEMO cijene nikad ne daju ideju. Stariji tjedni ostaju u izborniku tjedna. Opis stanja, nije backtestirana strategija.</li>
      </ul>
    ),
  },
  {
    id: "signali", title: "Signali", to: "/signali",
    body: (
      <ul>
        <li>Svaki signal je prilika koju je javila neka strategija. Klikom vidiš bias (smjer na većem timeframeu), narativ (zašto) i entry (ulaz, stop loss i cilj).</li>
        <li><b>Kako čitati bias:</b> uz svaki timeframe (W, D, H4, H1) piše <b>BULLISH ▲</b> (očekuje se gore) ili <b>BEARISH ▼</b> (očekuje se dolje), a na vrhu ukupni smjer, npr. „Očekuje se ▼ DOLJE · 3/4 timeframea bearish”.
          Računa se iz svih stavki retka, svaka daje jedan glas: kamo je išla zadnja svijeća („cijena ide ▲/▼ prema” high/low prethodne svijeće), FVG (bikovski ▲, medvjeđi ▼), sweep (uzela low ▲, uzela high ▼) i zona (discount ▲, premium ▼).
          Prevladava strana s više glasova; izjednačeno = neutralno. <b>(miješano)</b> znači da neka stavka pokazuje suprotno, npr. cijena se penje ▲ ali ulazi u medvjeđi FVG ▼ gdje prodavači često okrenu cijenu dolje.
          Zelena stavka je u smjeru signala, crvena protiv. Gleda se stanje u trenutku signala (zatvorene svijeće). To je opis, ne testirano pravilo za ulaz.</li>
        <li>Ispod signala označiš jesi li uzeo trejd; ako jesi, zapisuje se u Račun → Portfelj i dnevnik.</li>
        <li><b>Izvješće</b> pokazuje dnevni, tjedni, mjesečni i godišnji winrate, R:R i rezultat u R.</li>
        <li><b>Odaberi strategije</b>: biraš od kojih strategija dobivaš obavijesti. <b>Prop pravila</b> te čuvaju ako trguješ na funded računu.</li>
      </ul>
    ),
  },
  {
    id: "agenti", title: "Agentski stol", to: "/agenti",
    body: (
      <ul>
        <li><b>Bias</b>: za W, D, H4 i H1 piše BULLISH ▲ ili BEARISH ▼ (računa se isto kao kod Signala), a gore ukupno, npr. „3/4 TF bearish”.</li>
        <li><b>Entry (H1 → M1)</b>: za H1, M30, M15, M5 i M1 piše je li se u zadnjih 20 zatvorenih svijeća tog timeframea formirao
          <b> CISD</b>, <b>iFVG</b>, <b>CHoCH</b> ili <b>BOS</b> i u kojem smjeru (▲/▼). Zeleno/crveno označen je onaj u smjeru biasa.
          Gore piše prvi timeframe (od H1 prema M1) na kojem je entry formiran u smjeru biasa; ako ga nema, „čekaj CISD, iFVG ili CHoCH”.</li>
        <li>CISD: svijeća uzme low (high) zadnjih 10 svijeća, tijelo ostane u prethodnoj svijeći, pa u idućih 20 svijeća zatvaranje iznad (ispod) prethodne svijeće.
          iFVG: cijena zatvori kroz FVG pa on mijenja stranu. CHoCH: zatvaranje iza zadnjeg swinga suprotno dosadašnjem smjeru; BOS: u istom smjeru (nastavak).</li>
        <li>Gledaju se samo zatvorene svijeće. Za timeframe bez stvarnih svijeća piše „nema podataka”. To je opis grafa, ne testirano pravilo i ne nalog.</li>
      </ul>
    ),
  },
  {
    id: "bot", title: "Trading Bot", to: "/bot",
    body: (
      <ul>
        <li><b>Ulaze u trejd</b>: bot sam prati papirni trejd do stop lossa ili cilja i zapiše rezultat. <b>Šalju signale</b>: dobiješ samo obavijest, a odluka je tvoja.</li>
        <li>Kod svake strategije su rezultati backtesta: winrate, R:R, očekivanje i najveći pad. Važnije od winratea je da je očekivanje iznad 0.</li>
        <li>Pravi nalozi se nikad ne šalju; aplikacija šalje samo signale i obavijesti.</li>
      </ul>
    ),
  },
  {
    id: "status", title: "Status strategije", to: "/bot",
    body: (
      <ul>
        <li><b>Backtest ✓ · live test</b>: strategija je prošla povijesni test i sad se prati na novim podacima (dan N od početka).</li>
        <li><b>Backtest: slab dokaz · live test</b>: povijesni test je pozitivan, ali dokaz je slab.</li>
        <li><b>Potvrđeno</b>: prošla je i forward (live) test prema kriterijima zapisanim unaprijed.</li>
        <li><b>Backtest: negativan</b>: nije prošla povijesni test.</li>
        <li>Prošli rezultati ne jamče buduće.</li>
      </ul>
    ),
  },
  {
    id: "fundamentalna", title: "Fundamentalna analiza", to: "/fundamentalna",
    body: (
      <ul>
        <li>Fundamentalna analiza gleda <b>zašto</b> bi se cijena kretala (ekonomija, kamate, inflacija, vijesti, poslovanje); graf gleda <b>kada</b>.</li>
        <li><b>Smjer za element</b> na vrhu: <b>BUY · kupi</b> (ocjena +0,75 ili više), <b>SELL · prodaj</b> (−0,75 ili manje) ili <b>NEUTRALNO · ne ulazi</b>. Smjer dolazi iz fundamenata i vijesti, ne iz tehnike.</li>
        <li><b>Vijesti i fundamenti</b> (prva kartica): puls tržišta za element i <b>tjedni presjek</b>: prošli tjedan, najbolji elementi za intraday, swing ili ulaganje (gumbi gore desno), kalendar važnih objava i upozorenje za tjedan središnjih banaka. Razine su mjesečni i tjedni max/min stvarnih dnevnih svijeća. Izbor najboljih elemenata je opisni filtar, nije backtestiran.</li>
        <li><b>Dubinska analiza</b>: Makro (zašto se kreće), Opcije (gdje je cijena privučena) i Order flow (kada ući); na dnu kratkoročni i dugoročni smjer i razine.</li>
        <li><b>Fundamenti i vijesti</b>: svaki dio dobije ocjenu od −2 (jako loše za cijenu) do +2 (jako dobro). Prosjek +0,75 ili više = KUPI, −0,75 ili manje = PRODAJ, između = DRŽI.</li>
        <li><b>Vijesti za element · što znače</b>: ispod svake vijesti piše kamo obično gura baš taj element i zašto (kamate središnje banke, inflacija i drugi podaci, intervencija, geopolitika, nafta). Za najave iz kalendara piše što znači objava jača ili slabija od prognoze. To su fiksna pravila po ključnim riječima, ne jamstvo; cijena vijest često već sadrži.</li>
        <li>Ispod svake ocjene piše iz kojih podataka dolazi. Gdje nema podataka, piše „nema podataka“.</li>
        <li><b>Ulaganja → Kandidati, stupac Fundamenti</b>: za dionice su to poslovni brojevi (Finnhub: P/E, rast prihoda, marža, ROE, dug). ETF-ovi, zlato, indeksi i kripto nemaju bilancu, pa se ocjenjuju iz makroa (prinosi i dolar iz FRED-a), pozicija špekulanata (CFTC COT), tona vijesti i, za kripto, CoinGecko podataka o mreži. VWCE nema besplatnih dnevnih cijena, pa mu se trend računa iz VT-a, fonda koji prati gotovo isti svjetski indeks u dolarima.</li>
      </ul>
    ),
  },
];

/** Pomoć: how to read each screen + the glossary of every term, kept off the working screens. */
export default function HelpScreen() {
  const [q, setQ] = useState("");
  const loc = useLocation();
  const hash = loc.hash.slice(1);
  useEffect(() => {
    if (hash) document.getElementById(`g-${hash}`)?.scrollIntoView({ block: "center" });
  }, [hash]);
  const items = useMemo(() => {
    const n = norm(q.trim());
    return Object.entries(GLOSSARY).filter(([, g]) => !n || norm(`${g.term} ${g.short} ${g.long ?? ""}`).includes(n));
  }, [q]);
  return (
    <>
      <PageHead eyebrow="POMOĆ" title="Pomoć" lead="Kako čitati ekrane i što znači koji pojam." />
      <div className="grid" style={{ gridTemplateColumns: "repeat(auto-fit, minmax(min(100%, 340px), 1fr))", gap: 16, marginBottom: 16 }}>
        {SCREENS.map((x) => (
          <Panel key={x.id} title={x.title} right={<Link className="small" to={x.to}>Otvori →</Link>}>
            <div className="help-sec" data-testid={`help-${x.id}`}>{x.body}</div>
          </Panel>
        ))}
      </div>
      <h2 style={{ margin: "8px 0 10px", fontSize: 18 }}>Rječnik pojmova</h2>
      <input aria-label="Traži pojam" placeholder="Traži pojam (npr. FVG, R:R, COT, inflacija)…" value={q} onChange={(e) => setQ(e.target.value)}
        style={{ width: "100%", maxWidth: 520, marginBottom: 18 }} />
      {GROUPS.map((grp) => {
        const rows = items.filter(([, g]) => g.group === grp);
        if (!rows.length) return null;
        return (
          <section key={grp} className="panel" style={{ marginBottom: 16 }}>
            <div className="ph"><span>{grp}</span></div>
            <div className="pb gloss">
              {rows.map(([k, g]) => (
                <div key={k} id={`g-${k}`} className={`gloss-row ${hash === k ? "hl" : ""}`}>
                  <div className="gloss-t">{g.term}</div>
                  <div>
                    <div>{g.short}</div>
                    {g.long ? <div className="muted small" style={{ marginTop: 4 }}>{g.long}</div> : null}
                  </div>
                </div>
              ))}
            </div>
          </section>
        );
      })}
      {!items.length ? <div className="nodata">Nema pojma „{q}“. Pokušaj drugu riječ.</div> : null}
      <Disclaimer />
    </>
  );
}
