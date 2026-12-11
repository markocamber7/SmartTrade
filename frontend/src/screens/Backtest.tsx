import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Fragment, useEffect, useState } from "react";
import { Link, useNavigate, useSearchParams } from "react-router-dom";
import { Disclaimer, PageHead, Panel, Unverified } from "../components/Shell";
import { Replay, type Challenge, type MarketInfo } from "../components/Replay";
import { CandleChart, type Marker, type PriceLevel } from "../components/CandleChart";
import { ErrorBoundary } from "../components/ErrorBoundary";
import { api, del, post } from "../lib/api";
import { fmtPrice } from "../lib/format";

type Params = Record<string, string | number | boolean>;
interface Families { families: Record<string, { name: string; params: Record<string, (string | number | boolean)[]> }>; symbols: string[]; years: number[]; active: null | { name: string; params: Params; family: string }; active_count?: number }
interface Cell { n: number; win: number | null; mean_r: number | null; sum_r?: number; pf?: number | null; max_dd_r?: number | null }
interface BT {
  family: string; name: string; params: Params; years: number[]; pooled: Cell & { p?: number | null }; cells: Record<string, Cell>; equity: number[];
  trades_per_week: number; trades?: BtTrade[]; note: string;
}
interface BtTrade {
  symbol: string; direction: string; time: number; entry: number; stop: number; target: number | null; r: number; exit_reason: string;
  qt?: [number, number] | null; zone?: [number, number]; erl?: number; cisd?: number; cisd_tf?: string; touch_time?: number | null; cisd_time?: number; exit_time?: number;
}
interface Job<T> { status: string; progress?: number; message?: string; result?: T; error?: string }
interface Manual { id: number; symbol: string; timeframe: string; direction: string; time: number; entry: number; stop: number; target: number | null; note: string | null; outcome: { status?: string; r?: number | null } }
interface Analysis {
  status: string; message?: string; family?: string; years?: number[]; symbols?: string[]; skipped?: string[]; market?: string;
  summary?: Record<string, number | null | Record<string, number>>;
  per_trade?: { id: number; symbol: string; direction: string; time: number; matched: boolean; missing: string[]; features: { htf_zone: string | null; sweep: boolean; cisd: boolean; zg_hour: number | null; rr: number | null; bias: Record<string, boolean | null> };
    timeframe?: string | null; entry?: number; stop?: number; target?: number | null; nearest?: Nearest | null }[];
  stability?: Stability;
  best?: { params: Params; matched: number; signals: number } | null; top?: { params: Params; matched: number; signals: number }[];
  backtest?: BT | null; n_configs?: number; note?: string;
  filters?: Record<string, unknown>; tags?: Record<string, number>;
  strategy?: null | { family: string; name: string; params: Params; rules: string[]; code: string; match: string; symbols?: string[] };
}

interface Nearest { time: number; direction: string; dt_h: number; entry: number; stop: number; target: number | null; tf: string }
interface Stability { n_trades: number; same_config: number | null; same_family: number | null; match_rate?: number; match_ci?: [number, number]; advice?: string }
type Trade = NonNullable<Analysis["per_trade"]>[number];

function StabilityPanel({ st }: { st: Stability }) {
  if (st.same_config == null) return null;
  const ok = (st.same_config ?? 0) >= 0.5 && st.n_trades >= 10 && (st.match_rate ?? 0) >= 0.5;
  return (
    <div style={{ marginTop: 14 }} data-testid="stability">
      <div className="eyebrow">Koliko je izbor siguran? (bootstrap, 300 ponavljanja)</div>
      <div className="kpis" style={{ border: "1px solid var(--border)", borderRadius: 4, marginTop: 6 }}>
        <div className="kpi"><div className="l">Ista postavka pobijedi</div><div className="v">{pct(st.same_config)}</div><div className="s">kad se tradeovi nasumično ponove</div></div>
        <div className="kpi"><div className="l">Ista obitelj pobijedi</div><div className="v">{pct(st.same_family)}</div></div>
        <div className="kpi"><div className="l">Pogođeno</div><div className="v">{pct(st.match_rate ?? null)}</div><div className="s">95 % CI {st.match_ci ? `${pct(st.match_ci[0])} – ${pct(st.match_ci[1])}` : "—"}</div></div>
        <div className="kpi"><div className="l">Tradeova</div><div className="v">{st.n_trades}</div><div className="s">više = sigurniji izbor</div></div>
      </div>
      <div className={`summary ${ok ? "info" : "warn"}`} style={{ marginTop: 6 }}>{st.advice}</div>
    </div>
  );
}

/** Your trade next to the nearest signal of the chosen settings, on real candles around that time. */
function CompareChart({ t }: { t: Trade }) {
  const tf = t.nearest?.tf ?? t.timeframe ?? "H1";
  const { data, isLoading } = useQuery({
    queryKey: ["cmp-chart", t.symbol, tf, t.time],
    queryFn: () => api<{ status: string; source: string; candles: { time: number; open: number; high: number; low: number; close: number }[] }>(`/api/strategies/chart/${t.symbol}?tf=${tf}&around=${t.time}`),
    staleTime: 600_000,
  });
  const candles = data?.candles ?? [];
  const snap = (ts: number) => candles.reduce((b, c) => (Math.abs(c.time - ts) < Math.abs(b - ts) ? c.time : b), candles[0]?.time ?? ts);
  const markers: Marker[] = candles.length ? [
    { time: snap(t.time), position: t.direction === "long" ? "belowBar" : "aboveBar", color: "#F5C451", shape: t.direction === "long" ? "arrowUp" : "arrowDown", text: "ti" },
    ...(t.nearest ? [{ time: snap(t.nearest.time), position: (t.nearest.direction === "long" ? "belowBar" : "aboveBar") as Marker["position"], color: "#4F8FD6", shape: (t.nearest.direction === "long" ? "arrowUp" : "arrowDown") as Marker["shape"], text: "kod" }] : []),
  ] : [];
  const levels: PriceLevel[] = [
    ...(t.entry != null ? [{ price: t.entry, color: "#F5C451", title: "tvoj ulaz" }] : []),
    ...(t.stop != null ? [{ price: t.stop, color: "#FB7185", title: "tvoj stop", dashed: true }] : []),
    ...(t.nearest ? [{ price: t.nearest.entry, color: "#4F8FD6", title: "ulaz koda" }, { price: t.nearest.stop, color: "#4F8FD6", title: "stop koda", dashed: true }] : []),
  ];
  if (isLoading) return <div className="nodata">Učitavam svijeće…</div>;
  if (!candles.length) return <div className="nodata">nema podataka ({data?.source ?? "izvor"})</div>;
  return (
    <div data-testid="compare-chart">
      <CandleChart candles={candles} markers={markers} levels={levels} height={260} />
      <div className="dim small" style={{ marginTop: 4 }}>
        Žuto: tvoj trade. Plavo: najbliži signal odabranih postavki{t.nearest ? ` (${t.nearest.dt_h > 0 ? "+" : ""}${t.nearest.dt_h} h, ${t.nearest.direction === t.direction ? "isti smjer" : "suprotan smjer"}, TF ${t.nearest.tf})` : " — nema signala unutar ±5 dana"}. Izvor: {data?.source}.
      </div>
    </div>
  );
}

