import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Fragment, useState } from "react";
import { useNavigate } from "react-router-dom";
import { api, post } from "../lib/api";
import type { Analysis } from "../lib/desk";
import { hhmm } from "../lib/desk";
import { fmtPrice } from "../lib/format";
import { DemoTag, Panel } from "./Shell";
import { Meaning } from "./Meaning";

interface Opp {
  symbol: string; name: string; asset_class: string; kind: string; price: number; score: number; tech: number | null; fund: number | null;
  news_total: number | null; why: string[]; risks: string[]; is_demo: boolean; followed: boolean;
  allocation: { max_fraction: number; max_amount: number; rule: string };
}
interface Resp { at: string | null; items: Opp[]; n_real: number; n_demo: number; rules: string; notify: boolean; note: string }
const CLS: Record<string, string> = { stock: "dionica", etf: "ETF", index: "indeks", metal: "sirovina", crypto: "kripto" };

interface Puls {
  components: Record<string, number | null>; total: number | null; rec: string; confidence: string;
  reasons: { tone: string; text: string; source: string; url: string | null; time: string | null }[]; risks: string[];
  news?: { time: string; title: string; source: string; url: string | null; impact: string; sentiment: number; kind: string; meaning?: string | null }[];
}
const IMPACT: Record<string, number> = { high: 0, medium: 1, low: 2 };
const COMP: Record<string, string> = { macro: "Makro", micro: "Fundamenti tvrtke / coina", news: "Ton vijesti", cot: "COT pozicioniranje" };

