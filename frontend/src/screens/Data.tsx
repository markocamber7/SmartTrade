import { useQuery } from "@tanstack/react-query";
import { Link } from "react-router-dom";
import { PageHead, Panel, Unverified } from "../components/Shell";
import { api } from "../lib/api";
import { fmtPct } from "../lib/format";

interface MacroRow { id: string; label: string; unit: string; value: number | null; change: number | null; change_label: string; date: string | null; meaning: string; url: string }
interface Macro { at: string | null; via: string | null; error: string | null; series: MacroRow[]; note: string }

export function MacroScreen() {
  const { data: m } = useQuery({ queryKey: ["desk", "macro"], queryFn: () => api<Macro>("/api/desk/macro"), refetchInterval: 300_000 });
  return (
    <>
      <PageHead eyebrow="MAKRO · FRED · KAMATE · INFLACIJA · DOLAR · STRAH" title="Makro"
        lead="Glavni makro pokazatelji koji pokreću valute, zlato, indekse i dionice. Svaki redak kaže što znači za tržište." />
      <Panel title="Pokazatelji" sub={m?.via === "api" ? "FRED službeni API (ključ)" : "FRED javni CSV"} right={m?.at ? `osvježeno ${new Date(m.at).toLocaleString("hr-HR")}` : "još nije pročitano"}>
        {m?.error && !m.series.some((r) => r.value !== null) ? <div className="summary bad" style={{ marginBottom: 10 }}>FRED: {m.error}</div> : null}
        <table className="t">
          <thead><tr><th>Pokazatelj</th><th className="n">Vrijednost</th><th className="n">Promjena</th><th>Datum</th><th>Što znači</th></tr></thead>
          <tbody>
            {(m?.series ?? []).map((r) => (
              <tr key={r.id}>
                <td><a href={r.url} target="_blank" rel="noreferrer noopener" style={{ color: "var(--text)" }}>{r.label}</a> <span className="dim mono small">{r.id}</span></td>
                <td className="n">{r.value === null ? <span className="dim">nema podataka</span> : `${r.value.toLocaleString("hr-HR", { maximumFractionDigits: 2 })} ${r.unit}`}</td>
                <td className={`n ${(r.change ?? 0) > 0 ? "up" : (r.change ?? 0) < 0 ? "down" : ""}`} title={r.change_label}>{r.change === null ? "—" : `${r.change > 0 ? "+" : ""}${r.change.toLocaleString("hr-HR", { maximumFractionDigits: 2 })}`}</td>
                <td className="mono small dim">{r.date ?? "—"}</td>
                <td className="small muted" style={{ whiteSpace: "normal" }}>{r.meaning}</td>
              </tr>
            ))}
          </tbody>
        </table>
        <div className="dim small" style={{ marginTop: 8 }}>{m?.note} Promjena: 20 trgovačkih dana (dnevne serije) ili zadnji mjesec (CPI, nezaposlenost).</div>
      </Panel>
    </>
  );
}

interface DQ {
  at: string; counts: Record<string, number>;
  instruments: { symbol: string; name: string; asset_class: string; provider: string; demo: boolean; candles: number; age_h: number | null; gaps: number; jumps: number; news_7d: number; grade: string }[];
  news_sources: { name: string; status: string }[];
  sources: { key: string; label: string; status: string; detail: string }[];
  macro: Macro;
}
const GRADE: Record<string, string> = { pouzdano: "green", provjeri: "amber", DEMO: "demo", "nema podataka": "red" };