/** One strategy trade on real M15 candles: H4 FVG, ERL (target), CISD entry, stop, touch and CISD moments. */
function SetupChart({ t }: { t: BtTrade }) {
  const around = t.touch_time ?? t.time;
  const { data, isLoading } = useQuery({
    queryKey: ["setup-chart", t.symbol, around],
    queryFn: () => api<{ status: string; source: string; candles: { time: number; open: number; high: number; low: number; close: number }[] }>(`/api/strategies/chart/${t.symbol}?tf=M15&around=${around}`),
    staleTime: 600_000,
  });
  const candles = data?.candles ?? [];
  if (isLoading) return <div className="nodata">Učitavam svijeće…</div>;
  if (!candles.length) return <div className="nodata">nema podataka ({data?.source ?? "izvor"})</div>;
  const snap = (ts: number) => candles.reduce((b, c) => (Math.abs(c.time - ts) < Math.abs(b - ts) ? c.time : b), candles[0].time);
  const long = t.direction === "long";
  const markers: Marker[] = [
    ...(t.touch_time ? [{ time: snap(t.touch_time), position: (long ? "belowBar" : "aboveBar") as Marker["position"], color: "#4F8FD6", shape: "circle" as Marker["shape"], text: "dodir FVG" }] : []),
    { time: snap(t.cisd_time ?? t.time), position: long ? "belowBar" : "aboveBar", color: "#F5C451", shape: long ? "arrowUp" : "arrowDown", text: `CISD ${t.cisd_tf ?? ""}` },
    ...(t.exit_time ? [{ time: snap(t.exit_time), position: "aboveBar" as Marker["position"], color: t.r >= 0 ? "#34D399" : "#FB7185", shape: "circle" as Marker["shape"], text: `${t.r >= 0 ? "+" : ""}${t.r.toFixed(2)} R` }] : []),
  ];
  const levels: PriceLevel[] = [
    ...(t.zone ? [{ price: t.zone[1], color: "#4F8FD6", title: "H4 FVG", dashed: true }, { price: t.zone[0], color: "#4F8FD6", title: "H4 FVG", dashed: true }] : []),
    ...(t.erl != null ? [{ price: t.erl, color: "#34D399", title: "ERL (TP)" }] : t.target != null ? [{ price: t.target, color: "#34D399", title: "TP" }] : []),
    { price: t.cisd ?? t.entry, color: "#F5C451", title: "ulaz (CISD)" },
    { price: t.stop, color: "#FB7185", title: "SL", dashed: true },
  ];
  return (
    <div data-testid="setup-chart">
      <CandleChart candles={candles} markers={markers} levels={levels} height={300} />
      <div className="dim small" style={{ marginTop: 4 }}>
        M15 svijeće. Plavo: H4 FVG (IRL) i prvi dodir. Žuto: CISD ({t.cisd_tf ?? "—"}) i limit ulaz{t.qt ? ` · QT: dnevni Q${t.qt[0]}, 90-min Q${t.qt[1]} (samo potvrda)` : ""}. Zeleno: ERL = cilj. Crveno: SL. Izvor: {data?.source}. Provjeri: bi li ti ovdje ušao?
      </div>
    </div>
  );
}

const PARAM_LABEL: Record<string, string> = {
  tf: "Ulazni TF", session: "Sesija", clean: "Samo čisti trade (prvi dodir zone)", liq: "Sweep mora uzeti", zone_mode: "Sweep u zoni",
  smt: "SMT potreban", narrative: "Narativ na nižem TF-u", cisd_window: "CISD prozor (svijeća)", izlaz: "Izlaz (TP)",
  rule: "Pravilo", range_min: "Raspon (min)", stop: "Stop", model: "Ciklus", entry: "Ulaz",
  lo: "RSI razina", trend: "Trend filter", zero: "Samo uz nultu liniju", prosjeci: "Prosjeci", n: "Kanal (svijeća)", htf: "HTF filter", z: "Pojas (σ)",
  kz: "Killzone (ulaz)", f_hours: "Sati (Zagreb)", f_dbias: "Samo uz D bias", f_min_rr: "Min. R:R",
};
const VALUE_LABEL: Record<string, string> = {
  zg: "09–16 Zagreb", ldn_ny: "London 08–11 + NY 13–16 (Zagreb)", ERL: "ERL (prva vanjska likvidnost)", all: "cijeli dan", london: "London", ny_am: "NY jutro", ny_open: "NY 09:30", ny_fx: "NY 08:00",
  ltf: "bilo koji swing", H1: "H1 swing (značajna)", inside: "unutar zone", recent: "zona nedavno dodirnuta",
  breakout: "proboj raspona", first_candle: "smjer prve svijeće", range: "druga strana raspona", mid: "sredina raspona",
  daily: "dnevni", true_open: "povratak preko true opena", cisd: "CISD", true: "da", false: "ne", none: "bez", sma200: "iznad/ispod SMA200",
};
const lbl = (v: unknown) => VALUE_LABEL[String(v)] ?? String(v);
const pct = (v: number | null | undefined) => (v == null ? "—" : `${Math.round(v * 100)} %`);
const r2 = (v: number | null | undefined) => (v == null ? "—" : v.toFixed(2));

