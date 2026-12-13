import { useQuery } from "@tanstack/react-query";
import { PageHead, Panel, StatusBadge } from "../components/Shell";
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
const fmt = (v: number | null | undefined) => (v == null ? "—" : Math.abs(v) >= 100 ? v.toLocaleString("hr-HR", { maximumFractionDigits: 2 }) : v.toFixed(5));
const when = (s: string) => new Date(s).toLocaleString("hr-HR", { day: "2-digit", month: "2-digit", hour: "2-digit", minute: "2-digit" });

/** Quarterly Theory bot: state per cycle, what happened, what QT expects, signals (NEPOTVRĐENO). Never orders. */
export function QuarterlyTheoryScreen() {
  const { data, isLoading, error } = useQuery({ queryKey: ["qt"], queryFn: () => api<QtRes>("/api/qt"), refetchInterval: 120_000 });
  return (
    <div className="qf-scroll">
      <PageHead eyebrow="ANALIZA · QUARTERLY THEORY · A M D X" title="Quarterly Theory bot"
        lead="Za svako tržište: u kojem je kvartalu svaki ciklus (godina, mjesec, tjedan, dan, sesija), gdje je cijena prema true openu, što se dogodilo i što QT očekuje. Push na početku svakog dnevnog kvartala i kad se pojavi signal." />
      {isLoading ? <div className="nodata">učitavam…</div> : error || !data ? <div className="nodata">nema podataka</div> : (
        <>
          <Panel title="Signali" sub="London uzme stranu azijskog raspona, cijena se vrati preko true opena → ulaz prema drugoj strani raspona">
            <div className="row" style={{ gap: 12, flexWrap: "wrap", marginBottom: 6 }}>
              <StatusBadge status="NIJE PROŠLO TEST" />
              <span className="tag">papirnato: {data.paper.n} · {data.paper.mean_r == null ? "—" : `${data.paper.mean_r >= 0 ? "+" : ""}${data.paper.mean_r.toFixed(2)} R`}</span>
            </div>
            {data.signals.length === 0 ? <div className="nodata" data-testid="qt-nosig">Još nema signala.</div> : (
              <table className="table small" data-testid="qt-signals"><thead><tr><th>Vrijeme</th><th>Element</th><th>Smjer</th><th>Ulaz / SL / cilj</th><th>Ishod</th></tr></thead>
                <tbody>{data.signals.map((s) => (
                  <tr key={s.key}><td>{when(s.at)}</td><td>{s.symbol}</td><td>{s.dir > 0 ? "LONG" : "SHORT"}</td>
                    <td>{fmt(s.entry)} / {fmt(s.stop)} / {fmt(s.target)} (RR {s.rr})</td>
                    <td>{s.result_r == null ? "otvoreno" : `${s.result_r >= 0 ? "+" : ""}${s.result_r} R (${s.exit})`}</td></tr>
                ))}</tbody></table>
            )}
            <div className="dim small" style={{ marginTop: 6 }}>{data.backtest_note} {data.disclaimer}</div>
          </Panel>
          <div data-testid="qt-markets" style={{ display: "grid", gap: 10 }}>
            {data.states.map((m) => (
              <Panel key={m.symbol} title={`${m.symbol}${m.price != null ? ` · ${fmt(m.price)}` : ""}`} sub={m.status === "ok" ? `Sada: ${m.day_quarter_name}${m.is_demo ? " · DEMO" : ""}` : "nema podataka"}>
                {m.status !== "ok" ? <div className="nodata">nema podataka</div> : (
                  <div style={{ overflowX: "auto" }}>
                    <table className="table small"><thead><tr><th>Ciklus</th><th>Kvartal</th><th>True open</th><th>Što se dogodilo</th><th>Što QT očekuje</th></tr></thead>
                      <tbody>{m.cycles.map((c) => (
                        <tr key={c.cycle}><td><b>{CYCLE[c.cycle] ?? c.cycle}</b></td>
                          <td>{c.quarter ? `Q${c.quarter}` : "—"}{c.phase ? <div className="dim">{c.phase}</div> : null}</td>
                          <td>{fmt(c.true_open)}{c.vs_true_open ? <div className="dim">cijena {c.vs_true_open}</div> : null}</td>
                          <td>{c.happened}</td>
                          <td>{c.bias ? <span className={`tag ${c.bias > 0 ? "green" : "red"}`}>{c.bias > 0 ? "gore" : "dolje"}</span> : null} {c.expect}</td></tr>
                      ))}</tbody></table>
                  </div>
                )}
              </Panel>
            ))}
          </div>
        </>
      )}
    </div>
  );
}
