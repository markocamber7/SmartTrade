import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect, useState } from "react";
import { DemoTag, Panel } from "../components/Shell";
import { CongressPanel } from "../components/Tools";
import { api, post } from "../lib/api";
import { hhmm } from "../lib/desk";
import { fmtPct } from "../lib/format";
import { Meaning } from "../components/Meaning";

export interface Assess {
  symbol: string; name: string; asset_class: string; price: number | null; change_1d: number | null; is_demo: boolean;
  components: { macro: number | null; micro: number | null; news: number | null; cot?: number | null }; weights: Record<string, number>;
  total: number | null; rec: "KUPI" | "DRZI" | "PRODAJ" | "NEMA"; confidence: string;
  reasons: { tone: string; text: string; source: string; url: string | null; time: string | null }[]; risks: string[];
  n_news: number; n_scored: number; macro_status: string;
  allocation: { max_fraction: number; max_amount: number; etf_core_min: number; rule: string };
  news?: { time: string; title: string; source: string; url: string | null; sentiment: number; impact?: string; kind?: string; meaning?: string | null }[];
}
interface Stats {
  n_recs: number; news_archive_from: string | null; verdict: string; edge: boolean | null; historical_backtest: string;
  horizons: Record<string, { n: number; hit_rate?: number; mean_excess?: number; t?: number | null; split?: Record<string, number> }>;
}
interface Desk {
  symbol: string; selected: Assess; label: Record<string, string>; cards: Assess[];
  modules: { key: string; label: string; value: string; state: string }[];
  radar: { axis: string; v: number | null }[];
  log: { time: string; symbol: string; title: string; source: string; url: string | null; sentiment: number; meaning?: string | null }[];
  stats: Stats; note: string;
}

export const REC_TAG: Record<string, string> = { KUPI: "green", PRODAJ: "red", DRZI: "amber", NEMA: "" };
export const REC_LABEL: Record<string, string> = { KUPI: "KUPI / ULOŽI", DRZI: "DRŽI", PRODAJ: "PRODAJ / IZBJEGAVAJ", NEMA: "NEMA DOVOLJNO PODATAKA" };
const fmtScore = (v: number | null | undefined) => (v === null || v === undefined ? "—" : `${v > 0 ? "+" : ""}${v.toFixed(1).replace(".", ",")}`);

const CX = 606, CY = 131, PW = 220, PH = 40, YS = [20, 76, 132, 188];

