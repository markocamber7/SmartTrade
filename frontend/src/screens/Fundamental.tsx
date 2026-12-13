import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { HowToRead, Term } from "../components/Term";
import { useState } from "react";
import { useSearchParams } from "react-router-dom";
import { SymbolSearch } from "../components/SymbolSearch";
import { REC_LABEL, REC_TAG } from "./NewsDesk";
import { PageHead, Panel } from "../components/Shell";
import { api, ApiError, DISCLAIMER, post, upload } from "../lib/api";
import { Meaning } from "../components/Meaning";
import { DeepAnalysis } from "../components/DeepAnalysis";

interface Ev {
  t0: string; kind: string; all: string[]; car: Record<string, number | null>; rv_pre: number | null; rv_post: number | null; vr: number | null;
  direction: number; impulse_pct: number; rr: number | null; pattern: string; trades: Record<string, number>;
  ref_month?: string; surprise?: { mm: number; surprise: number; z: number | null } | null; symbol?: string; label?: string;
}
interface Summ { n: number; abs_car30_pct: number | null; impulse_pct: number | null; rr_median: number | null; vr_median: number | null; patterns: Record<string, number>; reversal_share: number | null }
interface Rule { n: number; mean_pct?: number; win?: number; first_half?: number; second_half?: number; p?: number; p_fdr?: number; fdr_ok?: boolean }
interface Model { ok: boolean; n: number; n_test?: number; beta?: number; t_hc3?: number | null; r2?: number; oos_r2?: number | null; oos_accuracy?: number | null; error?: string }
interface Inst { label: string; bar_minutes: number; cost_pct: number; period: string[]; n_events: number; overall: Summ; by_kind: Record<string, Summ>; rules: Record<string, Rule>; cpi_model: Model; events: Ev[] }
interface FA {
  generated_at?: string; error?: string; instruments: Record<string, Inst>; labels?: Record<string, string>; verdicts?: Record<string, { passed: boolean }>;
  upcoming?: { t0: string; kind: string; all: string[] }[]; live: Ev[]; forecasts: { n: number; note?: string; models?: Record<string, Model> }; source?: string;
}

const RULE_HR: Record<string, string> = { prati_30: "Prati 5-min impuls, izlaz 30 min", prati_60: "Prati, izlaz 60 min", blijedi_30: "Blijedi (suprotno), izlaz 30 min", blijedi_60: "Blijedi, izlaz 60 min" };
const PAT_HR: Record<string, string> = { A: "A · bikovski spike → preokret", B: "B · medvjeđi spike → preokret", C: "C · nastavak", "djelomičan": "djelomičan povrat" };
const p3 = (v: number | null | undefined) => (v === null || v === undefined ? "—" : `${v > 0 ? "+" : ""}${v.toFixed(3)} %`);