function useJob<T>(job: string | null, onDone?: (r: T) => void) {
  const q = useQuery({
    queryKey: ["bt-job", job],
    queryFn: () => api<Job<T>>(`/api/backtest/jobs/${job}`),
    enabled: !!job,
    refetchInterval: (query) => (query.state.data?.status === "running" || !query.state.data ? 1500 : false),
  });
  useEffect(() => { if (q.data?.status === "done" && q.data.result && onDone) onDone(q.data.result); }, [q.data, onDone]);
  return q.data;
}

function Equity({ eq }: { eq: number[] }) {
  if (eq.length < 2) return <div className="nodata">premalo tradeova</div>;
  const W = 600, H = 140;
  const lo = Math.min(0, ...eq), hi = Math.max(0, ...eq);
  const y = (v: number) => H - 8 - ((v - lo) / (hi - lo || 1)) * (H - 16);
  const pts = eq.map((v, i) => `${(i / (eq.length - 1)) * W},${y(v)}`).join(" ");
  return (
    <svg viewBox={`0 0 ${W} ${H}`} width="100%" role="img" aria-label="Krivulja kapitala u R" style={{ display: "block" }}>
      <line x1={0} x2={W} y1={y(0)} y2={y(0)} stroke="#1A1F26" strokeDasharray="3 4" />
      <polyline points={pts} fill="none" stroke={eq[eq.length - 1] >= 0 ? "#6EE7A0" : "#FB7185"} strokeWidth={1.6} />
    </svg>
  );
}

function Results({ r, onActivate }: { r: BT; onActivate?: () => void }) {
  return (
    <div>
      <div className="kpis" style={{ border: "1px solid var(--border)", borderRadius: 4 }}>
        <div className="kpi"><div className="l">Tradeova</div><div className="v">{r.pooled.n}</div><div className="s">{r.trades_per_week} tjedno</div></div>
        <div className="kpi"><div className="l">Win</div><div className="v">{pct(r.pooled.win)}</div></div>
        <div className="kpi"><div className="l">Ø R po tradeu</div><div className={`v ${(r.pooled.mean_r ?? 0) >= 0 ? "up" : "down"}`}>{r2(r.pooled.mean_r)}</div></div>
        <div className="kpi"><div className="l">Ukupno R</div><div className="v">{r2(r.pooled.sum_r)}</div><div className="s">1 % rizika ≈ {r.pooled.sum_r != null ? `${r.pooled.sum_r.toFixed(1)} %` : "—"}</div></div>
        <div className="kpi"><div className="l">Profit faktor</div><div className="v">{r2(r.pooled.pf)}</div></div>
        <div className="kpi"><div className="l">Najveći pad</div><div className="v down">{r2(r.pooled.max_dd_r)} R</div></div>
      </div>
      <div style={{ marginTop: 12 }}><Equity eq={r.equity} /></div>
      <table className="t" style={{ marginTop: 8 }}>
        <thead><tr><th>Par / godina</th><th className="n">n</th><th className="n">Win</th><th className="n">Ø R</th><th className="n">Σ R</th></tr></thead>
        <tbody>{Object.entries(r.cells).map(([k, c]) => <tr key={k}><td>{k}</td><td className="n">{c.n}</td><td className="n">{pct(c.win)}</td><td className={`n ${(c.mean_r ?? 0) >= 0 ? "up" : "down"}`}>{r2(c.mean_r)}</td><td className="n">{r2(c.sum_r)}</td></tr>)}</tbody>
      </table>
      <div className="row between" style={{ marginTop: 10 }}>
        <span className="row" style={{ gap: 6 }}><Unverified /><span className="dim small">{r.note}</span></span>
        {onActivate ? <button className="btn primary" onClick={onActivate}>Spremi u Moje strategije i uključi signale</button> : null}
      </div>
    </div>
  );
}

