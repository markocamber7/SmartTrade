import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { api, del, post } from "../lib/api";
import { hhmm } from "../lib/desk";
import { fmtPrice } from "../lib/format";
import { DemoTag, Panel, Unverified } from "./Shell";

interface TM {
  status: string; message?: string; is_demo: boolean; source: string; setup_source: string; direction: number; entry: number; stop: number; target: number;
  n: number; bars: number; minutes: number; rr: number; p_target: number; p_stop: number; p_open: number; target_share_decided: number | null;
  breakeven: number; expected_r_decided: number; median_bars_to_exit: number | null; pool_bars: number; paths: number[][]; verdict: string;
}
const pc = (v: number | null | undefined) => (v == null ? "—" : `${(v * 100).toFixed(1).replace(".", ",")} %`);

function TimeMachine({ symbol }: { symbol: string }) {
  const [form, setForm] = useState({ entry: "", stop: "", target: "", direction: "1" });
  const run = useMutation({
    mutationFn: () => {
      const manual = form.entry && form.stop && form.target;
      return post<TM>("/api/tools/timemachine", manual
        ? { symbol, direction: Number(form.direction), entry: Number(form.entry), stop: Number(form.stop), target: Number(form.target) }
        : { symbol });
    },
  });
  const d = run.data;
  const W = 560, H = 200;
  let paths: JSX.Element | null = null;
  if (d && d.status === "ok") {
    const lo = Math.min(d.stop, d.target, d.entry) , hi = Math.max(d.stop, d.target, d.entry);
    const pad = (hi - lo) * 0.08;
    const y = (v: number) => H - 14 - ((v - (lo - pad)) / (hi - lo + 2 * pad)) * (H - 28);
    const x = (i: number) => 30 + (i / d.bars) * (W - 60);
    paths = (
      <svg viewBox={`0 0 ${W} ${H}`} width="100%" role="img" aria-label="Simulirani putevi cijene do cilja ili stopa" style={{ display: "block" }}>
        <line x1={30} x2={W - 30} y1={y(d.target)} y2={y(d.target)} stroke="#6EE7A0" strokeDasharray="4 4" />
        <line x1={30} x2={W - 30} y1={y(d.stop)} y2={y(d.stop)} stroke="#FB7185" strokeDasharray="4 4" />
        <text x={30} y={y(d.target) - 4} fontSize={10} fill="#6EE7A0" fontFamily="JetBrains Mono">Cilj {fmtPrice(d.target)}</text>
        <text x={30} y={y(d.stop) + 12} fontSize={10} fill="#FB7185" fontFamily="JetBrains Mono">Stop {fmtPrice(d.stop)}</text>
        {d.paths.map((p, k) => {
          const last = p[p.length - 1];
          const tol = Math.abs(d.entry) * 1e-6;
          const col = Math.abs(last - d.target) <= tol ? "#6EE7A0" : Math.abs(last - d.stop) <= tol ? "#FB7185" : "#4F8FD6";
          return <polyline key={k} fill="none" stroke={col} strokeOpacity={0.45} strokeWidth={0.8} points={p.map((v, i) => `${x(i)},${y(v)}`).join(" ")} />;
        })}
        <circle cx={x(0)} cy={y(d.entry)} r={3} fill="#E9ECEF" />
      </svg>
    );
  }
  return (
    <div>
      <div className="muted small">Ostatak sesije simuliran 10.000 puta iz stvarnih 5-minutnih svijeća ovog instrumenta (isti dio dana ± 10 min). Stop se provjerava prije cilja. Simulacija, ne predviđanje.</div>
      <div className="row wrap" style={{ gap: 8, marginTop: 10 }}>
        <select value={form.direction} onChange={(e) => setForm({ ...form, direction: e.target.value })} style={{ width: 100 }} aria-label="Smjer"><option value="1">Long</option><option value="-1">Short</option></select>
        <input placeholder="ulaz" value={form.entry} onChange={(e) => setForm({ ...form, entry: e.target.value })} style={{ width: 110 }} aria-label="Ulaz" />
        <input placeholder="stop" value={form.stop} onChange={(e) => setForm({ ...form, stop: e.target.value })} style={{ width: 110 }} aria-label="Stop" />
        <input placeholder="cilj" value={form.target} onChange={(e) => setForm({ ...form, target: e.target.value })} style={{ width: 110 }} aria-label="Cilj" />
        <button className="btn primary" onClick={() => run.mutate()} disabled={run.isPending}>{run.isPending ? "Simuliram…" : "Pokreni 10.000×"}</button>
        <span className="dim small">prazno = postavka signala / orijentacijska</span>
      </div>
      {run.error ? <div className="summary bad" style={{ marginTop: 10 }}>{String((run.error as Error).message)}</div> : null}
      {d && d.status !== "ok" ? <div className="nodata">{d.message}</div> : null}
      {d && d.status === "ok" ? (
        <div className="grid m1" style={{ gridTemplateColumns: "minmax(0, 1.6fr) minmax(0, 1fr)", marginTop: 12 }}>
          <div>{paths}</div>
          <div>
            <div className="kv">
              <span className="k">Postavka</span><span className="v">{d.direction > 0 ? "LONG" : "SHORT"} · {d.setup_source}</span>
              <span className="k">Ulaz / stop / cilj</span><span className="v">{fmtPrice(d.entry)} / {fmtPrice(d.stop)} / {fmtPrice(d.target)}</span>
              <span className="k">R:R</span><span className="v">1 : {d.rr}</span>
              <span className="k up">Cilj prvi</span><span className="v up">{pc(d.p_target)}</span>
              <span className="k down">Stop prvi</span><span className="v down">{pc(d.p_stop)}</span>
              <span className="k info">Otvoreno na kraju</span><span className="v info">{pc(d.p_open)}</span>
              <span className="k">Cilj među odlučenima</span><span className="v">{pc(d.target_share_decided)} (prag {pc(d.breakeven)})</span>
              <span className="k">Uzorak</span><span className="v">{d.pool_bars} svijeća · {d.bars} × {d.minutes} min</span>
            </div>
            <div className={`summary ${d.target_share_decided != null && d.target_share_decided > d.breakeven + 0.05 ? "good" : "warn"}`} style={{ marginTop: 10, padding: "8px 12px" }}>{d.verdict}</div>
            <div className="row" style={{ gap: 6, marginTop: 8 }}><DemoTag show={d.is_demo} /><span className="dim small mono">{d.source}</span></div>
          </div>
        </div>
      ) : null}
    </div>
  );
}

