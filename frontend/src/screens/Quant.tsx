import { useMutation, useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { Link } from "react-router-dom";
import { PageHead, Panel, Unverified } from "../components/Shell";
import { api, ApiError, DISCLAIMER, post } from "../lib/api";

/* ------------------------------------------------------------------ types */
interface TradeStats { n: number; total_pct: number; mean_pct: number | null; win: number | null; pf: number | null; hold_days: number | null; max_dd_pct: number; p?: number }
interface PairRes {
  ok: boolean; error?: string; a: string; b: string; n_obs: number; years: number; period: string[] | null; sources: string[]; demo: boolean;
  costs_pct: number[]; verdict: string; passed: boolean; reasons: string[]; warnings: string[]; suspicious: boolean; rule: string;
  hold_estimate_days: number | null; oos: TradeStats; train: TradeStats; explain: string[]; spread_tail: number[];
  tests: {
    correlation: { returns: number; levels: number };
    cointegration: { stat: number; p: string; hedge_ratio: number; oos_p: string; full_p: string };
    half_life: { train_days: number | null; full_days: number | null };
    adf: { stat: number; p: string; lags: number; nobs: number };
  };
  chart?: { dates: string[]; a: number[]; b: number[] };
}
interface Horizon { horizon: string; days: number; n_indep: number; median_pct?: number; p10_pct?: number; p90_pct?: number; positive?: number }
interface HoldRes { ok: boolean; error?: string; symbol: string; source: string; demo: boolean; from: string; to: string; years: number; horizons: Horizon[]; suggested: string | null }
interface FRow { price: number; bid: number; ask: number; buy_imb: boolean; sell_imb: boolean }
interface FBar { t: number; o: number; h: number; l: number; c: number; rows: FRow[]; poc: number | null; delta: number; volume: number; cvd: number }
interface FRes { ok: boolean; error?: string; symbol: string; trades: number; minutes_covered: number; bar_minutes: number; tick: number; bars: FBar[]; profile: { poc: number; vah: number; val: number; levels: { price: number; volume: number }[] } }

const verdictColor = (v: string) => (v.startsWith("ISPLATIVO") ? "green" : v.startsWith("STATISTIČKI") ? "amber" : "red");
const pct = (v: number | null | undefined, d = 2) => (v === null || v === undefined ? "—" : `${v > 0 ? "+" : ""}${v.toFixed(d)} %`);
const fmtQ = (v: number) => (v >= 1000 ? `${(v / 1000).toFixed(1)}k` : v >= 100 ? v.toFixed(0) : v >= 10 ? v.toFixed(1) : v.toFixed(2));

export function QuantScreen() {
  const [tab, setTab] = useState("pairs");
  return (
    <div className="qf-scroll">
      <PageHead eyebrow="LABORATORIJ · KVANTITATIVNE FINANCIJE" title="Kvantitativne financije"
        lead="Statistička arbitraža i isplativost parova, koliko držati ulaganje, footprint i order flow, realizirana volatilnost, mean reversion, momentum, Deflated Sharpe, Kelly i Hawkes. Sve se računa na stvarnim podacima, a parametri su zapisani prije testa." />
      <div className="row between wrap" style={{ margin: "0 0 12px", gap: 8 }}>
        <div className="seg" style={{ flexWrap: "wrap", maxWidth: "100%" }}>
          {[["pairs", "Isplativost parova"], ["invest", "Ulaganje: koliko držati"], ["flow", "Footprint i order flow"], ["lab", "Rezultati laba"], ["theory", "Objašnjenja"]].map(([k, l]) => (
            <button key={k} className={tab === k ? "on" : ""} onClick={() => setTab(k)}>{l}</button>
          ))}
        </div>
        <Link className="btn ghost" to="/fundamentalna">Fundamentalna analiza (CPI model, spikeovi) →</Link>
      </div>
      {tab === "pairs" ? <PairsPanel /> : null}
      {tab === "invest" ? <InvestPanel /> : null}
      {tab === "flow" ? <FlowPanel /> : null}
      {tab === "lab" ? <LabPanel /> : null}
      {tab === "theory" ? <TheoryPanel /> : null}
      <div className="dim small" style={{ marginTop: 12 }}>{DISCLAIMER}</div>
    </div>
  );
}

/* ------------------------------------------------------------------ pairs */
const PRESETS = [["EURUSD", "USDCHF"], ["AUDUSD", "NZDUSD"], ["EURUSD", "GBPUSD"], ["USDCAD", "USDNOK"], ["BTCUSDT", "ETHUSDT"], ["ETHUSDT", "SOLUSDT"]];

function PairsPanel() {
  const [a, setA] = useState("EURUSD");
  const [b, setB] = useState("USDCHF");
  const m = useMutation({ mutationFn: (p: { a: string; b: string }) => post<PairRes>("/api/quant/pairs", p) });
  const r = m.data;
  return (
    <div className="grid" style={{ gap: 16 }}>
      <Panel title="Unesi par" sub="FX (FRED dnevni tečajevi, i križni parovi npr. EURCHF), kripto *USDT (Binance), dionice i ETF-ovi iz kataloga">
        <form className="row wrap" style={{ gap: 8 }} onSubmit={(e) => { e.preventDefault(); m.mutate({ a, b }); }}>
          <input value={a} onChange={(e) => setA(e.target.value.toUpperCase())} placeholder="npr. EURUSD" style={{ width: 130 }} aria-label="Prvi instrument" />
          <span className="dim">i</span>
          <input value={b} onChange={(e) => setB(e.target.value.toUpperCase())} placeholder="npr. USDCHF" style={{ width: 130 }} aria-label="Drugi instrument" />
          <button className="btn primary" disabled={m.isPending}>{m.isPending ? "Računam…" : "Izračunaj isplativost"}</button>
        </form>
        <div className="row wrap" style={{ gap: 6, marginTop: 10 }}>
          {PRESETS.map(([x, y]) => (
            <button key={x + y} className="btn ghost mono" onClick={() => { setA(x); setB(y); m.mutate({ a: x, b: y }); }}>{x}/{y}</button>
          ))}
        </div>
        {m.error ? <div className="down small" style={{ marginTop: 8 }}>{m.error instanceof ApiError ? m.error.message : "Greška"}</div> : null}
      </Panel>
      {r && !r.ok ? <div className="nodata">{r.error}</div> : null}
      {r && r.ok ? <PairResult r={r} /> : null}
    </div>
  );
}

function PairResult({ r }: { r: PairRes }) {
  const t = r.tests;
  return (
    <>
      <section className="panel">
        <div className="pb">
          <div className="row wrap" style={{ gap: 8 }}>
            <span className={`tag ${verdictColor(r.verdict)}`}>{r.verdict}</span>
            {r.passed ? <Unverified /> : null}
            {r.demo ? <span className="tag demo">DEMO</span> : null}
            {r.suspicious ? <span className="tag red">PF &gt; 2 ili win &gt; 70 % → sumnja na grešku / premalo tradeova</span> : null}
            <span className="dim small">{r.a} / {r.b} · {r.period?.join(" → ")} · {r.n_obs} dana · {r.sources.join(" + ")}</span>
          </div>
          {r.reasons.length ? <ul className="small" style={{ margin: "8px 0 0" }}>{r.reasons.map((x) => <li key={x}>{x}</li>)}</ul> : null}
          {r.warnings.length ? <ul className="small" style={{ margin: "6px 0 0", color: "var(--amber)" }}>{r.warnings.map((x) => <li key={x}>{x}</li>)}</ul> : null}
        </div>
        <div className="kpis">
          <div className="kpi"><div className="l">1 · Korelacija</div><div className="v">{t.correlation.returns.toFixed(2)}</div><div className="s">dnevni povrati (cijene {t.correlation.levels.toFixed(2)})</div></div>
          <div className="kpi"><div className="l">2 · Kointegracija</div><div className="v">{t.cointegration.stat}</div><div className="s">Engle-Granger p {t.cointegration.p} · β {t.cointegration.hedge_ratio}</div></div>
          <div className="kpi"><div className="l">3 · Poluvrijeme</div><div className="v">{t.half_life.train_days ?? "∞"}</div><div className="s">dana (OU model)</div></div>
          <div className="kpi"><div className="l">4 · ADF</div><div className="v">{t.adf.stat}</div><div className="s">p {t.adf.p} · {t.adf.lags} lagova</div></div>
          <div className="kpi"><div className="l">Izvan uzorka</div><div className="v" style={{ color: (r.oos.mean_pct ?? 0) > 0 ? "var(--green)" : "var(--red)" }}>{pct(r.oos.total_pct, 1)}</div><div className="s">{r.oos.n} tradeova · Ø {pct(r.oos.mean_pct)} · trošak uračunat</div></div>
          <div className="kpi"><div className="l">Procjena držanja</div><div className="v">{r.hold_estimate_days ? `${Math.round(r.hold_estimate_days)} d` : "—"}</div><div className="s">poluvrijeme; stvarno OOS {r.oos.hold_days ?? "—"} d</div></div>
        </div>
      </section>
      <div className="grid" style={{ gridTemplateColumns: "repeat(auto-fit, minmax(320px, 1fr))" }}>
        {r.chart ? (
          <Panel title="Kretanje cijena (zadnjih 250 dana, % od početka)">
            <LineChart series={[{ v: r.chart.a, c: "var(--blue)", n: r.a }, { v: r.chart.b, c: "var(--amber)", n: r.b }]} />
          </Panel>
        ) : null}
        <Panel title="Z-score spreada (izvan uzorka)" sub={r.rule}>
          <LineChart series={[{ v: r.spread_tail, c: "var(--green)", n: "z" }]} bands={[2, -2, 0]} />
        </Panel>
      </div>
      <Panel title="Što to znači">
        <ol className="small" style={{ margin: 0, paddingLeft: 18 }}>{r.explain.map((x) => <li key={x} style={{ marginBottom: 4 }}>{x}</li>)}</ol>
        <div className="dim small" style={{ marginTop: 8 }}>
          Trening (prvih 70 %): {r.train.n} tradeova, {pct(r.train.total_pct, 1)}. Troškovi po nozi: {r.costs_pct.map((c) => `${c.toFixed(2)} %`).join(" / ")}.
          „Isplativo“ znači samo da je par prošao unaprijed zapisane kriterije na prošlim podacima, a ne da će zaraditi.
        </div>
      </Panel>
    </>
  );
}

function LineChart({ series, bands = [] }: { series: { v: number[]; c: string; n: string }[]; bands?: number[] }) {
  const W = 600, H = 200, P = 28;
  const all = [...series.flatMap((s) => s.v), ...bands].filter((x) => Number.isFinite(x));
  if (!all.length) return <div className="nodata">nema podataka</div>;
  const lo = Math.min(...all), hi = Math.max(...all);
  const n = Math.max(...series.map((s) => s.v.length));
  const x = (i: number) => P + (i / Math.max(n - 1, 1)) * (W - 2 * P);
  const y = (v: number) => H - P - ((v - lo) / (hi - lo || 1)) * (H - 2 * P);
  return (
    <svg viewBox={`0 0 ${W} ${H}`} style={{ width: "100%", height: "auto" }} role="img" aria-label={series.map((s) => s.n).join(", ")}>
      {bands.map((b) => <line key={b} x1={P} x2={W - P} y1={y(b)} y2={y(b)} stroke={b === 0 ? "var(--dim)" : "var(--red)"} strokeDasharray="4 4" strokeWidth={1} />)}
      {bands.map((b) => <text key={`t${b}`} x={W - P + 2} y={y(b) + 3} fontSize={9} fill="var(--dim)">{b}</text>)}
      <text x={2} y={P} fontSize={9} fill="var(--dim)">{hi.toFixed(1)}</text>
      <text x={2} y={H - P} fontSize={9} fill="var(--dim)">{lo.toFixed(1)}</text>
      {series.map((s) => (
        <polyline key={s.n} fill="none" stroke={s.c} strokeWidth={1.5} points={s.v.map((v, i) => `${x(i)},${y(v)}`).join(" ")} />
      ))}
      {series.length > 1 ? series.map((s, i) => <text key={`l${s.n}`} x={P + i * 90} y={12} fontSize={10} fill={s.c}>■ {s.n}</text>) : null}
    </svg>
  );
}

/* ------------------------------------------------------------------ investing */
function InvestPanel() {
  const [s, setS] = useState("SPY");
  const [q, setQ] = useState<string | null>(null);
  const { data, isFetching, error } = useQuery({ queryKey: ["hold", q], queryFn: () => api<HoldRes>(`/api/quant/holding/${q}`), enabled: !!q });
  const best = data?.horizons.find((h) => h.horizon === data.suggested);
  return (
    <div className="grid" style={{ gap: 16 }}>
      <Panel title="Koliko držati ulaganje i koliko je povijesno donosilo" sub="dionica, ETF, indeks, zlato, kripto ili FX iz kataloga">
        <form className="row wrap" style={{ gap: 8 }} onSubmit={(e) => { e.preventDefault(); setQ(s.trim().toUpperCase()); }}>
          <input value={s} onChange={(e) => setS(e.target.value.toUpperCase())} style={{ width: 140 }} aria-label="Simbol" />
          <button className="btn primary" disabled={isFetching}>{isFetching ? "Računam…" : "Izračunaj"}</button>
          {["SPY", "QQQ", "AAPL", "GLD", "BTCUSDT", "ETHUSDT"].map((x) => <button type="button" key={x} className="btn ghost mono" onClick={() => { setS(x); setQ(x); }}>{x}</button>)}
        </form>
        {error ? <div className="down small" style={{ marginTop: 8 }}>{error instanceof ApiError ? error.message : "Greška"}</div> : null}
      </Panel>
      {data && !data.ok ? <div className="nodata">{data.error}</div> : null}
      {data && data.ok ? (
        <Panel title={`${data.symbol} · povijest ${data.from} → ${data.to} (${data.years} god.)`} right={data.demo ? <span className="tag demo">DEMO</span> : <span className="dim small">{data.source}</span>}>
          {best ? (
            <div style={{ marginBottom: 12 }}>
              <div className="eyebrow">PROCJENA IZ POVIJESTI (NIJE OBEĆANJE)</div>
              <div>
                Najbolji omjer povrata i rizika imalo je držanje <b>{best.horizon}</b>: medijan <b className="up">{pct(best.median_pct, 1)}</b>,
                u 10 % najgorih razdoblja {pct(best.p10_pct, 1)}, u 10 % najboljih {pct(best.p90_pct, 1)}; pozitivno u {Math.round((best.positive ?? 0) * 100)} % razdoblja.
              </div>
            </div>
          ) : (
            <div className="small" style={{ marginBottom: 12 }}>Nijedno razdoblje držanja nije povijesno bilo pozitivno u barem 60 % slučajeva s pozitivnim medijanom. Ne postoji „sigurno“ trajanje držanja.</div>
          )}
          <table className="t">
            <thead><tr><th>Držanje</th><th>Medijan</th><th>Loših 10 %</th><th>Dobrih 10 %</th><th>Pozitivno</th><th>Neovisnih razdoblja</th></tr></thead>
            <tbody>
              {data.horizons.map((h) => (
                <tr key={h.horizon} style={h.horizon === data.suggested ? { background: "var(--green-soft)" } : undefined}>
                  <td>{h.horizon}</td>
                  {h.n_indep ? (
                    <>
                      <td className="n">{pct(h.median_pct, 1)}</td><td className="n down">{pct(h.p10_pct, 1)}</td><td className="n up">{pct(h.p90_pct, 1)}</td>
                      <td className="n">{Math.round((h.positive ?? 0) * 100)} %</td><td className="n">{h.n_indep}{h.n_indep < 4 ? " (premalo)" : ""}</td>
                    </>
                  ) : <td colSpan={5} className="dim">nema podataka (prekratka povijest)</td>}
                </tr>
              ))}
            </tbody>
          </table>
          <div className="dim small" style={{ marginTop: 8 }}>
            Povijesni povrati kupi-i-drži za svako razdoblje (preklapajući prozori). Prošlost ne jamči budućnost; malo neovisnih razdoblja znači veliku nesigurnost.
            Za parove je procjena držanja poluvrijeme spreada (kartica Isplativost parova).
          </div>
        </Panel>
      ) : null}
    </div>
  );
}

/* ------------------------------------------------------------------ footprint */
function FlowPanel() {
  const [sym, setSym] = useState("ETHUSDT");
  const [mins, setMins] = useState(30);
  const [bar, setBar] = useState(5);
  const { data, isFetching, refetch } = useQuery({
    queryKey: ["fp", sym, mins, bar], queryFn: () => api<FRes>(`/api/quant/footprint/${sym}?minutes=${mins}&bar=${bar}`), refetchInterval: 60_000,
  });
  return (
    <div className="grid" style={{ gap: 16 }}>
      <Panel title="Footprint i order flow (uživo, Binance)" sub="svaki trade: tko je agresor (kupac diže ask, prodavač udara bid)"
        right={<button className="btn ghost" onClick={() => refetch()} disabled={isFetching}>{isFetching ? "…" : "Osvježi"}</button>}>
        <div className="row wrap" style={{ gap: 8 }}>
          <select style={{ width: "auto" }} value={sym} onChange={(e) => setSym(e.target.value)} aria-label="Instrument">
            {["ETHUSDT", "BTCUSDT", "SOLUSDT", "PAXGUSDT", "XRPUSDT", "EURUSD"].map((s) => <option key={s}>{s}</option>)}
          </select>
          <select style={{ width: "auto" }} value={mins} onChange={(e) => setMins(Number(e.target.value))} aria-label="Razdoblje">{[15, 30, 60, 120].map((m) => <option key={m} value={m}>{m} min</option>)}</select>
          <select style={{ width: "auto" }} value={bar} onChange={(e) => setBar(Number(e.target.value))} aria-label="Svijeća">{[1, 5, 15].map((m) => <option key={m} value={m}>svijeća {m} min</option>)}</select>
          {data?.ok ? <span className="dim small">{data.trades.toLocaleString("hr-HR")} tradeova · pokriveno {data.minutes_covered} min · korak cijene {data.tick}</span> : null}
        </div>
      </Panel>
      {data && !data.ok ? <div className="nodata">{data.error}</div> : null}
      {data?.ok && data.bars.length ? <Footprint d={data} /> : data?.ok ? <div className="nodata">nema tradeova u razdoblju</div> : null}
      <Panel title="Kako čitati">
        <ul className="small" style={{ margin: 0, paddingLeft: 18 }}>
          <li><b>Ćelija „bid × ask“</b>: lijevo volumen prodavača koji su udarili bid, desno kupaca koji su podigli ask na toj cijeni.</li>
          <li><b>Delta</b> = ask − bid u svijeći (zeleno kupci agresivniji, crveno prodavači). <b>CVD</b> je zbroj delti; divergencija cijene i CVD-a znači da novi high nije potvrđen agresivnom kupnjom.</li>
          <li><b>Neravnoteža</b> (obrub): ask je ≥ 3 × bid jednu razinu niže (kupci) ili bid ≥ 3 × ask razinu više (prodavači). Niz neravnoteža = „stacked imbalance“.</li>
          <li><b>POC</b> je cijena s najviše volumena; <b>VAH/VAL</b> omeđuju 70 % volumena (value area).</li>
          <li>Apsorpcija: velika delta, a cijena stoji (netko pasivno upija). Lab je ovo testirao na 6 godina M5 podataka (kartica Rezultati laba).</li>
          <li>FX nema centralnu burzu, a naši izvori nemaju volumen po tradeu. Zato za EURUSD stoji „nema podataka“ (brokerski tick volumen nije pravi order flow).</li>
        </ul>
      </Panel>
    </div>
  );
}

function Footprint({ d }: { d: FRes }) {
  const bars = d.bars;
  const prices = bars.flatMap((b) => b.rows.map((r) => r.price));
  const hi = Math.max(...prices), lo = Math.min(...prices);
  const levels = Math.round((hi - lo) / d.tick) + 1;
  const RH = 15, CW = 118, PW = 90, TOP = 24, LEFT = 64;
  const H = TOP + levels * RH + 90, W = LEFT + bars.length * CW + PW + 10;
  const y = (p: number) => TOP + Math.round((hi - p) / d.tick) * RH;
  const maxCell = Math.max(...bars.flatMap((b) => b.rows.map((r) => Math.max(r.bid, r.ask))), 1e-9);
  const pv = d.profile.levels ?? [];
  const maxPv = Math.max(...pv.map((l) => l.volume), 1e-9);
  const cv = bars.map((b) => b.cvd), cmin = Math.min(...cv, 0), cmax = Math.max(...cv, 0);
  const cy = (v: number) => TOP + levels * RH + 70 - ((v - cmin) / (cmax - cmin || 1)) * 50;
  const ticks = levels > 30 ? Math.ceil(levels / 30) : 1;
  return (
    <section className="panel" style={{ overflowX: "auto" }}>
      <svg width={W} height={H} style={{ display: "block", fontFamily: "var(--mono)" }} role="img" aria-label={`Footprint ${d.symbol}`}>
        {Array.from({ length: levels }, (_, i) => hi - i * d.tick).map((p, i) => (i % ticks === 0 ? <text key={p} x={4} y={y(p) + 11} fontSize={9} fill="var(--dim)">{p.toFixed(d.tick < 1 ? 2 : 0)}</text> : null))}
        {[["VAH", d.profile.vah], ["VAL", d.profile.val], ["POC", d.profile.poc]].map(([n, p]) => (
          <g key={n as string}><line x1={LEFT} x2={W - PW} y1={y(p as number) + RH / 2} y2={y(p as number) + RH / 2} stroke={n === "POC" ? "var(--amber)" : "var(--blue)"} strokeDasharray="3 3" strokeWidth={0.8} />
            <text x={W - PW + 4} y={y(p as number) + 11} fontSize={9} fill={n === "POC" ? "var(--amber)" : "var(--blue)"}>{n}</text></g>
        ))}
        {bars.map((b, j) => {
          const x0 = LEFT + j * CW;
          return (
            <g key={b.t}>
              <text x={x0 + 4} y={14} fontSize={9} fill="var(--dim)">{new Date(b.t * 1000).toLocaleTimeString("hr-HR", { hour: "2-digit", minute: "2-digit" })}</text>
              <line x1={x0 + CW - 6} x2={x0 + CW - 6} y1={y(b.h)} y2={y(b.l) + RH} stroke="var(--dim)" />
              <rect x={x0 + CW - 9} width={6} y={y(Math.max(b.o, b.c))} height={Math.max(Math.abs(y(b.o) - y(b.c)), 2) + RH} fill={b.c >= b.o ? "var(--green)" : "var(--red)"} />
              {b.rows.map((r) => {
                const net = r.ask - r.bid;
                const a = Math.min(Math.abs(net) / maxCell, 1) * 0.55 + 0.05;
                return (
                  <g key={r.price}>
                    <rect x={x0 + 2} y={y(r.price) + 1} width={CW - 14} height={RH - 2} rx={2}
                      fill={net >= 0 ? `rgba(110,231,160,${a})` : `rgba(251,113,133,${a})`}
                      stroke={r.buy_imb ? "var(--green)" : r.sell_imb ? "var(--red)" : r.price === b.poc ? "var(--amber)" : "none"} strokeWidth={r.buy_imb || r.sell_imb || r.price === b.poc ? 1.2 : 0} />
                    <text x={x0 + 6} y={y(r.price) + 11} fontSize={9} fill="var(--text)">{fmtQ(r.bid)}</text>
                    <text x={x0 + CW - 16} y={y(r.price) + 11} fontSize={9} fill="var(--text)" textAnchor="end">{fmtQ(r.ask)}</text>
                  </g>
                );
              })}
              <text x={x0 + 4} y={TOP + levels * RH + 14} fontSize={10} fill={b.delta >= 0 ? "var(--green)" : "var(--red)"}>Δ {b.delta >= 0 ? "+" : "−"}{fmtQ(Math.abs(b.delta))}</text>
            </g>
          );
        })}
        {pv.map((l) => <rect key={l.price} x={W - PW + 28} y={y(l.price) + 2} height={RH - 4} width={(l.volume / maxPv) * (PW - 34)} fill={l.price === d.profile.poc ? "var(--amber)" : "var(--blue)"} opacity={0.6} />)}
        <text x={4} y={TOP + levels * RH + 14} fontSize={9} fill="var(--dim)">delta</text>
        <text x={4} y={TOP + levels * RH + 50} fontSize={9} fill="var(--dim)">CVD</text>
        <polyline fill="none" stroke="var(--amber)" strokeWidth={1.5} points={bars.map((b, j) => `${LEFT + j * CW + CW / 2},${cy(b.cvd)}`).join(" ")} />
        <line x1={LEFT} x2={W - PW} y1={cy(0)} y2={cy(0)} stroke="var(--border-2)" />
      </svg>
    </section>
  );
}

/* ------------------------------------------------------------------ lab */
interface LabRep {
  ok: boolean; error?: string; generated_at: string;
  pairs: { fx: PairGroup; crypto: PairGroup; passed_fdr: string[]; random_walk: { pairs: number; false_coint_share: number; false_pass_share: number } };
  single: Record<string, { from: string; vr: { q: number; vr: number | null; z?: number; p?: number }[]; mean_reversion: { ok: boolean; passed?: boolean; oos?: { n: number; total_pct: number; mean_pct: number; p_fdr?: number } }; ts_momentum: { ok: boolean; oos?: { long_short: { cagr_pct: number; sharpe: number }; buy_hold: { cagr_pct: number; sharpe: number } } } }>;
  xs_momentum: { assets: number; train: XS; oos: XS };
  rv: Record<string, { annual_vol_pct_by_sampling: Record<string, number>; har: { ok: boolean; oos_r2?: number; mse_ratio_vs_naive?: number }; recent_rv30_pct: number }>;
  hawkes: Record<string, { ok: boolean; n: number; branching?: number; decay_hours?: number; oos_ll_gain_per_event?: number }>;
  orderflow: { rules: Record<string, Record<string, { n: number; mean_pct: number | null; gross_pct: number | null; win: number | null }>>; verdicts: Record<string, boolean>; note: string };
  dsr: { ok: boolean; best: string; n: number; sr_per_trade: number; dsr: { dsr: number | null; sr0: number }; kelly_naive: number; assumption: string };
}
interface PairGroup { n: number; coint_train: number; passed: number; top: { pair: string; verdict: string; eg_p: string; eg_oos_p: string; half_life: number | null; oos: TradeStats; p_fdr: number; suspicious: boolean; warnings: string[] }[] }
interface XS { periods: number; mean_pct: number | null; sharpe: number; p: number; market_mean_pct: number | null }

function LabPanel() {
  const { data, isLoading } = useQuery({ queryKey: ["quant-lab"], queryFn: () => api<LabRep>("/api/quant") });
  if (isLoading) return <div className="nodata">Učitavam…</div>;
  if (!data?.ok) return <div className="nodata">{data?.error ?? "nema podataka"}</div>;
  const of = data.orderflow;
  return (
    <div className="grid" style={{ gap: 16 }}>
      <Panel title="Sažetak (Krug 25)" sub={`izračunato ${new Date(data.generated_at).toLocaleString("hr-HR")}`}>
        <ul className="small" style={{ margin: 0, paddingLeft: 18 }}>
          <li>Parovi: FX {data.pairs.fx.coint_train}/{data.pairs.fx.n} kointegrirano na treningu, {data.pairs.fx.passed} prolazi pravilo para; kripto {data.pairs.crypto.coint_train}/{data.pairs.crypto.n}, {data.pairs.crypto.passed} prolazi. <b>Nakon BH-FDR korekcije: {data.pairs.passed_fdr.length ? data.pairs.passed_fdr.join(", ") : "nijedan"}.</b> Kontrola na slučajnom hodu: {Math.round(data.pairs.random_walk.false_coint_share * 100)} % lažnih kointegracija, {Math.round(data.pairs.random_walk.false_pass_share * 100)} % lažnih prolaza.</li>
          <li>Order flow (delta, apsorpcija, CVD divergencija): {Object.entries(of.verdicts).map(([k, v]) => `${k} ${v ? "PROLAZI" : "ne prolazi"}`).join(", ")}.</li>
          <li>Deflated Sharpe najbolje od 2110 testiranih strategija: {data.dsr.ok ? `${data.dsr.dsr.dsr} (treba ≥ 0,95)` : "—"} → Kelly nakon deflacije: 0 (ne ulaže se).</li>
          <li>Hawkes: veliki skokovi se grupiraju (omjer grananja {Object.values(data.hawkes).map((h) => h.branching).join(" / ")}): nakon šoka je veća vjerojatnost novog šoka. To je korisno za rizik, ali nije smjer.</li>
        </ul>
      </Panel>
      <div className="grid" style={{ gridTemplateColumns: "repeat(auto-fit, minmax(340px, 1fr))" }}>
        {(["fx", "crypto"] as const).map((g) => (
          <Panel key={g} title={`Najbolji parovi · ${g === "fx" ? "FX (FRED dnevno)" : "kripto (Binance dnevno)"}`}>
            <table className="t"><thead><tr><th>Par</th><th>EG trening</th><th>EG OOS</th><th>t½</th><th>OOS</th><th>FDR p</th></tr></thead>
              <tbody>{data.pairs[g].top.slice(0, 8).map((r) => (
                <tr key={r.pair} title={r.warnings.join(" · ")}>
                  <td>{r.pair} {r.verdict.startsWith("ISPLATIVO") ? <span className="tag amber">pravilo</span> : null}{r.suspicious ? <span className="tag red">sumnja</span> : null}</td>
                  <td className="n">{r.eg_p}</td><td className="n">{r.eg_oos_p}</td><td className="n">{r.half_life ?? "∞"}</td>
                  <td className="n">{r.oos.n} · {pct(r.oos.total_pct, 1)}</td><td className="n">{r.p_fdr.toFixed(2)}</td>
                </tr>))}
              </tbody></table>
          </Panel>
        ))}
      </div>
      <Panel title="Jedan instrument: omjer varijance, mean reversion i momentum" sub="VR < 1 = povrat na sredinu, > 1 = trend (Lo-MacKinlay; |z| > 1,96 značajno)">
        <div style={{ overflowX: "auto" }}>
          <table className="t"><thead><tr><th>Instrument</th><th>VR(2)</th><th>VR(5)</th><th>VR(10)</th><th>MR z±2 OOS</th><th>FDR p</th><th>Momentum 12-1 OOS</th><th>Kupi i drži OOS</th></tr></thead>
            <tbody>{Object.entries(data.single).map(([k, v]) => (
              <tr key={k}>
                <td>{k}</td>
                {v.vr.map((x) => <td key={x.q} className="n" style={{ color: x.z !== undefined && Math.abs(x.z) > 1.96 ? "var(--amber)" : undefined }}>{x.vr ?? "—"}{x.z !== undefined ? ` (z ${x.z})` : ""}</td>)}
                <td className="n">{v.mean_reversion.oos ? `${v.mean_reversion.oos.n} · ${pct(v.mean_reversion.oos.total_pct, 1)}` : "—"}</td>
                <td className="n">{v.mean_reversion.oos?.p_fdr?.toFixed(2) ?? "—"}</td>
                <td className="n">{v.ts_momentum.oos ? `${pct(v.ts_momentum.oos.long_short.cagr_pct, 1)}/god · SR ${v.ts_momentum.oos.long_short.sharpe}` : "—"}</td>
                <td className="n">{v.ts_momentum.oos ? `${pct(v.ts_momentum.oos.buy_hold.cagr_pct, 1)}/god` : "—"}</td>
              </tr>))}
            </tbody></table>
        </div>
        <div className="dim small" style={{ marginTop: 6 }}>
          Presječni momentum (kripto, {data.xs_momentum.assets} valuta, 126 dana, top/bottom 20 %, tjedno): trening Ø {pct(data.xs_momentum.train.mean_pct, 2)}/tjedan (SR {data.xs_momentum.train.sharpe}),
          izvan uzorka Ø {pct(data.xs_momentum.oos.mean_pct, 2)} (SR {data.xs_momentum.oos.sharpe}, p {data.xs_momentum.oos.p}).
        </div>
      </Panel>
      <div className="grid" style={{ gridTemplateColumns: "repeat(auto-fit, minmax(320px, 1fr))" }}>
        <Panel title="Realizirana volatilnost" sub="godišnja, ovisno o frekvenciji uzorkovanja; HAR-RV prognoza">
          <table className="t"><tbody>{Object.entries(data.rv).map(([k, v]) => (
            <tr key={k}><td>{k}</td><td className="small">{Object.entries(v.annual_vol_pct_by_sampling).map(([f, x]) => `${f}: ${x} %`).join(" · ")}</td>
              <td className="n small">HAR OOS R² {v.har.oos_r2 ?? "—"} · greška {v.har.mse_ratio_vs_naive ? `${Math.round((1 - v.har.mse_ratio_vs_naive) * 100)} % manja od naivne` : "—"}</td></tr>))}
          </tbody></table>
        </Panel>
        <Panel title="Hawkes: grupiranje šokova (|5-min povrat| > 4σ)">
          <table className="t"><thead><tr><th></th><th>šokova</th><th>grananje n</th><th>poluživot</th><th>OOS dobit vs Poisson</th></tr></thead>
            <tbody>{Object.entries(data.hawkes).map(([k, h]) => (
              <tr key={k}><td>{k}</td><td className="n">{h.n}</td><td className="n">{h.branching ?? "—"}</td><td className="n">{h.decay_hours ? `${Math.round(h.decay_hours * 60)} min` : "—"}</td><td className="n">{h.oos_ll_gain_per_event ?? "—"}</td></tr>))}
            </tbody></table>
          <div className="dim small" style={{ marginTop: 6 }}>n = udio šokova koje je izazvao prethodni šok. Pozitivna OOS dobit znači da Hawkes opisuje grupiranje bolje od nasumičnog (Poisson).</div>
        </Panel>
      </div>
      <Panel title="Order flow pravila (BTC, ETH M5, 12 svijeća, trošak 0,18 %)" sub={of.note}>
        <div style={{ overflowX: "auto" }}>
          <table className="t"><thead><tr><th>Pravilo</th>{Object.keys(Object.values(of.rules)[0] ?? {}).map((c) => <th key={c}>{c}</th>)}</tr></thead>
            <tbody>{Object.entries(of.rules).map(([rule, cells]) => (
              <tr key={rule}><td>{rule}</td>{Object.entries(cells).map(([c, v]) => <td key={c} className="n small">{v.n} · neto {pct(v.mean_pct, 3)} · bruto {pct(v.gross_pct, 3)}</td>)}</tr>))}
            </tbody></table>
        </div>
      </Panel>
      {data.dsr.ok ? (
        <Panel title="Deflated Sharpe i Kelly: je li najbolja strategija laba samo sreća?">
          <div className="small">
            Najbolja od svih testiranih: <span className="mono">{data.dsr.best}</span> ({data.dsr.n} tradeova, Sharpe po tradeu {data.dsr.sr_per_trade}).
            Uz 2110 pokušaja očekivani najbolji Sharpe <b>čiste sreće</b> je {data.dsr.dsr.sr0}. DSR = {data.dsr.dsr.dsr}: vjerojatnost da je rub stvaran je ispod 95 %.
            Naivni Kelly bi rekao {Math.round(data.dsr.kelly_naive * 100)} % kapitala po tradeu; nakon deflacije rub nije dokazan, pa je <b>Kelly = 0</b>.
          </div>
          <div className="dim small" style={{ marginTop: 6 }}>{data.dsr.assumption}</div>
        </Panel>
      ) : null}
    </div>
  );
}

/* ------------------------------------------------------------------ theory */
const THEORY: [string, string, string][] = [
  ["Statistička arbitraža (parovi)", "Gatev, Goetzmann i Rouwenhorst 2006", "Dva povezana instrumenta: spread S = Y − βX, z = (S − μ)/σ. Kratko spread kad je z > 2, dugo kad je z < −2, izlaz na z = 0. Tržišno neutralno: zarada dolazi od konvergencije, a ne od smjera. Rub u dionicama 1962–2002 bio je oko 12 %/god; kasniji radovi pokazuju da je s vremenom jako oslabio."],
  ["Korelacija", "Pearson", "Mjeri koliko se dva instrumenta kreću zajedno (−1 do 1). Visoka korelacija ne znači kointegraciju ni isplativost; korelacija cijena u trendu je često lažna, pa gledamo korelaciju povrata."],
  ["Kointegracija i ADF", "Engle i Granger 1987; Dickey i Fuller 1979", "ADF regresija ΔS = α + βS₋₁ + Σγ ΔS₋ᵢ. H0: jedinični korijen (spread luta). Odbacujemo kad je statistika negativnija od kritične vrijednosti (za rezidual para −3,34 na 5 %, stroža od običnog ADF-a −2,86)."],
  ["Poluvrijeme (Ornstein-Uhlenbeck)", "", "dS = −θ(S − μ)dt + σdW. Iz ΔS = α + βS₋₁: t½ = −ln2/β. Kraće poluvrijeme znači više prilika i kraće držanje; služi i kao procjena trajanja trade-a."],
  ["Realizirana volatilnost", "Andersen, Bollerslev, Diebold i Labys 2003", "σ²_RV = Σ r², r = ln(Pₜ/Pₜ₋₁), godišnje × √252. Češće uzorkovanje daje precizniju mjeru, ali uvodi šum mikrostrukture. HAR-RV (Corsi 2009) prognozira sutrašnji RV iz dnevnog, tjednog i mjesečnog prosjeka."],
  ["Mean reversion", "Lo i MacKinlay 1988", "z = (P − SMA)/σ; omjer varijance VR(q) = Var(q-dnevni povrat)/(q·Var(dnevni)). VR < 1 znači povrat na sredinu. Testira se robusnim z* (heteroskedastičnost)."],
  ["Momentum", "Jegadeesh i Titman 1993", "Vremenski: predznak povrata zadnjih 12 mj. bez zadnjeg mjeseca. Presječni: kupi najbolje, prodaj najgore po prošlom povratu. Rizik: nagli preokreti (2009, 2020)."],
  ["Deflated Sharpe", "Bailey i López de Prado 2014", "Kad testiraš N strategija, najbolja izgleda dobro i bez ruba: E[max SR] ≈ σ_SR·Z⁻¹(1 − 1/N). DSR je vjerojatnost da je Sharpe iznad te granice; uzima u obzir i asimetriju i debele repove."],
  ["Kelly", "Kelly 1956", "f* = (bp − q)/b: optimalni udio kapitala uz poznat rub. S procijenjenim rubom praksa je pola Kellyja ili manje, a bez dokazanog ruba f* = 0."],
  ["Hawkes proces", "Hawkes 1971", "λ(t) = μ + Σ α e^{−β(t − tᵢ)}: svaki događaj privremeno povećava vjerojatnost sljedećeg. Omjer grananja n = α/β je udio događaja izazvanih prethodnima."],
  ["Footprint i order flow", "", "Volumen po cijeni podijeljen na agresivne kupce i prodavače; delta, CVD, POC, value area i neravnoteže. Za kriptu imamo pravi tok tradeova (Binance), a za FX ga u besplatnim izvorima nema."],
  ["Nije implementirano", "", "Gustoća vjerojatnosti iz opcija q(K) = e^{rT}∂²C/∂K² (nema besplatnog izvora opcijskih lanaca s dopuštenim uvjetima) i arbitraža Kalshi/Polymarket (predikcijska tržišta, geo-ograničenja, nisu ulaganje)."],
];

function TheoryPanel() {
  return (
    <div className="grid" style={{ gridTemplateColumns: "repeat(auto-fit, minmax(320px, 1fr))" }}>
      {THEORY.map(([t, src, txt]) => (
        <Panel key={t} title={t} sub={src || undefined}><div className="small">{txt}</div></Panel>
      ))}
    </div>
  );
}

/* compact block used on the investment screens */
export function HoldingEstimate({ symbol }: { symbol: string }) {
  const { data, isLoading } = useQuery({ queryKey: ["hold", symbol], queryFn: () => api<HoldRes>(`/api/quant/holding/${symbol}`), staleTime: 3_600_000 });
  if (isLoading) return <div className="dim small">Računam procjenu držanja…</div>;
  if (!data?.ok) return <div className="dim small">Procjena držanja: {data?.error ?? "nema podataka"}</div>;
  const best = data.horizons.find((h) => h.horizon === data.suggested);
  return (
    <div>
      <div className="eyebrow">Koliko držati (povijesno, nije obećanje){data.demo ? " · DEMO" : ""}</div>
      {best ? (
        <div className="small">
          Najbolji omjer povrata i rizika: <b>{best.horizon}</b>. Medijan <b className="up">{pct(best.median_pct, 1)}</b>, raspon 10–90 % od {pct(best.p10_pct, 1)} do {pct(best.p90_pct, 1)},
          pozitivno u {Math.round((best.positive ?? 0) * 100)} % razdoblja ({data.years} god. povijesti).
        </div>
      ) : <div className="small">Nijedno trajanje držanja povijesno nije bilo pouzdano pozitivno (≥ 60 % razdoblja).</div>}
      <div className="row wrap small dim" style={{ gap: 10, marginTop: 4 }}>
        {data.horizons.filter((h) => h.n_indep).map((h) => <span key={h.horizon} className="mono">{h.horizon}: {pct(h.median_pct, 1)}</span>)}
      </div>
    </div>
  );
}
