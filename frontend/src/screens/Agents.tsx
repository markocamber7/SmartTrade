import { useQuery } from "@tanstack/react-query";
import { Link, useSearchParams } from "react-router-dom";
import { PageHead, Panel, StatusBadge } from "../components/Shell";
import { SymbolSearch } from "../components/SymbolSearch";
import { StrategyHunt } from "../components/StrategyHunt";
import { NewsBot } from "../components/NewsBot";
import { api } from "../lib/api";

interface Arg { name: string; w: number; text: string; horizon: string }
interface Plan { target: number; invalidation: number; p_target_first: number | null; days: number }
export interface Debate {
  symbol: string; name: string; asset_class: string; price: number | null; is_demo: boolean; note: string; round: number;
  bull: { score: number; args: Arg[] }; bear: { score: number; args: Arg[] };
  risk: { veto: string[]; notes: string[] };
  judge: { direction: number; verdict: string; net: number; threshold: number; why: string; plan: Plan | null; rr: number | null };
  agreement: { text: string };
}
interface Summ { n: number; mean_r?: number; win_rate?: number; pf?: number | null; p?: number | null; control_mean_r?: number | null; p_vs_control?: number | null; suspicious?: boolean }
interface Row { id: number; time: string; symbol: string; verdict: string; direction: number; vetoed: boolean; bull: number; bear: number; price: number; target: number | null; invalidation: number | null; status: string; outcome: string | null; r: number | null; is_demo: boolean }
export interface AgentReport {
  round: number; state: string; text: string; primary: Summ; vetoed: Summ; counts: { total: number; open: number; directional: number };
  criteria: string; recent: Row[]; mine: Row[]; desk: string[]; validated: boolean;
}

const VERDICT: Record<string, { label: string; cls: string }> = {
  KUPI: { label: "KUPI", cls: "green" }, PRODAJ: { label: "PRODAJ", cls: "red" }, BEZ: { label: "BEZ POZICIJE", cls: "blue" },
};
const STATE: Record<string, string> = { premalo: "blue", prolaz: "green", pad: "red", greska: "amber" };
const fp = (v: number | null | undefined) => {
  if (v == null) return "—";
  const a = Math.abs(v);
  return v.toLocaleString("hr-HR", { maximumFractionDigits: a >= 1000 ? 0 : a >= 10 ? 2 : a >= 1 ? 4 : 5 });
};
const r2 = (v: number | null | undefined) => (v == null ? "—" : `${v > 0 ? "+" : ""}${v.toFixed(2)} R`);

function Agent({ role, title, score, children, testid, tone }: { role: string; title: string; score?: string; children: React.ReactNode; testid: string; tone?: string }) {
  return (
    <div data-testid={testid} style={{ border: "1px solid var(--border)", borderTop: `2px solid var(--${tone ?? "border"})`, borderRadius: 4, padding: 12, background: "var(--panel-2)", minWidth: 0 }}>
      <div className="row between" style={{ gap: 8 }}>
        <div><div className="eyebrow">{role}</div><div style={{ fontWeight: 600 }}>{title}</div></div>
        {score ? <span className="mono" style={{ fontSize: 18 }}>{score}</span> : null}
      </div>
      <div className="small" style={{ marginTop: 8, color: "var(--text-2)", lineHeight: 1.5 }}>{children}</div>
    </div>
  );
}

function Args({ args }: { args: Arg[] }) {
  if (!args.length) return <div className="dim">Bez argumenata.</div>;
  return (
    <table className="t"><tbody>
      {args.map((a) => <tr key={a.name}><td className="small" style={{ whiteSpace: "normal", overflowWrap: "anywhere" }}>{a.name}<div className="dim small">{a.horizon === "short" ? "kratkoročno" : "dugoročno"}{a.text ? ` · ${a.text}` : ""}</div></td><td className="n mono">+{a.w}</td></tr>)}
    </tbody></table>
  );
}