interface Debate { bull: { text: string; source: string; url?: string | null }[]; bear: { text: string; source: string; url?: string | null }[]; risk: { text: string; source: string }[]; verdict: string; summary: { text: string; source: string }; is_demo: boolean }

function BullBear({ symbol }: { symbol: string }) {
  const { data: d, isLoading } = useQuery({ queryKey: ["tools", "debate", symbol], queryFn: () => api<Debate>(`/api/tools/debate/${symbol}`) });
  if (isLoading || !d) return <div className="nodata">Učitavanje…</div>;
  const col = (title: string, color: string, items: { text: string; source: string; url?: string | null }[]) => (
    <div>
      <div className="eyebrow" style={{ color }}>{title}</div>
      {items.length ? items.map((b, i) => <div key={i} className="reason" style={{ color: "var(--text-2)" }}><span>{b.url ? <a href={b.url} target="_blank" rel="noreferrer noopener" style={{ color: "inherit" }}>{b.text}</a> : b.text} <span className="dim small mono">· {b.source}</span></span></div>) : <div className="dim small">nema argumenata iz izvora</div>}
    </div>
  );
  return (
    <div>
      <div className="grid g3">
        {col("🐂 Bik (za rast)", "var(--green)", d.bull)}
        {col("🐻 Medvjed (za pad)", "var(--red)", d.bear)}
        {col("🛡 Tim za rizik", "var(--amber)", d.risk)}
      </div>
      <div className="row between" style={{ marginTop: 12 }}>
        <span><b className="mono">Odluka tima za rizik:</b> <span className={d.verdict.startsWith("ODOBRENO") ? "up" : "warn"}>{d.verdict}</span></span>
        <span className="row" style={{ gap: 6 }}><Unverified /><DemoTag show={d.is_demo} /></span>
      </div>
      <div className="muted small" style={{ marginTop: 8, whiteSpace: "pre-line" }}>{d.summary.text}</div>
      <div className="dim small" style={{ marginTop: 4 }}>{d.summary.source === "fallback" ? "Sažetak bez AI-a (nema ključa)." : "Claude sažetak samo iz gornjih činjenica."} Argumenti dolaze iz vijesti, fundamenata i biasa; ništa se ne dodaje.</div>
    </div>
  );
}

