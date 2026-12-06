import { useQuery } from "@tanstack/react-query";
import { PageHead, Panel } from "../components/Shell";
import { api } from "../lib/api";

interface Met {
  n: number; mean_r?: number; p?: number | null; pf?: number | null; win?: number; max_dd?: number; months_positive?: number;
  without_top5_mean_r?: number | null; mc_total_r_p05?: number; years?: Record<string, { n: number; r: number }>;
}
interface Bucket { n: number; mean_r: number }
interface Model {
  text: string; tp_r: number; in_sample: Met; validation: Met; oos: Met; oos_gross_mean_r: number | null; median_stop_pct: number | null;
  regimes_oos: Record<string, Record<string, Bucket>>; oos_by_quarter: Record<string, Bucket>; passes: boolean; suspicious: boolean;
}
interface PaperT { market: string; side: string; signal: string; entry: number; stop: number; tp: number; r?: number; why?: string; imbalance?: number }
export interface OrderFlowRes {
  report: null | {
    no_data: Record<string, string>; alpha: number; k_tests: number; news_events: number; sources: Record<string, string>;
    groups: Record<string, Record<string, Model>>; passed: string[];
  };
  live_e: null | {
    since: string; updated_at: string; open: PaperT[]; closed: PaperT[]; paper: { n: number; mean_r: number | null; win: number | null };
    markets: Record<string, { status: string; imbalance?: number | null; price?: number; last?: string }>;
  };
  rules_e: string; descr: Record<string, string>; disclaimer: string;
}

const r2 = (v?: number | null) => (v == null ? "—" : `${v >= 0 ? "+" : ""}${v.toFixed(3)} R`);
const pc = (v?: number | null, d = 0) => (v == null ? "—" : `${(v * 100).toFixed(d)} %`);
const cls = (v?: number | null) => (v == null ? "" : v > 0 ? "green" : "red");
const GROUP: Record<string, string> = { crypto: "BTC + ETH (pravi order flow)", price: "FX, zlato, indeksi (bez volumena, samo cijena)" };

function Row({ label, m }: { label: string; m?: Met | null }) {
  if (!m || !m.n) return <tr><td>{label}</td><td colSpan={7} className="dim">nema tradeova</td></tr>;
  return (
    <tr><td>{label}</td><td>{m.n}</td><td className={cls(m.mean_r)}>{r2(m.mean_r)}</td><td>{m.p == null ? "—" : m.p.toPrecision(2)}</td>
      <td>{m.pf == null ? "—" : m.pf.toFixed(2)}</td><td>{pc(m.win)}</td><td>{pc(m.max_dd)}</td><td>{pc(m.months_positive)}</td></tr>
  );
}