export function DataQualityScreen() {
  const { data: d, isLoading } = useQuery({ queryKey: ["desk", "dq"], queryFn: () => api<DQ>("/api/desk/data-quality") });
  const macroOk = d?.macro.series.filter((s) => s.value !== null).length ?? 0;
  return (
    <>
      <PageHead eyebrow="SUSTAV · POUZDANOST PODATAKA" title="Pouzdanost podataka"
        lead="Za svaki instrument: odakle dolazi cijena, koliko je svježa, ima li rupa ili sumnjivih skokova i koliko vijesti je povezano. Bez ovoga nijedna preporuka ne vrijedi." />
      {isLoading ? <div className="nodata">Provjeravam…</div> : null}
      {d ? (
        <>
          <section className="panel">
            <div className="kpis">
              <div className="kpi"><div className="l" style={{ color: "var(--green)" }}>Pouzdano</div><div className="v">{d.counts["pouzdano"] ?? 0}</div><div className="s">stvarne, svježe cijene</div></div>
              <div className="kpi"><div className="l" style={{ color: "var(--amber)" }}>Provjeri</div><div className="v">{d.counts["provjeri"] ?? 0}</div><div className="s">staro ili sumnjiv skok</div></div>
              <div className="kpi"><div className="l">DEMO</div><div className="v">{d.counts["DEMO"] ?? 0}</div><div className="s">nema ključa za izvor</div></div>
              <div className="kpi"><div className="l" style={{ color: "var(--red)" }}>Nema podataka</div><div className="v">{d.counts["nema podataka"] ?? 0}</div><div className="s">dohvaća se ili izvor ne radi</div></div>
              <div className="kpi"><div className="l">Makro (FRED)</div><div className="v">{macroOk}/{d.macro.series.length}</div><div className="s">serija pročitano</div></div>
            </div>
          </section>
          <div className="grid g2" style={{ marginTop: 16 }}>
            <Panel title="Izvori">
              <table className="t"><tbody>
                {d.sources.map((s) => <tr key={s.key}><td>{s.label}</td><td><span className={`tag ${s.status === "radi" ? "green" : s.status === "greška" ? "red" : "amber"}`}>{s.status}</span></td><td className="small muted" style={{ whiteSpace: "normal" }}>{s.detail}</td></tr>)}
              </tbody></table>
            </Panel>
            <Panel title="Izvori vijesti" sub="zadnje čitanje">
              {d.news_sources.length ? (
                <table className="t"><tbody>
                  {d.news_sources.map((s) => <tr key={s.name}><td>{s.name}</td><td className="small" style={{ whiteSpace: "normal" }}><span className={s.status.startsWith("ok") ? "up" : "down"}>{s.status}</span></td></tr>)}
                </tbody></table>
              ) : <div className="nodata">vijesti još nisu pročitane (radnik ih čita svakih 10 min)</div>}
            </Panel>
          </div>
          <Panel title="Instrumenti" style={{ marginTop: 16 }}>
            <table className="t">
              <thead><tr><th>Instrument</th><th>Izvor cijene</th><th className="n">Dnevnih svijeća</th><th className="n">Zadnja (sati)</th><th className="n">Rupe</th><th className="n">Skokovi</th><th className="n">Vijesti 7 d</th><th>Ocjena</th></tr></thead>
              <tbody>
                {d.instruments.map((r) => (
                  <tr key={r.symbol}>
                    <td><Link to={`/trzista/${r.symbol}`} style={{ color: "var(--text)" }}><b>{r.symbol}</b></Link> <span className="dim small">{r.name}</span></td>
                    <td className="small">{r.provider}</td><td className="n">{r.candles || "—"}</td><td className="n">{r.age_h ?? "—"}</td>
                    <td className={`n ${r.gaps ? "warn" : ""}`}>{r.gaps}</td><td className={`n ${r.jumps ? "down" : ""}`}>{r.jumps}</td>
                    <td className={`n ${r.news_7d ? "" : "dim"}`}>{r.news_7d}</td>
                    <td><span className={`tag ${GRADE[r.grade] ?? ""}`}>{r.grade}</span></td>
                  </tr>
                ))}
              </tbody>
            </table>
            <div className="dim small" style={{ marginTop: 8 }}>Rupe = dani bez svijeće (za kripto) ili praznine dulje od vikenda. Skokovi = dnevna promjena veća od 12 % (25 % za kripto), često znak loših podataka.</div>
          </Panel>
        </>
      ) : null}
    </>
  );
}

interface Ev { n_recs: number; verdict: string; edge: boolean | null; horizons: Record<string, { n: number; hit_rate?: number; mean_excess?: number }> }
interface Acc { puls: Ev; prilike: Ev; signals: { n: number; win: number | null; avg_r: number | null }; forward: { meta: { forward_start?: string; updated_at?: string }; summary: Record<string, { name?: string; status?: string; closed?: { n?: number; win?: number | null; mean_r?: number | null } }> }; note: string }