interface Q { questions: { key: string; text: string }[]; min_chars: number }
interface CL { id: number; ready: boolean; checks: Record<string, { ok: boolean; text: string }> }

function Tutor({ symbol }: { symbol: string }) {
  const qc = useQueryClient();
  const { data: q } = useQuery({ queryKey: ["tools", "questions"], queryFn: () => api<Q>("/api/tools/checklist/questions") });
  const [i, setI] = useState(0);
  const [ans, setAns] = useState<Record<string, string>>({});
  const save = useMutation({ mutationFn: () => post<CL>("/api/tools/checklist", { symbol, answers: ans }), onSuccess: () => qc.invalidateQueries({ queryKey: ["tools", "checklists", symbol] }) });
  const { data: hist } = useQuery({ queryKey: ["tools", "checklists", symbol], queryFn: () => api<{ items: { id: number; ready: boolean; created_at: string }[] }>(`/api/tools/checklist?symbol=${symbol}`) });
  if (!q) return <div className="nodata">Učitavanje…</div>;
  const cur = q.questions[i];
  const r = save.data;
  return (
    <div className="grid g2">
      <div>
        <div className="muted small">Tutor te ispituje 5 pitanja prije tradea. Odgovori se spremaju u dnevnik; aplikacija ne otvara poziciju.</div>
        <div className="mono small dim" style={{ marginTop: 10 }}>Pitanje {i + 1} od {q.questions.length}</div>
        <div style={{ fontSize: 15, margin: "6px 0 8px" }}>{cur.text}</div>
        <textarea rows={3} value={ans[cur.key] ?? ""} onChange={(e) => setAns({ ...ans, [cur.key]: e.target.value })} aria-label={cur.text} />
        <div className="row" style={{ marginTop: 8 }}>
          <button className="btn" disabled={i === 0} onClick={() => setI(i - 1)}>‹ natrag</button>
          {i < q.questions.length - 1 ? <button className="btn" onClick={() => setI(i + 1)}>dalje ›</button> : <button className="btn primary" onClick={() => save.mutate()} disabled={save.isPending}>Provjeri i spremi</button>}
          <span className="dim small">{(ans[cur.key] ?? "").trim().length}/{q.min_chars}+ znakova</span>
        </div>
      </div>
      <div>
        {r ? (
          <>
            <div className={`summary ${r.ready ? "good" : "warn"}`} style={{ padding: "8px 12px" }}>{r.ready ? "Sve provjere prolaze. Odluka je i dalje tvoja." : "Nije spremno: pogledaj crvene stavke."}</div>
            {Object.entries(r.checks).map(([k, c]) => <div key={k} className={`reason ${c.ok ? "good" : "bad"}`}>{c.text}</div>)}
          </>
        ) : <div className="dim small">Nakon zadnjeg pitanja aplikacija provjerava: sve odgovoreno, R:R ≥ 2, dnevni limit, viši TF, fundamenti i vijesti visokog utjecaja.</div>}
        <div className="eyebrow" style={{ marginTop: 12 }}>Zadnje provjere</div>
        {(hist?.items ?? []).slice(0, 5).map((h) => <div key={h.id} className="mono small"><span className="dim">{new Date(h.created_at).toLocaleString("hr-HR")}</span> <span className={h.ready ? "up" : "warn"}>{h.ready ? "spremno" : "nije spremno"}</span></div>)}
      </div>
    </div>
  );
}