/** Detail of one opportunity: why invest, the latest most important news, fundamentals, long-term risk, how much. */
export function OpportunityDetail({ o, onClose }: { o: Opp; onClose: () => void }) {
  const nav = useNavigate();
  const qc = useQueryClient();
  const { data: p } = useQuery({ queryKey: ["news-desk", "detail", o.symbol], queryFn: () => api<Puls>(`/api/news-desk/${o.symbol}`) });
  const { data: an } = useQuery({ queryKey: ["desk", "analysis", o.symbol], queryFn: () => api<Analysis>(`/api/desk/analysis/${o.symbol}`) });
  const follow = useMutation({ mutationFn: () => post(`/api/favorites/${o.symbol}`), onSuccess: () => qc.invalidateQueries({ queryKey: ["opportunities"] }) });
  const news = [...(p?.news ?? [])].sort((a, b) => (IMPACT[a.impact] ?? 3) - (IMPACT[b.impact] ?? 3) || b.time.localeCompare(a.time)).slice(0, 8);
  const lt = an?.risk.long_term;
  return (
    <div role="dialog" aria-modal="true" aria-label={`Prilika ${o.symbol}`} onClick={onClose}
      style={{ position: "fixed", inset: 0, background: "rgba(0,0,0,.6)", zIndex: 50, display: "flex", justifyContent: "flex-end" }}>
      <div onClick={(e) => e.stopPropagation()} style={{ width: "min(760px, 100%)", height: "100%", overflowY: "auto", background: "var(--bg)", borderLeft: "1px solid var(--border)", padding: 20 }}>
        <div className="row between">
          <div>
            <div className="eyebrow">PRILIKA ZA ULAGANJE · {CLS[o.asset_class] ?? o.asset_class}</div>
            <div style={{ fontSize: 24, fontWeight: 500 }}>{o.name} <span className="mono dim" style={{ fontSize: 16 }}>{o.symbol}</span></div>
            <div className="row" style={{ gap: 6, marginTop: 4 }}><span className="mono">{fmtPrice(o.price)}</span><DemoTag show={o.is_demo} />{o.followed ? <span className="tag amber">pratiš</span> : null}</div>
          </div>
          <div style={{ textAlign: "right" }}><div className="mono up" style={{ fontSize: 30 }}>{o.score.toFixed(0)}</div><div className="dim small">ocjena /100</div><button className="btn" style={{ marginTop: 6 }} onClick={onClose}>Zatvori ✕</button></div>
        </div>

        <Panel title="Zašto uložiti" style={{ marginTop: 16 }}>
          {o.why.map((w, i) => <div key={i} className="reason good">{w}</div>)}
          {(p?.reasons ?? []).filter((r) => r.tone === "good").map((r, i) => (
            <div key={`p${i}`} className="reason good"><span>{r.url ? <a href={r.url} target="_blank" rel="noreferrer noopener" style={{ color: "inherit" }}>{r.text}</a> : r.text} <span className="dim small mono">· {r.source}</span></span></div>
          ))}
        </Panel>

        <Panel title="Najnovije i najvažnije vijesti" sub="prvo visok utjecaj, zatim najnovije" style={{ marginTop: 12 }}>
          {news.length ? news.map((n, i) => (
            <div key={i} className="row" style={{ gap: 8, padding: "6px 0", borderBottom: "1px solid var(--border)", alignItems: "flex-start" }}>
              <span className="mono dim small" style={{ width: 92, flexShrink: 0 }}>{new Date(n.time).toLocaleDateString("hr-HR")} {hhmm(n.time)}</span>
              <span className="grow">{n.url ? <a href={n.url} target="_blank" rel="noreferrer noopener" style={{ color: "var(--text)" }}>{n.title}</a> : n.title} <span className="dim small">· {n.source}</span><Meaning text={n.meaning} /></span>
              <span className={`tag ${n.impact === "high" ? "red" : n.impact === "medium" ? "amber" : ""}`}>{n.impact === "high" ? "važno" : n.impact === "medium" ? "srednje" : "nisko"}</span>
              <span className={`tag ${n.sentiment > 0 ? "green" : n.sentiment < 0 ? "red" : ""}`}>{n.sentiment > 0 ? "za rast" : n.sentiment < 0 ? "za pad" : "neutralno"}</span>
            </div>
          )) : <div className="nodata">nema povezanih vijesti u zadnjih 7 dana (za vijesti o tvrtkama dodaj FINNHUB_API_KEY)</div>}
        </Panel>

        <div className="grid g2" style={{ marginTop: 12 }}>
          <Panel title="Fundamenti i makro" right={p?.total != null ? <span className="mono">{p.total > 0 ? "+" : ""}{p.total.toFixed(1)}</span> : undefined}>
            {Object.entries(p?.components ?? {}).map(([k, v]) => (
              <div key={k} className="row between small" style={{ padding: "3px 0" }}><span className="muted">{COMP[k] ?? k}</span><span className={`mono ${v == null ? "dim" : v > 0 ? "up" : v < 0 ? "down" : ""}`}>{v == null ? "nema podataka" : `${v > 0 ? "+" : ""}${v.toFixed(1)}`}</span></div>
            ))}
            {(an?.fundamentals.items ?? []).slice(0, 5).map((f, i) => <div key={i} className="reason info small">{f.label}</div>)}
          </Panel>
          <Panel title="Rizik dugoročno" right={lt?.applicable ? <span className={`tag ${lt.level === "Nizak" ? "green" : lt.level === "Srednji" ? "amber" : "red"}`}>{lt.level}</span> : undefined}>
            {(lt?.reasons ?? []).map((x, i) => <div key={i} className={`reason ${x.tone} small`}>{x.text}</div>)}
            <div className="eyebrow" style={{ marginTop: 10, color: "var(--amber)" }}>Na što paziti</div>
            {[...o.risks, ...(p?.risks ?? [])].filter((v, i, arr) => arr.indexOf(v) === i).slice(0, 5).map((r, i) => <div key={i} className="reason warn small">{r}</div>)}
          </Panel>
        </div>

        <Panel title="Koliko uložiti" style={{ marginTop: 12 }}>
          <div className="reason info">Najviše {(o.allocation.max_fraction * 100).toFixed(0)} % računa u ovu poziciju ({o.allocation.max_amount.toLocaleString("hr-HR")}). {o.allocation.rule}</div>
          <div className="reason info">Postupno ulaganje (npr. mjesečni DCA) smanjuje rizik krivog trenutka. Podsjetnik možeš postaviti u Račun → Portfelj i dnevnik.</div>
        </Panel>

        <div className="row wrap" style={{ gap: 8, marginTop: 14 }}>
          {!o.followed ? <button className="btn go" onClick={() => follow.mutate()} disabled={follow.isPending}>{follow.isSuccess ? "Pratiš ✓" : "Prati (obavijesti)"}</button> : null}
          <button className="btn" onClick={() => nav(`/trzista/${o.symbol}`)}>Detalj instrumenta i alarmi</button>
          <button className="btn" onClick={() => nav(`/chart?s=${o.symbol}&tf=D`)}>Chart</button>
        </div>
        <div className="footnote">Nije financijski savjet. Vijesti su javne i cijena ih često već sadrži.</div>
      </div>
    </div>
  );
}