function MacroEvents() {
  const { data, isLoading } = useQuery({ queryKey: ["fa"], queryFn: () => api<FA>("/api/fundamental"), refetchInterval: 120_000 });
  const syms = Object.keys(data?.instruments ?? {});
  const [sym, setSym] = useState<string | null>(null);
  const cur = sym ?? syms[0];
  const inst = cur ? data?.instruments[cur] : undefined;
  const label = (k: string) => data?.labels?.[k] ?? k;
  return (
    <div className="qf-scroll">
      <div className="small muted" style={{ marginBottom: 10 }}>Kako zlato i BTC reagiraju na US makro objave (CPI, NFP, PPI, PCE, maloprodaja, BDP, JOLTS, zahtjevi, FOMC): spike i preokret, volatilnost prije i poslije, CPI model.</div>
      {isLoading ? <div className="nodata">Učitavam…</div> : null}
      {data?.error ? <div className="nodata">{data.error}</div> : null}
      {data && syms.length ? (
        <>
          <div className="row wrap" style={{ gap: 8, marginBottom: 12 }}>
            <div className="seg" style={{ flexWrap: "wrap", maxWidth: "100%" }}>{syms.map((s) => <button key={s} className={s === cur ? "on" : ""} onClick={() => setSym(s)}>{s}</button>)}</div>
            <span className="dim small">{inst?.label} · {inst?.period.join(" → ")} · trošak po tradeu {inst?.cost_pct.toFixed(3)} % (3 × normalni spread oko vijesti)</span>
          </div>
          {inst ? <InstView inst={inst} label={label} /> : null}
          <Panel title="Pravila trgovanja: presuda (unaprijed zapisani kriteriji)" sub="n ≥ 30, Ø > 0 na svakom instrumentu i u obje polovice, BH-FDR p < 0,05">
            <div className="row wrap" style={{ gap: 8 }}>
              {Object.entries(data.verdicts ?? {}).map(([k, v]) => <span key={k} className={`tag ${v.passed ? "green" : "red"}`}>{RULE_HR[k]}: {v.passed ? "PROLAZI (NEPOTVRĐENO)" : "NE PROLAZI"}</span>)}
            </div>
          </Panel>
        </>
      ) : null}
      {data ? <ModelPanel data={data} /> : null}
      <div className="grid" style={{ gridTemplateColumns: "repeat(auto-fit, minmax(340px, 1fr))", marginTop: 16 }}>
        <Panel title="Nadolazeće objave" sub="FRED kalendar, tvoje lokalno vrijeme">
          {data?.upcoming?.length ? (
            <table className="t"><tbody>{data.upcoming.map((u) => (
              <tr key={u.t0}><td className="n">{new Date(u.t0).toLocaleString("hr-HR", { weekday: "short", day: "2-digit", month: "2-digit", hour: "2-digit", minute: "2-digit" })}</td><td>{u.all.map(label).join(" + ")}</td></tr>))}
            </tbody></table>
          ) : <div className="nodata">nema podataka</div>}
        </Panel>
        <LivePanel live={data?.live ?? []} label={label} />
      </div>
      <ExplainPanel />
      <div className="dim small" style={{ marginTop: 12 }}>{data?.source} · {DISCLAIMER}</div>
    </div>
  );
}

function InstView({ inst, label }: { inst: Inst; label: (k: string) => string }) {
  const [sel, setSel] = useState<Ev | null>(null);
  const o = inst.overall;
  const evs = [...inst.events].reverse();
  const ev = sel ?? evs[0];
  return (
    <>
      <section className="panel">
        <div className="kpis">
          <div className="kpi"><div className="l">Događaja</div><div className="v">{inst.n_events}</div><div className="s">{inst.bar_minutes}-min svijeće</div></div>
          <div className="kpi"><div className="l">Ø |pomak 30 min|</div><div className="v">{o.abs_car30_pct?.toFixed(3)} %</div><div className="s">impuls 0–5 min {o.impulse_pct?.toFixed(3)} %</div></div>
          <div className="kpi"><div className="l">Preokret A/B</div><div className="v">{o.reversal_share !== null ? Math.round(o.reversal_share * 100) : "—"} %</div><div className="s">C nastavak {o.patterns.C} · djelomično {o.patterns["djelomičan"]}</div></div>
          <div className="kpi"><div className="l">Reversal Ratio</div><div className="v">{o.rr_median}</div><div className="s">medijan (&gt; 1 = vrati se preko početka)</div></div>
          <div className="kpi"><div className="l">Volatilnost poslije/prije</div><div className="v">{o.vr_median}×</div><div className="s">VR(30 min), medijan</div></div>
        </div>
      </section>
      <div className="grid" style={{ gridTemplateColumns: "repeat(auto-fit, minmax(340px, 1fr))", marginTop: 16 }}>
        <Panel title="Po vrsti objave">
          <table className="t"><thead><tr><th>Objava</th><th>n</th><th>|30 min|</th><th>impuls</th><th>A/B</th><th>VR</th></tr></thead>
            <tbody>{Object.entries(inst.by_kind).map(([k, s]) => (
              <tr key={k}><td>{label(k)}</td><td className="n">{s.n}</td><td className="n">{s.abs_car30_pct?.toFixed(3)} %</td><td className="n">{s.impulse_pct?.toFixed(3)} %</td>
                <td className="n">{s.reversal_share !== null ? `${Math.round(s.reversal_share * 100)} %` : "—"}</td><td className="n">{s.vr_median}×</td></tr>))}
            </tbody></table>
        </Panel>
        <Panel title="Pravila trgovanja (neto, nakon troškova)">
          <table className="t"><thead><tr><th>Pravilo</th><th>n</th><th>Ø</th><th>win</th><th>1./2. pol.</th><th>FDR p</th></tr></thead>
            <tbody>{Object.entries(inst.rules).map(([k, r]) => (
              <tr key={k}><td className="small">{RULE_HR[k]}</td><td className="n">{r.n}</td><td className={`n ${(r.mean_pct ?? 0) > 0 ? "up" : "down"}`}>{p3(r.mean_pct)}</td>
                <td className="n">{r.win !== undefined ? `${Math.round(r.win * 100)} %` : "—"}</td><td className="n small">{p3(r.first_half)} / {p3(r.second_half)}</td><td className="n">{r.p_fdr?.toFixed(2) ?? "—"}</td></tr>))}
            </tbody></table>
        </Panel>
      </div>
      <div className="grid" style={{ gridTemplateColumns: "repeat(auto-fit, minmax(300px, 1fr))", marginTop: 16 }}>
        <Panel title="Događaji" sub="klikni za graf reakcije">
          <div style={{ maxHeight: 340, overflowY: "auto" }}>
            <table className="t"><tbody>{evs.map((e) => (
              <tr key={e.t0} onClick={() => setSel(e)} style={{ cursor: "pointer", background: ev && e.t0 === ev.t0 ? "var(--hover)" : undefined }}>
                <td className="n small">{e.t0.slice(0, 16).replace("T", " ")}</td><td className="small">{label(e.kind)}</td>
                <td><span className={`tag ${e.pattern === "C" ? "blue" : e.pattern === "A" || e.pattern === "B" ? "amber" : ""}`}>{e.pattern}</span></td>
                <td className={`n small ${(e.car["30"] ?? 0) > 0 ? "up" : "down"}`}>{p3(e.car["30"])}</td></tr>))}
            </tbody></table>
          </div>
        </Panel>
        {ev ? <EventChart e={ev} label={label} /> : null}
      </div>
    </>
  );
}

