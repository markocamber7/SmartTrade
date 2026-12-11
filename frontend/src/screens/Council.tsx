import { useQuery } from "@tanstack/react-query";
import { DecisionCell, type Decision } from "../components/Discipline";
import { PageHead, Panel } from "../components/Shell";
import { api } from "../lib/api";

interface AgentRep { agent: string; role: string; text: string; veto?: boolean; grade?: string; stance?: string; decision?: string; by?: string }
interface Item {
  id: number; symbol: string; direction: string; strategy: string; phase: string; created_at: string; result_r: number | null;
  validated: boolean; decision: string; shared_decision: string; agents: AgentRep[]; my_decision: Decision | null;
}
interface Side { n: number; mean_r: number | null }
export interface CouncilRes {
  round: number; items: Item[]; hermes: string; validated: boolean; note: string;
  measure: { take: Side; skip: Side; p: number | null; passed: boolean; state: string; criteria: string };
}

const ROLES: [string, string][] = [
  ["Atlas", "čita makro prije nego pogledaš chart"],
  ["Lumen", "zaključava stol 15 min oko svake važne vijesti"],
  ["Hydra", "ocjenjuje setup prema pravilima, veto na smeće"],
  ["Sentinel", "tvoja prop pravila (rizik, dnevni gubitak, gubici zaredom). Bez pregovora"],
  ["Hephaestus", "slaže plan: ulaz, stop, cilj, veličina"],
  ["Mnemosyne", "bilježi svaku odluku i svaki preskok"],
  ["Hermes", "pregleda sve i donosi jednu odluku (Claude kad je uključen)"],
];
const r2 = (v: number | null) => (v == null ? "—" : `${v >= 0 ? "+" : ""}${v.toFixed(2)} R`);
const t = (s: string) => new Date(s).toLocaleString("hr-HR", { day: "2-digit", month: "2-digit", hour: "2-digit", minute: "2-digit" });

/** Round 39: seven agents, one recommendation per signal; you approve in the journal. Never orders. */
export function CouncilScreen() {
  const { data, isLoading, error } = useQuery({ queryKey: ["council"], queryFn: () => api<CouncilRes>("/api/council"), refetchInterval: 120_000 });
  return (
    <div className="qf-scroll">
      <PageHead eyebrow="ANALIZA · 7 AGENATA · JEDNA ODLUKA" title="Vijeće"
        lead="Za svaki novi signal sedam agenata da svoje mišljenje, a Hermes donese jednu odluku: UZMI ili PRESKOČI. Stiže ti push; ti odobriš ili preskočiš u dnevniku. Nalog se nikad ne šalje." />
      <Panel title="Tko što radi" sub={`Hermes: ${data?.hermes ?? "…"}`}>
        <table className="table small"><tbody>{ROLES.map(([a, d]) => <tr key={a}><td><b>{a}</b></td><td>{d}</td></tr>)}</tbody></table>
      </Panel>
      <Panel title="Pomaže li vijeće? (krug 39)" sub="UZMI vs PRESKOČI na zatvorenim signalima, kriterij zapisan unaprijed">
        {!data ? <div className="nodata">učitavam…</div> : (
          <div data-testid="council-measure">
            <div className="row" style={{ gap: 12, flexWrap: "wrap" }}>
              <span className="tag green">UZMI n {data.measure.take.n} · {r2(data.measure.take.mean_r)}</span>
              <span className="tag red">PRESKOČI n {data.measure.skip.n} · {r2(data.measure.skip.mean_r)}</span>
              <span className={`tag ${data.measure.passed ? "green" : "amber"}`}>{data.measure.state}</span>
            </div>
            <div className="dim small" style={{ marginTop: 6 }}>Kriterij: {data.measure.criteria}. {data.note}</div>
          </div>
        )}
      </Panel>
      <Panel title="Odluke" sub="Zadnji signali s odlukom vijeća">
        {isLoading ? <div className="nodata">učitavam…</div> : error ? <div className="nodata">nema podataka</div> : !data?.items.length ? (
          <div className="nodata" data-testid="council-empty">Još nema signala s odlukom vijeća. Radnik provjerava nove signale svakih 5 minuta.</div>
        ) : (
          <div data-testid="council-items" style={{ display: "grid", gap: 10 }}>
            {data.items.map((it) => (
              <div key={it.id} className="panel" style={{ padding: 10 }}>
                <div className="row" style={{ gap: 8, alignItems: "center", flexWrap: "wrap" }}>
                  <span className={`tag ${it.decision === "UZMI" ? "green" : "red"}`} data-testid="council-decision">{it.decision}</span>
                  <b>{it.symbol} {it.direction === "long" ? "▲ KUPNJA" : "▼ PRODAJA"}</b>
                  <span className="dim small">{it.strategy} · {t(it.created_at)} · {it.phase}</span>
                  {!it.validated && <span className="tag amber">NEPOTVRĐENO</span>}
                  {it.result_r != null && <span className="tag">{r2(it.result_r)}</span>}
                  <span style={{ marginLeft: "auto" }}><DecisionCell id={it.id} d={it.my_decision} /></span>
                </div>
                <table className="table small" style={{ marginTop: 6 }}><tbody>
                  {it.agents.map((a) => (
                    <tr key={a.agent}><td style={{ width: 110 }}><b>{a.agent}</b></td>
                      <td>{a.veto ? <span className="tag red">veto</span> : null} {a.text}{a.by ? <span className="dim"> ({a.by})</span> : null}</td></tr>
                  ))}
                </tbody></table>
              </div>
            ))}
          </div>
        )}
      </Panel>
    </div>
  );
}