function DebateView({ symbol }: { symbol: string }) {
  const { data: d, isLoading, error } = useQuery({ queryKey: ["agents", symbol], queryFn: () => api<Debate>(`/api/agents/${symbol}`), refetchInterval: 600_000 });
  if (isLoading) return <div className="nodata">Agenti raspravljaju o {symbol}…</div>;
  if (error || !d) return <div className="nodata">nema podataka za {symbol}{error ? `: ${(error as Error).message}` : ""}</div>;
  const v = VERDICT[d.judge.verdict] ?? VERDICT.BEZ;
  const p = d.judge.plan;
  return (
    <>
      <section className="panel" style={{ padding: 12 }} data-testid="agents-verdict">
        <div className="row between wrap" style={{ gap: 8 }}>
          <div><div className="eyebrow">Presuda suca · {d.asset_class}</div><div style={{ fontSize: 20, fontWeight: 600 }}>{d.name} <span className="dim mono small">{d.symbol}</span> <span className="mono">{fp(d.price)}</span></div></div>
          <div className="row wrap" style={{ gap: 8 }}>
            {d.is_demo ? <span className="tag demo">DEMO</span> : null}
            <StatusBadge status="live test" />
            <span className={`tag ${v.cls}`} style={{ fontSize: 14 }}>{v.label}</span>
          </div>
        </div>
        <div className="small" style={{ marginTop: 8 }}>{d.judge.why}</div>
        {p && d.judge.verdict !== "BEZ" ? (
          <div className="row wrap mono small" style={{ gap: 16, marginTop: 8 }}>
            <span>ulaz ~{fp(d.price)}</span><span className="up">cilj {fp(p.target)}</span><span className="down">poništenje {fp(p.invalidation)}</span>
            <span>R:R {d.judge.rr?.toFixed(2) ?? "—"}</span>{p.p_target_first != null ? <span>P(cilj prvi) {(p.p_target_first * 100).toFixed(0)} %</span> : null}<span>horizont 5 dana</span>
          </div>
        ) : null}
      </section>
      <div className="grid" style={{ gridTemplateColumns: "repeat(auto-fit, minmax(240px, 1fr))", gap: 12, marginTop: 12 }}>
        <Agent role="Agent 1" title="Bik — argumenti za rast" score={String(d.bull.score)} testid="agent-bull" tone="green"><Args args={d.bull.args} /></Agent>
        <Agent role="Agent 2" title="Medvjed — argumenti za pad" score={String(d.bear.score)} testid="agent-bear" tone="red"><Args args={d.bear.args} /></Agent>
        <Agent role="Agent 3" title="Risk manager" score={d.risk.veto.length ? "VETO" : "OK"} testid="agent-risk" tone={d.risk.veto.length ? "amber" : "border"}>
          {d.risk.veto.length ? <ul style={{ margin: "0 0 6px 16px", padding: 0 }}>{d.risk.veto.map((t) => <li key={t} style={{ color: "var(--text)" }}>{t}</li>)}</ul> : <div>Bez prigovora.</div>}
          {d.risk.notes.length ? <ul style={{ margin: "0 0 0 16px", padding: 0 }}>{d.risk.notes.map((t) => <li key={t}>{t}</li>)}</ul> : null}
        </Agent>
        <Agent role="Agent 4" title="Sudac" score={`${d.judge.net > 0 ? "+" : ""}${d.judge.net}`} testid="agent-judge" tone="blue">
          <div>Neto = Bik − Medvjed. Smjer tek kad je |neto| ≥ {d.judge.threshold}, a Risk manager nema veto.</div>
          <div style={{ marginTop: 6 }}>Stupovi dubinske analize: {d.agreement.text}. <Link to={`/fundamentalna?s=${d.symbol}`}>Dubinska analiza →</Link></div>
        </Agent>
      </div>
      <div className="footnote">{d.note}</div>
    </>
  );
}