function StrategyBacktest({ fams }: { fams: Families }) {
  const qc = useQueryClient();
  const [pick, setFamily] = useState("marko_v4");
  const [open, setOpen] = useState<number | null>(null);
  const family = fams.families[pick] ? pick : Object.keys(fams.families)[0];
  const spec = fams.families[family];
  const [params, setParams] = useState<Params>({});
  const [years, setYears] = useState<number[]>([2022, 2023, 2024]);
  const [job, setJob] = useState<string | null>(null);
  const [res, setRes] = useState<BT | null>(null);
  const status = useJob<BT>(job, setRes);
  const run = useMutation({ mutationFn: () => post<{ job: string }>("/api/backtest/run", { family, params, years }), onSuccess: (d) => { setRes(null); setJob(d.job); } });
  const activate = useMutation({ mutationFn: () => post("/api/backtest/activate", { family, params, stats: res ? { cells: res.cells } : null }), onSuccess: () => qc.invalidateQueries() });
  return (
    <div className="grid m1" style={{ gridTemplateColumns: "320px minmax(0, 1fr)", alignItems: "start" }}>
      <Panel title="Postavke strategije">
        <label>Strategija</label>
        <select value={family} onChange={(e) => { setFamily(e.target.value); setParams({}); }}>
          {Object.entries(fams.families).map(([k, f]) => <option key={k} value={k}>{f.name}</option>)}
        </select>
        {Object.entries(spec.params).map(([k, opts]) => (
          <div key={k}>
            <label>{PARAM_LABEL[k] ?? k}</label>
            <select value={String(params[k] ?? opts[0])} onChange={(e) => { const v = opts.find((o) => String(o) === e.target.value); setParams({ ...params, [k]: v as string }); }}>
              {opts.map((o) => <option key={String(o)} value={String(o)}>{lbl(o)}</option>)}
            </select>
          </div>
        ))}
        <label>Godine (HistData EURUSD + GBPUSD)</label>
        <div className="row wrap" style={{ gap: 6 }}>
          {fams.years.map((y) => (
            <button key={y} className={`btn ${years.includes(y) ? "on" : ""}`} onClick={() => setYears(years.includes(y) ? years.filter((x) => x !== y) : [...years, y].sort())}>{y}</button>
          ))}
        </div>
        <button className="btn primary" style={{ marginTop: 14, width: "100%", minHeight: 38 }} onClick={() => run.mutate()} disabled={run.isPending || status?.status === "running" || !years.length}>
          {status?.status === "running" ? `Računam… ${Math.round((status.progress ?? 0) * 100)} %` : "Pokreni backtest"}
        </button>
        <div className="dim small" style={{ marginTop: 8 }}>Isti podaci i isti simulator kao Laboratorij: troškovi uključeni, stop se provjerava prije cilja. Rezultat na godinama koje gledaš je „in-sample“.</div>
      </Panel>
      <Panel title="Rezultat" sub={res ? res.name : ""} right={fams.active ? <span className="tag amber">aktivna: {fams.active.name}</span> : undefined}>
        {status?.status === "error" ? <div className="summary bad">{status.error}</div> : null}
        {res ? <Results r={res} onActivate={() => activate.mutate()} /> : <div className="nodata">{status?.status === "running" ? status.message : "odaberi postavke i pokreni backtest"}</div>}
        {activate.isSuccess ? <div className="summary good" style={{ marginTop: 8 }}>Spremljeno u <Link to="/moje-strategije">Moje strategije</Link> i uključeno: signali idu samo tebi (forward test, NEPOTVRĐENO). Backtest 70/30 radi u pozadini.</div> : null}
        {activate.error ? <div className="summary bad" style={{ marginTop: 8 }}>{(activate.error as Error).message}</div> : null}
        {res?.trades?.length ? (
          <table className="t" style={{ marginTop: 12 }}>
            <thead><tr><th>Vrijeme</th><th>Par</th><th>Smjer</th><th className="n">Ulaz</th><th className="n">R</th><th>Izlaz</th><th /></tr></thead>
            <tbody>
              {res.trades.slice(-50).reverse().map((t, i) => (
                <Fragment key={i}>
                  <tr>
                    <td className="mono small">{new Date(t.time * 1000).toLocaleString("hr-HR")}</td><td>{t.symbol}{t.cisd_tf ? <span className="dim small"> · CISD {t.cisd_tf}</span> : null}</td>
                    <td className={t.direction === "long" ? "up" : "down"}>{t.direction.toUpperCase()}</td><td className="n">{fmtPrice(t.entry)}</td>
                    <td className={`n ${t.r >= 0 ? "up" : "down"}`}>{t.r.toFixed(2)}</td><td className="small">{t.exit_reason}</td>
                    <td className="n" style={{ whiteSpace: "nowrap" }}>
                      {t.zone ? <button className={`btn ${open === i ? "on" : ""}`} data-testid="setup-toggle" onClick={() => setOpen(open === i ? null : i)}>Setup</button> : null}{" "}
                      <Link className="btn" to={`/chart?s=${t.symbol}&tf=M15&src=histdata&t=${t.time}`}>Chart</Link>
                    </td>
                  </tr>
                  {open === i ? <tr><td colSpan={7} style={{ whiteSpace: "normal" }}><SetupChart t={t} /></td></tr> : null}
                </Fragment>
              ))}
            </tbody>
          </table>
        ) : null}
      </Panel>
    </div>
  );
}

interface BlindStats { n: number; min_n: number; mean_r: number | null; sum_r: number; win: number | null; pf: number | null; p: number | null; state: string; text: string; criteria: string; suspicious: boolean }
const BLIND_KEY = "st_blind_session";

/** Round 34: is the user's own eye profitable? Server-chosen random market and day, date hidden, net R after costs. */
function BlindTest({ onGenerate }: { onGenerate: () => void }) {
  const qc = useQueryClient();
  const [ses, setSes] = useState<Challenge | null>(() => {
    try { const v = localStorage.getItem(BLIND_KEY); return v ? (JSON.parse(v) as Challenge) : null; } catch { return null; }
  });
  const { data: st } = useQuery({ queryKey: ["blind"], queryFn: () => api<BlindStats>("/api/backtest/blind"), refetchInterval: 20_000 });
  const start = useMutation({
    mutationFn: () => post<Challenge & { status: string; message?: string }>("/api/backtest/blind", {}),
    onSuccess: (d) => {
      if (d.status !== "ok") return;
      const c = { id: d.id, title: d.title, symbol: d.symbol, tf: d.tf, around: d.around };
      try { localStorage.setItem(BLIND_KEY, JSON.stringify(c)); } catch { /* private mode */ }
      setSes(c);
      qc.invalidateQueries({ queryKey: ["blind"] });
    },
  });
  const tone = st?.state === "prolaz" ? "green" : st?.state === "pad" ? "red" : "blue";
  return (
    <>
      <Panel title="Slijepi test · krug 34" sub={st?.criteria ?? ""} right={st ? <span className={`tag ${tone}`} data-testid="blind-state">{st.state === "premalo" ? `${st.n}/${st.min_n}` : st.state.toUpperCase()}</span> : undefined} style={{ marginBottom: 12 }}>
        <div className="small" style={{ marginBottom: 8 }}>
          Aplikacija izabere nasumično tržište i dan, <b>datum je skriven</b>, budućnost se otkriva svijeću po svijeću. Tradeaj kako inače tradeaš (KUPI/PRODAJ, pa STOP i CILJ klikom). Broje se samo tradeovi iz slijepih sesija, <b>nakon troškova</b>. Tako mjerimo imaš li prednost „na oko“, prije nego bilo što pretvaramo u bota.
        </div>
        {st ? (
          <div className="kpis" style={{ border: "1px solid var(--border)", borderRadius: 4 }}>
            <div className="kpi"><div className="l">Slijepih tradeova</div><div className="v">{st.n}</div><div className="s">cilj ≥ {st.min_n}</div></div>
            <div className="kpi"><div className="l">Ø neto R</div><div className={`v ${(st.mean_r ?? 0) >= 0 ? "up" : "down"}`}>{st.mean_r == null ? "—" : `${st.mean_r > 0 ? "+" : ""}${st.mean_r.toFixed(2)}`}</div><div className="s">Σ {st.sum_r.toFixed(1)} R</div></div>
            <div className="kpi"><div className="l">Pogodak</div><div className="v">{pct(st.win)}</div><div className="s">PF {st.pf == null ? "—" : st.pf.toFixed(2)}</div></div>
            <div className="kpi"><div className="l">p (Ø R &gt; 0)</div><div className="v">{st.p == null ? "—" : st.p.toFixed(3)}</div><div className="s">&lt; 0,05 nakon 50</div></div>
          </div>
        ) : null}
        {st ? <div className={`summary ${st.state === "prolaz" ? "good" : st.state === "pad" ? "bad" : "info"}`} style={{ marginTop: 8 }}>{st.text}{st.suspicious ? " Sumnja: win > 70 % uz PF > 2 — provjeri ponavljaš li iste dane." : ""}</div> : null}
        <div className="row wrap" style={{ gap: 8, marginTop: 10 }}>
          <button className="btn primary" data-testid="blind-new" onClick={() => start.mutate()} disabled={start.isPending}>{ses ? "Novi slijepi dan" : "Započni slijepi test"}</button>
          {ses ? <span className="dim small">Svaki novi dan = novo nasumično tržište i datum. Preporuka: 2–5 tradeova po danu, pa novi dan.</span> : null}
        </div>
        {start.data && start.data.status !== "ok" ? <div className="summary bad" style={{ marginTop: 8 }}>{start.data.message}</div> : null}
      </Panel>
      {ses ? <ErrorBoundary key={ses.id} name="replay" autoRetry><Replay challenge={ses} onGenerate={onGenerate} /></ErrorBoundary> : null}
    </>
  );
}