function EventChart({ e, label }: { e: Ev; label: (k: string) => string }) {
  const pts = [0, 1, 5, 15, 30, 60].map((k) => [k, k === 0 ? 0 : e.car[String(k)]] as [number, number | null]).filter((p): p is [number, number] => p[1] !== null);
  const W = 520, H = 220, P = 34;
  const vals = [...pts.map((p) => p[1]), e.direction * e.impulse_pct, 0];
  const lo = Math.min(...vals), hi = Math.max(...vals);
  const x = (k: number) => P + (k / 60) * (W - 2 * P);
  const y = (v: number) => H - P - ((v - lo) / (hi - lo || 1)) * (H - 2 * P);
  return (
    <Panel title={`${label(e.kind)} · ${new Date(e.t0).toLocaleString("hr-HR")}`} sub={`${PAT_HR[e.pattern] ?? e.pattern} · RR ${e.rr ?? "—"} · VR ${e.vr ?? "—"}×${e.surprise ? ` · CPI ${e.ref_month}: m/m ${e.surprise.mm}, PROXY iznenađenje ${e.surprise.surprise} (Z ${e.surprise.z ?? "—"})` : ""}`}>
      <svg viewBox={`0 0 ${W} ${H}`} style={{ width: "100%", height: "auto" }} role="img" aria-label="Reakcija cijene">
        <rect x={x(0)} width={x(5) - x(0)} y={P / 2} height={H - P} fill="var(--amber-soft)" />
        <text x={x(0) + 2} y={P / 2 + 10} fontSize={9} fill="var(--amber)">impuls 0–5</text>
        <line x1={P} x2={W - P} y1={y(0)} y2={y(0)} stroke="var(--dim)" strokeDasharray="3 3" />
        <line x1={x(0)} x2={x(5)} y1={y(e.direction * e.impulse_pct)} y2={y(e.direction * e.impulse_pct)} stroke="var(--amber)" strokeWidth={2} />
        <text x={x(5) + 3} y={y(e.direction * e.impulse_pct) + 3} fontSize={9} fill="var(--amber)">ekstrem {p3(e.direction * e.impulse_pct)}</text>
        <polyline fill="none" stroke="var(--blue)" strokeWidth={2} points={pts.map(([k, v]) => `${x(k)},${y(v)}`).join(" ")} />
        {pts.map(([k, v]) => <g key={k}><circle cx={x(k)} cy={y(v)} r={3} fill="var(--blue)" /><text x={x(k)} y={H - 10} fontSize={9} textAnchor="middle" fill="var(--dim)">{k}′</text></g>)}
        <text x={2} y={y(hi) + 4} fontSize={9} fill="var(--dim)">{hi.toFixed(2)}%</text>
        <text x={2} y={y(lo)} fontSize={9} fill="var(--dim)">{lo.toFixed(2)}%</text>
      </svg>
      <div className="dim small">Log povrat od zadnje cijene prije objave (P0) do minute k. Žuto: najveći pomak u prvih 5 minuta (impuls).</div>
    </Panel>
  );
}

