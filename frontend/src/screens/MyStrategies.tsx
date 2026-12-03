import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useMemo, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { Disclaimer, PageHead, Panel, Spark, Unverified } from "../components/Shell";
import type { MarketInfo } from "../components/Replay";
import { api, del, post } from "../lib/api";
import { fmtPrice } from "../lib/format";

type Params = Record<string, string | number | boolean>;
interface Stats { n: number; win: number | null; mean_r: number | null; sum_r: number; pf: number | null; max_dd_r: number; p: number }
interface Crit { need: string; have: number | null; ok: boolean }
interface Forward {
  signals: number; open: number; closed: number; mean_r: number | null; sum_r: number; win: number | null; p: number; equity: number[];
  criteria: Record<"n" | "mean_r" | "p", Crit>; criteria_met: boolean; execution: { locked: boolean; status: string }; since: string | null;
}
interface Backtest {
  status: string; message?: string; sources?: Record<string, string>; period?: [number, number]; cut?: number;
  in_sample?: Stats; out_of_sample?: Stats; all?: Stats; per_symbol?: Record<string, Stats>; equity?: { t: number; r: number }[];
  trades_per_week?: number; oos_pass?: boolean; verdict?: string; suspicious?: string[]; note?: string; lab?: { n: number; mean_r: number; win: number };
}
interface Strategy {
  id: number; name: string; family: string; family_name: string; params: Params; ui_params: Params; symbols: string[]; market: string; tf: string;
  status: "draft" | "active" | "paused"; source: string; rules: string[]; created_at: string | null; activated_at: string | null;
  backtest_status: string; oos: Stats | null; oos_pass: boolean | null; suspicious: string[]; job: string | null; forward: Forward; validated: boolean;
  backtest?: Backtest; signals?: { id: number; symbol: string; direction: string; phase: string; entry: number | null; stop: number | null; target: number | null; rr: number | null; result_r: number | null; time: number | null; created_at: string }[];
}
interface List { items: Strategy[]; max_active: number; unlock: { n: number; mean_r: number; p: number }; disclaimer: string }
interface Markets { markets: MarketInfo[]; families: Record<string, { name: string; params: Record<string, (string | number | boolean)[]>; intraday_only: boolean }> }

const pct = (v: number | null | undefined) => (v == null ? "—" : `${Math.round(v * 100)} %`);
const r2 = (v: number | null | undefined) => (v == null ? "—" : v.toFixed(2));
const STATUS: Record<string, [string, string]> = { draft: ["skica", ""], active: ["signali uključeni", "green"], paused: ["pauzirano", "amber"] };
const PHASE: Record<string, string> = { order_ready: "signal", filled: "u tradeu", closed: "zatvoreno", cancelled: "poništeno", expired: "isteklo" };

function SplitEquity({ eq, cut }: { eq: { t: number; r: number }[]; cut?: number }) {
  if (eq.length < 2) return <div className="nodata">premalo tradeova</div>;
  const W = 640, H = 150;
  const t0 = eq[0].t, t1 = eq[eq.length - 1].t;
  const lo = Math.min(0, ...eq.map((p) => p.r)), hi = Math.max(0, ...eq.map((p) => p.r));
  const x = (t: number) => ((t - t0) / (t1 - t0 || 1)) * W;
  const y = (v: number) => H - 10 - ((v - lo) / (hi - lo || 1)) * (H - 22);
  const pts = eq.map((p) => `${x(p.t).toFixed(1)},${y(p.r).toFixed(1)}`).join(" ");
  const last = eq[eq.length - 1].r;
  return (
    <svg viewBox={`0 0 ${W} ${H}`} width="100%" role="img" aria-label="Krivulja kapitala u R, in-sample i out-of-sample" style={{ display: "block" }}>
      {cut && cut > t0 && cut < t1 ? (
        <>
          <rect x={x(cut)} y={0} width={W - x(cut)} height={H} fill="rgba(79,143,214,.07)" />
          <line x1={x(cut)} x2={x(cut)} y1={0} y2={H} stroke="#4F8FD6" strokeDasharray="3 3" />
          <text x={x(cut) + 6} y={12} fill="#8A93A1" fontSize={10}>out-of-sample (30 %)</text>
          <text x={6} y={12} fill="#8A93A1" fontSize={10}>in-sample (70 %)</text>
        </>
      ) : null}
      <line x1={0} x2={W} y1={y(0)} y2={y(0)} stroke="#1A1F26" strokeDasharray="3 4" />
      <polyline points={pts} fill="none" stroke={last >= 0 ? "#6EE7A0" : "#FB7185"} strokeWidth={1.6} />
    </svg>
  );
}