function EvTable({ e }: { e: Ev }) {
  return (
    <>
      <table className="t">
        <thead><tr><th>Nakon</th><th className="n">Izmjereno</th><th className="n">Točnost</th><th className="n">Ø bolje od S&P 500</th></tr></thead>
        <tbody>
          {["1", "5", "20"].map((h) => {
            const x = e.horizons[h];
            return <tr key={h}><td>{h} {h === "1" ? "dan" : "dana"}</td><td className="n">{x?.n ?? 0}</td><td className="n">{x?.hit_rate == null ? "—" : `${Math.round(x.hit_rate * 100)} %`}</td><td className={`n ${(x?.mean_excess ?? 0) >= 0 ? "up" : "down"}`}>{x?.mean_excess == null ? "—" : fmtPct(x.mean_excess, 2)}</td></tr>;
          })}
        </tbody>
      </table>
      <div className={`summary ${e.edge ? "good" : e.edge === false ? "bad" : "info"}`} style={{ marginTop: 8, padding: "8px 12px" }}>{e.verdict}</div>
      <div className="dim small" style={{ marginTop: 4 }}>Zabilježeno: {e.n_recs}</div>
    </>
  );
}

export function AccuracyScreen() {
  const { data: a } = useQuery({ queryKey: ["desk", "accuracy"], queryFn: () => api<Acc>("/api/desk/accuracy"), refetchInterval: 600_000 });
  const fw = Object.entries(a?.forward.summary ?? {});
  return (
    <>
      <PageHead eyebrow="LAB · PRAĆENJE TOČNOSTI · BEZ ULJEPŠAVANJA" title="Točnost"
        lead="Aplikacija bilježi svaku svoju preporuku s cijenom tog trenutka i nakon 1, 5 i 20 dana mjeri je li bila u pravu i je li bila bolja od S&P 500. Tako se vidi radi li ili ne." />
      <div className="grid g2">
        <Panel title="Prilike za ulaganje" sub="kupnja · usporedba sa S&P 500" right={<Unverified />}>{a ? <EvTable e={a.prilike} /> : null}</Panel>
        <Panel title="Puls tržišta" sub="KUPI / PRODAJ iz vijesti i fundamenata" right={<Unverified />}>{a ? <EvTable e={a.puls} /> : null}</Panel>
        <Panel title="Signali strategije" sub="zatvoreni signali (stvarne cijene)">
          <div className="kv">
            <span className="k">Zatvoreno</span><span className="v">{a?.signals.n ?? 0}</span>
            <span className="k">Win</span><span className="v">{a?.signals.win == null ? "—" : `${Math.round(a.signals.win * 100)} %`}</span>
            <span className="k">Ø R po tradeu</span><span className="v">{a?.signals.avg_r == null ? "—" : a.signals.avg_r.toFixed(2)}</span>
          </div>
          <div className="dim small" style={{ marginTop: 6 }}>FX signali trebaju stvarne cijene (OANDA ili Twelve Data).</div>
        </Panel>
        <Panel title="Papirnato trgovanje (forward test)" sub={`od ${a?.forward.meta.forward_start?.slice(0, 10) ?? "—"}`}>
          <table className="t"><thead><tr><th>Strategija</th><th className="n">Zatvoreno</th><th className="n">Win</th><th className="n">Ø R</th></tr></thead>
            <tbody>{fw.slice(0, 10).map(([k, v]) => <tr key={k}><td className="small">{v.name ?? k}</td><td className="n">{v.closed?.n ?? 0}</td><td className="n">{v.closed?.win == null ? "—" : `${Math.round(v.closed.win * 100)} %`}</td><td className="n">{v.closed?.mean_r == null ? "—" : v.closed.mean_r.toFixed(2)}</td></tr>)}</tbody>
          </table>
        </Panel>
      </div>
      <div className="footnote">{a?.note} Informativno, nije financijski savjet.</div>
    </>
  );
}