function Hub({ d }: { d: Desk }) {
  const s = d.selected;
  const col = s.rec === "KUPI" ? "#6EE7A0" : s.rec === "PRODAJ" ? "#FB7185" : s.rec === "DRZI" ? "#E9A94A" : "#8A93A1";
  const agent = (m: Desk["modules"][number], i: number, side: "L" | "R") => {
    const x = side === "L" ? (i % 2 ? 110 : 30) : 1212 - PW - (i % 2 ? 110 : 30);
    const y = YS[i];
    const hot = m.state === "aktivno";
    const warn = m.state === "upozorenje";
    const off = m.state === "nema";
    const ex = side === "L" ? x + PW : x, ey = y + PH / 2;
    const ang = Math.atan2(ey - CY, ex - CX);
    const tx = CX + Math.cos(ang) * 54, ty = CY + Math.sin(ang) * 54, mx = (ex + tx) / 2;
    const path = `M${ex} ${ey} C ${mx} ${ey}, ${mx} ${ty}, ${tx} ${ty}`;
    return (
      <g key={m.key}>
        <path d={path} fill="none" stroke={hot ? "#E9A94A" : "#243040"} strokeWidth={hot ? 1.6 : 1} strokeDasharray={off ? "2 4" : undefined} />
        {!off ? [0, 1].map((k) => <circle key={k} r={2.2} className="hub-p" fill={hot ? "#E9A94A" : warn ? "#E9C46A" : "#9FE8BF"} style={{ offsetPath: `path('${path}')`, animationDelay: `${-(i * 0.8 + k * 1.7)}s` } as React.CSSProperties} />) : null}
        <rect x={x} y={y} width={PW} height={PH} rx={4} fill={hot ? "#1A150B" : "#10141A"} stroke={hot ? "#E9A94A" : warn ? "#E9C46A" : "#2A3340"} />
        <rect x={side === "L" ? x : x + PW - 2} y={y} width={2} height={PH} fill={hot ? "#E9A94A" : warn ? "#E9C46A" : off ? "#2A3340" : "#4F8FD6"} />
        <text x={x + 14} y={y + 17} fontSize={10} letterSpacing={1.2} fill={hot ? "#E9A94A" : off ? "#566070" : "#B4BCC8"}>{m.label}</text>
        <text x={x + 14} y={y + 31} fontSize={10} fill="#8A93A1">{m.value.length > 32 ? `${m.value.slice(0, 31)}…` : m.value}</text>
      </g>
    );
  };
  return (
    <svg viewBox="0 0 1212 262" width="100%" role="img" aria-label={`Moduli vijesti i fundamenata: preporuka ${REC_LABEL[s.rec]} za ${s.symbol}`} style={{ display: "block", fontFamily: "JetBrains Mono, monospace" }}>
      <style>{`@keyframes hubflow{0%{offset-distance:0%;opacity:0}12%{opacity:1}88%{opacity:1}100%{offset-distance:100%;opacity:0}}
        .hub-p{offset-rotate:0deg;animation:hubflow 3.4s linear infinite}@media (prefers-reduced-motion:reduce){.hub-p{animation:none;opacity:0}}`}</style>
      <defs><radialGradient id="ng"><stop offset="0" stopColor={col} stopOpacity=".3" /><stop offset="1" stopColor={col} stopOpacity="0" /></radialGradient></defs>
      <circle cx={CX} cy={CY} r={110} fill="url(#ng)" />
      {[60, 84, 108].map((r, i) => <circle key={r} cx={CX} cy={CY} r={r} fill="none" stroke="#1E2630" strokeDasharray={i === 1 ? "2 5" : undefined} />)}
      {d.modules.slice(0, 4).map((m, i) => agent(m, i, "L"))}
      {d.modules.slice(4, 8).map((m, i) => agent(m, i, "R"))}
      <circle cx={CX} cy={CY} r={52} fill="#0B0E12" stroke={col} strokeWidth={1.5} />
      <text x={CX} y={CY - 14} textAnchor="middle" fontSize={9} letterSpacing={1.4} fill="#8A93A1">PREPORUKA</text>
      <text x={CX} y={CY + 3} textAnchor="middle" fontSize={s.rec === "NEMA" ? 10 : 13} fontWeight={500} fill={col}>{s.rec === "NEMA" ? "NEMA PODATAKA" : s.rec === "DRZI" ? "DRŽI" : s.rec}</text>
      <text x={CX} y={CY + 18} textAnchor="middle" fontSize={10} fill="#E9ECEF">{s.symbol} · {fmtScore(s.total)}</text>
      <text x={CX} y={CY + 30} textAnchor="middle" fontSize={8} fill="#8A93A1">sigurnost {s.confidence}</text>
      <text x={CX} y={CY + 80} textAnchor="middle" fontSize={10} fill="#8A93A1">samo vijesti i fundamenti · bez tehnike</text>
    </svg>
  );
}

function Bars3({ a }: { a: Assess }) {
  const rows: [string, number | null, number][] = [["Makro", a.components.macro, a.weights.macro], ["Mikro", a.components.micro, a.weights.micro], ["Vijesti", a.components.news, a.weights.news], ["COT", a.components.cot ?? null, a.weights.cot ?? 0]];
  return (
    <div>
      {rows.map(([k, v, w]) => (
        <div key={k} className="row" style={{ height: 30 }}>
          <span style={{ width: 70 }} className="small">{k}</span>
          <div className="grow" style={{ position: "relative", height: 8, background: "var(--border)", borderRadius: 4 }}>
            <i style={{ position: "absolute", left: "50%", top: -3, width: 1, height: 14, background: "var(--dim)" }} />
            {v !== null ? <i style={{ position: "absolute", top: 0, height: 8, borderRadius: 4, left: v >= 0 ? "50%" : `${50 + (v / 2) * 50}%`, width: `${(Math.abs(v) / 2) * 50}%`, background: v >= 0 ? "var(--green)" : "var(--red)" }} /> : null}
          </div>
          <span className="mono" style={{ width: 48, textAlign: "right" }}>{fmtScore(v)}</span>
          <span className="dim mono small" style={{ width: 56, textAlign: "right" }}>× {w.toFixed(2)}</span>
        </div>
      ))}
      <div className="row between" style={{ marginTop: 6 }}><span className="muted small">Ukupno (ponderirano, -2 do +2)</span><span className="mono" style={{ fontSize: 18 }}>{fmtScore(a.total)}</span></div>
    </div>
  );
}