function ModelPanel({ data }: { data: FA }) {
  const qc = useQueryClient();
  const [file, setFile] = useState<File | null>(null);
  const up = useMutation({
    mutationFn: () => { const fd = new FormData(); fd.append("file", file as File); return upload<{ added: number; total: number }>("/api/fundamental/forecasts", fd); },
    onSuccess: () => qc.invalidateQueries({ queryKey: ["fa"] }),
  });
  const insts = Object.entries(data.instruments);
  return (
    <Panel title="CPI kvantitativni model (Model 1: CAR(0,30) = a + b·Z)" sub="HC3 greške, kronološki 70/30. Autorov vlastiti OOS: točnost 49,19 %, AUC 0,482 (bez ruba)" style={{ marginTop: 16 }}>
      <table className="t"><thead><tr><th>Instrument</th><th>Iznenađenje</th><th>n</th><th>β (t HC3)</th><th>R²</th><th>OOS R²</th><th>OOS točnost smjera</th></tr></thead>
        <tbody>
          {insts.map(([s, i]) => <ModelRow key={s} name={s} kind="PROXY (m/m − prethodni m/m, FRED revidirano)" m={i.cpi_model} />)}
          {Object.entries(data.forecasts.models ?? {}).map(([s, m]) => <ModelRow key={`u${s}`} name={s} kind="tvoje prognoze (A − F)" m={m} />)}
        </tbody></table>
      <div className="small" style={{ marginTop: 8 }}>
        Besplatnog povijesnog konsenzusa (prognoze analitičara) nema, pa je zadani model PROXY i ne može se usporediti s prognozom tržišta.
        Model 2 sa slajdova (ΔDXY, ΔUS2Y) traži minutne podatke dolarskog indeksa i 2-godišnjeg prinosa, a njih nemamo → nema podataka.
      </div>
      <form className="row wrap" style={{ gap: 8, marginTop: 10 }} onSubmit={(e) => { e.preventDefault(); if (file) up.mutate(); }}>
        <span className="small">Učitaj prognoze (CSV: <span className="mono">date,actual,forecast,event</span>, npr. <span className="mono">2025-06-11,0.1,0.2,cpi</span>):</span>
        <input type="file" accept=".csv,text/csv" onChange={(e) => setFile(e.target.files?.[0] ?? null)} aria-label="CSV prognoza" />
        <button className="btn" disabled={!file || up.isPending}>{up.isPending ? "Šaljem…" : "Učitaj"}</button>
        <span className="dim small">{data.forecasts.n ? `${data.forecasts.n} prognoza spremljeno` : data.forecasts.note}</span>
      </form>
      {up.error ? <div className="down small">{up.error instanceof ApiError ? up.error.message : "Greška"}</div> : null}
    </Panel>
  );
}

function ModelRow({ name, kind, m }: { name: string; kind: string; m: Model }) {
  return (
    <tr>
      <td>{name}</td><td className="small">{kind}</td><td className="n">{m.n}{m.n_test ? ` (test ${m.n_test})` : ""}</td>
      {m.ok ? (
        <>
          <td className="n">{m.beta} ({m.t_hc3 ?? "—"})</td><td className="n">{m.r2}</td><td className="n">{m.oos_r2 ?? "—"}</td>
          <td className="n">{m.oos_accuracy !== null && m.oos_accuracy !== undefined ? `${Math.round(m.oos_accuracy * 100)} %` : "—"}</td>
        </>
      ) : <td colSpan={4} className="dim">{m.error ?? "premalo podataka"}</td>}
    </tr>
  );
}

