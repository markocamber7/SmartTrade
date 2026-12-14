import { useQuery } from "@tanstack/react-query";
import { useSearchParams } from "react-router-dom";
import { PageHead, Panel, StatusBadge } from "../components/Shell";
import { SymbolSearch } from "../components/SymbolSearch";
import { api } from "../lib/api";

interface Cycle {
  cycle: string; quarter: number | null; phase?: string; true_open?: number | null; price?: number | null;
  q1_high?: number | null; q1_low?: number | null; vs_true_open?: string | null; bias?: number; happened: string; expect: string;
}
interface Sig { key: string; symbol: string; dir: number; entry: number; stop: number; target: number; rr: number; at: string; why: string; result_r: number | null; exit?: string }
interface MarketState { symbol: string; status: string; is_demo?: boolean; price?: number; day_quarter_name?: string; cycles: Cycle[]; signal?: Sig | null }
export interface QtRes {
  states: MarketState[]; signals: Sig[]; paper: { n: number; mean_r: number | null; win: number | null };
  updated_at: string | null; backtest_note: string; disclaimer: string;
}

const CYCLE: Record<string, string> = { year: "Godina", month: "Mjesec", week: "Tjedan", day: "Dan", session: "Sesija (90 min)" };
const ORDER = ["day", "session", "week", "month", "year"];
const LETTER = ["A", "M", "D", "X"];
const PHASE_HR = ["akumulacija", "manipulacija", "distribucija", "preokret / nastavak"];
const fmt = (v: number | null | undefined) => (v == null ? "—" : Math.abs(v) >= 100 ? v.toLocaleString("hr-HR", { maximumFractionDigits: 2 }) : v.toFixed(5));
const when = (s: string) => new Date(s).toLocaleString("hr-HR", { day: "2-digit", month: "2-digit", hour: "2-digit", minute: "2-digit" });
const UP = "var(--green)", DOWN = "var(--red)";

/** Q1..Q4 strip: past quarters dim, the current one lit (green/red when QT has a direction, amber otherwise). */
function QuarterBar({ q, bias }: { q: number | null; bias?: number }) {
  const on = bias ? (bias > 0 ? UP : DOWN) : "var(--amber)";
  return (
    <div style={{ display: "grid", gridTemplateColumns: "repeat(4, 1fr)", gap: 4, minWidth: 0 }} aria-label={q ? `kvartal Q${q} od 4` : "kvartal nepoznat"}>
      {LETTER.map((l, i) => {
        const n = i + 1, cur = q === n, past = q != null && n < q;
        return (
          <div key={l} title={`Q${n} · ${PHASE_HR[i]}`} style={{
            textAlign: "center", padding: "5px 0", borderRadius: 8, fontSize: 11, fontFamily: "var(--mono)", whiteSpace: "nowrap", overflow: "hidden",
            border: `1px solid ${cur ? on : "var(--border-2)"}`, background: cur ? `color-mix(in srgb, ${on} 22%, transparent)` : past ? "var(--panel-2)" : "transparent",
            color: cur ? on : past ? "var(--muted)" : "var(--dim)", fontWeight: cur ? 700 : 400,
          }}>Q{n} {l}</div>
        );
      })}
    </div>
  );
}

function Dir({ bias, big }: { bias?: number; big?: boolean }) {
  const s = big ? { fontSize: 14, padding: "5px 10px", fontWeight: 700 } : { fontWeight: 700 };
  if (!bias) return <span className="tag" style={s}>bez smjera</span>;
  return <span className={`tag ${bias > 0 ? "green" : "red"}`} style={s}>{bias > 0 ? "▲ GORE" : "▼ DOLJE"}</span>;
}

function CycleRow({ c }: { c: Cycle }) {
  return (
    <div style={{ padding: "12px 0", borderTop: "1px solid var(--border)" }}>
      <div style={{ display: "grid", gridTemplateColumns: "minmax(80px, 120px) minmax(150px, 1fr) auto", gap: 10, alignItems: "center" }}>
        <div><b>{CYCLE[c.cycle] ?? c.cycle}</b>{c.phase ? <div className="dim small">{c.phase}</div> : null}</div>
        <QuarterBar q={c.quarter} bias={c.bias} />
        <Dir bias={c.bias} />
      </div>
      <div className="small" style={{ marginTop: 8, lineHeight: 1.55 }}>
        <div><span className="muted">Dogodilo se:</span> {c.happened}</div>
        <div style={{ color: c.bias ? (c.bias > 0 ? UP : DOWN) : "var(--text)" }}><span className="muted">QT očekuje:</span> {c.expect}</div>
        {c.true_open != null ? <div className="dim mono" style={{ marginTop: 2 }}>true open {fmt(c.true_open)}{c.vs_true_open ? ` · cijena ${c.vs_true_open}` : ""}{c.q1_low != null && c.q1_high != null ? ` · Q1 raspon ${fmt(c.q1_low)} – ${fmt(c.q1_high)}` : ""}</div> : null}
      </div>
    </div>
  );
}