interface Alert { id: number; symbol: string; condition: string; price: number; note: string | null; active: boolean; triggered_at: string | null; triggered_price: number | null }

function Alerts({ symbol }: { symbol: string }) {
  const qc = useQueryClient();
  const { data } = useQuery({ queryKey: ["tools", "alerts", symbol], queryFn: () => api<{ items: Alert[] }>(`/api/tools/alerts?symbol=${symbol}`) });
  const [f, setF] = useState({ condition: "above", price: "", note: "" });
  const add = useMutation({ mutationFn: () => post("/api/tools/alerts", { symbol, condition: f.condition, price: Number(f.price), note: f.note || null }), onSuccess: () => { setF({ ...f, price: "", note: "" }); qc.invalidateQueries({ queryKey: ["tools", "alerts", symbol] }); } });
  const rm = useMutation({ mutationFn: (id: number) => del(`/api/tools/alerts/${id}`), onSuccess: () => qc.invalidateQueries({ queryKey: ["tools", "alerts", symbol] }) });
  return (
    <div>
      <div className="row wrap" style={{ gap: 8 }}>
        <select value={f.condition} onChange={(e) => setF({ ...f, condition: e.target.value })} style={{ width: 130 }} aria-label="Uvjet"><option value="above">cijena iznad</option><option value="below">cijena ispod</option></select>
        <input placeholder="razina" value={f.price} onChange={(e) => setF({ ...f, price: e.target.value })} style={{ width: 130 }} aria-label="Razina" />
        <input placeholder="bilješka (npr. PDH)" value={f.note} onChange={(e) => setF({ ...f, note: e.target.value })} style={{ width: 220 }} aria-label="Bilješka" />
        <button className="btn primary" onClick={() => add.mutate()} disabled={!Number(f.price) || add.isPending}>Dodaj alarm</button>
      </div>
      <div className="dim small" style={{ marginTop: 6 }}>Radnik provjerava cijene svakih 5 minuta i šalje push (uz tihe sate i limit po satu).</div>
      <table className="t" style={{ marginTop: 8 }}>
        <tbody>
          {(data?.items ?? []).map((a) => (
            <tr key={a.id}>
              <td>{a.condition === "above" ? "iznad" : "ispod"} <span className="mono">{fmtPrice(a.price)}</span></td>
              <td className="small muted">{a.note}</td>
              <td>{a.active ? <span className="tag amber">aktivan</span> : <span className="tag green">okinuo {a.triggered_at ? hhmm(a.triggered_at) : ""} @ {fmtPrice(a.triggered_price)}</span>}</td>
              <td className="n"><button className="btn" onClick={() => rm.mutate(a.id)} aria-label="Obriši alarm">✕</button></td>
            </tr>
          ))}
        </tbody>
      </table>
      {data && !data.items.length ? <div className="nodata">nema alarma</div> : null}
    </div>
  );
}

interface Earn { status: string; message?: string; quarter?: string; period_end?: string; filed?: string; form?: string; revenue?: number; revenue_yoy?: number | null; net_income?: number | null; net_margin?: number | null; eps_diluted?: number | null; eps_yoy?: number | null; debt_to_equity?: number | null; url?: string }

