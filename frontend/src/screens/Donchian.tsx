import { useQuery } from "@tanstack/react-query";
import { PageHead, Panel } from "../components/Shell";
import { api } from "../lib/api";

interface Size { risk_pct: number; risk_usd: number; units: number; notional: number; account: number }
interface Pos { side: string; entry: number; stop: number; trail: number; atr: number; signal: string; open?: string; initial_stop?: number; expires_after_bars?: number; size?: Size }
interface Bt { n: number; mean_r: number; win: number; pf: number | null; since: string }
interface Mkt {
  market: string; status: string; position?: Pos | null; pending?: Pos | null; backtest?: Bt | null;
  last?: { time: string; close: number; atr: number; upper: number; lower: number; regime: number | null };
  forward?: { r: number }[];
}
interface Met {
  n: number; mean_r?: number; p?: number | null; t?: number | null; pf?: number | null; win?: number; avg_rr?: number | null; max_dd?: number; cagr?: number;
  sharpe?: number | null; sortino?: number | null; recovery?: number | null; months_positive?: number; without_top5_mean_r?: number | null;
  mc_total_r_p05?: number; mc_dd_p05?: number; years?: Record<string, { n: number; r: number }>; months?: Record<string, number>;
  long?: { n: number; mean_r: number | null }; short?: { n: number; mean_r: number | null };
}
interface Inst { as_is_h4: Met; walk_forward: { picks: { train_end: string; tf?: string; cfg?: Record<string, number | boolean>; test_n?: number }[]; oos: Met }; passes: boolean; suspicious: boolean }
interface VwapVar { train: Met & { gross_mean_r?: number; median_stop_pct?: number; cost_in_r_median?: number }; test: Met & { gross_mean_r?: number; cost_in_r_median?: number }; passes: boolean }
export interface DonchianRes {
  live: { since: string | null; updated_at?: string; markets: Mkt[]; paper: { n: number; mean_r?: number | null; win?: number | null } };
  reproduction: null | {
    published: { n: number; mean_r: number; t: number; cagr: number; max_dd: number; sharpe: number };
    reference_r: { n: number; mean_r: number; t: number }; metrics_1pct: Met;
    portfolio_05pct_max5: { cagr: number; max_dd: number; sharpe: number | null; years: Record<string, number>; trades_taken: number; note: string };
    after_publication: { n: number; mean_r: number | null };
  };
  verify: { reference: number; mine: number; same: number; share: number } | null;
  mine: { no_data: Record<string, string>; instruments: Record<string, Inst> } | null;
  vwap_video: { variants: Record<string, VwapVar>; video_claim: { n: number; win: number; pf: number }; no_volume: string } | null;
  rules: string; source: string; disclaimer: string;
}

const r2 = (v?: number | null) => (v == null ? "—" : `${v >= 0 ? "+" : ""}${v.toFixed(3)} R`);
const pc = (v?: number | null, d = 1) => (v == null ? "—" : `${(v * 100).toFixed(d)} %`);
const n2 = (v?: number | null) => (v == null ? "—" : v.toFixed(2));
const px = (v?: number | null) => (v == null ? "—" : Math.abs(v) >= 100 ? v.toLocaleString("hr-HR", { maximumFractionDigits: 2 }) : Math.abs(v) >= 1 ? v.toFixed(4) : v.toFixed(6));
const cls = (v?: number | null) => (v == null ? "" : v > 0 ? "green" : "red");

function MetRow({ label, m }: { label: string; m?: Met | null }) {
  if (!m || !m.n) return <tr><td>{label}</td><td colSpan={9} className="dim">nema tradeova</td></tr>;
  return (
    <tr><td>{label}</td><td>{m.n}</td><td className={cls(m.mean_r)}>{r2(m.mean_r)}</td><td>{m.p == null ? "—" : m.p.toPrecision(2)}</td>
      <td>{n2(m.pf)}</td><td>{pc(m.win, 0)}</td><td>{n2(m.avg_rr)}</td><td>{pc(m.max_dd, 0)}</td><td>{n2(m.sharpe)}</td><td>{pc(m.months_positive, 0)}</td></tr>
  );
}
const MetHead = () => <thead><tr><th /><th>n</th><th>Ø R</th><th>p</th><th>PF</th><th>Win</th><th>Ø RR</th><th>Max DD (1 %)</th><th>Sharpe</th><th>Mjeseci +</th></tr></thead>;