function ManualTrades() {
  const qc = useQueryClient();
  const nav = useNavigate();
  const { data } = useQuery({ queryKey: ["bt-manual"], queryFn: () => api<{ items: Manual[]; n: number; sum_r: number; win: number | null }>("/api/backtest/manual") });
  const rm = useMutation({ mutationFn: (id: number) => del(`/api/backtest/manual/${id}`), onSuccess: () => qc.invalidateQueries({ queryKey: ["bt-manual"] }) });
  return (
    <Panel title="Moji tradeovi (ručni backtest)" sub={`${data?.n ?? 0} označeno · Σ ${data?.sum_r ?? 0} R · win ${pct(data?.win)}`}
      right={<button className="btn primary" onClick={() => nav("/chart?s=EURUSD&tf=M15&src=histdata&tool=trade")}>Označi trade na chartu</button>}>
      <div className="muted small" style={{ marginBottom: 8 }}>
        Na chartu (izvor HISTDATA, 2022–2025) odaberi alat <b>„Označi trade“</b> i klikni tri točke: <b>ulaz → stop → cilj</b>. Smjer se određuje sam (cilj iznad ulaza = long). Aplikacija odmah izmjeri ishod na M1 podacima. Preporuka: barem 10 tradeova točno onako kako ti trejdaš.
      </div>
      {data?.items.length ? (
        <table className="t">
          <thead><tr><th>Vrijeme</th><th>Par</th><th>TF</th><th>Smjer</th><th className="n">Ulaz</th><th className="n">Stop</th><th className="n">Cilj</th><th>Ishod</th><th>Bilješka</th><th /></tr></thead>
          <tbody>
            {data.items.map((t) => (
              <tr key={t.id}>
                <td className="mono small">{new Date(t.time * 1000).toLocaleString("hr-HR")}</td><td>{t.symbol}</td><td>{t.timeframe}</td>
                <td className={t.direction === "long" ? "up" : "down"}>{t.direction.toUpperCase()}</td>
                <td className="n">{fmtPrice(t.entry)}</td><td className="n">{fmtPrice(t.stop)}</td><td className="n">{fmtPrice(t.target)}</td>
                <td className={(t.outcome.r ?? 0) >= 0 ? "up" : "down"}>{t.outcome.status === "no_data" ? "nema podataka" : `${t.outcome.status} ${t.outcome.r != null ? `${t.outcome.r > 0 ? "+" : ""}${t.outcome.r} R` : ""}`}</td>
                <td className="small muted" style={{ whiteSpace: "normal", maxWidth: 220 }}>{t.note}</td>
                <td className="n"><span className="row" style={{ gap: 4, justifyContent: "flex-end" }}>
                  <Link className="btn" to={`/chart?s=${t.symbol}&tf=${t.timeframe}&src=histdata&t=${t.time}`}>Chart</Link>
                  <button className="btn" onClick={() => rm.mutate(t.id)} aria-label="Obriši">✕</button>
                </span></td>
              </tr>
            ))}
          </tbody>
        </table>
      ) : <div className="nodata">još nema označenih tradeova</div>}
    </Panel>
  );
}