function MarketCard({ m }: { m: MarketState }) {
  if (m.status !== "ok") {
    return (
      <section className="panel" style={{ padding: 14 }}>
        <div className="row between"><b style={{ fontSize: 16 }}>{m.symbol}</b><span className="tag">nema podataka</span></div>
      </section>
    );
  }
  const cycles = [...m.cycles].sort((a, b) => ORDER.indexOf(a.cycle) - ORDER.indexOf(b.cycle));
  const day = cycles.find((c) => c.cycle === "day");
  return (
    <section className="panel" style={{ padding: 14 }} data-testid="qt-market">
      <div className="row between wrap" style={{ gap: 8 }}>
        <div>
          <div style={{ fontSize: 18, fontWeight: 700 }}>{m.symbol} <span className="mono" style={{ fontSize: 15, fontWeight: 400 }}>{fmt(m.price)}</span>{m.is_demo ? <span className="tag demo" style={{ marginLeft: 6 }}>DEMO</span> : null}</div>
          <div className="muted small">Sada: <b style={{ color: "var(--text)" }}>{m.day_quarter_name}</b>{day?.quarter ? ` · dnevni Q${day.quarter} (${PHASE_HR[day.quarter - 1]})` : ""}</div>
        </div>
        <div style={{ display: "grid", gap: 4, justifyItems: "end" }}>
          <div className="eyebrow">DNEVNI SMJER</div>
          <Dir bias={day?.bias} big />
        </div>
      </div>
      {m.signal ? (
        <div className={`summary ${m.signal.dir > 0 ? "good" : "bad"}`} style={{ marginTop: 10, padding: "8px 12px" }}>
          Signal: <b>{m.signal.dir > 0 ? "LONG" : "SHORT"}</b> ulaz {fmt(m.signal.entry)} · SL {fmt(m.signal.stop)} · cilj {fmt(m.signal.target)} (RR {m.signal.rr})
        </div>
      ) : null}
      <div style={{ marginTop: 8 }}>{cycles.map((c) => <CycleRow key={c.cycle} c={c} />)}</div>
    </section>
  );
}

function SignalCard({ s }: { s: Sig }) {
  const long = s.dir > 0;
  return (
    <div style={{ border: `1px solid ${long ? UP : DOWN}`, borderRadius: 14, padding: 12, minWidth: 0 }}>
      <div className="row between wrap" style={{ gap: 6 }}>
        <b style={{ fontSize: 16 }}>{s.symbol}</b>
        <span className={`tag ${long ? "green" : "red"}`} style={{ fontWeight: 700 }}>{long ? "▲ LONG" : "▼ SHORT"}</span>
      </div>
      <div className="dim small">{when(s.at)}</div>
      <div style={{ display: "grid", gridTemplateColumns: "repeat(3, 1fr)", gap: 6, marginTop: 8 }}>
        {([["Ulaz", s.entry, "var(--text)"], ["Stop", s.stop, DOWN], ["Cilj", s.target, UP]] as const).map(([l, v, col]) => (
          <div key={l} style={{ background: "var(--panel-2)", borderRadius: 8, padding: "6px 8px" }}>
            <div className="eyebrow">{l}</div><div className="mono" style={{ color: col }}>{fmt(v)}</div>
          </div>
        ))}
      </div>
      <div className="small" style={{ marginTop: 8, lineHeight: 1.5 }}>{s.why}</div>
      <div className="small" style={{ marginTop: 6 }}>RR 1:{s.rr} · ishod: <b>{s.result_r == null ? "otvoreno" : `${s.result_r >= 0 ? "+" : ""}${s.result_r} R${s.exit ? ` (${s.exit})` : ""}`}</b></div>
    </div>
  );
}