/** Round 45: reproduced Donchian trend rules (public repo) → my instruments → paper signals. Never orders. */
export function DonchianScreen() {
  const { data, isLoading, error } = useQuery({ queryKey: ["donchian"], queryFn: () => api<DonchianRes>("/api/donchian"), refetchInterval: 300_000 });
  return (
    <div className="qf-scroll">
      <PageHead eyebrow="STRATEGIJE · KRUG 45 · REPRODUKCIJA" title="Donchian trend (H4)"
        lead="Javni GitHub projekt: proboj Donchian kanala + ATR trailing stop. Najprije reproducirano na istim podacima, zatim testirano na tvojim instrumentima s walk-forwardom, a signali idu samo papirnato." />
      {isLoading ? <div className="nodata">učitavam…</div> : error || !data ? <div className="nodata">nema podataka</div> : (
        <>
          <Panel title="Pravila" sub={data.source}><div className="small">{data.rules}</div></Panel>

          <Panel title="Signali sada (papirnato)" sub={data.live.since ? `praćenje od ${new Date(data.live.since).toLocaleString("hr-HR")}` : "praćenje još nije pokrenuto"}>
            <div className="row" style={{ gap: 12, flexWrap: "wrap", marginBottom: 6 }}>
              <span className="tag amber">NEPOTVRĐENO</span>
              <span className="tag">papirnato: {data.live.paper.n} · {r2(data.live.paper.mean_r)}</span>
              <span className="tag">rizik 0,5 % po tradeu, veličina za račun 10 000 USD</span>
            </div>
            {data.live.markets.length === 0 ? <div className="nodata">Još nema podataka; radnik puni svaka 4 sata.</div> : (
              <div style={{ overflowX: "auto" }}>
                <table className="table small" data-testid="donchian-live"><thead><tr><th>Tržište</th><th>Zatvaranje · ATR</th><th>Kanal 20 · SMA 100</th><th>Stanje</th><th>Ulaz · SL / trailing</th><th>Veličina · rizik</th><th>Backtest (1 % R)</th></tr></thead>
                  <tbody>{data.live.markets.map((m) => {
                    const p = m.position ?? m.pending;
                    return (
                      <tr key={m.market}><td><b>{m.market}</b></td>
                        {m.status !== "ok" || !m.last ? <td colSpan={6} className="dim">nema podataka</td> : (<>
                          <td>{px(m.last.close)}<div className="dim">ATR {px(m.last.atr)}</div></td>
                          <td>{px(m.last.lower)} – {px(m.last.upper)}<div className="dim">SMA {px(m.last.regime)}</div></td>
                          <td>{m.position ? <span className={`tag ${m.position.side === "long" ? "green" : "red"}`}>{m.position.side.toUpperCase()} otvoreno</span>
                            : m.pending ? <span className="tag amber">{m.pending.side.toUpperCase()} čeka limit ({m.pending.expires_after_bars} sv.)</span> : <span className="dim">bez signala</span>}
                            {p?.side === "short" ? <div className="dim">short traži futures</div> : null}</td>
                          <td>{p ? <>{px(p.entry)} · {px(p.stop)}<div className="dim">{m.position ? `početni SL ${px(m.position.initial_stop)}, trail 3×ATR = ${px(p.trail)}` : `trail nakon ulaza ${px(p.trail)}`}</div></> : "—"}</td>
                          <td>{p?.size ? <>{p.size.units.toPrecision(4)} jed.<div className="dim">{p.size.risk_usd} USD ({p.size.risk_pct} %)</div></> : "—"}</td>
                        </>)}
                        <td>{m.backtest ? <>{m.backtest.n} · <span className={cls(m.backtest.mean_r)}>{r2(m.backtest.mean_r)}</span><div className="dim">win {pc(m.backtest.win, 0)} · PF {n2(m.backtest.pf)} · od {m.backtest.since}</div></> : "—"}</td></tr>
                    );
                  })}</tbody></table>
              </div>
            )}
          </Panel>

          {data.reproduction && (
            <Panel title="1. Reprodukcija (10 kripto tržišta, H4, 2017–2026, troškovi kao u repou)" sub={data.verify ? `drugi neovisni motor: ${data.verify.same}/${data.verify.reference} istih tradeova (${pc(data.verify.share, 1)})` : ""}>
              <table className="table small" data-testid="donchian-repro"><thead><tr><th /><th>Objavljeno</th><th>Moj izračun</th></tr></thead><tbody>
                <tr><td>Tradeova</td><td>{data.reproduction.published.n}</td><td>{data.reproduction.reference_r.n}</td></tr>
                <tr><td>Ø R po tradeu</td><td>{r2(data.reproduction.published.mean_r)}</td><td>{r2(data.reproduction.reference_r.mean_r)}</td></tr>
                <tr><td>t</td><td>{data.reproduction.published.t}</td><td>{n2(data.reproduction.reference_r.t)}</td></tr>
                <tr><td>Portfelj CAGR (0,5 %, max 5)</td><td>{pc(data.reproduction.published.cagr)}</td><td>{pc(data.reproduction.portfolio_05pct_max5.cagr)}</td></tr>
                <tr><td>Portfelj max DD</td><td>{pc(data.reproduction.published.max_dd)}</td><td>{pc(data.reproduction.portfolio_05pct_max5.max_dd)}</td></tr>
                <tr><td>Portfelj Sharpe</td><td>{data.reproduction.published.sharpe}</td><td>{n2(data.reproduction.portfolio_05pct_max5.sharpe)}</td></tr>
              </tbody></table>
              <div className="dim small" style={{ margin: "6px 0" }}>
                Po tradeu reproducirano. Portfelj nije (CAGR niži): njegova skripta za portfelj nije u repou, a moj je izračun na zatvorenim tradeovima. {data.reproduction.portfolio_05pct_max5.note}.
                Long {r2(data.reproduction.metrics_1pct.long?.mean_r)} ({data.reproduction.metrics_1pct.long?.n}) · short {r2(data.reproduction.metrics_1pct.short?.mean_r)} ({data.reproduction.metrics_1pct.short?.n}) ·
                bez 5 najboljih {r2(data.reproduction.metrics_1pct.without_top5_mean_r)} · Monte Carlo 5. percentil ukupno {n2(data.reproduction.metrics_1pct.mc_total_r_p05)} R ·
                nakon objave repoa (18. 9. 2026.): {data.reproduction.after_publication.n} tradeova, {r2(data.reproduction.after_publication.mean_r)}.
              </div>
              <table className="table small"><MetHead /><tbody><MetRow label="Svi tradeovi" m={data.reproduction.metrics_1pct} /></tbody></table>
              <h4 style={{ margin: "10px 0 4px" }}>Po godinama</h4>
              <table className="table small" data-testid="donchian-years"><thead><tr><th>Godina</th><th>Tradeova</th><th>Zbroj R</th><th>Portfelj</th></tr></thead><tbody>
                {Object.entries(data.reproduction.metrics_1pct.years ?? {}).map(([y, v]) => (
                  <tr key={y}><td>{y}</td><td>{v.n}</td><td className={cls(v.r)}>{v.r}</td><td className={cls(data.reproduction?.portfolio_05pct_max5.years[y])}>{pc(data.reproduction?.portfolio_05pct_max5.years[y])}</td></tr>
                ))}</tbody></table>
              <h4 style={{ margin: "10px 0 4px" }}>Po mjesecima (zbroj R × 1 %)</h4>
              <div className="row" style={{ flexWrap: "wrap", gap: 4 }} data-testid="donchian-months">
                {Object.entries(data.reproduction.metrics_1pct.months ?? {}).map(([m, v]) => (
                  <span key={m} className={`tag ${v > 0 ? "green" : "red"}`} title={m}>{m} {(v * 100).toFixed(1)}%</span>
                ))}
              </div>
            </Panel>
          )}

          {data.mine && (
            <Panel title="2. Tvoji instrumenti (HistData 2022–2025, spread, klizanje, swap)" sub="Walk-forward: izbor na 2022–23 → test 2024, izbor na 2022–24 → test 2025. Prolaz: p < 0,01, bez 5 najboljih > 0, Monte Carlo > 0.">
              <div style={{ overflowX: "auto" }}>
                <table className="table small" data-testid="donchian-mine"><thead><tr><th>Instrument</th><th>Bez promjene (H4 20/2/3)</th><th>Odabrano u walk-forwardu</th><th>Walk-forward izvan uzorka</th><th>Ishod</th></tr></thead>
                  <tbody>{Object.entries(data.mine.instruments).map(([k, v]) => (
                    <tr key={k}><td><b>{k}</b></td>
                      <td>{v.as_is_h4.n} · <span className={cls(v.as_is_h4.mean_r)}>{r2(v.as_is_h4.mean_r)}</span><div className="dim">PF {n2(v.as_is_h4.pf)} · DD {pc(v.as_is_h4.max_dd, 0)}</div>
                        <div className="dim">{Object.entries(v.as_is_h4.years ?? {}).map(([y, s]) => `${y}: ${s.r > 0 ? "+" : ""}${s.r}`).join(" · ")}</div></td>
                      <td>{v.walk_forward.picks.map((p) => <div key={p.train_end} className="dim">do {p.train_end.slice(0, 4)}: {p.tf ? `${p.tf} kanal ${p.cfg?.entry_period}, SL ${p.cfg?.stop_mult}, trail ${p.cfg?.trail_mult}, SMA ${p.cfg?.regime || "—"}, ${p.cfg?.allow_short ? "L+S" : "samo long"}` : "ništa stabilno"}</div>)}</td>
                      <td>{v.walk_forward.oos.n} · <span className={cls(v.walk_forward.oos.mean_r)}>{r2(v.walk_forward.oos.mean_r)}</span><div className="dim">p {v.walk_forward.oos.p?.toPrecision(2) ?? "—"} · PF {n2(v.walk_forward.oos.pf)} · DD {pc(v.walk_forward.oos.max_dd, 0)}</div></td>
                      <td>{v.passes ? <span className="tag green">prošao</span> : v.suspicious ? <span className="tag amber">PF &gt; 2: sumnja, ne prolazi</span> : <span className="tag red">ne prolazi</span>}</td></tr>
                  ))}
                  {Object.entries(data.mine.no_data).map(([k, why]) => <tr key={k}><td><b>{k}</b></td><td colSpan={4} className="dim">nema podataka: {why}</td></tr>)}
                  </tbody></table>
              </div>
            </Panel>
          )}

          {data.vwap_video && (
            <Panel title="Video „EMA + VWAP cross“ (krug 46, M3)" sub={`Video tvrdi: ${data.vwap_video.video_claim.n} tradeova, win ${pc(data.vwap_video.video_claim.win, 0)}, PF ${data.vwap_video.video_claim.pf}. ${data.vwap_video.no_volume}`}>
              <table className="table small" data-testid="donchian-vwap"><MetHead /><tbody>
                {Object.entries(data.vwap_video.variants).flatMap(([k, v]) => [
                  <MetRow key={`${k}t`} label={`${k} trening 2023–24`} m={v.train} />,
                  <MetRow key={`${k}s`} label={`${k} test 2025–26 ${v.passes ? "✓" : "✗"}`} m={v.test} />,
                ])}</tbody></table>
              <div className="dim small" style={{ marginTop: 6 }}>Bruto (bez troškova) Ø R na testu: {Object.entries(data.vwap_video.variants).map(([k, v]) => `${k} ${r2(v.test.gross_mean_r)}`).join(" · ")}. Trošak u R (medijan): {n2(Object.values(data.vwap_video.variants)[0]?.test.cost_in_r_median)}.</div>
            </Panel>
          )}
          <div className="dim small" style={{ margin: "8px 0 20px" }}>Pravo trgovanje je isključeno. {data.disclaimer}</div>
        </>
      )}
    </div>
  );
}