function AnalyseToCode({ fams, autoStart }: { fams: Families; autoStart?: boolean }) {
  const qc = useQueryClient();
  const [family, setFamily] = useState("auto");
  const [job, setJob] = useState<string | null>(null);
  const { data: last } = useQuery({ queryKey: ["bt-analysis"], queryFn: () => api<Analysis>("/api/backtest/analysis") });
  const status = useJob<Analysis>(job, () => qc.invalidateQueries({ queryKey: ["bt-analysis"] }));
  const go = useMutation({ mutationFn: () => post<{ job: string }>("/api/backtest/analyse", { family }), onSuccess: (d) => setJob(d.job) });
  const [started, setStarted] = useState(false);
  useEffect(() => { if (autoStart && !started) { setStarted(true); go.mutate(); } }, [autoStart, started, go]);
  const nav = useNavigate();
  const [name, setName] = useState("Moja strategija");
  const [open, setOpen] = useState<number | null>(null);
  const activate = useMutation({
    mutationFn: (p?: Params) => post<{ id: number }>("/api/strategies/from-analysis", { name, params: p ?? null }),
    onSuccess: (d) => { qc.invalidateQueries({ queryKey: ["my-strategies"] }); nav(`/moje-strategije?id=${d.id}`); },
  });
  const exportJson = async () => {
    const d = await api<unknown>("/api/backtest/export");
    const blob = new Blob([JSON.stringify(d, null, 2)], { type: "application/json" });
    const a = document.createElement("a");
    a.href = URL.createObjectURL(blob);
    a.download = "smarttrade_moji_tradeovi.json";
    a.click();
  };
  const a = status?.status === "done" ? status.result ?? last : last;
  const s = a?.summary as Record<string, number | null> | undefined;
  return (
    <Panel title="Analiza tvojih tradeova → kod" sub="što imaju zajedničko i koje postavke ih ponavljaju"
      right={<span className="row" style={{ gap: 6 }}>
        <select value={family} onChange={(e) => setFamily(e.target.value)} style={{ width: 260, minHeight: 30 }}><option value="auto">Sve strategije (automatski)</option>{Object.entries(fams.families).map(([k, f]) => <option key={k} value={k}>{f.name}</option>)}</select>
        <button className="btn primary" onClick={() => go.mutate()} disabled={go.isPending || status?.status === "running"}>{status?.status === "running" ? `${Math.round((status.progress ?? 0) * 100)} %` : "Generiraj"}</button>
        <button className="btn" onClick={exportJson}>Izvezi za Claude</button>
      </span>}>
      {go.error ? <div className="summary bad">{(go.error as Error).message}</div> : null}
      {status?.status === "running" ? <div className="nodata">{status.message}</div> : null}
      {status?.status === "error" ? <div className="summary bad">{status.error}</div> : null}
      {a && a.status === "ok" && s ? (
        <>
          {a.strategy ? (
            <div style={{ marginBottom: 16 }}>
              <div className="summary good" style={{ display: "block" }}>
                <b>Generirana strategija: {a.strategy.name}</b> · ponavlja <b>{a.strategy.match}</b> tvojih tradeova.
              </div>
              <div className="grid g2" style={{ marginTop: 10 }}>
                <div>
                  <div className="eyebrow">Pravila (iz tvojih tradeova)</div>
                  <ol style={{ margin: "6px 0 0 18px", padding: 0, color: "var(--text-2)" }}>{a.strategy.rules.map((x, i) => <li key={i} style={{ marginBottom: 4 }}>{x}</li>)}</ol>
                  {a.tags && Object.keys(a.tags).length ? <div className="dim small" style={{ marginTop: 8 }}>Tvoje oznake: {Object.entries(a.tags).map(([k, v]) => `${k} ×${v}`).join(", ")}</div> : null}
                </div>
                <div>
                  <div className="row between"><div className="eyebrow">Kod strategije</div><button className="btn" onClick={() => navigator.clipboard?.writeText(a.strategy!.code)}>Kopiraj</button></div>
                  <pre className="mono" style={{ fontSize: 11, background: "var(--panel-2)", border: "1px solid var(--border)", borderRadius: 4, padding: 10, overflowX: "auto", maxHeight: 280, marginTop: 6 }}>{a.strategy.code}</pre>
                </div>
              </div>
              <div className="row wrap" style={{ gap: 8, marginTop: 10 }}>
                <input value={name} maxLength={120} onChange={(e) => setName(e.target.value)} aria-label="Ime strategije" style={{ flex: "1 1 200px", maxWidth: 320 }} />
                <button className="btn primary" onClick={() => activate.mutate(undefined)} disabled={activate.isPending || !name.trim()}>Spremi u Moje strategije → backtest 70/30</button>
                <span className="dim small">Tržišta: {(a.strategy.symbols ?? a.symbols ?? []).join(", ")}. Signale uključuješ tamo (forward test, samo tebi).</span>
              </div>
              {activate.error ? <div className="summary bad" style={{ marginTop: 8 }}>{(activate.error as Error).message}</div> : null}
              {a.skipped?.length ? <div className="summary warn" style={{ marginTop: 8 }}>Preskočeno (nema podataka ili drugo tržište): {a.skipped.join(", ")}</div> : null}
            </div>
          ) : null}
          <div className="eyebrow">Što tvoji tradeovi imaju zajedničko ({s.n} tradeova)</div>
          <div className="kpis" style={{ border: "1px solid var(--border)", borderRadius: 4, marginTop: 6 }}>
            <div className="kpi"><div className="l">U smjeru D biasa</div><div className="v">{pct(s.bias_D)}</div><div className="s">W {pct(s.bias_W)} · H4 {pct(s.bias_H4)} · H1 {pct(s.bias_H1)}</div></div>
            <div className="kpi"><div className="l">U HTF FVG zoni</div><div className="v">{pct(s.htf_zone)}</div></div>
            <div className="kpi"><div className="l">Sweep prije ulaza</div><div className="v">{pct(s.sweep)}</div></div>
            <div className="kpi"><div className="l">CISD nakon sweepa</div><div className="v">{pct(s.cisd)}</div></div>
            <div className="kpi"><div className="l">09–16 Zagreb</div><div className="v">{pct(s.in_9_16)}</div><div className="s">{s.hour_min ?? "—"}–{s.hour_max ?? "—"} h</div></div>
            <div className="kpi"><div className="l">Medijan R:R</div><div className="v">{r2(s.rr_median)}</div><div className="s">stop {s.stop_pips_median != null ? `${s.stop_pips_median} pipsa` : `${s.stop_pct_median ?? "—"} %`}</div></div>
          </div>
          {a.best ? (
            <div style={{ marginTop: 14 }}>
              <div className="eyebrow">Postavke koje najbolje ponavljaju tvoje tradeove ({a.n_configs} isprobano)</div>
              <div className={`summary ${a.best.matched >= (s.n ?? 0) * 0.6 ? "good" : "warn"}`} style={{ marginTop: 6 }}>
                Kod pogađa <b>{a.best.matched} od {s.n}</b> tvojih tradeova (isti smjer, ±2 h unutardnevno / ±1,5 svijeće dnevno), uz ukupno {a.best.signals} signala u tom razdoblju.
                {a.best.matched < (s.n ?? 0) * 0.6 ? " Manje od 60 %: tvoje pravilo vjerojatno nije u postojećim parametrima. Izvezi tradeove i pošalji ih Claudeu da napiše novi kod." : ""}
              </div>
              <div className="row wrap" style={{ gap: 6, marginTop: 8 }}>{Object.entries(a.best.params).map(([k, v]) => <span key={k} className="tag">{PARAM_LABEL[k] ?? k}: {lbl(v)}</span>)}</div>
            </div>
          ) : null}
          {a.stability ? <StabilityPanel st={a.stability} /> : null}
          <table className="t" style={{ marginTop: 12 }}>
            <thead><tr><th>Trade</th><th>Pogođen</th><th>HTF zona</th><th>Sweep</th><th>CISD</th><th>Sat</th><th>Što nedostaje</th><th>Najbliži signal koda</th><th /></tr></thead>
            <tbody>
              {a.per_trade?.map((t) => (
                <Fragment key={t.id}>
                <tr>
                  <td className="small">{["EURUSD", "GBPUSD"].includes(t.symbol) ? <Link to={`/chart?s=${t.symbol}&tf=M15&src=histdata&t=${t.time}`}>{t.symbol} {t.direction} {new Date(t.time * 1000).toLocaleDateString("hr-HR")}</Link> : `${t.symbol} ${t.direction} ${new Date(t.time * 1000).toLocaleDateString("hr-HR")}`}</td>
                  <td>{t.matched ? <span className="tag green">da</span> : <span className="tag red">ne</span>}</td>
                  <td>{t.features.htf_zone ?? "—"}</td><td>{t.features.sweep ? "da" : "ne"}</td><td>{t.features.cisd ? "da" : "ne"}</td>
                  <td className="mono small">{t.features.zg_hour ?? "—"}</td><td className="small muted" style={{ whiteSpace: "normal" }}>{t.missing.join(", ") || "—"}</td>
                  <td className="small">{t.nearest ? <span className={t.nearest.direction === t.direction ? "" : "down"}>{t.nearest.dt_h > 0 ? "+" : ""}{t.nearest.dt_h} h</span> : <span className="dim">—</span>}</td>
                  <td><button className="btn" style={{ minHeight: 24, fontSize: 11 }} onClick={() => setOpen(open === t.id ? null : t.id)}>{open === t.id ? "Zatvori" : "Usporedi"}</button></td>
                </tr>
                {open === t.id ? <tr><td colSpan={9} style={{ whiteSpace: "normal" }}><CompareChart t={t} /></td></tr> : null}
                </Fragment>
              ))}
            </tbody>
          </table>
          {a.backtest ? (
            <div style={{ marginTop: 14 }}>
              <div className="eyebrow">Backtest tih postavki na razdoblju tvojih tradeova (in-sample, {a.years?.join(", ")})</div>
              <Results r={a.backtest} />
            </div>
          ) : null}
          <div className="dim small" style={{ marginTop: 8 }}>{a.note}</div>
        </>
      ) : a && a.status === "no_data" ? <div className="nodata">{a.message}</div> : !status ? <div className="nodata">Označi tradeove pa klikni „Analiziraj“. Za 10 tradeova analiza traje 1–3 minute.</div> : null}
    </Panel>
  );
}