export function RecPanel({ a, history }: { a: Assess; history?: { time: string; rec: string; score: number | null; price: number | null; outcomes: Record<string, { ret: number; bench: number | null }>; is_demo: boolean }[] }) {
  return (
    <div className="grid g2">
      <Panel title="Vijesti i fundamenti" sub="bez tehničke analize" right={<span className={`tag ${REC_TAG[a.rec]}`}>{REC_LABEL[a.rec]}</span>}>
        <Bars3 a={a} />
        <div className="row" style={{ gap: 6, marginTop: 8 }}><span className="tag">sigurnost: {a.confidence}</span><DemoTag show={a.is_demo} /></div>
        <div className="eyebrow" style={{ marginTop: 12 }}>Razlozi (s izvorima)</div>
        {a.reasons.length ? a.reasons.map((r, i) => (
          <div key={i} className={`reason ${r.tone}`}>
            <span>{r.url ? <a href={r.url} target="_blank" rel="noreferrer noopener" style={{ color: "var(--text-2)" }}>{r.text}</a> : r.text} <span className="dim small mono">· {r.source}{r.time ? ` · ${hhmm(r.time)}` : ""}</span></span>
          </div>
        )) : <div className="muted small">nema podataka — nema izvora za ovaj instrument</div>}
        <div className="eyebrow" style={{ marginTop: 12, color: "var(--amber)" }}>Što može poći krivo</div>
        {a.risks.map((r, i) => <div key={i} className="reason warn">{r}</div>)}
      </Panel>
      <Panel title="Veličina ulaganja i povijest preporuka">
        <div className="kv">
          <span className="k">Najviše po poziciji</span><span className="v">{(a.allocation.max_fraction * 100).toFixed(0)} % · {a.allocation.max_amount.toLocaleString("hr-HR")}</span>
          <span className="k">ETF kao jezgra</span><span className="v">≥ {(a.allocation.etf_core_min * 100).toFixed(0)} % portfelja</span>
        </div>
        <div className="dim small" style={{ marginTop: 6 }}>{a.allocation.rule}</div>
        {history ? (
          <table className="t" style={{ marginTop: 10 }}>
            <thead><tr><th>Vrijeme</th><th>Preporuka</th><th className="n">Ocjena</th><th className="n">1 d</th><th className="n">5 d</th><th className="n">20 d</th></tr></thead>
            <tbody>
              {history.slice(0, 10).map((h, i) => (
                <tr key={i}>
                  <td className="mono small">{new Date(h.time).toLocaleDateString("hr-HR")} {hhmm(h.time)}</td>
                  <td><span className={`tag ${REC_TAG[h.rec]}`}>{h.rec === "DRZI" ? "DRŽI" : h.rec}</span></td>
                  <td className="n">{fmtScore(h.score)}</td>
                  {["1", "5", "20"].map((k) => {
                    const o = h.outcomes?.[k];
                    const ex = o && o.bench !== null ? o.ret - o.bench : null;
                    return <td key={k} className={`n ${ex === null ? "dim" : ex >= 0 ? "up" : "down"}`}>{ex === null ? "čeka" : fmtPct(ex, 1)}</td>;
                  })}
                </tr>
              ))}
            </tbody>
          </table>
        ) : null}
        {history && !history.length ? <div className="nodata">još nema zabilježenih preporuka</div> : null}
        <div className="dim small" style={{ marginTop: 6 }}>Ishodi su prinos naspram indeksa SPY nakon 1, 5 i 20 dana.</div>
      </Panel>
    </div>
  );
}

