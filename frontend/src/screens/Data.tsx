import { useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { Link } from "react-router-dom";
import { PageHead, Panel, Unverified } from "../components/Shell";
import { api } from "../lib/api";

interface MacroRow { id: string; label: string; unit: string; value: number | null; change: number | null; change_label: string; date: string | null; meaning: string; url: string }
interface Macro { at: string | null; via: string | null; error: string | null; series: MacroRow[]; note: string }

export function MacroScreen({ embedded = false }: { embedded?: boolean }) {
  const { data: m } = useQuery({ queryKey: ["desk", "macro"], queryFn: () => api<Macro>("/api/desk/macro"), refetchInterval: 300_000 });
  return (
    <>
      {embedded ? null : <PageHead eyebrow="MAKRO · FRED · KAMATE · INFLACIJA · DOLAR · STRAH" title="Makro"
        lead="Glavni makro pokazatelji koji pokreću valute, zlato, indekse i dionice. Svaki redak kaže što znači za tržište." />}
      <Panel title="Pokazatelji" sub={m?.via === "api" ? "FRED službeni API (ključ)" : "FRED javni CSV"} right={m?.at ? `osvježeno ${new Date(m.at).toLocaleString("hr-HR")}` : "još nije pročitano"}>
        {m?.error && !m.series.some((r) => r.value !== null) ? <div className="summary bad" style={{ marginBottom: 10 }}>FRED: {m.error}</div> : null}
        <table className="t">
          <thead><tr><th>Pokazatelj</th><th className="n">Vrijednost</th><th className="n">Promjena</th><th>Datum</th><th>Što znači</th></tr></thead>
          <tbody>
            {(m?.series ?? []).map((r) => (
              <tr key={r.id}>
                <td><a href={r.url} target="_blank" rel="noreferrer noopener" style={{ color: "var(--text)" }}>{r.label}</a> <span className="dim mono small">{r.id}</span></td>
                <td className="n">{r.value === null ? <span className="dim">nema podataka</span> : `${r.value.toLocaleString("hr-HR", { maximumFractionDigits: 2 })} ${r.unit}`}</td>
                <td className={`n ${(r.change ?? 0) > 0 ? "up" : (r.change ?? 0) < 0 ? "down" : ""}`} title={r.change_label}>{r.change === null ? "—" : `${r.change > 0 ? "+" : ""}${r.change.toLocaleString("hr-HR", { maximumFractionDigits: 2 })}`}</td>
                <td className="mono small dim">{r.date ?? "—"}</td>
                <td className="small muted" style={{ whiteSpace: "normal" }}>{r.meaning}</td>
              </tr>
            ))}
          </tbody>
        </table>
        <div className="dim small" style={{ marginTop: 8 }}>{m?.note} Promjena: 20 trgovačkih dana (dnevne serije) ili zadnji mjesec (CPI, nezaposlenost).</div>
      </Panel>
    </>
  );
}

interface DQ {
  at: string; counts: Record<string, number>;
  instruments: { symbol: string; name: string; asset_class: string; provider: string; demo: boolean; candles: number; age_h: number | null; gaps: number; jumps: number; news_7d: number; grade: string }[];
  news_sources: { name: string; status: string }[];
  sources: { key: string; label: string; status: string; detail: string }[];
  macro: Macro;
}
const GRADE: Record<string, string> = { pouzdano: "green", provjeri: "amber", DEMO: "demo", "nema podataka": "red" };

export function DataQualityScreen() {
  const { data: d, isLoading } = useQuery({ queryKey: ["desk", "dq"], queryFn: () => api<DQ>("/api/desk/data-quality") });
  const macroOk = d?.macro.series.filter((s) => s.value !== null).length ?? 0;
  return (
    <>
      <PageHead eyebrow="SUSTAV · POUZDANOST PODATAKA" title="Pouzdanost podataka"
        lead="Za svaki instrument: odakle dolazi cijena, koliko je svježa, ima li rupa ili sumnjivih skokova i koliko vijesti je povezano. Bez ovoga nijedna preporuka ne vrijedi." />
      {isLoading ? <div className="nodata">Provjeravam…</div> : null}
      {d ? (
        <>
          <section className="panel">
            <div className="kpis">
              <div className="kpi"><div className="l" style={{ color: "var(--green)" }}>Pouzdano</div><div className="v">{d.counts["pouzdano"] ?? 0}</div><div className="s">stvarne, svježe cijene</div></div>
              <div className="kpi"><div className="l" style={{ color: "var(--amber)" }}>Provjeri</div><div className="v">{d.counts["provjeri"] ?? 0}</div><div className="s">staro ili sumnjiv skok</div></div>
              <div className="kpi"><div className="l">DEMO</div><div className="v">{d.counts["DEMO"] ?? 0}</div><div className="s">nema ključa za izvor</div></div>
              <div className="kpi"><div className="l" style={{ color: "var(--red)" }}>Nema podataka</div><div className="v">{d.counts["nema podataka"] ?? 0}</div><div className="s">dohvaća se ili izvor ne radi</div></div>
              <div className="kpi"><div className="l">Makro (FRED)</div><div className="v">{macroOk}/{d.macro.series.length}</div><div className="s">serija pročitano</div></div>
            </div>
          </section>
          <div className="grid g2" style={{ marginTop: 16 }}>
            <Panel title="Izvori">
              <table className="t"><tbody>
                {d.sources.map((s) => <tr key={s.key}><td>{s.label}</td><td><span className={`tag ${s.status === "radi" ? "green" : s.status === "greška" ? "red" : "amber"}`}>{s.status}</span></td><td className="small muted" style={{ whiteSpace: "normal" }}>{s.detail}</td></tr>)}
              </tbody></table>
            </Panel>
            <Panel title="Izvori vijesti" sub="zadnje čitanje">
              {d.news_sources.length ? (
                <table className="t"><tbody>
                  {d.news_sources.map((s) => <tr key={s.name}><td>{s.name}</td><td className="small" style={{ whiteSpace: "normal" }}><span className={s.status.startsWith("ok") ? "up" : "down"}>{s.status}</span></td></tr>)}
                </tbody></table>
              ) : <div className="nodata">vijesti još nisu pročitane (radnik ih čita svakih 10 min)</div>}
            </Panel>
          </div>
          <Panel title="Instrumenti" style={{ marginTop: 16 }}>
            <table className="t">
              <thead><tr><th>Instrument</th><th>Izvor cijene</th><th className="n">Dnevnih svijeća</th><th className="n">Zadnja (sati)</th><th className="n">Rupe</th><th className="n">Skokovi</th><th className="n">Vijesti 7 d</th><th>Ocjena</th></tr></thead>
              <tbody>
                {d.instruments.map((r) => (
                  <tr key={r.symbol}>
                    <td><Link to={`/trzista/${r.symbol}`} style={{ color: "var(--text)" }}><b>{r.symbol}</b></Link> <span className="dim small">{r.name}</span></td>
                    <td className="small">{r.provider}</td><td className="n">{r.candles || "—"}</td><td className="n">{r.age_h ?? "—"}</td>
                    <td className={`n ${r.gaps ? "warn" : ""}`}>{r.gaps}</td><td className={`n ${r.jumps ? "down" : ""}`}>{r.jumps}</td>
                    <td className={`n ${r.news_7d ? "" : "dim"}`}>{r.news_7d}</td>
                    <td><span className={`tag ${GRADE[r.grade] ?? ""}`}>{r.grade}</span></td>
                  </tr>
                ))}
              </tbody>
            </table>
            <div className="dim small" style={{ marginTop: 8 }}>Rupe = dani bez svijeće (za kripto) ili praznine dulje od vikenda. Skokovi = dnevna promjena veća od 12 % (25 % za kripto), često znak loših podataka.</div>
          </Panel>
        </>
      ) : null}
    </>
  );
}

interface Ev {
  n_recs: number; n_demo?: number; days_tracked?: number; verdict: string; edge: boolean | null;
  horizons: Record<string, { n: number; hit_rate?: number; mean_excess?: number; n_direction?: number; hit_direction?: number; mean_direction?: number }>;
}
interface Mine { id: number; name: string; status: string; closed: number; mean_r: number | null; win: number | null; p: number; criteria_met: boolean; expected_mean_r: number | null }
interface Lean { n: number; horizons: Record<string, { n: number; hit?: number; mean?: number }> }
interface Col { total: number; real: number; demo: number; by_rec: Record<string, number>; symbols: string[]; first: string | null; first_1d: string | null; first_20d: string | null; measured_1d: number; pending: number }
interface Acc {
  lean?: Lean; collection?: Col;
  puls: Ev; prilike: Ev; signals: { n: number; win: number | null; avg_r: number | null }; mine: Mine[]; why_empty: string[]; bench_real: boolean;
  forward: { meta: { forward_start?: string; updated_at?: string }; summary: Record<string, { name?: string; status?: string; closed?: { n?: number; win?: number | null; mean_r?: number | null } }> }; note: string;
  trend_h4?: TrendH4;
  rsi2_index?: Rsi2;
  orb5?: Orb5;
  paper217?: P217;
  portfolio_bot?: PortfolioBot;
  dvol_stretch?: Dvol;
  supertrend_1h?: St1h;
  tsmom_weekly?: Tsm;
  index_vrp?: Ivrp;
  night_hunt?: Night;
}
interface DvolMarket {
  symbol: string; status: string; date?: string; price?: number; sma200?: number; trend_up?: boolean; rsi2?: number | null;
  dvol?: number | null; dvol_vs_sma10_pct?: number | null; stretch_days?: number; open?: { entry_date: string; entry: number } | null;
  closed?: { entry_date: string; exit_date: string; net_pct: number }[];
}
interface Dvol {
  status: string; message?: string; rule?: string; criteria?: string; forward_start?: string; updated_at?: string;
  backtest_mean_pct?: Record<string, number>; markets: DvolMarket[];
  summary?: { n?: number; mean_pct?: number; win?: number; sum_pct?: number; p?: number | null; state?: string; text?: string };
}
interface St1hMarket {
  symbol: string; status: string; time?: string; price?: number; ema200?: number; supertrend?: number; direction?: number;
  open?: { side: number; entry_time: string; entry: number } | null; closed?: { net_pct: number }[];
}
interface St1h {
  status: string; message?: string; rule?: string; criteria?: string; forward_start?: string; updated_at?: string;
  backtest_mean_pct?: Record<string, number>; markets: St1hMarket[];
  summary?: { n?: number; mean_pct?: number; win?: number; sum_pct?: number; p?: number | null; state?: string; text?: string };
}
interface TsmMarket {
  symbol: string; status: string; week_end?: string; close?: number; ret7_pct?: number | null; signal?: string; price?: number;
  weeks?: { week_end: string; held: number; net_pct: number }[];
}
interface Tsm {
  status: string; message?: string; rule?: string; criteria?: string; forward_start?: string; updated_at?: string;
  markets: TsmMarket[];
  summary?: { n?: number; mean_pct?: number; win?: number; sum_pct?: number; p?: number | null; state?: string; text?: string };
}
interface IvrpOpen { start: string; end_due: string; s0: number; iv: number; premium_pct: number; breakeven_low: number; breakeven_high: number; last: number; unrealised_pct: number; put_premium_pct?: number; put_breakeven?: number; put_unrealised_pct?: number }
interface IvrpMarket { symbol: string; name: string; status: string; date?: string; iv_now?: number; open?: IvrpOpen | null; closed?: { net_pct: number }[]; note?: string }
interface Ivrp {
  status: string; message?: string; rule?: string; criteria?: string; forward_start?: string; updated_at?: string;
  markets: IvrpMarket[];
  summary?: { n?: number; mean_pct?: number; win?: number; sum_pct?: number; worst_pct?: number; p?: number | null; state?: string; text?: string };
  put_summary?: { n?: number; mean_pct?: number; win?: number; worst_pct?: number; p?: number | null; state?: string };
  put_rule?: string;
}
interface NightPending { symbol: string; dir: number; bar: string; ref: number; stop: number; target: number | null }
interface NightRule {
  key: string; round: number; class: string; tf: string; text: string; symbols: string[];
  backtest: { n: number; mean_r: number; p: number; win: number; pf: number };
  control?: { mean: number; ctrl_mean: number; ctrl_p95: number; p: number } | null; manual_check?: boolean; note?: string | null;
  rank?: { max_dd_r: number | null; sum_r: number | null; per_month: number | null; last12_n: number | null; last12_mean_r: number | null; double_cost_mean_r: number | null; p_month_sum?: number | null; pos_months?: number | null; shift_ok?: boolean; shift_ratio?: number } | null;
  pending: NightPending[]; open: unknown[]; n: number; mean_r: number | null; p: number | null; state: string; error?: string;
}
interface Night { status: string; message?: string; criteria?: string; forward_start?: string; updated_at?: string; rounds?: string; rules: NightRule[]; winners?: number }
const NIGHT_SORT: Record<string, { label: string; key: (r: NightRule) => number }> = {
  mean: { label: "Ø R u testu", key: (r) => -r.backtest.mean_r },
  p: { label: "p (najjači dokaz)", key: (r) => r.backtest.p },
  dd: { label: "najmanji pad", key: (r) => r.rank?.max_dd_r ?? 1e9 },
  last12: { label: "zadnjih 12 mj.", key: (r) => -(r.rank?.last12_mean_r ?? -1e9) },
  cost: { label: "2× trošak", key: (r) => -(r.rank?.double_cost_mean_r ?? -1e9) },
  month: { label: "p mjesečno (portfelj)", key: (r) => r.rank?.p_month_sum ?? 9 },
};
const nr = (v: number | null | undefined, d = 2) => (v == null ? "—" : `${v >= 0 ? "+" : "−"}${Math.abs(v).toFixed(d)}`);
interface PbRow { key: string; name: string; annual_pct: number | null; sharpe: number | null; max_dd_pct: number | null; worst_month_pct: number | null; years_pct: Record<string, number> }
interface PbSleeve { key: string; name: string; n: number; since: string | null; sum_pct: number | null }
interface PortfolioBot {
  allocation: string; disclaimer: string;
  backtest: { period: string[]; rows: PbRow[]; corr: Record<string, Record<string, number>> } | null;
  forward: { sleeves: PbSleeve[]; n: number; portfolio_sum_pct: number | null; text: string };
  today?: { strategy: string; market: string; action: string; tone: string }[];
  plan?: {
    sleeves: { key: string; name: string; backtest_pct: number; realistic_pct: number }[];
    scales: { k: number; backtest_pct: number; realistic_pct: number; max_dd_pct: number | null }[];
    note: string;
  } | null;
}
interface Orb5Day {
  date: string; state: string; side?: number; range_high?: number; range_low?: number; entry?: number; stop?: number; entry_time?: string;
  exit?: number; exit_time?: string; exit_reason?: string; r?: number; open_r?: number; last?: number;
}
interface Orb5 {
  status: string; message?: string; rule?: string; criteria?: string; forward_start?: string; updated_at?: string; source?: string; last_bar?: string | null;
  backtest_mean_r?: number; days: Orb5Day[];
  summary?: { n?: number; mean_r?: number; win?: number; sum_r?: number; p?: number | null; state?: string; text?: string };
}
interface TH4Market {
  symbol: string; status: string; price?: number | null; last_bar_close?: string | null;
  open?: { direction: string; entry: number; sl: number; entry_time: number } | null;
  pending?: { direction: string; signal_time: number; entry_est: number; sl_est: number } | null;
  closed?: { net_r: number }[];
}
interface TrendH4 {
  status: string; message?: string; name?: string; rule?: string; criteria?: string; updated_at?: string; forward_start?: string;
  summary: { n?: number; mean_r?: number | null; sum_r?: number; win?: number | null; p?: number | null; state?: string; text?: string };
  backtest?: { mean_r: number; oos_mean_r: number }; markets: TH4Market[];
}
interface P217Trade {
  key: string; model: "IBS" | "TT" | "GAP"; symbol: string; state: string; signal_day?: string; entry_day?: string; week?: string;
  side?: number; entry?: number; exit?: number; tp?: number; sl?: number; net_pct?: number; open_pct?: number; r?: number; open_r?: number; exit_reason?: string;
}
interface P217Market {
  symbol: string; kind: string; status: string; source?: string; price?: number; last_bar?: string; day?: { date: string; ibs: number };
  plan?: { friday: string; friday_close: number; short_above: number; long_below: number } | null; trades: P217Trade[];
}
interface P217 {
  status: string; message?: string; rule?: string; criteria?: string; forward_start?: string; updated_at?: string; disclaimer?: string;
  backtest?: Record<string, string>; markets: P217Market[];
  portfolio?: { n: number; total_pct: number; max_dd_pct: number; per: Record<string, { n: number; mean: number | null; win: number | null; unit: string }> };
  summary?: { state?: string; text?: string };
}
interface Rsi2Trade { signal_date: string; entry_date: string; entry: number; exit_date?: string; exit?: number; net_pct?: number }
interface Rsi2Market {
  symbol: string; name: string; status: string; date?: string; price?: number; rsi2?: number | null; sma200?: number; sma5?: number;
  trend_up?: boolean; pending_entry?: { signal_date: string } | null; open?: Rsi2Trade | null; exit_signal?: boolean; closed?: Rsi2Trade[];
}
interface Rsi2 {
  status: string; message?: string; rule?: string; criteria?: string; forward_start?: string; updated_at?: string;
  backtest_mean_pct?: Record<string, number>; markets: Rsi2Market[];
  summary?: { n?: number; mean_pct?: number; win?: number; sum_pct?: number; p?: number | null; state?: string; text?: string };
}
const px = (v: number | null | undefined) => (v == null ? "—" : Math.abs(v) >= 100 ? v.toLocaleString("hr-HR", { maximumFractionDigits: 2 }) : v.toFixed(5));

/** Round 36: paper tracking of A Donchian H4 — per market position, pending signal or the missing-data reason. */
function TrendH4Panel({ t }: { t: TrendH4 | undefined }) {
  if (!t) return null;
  const s = t.summary ?? {};
  const tone = s.state === "prolaz" ? "green" : s.state === "pad" ? "red" : "amber";
  return (
    <Panel title="Trend Following H4 · papirnato (krug 36)" sub={t.forward_start ? `od ${t.forward_start.slice(0, 10)} · ${t.criteria ?? ""}` : "čeka prvo pokretanje"}
      right={<span className={`tag ${tone}`} data-testid="th4-state">{s.state === "premalo" || !s.state ? `${s.n ?? 0}/100` : s.state.toUpperCase()}</span>} style={{ marginBottom: 16 }}>
      {t.status !== "ok" ? <div className="nodata" style={{ textAlign: "left" }}>{t.message}</div> : (
        <>
          <div className="small muted" style={{ marginBottom: 8 }}>{t.rule} Ništa se ne trguje: samo signal i push. NEPOTVRĐENO.</div>
          <table className="t" data-testid="th4-table"><thead><tr><th>Tržište</th><th>Stanje</th><th className="n">Ulaz</th><th className="n">SL sada</th><th className="n">Cijena</th><th className="n">Zatvoreno</th></tr></thead>
            <tbody>{t.markets.map((m) => (
              <tr key={m.symbol}>
                <td>{m.symbol}</td>
                <td className="small">{m.status !== "ok" ? <span className="dim">{m.status}</span>
                  : m.open ? <span className={`tag ${m.open.direction === "long" ? "green" : "red"}`}>{m.open.direction.toUpperCase()}</span>
                  : m.pending ? <span className="tag amber">signal {m.pending.direction.toUpperCase()} · ulaz na otvaranju</span>
                  : <span className="dim">bez pozicije</span>}</td>
                <td className="n">{px(m.open?.entry ?? m.pending?.entry_est)}</td>
                <td className="n">{px(m.open?.sl ?? m.pending?.sl_est)}</td>
                <td className="n">{px(m.price)}</td>
                <td className="n">{m.closed?.length ?? 0}</td>
              </tr>
            ))}</tbody>
          </table>
          <div className="kv small" style={{ marginTop: 8 }}>
            <span className="k">Zatvoreno</span><span className="v">{s.n ?? 0} · win {pc(s.win)}</span>
            <span className="k">Ø neto R</span><span className="v">{sg(s.mean_r ?? null)} (backtest {sg(t.backtest?.mean_r ?? null)}, OOS {sg(t.backtest?.oos_mean_r ?? null)})</span>
            <span className="k">Σ R</span><span className="v">{sg(s.sum_r ?? 0)}</span>
          </div>
          <div className={`summary ${s.state === "prolaz" ? "good" : s.state === "pad" ? "bad" : "info"}`} style={{ marginTop: 8 }}>{s.text}{t.updated_at ? ` Ažurirano ${new Date(t.updated_at).toLocaleString("hr-HR")}.` : ""}</div>
        </>
      )}
    </Panel>
  );
}
/** Round 217: paper test of the chosen portfolio without gold — IBS + TT on 6 indices, FX weekend gap. Never orders. */
function P217Panel({ t }: { t: P217 | undefined }) {
  if (!t) return null;
  const s = t.summary ?? {};
  const p = t.portfolio;
  const tone = s.state === "prolaz" ? "green" : s.state === "pad" ? "red" : "amber";
  const live = t.markets.flatMap((m) => m.trades.filter((x) => x.state !== "zatvoren"));
  const closed = t.markets.flatMap((m) => m.trades.filter((x) => x.state === "zatvoren"))
    .sort((a, b) => String(b.entry_day ?? b.week).localeCompare(String(a.entry_day ?? a.week))).slice(0, 15);
  const plans = t.markets.filter((m) => m.plan);
  const label = (x: P217Trade) => x.model === "GAP" ? `vikend gap ${x.side && x.side > 0 ? "LONG" : "SHORT"}` : `${x.model} LONG`;
  return (
    <Panel title="Portfelj bez zlata: IBS + TT + vikend gap · papirnato (krug 217)" sub={t.forward_start ? `od ${t.forward_start} · ${t.criteria ?? ""}` : "čeka prvo pokretanje"}
      right={<span className={`tag ${tone}`} data-testid="p217-state">{s.state === "premalo" || !s.state ? `${(p?.per?.IBS?.n ?? 0) + (p?.per?.TT?.n ?? 0)}/100` : s.state.toUpperCase()}</span>} style={{ marginBottom: 16 }}>
      {t.status !== "ok" ? <div className="nodata" style={{ textAlign: "left" }}>{t.message}</div> : (
        <>
          <div className="small muted" style={{ marginBottom: 8 }}>{t.rule} NEPOTVRĐENO dok papirni test ne prođe.</div>
          {plans.length ? (
            <table className="t" data-testid="p217-plan" style={{ marginBottom: 8 }}><thead><tr><th>Vikend gap · razine za otvaranje</th><th className="n">Petak</th><th className="n">SHORT ako ≥</th><th className="n">LONG ako ≤</th></tr></thead>
              <tbody>{plans.map((m) => (
                <tr key={m.symbol}><td>{m.symbol}</td><td className="n">{px(m.plan!.friday_close)}</td><td className="n">{px(m.plan!.short_above)}</td><td className="n">{px(m.plan!.long_below)}</td></tr>
              ))}</tbody>
            </table>
          ) : null}
          <table className="t" data-testid="p217-markets"><thead><tr><th>Tržište</th><th>Strategija</th><th>Stanje</th><th className="n">Cijena</th><th className="n">Zatvoreno</th></tr></thead>
            <tbody>{t.markets.map((m) => {
              const cur = m.trades.find((x) => x.state !== "zatvoren");
              return (
                <tr key={m.symbol}>
                  <td>{m.symbol}</td><td className="small">{m.kind}</td>
                  <td className="small">{m.status !== "ok" ? <span className="dim">{m.status}</span>
                    : cur ? <span className={`tag ${cur.state === "signal" ? "amber" : "green"}`}>{label(cur)} · {cur.state === "signal" ? "ulaz na otvaranju" : "otvoren"}</span>
                    : m.day ? <span className="dim">{m.day.date} IBS {m.day.ibs.toFixed(2)}</span> : <span className="dim">bez pozicije</span>}</td>
                  <td className="n">{px(m.price)}</td>
                  <td className="n">{m.trades.filter((x) => x.state === "zatvoren").length}</td>
                </tr>
              );
            })}</tbody>
          </table>
          {live.length || closed.length ? (
            <table className="t" data-testid="p217-trades" style={{ marginTop: 8 }}><thead><tr><th>Trejd</th><th>Dan</th><th className="n">Ulaz</th><th className="n">Izlaz</th><th className="n">Rezultat</th></tr></thead>
              <tbody>{[...live, ...closed].map((x) => {
                const v = x.model === "GAP" ? (x.r ?? x.open_r) : (x.net_pct ?? x.open_pct);
                return (
                  <tr key={`${x.symbol}:${x.key}`}>
                    <td>{x.symbol} <span className="small dim">{label(x)}</span></td>
                    <td className="small">{x.entry_day ?? x.week ?? x.signal_day}</td>
                    <td className="n">{px(x.entry)}</td>
                    <td className="n">{x.exit != null ? px(x.exit) : x.exit_reason ?? (x.state === "zatvoren" ? "—" : "otvoren")}</td>
                    <td className={`n ${(v ?? 0) >= 0 ? "up" : "down"}`}>{v == null ? "—" : x.model === "GAP" ? `${sg(v)} R` : `${sg(v)} %`}{x.state === "zatvoren" ? "" : " otv."}</td>
                  </tr>
                );
              })}</tbody>
            </table>
          ) : null}
          <div className="kv small" style={{ marginTop: 8 }}>
            {(["IBS", "TT", "GAP"] as const).map((k) => { const v = p?.per?.[k]; return [
              <span key={`${k}k`} className="k">{k === "GAP" ? "Vikend gap" : k}</span>,
              <span key={`${k}v`} className="v">{v?.n ?? 0} zatvoreno · win {pc(v?.win)} · Ø {v?.mean == null ? "—" : `${sg(v.mean, 3)} ${k === "GAP" ? "R" : "%"}`} (backtest {t.backtest?.[k] ?? "—"})</span>,
            ]; })}
            <span className="k">Portfelj</span><span className="v">{p ? `${sg(p.total_pct)} % računa · najveći pad ${p.max_dd_pct.toFixed(1)} %` : "—"}</span>
          </div>
          <div className={`summary ${s.state === "prolaz" ? "good" : s.state === "pad" ? "bad" : "info"}`} style={{ marginTop: 8 }}>{s.text}{t.updated_at ? ` Ažurirano ${new Date(t.updated_at).toLocaleString("hr-HR")}.` : ""} {t.disclaimer}</div>
        </>
      )}
    </Panel>
  );
}
/** Round 81: paper tracking of Connors RSI(2) on US100 / US500 (FRED daily closes). Signals + push, never orders. */
function Rsi2Panel({ t }: { t: Rsi2 | undefined }) {
  if (!t) return null;
  const s = t.summary ?? {};
  const tone = s.state === "prolaz" ? "green" : s.state === "pad" ? "red" : "amber";
  return (
    <Panel title="RSI(2) povratak na indeksima · papirnato (krug 81)" sub={t.forward_start ? `od ${t.forward_start} · ${t.criteria ?? ""}` : "čeka prvo pokretanje"}
      right={<span className={`tag ${tone}`} data-testid="rsi2-state">{s.state === "premalo" || !s.state ? `${s.n ?? 0}/30` : s.state.toUpperCase()}</span>} style={{ marginBottom: 16 }}>
      {t.status !== "ok" ? <div className="nodata" style={{ textAlign: "left" }}>{t.message}</div> : (
        <>
          <div className="small muted" style={{ marginBottom: 8 }}>{t.rule} Ništa se ne trguje: samo signal i push. NEPOTVRĐENO.</div>
          <table className="t" data-testid="rsi2-table"><thead><tr><th>Tržište</th><th>Stanje</th><th className="n">Zatvaranje</th><th className="n">RSI(2)</th><th className="n">SMA200</th><th className="n">SMA5</th><th className="n">Zatvoreno</th></tr></thead>
            <tbody>{t.markets.map((m) => (
              <tr key={m.symbol}>
                <td>{m.symbol}<div className="small dim">{m.date ?? ""}</div></td>
                <td className="small">{m.status !== "ok" ? <span className="dim">{m.status}</span>
                  : m.open ? <span className="tag green">LONG od {m.open.entry_date} · {px(m.open.entry)}{m.exit_signal ? " · izlaz na zatvaranju" : ""}</span>
                  : m.pending_entry ? <span className="tag amber">signal {m.pending_entry.signal_date} · ulaz na zatvaranju</span>
                  : !m.trend_up ? <span className="dim">ispod SMA200 · ne trguje</span>
                  : <span className="dim">čeka RSI(2) &lt; 10</span>}</td>
                <td className="n">{px(m.price)}</td>
                <td className="n">{m.rsi2 == null ? "—" : m.rsi2.toFixed(1)}</td>
                <td className="n">{px(m.sma200)}</td>
                <td className="n">{px(m.sma5)}</td>
                <td className="n">{m.closed?.length ?? 0}</td>
              </tr>
            ))}</tbody>
          </table>
          <div className="kv small" style={{ marginTop: 8 }}>
            <span className="k">Zatvoreno</span><span className="v">{s.n ?? 0} · win {pc(s.win)}</span>
            <span className="k">Ø neto po tradeu</span><span className="v">{s.mean_pct == null ? "—" : `${sg(s.mean_pct)} %`} (backtest US100 {sg(t.backtest_mean_pct?.US100 ?? null)} %, US500 {sg(t.backtest_mean_pct?.US500 ?? null)} %)</span>
            <span className="k">Σ</span><span className="v">{s.sum_pct == null ? "—" : `${sg(s.sum_pct)} %`}</span>
          </div>
          <div className={`summary ${s.state === "prolaz" ? "good" : s.state === "pad" ? "bad" : "info"}`} style={{ marginTop: 8 }}>{s.text}{t.updated_at ? ` Ažurirano ${new Date(t.updated_at).toLocaleString("hr-HR")}.` : ""}</div>
        </>
      )}
    </Panel>
  );
}
/** Round 101: DVOL stretch on BTC/ETH on paper — fear spike in an uptrend, exit when RSI(2) > 65. */
function DvolPanel({ t }: { t: Dvol | undefined }) {
  if (!t) return null;
  const s = t.summary ?? {};
  const tone = s.state === "prolaz" ? "green" : s.state === "pad" ? "red" : "amber";
  return (
    <Panel title="DVOL stretch BTC/ETH · papirnato (krug 101)" sub={t.forward_start ? `od ${t.forward_start} · ${t.criteria ?? ""}` : "čeka prvo pokretanje"}
      right={<span className={`tag ${tone}`} data-testid="dvol-state">{s.state === "premalo" || !s.state ? `${s.n ?? 0}/30` : s.state.toUpperCase()}</span>} style={{ marginBottom: 16 }}>
      {t.status !== "ok" ? <div className="nodata" style={{ textAlign: "left" }}>{t.message}</div> : (
        <>
          <div className="small muted" style={{ marginBottom: 8 }}>{t.rule} Ništa se ne trguje: samo signal i push. NEPOTVRĐENO, slab dokaz: backtest n 74 (mali uzorak), a na DJIA, nafti i EURUSD isto pravilo ne radi (krug 102).</div>
          <table className="t" data-testid="dvol-table"><thead><tr><th>Coin</th><th>Stanje</th><th className="n">Zatvaranje</th><th className="n">SMA200</th><th className="n">DVOL</th><th className="n">vs SMA10</th><th className="n">RSI(2)</th><th className="n">Zatvoreno</th></tr></thead>
            <tbody>{t.markets.map((m) => (
              <tr key={m.symbol}>
                <td>{m.symbol}<div className="small dim">{m.date ?? ""}</div></td>
                <td className="small">{m.status !== "ok" ? <span className="dim">{m.status}</span>
                  : m.open ? <span className="tag green">LONG od {m.open.entry_date} · {px(m.open.entry)}</span>
                  : !m.trend_up ? <span className="dim">ispod SMA200 · ne trguje</span>
                  : <span className="dim">čeka DVOL ≥ 5 % iznad SMA10 tri dana ({m.stretch_days ?? 0}/3)</span>}</td>
                <td className="n">{px(m.price)}</td>
                <td className="n">{px(m.sma200)}</td>
                <td className="n">{m.dvol == null ? "—" : m.dvol.toFixed(1)}</td>
                <td className="n">{m.dvol_vs_sma10_pct == null ? "—" : `${sg(m.dvol_vs_sma10_pct, 1)} %`}</td>
                <td className="n">{m.rsi2 == null ? "—" : m.rsi2.toFixed(1)}</td>
                <td className="n">{m.closed?.length ?? 0}</td>
              </tr>
            ))}</tbody>
          </table>
          <div className="kv small" style={{ marginTop: 8 }}>
            <span className="k">Zatvoreno</span><span className="v">{s.n ?? 0} · win {pc(s.win)}</span>
            <span className="k">Ø neto po tradeu</span><span className="v">{s.mean_pct == null ? "—" : `${sg(s.mean_pct)} %`} (backtest {sg(t.backtest_mean_pct?.all ?? null)} %)</span>
            <span className="k">Σ</span><span className="v">{s.sum_pct == null ? "—" : `${sg(s.sum_pct)} %`}</span>
          </div>
          <div className={`summary ${s.state === "prolaz" ? "good" : s.state === "pad" ? "bad" : "info"}`} style={{ marginTop: 8 }}>{s.text}{t.updated_at ? ` Ažurirano ${new Date(t.updated_at).toLocaleString("hr-HR")}.` : ""}</div>
        </>
      )}
    </Panel>
  );
}
/** Round 116 G1: Grok's Supertrend + EMA200 on 1h crypto, paper only (weak and fragile evidence). */
function St1hPanel({ t }: { t: St1h | undefined }) {
  if (!t) return null;
  const s = t.summary ?? {};
  const tone = s.state === "prolaz" ? "green" : s.state === "pad" ? "red" : "amber";
  return (
    <Panel title="Supertrend + EMA200 1h kripto · papirnato (krug 116)" sub={t.forward_start ? `od ${t.forward_start.slice(0, 10)} · ${t.criteria ?? ""}` : "čeka prvo pokretanje"}
      right={<span className={`tag ${tone}`} data-testid="st1h-state">{s.state === "premalo" || !s.state ? `${s.n ?? 0}/100` : s.state.toUpperCase()}</span>} style={{ marginBottom: 16 }}>
      {t.status !== "ok" ? <div className="nodata" style={{ textAlign: "left" }}>{t.message}</div> : (
        <>
          <div className="small muted" style={{ marginBottom: 8 }}>{t.rule} Ništa se ne trguje: samo signal i push. NEPOTVRĐENO, slab i krhak dokaz: backtest +0,28 % po tradeu, ali +0,13 % (p 0,12) s ulazom svijeću kasnije; gotovo sva dobit iz 2021.</div>
          <table className="t" data-testid="st1h-table"><thead><tr><th>Coin</th><th>Stanje</th><th className="n">Zatvaranje</th><th className="n">EMA200</th><th className="n">Supertrend</th><th className="n">Zatvoreno</th></tr></thead>
            <tbody>{t.markets.map((m) => (
              <tr key={m.symbol}>
                <td>{m.symbol}<div className="small dim">{m.time ?? ""}</div></td>
                <td className="small">{m.status !== "ok" ? <span className="dim">{m.status}</span>
                  : m.open ? <span className={`tag ${m.open.side > 0 ? "green" : "red"}`}>{m.open.side > 0 ? "LONG" : "SHORT"} od {m.open.entry_time} · {px(m.open.entry)}</span>
                  : <span className="dim">bez pozicije · trend {m.direction === 1 ? "gore" : "dolje"}</span>}</td>
                <td className="n">{px(m.price)}</td>
                <td className="n">{px(m.ema200)}</td>
                <td className="n">{px(m.supertrend)}</td>
                <td className="n">{m.closed?.length ?? 0}</td>
              </tr>
            ))}</tbody>
          </table>
          <div className="kv small" style={{ marginTop: 8 }}>
            <span className="k">Zatvoreno</span><span className="v">{s.n ?? 0} · win {pc(s.win)}</span>
            <span className="k">Ø neto po tradeu</span><span className="v">{s.mean_pct == null ? "—" : `${sg(s.mean_pct)} %`} (backtest {sg(t.backtest_mean_pct?.all ?? null)} %)</span>
            <span className="k">Σ</span><span className="v">{s.sum_pct == null ? "—" : `${sg(s.sum_pct)} %`}</span>
          </div>
          <div className={`summary ${s.state === "prolaz" ? "good" : s.state === "pad" ? "bad" : "info"}`} style={{ marginTop: 8 }}>{s.text}{t.updated_at ? ` Ažurirano ${new Date(t.updated_at).toLocaleString("hr-HR")}.` : ""}</div>
        </>
      )}
    </Panel>
  );
}
/** Round 119 M1: weekly BTC/ETH time-series momentum (long or cash), paper only. */
function TsmPanel({ t }: { t: Tsm | undefined }) {
  if (!t) return null;
  const s = t.summary ?? {};
  const tone = s.state === "prolaz" ? "green" : s.state === "pad" ? "red" : "amber";
  return (
    <Panel title="Tjedni momentum BTC/ETH · papirnato (krug 119)" sub={t.forward_start ? `od ${t.forward_start} · ${t.criteria ?? ""}` : "čeka prvo pokretanje"}
      right={<span className={`tag ${tone}`} data-testid="tsm-state">{s.state === "premalo" || !s.state ? `${s.n ?? 0}/52` : s.state.toUpperCase()}</span>} style={{ marginBottom: 16 }}>
      {t.status !== "ok" ? <div className="nodata" style={{ textAlign: "left" }}>{t.message}</div> : (
        <>
          <div className="small muted" style={{ marginBottom: 8 }}>{t.rule} Ništa se ne trguje: samo signal i push. NEPOTVRĐENO: backtest 2019–2026 +0,81 % neto tjedno (p 0,005), Sharpe 0,92 vs 0,88 kupi-i-drži, najveći pad −36 %, 2022 −10 % i 2026 −19 %.</div>
          <table className="t" data-testid="tsm-table"><thead><tr><th>Coin</th><th>Tjedan do</th><th className="n">Povrat 7 d</th><th>Idući tjedan</th><th className="n">Tjedana</th></tr></thead>
            <tbody>{t.markets.map((m) => (
              <tr key={m.symbol}>
                <td>{m.symbol}</td>
                <td className="small">{m.status !== "ok" ? <span className="dim">{m.status}</span> : m.week_end}</td>
                <td className="n">{m.ret7_pct == null ? "—" : `${sg(m.ret7_pct)} %`}</td>
                <td>{m.signal ? <span className={`tag ${m.signal === "DRŽI" ? "green" : ""}`}>{m.signal}</span> : <span className="dim">nema podataka</span>}</td>
                <td className="n">{m.weeks?.length ?? 0}</td>
              </tr>
            ))}</tbody>
          </table>
          <div className="kv small" style={{ marginTop: 8 }}>
            <span className="k">Tjedana</span><span className="v">{s.n ?? 0} · win {pc(s.win)}</span>
            <span className="k">Ø neto tjedno</span><span className="v">{s.mean_pct == null ? "—" : `${sg(s.mean_pct)} %`} (backtest +0,81 %)</span>
            <span className="k">Σ</span><span className="v">{s.sum_pct == null ? "—" : `${sg(s.sum_pct)} %`}</span>
          </div>
          <div className={`summary ${s.state === "prolaz" ? "good" : s.state === "pad" ? "bad" : "info"}`} style={{ marginTop: 8 }}>{s.text}{t.updated_at ? ` Ažurirano ${new Date(t.updated_at).toLocaleString("hr-HR")}.` : ""}</div>
        </>
      )}
    </Panel>
  );
}
/** Round 127: index volatility risk premium (short 30-day ATM straddle), paper only, fragile and with tail risk. */
function IvrpPanel({ t }: { t: Ivrp | undefined }) {
  if (!t) return null;
  const s = t.summary ?? {};
  const tone = s.state === "prolaz" ? "green" : s.state === "pad" ? "red" : "amber";
  return (
    <Panel title="Premija volatilnosti indeksa · papirnato (krug 127)" sub={t.forward_start ? `od ${t.forward_start} · ${t.criteria ?? ""}` : "čeka prvo pokretanje"}
      right={<span className={`tag ${tone}`} data-testid="ivrp-state">{s.state === "premalo" || !s.state ? `${s.n ?? 0}/36` : s.state.toUpperCase()}</span>} style={{ marginBottom: 16 }}>
      {t.status !== "ok" ? <div className="nodata" style={{ textAlign: "left" }}>{t.message}</div> : (
        <>
          <div className="small muted" style={{ marginBottom: 8 }}>{t.rule} Ništa se ne trguje: samo signal i push. NEPOTVRĐENO i krhko: backtest +0,39 % nominala po ciklusu (p 0,005), ali uz malo skuplje opcije p 0,06; najgori ciklus −27 %.</div>
          <table className="t" data-testid="ivrp-table"><thead><tr><th>Indeks</th><th>Ciklus</th><th className="n">Premija</th><th className="n">Dobit između</th><th className="n">Sada</th><th className="n">Zatvoreno</th></tr></thead>
            <tbody>{t.markets.map((m) => (
              <tr key={m.symbol}>
                <td>{m.symbol}<div className="small dim">{m.name}</div></td>
                <td className="small">{m.status !== "ok" ? <span className="dim">{m.status}</span> : m.open ? `${m.open.start} → ${m.open.end_due}` : <span className="dim">{m.note ?? "nema podataka"}</span>}</td>
                <td className="n">{m.open ? `${m.open.premium_pct.toFixed(1)} %` : "—"}</td>
                <td className="n">{m.open ? `${px(m.open.breakeven_low)} – ${px(m.open.breakeven_high)}` : "—"}</td>
                <td className="n">{m.open ? `${px(m.open.last)} (${sg(m.open.unrealised_pct)} %)` : "—"}</td>
                <td className="n">{m.closed?.length ?? 0}</td>
              </tr>
            ))}</tbody>
          </table>
          <div className="kv small" style={{ marginTop: 8 }}>
            <span className="k">Ciklusa</span><span className="v">{s.n ?? 0} · win {pc(s.win)}</span>
            <span className="k">Ø neto</span><span className="v">{s.mean_pct == null ? "—" : `${sg(s.mean_pct)} %`} (backtest +0,39 %)</span>
            <span className="k">Najgori</span><span className="v">{s.worst_pct == null ? "—" : `${sg(s.worst_pct)} %`} (backtest −26,6 %)</span>
            <span className="k">Samo put (krug 145)</span><span className="v" data-testid="ivrp-put">{t.markets.filter((m) => m.open?.put_premium_pct != null).map((m) => `${m.symbol}: premija ${m.open?.put_premium_pct?.toFixed(1)} %, dobit iznad ${px(m.open?.put_breakeven ?? null)}`).join(" · ") || "—"}{t.put_summary?.n ? ` · zatvoreno ${t.put_summary.n}, Ø ${sg(t.put_summary.mean_pct ?? null)} %` : ""} (backtest +0,66 %, najgori −21,7 %)</span>
          </div>
          <div className={`summary ${s.state === "prolaz" ? "good" : s.state === "pad" ? "bad" : "info"}`} style={{ marginTop: 8 }}>{s.text}{t.updated_at ? ` Ažurirano ${new Date(t.updated_at).toLocaleString("hr-HR")}.` : ""}</div>
        </>
      )}
    </Panel>
  );
}
/** Rounds 138–144: every rule that passed the night hunt, its backtest, live paper record and today's signals. */
function NightPanel({ t }: { t: Night | undefined }) {
  const [cls, setCls] = useState<string>("sve");
  const [sort, setSort] = useState<string>("mean");
  if (!t) return null;
  const rules = t.rules ?? [];
  const classes = ["sve", ...Array.from(new Set(rules.map((r) => r.class)))];
  const shown = rules.filter((r) => cls === "sve" || r.class === cls).sort((a, b) => NIGHT_SORT[sort].key(a) - NIGHT_SORT[sort].key(b));
  return (
    <Panel title={`Noćni lov · pobjednici (krugovi ${t.rounds ?? "138–155"})`} sub={t.forward_start ? `papirnato od ${t.forward_start} · ${t.criteria ?? ""}` : "čeka prvo pokretanje"}
      right={<span className="tag amber">NEPOTVRĐENO</span>} style={{ marginBottom: 16 }}>
      {t.status !== "ok" ? <div className="nodata" style={{ textAlign: "left" }}>{t.message}{t.winners ? ` Pravila na popisu: ${t.winners}.` : ""}</div> : (
        <>
          <div className="small muted" style={{ marginBottom: 8 }}>Tisuće nasumičnih pravila prošlo je sito trening → validacija → stabilnost → sreća → test (BH korekcija). Ovo su ona koja su prošla. Mnoga su ista pojava (trend), pa nisu neovisne strategije. Samo signal i push, ništa se ne trguje.</div>
          <div className="row" style={{ gap: 6, marginBottom: 8, flexWrap: "wrap" }}>{classes.map((c) => (
            <button key={c} className={`btn ${c === cls ? "primary" : ""}`} onClick={() => setCls(c)}>{c}</button>))}
            <label className="small" style={{ marginLeft: "auto" }}>Poredaj po <select data-testid="night-sort" value={sort} onChange={(e) => setSort(e.target.value)}>
              {Object.entries(NIGHT_SORT).map(([k, v]) => <option key={k} value={k}>{v.label}</option>)}</select></label></div>
          <table className="t" data-testid="night-table"><thead><tr><th>Pravilo</th><th>TF</th><th className="n">Test n / Ø R / p</th><th className="n">PF / win</th><th className="n">Najveći pad · 2× trošak · 12 mj.</th><th className="n">Kontrola</th><th className="n">Papirnato</th><th>Signal sada</th></tr></thead>
            <tbody>{shown.map((r) => (
              <tr key={r.key}>
                <td className="small"><b>#{r.key}</b> {r.manual_check ? <span className="tag amber">ručno provjereno</span> : null}{r.note ? <span className="tag amber" title={r.note}>{r.note}</span> : null}{r.rank?.shift_ok === false ? <span className="tag amber" title="na pomaknutim svijećama Ø R nije pozitivan">ovisi o poravnanju</span> : null}{r.rank?.p_month_sum != null && r.rank.p_month_sum >= 0.05 ? <span className="tag amber" title="p iz mjesečnog zbroja R portfelja ≥ 0,05: dobitak iz malo mjeseci">slab dokaz (mjesečno)</span> : null}<div className="dim">{r.text}</div><div className="dim">{r.symbols.join(", ")}</div></td>
                <td>{r.tf}</td>
                <td className="n small">{r.backtest.n} / {sg(r.backtest.mean_r)} / {r.backtest.p < 0.001 ? r.backtest.p.toExponential(1) : r.backtest.p.toFixed(3)}{r.rank?.p_month_sum != null ? <div className="dim">p mjesečno {r.rank.p_month_sum.toFixed(3)} · {Math.round((r.rank.pos_months ?? 0) * 100)} % mj. &gt; 0</div> : null}</td>
                <td className="n small">{r.backtest.pf == null ? "—" : r.backtest.pf.toFixed(2)} / {Math.round(r.backtest.win * 100)} %</td>
                <td className="n small">{r.rank ? `${r.rank.max_dd_r == null ? "—" : `−${r.rank.max_dd_r.toFixed(1)} R`} · ${nr(r.rank.double_cost_mean_r)} R · ${nr(r.rank.last12_mean_r)} R (n ${r.rank.last12_n ?? 0})` : "—"}</td>
                <td className="n small">{r.control ? `${sg(r.control.ctrl_mean)} R (p ${r.control.p.toFixed(3)})` : "—"}</td>
                <td className="n small">{r.n} · {r.mean_r == null ? "—" : `${sg(r.mean_r)} R`}<div className="dim">{r.state}</div></td>
                <td className="small">{r.pending.length ? r.pending.map((q) => `${q.symbol.replace("USDT", "")} ${q.dir > 0 ? "LONG" : "SHORT"} · stop ${px(q.stop)}`).join("; ") : <span className="dim">—</span>}</td>
              </tr>
            ))}</tbody>
          </table>
          <div className="summary info" style={{ marginTop: 8 }}>Pravila: {rules.length}. Prolaz pravila uživo: ≥ 30 zatvorenih papirnatih tradeova, Ø R &gt; 0, p &lt; 0,05.{t.updated_at ? ` Ažurirano ${new Date(t.updated_at).toLocaleString("hr-HR")}.` : ""} Informativno, nije financijski savjet.</div>
        </>
      )}
    </Panel>
  );
}
/** Round 94: the three strategies that passed, as one paper portfolio — backtest expectation vs forward. */
const TONE: Record<string, string> = { buy: "green", sell: "red", hold: "amber", none: "" };
const eur = (v: number) => `${v >= 0 ? "" : "−"}${Math.abs(Math.round(v)).toLocaleString("hr-HR")} €`;
/** "Bot danas": today's action per strategy plus a capital plan (1/3 each) at backtest and realistic returns. */
function BotTodayPanel({ t }: { t: PortfolioBot | undefined }) {
  const [cap, setCap] = useState(10000);
  const [k, setK] = useState(1);
  if (!t || (!t.today && !t.plan)) return null;
  const sc = t.plan?.scales.find((s) => s.k === k);
  return (
    <Panel title="Bot danas · što napraviti i s koliko" sub="Sve strategije koje su prošle testove na jednom mjestu; ti odlučuješ i izvršavaš"
      right={<span className="tag amber">NEPOTVRĐENO</span>} style={{ marginBottom: 16 }}>
      <table className="t" data-testid="bot-today"><thead><tr><th>Strategija</th><th>Tržište</th><th>Danas</th></tr></thead>
        <tbody>{(t.today ?? []).map((a, i) => (
          <tr key={i}><td className="small">{a.strategy}</td><td>{a.market}</td>
            <td>{TONE[a.tone] ? <span className={`tag ${TONE[a.tone]}`}>{a.action}</span> : <span className="dim">{a.action}</span>}</td></tr>
        ))}</tbody>
      </table>
      {t.plan ? (
        <>
          <div className="row" style={{ gap: 12, alignItems: "center", marginTop: 12, flexWrap: "wrap" }}>
            <label className="small">Kapital (€) <input data-testid="bot-cap" type="number" min={0} step={1000} value={cap}
              onChange={(e) => setCap(Math.max(0, Number(e.target.value) || 0))} style={{ width: 110 }} /></label>
            <label className="small">Izloženost <select data-testid="bot-k" value={k} onChange={(e) => setK(Number(e.target.value))}>
              {t.plan.scales.map((s) => <option key={s.k} value={s.k}>{s.k}×</option>)}</select></label>
          </div>
          <table className="t" data-testid="bot-plan" style={{ marginTop: 8 }}><thead><tr><th>Strategija</th><th className="n">Iznos</th><th className="n">Backtest / god.</th><th className="n">Realno / god.</th></tr></thead>
            <tbody>{t.plan.sleeves.map((s) => (
              <tr key={s.key}><td>{s.name}</td><td className="n">{eur((cap * k) / 3)}</td>
                <td className="n">{eur((cap * k * s.backtest_pct) / 300)}</td><td className="n">{eur((cap * k * s.realistic_pct) / 300)}</td></tr>
            ))}
              {sc ? <tr style={{ fontWeight: 600 }}><td>Ukupno ({k}×)</td><td className="n">{eur(cap * k)}</td>
                <td className="n">{eur((cap * sc.backtest_pct) / 100)} ({sg(sc.backtest_pct, 1)} %)</td>
                <td className="n">{eur((cap * sc.realistic_pct) / 100)} ({sg(sc.realistic_pct, 1)} %)</td></tr> : null}
            </tbody>
          </table>
          {sc?.max_dd_pct != null ? <div className="small" style={{ marginTop: 6 }}>Povijesni najveći pad pri {k}×: <span className="down">{eur((cap * sc.max_dd_pct) / 100)} ({sc.max_dd_pct.toFixed(1)} %)</span></div> : null}
          <div className="summary info" style={{ marginTop: 8 }}>{t.plan.note} Informativno, nije financijski savjet; nema automatskih naloga.</div>
        </>
      ) : <div className="nodata">nema podataka (pokreni lab.combo94)</div>}
    </Panel>
  );
}
function PortfolioBotPanel({ t }: { t: PortfolioBot | undefined }) {
  if (!t) return null;
  const bt = t.backtest;
  const years = bt?.rows[0] ? Object.keys(bt.rows[0].years_pct) : [];
  return (
    <Panel title="Portfelj bot · tri strategije koje su prošle (krug 94)" sub={t.allocation}
      right={<span className="tag amber" data-testid="pb-state">NEPOTVRĐENO</span>} style={{ marginBottom: 16 }}>
      {bt ? (
        <table className="t" data-testid="pb-backtest"><thead><tr><th>Backtest {bt.period[0].slice(0, 4)}–{bt.period[1].slice(0, 4)}</th><th className="n">God.</th><th className="n">Sharpe</th><th className="n">Max DD</th>{years.map((y) => <th key={y} className="n">{y}</th>)}</tr></thead>
          <tbody>{bt.rows.map((r) => (
            <tr key={r.key} style={r.key === "portfolio" ? { fontWeight: 600 } : undefined}>
              <td>{r.name}</td>
              <td className="n">{r.annual_pct == null ? "—" : `${sg(r.annual_pct, 1)} %`}</td>
              <td className="n">{r.sharpe == null ? "—" : r.sharpe.toFixed(2)}</td>
              <td className="n down">{r.max_dd_pct == null ? "—" : `${r.max_dd_pct.toFixed(1)} %`}</td>
              {years.map((y) => <td key={y} className={`n ${(r.years_pct[y] ?? 0) >= 0 ? "up" : "down"}`}>{sg(r.years_pct[y] ?? null, 1)}</td>)}
            </tr>
          ))}</tbody>
        </table>
      ) : <div className="nodata">nema podataka (pokreni lab.combo94)</div>}
      <table className="t" data-testid="pb-forward" style={{ marginTop: 12 }}><thead><tr><th>Papirnato (forward)</th><th className="n">Zatvoreno</th><th>Od</th><th className="n">Σ % dijela</th></tr></thead>
        <tbody>{t.forward.sleeves.map((s) => (
          <tr key={s.key}><td>{s.name}</td><td className="n">{s.n}</td><td className="small dim">{s.since ?? "—"}</td>
            <td className={`n ${(s.sum_pct ?? 0) >= 0 ? "up" : "down"}`}>{s.sum_pct == null ? "—" : `${sg(s.sum_pct)} %`}</td></tr>
        ))}
          <tr style={{ fontWeight: 600 }}><td>Portfelj (1/3 svakoj)</td><td className="n">{t.forward.n}</td><td /><td className={`n ${(t.forward.portfolio_sum_pct ?? 0) >= 0 ? "up" : "down"}`}>{t.forward.portfolio_sum_pct == null ? "—" : `${sg(t.forward.portfolio_sum_pct)} %`}</td></tr>
        </tbody>
      </table>
      <div className="summary info" style={{ marginTop: 8 }}>{t.forward.text} {t.disclaimer}</div>
    </Panel>
  );
}
/** Round 84 follow-up: US100 5-min ORB on paper — today's range, the paper trade and the closed results. */
function Orb5Panel({ t }: { t: Orb5 | undefined }) {
  if (!t) return null;
  const s = t.summary ?? {};
  const tone = s.state === "prolaz" ? "green" : s.state === "pad" ? "red" : "amber";
  const days = [...(t.days ?? [])].reverse().slice(0, 15);
  return (
    <Panel title="ORB 5 min US100 · papirnato (krug 84)" sub={t.forward_start ? `od ${t.forward_start} · ${t.criteria ?? ""}` : "čeka prvo pokretanje"}
      right={<span className={`tag ${tone}`} data-testid="orb5-state">{s.state === "premalo" || !s.state ? `${s.n ?? 0}/100` : s.state.toUpperCase()}</span>} style={{ marginBottom: 16 }}>
      {t.message ? <div className="nodata" style={{ textAlign: "left" }}>{t.message}</div> : (
        <>
          <div className="small muted" style={{ marginBottom: 8 }}>{t.rule} NEPOTVRĐENO (backtest p 0,03 nije prošao prag). Izvor: {t.source ?? "—"}{t.last_bar ? ` · zadnja svijeća ${t.last_bar}` : ""}.</div>
          {t.status !== "ok" ? <div className="nodata" style={{ textAlign: "left" }}>nema podataka (US100 M1: pokreni MT5 DEMO most ili dodaj izvor)</div> : null}
          {days.length ? (
            <table className="t" data-testid="orb5-table"><thead><tr><th>Dan</th><th>Stanje</th><th className="n">Raspon</th><th className="n">Ulaz</th><th className="n">Stop</th><th className="n">Izlaz</th><th className="n">R</th></tr></thead>
              <tbody>{days.map((d) => (
                <tr key={d.date}>
                  <td>{d.date}</td>
                  <td className="small">{d.side ? <span className={`tag ${d.side > 0 ? "green" : "red"}`}>{d.side > 0 ? "LONG" : "SHORT"} {d.entry_time}</span> : null} {d.state}</td>
                  <td className="n">{d.range_low == null ? "—" : `${px(d.range_low)}–${px(d.range_high)}`}</td>
                  <td className="n">{px(d.entry)}</td>
                  <td className="n">{px(d.stop)}</td>
                  <td className="n">{d.exit == null ? (d.last == null ? "—" : `${px(d.last)} (sad)`) : `${px(d.exit)} ${d.exit_reason ?? ""}`}</td>
                  <td className={`n ${(d.r ?? d.open_r ?? 0) >= 0 ? "up" : "down"}`}>{d.r != null ? sg(d.r) : d.open_r != null ? `${sg(d.open_r)} otv.` : "—"}</td>
                </tr>
              ))}</tbody>
            </table>
          ) : null}
          <div className="kv small" style={{ marginTop: 8 }}>
            <span className="k">Zatvoreno</span><span className="v">{s.n ?? 0} · win {pc(s.win)}</span>
            <span className="k">Ø neto R</span><span className="v">{s.mean_r == null ? "—" : sg(s.mean_r)} (backtest {sg(t.backtest_mean_r ?? null)} R)</span>
            <span className="k">Σ R</span><span className="v">{s.sum_r == null ? "—" : sg(s.sum_r)}</span>
          </div>
          <div className={`summary ${s.state === "prolaz" ? "good" : s.state === "pad" ? "bad" : "info"}`} style={{ marginTop: 8 }}>{s.text}{t.updated_at ? ` Ažurirano ${new Date(t.updated_at).toLocaleString("hr-HR")}.` : ""}</div>
        </>
      )}
    </Panel>
  );
}
const pc = (v: number | null | undefined) => (v == null ? "—" : `${Math.round(v * 100)} %`);
const sg = (v: number | null | undefined, d = 2) => (v == null ? "—" : `${v >= 0 ? "+" : ""}${v.toFixed(d)}`);

function EvTable({ e, bench }: { e: Ev; bench: boolean }) {
  if (!e.n_recs) {
    return <div className="nodata" style={{ textAlign: "left" }}>Još nema preporuka sa stvarnom cijenom{e.n_demo ? ` (${e.n_demo} DEMO preporuka se ne broji)` : ""}.</div>;
  }
  return (
    <>
      <table className="t">
        <thead><tr><th>Nakon</th><th className="n">Izmjereno</th><th className="n">Smjer točan</th><th className="n">Ø prinos u smjeru</th>{bench ? <th className="n">Ø bolje od S&P 500</th> : null}</tr></thead>
        <tbody>
          {["1", "5", "20"].map((h) => {
            const x = e.horizons[h] ?? { n: 0 };
            return (
              <tr key={h}>
                <td>{h} {h === "1" ? "dan" : "dana"}</td>
                <td className="n">{x.n_direction ?? 0}</td>
                <td className="n">{pc(x.hit_direction)}</td>
                <td className={`n ${(x.mean_direction ?? 0) >= 0 ? "up" : "down"}`}>{x.mean_direction == null ? "—" : `${sg(x.mean_direction * 100, 2)} %`}</td>
                {bench ? <td className="n">{x.mean_excess == null ? "—" : `${sg(x.mean_excess * 100, 2)} %`}</td> : null}
              </tr>
            );
          })}
        </tbody>
      </table>
      <div className="small muted" style={{ marginTop: 6 }}>{e.n_recs} preporuka praćeno {e.days_tracked ?? 0} dana. {e.verdict}</div>
    </>
  );
}

export function AccuracyScreen() {
  const { data: a, isLoading, error, refetch } = useQuery({ queryKey: ["desk", "accuracy"], queryFn: () => api<Acc>("/api/desk/accuracy"), refetchInterval: 600_000, retry: 2 });
  const col = a?.collection;
  const day = (v: string | null | undefined) => (v ? new Date(v).toLocaleString("hr-HR", { day: "2-digit", month: "2-digit", hour: "2-digit", minute: "2-digit" }) : "—");
  const fw = Object.entries(a?.forward.summary ?? {});
  return (
    <>
      <PageHead eyebrow="STRATEGIJE · TOČNOST · BEZ ULJEPŠAVANJA" title="Točnost"
        lead="Je li aplikacija bila u pravu? Svaka preporuka i svaki signal bilježe se s cijenom tog trenutka i mjere kasnije na stvarnim cijenama." />
      {isLoading ? <div className="nodata">Učitavam…</div> : null}
      {error ? (
        <div className="summary down" style={{ display: "block", marginBottom: 16 }} data-testid="acc-error">
          <b>Točnost se nije učitala:</b> {error instanceof Error ? error.message : "greška"}. Provjeri radi li API (Zdravlje sustava). <button className="btn" onClick={() => refetch()}>Pokušaj ponovno</button>
        </div>
      ) : null}
      {col ? (
        <Panel title="Prikupljeno do sada" sub="svaka preporuka se sprema s cijenom; ishod se mjeri kasnije" style={{ marginBottom: 16 }}>
          <div className="kpis" style={{ border: "1px solid var(--border)", borderRadius: 4 }} data-testid="collection">
            <div className="kpi"><div className="l">Zabilježeno</div><div className="v">{col.real}</div><div className="s">stvarne cijene · {col.demo} DEMO se ne broji</div></div>
            <div className="kpi"><div className="l">Po preporuci</div><div className="v small" style={{ fontSize: 14 }}>{Object.entries(col.by_rec).map(([k, v]) => `${k} ${v}`).join(" · ") || "—"}</div><div className="s">{col.symbols.length} elemenata</div></div>
            <div className="kpi"><div className="l">Izmjereno (1 dan)</div><div className="v">{col.measured_1d}</div><div className="s">čeka ishod: {col.pending}</div></div>
            <div className="kpi"><div className="l">Prvi rezultati</div><div className="v small" style={{ fontSize: 14 }}>{col.first ? `1 d: ${day(col.first_1d)}` : "čeka prvu preporuku"}</div><div className="s">{col.first ? `20 d: ${day(col.first_20d)}` : "radnik bilježi svaki sat"}</div></div>
          </div>
        </Panel>
      ) : null}
      {a?.why_empty.length ? (
        <div className="summary info" style={{ display: "block", marginBottom: 16 }} data-testid="why-empty">
          <b>Zašto je nešto prazno:</b>
          <ul style={{ margin: "6px 0 0 18px", padding: 0 }}>{a.why_empty.map((w) => <li key={w}>{w}</li>)}</ul>
        </div>
      ) : null}
      <Panel title="Moje strategije · forward test" sub="signali uživo, samo tvoji" right={<Link to="/moje-strategije" className="small">otvori →</Link>}>
        {a?.mine.length ? (
          <table className="t" data-testid="mine">
            <thead><tr><th>Strategija</th><th>Status</th><th className="n">Zatvoreno</th><th className="n">Win</th><th className="n">Ø R</th><th className="n">Backtest očekuje Ø R</th><th className="n">p</th><th>Kriterij</th></tr></thead>
            <tbody>{a.mine.map((m) => (
              <tr key={m.id}>
                <td>{m.name}</td><td className="small">{m.status === "active" ? "signali uključeni" : m.status === "paused" ? "pauzirano" : "skica"}</td>
                <td className="n">{m.closed}/30</td><td className="n">{pc(m.win)}</td><td className={`n ${(m.mean_r ?? 0) >= 0 ? "up" : "down"}`}>{sg(m.mean_r, 3)}</td>
                <td className="n">{sg(m.expected_mean_r, 3)}</td><td className="n">{m.closed >= 2 ? m.p.toFixed(3) : "—"}</td>
                <td>{m.criteria_met ? <span className="tag green">ispunjen</span> : <span className="tag">još ne</span>}</td>
              </tr>
            ))}</tbody>
          </table>
        ) : <div className="nodata">Nemaš strategija. Napravi ih u <Link to="/laboratorij">Mojem laboratoriju</Link>.</div>}
      </Panel>
      <BotTodayPanel t={a?.portfolio_bot} />
      <PortfolioBotPanel t={a?.portfolio_bot} />
      <P217Panel t={a?.paper217} />
      <TrendH4Panel t={a?.trend_h4} />
      <Rsi2Panel t={a?.rsi2_index} />
      <DvolPanel t={a?.dvol_stretch} />
      <St1hPanel t={a?.supertrend_1h} />
      <TsmPanel t={a?.tsmom_weekly} />
      <IvrpPanel t={a?.index_vrp} />
      <NightPanel t={a?.night_hunt} />
      <Orb5Panel t={a?.orb5} />
      <div className="grid g2" style={{ marginTop: 16 }}>
        <Panel title="Puls tržišta" sub="KUPI / PRODAJ iz vijesti i fundamenata" right={<Unverified />}>{a ? <EvTable e={a.puls} bench={a.bench_real} /> : null}</Panel>
        <Panel title="Smjer ocjene" sub="je li ocjena (iznad ili ispod 0) pogodila smjer, i kad nije bila KUPI / PRODAJ" right={<Unverified />}>
          {a?.lean && Object.values(a.lean.horizons).some((h) => h.n) ? (
            <table className="t" data-testid="lean">
              <thead><tr><th>Nakon</th><th className="n">Izmjereno</th><th className="n">Smjer točan</th><th className="n">Ø prinos u smjeru</th></tr></thead>
              <tbody>{["1", "5", "20"].map((h) => { const x = a.lean!.horizons[h] ?? { n: 0 }; return (
                <tr key={h}><td>{h} {h === "1" ? "dan" : "dana"}</td><td className="n">{x.n}</td><td className="n">{pc(x.hit)}</td><td className={`n ${(x.mean ?? 0) >= 0 ? "up" : "down"}`}>{x.mean == null ? "—" : `${sg(x.mean * 100, 2)} %`}</td></tr>
              ); })}</tbody>
            </table>
          ) : <div className="nodata" style={{ textAlign: "left" }}>Još nema izmjerenog ishoda{a?.lean?.n ? ` (${a.lean.n} ocjena čeka 1 dan)` : ""}. Slabiji pokazatelj od KUPI / PRODAJ, ali stiže brže.</div>}
          <div className="dim small" style={{ marginTop: 6 }}>Ispod ~30 izmjerenih ishoda rezultat je slučajnost, ne dokaz.</div>
        </Panel>
        <Panel title="Prilike za ulaganje" sub="kupnja" right={<Unverified />}>{a ? <EvTable e={a.prilike} bench={a.bench_real} /> : null}</Panel>
        <Panel title="Zajednička strategija" sub="zatvoreni signali, stvarne cijene">
          {a?.signals.n ? (
            <div className="kv">
              <span className="k">Zatvoreno</span><span className="v">{a.signals.n}</span>
              <span className="k">Win</span><span className="v">{pc(a.signals.win)}</span>
              <span className="k">Ø R po tradeu</span><span className="v">{a.signals.avg_r == null ? "—" : a.signals.avg_r.toFixed(2)}</span>
            </div>
          ) : <div className="nodata" style={{ textAlign: "left" }}>Još nema zatvorenih signala na stvarnim cijenama. Forex signali trebaju stvarne M5 cijene (OANDA ili Twelve Data ključ).</div>}
        </Panel>
        <Panel title="Lab strategije · papirnato" sub={a?.forward.meta.forward_start ? `od ${a.forward.meta.forward_start.slice(0, 10)}` : "forward test"}>
          {fw.length ? (
            <table className="t"><thead><tr><th>Strategija</th><th className="n">Zatvoreno</th><th className="n">Win</th><th className="n">Ø R</th></tr></thead>
              <tbody>{fw.slice(0, 10).map(([k, v]) => <tr key={k}><td className="small">{v.name ?? k}</td><td className="n">{v.closed?.n ?? 0}</td><td className="n">{pc(v.closed?.win)}</td><td className="n">{sg(v.closed?.mean_r ?? null, 2)}</td></tr>)}</tbody>
            </table>
          ) : <div className="nodata" style={{ textAlign: "left" }}>Forward test lab strategija još nema zapisa (worker ga radi jednom dnevno).</div>}
        </Panel>
      </div>
      <div className="footnote">{a?.note} Informativno, nije financijski savjet.</div>
    </>
  );
}