/** Round 44: order flow models tested where real order flow exists (BTC/ETH), price-only versions elsewhere. Never orders. */
export function OrderFlowScreen() {
  const { data, isLoading, error } = useQuery({ queryKey: ["orderflow"], queryFn: () => api<OrderFlowRes>("/api/orderflow"), refetchInterval: 120_000 });
  const rep = data?.report;
  return (
    <div className="qf-scroll">
      <PageHead eyebrow="STRATEGIJE · KRUG 44 · ISTRAŽIVANJE" title="Order flow istraživanje"
        lead="Delta, CVD, apsorpcija, footprint, VWAP i volume profile iz stvarnog Binance volumena kupaca i prodavača. FX, zlato i indeksi nemaju besplatan volumen, pa se tamo testiraju samo cjenovni modeli. Ništa nije izmišljeno." />
      {isLoading ? <div className="nodata">učitavam…</div> : error || !data ? <div className="nodata">nema podataka</div> : (
        <>
          <Panel title="Ishod" sub={rep ? `Bonferroni: ${rep.k_tests} testova, α = ${rep.alpha.toFixed(4)}` : "test još nije pokrenut"}>
            {!rep ? <div className="nodata">nema podataka</div> : (
              <div className="row" style={{ gap: 8, flexWrap: "wrap" }} data-testid="of-verdict">
                {rep.passed.length ? rep.passed.map((p) => <span key={p} className="tag green">PROŠLO: {p}</span>)
                  : <span className="tag red">Nijedan model nije prošao unaprijed zadane kriterije</span>}
                <span className="tag amber">NEPOTVRĐENO · bez signala i bez pusha</span>
              </div>
            )}
            <div className="small dim" style={{ marginTop: 6 }}>{data.disclaimer}</div>
          </Panel>

          {rep ? Object.entries(rep.groups).map(([g, models]) => (
            <Panel key={g} title={GROUP[g] ?? g} sub="OOS = podaci koji nisu korišteni za izbor (kripto 2025-01 → 2026-11, ostalo 2025)">
              <div style={{ overflowX: "auto" }}>
                <table className="table small" data-testid={`of-${g}`}>
                  <thead><tr><th>Model</th><th>Dio</th><th>n</th><th>Ø neto R</th><th>p</th><th>PF</th><th>Win</th><th>Max DD (0,5 %)</th><th>Mjeseci +</th></tr></thead>
                  <tbody>{Object.entries(models).map(([k, m]) => (
                    [["IS", m.in_sample], ["Validacija", m.validation], ["OOS", m.oos]].map(([lab, mm], i) => (
                      <tr key={`${k}-${i}`}>
                        {i === 0 ? <td rowSpan={3}><b>{k}</b> <span className={`tag ${m.passes ? "green" : m.suspicious ? "amber" : "red"}`}>{m.passes ? "prošao" : m.suspicious ? "sumnjivo" : "pao"}</span>
                          <div className="dim">{m.text} · TP {m.tp_r} R</div>
                          <div className="dim">bez troškova OOS {r2(m.oos_gross_mean_r)} · Ø stop {m.median_stop_pct == null ? "—" : `${m.median_stop_pct.toFixed(2)} %`}</div></td> : null}
                        <Row label={lab as string} m={mm as Met} />
                      </tr>
                    ))
                  ))}</tbody>
                </table>
              </div>
              <details style={{ marginTop: 8 }}>
                <summary className="small">Režimi, sesije i kvartali (OOS)</summary>
                {Object.entries(models).map(([k, m]) => (
                  <div key={k} className="small" style={{ marginTop: 6 }}><b>{k}</b>{" "}
                    {Object.entries(m.regimes_oos).map(([rk, b]) => (
                      <span key={rk}>{rk}: {Object.entries(b).map(([bk, v]) => <span key={bk} className={`tag ${cls(v.mean_r)}`}>{bk} {v.n} · {r2(v.mean_r)}</span>)} </span>
                    ))}
                    <div>kvartali: {Object.entries(m.oos_by_quarter).map(([q, v]) => <span key={q} className={`tag ${cls(v.mean_r)}`}>{q} {v.n} · {r2(v.mean_r)}</span>)}</div>
                  </div>
                ))}
              </details>
            </Panel>
          )) : null}

          <Panel title="Model E: order book + sweep (samo uživo, papirnato)" sub={data.live_e ? `od ${new Date(data.live_e.since).toLocaleString("hr-HR")}` : "još nije pokrenut"}>
            <div className="small">{data.rules_e}</div>
            {!data.live_e ? <div className="nodata">nema podataka</div> : (
              <div data-testid="of-live">
                <div className="row" style={{ gap: 8, flexWrap: "wrap", margin: "6px 0" }}>
                  <span className="tag amber">NEPOTVRĐENO</span>
                  <span className="tag">zatvoreno: {data.live_e.paper.n} · {r2(data.live_e.paper.mean_r)} · win {pc(data.live_e.paper.win)}</span>
                  {Object.entries(data.live_e.markets).map(([m, v]) => (
                    <span key={m} className="tag">{m}: {v.status !== "ok" ? "nema podataka" : `neravnoteža knjige ${v.imbalance == null ? "—" : v.imbalance.toFixed(2)}`}</span>
                  ))}
                </div>
                {[...data.live_e.open, ...data.live_e.closed.slice().reverse()].length === 0 ? <div className="dim small">Još nema papirnatih tradeova.</div> : (
                  <table className="table small"><thead><tr><th>Tržište</th><th>Vrijeme</th><th>Smjer</th><th>Ulaz · SL · TP</th><th>Ishod</th></tr></thead>
                    <tbody>{[...data.live_e.open, ...data.live_e.closed.slice().reverse()].map((t) => (
                      <tr key={`${t.market}-${t.signal}`}><td>{t.market}</td><td>{new Date(t.signal).toLocaleString("hr-HR")}</td><td>{t.side.toUpperCase()}</td>
                        <td>{t.entry.toFixed(2)} · {t.stop.toFixed(2)} · {t.tp.toFixed(2)}</td>
                        <td className={cls(t.r)}>{t.r == null ? "otvoreno" : `${r2(t.r)} (${t.why})`}</td></tr>
                    ))}</tbody></table>
                )}
              </div>
            )}
          </Panel>

          {rep ? (
            <Panel title="Izvori i što nedostaje">
              <ul className="small">{Object.entries(rep.sources).map(([k, v]) => <li key={k}><b>{k}</b>: {v}</li>)}</ul>
              <ul className="small">{Object.entries(rep.no_data).map(([k, v]) => <li key={k}><b>{k}</b>: nema podataka ({v})</li>)}</ul>
              <div className="small dim">Filtar vijesti koristi {rep.news_events} jakih US objava (2025–2026).</div>
            </Panel>
          ) : null}
        </>
      )}
    </div>
  );
}