function StatRow({ label, s }: { label: string; s?: Stats }) {
  if (!s) return null;
  return (
    <tr>
      <td>{label}</td><td className="n">{s.n}</td><td className="n">{pct(s.win)}</td>
      <td className={`n ${(s.mean_r ?? 0) >= 0 ? "up" : "down"}`}>{r2(s.mean_r)}</td><td className="n">{r2(s.sum_r)}</td>
      <td className="n">{r2(s.pf)}</td><td className="n">{r2(s.max_dd_r)}</td><td className="n">{s.n >= 2 ? s.p.toFixed(3) : "—"}</td>
    </tr>
  );
}

function Detail({ id, onDeleted }: { id: number; onDeleted: () => void }) {
  const qc = useQueryClient();
  const { data: s } = useQuery({
    queryKey: ["my-strategy", id],
    queryFn: () => api<Strategy>(`/api/strategies/${id}`),
    refetchInterval: (q) => (q.state.data?.backtest_status === "running" ? 3000 : 60_000),
  });
  const job = useQuery({
    queryKey: ["bt-job", s?.job],
    queryFn: () => api<{ status: string; progress?: number; message?: string }>(`/api/backtest/jobs/${s!.job}`),
    enabled: !!s?.job && s.backtest_status === "running",
    refetchInterval: 2000,
  });
  const inval = () => { qc.invalidateQueries({ queryKey: ["my-strategy", id] }); qc.invalidateQueries({ queryKey: ["my-strategies"] }); };
  const setStatus = useMutation({ mutationFn: (status: string) => api(`/api/strategies/${id}`, { method: "PATCH", body: JSON.stringify({ status }) }), onSuccess: inval });
  const rerun = useMutation({ mutationFn: () => post(`/api/strategies/${id}/backtest`), onSuccess: inval });
  const remove = useMutation({ mutationFn: () => del(`/api/strategies/${id}`), onSuccess: () => { qc.invalidateQueries({ queryKey: ["my-strategies"] }); onDeleted(); } });
  if (!s) return <div className="nodata">Učitavanje…</div>;
  const bt = s.backtest ?? { status: "none" };
  const f = s.forward;
  const [stLabel, stCls] = STATUS[s.status] ?? [s.status, ""];
  return (
    <div style={{ display: "flex", flexDirection: "column", gap: 12, minWidth: 0 }}>
      <Panel title={s.name} sub={`${s.family_name} · ${s.symbols.join(", ")} · ulazni TF ${s.tf}`}
        right={<span className="row wrap" style={{ gap: 6 }}><Unverified /><span className={`tag ${stCls}`}>{stLabel}</span></span>}>
        <div className="row wrap" style={{ gap: 8 }}>
          {s.status !== "active"
            ? <button className="btn primary" onClick={() => setStatus.mutate("active")} disabled={setStatus.isPending}>Uključi signale (forward test)</button>
            : <button className="btn" onClick={() => setStatus.mutate("paused")}>Pauziraj signale</button>}
          <button className="btn" onClick={() => rerun.mutate()} disabled={s.backtest_status === "running"}>Ponovi backtest</button>
          <button className="btn" onClick={() => { if (confirm(`Obrisati strategiju „${s.name}“ i njezine signale?`)) remove.mutate(); }}>Obriši</button>
        </div>
        {setStatus.error ? <div className="summary bad" style={{ marginTop: 8 }}>{(setStatus.error as Error).message}</div> : null}
        <div className="small muted" style={{ marginTop: 8 }}>
          Signali idu samo tebi (push + ovaj ekran). Aplikacija ne šalje naloge brokeru. Forward test broji samo signale nakon prvog uključivanja{s.activated_at ? ` (${new Date(s.activated_at).toLocaleString("hr-HR")})` : ""}.
        </div>
        {s.rules.length ? (
          <>
            <div className="eyebrow" style={{ marginTop: 12 }}>Pravila</div>
            <ol style={{ margin: "6px 0 0 18px", padding: 0, color: "var(--text-2)" }}>{s.rules.map((x, i) => <li key={i} style={{ marginBottom: 4 }}>{x}</li>)}</ol>
          </>
        ) : null}
      </Panel>

      <Panel title="Backtest 70/30" sub="prvih 70 % vremena in-sample, zadnjih 30 % out-of-sample · s troškovima" className="qf-scroll">
        {bt.status === "running" ? (
          <div className="nodata">{job.data?.message ?? "računam…"} {job.data?.progress != null ? `${Math.round(job.data.progress * 100)} %` : ""}</div>
        ) : bt.status === "ok" ? (
          <>
            <div className={`summary ${bt.oos_pass ? "good" : "warn"}`}>{bt.verdict}</div>
            {(bt.suspicious ?? []).map((x, i) => <div key={i} className="summary bad" style={{ marginTop: 6 }}>Sumnjivo: {x}</div>)}
            <div style={{ marginTop: 10 }}><SplitEquity eq={bt.equity ?? []} cut={bt.cut} /></div>
            <table className="t" style={{ marginTop: 8 }}>
              <thead><tr><th /><th className="n">n</th><th className="n">Win</th><th className="n">Ø R</th><th className="n">Σ R</th><th className="n">PF</th><th className="n">Max pad R</th><th className="n">p</th></tr></thead>
              <tbody>
                <StatRow label="In-sample (70 %)" s={bt.in_sample} />
                <StatRow label="Out-of-sample (30 %)" s={bt.out_of_sample} />
                {Object.entries(bt.per_symbol ?? {}).map(([k, v]) => <StatRow key={k} label={`· ${k}`} s={v} />)}
              </tbody>
            </table>
            <div className="dim small" style={{ marginTop: 6 }}>
              {bt.period ? `${new Date(bt.period[0] * 1000).toLocaleDateString("hr-HR")} – ${new Date(bt.period[1] * 1000).toLocaleDateString("hr-HR")} · ` : ""}
              {bt.trades_per_week} tradeova tjedno · izvori: {Object.entries(bt.sources ?? {}).map(([k, v]) => `${k}: ${v}`).join("; ")}
            </div>
          </>
        ) : bt.status === "knowledge" && bt.lab ? (
          <div className="small">Iz Baze znanja (lab, FX): n {bt.lab.n}, Ø R {r2(bt.lab.mean_r)}, win {pct(bt.lab.win)}. Klikni „Ponovi backtest“ za 70/30.</div>
        ) : bt.status === "no_data" ? <div className="nodata">nema podataka · {Object.values(bt.sources ?? {}).join("; ")}</div>
          : <div className="nodata">Backtest još nije pokrenut. Klikni „Ponovi backtest“.</div>}
      </Panel>

      <Panel title="Forward test (uživo)" sub={f.since ? `od ${new Date(f.since).toLocaleDateString("hr-HR")}` : "počinje kad uključiš signale"}>
        <div className="kpis" style={{ border: "1px solid var(--border)", borderRadius: 4 }}>
          <div className="kpi"><div className="l">Signala</div><div className="v">{f.signals}</div><div className="s">{f.open} otvoreno</div></div>
          <div className="kpi"><div className="l">Zatvoreno</div><div className="v">{f.closed}</div><div className="s">od {f.criteria.n.need.replace("≥ ", "")} potrebnih</div></div>
          <div className="kpi"><div className="l">Ø R</div><div className={`v ${(f.mean_r ?? 0) >= 0 ? "up" : "down"}`}>{r2(f.mean_r)}</div></div>
          <div className="kpi"><div className="l">Win</div><div className="v">{pct(f.win)}</div></div>
          <div className="kpi"><div className="l">Σ R</div><div className="v">{r2(f.sum_r)}</div><div className="s"><Spark values={f.equity} w={90} /></div></div>
        </div>
        <div className="bar" style={{ marginTop: 10 }} aria-label="Napredak prema 30 zatvorenih signala"><i style={{ width: `${Math.min(100, (f.closed / 30) * 100)}%` }} /></div>
        <table className="t" style={{ marginTop: 10 }}>
          <thead><tr><th>Unaprijed zadani kriterij</th><th>Treba</th><th>Sada</th><th /></tr></thead>
          <tbody>
            <tr><td>Zatvorenih signala</td><td>{f.criteria.n.need}</td><td>{f.criteria.n.have ?? "—"}</td><td>{f.criteria.n.ok ? <span className="tag green">da</span> : <span className="tag">još ne</span>}</td></tr>
            <tr><td>Prosječni R</td><td>{f.criteria.mean_r.need}</td><td>{f.criteria.mean_r.have ?? "—"}</td><td>{f.criteria.mean_r.ok ? <span className="tag green">da</span> : <span className="tag">još ne</span>}</td></tr>
            <tr><td>p (Ø R &gt; 0)</td><td>{f.criteria.p.need}</td><td>{f.criteria.p.have ?? "—"}</td><td>{f.criteria.p.ok ? <span className="tag green">da</span> : <span className="tag">još ne</span>}</td></tr>
          </tbody>
        </table>
        <div className={`summary ${f.criteria_met ? "info" : "warn"}`} style={{ marginTop: 10 }}>
          <b>Faza 4 · izvršavanje naloga: ZAKLJUČANO.</b> {f.execution.status}. Kriteriji se ne mijenjaju naknadno.
        </div>
      </Panel>

      <Panel title="Signali ove strategije" sub="samo tvoji" className="qf-scroll">
        {s.signals?.length ? (
          <table className="t">
            <thead><tr><th>Vrijeme</th><th>Tržište</th><th>Smjer</th><th className="n">Ulaz</th><th className="n">Stop</th><th className="n">Cilj</th><th>Faza</th><th className="n">R</th></tr></thead>
            <tbody>
              {s.signals.map((x) => (
                <tr key={x.id}>
                  <td className="mono small">{new Date((x.time ?? Date.parse(x.created_at) / 1000) * 1000).toLocaleString("hr-HR")}</td>
                  <td>{x.symbol}</td><td className={x.direction === "long" ? "up" : "down"}>{x.direction === "long" ? "KUPNJA" : "PRODAJA"}</td>
                  <td className="n">{fmtPrice(x.entry)}</td><td className="n">{fmtPrice(x.stop)}</td><td className="n">{fmtPrice(x.target)}</td>
                  <td>{PHASE[x.phase] ?? x.phase}</td><td className={`n ${(x.result_r ?? 0) >= 0 ? "up" : "down"}`}>{x.result_r == null ? "—" : x.result_r.toFixed(2)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        ) : <div className="nodata">{s.status === "active" ? "Još nema signala. Motor provjerava svakih 5 minuta." : "Signali su isključeni."}</div>}
      </Panel>
    </div>
  );
}

/** Build a strategy by hand (without replay trades): family + markets + settings. */
function NewStrategy({ onCreated }: { onCreated: (id: number) => void }) {
  const qc = useQueryClient();
  const { data: mk } = useQuery({ queryKey: ["markets"], queryFn: () => api<Markets>("/api/strategies/markets"), staleTime: 600_000 });
  const [family, setFamily] = useState("donchian");
  const [symbols, setSymbols] = useState<string[]>(["BTCUSDT"]);
  const [params, setParams] = useState<Params>({});
  const [name, setName] = useState("");
  const create = useMutation({
    mutationFn: () => post<Strategy>("/api/strategies", { name: name || `${mk?.families[family]?.name ?? family}`.slice(0, 120), family, params, symbols, source: "manual" }),
    onSuccess: (d) => { qc.invalidateQueries({ queryKey: ["my-strategies"] }); onCreated(d.id); },
  });
  const avail = useMemo(() => (mk?.markets ?? []).filter((m) => m.available), [mk]);
  if (!mk) return null;
  const spec = mk.families[family];
  const daily = symbols.some((s) => avail.find((m) => m.symbol === s && !m.intraday));
  const toggle = (sym: string) => setSymbols(symbols.includes(sym) ? symbols.filter((x) => x !== sym) : [...symbols, sym].slice(-8));
  return (
    <Panel title="Nova strategija ručno" sub="bez tradeova na suho">
      <label>Strategija</label>
      <select value={family} onChange={(e) => { setFamily(e.target.value); setParams({}); }}>
        {Object.entries(mk.families).map(([k, f]) => <option key={k} value={k} disabled={daily && f.intraday_only}>{f.name}{f.intraday_only ? " (samo unutardnevno)" : ""}</option>)}
      </select>
      <label>Tržišta</label>
      <div className="row wrap" style={{ gap: 4 }}>
        {avail.map((m) => <button key={m.symbol} className={`btn ${symbols.includes(m.symbol) ? "on" : ""}`} style={{ minHeight: 26, fontSize: 11 }} onClick={() => toggle(m.symbol)} title={m.label}>{m.symbol}</button>)}
      </div>
      {Object.entries(spec?.params ?? {}).map(([k, opts]) => (
        <div key={k}>
          <label>{k}</label>
          <select value={String(params[k] ?? opts[0])} onChange={(e) => setParams({ ...params, [k]: opts.find((o) => String(o) === e.target.value) as string })}>
            {opts.map((o) => <option key={String(o)} value={String(o)}>{String(o)}</option>)}
          </select>
        </div>
      ))}
      <label>Ime</label>
      <input value={name} maxLength={120} placeholder={spec?.name} onChange={(e) => setName(e.target.value)} />
      <button className="btn primary" style={{ width: "100%", marginTop: 10 }} disabled={!symbols.length || create.isPending} onClick={() => create.mutate()}>Spremi i pokreni backtest 70/30</button>
      {create.error ? <div className="summary bad" style={{ marginTop: 8 }}>{(create.error as Error).message}</div> : null}
      <div className="dim small" style={{ marginTop: 6 }}>Dionice/ETF imaju samo dnevne svijeće; ICT/sesijske strategije trebaju unutardnevne podatke (forex, kripto, zlato).</div>
    </Panel>
  );
}

export default function MyStrategies() {
  const [sp, setSp] = useSearchParams();
  const { data } = useQuery({ queryKey: ["my-strategies"], queryFn: () => api<List>("/api/strategies"), refetchInterval: 30_000 });
  const sel = Number(sp.get("id")) || data?.items[data.items.length - 1]?.id || null;
  const [showNew, setShowNew] = useState(false);
  const active = data?.items.filter((s) => s.status === "active").length ?? 0;
  return (
    <>
      <PageHead eyebrow="LAB · MOJE STRATEGIJE · SIGNALI → FORWARD TEST → (FAZA 4 ZAKLJUČANA)" title="Moje strategije"
        lead={<>Tvoje strategije: napravljene iz tvojih tradeova na suho (<Link to="/backtesting">Backtesting</Link>) ili ručno. Svaka ima backtest 70/30, a kad uključiš signale, motor ih šalje samo tebi i bilježi forward test. Izvršavanje naloga ostaje zaključano dok forward test ne ispuni unaprijed zadane kriterije i dok ga izričito ne odobriš.</>} />
      <div className="grid m1" style={{ gridTemplateColumns: "minmax(0, 360px) minmax(0, 1fr)", alignItems: "start" }}>
        <div style={{ display: "flex", flexDirection: "column", gap: 12, minWidth: 0 }}>
          <Panel title="Strategije" sub={`${active}/${data?.max_active ?? 5} uključeno`} right={<button className="btn" onClick={() => setShowNew(!showNew)}>{showNew ? "Zatvori" : "+ Nova"}</button>}>
            {data?.items.length ? (
              <div style={{ display: "flex", flexDirection: "column", gap: 6 }}>
                {[...data.items].reverse().map((s) => {
                  const [l, c] = STATUS[s.status] ?? [s.status, ""];
                  return (
                    <button key={s.id} className={`btn ${s.id === sel ? "on" : ""}`} style={{ textAlign: "left", display: "block", padding: "8px 10px", minHeight: 0, width: "100%", whiteSpace: "normal" }} onClick={() => setSp({ id: String(s.id) })}>
                      <div className="row between" style={{ gap: 6 }}><b style={{ overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }}>{s.name}</b><span className={`tag ${c}`}>{l}</span></div>
                      <div className="small dim" style={{ marginTop: 2 }}>
                        {s.symbols.join(", ")} · OOS Ø R {s.backtest_status === "running" ? "…" : r2(s.oos?.mean_r)} · forward {s.forward.closed}/30
                      </div>
                    </button>
                  );
                })}
              </div>
            ) : <div className="nodata">Još nemaš strategija. Odradi ~10 tradeova u <Link to="/backtesting">Backtesting → Na suho</Link> pa „Generiraj“, ili napravi ručno (+ Nova).</div>}
          </Panel>
          {showNew ? <NewStrategy onCreated={(id) => { setShowNew(false); setSp({ id: String(id) }); }} /> : null}
          <Panel title="Kako do faze 4" sub="redoslijed se ne preskače">
            <ol className="small" style={{ margin: "0 0 0 18px", padding: 0, color: "var(--text-2)" }}>
              <li>Tradeovi na suho (~10) → generirana strategija.</li>
              <li>Backtest 70/30 (out-of-sample: n ≥ 30, Ø R &gt; 0, p &lt; 0,05).</li>
              <li>Signali uživo samo tebi = forward test.</li>
              <li>Forward: n ≥ {data?.unlock.n ?? 30} zatvorenih, Ø R &gt; 0, p &lt; {data?.unlock.p ?? 0.05}.</li>
              <li>Tek tada, uz tvoje izričito odobrenje, faza 4 (nalozi). Sada: zaključano.</li>
            </ol>
          </Panel>
        </div>
        {sel ? <Detail key={sel} id={sel} onDeleted={() => setSp({})} /> : <div className="nodata">odaberi strategiju</div>}
      </div>
      <Disclaimer />
    </>
  );
}