function LivePanel({ live, label }: { live: Ev[]; label: (k: string) => string }) {
  const qc = useQueryClient();
  const r = useMutation({ mutationFn: () => post<{ added: number }>("/api/fundamental/refresh"), onSuccess: () => qc.invalidateQueries({ queryKey: ["fa"] }) });
  const rows = [...live].reverse().slice(0, 30);
  return (
    <Panel title="Stalna analiza (nakon svake objave)" sub="zlato (PAXG) i BTC, 1-min Binance, iste mjere kao lab"
      right={<button className="btn ghost" disabled={r.isPending} onClick={() => r.mutate()}>{r.isPending ? "…" : "Izmjeri sad"}</button>}>
      {rows.length ? (
        <div style={{ maxHeight: 300, overflowY: "auto" }}>
          <table className="t"><thead><tr><th>Vrijeme</th><th>Objava</th><th></th><th>Uzorak</th><th>30 min</th><th>VR</th></tr></thead>
            <tbody>{rows.map((e) => (
              <tr key={`${e.t0}${e.symbol}`}><td className="n small">{e.t0.slice(0, 16).replace("T", " ")}</td><td className="small">{e.all.map(label).join(" + ")}</td>
                <td className="small">{e.label}</td><td><span className="tag">{e.pattern}</span></td><td className="n small">{p3(e.car["30"])}</td><td className="n small">{e.vr ?? "—"}×</td></tr>))}
            </tbody></table>
        </div>
      ) : <div className="nodata">još nema izmjerenih objava (radnik mjeri ~1 h nakon objave, gleda zadnjih 14 dana)</div>}
      {r.data ? <div className="dim small">Dodano {r.data.added}.</div> : null}
    </Panel>
  );
}

function ExplainPanel() {
  const items: [string, string][] = [
    ["Faza 1 i Faza 2", "Faza 1 (prvih sekundi do minuta): algoritmi reagiraju na naslov (stvarno vs prognoza), likvidnost se povuče, spread se raširi i nastaje spike. Faza 2 (5–30 min): sudionici pročitaju detalje (revizije, temeljni CPI, struktura), pa se cijena ponovno uskladi: nastavak ili preokret."],
    ["Uzorci A, B, C", "A: bikovski spike pa medvjeđi preokret. B: medvjeđi spike pa bikovski preokret. C: spike, konsolidacija, nastavak. Ovdje su određeni pravilom zapisanim unaprijed: ekstrem u 0–5 min, cijena u 30. minuti."],
    ["Reversal Ratio", "RR = vraćena udaljenost / početni impuls. RR > 1 znači da se cijena vratila preko razine prije objave. Prozori su fiksni da se ne bi „namještali“ nakon gledanja grafa."],
    ["Standardizirano iznenađenje", "Z = (A − F)/σ: isto iznenađenje od 0,1 % znači više kad su iznenađenja inače mala. σ se računa samo iz prošlih objava (proširujući prozor, pomaknut za 1)."],
    ["Mikrostruktura", "Andersen i sur. 2003 (vijesti i tečajevi u realnom vremenu), Elder i sur. 2012 (futuresi na makro objave), Christie-David i sur. 2000, Osler 2005 (stop-loss kaskade pojačavaju skokove). Zaključak literature: reakcija je brza (minute), a predvidljivost smjera nakon prvih minuta mala."],
  ];
  return (
    <div className="grid" style={{ gridTemplateColumns: "repeat(auto-fit, minmax(300px, 1fr))", marginTop: 16 }}>
      {items.map(([t, x]) => <Panel key={t} title={t}><div className="small">{x}</div></Panel>)}
    </div>
  );
}