function Earnings({ symbol }: { symbol: string }) {
  const { data: e } = useQuery({ queryKey: ["tools", "earnings", symbol], queryFn: () => api<Earn>(`/api/tools/earnings/${symbol}`) });
  if (!e) return <div className="nodata">Učitavanje…</div>;
  if (e.status !== "ok") return <div className="nodata">nema podataka — {e.message}</div>;
  const big = (v?: number | null) => (v == null ? "—" : Math.abs(v) >= 1e9 ? `${(v / 1e9).toFixed(2)} mlrd $` : `${(v / 1e6).toFixed(1)} mil $`);
  return (
    <div className="kv" style={{ maxWidth: 520 }}>
      <span className="k">Kvartal</span><span className="v">{e.quarter} (do {e.period_end}, {e.form} predan {e.filed})</span>
      <span className="k">Prihod</span><span className="v">{big(e.revenue)} · {pc(e.revenue_yoy)} g/g</span>
      <span className="k">Neto dobit</span><span className="v">{big(e.net_income)} · marža {pc(e.net_margin)}</span>
      <span className="k">EPS (razrijeđeni)</span><span className="v">{e.eps_diluted ?? "—"} · {pc(e.eps_yoy)} g/g</span>
      <span className="k">Dug / kapital</span><span className="v">{e.debt_to_equity?.toFixed(2) ?? "—"}</span>
      <span className="k">Izvor</span><span className="v">{e.url ? <a href={e.url} target="_blank" rel="noreferrer noopener">SEC EDGAR</a> : "SEC EDGAR"}</span>
    </div>
  );
}

const TABS = [
  { k: "tm", l: "Time Machine" }, { k: "bb", l: "Bik/medvjed" }, { k: "tutor", l: "Tutor" }, { k: "alerts", l: "Alarmi" }, { k: "sec", l: "SEC" },
];

export function ToolsPanel({ symbol, assetClass }: { symbol: string; assetClass: string }) {
  const [tab, setTab] = useState("tm");
  return (
    <Panel title="Alati" sub="simulacija, debata, provjera prije tradea, alarmi" style={{ marginTop: 16 }}
      right={<div className="seg">{TABS.filter((t) => t.k !== "sec" || assetClass === "stock").map((t) => <button key={t.k} className={tab === t.k ? "on" : ""} onClick={() => setTab(t.k)}>{t.l}</button>)}</div>}>
      {tab === "tm" ? <TimeMachine symbol={symbol} /> : tab === "bb" ? <BullBear symbol={symbol} /> : tab === "tutor" ? <Tutor symbol={symbol} /> : tab === "alerts" ? <Alerts symbol={symbol} /> : <Earnings symbol={symbol} />}
    </Panel>
  );
}

export function CongressPanel() {
  const [q, setQ] = useState("");
  const { data } = useQuery({ queryKey: ["tools", "congress", q], queryFn: () => api<{ items: { title: string; url: string | null; time: string; source: string }[]; status: { status: string; at?: string }; note: string }>(`/api/tools/congress${q ? `?q=${encodeURIComponent(q)}` : ""}`) });
  return (
    <Panel title="Kongres · trgovanje dionicama" sub="House Clerk PTR, zadnjih 60 dana" style={{ marginTop: 16 }} right={<input placeholder="član (npr. Pelosi)" value={q} onChange={(e) => setQ(e.target.value)} style={{ width: 200, minHeight: 28 }} aria-label="Filtriraj člana" />}>
      {(data?.items ?? []).slice(0, 15).map((it, i) => (
        <div key={i} className="mono small" style={{ padding: "4px 0", borderBottom: "1px solid var(--border)" }}>
          <span className="dim">{new Date(it.time).toLocaleDateString("hr-HR")}</span>{" "}
          {it.url ? <a href={it.url} target="_blank" rel="noreferrer noopener" className="muted">{it.title}</a> : <span className="muted">{it.title}</span>}
        </div>
      ))}
      {data && !data.items.length ? <div className="nodata">nema podataka — {data.status.status}</div> : null}
      <div className="dim small" style={{ marginTop: 8 }}>{data?.note} Javno, nije povlaštena informacija i nije signal sam po sebi.</div>
    </Panel>
  );
}
