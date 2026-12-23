import { useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { Panel } from "./Shell";
import { api } from "../lib/api";

interface Pair {
  symbol: string; head: string; lines: string[]; dir: number;
  side?: string; why?: string; tf_s?: string; zone_s?: string | null; targets_s?: string[]; inval_s?: string | null;
}
interface Kpi { label: string; value: string; chg: string }
interface AgendaRow { date: string; day: string; time: string; ccy: string; title: string; kind: "holiday" | "cb" | "event" }
export interface PresjekDoc {
  key: string; title: string; from: string; to: string; generated_at: string;
  usd: { text: string; tone: number; head?: string; kpis?: Kpi[]; as_of?: string | null };
  week: { head: string; holidays: string[]; events: string[]; agenda?: AgendaRow[] };
  focus: Pair[];
  avoid: { symbol: string; flag: string; why: string }[];
  oil: string | null; oil_kpi?: Kpi | null; rule: string; note: string; weeks: string[];
}

function weekLabel(key: string, cur: string) {
  const [y, w] = key.split("-W");
  return key === cur ? `Ovaj tjedan · ${Number(w)}.` : `${Number(w)}. tjedan ${y}.`;
}
const span = (title: string) => title.split("|").pop()?.trim() ?? title;
const ddmm = (iso: string) => { const [, m, d] = iso.split("-"); return `${Number(d)}.${Number(m)}.`; };
const H = ({ children }: { children: string }) => <div className="presjek-h">{children}</div>;

/** Weekly market note at the bottom of Pregled; every earlier week stays readable. */
export function Presjek() {
  const [week, setWeek] = useState<string | null>(null);
  const { data: cur, error: curErr } = useQuery({ queryKey: ["presjek", "cur"], queryFn: () => api<PresjekDoc>("/api/news-desk/presjek"), refetchInterval: 900_000 });
  const { data: old, error } = useQuery({
    queryKey: ["presjek", week], enabled: !!week && week !== cur?.key,
    queryFn: () => api<PresjekDoc>(`/api/news-desk/presjek?week=${week}`),
  });
  const d = week && week !== cur?.key ? old : cur;
  const kpis = [...(d?.usd.kpis ?? []), ...(d?.oil_kpi ? [d.oil_kpi] : [])];
  const tone = d?.usd.tone ?? 0;
  return (
    <Panel
      title="Presjek tržišta"
      sub={d ? span(d.title) : "tjedno"}
      right={cur?.weeks?.length ? (
        <select aria-label="Tjedan" value={week ?? cur.key} onChange={(e) => setWeek(e.target.value)}>
          {cur.weeks.map((k) => <option key={k} value={k}>{weekLabel(k, cur.key)}</option>)}
        </select>
      ) : null}
    >
      {!d ? <div className="nodata">{error || curErr ? "Za taj tjedan nema presjeka (nema podataka)." : "Učitavanje…"}</div> : (
        <div className="presjek" data-testid="presjek">
          <div className="presjek-lead">
            <span className={`tag ${tone > 0 ? "green" : tone < 0 ? "red" : "blue"}`}>{tone > 0 ? "USD jača" : tone < 0 ? "USD slabi" : "USD bez smjera"}</span>
            <span>{d.usd.head ? d.usd.head.replace(/^USD (jača|slabi|bez jasnog smjera) – /, "") : d.usd.text}</span>
          </div>
          {kpis.length ? (
            <div className="kpis presjek-kpis">
              {kpis.map((k) => (
                <div className="kpi" key={k.label}>
                  <div className="l">{k.label}</div>
                  <div className="v">{k.value}</div>
                  <div className="s">{k.chg} · 20 dana</div>
                </div>
              ))}
            </div>
          ) : null}
          {d.usd.as_of ? <div className="dim small" style={{ marginTop: 4 }}>FRED, zadnji podatak {d.usd.as_of}</div> : null}

          <div style={{ marginTop: 18 }}>
            <H>Parovi u fokusu</H>
              {d.focus.length ? (
                <table className="t" data-testid="presjek-focus">
                  <thead><tr><th>Par</th><th>Bias</th><th className="n">Zona</th><th className="n">Ciljevi</th><th className="n">Poništenje</th></tr></thead>
                  <tbody>{d.focus.map((p) => {
                    const sell = p.dir < 0;
                    return (
                      <tr key={p.symbol} data-testid={`presjek-${p.symbol}`}>
                        <td>
                          <b>{p.symbol}</b>
                          <div className="dim small">{p.tf_s ?? p.lines[1] ?? ""}</div>
                          {p.why ? <div className="muted small">{p.why}</div> : null}
                        </td>
                        <td><span className={`tag ${sell ? "red" : "green"}`}>{sell ? "SELL bias" : "BUY bias"}</span></td>
                        <td className="n">{p.zone_s ?? <span className="dim">nema otvorene zone</span>}</td>
                        <td className="n">{p.targets_s?.length ? p.targets_s.map((t) => <div key={t}>{t}</div>) : <span className="dim">—</span>}</td>
                        <td className="n">{p.inval_s ?? "—"}</td>
                      </tr>
                    );
                  })}</tbody>
                </table>
              ) : <div className="nodata">Nijedan par nema jasan smjer na stvarnim cijenama: ovaj tjedan bez ideja.</div>}
          </div>
          <div className="presjek-grid">
            <div>
              <H>Kalendar tjedna</H>
              <div className="muted small" style={{ marginBottom: 6 }}>{d.week.head}</div>
              {d.week.agenda ? (
                d.week.agenda.length ? (
                  <table className="t" data-testid="presjek-agenda">
                    <tbody>{d.week.agenda.map((e, i) => (
                      <tr key={`${e.date}-${e.time}-${i}`}>
                        <td className="mono small" style={{ whiteSpace: "nowrap" }}>{e.day} {ddmm(e.date)}</td>
                        <td className="mono small">{e.time || "cijeli dan"}</td>
                        <td>{e.kind === "holiday" ? <span className="tag amber">praznik</span> : e.kind === "cb" ? <span className="tag red">{e.ccy} · SB</span> : <span className="tag">{e.ccy}</span>}</td>
                        <td>{e.title}</td>
                      </tr>
                    ))}</tbody>
                  </table>
                ) : <div className="nodata">Nema važnih objava.</div>
              ) : (
                <ul style={{ margin: 0, paddingLeft: 18 }}>
                  {[...d.week.holidays, ...d.week.events].map((e) => <li key={e}>{e}</li>)}
                </ul>
              )}
            </div>
              {d.avoid.length ? (
                <div>
                  <H>Izbjegavati</H>
                  <table className="t" data-testid="presjek-avoid">
                    <tbody>{d.avoid.map((a) => (
                      <tr key={a.symbol}><td style={{ width: 110 }}><b>{a.symbol}</b></td><td className="muted">{a.why}</td></tr>
                    ))}</tbody>
                  </table>
                </div>
              ) : null}
          </div>
          <div className="summary info presjek-rule"><b>Pravilo ulaza:</b> {d.rule}</div>
          <div className="dim small">{d.note}</div>
        </div>
      )}
    </Panel>
  );
}