interface FaNews { id: number; time: string; title: string; summary: string | null; source: string; url: string | null; kind: string; impact: string; sentiment: number; is_demo: boolean; meaning?: string | null }
interface FaSym {
  symbol: string; name: string; asset_class: string; price: number | null; change_1d: number | null; is_demo: boolean;
  components: { macro: number | null; micro: number | null; news: number | null; cot?: number | null }; weights: Record<string, number>;
  total: number | null; rec: string; confidence: string; risks: string[]; macro_status: string;
  macro_why: string[]; micro_why: string[]; micro_demo: boolean; cot_why: string[];
  sec: null | { status: string; message?: string; quarter?: string; period_end?: string; form?: string; revenue?: number | null; revenue_yoy?: number | null; net_income?: number | null; net_margin?: number | null; eps_diluted?: number | null; debt_to_equity?: number | null };
  news: FaNews[]; news_days: number; history: { time: string; rec: string; score: number | null; price: number | null }[]; note: string;
}
const sc = (v: number | null | undefined) => (v == null ? "—" : `${v > 0 ? "+" : ""}${v.toFixed(1).replace(".", ",")}`);
const big = (v: number | null | undefined) => (v == null ? "—" : Math.abs(v) >= 1e9 ? `${(v / 1e9).toFixed(1)} mlrd` : Math.abs(v) >= 1e6 ? `${(v / 1e6).toFixed(0)} mil` : v.toLocaleString("hr-HR"));

function Comp({ label, v, why, src }: { label: React.ReactNode; v: number | null | undefined; why: string[]; src: string }) {
  return (
    <div style={{ border: "1px solid var(--border)", borderRadius: 4, padding: 12, background: "var(--panel-2)", minWidth: 0 }}>
      <div className="row between"><span className="eyebrow">{label}</span><span className={`mono ${(v ?? 0) > 0 ? "up" : (v ?? 0) < 0 ? "down" : ""}`} style={{ fontSize: 18 }}>{sc(v)}</span></div>
      {why.length ? <ul className="small" style={{ margin: "8px 0 0 16px", padding: 0, color: "var(--text-2)" }}>{why.map((w) => <li key={w} style={{ marginBottom: 3 }}>{w}</li>)}</ul> : <div className="dim small" style={{ marginTop: 8 }}>nema podataka</div>}
      <div className="dim small" style={{ marginTop: 6 }}>{src}</div>
    </div>
  );
}