/** Puls tržišta for one element (news, macro, micro, COT → KUPI / DRŽI / PRODAJ); lives inside the Signali screen. */
export function PulsSection({ symbol, children }: { symbol: string; children?: React.ReactNode }) {
  const qc = useQueryClient();
  const { data: d, isLoading, error } = useQuery({ queryKey: ["news-desk", symbol], queryFn: () => api<Desk>(`/api/news-desk?symbol=${symbol}`), refetchInterval: 120_000 });
  const [w, setW] = useState<Record<string, number> | null>(null);
  useEffect(() => { if (d && !w) setW(d.selected.weights); }, [d, w]);
  const saveW = useMutation({ mutationFn: () => api("/api/news-desk/weights", { method: "PUT", body: JSON.stringify(w) }), onSuccess: () => qc.invalidateQueries({ queryKey: ["news-desk"] }) });
  const runNow = useMutation({ mutationFn: () => post("/api/news-desk/run"), onSuccess: () => qc.invalidateQueries({ queryKey: ["news-desk"] }) });
  const st = d?.stats;
  if (error) return <div className="nodata">nema podataka za {symbol}: {(error as Error).message}</div>;
  return (
    <>
      <div className="row between wrap" style={{ gap: 8, marginBottom: 8 }}>
        <span className="small muted">{d?.note ?? "Vijesti su javne i cijena ih često već sadrži."}</span>
        <button className="btn" onClick={() => runNow.mutate()} disabled={runNow.isPending}>{runNow.isPending ? "Računam…" : "Preračunaj sada"}</button>
      </div>
      <Panel title="Puls tržišta · 8 modula → jedna preporuka" sub={d ? d.symbol : ""} right={<span style={{ color: "var(--green)" }}>● {d ? d.modules.filter((m) => m.state !== "nema").length : 0}/8 RADI</span>} bodyClass="">
        <div style={{ padding: "4px 12px 8px" }}>{d ? <Hub d={d} /> : <div className="nodata" style={{ height: 262 }}>{isLoading ? "Učitavanje…" : "nema podataka"}</div>}</div>
      </Panel>
      <Panel title={`Vijesti za ${symbol} · što znače`} sub="za svaku vijest: kamo obično gura ovaj element i zašto" style={{ marginTop: 16 }}>
        <div data-testid="element-news">
          {(d?.selected.news ?? []).map((n, i) => (
            <div key={i} style={{ padding: "10px 0", borderBottom: "1px solid var(--border)" }}>
              <div className="row between" style={{ gap: 8, alignItems: "flex-start" }}>
                <span style={{ fontWeight: 600 }}>
                  <span style={{ color: n.sentiment > 0 ? "var(--green)" : n.sentiment < 0 ? "var(--red)" : "var(--blue)" }}>●</span>{" "}
                  {n.url ? <a href={n.url} target="_blank" rel="noreferrer noopener" style={{ color: "var(--text)" }}>{n.title}</a> : n.title}
                </span>
                <span className="dim small mono" style={{ whiteSpace: "nowrap" }}>{new Date(n.time).toLocaleString("hr-HR", { day: "2-digit", month: "2-digit", hour: "2-digit", minute: "2-digit" })}</span>
              </div>
              <div className="dim small">{n.source}{n.impact === "high" ? " · visok utjecaj" : ""}{n.kind === "CALENDAR" ? " · najava objave" : ""}</div>
              <Meaning text={n.meaning} />
            </div>
          ))}
          {d && !(d.selected.news ?? []).length ? <div className="nodata">nema podataka — nema povezanih vijesti za {symbol} u zadnjih 7 dana</div> : null}
          {!d ? <div className="nodata">{isLoading ? "Učitavanje…" : "nema podataka"}</div> : null}
        </div>
      </Panel>
      {children}
      <div className="grid g3" style={{ marginTop: 16 }}>
        <Panel title="Ocjene · komponente" right={d?.symbol}>
          {d ? <Bars3 a={d.selected} /> : null}
          {w ? (
            <div style={{ marginTop: 12 }}>
              <div className="eyebrow">Težine (mijenjaš ti)</div>
              {(["macro", "micro", "news", "cot"] as const).map((k) => (
                <div key={k} className="row" style={{ height: 28 }}>
                  <span style={{ width: 70 }} className="small">{k === "macro" ? "Makro" : k === "micro" ? "Mikro" : k === "news" ? "Vijesti" : "COT"}</span>
                  <input type="range" min={0} max={1} step={0.05} value={w[k] ?? 0} onChange={(e) => setW({ ...w, [k]: Number(e.target.value) })} style={{ minHeight: 0, padding: 0 }} aria-label={`Težina ${k}`} />
                  <span className="mono small" style={{ width: 40, textAlign: "right" }}>{(w[k] ?? 0).toFixed(2)}</span>
                </div>
              ))}
              <button className="btn" onClick={() => saveW.mutate()} disabled={saveW.isPending}>Spremi težine</button>
            </div>
          ) : null}
        </Panel>
        <Panel title="Provjera preporuka" sub="papirno praćenje naspram SPY" right={st?.edge === false ? <span className="tag red">bez prednosti</span> : st?.edge ? <span className="tag green">prednost</span> : <span className="tag">čeka podatke</span>}>
          <table className="t">
            <thead><tr><th>Horizont</th><th className="n">n</th><th className="n">Točnost</th><th className="n">Ø višak prinosa</th></tr></thead>
            <tbody>
              {["1", "5", "20"].map((h) => {
                const x = st?.horizons[h];
                return <tr key={h}><td>{h} d</td><td className="n">{x?.n ?? 0}</td><td className="n">{x?.hit_rate == null ? "—" : `${Math.round(x.hit_rate * 100)} %`}</td><td className={`n ${(x?.mean_excess ?? 0) >= 0 ? "" : "down"}`}>{x?.mean_excess == null ? "—" : fmtPct(x.mean_excess, 2)}</td></tr>;
              })}
            </tbody>
          </table>
          <div className={`summary ${st?.edge ? "good" : st?.edge === false ? "bad" : "info"}`} style={{ marginTop: 10, padding: "8px 12px" }}>{st?.verdict}</div>
          <div className="dim small" style={{ marginTop: 8 }}>{st?.historical_backtest} Arhiva vijesti od: {st?.news_archive_from ? new Date(st.news_archive_from).toLocaleDateString("hr-HR") : "nema podataka"}. Zabilježeno preporuka: {st?.n_recs ?? 0}.</div>
        </Panel>
        <Panel title="tail -f vijesti.log" right={`${d?.log.length ?? 0} redaka`}>
          <div className="mono" style={{ fontSize: 11, maxHeight: 300, overflowY: "auto" }}>
            {(d?.log ?? []).map((e, i) => (
              <div key={i} style={{ padding: "4px 0", borderBottom: "1px solid var(--border)", whiteSpace: "nowrap", overflow: "hidden", textOverflow: "ellipsis" }}>
                <span className="dim">{hhmm(e.time)}</span> <b style={{ color: e.sentiment > 0 ? "var(--green)" : e.sentiment < 0 ? "var(--red)" : "var(--blue)" }}>{e.symbol}</b>{" "}
                {e.url ? <a href={e.url} target="_blank" rel="noreferrer noopener" className="muted">{e.title}</a> : <span className="muted">{e.title}</span>} <span className="dim">· {e.source}</span>
                {e.meaning ? <div style={{ whiteSpace: "normal" }}><Meaning text={e.meaning} /></div> : null}
              </div>
            ))}
            {d && !d.log.length ? <div className="nodata">nema podataka — izvori vijesti nisu vratili stavke</div> : null}
          </div>
        </Panel>
      </div>
      <CongressPanel />
      <div className="footnote">Nije financijski savjet. Vijesti su javne i cijena ih često već sadrži. Aplikacija samo upozorava i šalje push, nikad ne izvršava naloge.</div>
    </>
  );
}