/** "Trenutne prilike za ulaganje": the best current opportunities as cards (real prices first, then DEMO). */
export function TopOpportunities({ cls = "sve" }: { cls?: string } = {}) {
  const qc = useQueryClient();
  const { data } = useQuery({ queryKey: ["opportunities"], queryFn: () => api<Resp>("/api/opportunities"), refetchInterval: 300_000 });
  const follow = useMutation({ mutationFn: (s: string) => post(`/api/favorites/${s}`), onSuccess: () => qc.invalidateQueries({ queryKey: ["opportunities"] }) });
  const inCls = (data?.items ?? []).filter((i) => cls === "sve" || i.asset_class === cls);
  const best = inCls.filter((i) => !i.is_demo).slice(0, 6);  // DEMO (synthetic prices) never shown as an opportunity
  const hiddenDemo = inCls.filter((i) => i.is_demo).length;
  const [sel, setSel] = useState<Opp | null>(null);
  return (
    <section style={{ marginBottom: 16 }}>
      <div className="row between" style={{ marginBottom: 10 }}>
        <div>
          <div className="eyebrow">NAJBOLJE PO PRAVILIMA · DIONICE · ETF · INDEKSI · KRIPTO</div>
          <h2 style={{ margin: "4px 0 0", fontSize: 20, fontWeight: 500 }}>Trenutne prilike za ulaganje</h2>
        </div>
        <span className="row" style={{ gap: 6 }}><span className="dim small mono">{data?.at ? new Date(data.at).toLocaleString("hr-HR") : "još nije provjereno"}</span></span>
      </div>
      {best.length ? (
        <div className="m2" style={{ display: "grid", gridTemplateColumns: "repeat(3, minmax(0, 1fr))", gap: 12 }}>
          {best.map((o, i) => (
            <div key={o.symbol} className="panel" style={{ padding: 14, cursor: "pointer", borderColor: i === 0 ? "var(--amber)" : undefined, boxShadow: i === 0 ? "0 0 18px rgba(233,169,74,.12)" : undefined }}
              onClick={() => setSel(o)} role="button">
              <div className="row between">
                <span><span className="mono dim small">#{i + 1}</span> <b style={{ fontSize: 15 }}>{o.symbol}</b></span>
                <span className="mono up" style={{ fontSize: 22 }}>{o.score.toFixed(0)}</span>
              </div>
              <div className="dim small" style={{ whiteSpace: "nowrap", overflow: "hidden", textOverflow: "ellipsis" }}>{o.name} · {CLS[o.asset_class] ?? o.asset_class}</div>
              <div className="mono" style={{ fontSize: 16, marginTop: 6 }}>{fmtPrice(o.price)}</div>
              {o.why.slice(0, 2).map((w, k) => <div key={k} className="reason good small">{w}</div>)}
              <div className="row between" style={{ marginTop: 8, flexWrap: "wrap", gap: 6 }}>
                <span className="row" style={{ gap: 4 }}>{o.followed ? <span className="tag amber">pratiš</span> : <span className="tag">ne pratiš</span>}<DemoTag show={o.is_demo} /></span>
                {!o.followed ? <button className="btn go" onClick={(e) => { e.stopPropagation(); follow.mutate(o.symbol); }}>Prati</button> : <span className="dim small">max {(o.allocation.max_fraction * 100).toFixed(0)} % računa</span>}
              </div>
            </div>
          ))}
        </div>
      ) : <div className="panel nodata">{data?.at ? (cls === "sve" ? "trenutačno nema prilika po pravilima" : `trenutačno nema prilika po pravilima u skupini „${CLS[cls] ?? cls}“`) : "prilike se računaju dvaput dnevno; klikni „Traži sada“ ispod"}</div>}
      {sel ? <OpportunityDetail o={sel} onClose={() => setSel(null)} /> : null}
      {hiddenDemo ? <div className="dim small" style={{ marginTop: 6 }} data-testid="demo-hidden">{hiddenDemo} bez stvarnih cijena (DEMO) nije prikazano.</div> : null}
    </section>
  );
}