function SymbolFA({ symbol }: { symbol: string }) {
  const [days, setDays] = useState(14);
  const [open, setOpen] = useState<number | null>(null);
  const { data: d, isLoading, error } = useQuery({ queryKey: ["fa-sym", symbol, days], queryFn: () => api<FaSym>(`/api/fundamental/symbol/${symbol}?days=${days}`), refetchInterval: 300_000 });
  if (isLoading) return <div className="nodata">Učitavam fundamente za {symbol}…</div>;
  if (error || !d) return <div className="nodata">nema podataka za {symbol}{error ? `: ${(error as Error).message}` : ""}</div>;
  const sec = d.sec;
  return (
    <>
      <section className="panel" style={{ padding: 12 }} data-testid="fa-verdict">
        <div className="row between wrap" style={{ gap: 8 }}>
          <div><div className="eyebrow">{d.asset_class}</div><div style={{ fontSize: 20, fontWeight: 600 }}>{d.name} <span className="dim mono small">{d.symbol}</span></div></div>
          <div className="row wrap" style={{ gap: 8 }}>
            {d.is_demo ? <span className="tag demo">DEMO</span> : null}
            <Term k="rec"><span className={`tag ${REC_TAG[d.rec] ?? ""}`}>{REC_LABEL[d.rec] ?? d.rec}</span></Term>
            <span className="mono"><Term k="fa">ocjena</Term> {sc(d.total)}</span><span className="dim small">pouzdanost: {d.confidence}</span>
          </div>
        </div>
        <div className="small muted" style={{ marginTop: 6 }}>{d.risks.join(" ")}</div>
      </section>
      <div className="grid" style={{ gridTemplateColumns: "repeat(auto-fit, minmax(240px, 1fr))", gap: 12, marginTop: 12 }}>
        <Comp label={<Term k="makro">Makro</Term>} v={d.components.macro} why={d.macro_why} src={`FRED · ${d.macro_status}`} />
        <Comp label={<Term k="mikro">{d.asset_class === "crypto" ? "Mikro (coin)" : "Mikro (tvrtka)"}</Term>} v={d.components.micro} why={d.micro_why} src={d.micro_demo ? "DEMO" : d.asset_class === "crypto" ? "CoinGecko" : "SEC / fundamenti"} />
        <Comp label={<Term k="ton">Vijesti (ton)</Term>} v={d.components.news} why={[`${d.news.length} povezanih vijesti u ${d.news_days} dana`]} src="RSS, središnje banke, Finnhub" />
        <Comp label={<Term k="cot">COT (pozicije velikih)</Term>} v={d.components.cot} why={d.cot_why} src="CFTC" />
      </div>
      {sec ? (
        <Panel title="Financije tvrtke (SEC)" sub={sec.status === "ok" ? `${sec.form ?? ""} · kvartal do ${sec.period_end ?? "—"}` : "SEC EDGAR"} style={{ marginTop: 12 }}>
          {sec.status === "ok" ? (
            <div className="kpis" style={{ border: "1px solid var(--border)", borderRadius: 4 }}>
              <div className="kpi"><div className="l">Prihod</div><div className="v">{big(sec.revenue)}</div><div className="s">g/g {sec.revenue_yoy == null ? "—" : `${(sec.revenue_yoy * 100).toFixed(1)} %`}</div></div>
              <div className="kpi"><div className="l">Neto dobit</div><div className="v">{big(sec.net_income)}</div><div className="s">marža {sec.net_margin == null ? "—" : `${(sec.net_margin * 100).toFixed(1)} %`}</div></div>
              <div className="kpi"><div className="l"><Term k="eps">EPS (razrijeđeni)</Term></div><div className="v">{sec.eps_diluted ?? "—"}</div></div>
              <div className="kpi"><div className="l"><Term k="dug">Dug / kapital</Term></div><div className="v">{sec.debt_to_equity == null ? "—" : sec.debt_to_equity.toFixed(2)}</div></div>
            </div>
          ) : <div className="nodata">{sec.message ?? "nema podataka"} {sec.message?.includes("pročitani") ? "(za SEC treba SEC_USER_AGENT u .env)" : ""}</div>}
        </Panel>
      ) : null}
      <Panel title="Vijesti" sub={`${d.symbol} · povezane vijesti`} style={{ marginTop: 12 }}
        right={<div className="seg">{[3, 14, 30].map((x) => <button key={x} className={days === x ? "on" : ""} onClick={() => setDays(x)}>{x} d</button>)}</div>}>
        {d.news.length ? (
          <div data-testid="fa-news">
            {d.news.map((n) => (
              <div key={n.id} style={{ padding: "10px 0", borderBottom: "1px solid var(--border)" }}>
                <div className="row between" style={{ gap: 8, alignItems: "flex-start" }}>
                  <button onClick={() => setOpen(open === n.id ? null : n.id)} style={{ background: "none", border: "none", padding: 0, textAlign: "left", color: "var(--text)", cursor: "pointer", font: "inherit", fontWeight: 600 }}>
                    <span style={{ color: n.sentiment > 0 ? "var(--green)" : n.sentiment < 0 ? "var(--red)" : "var(--blue)" }}>●</span> {n.title}
                  </button>
                  <span className="dim small mono" style={{ whiteSpace: "nowrap" }}>{new Date(n.time).toLocaleString("hr-HR", { day: "2-digit", month: "2-digit", hour: "2-digit", minute: "2-digit" })}</span>
                </div>
                <div className="dim small">{n.source}{n.impact === "high" ? " · visok utjecaj" : ""}{n.is_demo ? " · DEMO" : ""} · ton {n.sentiment > 0 ? "pozitivan" : n.sentiment < 0 ? "negativan" : "neutralan"}</div>
                <Meaning text={n.meaning} />
                {open === n.id ? (
                  <div style={{ marginTop: 8 }}>
                    <div className="small" style={{ whiteSpace: "pre-wrap", lineHeight: 1.55 }}>{n.summary || "Izvor nije dao sažetak."}</div>
                    {n.url ? <a className="small" href={n.url} target="_blank" rel="noreferrer noopener">Pročitaj cijeli članak kod izvora →</a> : null}
                  </div>
                ) : n.summary ? <div className="small muted" style={{ marginTop: 4 }}>{n.summary.slice(0, 180)}{n.summary.length > 180 ? "…" : ""}</div> : null}
              </div>
            ))}
          </div>
        ) : <div className="nodata">Nema povezanih vijesti u zadnjih {d.news_days} dana (izvori možda nisu dostupni).</div>}
      </Panel>
      {d.history.length ? (
        <Panel title="Povijest ocjene" sub="zadnjih 10 zapisa" style={{ marginTop: 12 }}>
          <table className="t"><thead><tr><th>Vrijeme</th><th>Preporuka</th><th className="n">Ocjena</th><th className="n">Cijena</th></tr></thead>
            <tbody>{d.history.map((h) => <tr key={h.time}><td className="small mono">{new Date(h.time).toLocaleString("hr-HR")}</td><td><span className={`tag ${REC_TAG[h.rec] ?? ""}`}>{REC_LABEL[h.rec] ?? h.rec}</span></td><td className="n">{sc(h.score)}</td><td className="n">{h.price ?? "—"}</td></tr>)}</tbody>
          </table>
        </Panel>
      ) : null}
      <div className="footnote">{d.note}</div>
    </>
  );
}