interface ChResult { user: string; user_id: number; n: number; sum_r: number; mean_r: number; win: number }
interface ChItem extends Challenge { created_by: string; created_at: string; participants: number; mine: ChResult | null }

function Leaderboard({ id }: { id: string }) {
  const { data } = useQuery({ queryKey: ["challenge", id], queryFn: () => api<Challenge & { results: ChResult[] }>(`/api/challenges/${id}`), refetchInterval: 30_000 });
  const res = data?.results ?? [];
  return res.length ? (
    <table className="t" data-testid="leaderboard">
      <thead><tr><th>#</th><th>Tko</th><th className="n">Tradeova</th><th className="n">Σ R</th><th className="n">Ø R</th><th className="n">Win</th></tr></thead>
      <tbody>{res.map((r, i) => <tr key={r.user_id}><td>{i + 1}</td><td>{r.user}</td><td className="n">{r.n}</td><td className={`n ${r.sum_r >= 0 ? "up" : "down"}`}>{r.sum_r.toFixed(2)}</td><td className="n">{r.mean_r.toFixed(2)}</td><td className="n">{pct(r.win)}</td></tr>)}</tbody>
    </table>
  ) : <div className="nodata">Još nitko nije zatvorio trade u ovom izazovu.</div>;
}

/** Blind challenges: everyone trades the same hidden day; the leaderboard compares decisions on identical candles. */
function Challenges({ onPlay }: { onPlay: (c: Challenge) => void }) {
  const qc = useQueryClient();
  const { data } = useQuery({ queryKey: ["challenges"], queryFn: () => api<{ items: ChItem[]; is_admin: boolean }>("/api/challenges") });
  const { data: mk } = useQuery({ queryKey: ["markets"], queryFn: () => api<{ markets: MarketInfo[] }>("/api/strategies/markets"), staleTime: 600_000 });
  const [title, setTitle] = useState("");
  const [symbol, setSymbol] = useState("EURUSD");
  const [tf, setTf] = useState("M15");
  const [sel, setSel] = useState<string | null>(null);
  const create = useMutation({ mutationFn: () => post<ChItem>("/api/challenges", { title, symbol, tf }), onSuccess: () => { setTitle(""); qc.invalidateQueries({ queryKey: ["challenges"] }); } });
  const remove = useMutation({ mutationFn: (id: string) => del(`/api/challenges/${id}`), onSuccess: () => qc.invalidateQueries({ queryKey: ["challenges"] }) });
  const market = mk?.markets.find((m) => m.symbol === symbol);
  const items = data?.items ?? [];
  return (
    <div className="grid m1" style={{ gridTemplateColumns: "minmax(0, 1fr) minmax(0, 1fr)", alignItems: "start" }}>
      <Panel title="Slijepi izazovi" sub="isti skriveni dan za sve" className="qf-scroll">
        <div className="small muted" style={{ marginBottom: 8 }}>Admin zada tržište i TF, aplikacija izabere nasumičan dan koji nitko ne zna. Svi tradaju iste svijeće (datum je skriven, vidi se samo sat), a ljestvica uspoređuje odluke. Tradeovi se spremaju i u tvoje tradeove na suho.</div>
        {items.length ? (
          <table className="t">
            <thead><tr><th>Izazov</th><th>Tržište</th><th className="n">Sudionika</th><th className="n">Moj Σ R</th><th /></tr></thead>
            <tbody>{items.map((c) => (
              <tr key={c.id} className={sel === c.id ? "on" : ""}>
                <td><button className="btn" style={{ minHeight: 24, fontSize: 11 }} onClick={() => setSel(c.id)}>{c.title}</button></td>
                <td className="small">{c.symbol} · {c.tf}</td><td className="n">{c.participants}</td>
                <td className="n">{c.mine ? c.mine.sum_r.toFixed(2) : "—"}</td>
                <td className="row" style={{ gap: 4 }}>
                  <button className="btn primary" style={{ minHeight: 24, fontSize: 11 }} onClick={() => onPlay(c)}>Igraj</button>
                  {data?.is_admin ? <button className="btn" style={{ minHeight: 24, fontSize: 11 }} onClick={() => { if (confirm(`Obrisati izazov „${c.title}“?`)) remove.mutate(c.id); }}>×</button> : null}
                </td>
              </tr>
            ))}</tbody>
          </table>
        ) : <div className="nodata">Još nema izazova.{data?.is_admin ? " Napravi prvi desno." : " Admin ih dodaje."}</div>}
      </Panel>
      <div style={{ display: "flex", flexDirection: "column", gap: 12, minWidth: 0 }}>
        {sel ? <Panel title="Ljestvica" sub={items.find((c) => c.id === sel)?.title}><Leaderboard id={sel} /></Panel> : null}
        {data?.is_admin ? (
          <Panel title="Novi izazov" sub="samo admin">
            <label>Naslov</label>
            <input value={title} maxLength={80} placeholder="npr. Petak EURUSD" onChange={(e) => setTitle(e.target.value)} />
            <label>Tržište</label>
            <select value={symbol} onChange={(e) => setSymbol(e.target.value)}>
              {(mk?.markets ?? []).filter((m) => m.available).map((m) => <option key={m.symbol} value={m.symbol}>{m.symbol}</option>)}
            </select>
            <label>TF</label>
            <select value={tf} onChange={(e) => setTf(e.target.value)}>
              {(market?.tfs ?? ["M15"]).filter((t) => ["M5", "M15", "H1", "H4", "D"].includes(t)).map((t) => <option key={t}>{t}</option>)}
            </select>
            <button className="btn primary" style={{ width: "100%", marginTop: 10 }} disabled={!title.trim() || create.isPending} onClick={() => create.mutate()}>Napravi (nasumičan dan)</button>
            {create.error ? <div className="summary bad" style={{ marginTop: 8 }}>{(create.error as Error).message}</div> : null}
          </Panel>
        ) : null}
      </div>
    </div>
  );
}