function Tracking() {
  const { data: r } = useQuery({ queryKey: ["agents-report"], queryFn: () => api<AgentReport>("/api/agents"), refetchInterval: 300_000 });
  if (!r) return null;
  const s = r.primary;
  const rows = r.mine.length ? r.mine : r.recent;
  return (
    <Panel title={`Papirnato mjerenje · krug ${r.round}`} sub={r.criteria} style={{ marginTop: 12 }}
      right={<span className={`tag ${STATE[r.state] ?? ""}`} data-testid="agents-state">{r.state === "premalo" ? `${s.n}/100` : r.state.toUpperCase()}</span>}>
      <div className="small" style={{ marginBottom: 10 }}>{r.text} Svaki dan u 21:43 UTC stol donosi presudu za {r.desk.join(", ")}; ishod se mjeri na satnim svijećama (najviše 7 dana).</div>
      <div className="row wrap" style={{ gap: 16 }}>
        <div className="kpi"><div className="l">Zatvoreno (primarno)</div><div className="v">{s.n}</div></div>
        <div className="kpi"><div className="l">Ø R</div><div className="v">{r2(s.mean_r)}</div></div>
        <div className="kpi"><div className="l">Pogodak</div><div className="v">{s.win_rate == null ? "—" : `${(s.win_rate * 100).toFixed(0)} %`}</div></div>
        <div className="kpi"><div className="l">Kontrola (novčić) Ø R</div><div className="v">{r2(s.control_mean_r)}</div></div>
        <div className="kpi"><div className="l">Vetirane (da su uzete) Ø R</div><div className="v">{r2(r.vetoed.mean_r)}</div></div>
      </div>
      {rows.length ? (
        <div style={{ overflowX: "auto", marginTop: 10 }}>
          <table className="t" data-testid="agents-rows">
            <thead><tr><th>Vrijeme</th><th>Element</th><th>Presuda</th><th className="n">Bik:Medvjed</th><th className="n">Cijena</th><th className="n">Cilj</th><th className="n">Poništenje</th><th>Ishod</th><th className="n">R</th></tr></thead>
            <tbody>{rows.map((x) => (
              <tr key={x.id}>
                <td className="small mono">{new Date(x.time).toLocaleString("hr-HR", { day: "2-digit", month: "2-digit", hour: "2-digit", minute: "2-digit" })}</td>
                <td>{x.symbol}{x.is_demo ? <span className="dim small"> · DEMO</span> : null}</td>
                <td><span className={`tag ${(VERDICT[x.verdict] ?? VERDICT.BEZ).cls}`}>{(VERDICT[x.verdict] ?? VERDICT.BEZ).label}</span>{x.vetoed ? <span className="dim small"> veto</span> : null}</td>
                <td className="n mono">{x.bull}:{x.bear}</td><td className="n mono">{fp(x.price)}</td><td className="n mono">{fp(x.target)}</td><td className="n mono">{fp(x.invalidation)}</td>
                <td className="small">{x.status === "open" ? "u tijeku" : x.outcome ?? "—"}</td><td className="n mono">{r2(x.r)}</td>
              </tr>
            ))}</tbody>
          </table>
        </div>
      ) : <div className="nodata" style={{ marginTop: 10 }}>Još nema presuda.</div>}
    </Panel>
  );
}

export function AgentsScreen() {
  const [sp, setSp] = useSearchParams();
  const symbol = (sp.get("s") ?? "EURUSD").toUpperCase();
  return (
    <div className="qf-scroll">
      <PageHead eyebrow="ANALIZA · BIK · MEDVJED · RISK · SUDAC" title="Agentski stol"
        lead="Četiri agenta raspravljaju o elementu: Bik skuplja argumente za rast, Medvjed za pad, Risk manager može staviti veto, Sudac donosi presudu. Sve po fiksnim pravilima, svaka presuda se papirnato mjeri." />
      <section className="panel" style={{ padding: 12, marginBottom: 12 }}>
        <SymbolSearch value={symbol} onPick={(s) => { const n = new URLSearchParams(sp); n.set("s", s); setSp(n); }} />
      </section>
      <DebateView key={symbol} symbol={symbol} />
      <Tracking />
      <StrategyHunt />
      <StrategyHunt family="ict" />
      <NewsBot />
      <ToolsFromImages />
    </div>
  );
}

interface ToolRow { name: string; claim: string; status: string; why?: string }
interface ToolsRes { round: number; projects: ToolRow[]; note: string; disclaimer: string; n_origins: number | null }
const TOOL_CLS: Record<string, string> = { prolazi: "green", "ne prolazi": "red", "ne prolazi analitički": "red", "u aplikaciji": "blue", "ne testira se": "amber", "čeka": "blue" };

/** Round 37: the GitHub projects from the user's screenshots and what the lab found. */
function ToolsFromImages() {
  const { data } = useQuery({ queryKey: ["agents-tools"], queryFn: () => api<ToolsRes>("/api/agents/tools"), refetchInterval: 600_000 });
  return (
    <Panel title="AI alati sa slika (krug 37)" sub="Kronos, TimesFM, SMC, market making, AI agenti — što je testirano i što je pokazalo">
      {!data ? <div className="nodata">učitavam…</div> : (
        <div data-testid="ai-tools">
          <table className="table small"><thead><tr><th>Projekt</th><th>Tvrdnja</th><th>Ishod</th><th>Zašto</th></tr></thead>
            <tbody>{data.projects.map((p) => (
              <tr key={p.name}><td><b>{p.name}</b></td><td>{p.claim}</td><td><span className={`tag ${TOOL_CLS[p.status] ?? ""}`}>{p.status}</span></td><td>{p.why}</td></tr>
            ))}</tbody></table>
          <div className="dim small" style={{ marginTop: 6 }}>{data.note} {data.disclaimer}</div>
        </div>
      )}
    </Panel>
  );
}