/** Quarterly Theory bot: state per cycle, what happened, what QT expects, signals. Never orders. */
/** Any element the user searches for: same cycle reading, shown above the tracked markets. */
function SearchedMarket({ symbol }: { symbol: string }) {
  const { data: m, isLoading, error } = useQuery({ queryKey: ["qt", "market", symbol], queryFn: () => api<MarketState & { tracked: boolean }>(`/api/qt/market/${symbol}`), refetchInterval: 120_000 });
  if (isLoading) return <div className="nodata">Računam QT za {symbol}…</div>;
  if (error || !m) return <div className="nodata">nema podataka za {symbol}{error ? `: ${(error as Error).message}` : ""}</div>;
  return (
    <div data-testid="qt-searched">
      <MarketCard m={m} />
      {!m.tracked ? <div className="dim small" style={{ marginTop: 6 }}>{symbol} nije na stalnom popisu bota: stanje se računa kad ga otvoriš, signali za njega ne šalju push i ne ulaze u papirnato praćenje.</div> : null}
    </div>
  );
}

export function QuarterlyTheoryScreen() {
  const [sp, setSp] = useSearchParams();
  const picked = sp.get("s")?.toUpperCase() ?? null;
  const { data, isLoading, error } = useQuery({ queryKey: ["qt"], queryFn: () => api<QtRes>("/api/qt"), refetchInterval: 120_000 });
  return (
    <div className="qf-scroll">
      <PageHead eyebrow="ANALIZA · QUARTERLY THEORY · A M D X" title="Quarterly Theory bot"
        lead="Za svako tržište: u kojem je kvartalu svaki ciklus, što se dogodilo i što QT očekuje. Push na početku dnevnog kvartala i kad se pojavi signal." />
      <section className="panel" style={{ padding: 12, marginBottom: 12 }}>
        <SymbolSearch value={picked ?? ""} onPick={(x) => { const n = new URLSearchParams(sp); n.set("s", x); setSp(n); }} />
        {picked ? <div style={{ marginTop: 12 }}><SearchedMarket key={picked} symbol={picked} /></div> : <div className="dim small" style={{ marginTop: 8 }}>Upiši bilo koji element (npr. AUDUSD, srebro, ETH) i vidi u kojem je kvartalu svaki njegov ciklus.</div>}
      </section>
      {isLoading ? <div className="nodata">učitavam…</div> : error || !data ? <div className="nodata">nema podataka</div> : (
        <>
          <div className="small muted" style={{ marginBottom: 12, lineHeight: 1.6 }}>
            Svaki ciklus ima 4 kvartala: <b>Q1 A</b> akumulacija (raspon) → <b>Q2 M</b> manipulacija (lažni proboj) → <b>Q3 D</b> distribucija (pravi potez) → <b>Q4 X</b> preokret ili nastavak. Osvijetljen je trenutni kvartal; zelena = QT očekuje gore, crvena = dolje, narančasta = još bez smjera.
          </div>
          <Panel title="Signali" sub="London uzme stranu azijskog raspona, cijena se vrati preko true opena → ulaz prema drugoj strani raspona">
            <div className="row wrap" style={{ gap: 8, marginBottom: 10 }}>
              <StatusBadge status="NIJE PROŠLO TEST" />
              <span className="tag">papirnato: {data.paper.n} · {data.paper.mean_r == null ? "—" : `${data.paper.mean_r >= 0 ? "+" : ""}${data.paper.mean_r.toFixed(2)} R`}</span>
            </div>
            {data.signals.length === 0 ? <div className="nodata" data-testid="qt-nosig">Još nema signala.</div> : (
              <div data-testid="qt-signals" style={{ display: "grid", gridTemplateColumns: "repeat(auto-fill, minmax(260px, 1fr))", gap: 10 }}>
                {data.signals.map((s) => <SignalCard key={s.key} s={s} />)}
              </div>
            )}
            <div className="dim small" style={{ marginTop: 8 }}>{data.backtest_note} {data.disclaimer}</div>
          </Panel>
          <div data-testid="qt-markets" style={{ display: "grid", gridTemplateColumns: "repeat(auto-fill, minmax(min(100%, 460px), 1fr))", gap: 12, marginTop: 12 }}>
            {data.states.map((m) => <MarketCard key={m.symbol} m={m} />)}
          </div>
        </>
      )}
    </div>
  );
}
