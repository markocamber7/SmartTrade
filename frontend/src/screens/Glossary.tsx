import { useEffect, useMemo, useState } from "react";
import { useLocation } from "react-router-dom";
import { PageHead } from "../components/Shell";
import { GLOSSARY, GROUPS } from "../lib/glossary";

const norm = (s: string) => s.toLowerCase().normalize("NFD").replace(/[̀-ͯ]/g, "");

/** Rječnik: every term the app uses, in plain words, searchable. */
export default function GlossaryScreen() {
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
      <PageHead eyebrow="ZA POČETNIKE" title="Rječnik pojmova"
        lead="Svaki stručni izraz iz aplikacije, jednostavnim riječima. Na ekranima možeš kliknuti na podcrtanu riječ za kratko objašnjenje." />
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
    </>
  );
}