export function OpportunitiesPanel({ cls: outer }: { cls?: string } = {}) {
  const qc = useQueryClient();
  const { data } = useQuery({ queryKey: ["opportunities"], queryFn: () => api<Resp>("/api/opportunities"), refetchInterval: 300_000 });
  const run = useMutation({ mutationFn: () => post("/api/opportunities/run"), onSuccess: () => qc.invalidateQueries({ queryKey: ["opportunities"] }) });
  const toggle = useMutation({
    mutationFn: (v: boolean) => api("/api/opportunities/settings", { method: "PUT", body: JSON.stringify({ notify: v }) }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["opportunities"] }),
  });
  const follow = useMutation({ mutationFn: (s: string) => post(`/api/favorites/${s}`), onSuccess: () => { qc.invalidateQueries({ queryKey: ["watchlist"] }); run.mutate(); } });
  const [own, setCls] = useState("sve");
  const cls = outer ?? own;
  const [open, setOpen] = useState<string | null>(null);
  const [sel, setSel] = useState<Opp | null>(null);
  const [showDemo, setShowDemo] = useState(false);
  const inCls = (data?.items ?? []).filter((i) => cls === "sve" || i.asset_class === cls);
  const nDemo = inCls.filter((i) => i.is_demo).length;
  const items = showDemo ? inCls : inCls.filter((i) => !i.is_demo);
  return (
    <Panel title="Sve prilike" sub="i za instrumente koje ne pratiš · dionice, ETF, indeksi, kripto" style={{ marginBottom: 16 }}
      right={
        <span className="row" style={{ gap: 8 }}>
          <label className="row" style={{ margin: 0, gap: 6, cursor: "pointer" }}>
            <input type="checkbox" checked={!!data?.notify} onChange={(e) => toggle.mutate(e.target.checked)} style={{ width: 16, minHeight: 16 }} />
            <span className="mono small">push za prilike</span>
          </label>
          <button className="btn" onClick={() => run.mutate()} disabled={run.isPending}>{run.isPending ? "Tražim…" : "Traži sada"}</button>
        </span>
      }>
      <div className="row between wrap" style={{ marginBottom: 8, gap: 8 }}>
        {outer === undefined ? <div className="seg">{[["sve", "Sve"], ["stock", "Dionice"], ["etf", "ETF"], ["index", "Indeksi"], ["crypto", "Kripto"]].map(([k, l]) => <button key={k} className={cls === k ? "on" : ""} onClick={() => setCls(k)}>{l}</button>)}</div> : <span />}
        <span className="dim small mono">{data?.at ? `zadnja provjera ${new Date(data.at).toLocaleString("hr-HR")}` : "još nije pokrenuto"} · stvarnih {data?.n_real ?? 0}{nDemo ? <> · <button className="btn sm" onClick={() => setShowDemo(!showDemo)}>{showDemo ? "Sakrij DEMO" : `Prikaži DEMO (${nDemo})`}</button></> : null}</span>
      </div>
      {items.length ? (
        <table className="t">
          <thead><tr><th>Instrument</th><th>Vrsta</th><th>Zašto</th><th className="n">Cijena</th><th className="n">Ocjena</th><th /></tr></thead>
          <tbody>
            {items.slice(0, 25).map((o) => (
              <Fragment key={o.symbol}>
                <tr className="click" onClick={() => setOpen(open === o.symbol ? null : o.symbol)}>
                  <td><b>{o.symbol}</b> <span className="dim small">{o.name}</span> {o.followed ? <span className="tag amber">pratiš</span> : <span className="tag">ne pratiš</span>} <DemoTag show={o.is_demo} /></td>
                  <td className="small">{CLS[o.asset_class] ?? o.asset_class} · {o.kind}</td>
                  <td className="small muted" style={{ whiteSpace: "normal", maxWidth: 360 }}>{o.why[0]}</td>
                  <td className="n">{fmtPrice(o.price)}</td>
                  <td className="n up" style={{ fontSize: 15 }}>{o.score.toFixed(0)}</td>
                  <td className="n">
                    <span className="row" style={{ gap: 4, justifyContent: "flex-end" }}>
                      {!o.followed ? <button className="btn go" onClick={(e) => { e.stopPropagation(); follow.mutate(o.symbol); }}>Prati</button> : null}
                      <button className="btn" onClick={(e) => { e.stopPropagation(); setSel(o); }}>Zašto?</button>
                    </span>
                  </td>
                </tr>
                {open === o.symbol ? (
                  <tr>
                    <td colSpan={6} style={{ whiteSpace: "normal", height: "auto", padding: "8px 8px 12px" }}>
                      <div className="grid g2">
                        <div>{o.why.map((w, i) => <div key={i} className="reason good">{w}</div>)}</div>
                        <div>
                          {o.risks.map((w, i) => <div key={i} className="reason warn">{w}</div>)}
                          <div className="reason info">Najviše {(o.allocation.max_fraction * 100).toFixed(0)} % računa ({o.allocation.max_amount.toLocaleString("hr-HR")}). {o.allocation.rule}</div>
                        </div>
                      </div>
                    </td>
                  </tr>
                ) : null}
              </Fragment>
            ))}
          </tbody>
        </table>
      ) : <div className="nodata">{data?.at ? "trenutačno nema prilika po pravilima" : "klikni „Traži sada“ ili pričekaj noćnu provjeru"}</div>}
      {sel ? <OpportunityDetail o={sel} onClose={() => setSel(null)} /> : null}
      <div className="row" style={{ gap: 6, marginTop: 8 }}><span className="dim small">{data?.rules}</span></div>
      {showDemo && nDemo ? <div className="dim small" style={{ marginTop: 4 }}>DEMO = sintetičke cijene (izvor za taj element nije spojen); nikad se ne šalju kao push.</div> : null}
    </Panel>
  );
}