export default function Backtest() {
  const { data: fams } = useQuery({ queryKey: ["bt-families"], queryFn: () => api<Families>("/api/backtest/families") });
  const qc = useQueryClient();
  const [sp, setSp] = useSearchParams();
  const [tab, setTabState] = useState(() => (["analyse", "manual", "strategy", "izazovi", "slijepo"].includes(sp.get("tab") ?? "") ? sp.get("tab")! : "dry"));
  const { data: chs } = useQuery({ queryKey: ["challenges"], queryFn: () => api<{ items: ChItem[] }>("/api/challenges"), enabled: !!sp.get("izazov") });
  const challenge = chs?.items.find((c) => c.id === sp.get("izazov")) ?? null;
  const setTab = (t: string) => { setTabState(t); if (t !== "dry" && sp.get("izazov")) setSp({}); };
  const [autoGen, setAutoGen] = useState(false);
  const off = useMutation({ mutationFn: () => api("/api/backtest/activate", { method: "DELETE" }), onSuccess: () => qc.invalidateQueries() });
  if (!fams) return <div className="nodata">Učitavanje…</div>;
  return (
    <>
      <PageHead eyebrow="BACKTESTING · NA SUHO → STRATEGIJA → AUTOMATIZACIJA" title="Backtesting"
        lead="Tradaj na povijesnom chartu svijeću po svijeću (forex, kripto, zlato, dionice; budućnost je skrivena). Aplikacija snima svaki ulaz, stop, cilj i izlaz, a nakon ~10 tradeova generira strategiju i kod koji tradaju kao ti. Spremljenu strategiju backtestiraš 70/30 i uključiš kao signale samo za sebe." />
      <div className="row between wrap" style={{ marginBottom: 12, gap: 8 }}>
        <div className="seg">
          {[["dry", "1 · Na suho (replay)"], ["analyse", "2 · Generiraj strategiju i kod"], ["slijepo", "Slijepi test (ja)"], ["manual", "Moji tradeovi"], ["strategy", "Backtest pravila"], ["izazovi", "Izazovi"]].map(([k, l]) => <button key={k} className={tab === k ? "on" : ""} onClick={() => setTab(k)}>{l}</button>)}
        </div>
        {fams.active ? <span className="row" style={{ gap: 6 }}><Link className="tag amber" to="/moje-strategije">tvoje aktivne strategije: {fams.active_count ?? 1}</Link><button className="btn" onClick={() => off.mutate()}>Pauziraj sve moje</button></span> : <Link className="dim small" to="/moje-strategije">Moje strategije → nijedna aktivna</Link>}
      </div>
      {tab === "dry" && challenge ? (
        <>
          <div className="row wrap" style={{ gap: 8, marginBottom: 8 }}><span className="small muted">Igraš izazov „{challenge.title}“. Tradeovi dobivaju oznaku izazova.</span><button className="btn" onClick={() => setSp({})}>Izađi iz izazova</button></div>
          <ErrorBoundary key={challenge.id} name="replay" autoRetry><Replay challenge={challenge} onGenerate={() => { setAutoGen(true); setTab("analyse"); }} /></ErrorBoundary>
          <Panel title="Ljestvica" sub={challenge.title}><Leaderboard id={challenge.id} /></Panel>
        </>
      ) : tab === "dry" && sp.get("izazov") ? <div className="nodata">Učitavam izazov…</div>
      : tab === "slijepo" ? <BlindTest onGenerate={() => { setAutoGen(true); setTab("analyse"); }} />
      : tab === "izazovi" ? <Challenges onPlay={(c) => { setSp({ izazov: c.id }); setTabState("dry"); }} />
      : tab === "dry" ? <ErrorBoundary key="free" name="replay" autoRetry><Replay onGenerate={() => { setAutoGen(true); setTab("analyse"); }} /></ErrorBoundary> : tab === "strategy" ? <StrategyBacktest fams={fams} /> : tab === "manual" ? <ManualTrades /> : <AnalyseToCode fams={fams} autoStart={autoGen} />}
      <Disclaimer />
    </>
  );
}
