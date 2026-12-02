import { useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { PageHead, Panel } from "../components/Shell";
import { api } from "../lib/api";
import { int, type LabView } from "../lib/desk";

export default function Lab() {
  const { data } = useQuery({ queryKey: ["desk", "lab"], queryFn: () => api<LabView>("/api/desk/lab") });
  const [sel, setSel] = useState("data");
  if (!data) return <div className="nodata">Učitavanje…</div>;
  if (data.status !== "ok") return <div className="nodata">nema podataka: pokreni `python -m lab.summary`</div>;
  const st = data.stations.find((s) => s.key === sel) ?? data.stations[0];
  const maxR = Math.max(1, ...data.rejection_reasons.map((r) => r[1]));
  return (
    <>
      <PageHead
        eyebrow="LABORATORIJ · PROTOKOL BEZ PREČACA"
        title="Motor radi."
        lead="Svaka ideja prolazi isti put: zapis unaprijed, test na train i validaciji, kontrola na nasumičnim podacima i tek onda neviđeno razdoblje."
      />
      <div className="summary info" style={{ marginBottom: 16, display: "block" }}>
        <b>Što je Laboratorij?</b> Mjesto gdje se svaka ideja za strategiju pošteno testira na povijesnim podacima prije nego
        dobije pravo slati signale. Ideja se prvo zapiše unaprijed (da se ne prilagođava naknadno), testira na 2022–2023
        (trening) i 2024 (validacija) s troškovima, usporedi s nasumičnim podacima (da se vidi je li rezultat samo sreća) i tek
        onda jednom na neviđenom razdoblju. Stanice dolje su koraci tog puta. Sve brojke su stvarni rezultati.
        Svoje ideje testiraš u <a href="/backtesting">Backtestingu</a>.
      </div>
      <section className="panel">
        <div className="kpis">
          <div className="kpi"><div className="l">Testirano ukupno</div><div className="v">{int(data.kpi.tested)}</div><div className="s">FX, kripto, zlato</div></div>
          <div className="kpi"><div className="l">Nasumična pretraga</div><div className="v">{int(data.kpi.random_search)}</div><div className="s">krug 18 (Markovi ciljevi)</div></div>
          <div className="kpi"><div className="l" style={{ color: "var(--amber)" }}>Prošlo filter</div><div className="v" style={{ color: "var(--amber)" }}>{data.kpi.passed_filter}</div><div className="s">train + validacija</div></div>
          <div className="kpi"><div className="l">Testova otvoreno</div><div className="v">{data.kpi.tests_opened}</div><div className="s">neviđeno razdoblje, jednom</div></div>
          <div className="kpi"><div className="l" style={{ color: "var(--green)" }}>Odobreno</div><div className="v" style={{ color: "var(--green)" }}>{data.kpi.approved}</div><div className="s">ponovljeno na novim coinovima</div></div>
        </div>
      </section>

      <Panel title="Tok" sub="klikni stanicu" right={`zadnje ažuriranje ${new Date(data.generated_at).toLocaleString("hr-HR")}`} style={{ marginTop: 16 }}>
        <div className="grid m1" style={{ gridTemplateColumns: "minmax(0, 1fr) 300px", alignItems: "stretch" }}>
          <div className="m2" style={{ display: "grid", gridTemplateColumns: "repeat(7, minmax(0, 1fr))", gap: 8 }}>
            {data.stations.map((s) => {
              const on = s.key === sel;
              return (
                <button
                  key={s.key}
                  onClick={() => setSel(s.key)}
                  className="station"
                  style={{
                    textAlign: "left", background: on ? "rgba(233,169,74,.06)" : "var(--panel-2)", border: `1px solid ${on ? "var(--amber)" : "var(--border)"}`,
                    borderRadius: 4, padding: 12, minHeight: 190, display: "flex", flexDirection: "column", cursor: "pointer",
                    boxShadow: on ? "0 0 18px rgba(233,169,74,.12)" : "none",
                  }}
                >
                  <span className="mono" style={{ fontSize: 9, color: "var(--dim)" }}>
                    {s.no} <span style={{ color: s.state === "radi" ? "var(--amber)" : "var(--green)" }} className={s.state === "radi" ? "blink" : ""}>●</span> {s.state}
                  </span>
                  <span style={{ fontSize: 13, fontWeight: 600, marginTop: 4 }}>{s.name}</span>
                  <span className="mono" style={{ fontSize: 18, whiteSpace: "nowrap", marginTop: "auto", color: s.key === "engine" ? "var(--amber)" : s.key === "book" ? "var(--green)" : "var(--text)" }}>{s.value}</span>
                  <span className="dim" style={{ fontSize: 11, marginTop: 4 }}>{s.sub}</span>
                </button>
              );
            })}
          </div>
          <div style={{ borderLeft: "1px solid var(--border)", paddingLeft: 16 }}>
            <div className="mono" style={{ fontSize: 10, letterSpacing: ".12em", color: "var(--amber)" }}>STANICA {st.no}</div>
            <div style={{ fontSize: 22, fontWeight: 500, margin: "4px 0 8px" }}>{st.name}</div>
            <div className="muted">{st.sub}</div>
            <div className="kv" style={{ marginTop: 12 }}>
              {Object.entries(st.detail).map(([k, v]) => (
                <div key={k} style={{ display: "contents" }}>
                  <span className="k">{k}</span>
                  <span className="v">{typeof v === "number" ? v.toLocaleString("hr-HR") : String(v)}</span>
                </div>
              ))}
            </div>
          </div>
        </div>
      </Panel>

      <div className="grid g2" style={{ marginTop: 16 }}>
        <Panel title="Razlozi odbijanja" sub="sve konfiguracije" right="svaki test je mjeren kodom">
          {data.rejection_reasons.map(([k, n]) => (
            <div key={k} className="row" style={{ height: 28 }}>
              <span style={{ width: 210 }} className="small">{k}</span>
              <div className="grow" style={{ height: 6, background: "var(--border)", borderRadius: 3 }}>
                <div style={{ width: `${(n / maxR) * 100}%`, height: 6, borderRadius: 3, background: k.includes("neviđen") ? "var(--red)" : k.includes("validac") ? "var(--amber)" : "#8A93A1" }} />
              </div>
              <span className="mono" style={{ width: 60, textAlign: "right" }}>{n.toLocaleString("hr-HR")}</span>
            </div>
          ))}
        </Panel>
        <Panel title="Zadnji događaji" sub="ishodi krugova (docs/EXPERIMENTS.md)">
          {data.events.map((e, i) => (
            <div key={i} className="mono small" style={{ padding: "4px 0", borderBottom: "1px solid var(--border)" }}>
              <span className="dim">krug {e.round} </span>
              <b style={{ color: e.kind === "PROLAZ" ? "var(--green)" : "var(--red)" }}>{e.kind}</b> <span className="muted">{e.text}</span>
            </div>
          ))}
        </Panel>
      </div>
      <Panel title="Knjiga strategija" sub="samo pravila koja su prošla neviđene podatke" style={{ marginTop: 16 }}>
        <table className="t">
          <thead><tr><th>Strategija</th><th className="n">Krug</th><th className="n">Tradeova</th><th className="n">Win</th><th className="n">Ø R</th><th className="n">p</th><th>Ishod</th></tr></thead>
          <tbody>
            {data.strategy_book.map((b) => (
              <tr key={b.round}>
                <td>{b.name}</td><td className="n">{b.round}</td><td className="n">{int(b.n)}</td>
                <td className="n">{(b.win * 100).toFixed(1)} %</td><td className="n up">{b.mean_r >= 0 ? "+" : ""}{b.mean_r.toFixed(3)}</td>
                <td className="n">{b.p.toFixed(4)}</td><td>{b.passes ? <span className="tag green">prošlo</span> : <span className="tag red">palo</span>}</td>
              </tr>
            ))}
          </tbody>
        </table>
        <div className="footnote">Markova ICT strategija, Quarterly Theory i ORB nisu prošli (vidi Krivulje). Informativno, nije financijski savjet.</div>
      </Panel>
    </>
  );
}
