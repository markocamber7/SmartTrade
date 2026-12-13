import { useQuery } from "@tanstack/react-query";
import { HowToRead, Term } from "../components/Term";
import { useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { Spark, StatusBadge } from "../components/Shell";
import { StrategyDetail } from "../components/StrategyCatalog";
import { metrics, useHub, useHubSet, type HubItem } from "../lib/hub";
import { TradeChart, type TradeLike } from "../components/TradeChart";
import { api } from "../lib/api";
import { fmtPrice } from "../lib/format";

export interface BotTrade extends TradeLike {
  state: "signal" | "otvoren" | "zatvoren" | string;
  result?: number | null;
  unit?: string;
  note?: string;
}
interface Backtest {
  period?: string | null; win_pct?: number | null; rr?: number | null; expectancy?: number | null; unit: string;
  trades?: number | null; trades_per_year?: number | null; annual_pct?: number | null; monthly_pct?: number | null;
  positive_months_pct?: number | null; max_dd_pct?: number | null; years: Record<string, number>; curve: [string, number][]; note: string;
}
export interface Bot {
  key: string; name: string; group: string; category: string; tf: string; markets: string[]; round: string;
  evidence: string; tone: "green" | "amber" | "red" | string; rule: string; backtest: Backtest | null;
  status: string | null; message: string | null; open: number;
  paper: { since?: string | null; n: number; mean?: number | null; unit: string; win?: number | null; state?: string | null; text?: string | null };
  plans: { symbol: string; friday?: string; friday_close?: number; short_above?: number; long_below?: number }[];
  trades: BotTrade[];
}
interface BotsRes { bots: Bot[]; disclaimer: string }

const n = (v: number | null | undefined, d = 1, suf = "") => (v == null ? "—" : `${v.toLocaleString("hr-HR", { maximumFractionDigits: d, minimumFractionDigits: d })}${suf}`);
const ex = (b: Backtest) => (b.expectancy == null ? "—" : b.unit === "%" ? `${b.expectancy > 0 ? "+" : ""}${n(b.expectancy, 2, " %")}` : `${b.expectancy > 0 ? "+" : ""}${n(b.expectancy, 2, "R")}`);
const STATE: Record<string, string> = { signal: "signal", otvoren: "otvoren", zatvoren: "zatvoren", isteklo: "isteklo" };
const STAG: Record<string, string> = { signal: "blue", otvoren: "amber", zatvoren: "", isteklo: "" };
const when = (t?: number | null) => (t ? new Date(t * 1000).toLocaleString("hr-HR", { dateStyle: "short", timeStyle: "short" }) : "—");

/** Day N of the live (paper) test, counted from the paper start date; null when unknown. */
export function liveDay(since?: string | null): number | null {
  if (!since) return null;
  const t = Date.parse(since);
  return Number.isFinite(t) && t <= Date.now() ? Math.floor((Date.now() - t) / 86_400_000) + 1 : null;
}

function Equity({ curve }: { curve: [string, number][] }) {
  if (curve.length < 2) return <div className="nodata" style={{ height: 180 }}>nema krivulje kapitala za ovaj bot</div>;
  const W = 760, H = 190, P = 26;
  const v = curve.map((c) => c[1]);
  const lo = Math.min(0, ...v), hi = Math.max(...v), span = hi - lo || 1;
  const x = (i: number) => P + (i / (curve.length - 1)) * (W - P * 2);
  const y = (val: number) => H - P - ((val - lo) / span) * (H - P * 2);
  const line = curve.map((c, i) => `${x(i).toFixed(1)},${y(c[1]).toFixed(1)}`).join(" ");
  const area = `${x(0)},${y(lo)} ${line} ${x(curve.length - 1)},${y(lo)}`;
  const yearsIdx = curve.map((c, i) => [c[0], i] as const).filter(([m]) => m.endsWith("-01"));
  const every = Math.ceil(yearsIdx.length / 8) || 1;
  return (
    <svg viewBox={`0 0 ${W} ${H}`} width="100%" role="img" aria-label={`Krivulja kapitala, kraj ${v[v.length - 1].toFixed(1)} %`} style={{ display: "block" }}>
      <defs>
        <linearGradient id="eqg" x1="0" x2="0" y1="0" y2="1"><stop offset="0" stopColor="#6ee7a0" stopOpacity=".28" /><stop offset="1" stopColor="#6ee7a0" stopOpacity="0" /></linearGradient>
      </defs>
      {[0, 0.5, 1].map((k) => <line key={k} x1={P} x2={W - P} y1={P + k * (H - P * 2)} y2={P + k * (H - P * 2)} stroke="rgba(255,255,255,.06)" />)}
      <line x1={P} x2={W - P} y1={y(0)} y2={y(0)} stroke="rgba(255,255,255,.18)" strokeDasharray="3 4" />
      <polygon points={area} fill="url(#eqg)" />
      <polyline points={line} fill="none" stroke="#6ee7a0" strokeWidth={1.8} />
      {yearsIdx.filter((_, k) => k % every === 0).map(([m, i]) => <text key={m} x={x(i)} y={H - 6} fontSize={10} fill="#7d8796" textAnchor="middle">{m.slice(0, 4)}</text>)}
      <text x={W - P} y={y(v[v.length - 1]) - 8} fontSize={11} fill="#f5f7fa" textAnchor="end">{v[v.length - 1] > 0 ? "+" : ""}{v[v.length - 1].toFixed(1)} %</text>
    </svg>
  );
}

function Stats({ b }: { b: Bot }) {
  const bt = b.backtest;
  if (!bt) return <div className="nodata">nema izvješća o backtestu</div>;
  return (
    <div className="stats5" data-testid="bot-stats">
      <div><div className="l"><Term k="winrate">Winrate</Term></div><div className="v">{n(bt.win_pct, 1, " %")}</div><div className="s">{bt.trades ? `${bt.trades} trejdova` : ""}</div></div>
      <div><div className="l"><Term k="rr">Prosj. R:R</Term></div><div className="v">{bt.rr == null ? "—" : `1:${n(bt.rr, 2)}`}</div><div className="s">dobitak / gubitak</div></div>
      <div><div className="l"><Term k="ocekivanje">Očekivanje</Term></div><div className={`v ${(bt.expectancy ?? 0) >= 0 ? "up" : "down"}`}>{ex(bt)}</div><div className="s">po trejdu</div></div>
      <div><div className="l">Godišnje</div><div className={`v ${(bt.annual_pct ?? 0) >= 0 ? "up" : "down"}`}>{n(bt.annual_pct, 1, " %")}</div><div className="s">{bt.monthly_pct != null ? `${n(bt.monthly_pct, 2, " %")} mjesečno` : "nema podataka"}</div></div>
      <div><div className="l"><Term k="dd">Najveći pad</Term></div><div className="v down">{n(bt.max_dd_pct, 1, " %")}</div><div className="s">{bt.period ?? ""}</div></div>
    </div>
  );
}

function Years({ years }: { years: Record<string, number> }) {
  const ks = Object.keys(years).sort();
  if (!ks.length) return <div className="nodata">nema godišnjih rezultata</div>;
  const mx = Math.max(...ks.map((k) => Math.abs(years[k])), 1);
  return (
    <div className="years" role="list" aria-label="Rezultat po godinama">
      {ks.map((k) => (
        <div key={k} role="listitem" title={`${k}: ${years[k].toFixed(1)} %`} style={{ textAlign: "center" }}>
          <div style={{ height: 60, display: "flex", flexDirection: "column", justifyContent: years[k] >= 0 ? "flex-end" : "flex-start" }}>
            <div style={{ height: `${(Math.abs(years[k]) / mx) * 56 + 2}px`, background: years[k] >= 0 ? "var(--green)" : "var(--red)", opacity: 0.75, borderRadius: 3 }} />
          </div>
          <div className="dim" style={{ fontSize: 9 }}>{k.slice(2)}</div>
        </div>
      ))}
    </div>
  );
}

function Trades({ b }: { b: Bot }) {
  const [pick, setPick] = useState(0);
  const [st, setSt] = useState<"sve" | "aktivni" | "zatvoreni">("sve");
  const rows = b.trades.filter((t) => st === "sve" || (st === "aktivni" ? t.state !== "zatvoren" : t.state === "zatvoren"));
  const t = rows[Math.min(pick, rows.length - 1)];
  return (
    <>
      <div className="row wrap" style={{ gap: 8, marginBottom: 12 }}>
        <div className="seg">
          {(["sve", "aktivni", "zatvoreni"] as const).map((k) => <button key={k} className={st === k ? "on" : ""} onClick={() => { setSt(k); setPick(0); }}>{k}</button>)}
        </div>
        <span className="dim small">{b.trades.length} trejdova od početka papirnatog praćenja{b.paper.since ? ` (${b.paper.since})` : ""}</span>
      </div>
      {t ? (
        <div className="panel" style={{ padding: 12, marginBottom: 12 }}>
          <div className="row between wrap" style={{ gap: 8, marginBottom: 8 }}>
            <span><b>{t.symbol}</b> <span className={t.side === "long" ? "up" : "down"}>{t.side === "long" ? "▲ KUPNJA" : "▼ PRODAJA"}</span> <span className={`tag ${STAG[t.state] ?? ""}`}>{STATE[t.state] ?? t.state}</span></span>
            <span className="mono small">ulaz {fmtPrice(t.entry ?? null)} · SL {fmtPrice(t.sl ?? null)} · TP {fmtPrice(t.tp ?? null)}{t.exit != null ? ` · izlaz ${fmtPrice(t.exit)}` : ""}</span>
          </div>
          <TradeChart key={`${b.key}:${t.symbol}:${t.time}`} t={t} tf={b.tf} />
          {t.note ? <div className="why" style={{ marginTop: 10 }}>{t.note}</div> : null}
        </div>
      ) : null}
      {rows.length ? (
        <div className="qf-scroll">
          <table className="t">
            <thead><tr><th>Vrijeme</th><th>Tržište</th><th>Smjer</th><th>Stanje</th><th className="n">Ulaz</th><th className="n">SL</th><th className="n">TP</th><th className="n">Rezultat</th></tr></thead>
            <tbody>
              {rows.slice(0, 120).map((x, i) => (
                <tr key={`${x.symbol}:${x.time}:${i}`} onClick={() => setPick(i)} className={i === pick ? "sel" : ""} style={{ cursor: "pointer" }}>
                  <td className="mono small">{when(x.time)}</td>
                  <td>{x.symbol}</td>
                  <td className={x.side === "long" ? "up" : "down"}>{x.side === "long" ? "KUPNJA" : "PRODAJA"}</td>
                  <td><span className={`tag ${STAG[x.state] ?? ""}`}>{STATE[x.state] ?? x.state}</span></td>
                  <td className="n">{fmtPrice(x.entry ?? null)}</td>
                  <td className="n">{fmtPrice(x.sl ?? null)}</td>
                  <td className="n">{fmtPrice(x.tp ?? null)}</td>
                  <td className={`n ${(x.result ?? 0) >= 0 ? "up" : "down"}`}>{x.result == null ? "—" : `${x.result > 0 ? "+" : ""}${x.result.toFixed(2)}${x.unit === "%" ? " %" : "R"}`}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ) : (
        <div className="nodata">Bot još nema trejdova{b.message ? ` · ${b.message}` : ""}. Prvi se pojavljuje kad se ispune pravila na stvarnim podacima (DEMO se ne broji).</div>
      )}
    </>
  );
}

const TABS = [["pregled", "Pregled"], ["trejdovi", "Trejdovi i chart"], ["pravila", "Pravila"], ["izvjesce", "Backtest izvješće"]] as const;

function Detail({ b }: { b: Bot }) {
  const [sp, setSp] = useSearchParams();
  const tab = TABS.some(([k]) => k === sp.get("t")) ? (sp.get("t") as string) : "pregled";
  const setTab = (k: string) => { const q = new URLSearchParams(sp); q.set("t", k); setSp(q, { replace: true }); };
  const bt = b.backtest;
  return (
    <div className="panel" style={{ padding: 18, minWidth: 0 }}>
      <div className="row between wrap" style={{ gap: 10, alignItems: "flex-start" }}>
        <div style={{ minWidth: 0 }}>
          <div className="eyebrow">{b.group} · {b.tf} · krug {b.round}</div>
          <h2 style={{ margin: "4px 0 6px", fontSize: 24 }}>{b.name}</h2>
          <div className="pillrow">
            <StatusBadge status={b.evidence} day={liveDay(b.paper.since)} testId="bot-status" />
            {b.markets.map((m) => <span key={m} className="tag">{m}</span>)}
          </div>
        </div>
        <div style={{ textAlign: "right" }}>
          <div className="eyebrow">Papirno praćenje</div>
          <div className="mono" style={{ fontSize: 20 }}>{b.paper.n ? `${b.paper.mean != null && b.paper.mean > 0 ? "+" : ""}${n(b.paper.mean ?? null, 2, b.paper.unit === "%" ? " %" : "R")}` : "—"}</div>
          <div className="dim small">{b.paper.n} zatvorenih · {b.open} aktivnih{b.status ? ` · ${b.status}` : ""}</div>
        </div>
      </div>
      <div className="tabs" role="tablist" style={{ margin: "16px 0" }}>
        {TABS.map(([k, l]) => <button key={k} role="tab" aria-selected={tab === k} className={`tab ${tab === k ? "active" : ""}`} onClick={() => setTab(k)}>{l}</button>)}
      </div>
      {tab === "pregled" ? (
        <>
          <Stats b={b} />
          <div className="eyebrow" style={{ margin: "18px 0 6px" }}>Krivulja kapitala (backtest, % računa)</div>
          <Equity curve={bt?.curve ?? []} />
          {b.plans.length ? (
            <>
              <div className="eyebrow" style={{ margin: "16px 0 6px" }}>Plan za otvaranje tjedna</div>
              <div className="qf-scroll">
                <table className="t">
                  <thead><tr><th>Par</th><th>Petak</th><th className="n">Zatvaranje</th><th className="n">Prodaja iznad</th><th className="n">Kupnja ispod</th></tr></thead>
                  <tbody>{b.plans.map((p) => <tr key={p.symbol}><td>{p.symbol}</td><td className="mono small">{p.friday ?? "—"}</td><td className="n">{fmtPrice(p.friday_close ?? null)}</td><td className="n down">{fmtPrice(p.short_above ?? null)}</td><td className="n up">{fmtPrice(p.long_below ?? null)}</td></tr>)}</tbody>
                </table>
              </div>
            </>
          ) : null}
          {b.paper.text ? <div className="why" style={{ marginTop: 14 }}>{b.paper.text}</div> : null}
        </>
      ) : null}
      {tab === "trejdovi" ? <Trades b={b} /> : null}
      {tab === "pravila" ? (
        <>
          <div className="why" style={{ fontSize: 14, lineHeight: 1.6 }}>{b.rule}</div>
          <div className="dim small" style={{ marginTop: 12 }}>
            Bot samo prati pravila i šalje signal (push kategorija <span className="mono">{b.category}</span>). Ne otvara naloge. Uključi ili isključi njegove signale u <Link to="/signali?v=izvori">Signali → Odaberi strategije</Link>.
          </div>
        </>
      ) : null}
      {tab === "izvjesce" ? (
        bt ? (
          <>
            <Stats b={b} />
            <table className="t" style={{ marginTop: 14 }}>
              <tbody>
                <tr><td>Razdoblje</td><td className="n">{bt.period ?? "—"}</td></tr>
                <tr><td>Trejdova (godišnje)</td><td className="n">{bt.trades ?? "—"} ({n(bt.trades_per_year, 0)})</td></tr>
                <tr><td>Pozitivnih mjeseci</td><td className="n">{n(bt.positive_months_pct, 1, " %")}</td></tr>
                <tr><td>Prosječno mjesečno</td><td className="n">{n(bt.monthly_pct, 2, " %")}</td></tr>
              </tbody>
            </table>
            <div className="eyebrow" style={{ margin: "16px 0 6px" }}>Po godinama (% računa)</div>
            <Years years={bt.years} />
            <div className="why" style={{ marginTop: 14 }}>{bt.note}</div>
            <div className="dim small" style={{ marginTop: 8 }}>Kriteriji su unaprijed zapisani u docs/EXPERIMENTS.md. Detalji svih rundi: <Link to="/tocnost">Točnost</Link> · <Link to="/moje-strategije">Moje strategije</Link>.</div>
          </>
        ) : <div className="nodata">nema izvješća o backtestu</div>
      ) : null}
    </div>
  );
}

function BotControls({ x }: { x: HubItem }) {
  const set = useHubSet();
  return (
    <div className="panel" style={{ padding: "12px 16px", marginBottom: 12 }} data-testid="bot-controls">
      <div className="row wrap" style={{ gap: 12 }}>
        <div className="seg" role="radiogroup" aria-label="Način rada">
          <button role="radio" aria-checked={x.mode === "paper"} className={x.mode === "paper" ? "on" : ""} onClick={() => set.mutate({ key: x.key, mode: "paper" })}>Ulazi u trejd (papirno)</button>
          <button role="radio" aria-checked={x.mode === "signal"} className={x.mode === "signal" ? "on" : ""} onClick={() => set.mutate({ key: x.key, mode: "signal" })}>Samo šalje signal</button>
        </div>
        <label className="row" style={{ gap: 6, cursor: "pointer" }}>
          <input type="checkbox" className="toggle" checked={x.push} aria-label="Push signali" onChange={(e) => set.mutate({ key: x.key, push: e.target.checked })} />
          <span className="small">Push</span>
        </label>
        <label className="row" style={{ gap: 6, cursor: "pointer" }}>
          <input type="checkbox" className="toggle" checked={x.smt} aria-label="SMT provjera" onChange={(e) => set.mutate({ key: x.key, smt: e.target.checked })} />
          <span className="small">SMT provjera</span>
        </label>
        <span className="grow" />
        <button className="btn sm" onClick={() => set.mutate({ key: x.key, in_bot: false })}>Ukloni iz bota</button>
      </div>
      <div className="dim small" style={{ marginTop: 8 }}>
        {x.mode === "paper"
          ? "Bot sam ulazi u trejd na papiru: na signal otvori papirni trejd, prati ga do SL-a ili TP-a i zapiše rezultat. Pravi nalozi su zaključani dok forward test ne prođe."
          : "Bot samo šalje signal; trejd biraš ti (u Signalima označiš jesi li ga uzeo)."}
      </div>
    </div>
  );
}

function AddStrategy({ items, onDone }: { items: HubItem[]; onDone: (key: string) => void }) {
  const set = useHubSet();
  const [q, setQ] = useState("");
  const rows = items.filter((x) => !x.in_bot && x.name.toLowerCase().includes(q.trim().toLowerCase()));
  return (
    <div className="panel" style={{ padding: 16, marginBottom: 14 }} data-testid="bot-add">
      <div className="row wrap" style={{ gap: 8, marginBottom: 10 }}>
        <b>Dodaj strategiju u Trading Bot</b>
        <input className="input" placeholder="Traži…" aria-label="Traži strategiju za bot" value={q} onChange={(e) => setQ(e.target.value)} style={{ flex: "1 1 200px", width: "auto" }} />
        <Link className="btn sm" to="/backtesting">+ Napravi svoju strategiju</Link>
      </div>
      <div style={{ maxHeight: 320, overflowY: "auto" }}>
        {rows.map((x) => (
          <div key={x.key} className="srow" style={{ cursor: "default" }}>
            <span style={{ minWidth: 0 }}><b>{x.name}</b> <span className={`tag ${x.tone}`}>{x.status}</span><div className="dim small">{x.group}{x.tf ? ` · ${x.tf}` : ""}{x.markets.length ? ` · ${x.markets.slice(0, 5).join(", ")}` : ""}</div></span>
            <span className="row" style={{ gap: 6 }}>
              <button className="btn sm" onClick={() => { set.mutate({ key: x.key, in_bot: true, mode: "signal" }); onDone(x.key); }}>Šalje signale</button>
              <button className="btn primary sm" onClick={() => { set.mutate({ key: x.key, in_bot: true, mode: "paper" }); onDone(x.key); }}>Ulazi u trejd</button>
            </span>
          </div>
        ))}
        {!rows.length ? <div className="nodata">Sve strategije su već u botu ili ništa ne odgovara pretrazi.</div> : null}
      </div>
    </div>
  );
}

export default function TradingBot() {
  const { data, error } = useQuery({ queryKey: ["bots"], queryFn: () => api<BotsRes>("/api/bots"), refetchInterval: 120_000 });
  const { data: hub, isLoading, error: hubErr } = useHub();
  const [sp, setSp] = useSearchParams();
  const [adding, setAdding] = useState(false);
  const items = hub?.items ?? [];
  const mine = items.filter((x) => x.in_bot);
  const want = sp.get("s") ?? sp.get("b");
  const sel = mine.find((x) => x.key === want) ?? mine[0];
  const botOf = (x: HubItem) => data?.bots.find((b) => b.key === x.key);
  const pick = (k: string) => { const q = new URLSearchParams(sp); q.set("s", k); q.delete("b"); setSp(q, { replace: true }); };
  const group = (title: string, xs: HubItem[]) => (
    <>
      <div className="eyebrow" style={{ margin: "8px 4px 4px" }}>{title} · {xs.length}</div>
      {xs.map((x) => {
        const b = botOf(x);
        const curve = b?.backtest?.curve ?? [];
        const m = metrics(x);
        return (
          <button key={x.key} role="option" aria-selected={x.key === sel?.key} className={`bitem ${x.key === sel?.key ? "sel" : ""}`} onClick={() => pick(x.key)}>
            <span className="nm">{x.name}{x.live.open ? <span className="tag blue" style={{ marginLeft: 6 }}>{x.live.open}</span> : null}</span>
            <span className="mt">{x.group}{x.tf ? ` · ${x.tf}` : ""}</span>
            {curve.length > 1 ? <Spark values={curve.map((c) => c[1])} w={90} h={22} color={x.tone === "green" ? "var(--green)" : "var(--amber)"} /> : <span />}
            <span className={`vl ${(m.profit ?? 0) >= 0 ? "up" : "down"}`}>
              {b?.backtest?.annual_pct != null ? `${n(b.backtest.annual_pct, 1)} %/g` : m.win != null ? `${n(m.win, 0)} %` : "—"}
            </span>
          </button>
        );
      })}
      {!xs.length ? <div className="dim small" style={{ padding: "4px 8px" }}>nijedna</div> : null}
    </>
  );
  return (
    <>
      <div className="page-head">
        <div>
          <div className="eyebrow">STRATEGIJE · TRADING BOT</div>
          <h1>Trading Bot</h1>
          <div className="dim" style={{ maxWidth: 680 }}>Biraš koje strategije ulaze u trejd (papirno: bot sam vodi trejd do SL-a ili TP-a) i koje ti samo šalju signale. Možeš dodati svoju ili bilo koju drugu strategiju iz ponude. Pravi nalozi su zaključani.</div>
        </div>
        <button className="btn primary" onClick={() => setAdding(!adding)}>{adding ? "Zatvori" : "+ Dodaj strategiju"}</button>
      </div>
      <HowToRead id="bot">
        <ul>
          <li>Lijevo su strategije u botu. <b>Ulaze u trejd</b> znači da bot sam prati <Term k="papirno">papirni trejd</Term> do <Term k="sl">stop lossa</Term> ili <Term k="tp">cilja</Term> i zapiše rezultat. <b>Šalju signale</b> znači da ti samo dobiješ obavijest, a ti odlučuješ.</li>
          <li>Kod svake strategije su rezultati <Term k="backtest">backtesta</Term>: <Term k="winrate">winrate</Term>, <Term k="rr">R:R</Term>, <Term k="ocekivanje">očekivanje</Term> i <Term k="dd">najveći pad</Term>. Važnije od winratea je da je očekivanje iznad 0.</li>
          <li>Status piše jednom, kod naziva strategije: <b>Backtest</b> (prošla povijesni test), <Term k="livetest">Live test · dan N</Term> (prati se na novim podacima) i <Term k="potvrdeno">Potvrđeno</Term> (prošla i <Term k="forward">forward test</Term>). Pravi nalozi su zaključani.</li>
        </ul>
      </HowToRead>
      {adding ? <AddStrategy items={items} onDone={(k) => { setAdding(false); pick(k); }} /> : null}
      {error || hubErr ? <div className="nodata">nema podataka: {((error || hubErr) as Error).message}</div> : null}
      {isLoading ? <div className="nodata">Učitavanje…</div> : null}
      {hub && !mine.length ? <div className="nodata">U botu nema strategija. Klikni „+ Dodaj strategiju”.</div> : null}
      {sel ? (
        <div className="split">
          <div className="blist" role="listbox" aria-label="Botovi">
            {group("Ulaze u trejd (papirno)", mine.filter((x) => x.mode === "paper"))}
            {group("Šalju signale", mine.filter((x) => x.mode === "signal"))}
          </div>
          <div style={{ minWidth: 0 }}>
            <BotControls x={sel} />
            {botOf(sel) ? <Detail key={sel.key} b={botOf(sel)!} /> : <div className="panel" style={{ padding: 18 }}><StrategyDetail key={sel.key} x={sel} compact /></div>}
          </div>
        </div>
      ) : null}
      <div className="dim small" style={{ marginTop: 14 }}>{data?.disclaimer ?? "Informativno, nije financijski savjet."} Prošli rezultati ne jamče buduće.</div>
    </>
  );
}