export function FundamentalScreen() {
  const [sp, setSp] = useSearchParams();
  const symbol = (sp.get("s") ?? "US500").toUpperCase();
  const v = sp.get("v");
  const view = v === "objave" || v === "element" ? v : "dubinska";
  const set = (k: string, v: string) => { const n = new URLSearchParams(sp); n.set(k, v); setSp(n); };
  return (
    <div className="qf-scroll">
      <PageHead eyebrow="ANALIZA · FUNDAMENTI · VIJESTI · MAKRO" title="Fundamentalna analiza"
        lead="Upiši bilo koje tržište (npr. EURUSD, zlato, US100, bitcoin) i vidi zašto bi se cijena mogla kretati." />
      <HowToRead id="fundamentalna">
        <p><Term k="fa">Fundamentalna analiza</Term> gleda <b>zašto</b> bi se cijena kretala: ekonomiju, kamate, inflaciju, vijesti i poslovanje. Graf (tehnička analiza) gleda <b>kada</b>.</p>
        <ul>
          <li><b>Dubinska analiza</b> ima tri dijela: <Term k="makro">Makro</Term> (zašto se kreće), <Term k="opcije">Opcije</Term> (gdje je cijena privučena) i <Term k="orderflow">Order flow</Term> (kada ući). Na dnu su <b>kratkoročni i dugoročni</b> smjer i razine s vjerojatnošću dodira.</li>
          <li><b>Fundamenti i vijesti</b>: svaki dio dobije ocjenu od <b>−2</b> (jako loše za cijenu) do <b>+2</b> (jako dobro). Prosjek daje <Term k="rec">preporuku</Term>: +0,75 ili više = KUPI, −0,75 ili manje = PRODAJ, između = DRŽI.</li>
          <li>Ispod svake ocjene piše <b>zašto</b> (iz kojih podataka). Gdje nema podataka, piše „nema podataka“, ništa se ne izmišlja.</li>
          <li>Sve je opis trenutnog stanja, <Term k="nepotvrdeno">NEPOTVRĐENO</Term>, a ne jamstvo. Klikni na podcrtanu riječ za objašnjenje.</li>
        </ul>
      </HowToRead>
      <section className="panel" style={{ padding: 12, marginBottom: 12 }}>
        <SymbolSearch value={symbol} onPick={(s) => { const n = new URLSearchParams(sp); n.set("s", s); if (view === "objave") n.set("v", "dubinska"); setSp(n); }} />
        <div className="seg" style={{ marginTop: 10 }}>
          <button className={view === "dubinska" ? "on" : ""} onClick={() => set("v", "dubinska")}>{symbol}: dubinska analiza</button>
          <button className={view === "element" ? "on" : ""} onClick={() => set("v", "element")}>{symbol}: fundamenti i vijesti</button>
          <button className={view === "objave" ? "on" : ""} onClick={() => set("v", "objave")}>Reakcija na makro objave (zlato, BTC)</button>
        </div>
      </section>
      {view === "dubinska" ? <DeepAnalysis key={symbol} symbol={symbol} /> : view === "element" ? <SymbolFA key={symbol} symbol={symbol} /> : <MacroEvents />}
    </div>
  );
}
