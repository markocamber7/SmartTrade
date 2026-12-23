import { useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { DecisionCell, DisciplinePanel, type Decision } from "../components/Discipline";
import { Orb } from "../components/Orb";
import { Presjek } from "../components/Presjek";
import { UpcomingEvents } from "../components/Upcoming";
import { DemoTag, MiniCandles, PageHead, Panel, StatusBadge } from "../components/Shell";
import { api } from "../lib/api";
import { hhmm, int, pct, type Overview as OV } from "../lib/desk";
import { fmtPrice, fmtPct } from "../lib/format";

interface Live { status: string; is_demo: boolean; candles: { time: number; open: number; high: number; low: number; close: number }[]; phase?: string }

const PHASE: Record<string, string> = { zone_touched: "zona dodirnuta", trigger: "sweep / okidač", order_ready: "nalog spreman", filled: "u tradeu" };

interface Strat {
  id: number; name: string; status: string; symbols: string[]; tf?: string; backtest_status: string; oos: { n: number; mean_r: number | null; p: number } | null; oos_pass: boolean | null;
  forward: { closed: number; mean_r: number | null; p: number; criteria_met: boolean };
}
interface Sig { id: number; decision: Decision | null; strategy: string; strategy_id: number | null; mine: boolean; symbol: string; direction: string; phase: string; entry: number | null; stop: number | null; target: number | null; rr: number | null; result_r: number | null; is_demo: boolean; created_at: string }
const SPHASE: Record<string, string> = { ...PHASE, closed: "zatvoren", expired: "istekao", cancelled: "otkazan", invalid: "poništen" };
const STATUS: Record<string, string> = { active: "signali uključeni", draft: "skica", paused: "pauzirana", archived: "arhivirana" };

/** The strategy you are working on now: where it is on the path and what to do next. */
function CurrentStrategy() {
  const nav = useNavigate();
  const { data } = useQuery({ queryKey: ["my-strategies"], queryFn: () => api<{ items: Strat[]; unlock: { n: number } }>("/api/strategies") });
  const items = data?.items ?? [];
  const cur = items.find((x) => x.status === "active") ?? items[items.length - 1];
  const need = data?.unlock.n ?? 30;
  if (!data) return <Panel title="Trenutna strategija"><div className="nodata">Učitavanje…</div></Panel>;
  if (!cur) {
    return (
      <Panel title="Trenutna strategija" sub="još nema">
        <div className="muted">Još nemaš svoju strategiju. Kreni od tradeova na suho u replayu, iz njih se generira strategija.</div>
        <button className="btn primary" style={{ marginTop: 12 }} onClick={() => nav("/laboratorij")}>Moj laboratorij →</button>
      </Panel>
    );
  }
  const fw = cur.forward;
  const step = cur.backtest_status === "running" ? "Backtest se računa."
    : !cur.oos ? "Pokreni backtest 70/30."
    : !cur.oos_pass ? "Out-of-sample ne prolazi: promijeni postavke ili skupi više tradeova."
    : cur.status !== "active" ? "Backtest prolazi: uključi signale za forward test."
    : fw.criteria_met ? "Forward test prolazi kriterije. Faza 4 i dalje traži tvoje odobrenje."
    : `Forward test: čeka se još ${Math.max(0, need - fw.closed)} zatvorenih signala.`;
  return (
    <Panel title="Trenutna strategija" sub={STATUS[cur.status] ?? cur.status} right={<StatusBadge status={cur.status} />}>
      <div data-testid="current-strategy">
        <div style={{ fontSize: 18 }}>{cur.name}</div>
        <div className="dim small mono">{[cur.symbols.join(", ") || "tržište nije odabrano", cur.tf].filter(Boolean).join(" · ")}</div>
        <div className="kv" style={{ marginTop: 10 }}>
          <span className="k">Backtest (OOS)</span>
          <span className="v">{cur.backtest_status === "running" ? "računa…" : cur.oos ? <>{cur.oos_pass ? <span className="tag green">prolazi</span> : <span className="tag red">ne prolazi</span>} Ø {cur.oos.mean_r?.toFixed(3) ?? "—"} R · n {cur.oos.n}</> : "—"}</span>
          <span className="k">Forward test</span>
          <span className="v">{fw.closed}/{need} zatvoreno{fw.closed ? ` · Ø ${fw.mean_r?.toFixed(2) ?? "—"} R` : ""}</span>
        </div>
        <div className="bar" style={{ marginTop: 8 }}><i style={{ width: `${Math.min(100, (fw.closed / need) * 100)}%` }} /></div>
        <div className="summary info" style={{ marginTop: 12, display: "block" }}><b>Sljedeće:</b> {step}</div>
        <div className="row" style={{ gap: 8, marginTop: 12 }}>
          <button className="btn primary" onClick={() => nav(`/moje-strategije?id=${cur.id}`)}>Otvori strategiju</button>
          <button className="btn" onClick={() => nav("/laboratorij")}>Moj laboratorij</button>
        </div>
      </div>
    </Panel>
  );
}

/** Every signal you received: your strategies and the shared one, with outcome. */
function SignalHistory() {
  const nav = useNavigate();
  const [who, setWho] = useState<"all" | "mine" | "shared">("all");
  const { data, isLoading } = useQuery({ queryKey: ["trading-signals", 100], queryFn: () => api<{ items: Sig[] }>("/api/trading/signals?limit=100"), refetchInterval: 60_000 });
  const rows = (data?.items ?? []).filter((x) => who === "all" || (who === "mine" ? x.mine : !x.mine));
  const closed = rows.filter((x) => x.result_r != null);
  const sumR = closed.reduce((a, x) => a + (x.result_r ?? 0), 0);
  return (
    <Panel title="Povijest signala" sub={closed.length ? `${closed.length} zatvorenih · Σ ${sumR >= 0 ? "+" : ""}${sumR.toFixed(2)} R` : "zadnjih 100"} className="qf-scroll"
      right={<div className="seg">{(["all", "mine", "shared"] as const).map((k) => <button key={k} className={who === k ? "on" : ""} onClick={() => setWho(k)}>{k === "all" ? "Svi" : k === "mine" ? "Moji" : "Zajednički"}</button>)}</div>}>
      {isLoading ? <div className="nodata">Učitavanje…</div> : !rows.length ? <div className="nodata">Još nema signala{who === "mine" ? " tvojih strategija (uključi signale u Mojim strategijama)" : ""}.</div> : (
        <div style={{ maxHeight: 360, overflowY: "auto" }}>
          <table className="t" data-testid="signal-history">
            <thead><tr><th>Vrijeme</th><th>Element</th><th>Smjer</th><th>Strategija</th><th>Faza</th><th className="n">Ulaz</th><th className="n">R:R</th><th className="n">Rezultat</th><th className="n">Moja odluka</th></tr></thead>
            <tbody>{rows.map((x) => (
              <tr key={x.id} style={{ cursor: "pointer" }} onClick={() => nav(`/signali?s=${x.symbol}`)}>
                <td className="mono small">{new Date(x.created_at).toLocaleString("hr-HR", { day: "2-digit", month: "2-digit", hour: "2-digit", minute: "2-digit" })}</td>
                <td>{x.symbol} {x.is_demo ? <DemoTag show /> : null}</td>
                <td className={x.direction === "long" ? "up" : "down"}>{x.direction.toUpperCase()}</td>
                <td className="small">{x.mine ? x.strategy : <span className="dim">zajednička · {x.strategy}</span>}</td>
                <td className="small">{SPHASE[x.phase] ?? x.phase}</td>
                <td className="n">{fmtPrice(x.entry)}</td>
                <td className="n">{x.rr == null ? "—" : `1:${x.rr.toFixed(1)}`}</td>
                <td className={`n ${(x.result_r ?? 0) > 0 ? "up" : (x.result_r ?? 0) < 0 ? "down" : ""}`}>{x.result_r == null ? "—" : `${x.result_r > 0 ? "+" : ""}${x.result_r.toFixed(2)} R`}</td>
                <td className="n"><DecisionCell id={x.id} d={x.decision} /></td>
              </tr>
            ))}</tbody>
          </table>
        </div>
      )}
    </Panel>
  );
}

/** First steps for a new user, from real progress; hidden when done or dismissed. */
function FirstSteps() {
  const nav = useNavigate();
  const [hidden, setHidden] = useState(() => { try { return localStorage.getItem("st_first_steps") === "skriveno"; } catch { return false; } });
  const manual = useQuery({ queryKey: ["bt-manual"], queryFn: () => api<{ n: number }>("/api/backtest/manual") });
  const st = useQuery({ queryKey: ["my-strategies"], queryFn: () => api<{ items: Strat[] }>("/api/strategies") });
  if (hidden || !manual.data || !st.data) return null;
  const items = st.data.items;
  const steps = [
    { done: manual.data.n >= 10, title: "Odradi 10 tradeova na suho", text: `Replay skriva budućnost; ti biraš ulaz, stop i cilj (${Math.min(manual.data.n, 10)}/10).`, to: "/backtesting", act: "Replay" },
    { done: items.length > 0, title: "Generiraj i spremi strategiju", text: "Kod traži pravila koja ponavljaju tvoje tradeove, pa ih testira 70/30.", to: "/backtesting?tab=analyse", act: "Generiraj" },
    { done: items.some((x) => x.status === "active"), title: "Uključi signale (forward test)", text: "Signali dolaze kao push. Ti odlučuješ hoćeš li ući i bilježiš odluku.", to: "/moje-strategije", act: "Moje strategije" },
  ];
  if (steps.every((x) => x.done)) return null;
  const next = steps.findIndex((x) => !x.done);
  return (
    <Panel title="Prvi koraci" sub="tri koraka do signala uživo" style={{ marginBottom: 16 }}
      right={<button className="btn" style={{ minHeight: 24, fontSize: 11 }} onClick={() => { setHidden(true); try { localStorage.setItem("st_first_steps", "skriveno"); } catch { /* private mode */ } }}>Sakrij</button>}>
      <div className="grid m1" style={{ gridTemplateColumns: "repeat(3, minmax(0, 1fr))", gap: 12 }} data-testid="first-steps">
        {steps.map((x, i) => (
          <div key={x.title} style={{ border: `1px solid ${i === next ? "var(--amber)" : "var(--border)"}`, borderRadius: 4, padding: 12, opacity: x.done ? 0.6 : 1 }}>
            <div className="mono small" style={{ color: x.done ? "var(--green)" : i === next ? "var(--amber)" : "var(--dim)" }}>{x.done ? "✓ gotovo" : `korak ${i + 1}`}</div>
            <div style={{ fontWeight: 600, margin: "4px 0" }}>{x.title}</div>
            <div className="small muted">{x.text}</div>
            {!x.done ? <button className={`btn ${i === next ? "primary" : ""}`} style={{ marginTop: 10 }} onClick={() => nav(x.to)}>{x.act} →</button> : null}
          </div>
        ))}
      </div>
    </Panel>
  );
}

interface Weekly { title: string; body: string; from: string; to: string }
function ThisWeek() {
  const { data } = useQuery({ queryKey: ["weekly"], queryFn: () => api<Weekly>("/api/trading/weekly"), refetchInterval: 600_000 });
  return (
    <Panel title="Ovaj tjedan" sub={data ? `${data.from.slice(5)} → ${data.to.slice(5)}` : "tjedni izvještaj"}>
      {data ? <div data-testid="weekly"><div style={{ fontWeight: 600 }}>{data.title.replace("Tjedni izvještaj: ", "")}</div><div className="small muted" style={{ marginTop: 6 }}>{data.body}</div></div> : <div className="nodata">Učitavanje…</div>}
    </Panel>
  );
}

function Arrow({ d }: { d: number | null | undefined }) {
  if (d === null || d === undefined) return <span className="dim">—</span>;
  return d > 0 ? <span className="up">▲</span> : <span className="down">▼</span>;
}

export default function Overview() {
  const { data: ov } = useQuery({ queryKey: ["desk", "overview"], queryFn: () => api<OV>("/api/desk/overview"), refetchInterval: 60_000 });
  const sym = ov?.active_signal?.symbol ?? "EURUSD";
  const { data: live } = useQuery({ queryKey: ["trading", "live", sym], queryFn: () => api<Live>(`/api/trading/live/${sym}`), refetchInterval: 120_000 });
  const f = ov?.funnel;
  const g = ov?.guard;
  const sig = ov?.active_signal;
  const left = (ov?.sources ?? []).filter((s) => s.key !== "market").map((s) => ({
    label: s.label, value: s.today === null ? "—" : String(s.today), spark: s.spark, status: s.status, active: (s.today ?? 0) > 0,
  }));
  const right = (ov?.outputs ?? []).map((o) => ({ label: o.label, value: String(o.today), spark: o.spark, sub: o.sub, active: o.today > 0 }));
  const signalsToday = ov?.outputs.find((o) => o.key === "signals")?.today ?? 0;
  const { data: mine } = useQuery({ queryKey: ["my-strategies"], queryFn: () => api<{ items: Strat[] }>("/api/strategies") });
  const curName = (mine?.items.find((x) => x.status === "active") ?? mine?.items[mine.items.length - 1])?.name;
  return (
    <>
      <PageHead
        eyebrow="FOREX · ZLATO · INDEKSI · KRIPTO · DIONICE · MJERENO NA TVOJIM PODACIMA"
        title="Pregled"
        lead="Čita izvore, prati tržišta i testira strategije na povijesnim podacima. Aplikacija šalje samo signale i push obavijesti, pozicije otvaraš ti."
        now={`trenutna strategija: ${curName ?? "još nema"} · NEPOTVRĐENO`}
      />
      <div className="grid m1" style={{ gridTemplateColumns: "minmax(0, 2.6fr) minmax(280px, 1fr)", marginBottom: 16, alignItems: "stretch" }} data-testid="core-row">
        <Panel title="Jezgra" sub="izvori ulaze, signali i obavijesti izlaze" right={<span style={{ color: "var(--green)" }}>● RADI</span>} bodyClass="">
          <div style={{ padding: "4px 8px 8px" }} data-testid="core">
            <Orb left={left} right={right} label="Izvori podataka teku u jezgru, a iz nje izlaze signali, obavijesti i fundamentalni rezultati" />
          </div>
          <div className="dim small" style={{ padding: "0 16px 12px" }}>
            Točkice teku samo po linijama koje danas imaju stvarne događaje. Brojke su iz baze; izvori bez ključa pišu „nema ključa“.
          </div>
        </Panel>
          <Panel title="Aktivni signal" sub={sym} right={<DemoTag show={!!live?.is_demo} />}>
            {sig ? (
              <>
                <div className="row between">
                  <span style={{ fontSize: 18 }}>{sig.symbol} <span className={sig.direction === "long" ? "up" : "down"}>{sig.direction.toUpperCase()}</span></span>
                </div>
                <div className="kv" style={{ marginTop: 10 }}>
                  <span className="k">Faza</span><span className="v">{PHASE[sig.phase] ?? sig.phase}</span>
                  <span className="k">Ulaz / stop</span><span className="v">{fmtPrice(sig.entry)} / {fmtPrice(sig.stop)}</span>
                  <span className="k">Cilj</span><span className="v">{fmtPrice(sig.target)}</span>
                  <span className="k">Vrijeme</span><span className="v">{hhmm(sig.created_at)}</span>
                </div>
              </>
            ) : (
              <div className="muted" style={{ marginBottom: 8 }}>
                Nema aktivnog signala. Faza strategije za {sym}: <span className="mono">{PHASE[live?.phase ?? ""] ?? "čeka zonu"}</span>.
              </div>
            )}
            <div style={{ marginTop: 12, border: "1px solid var(--border)", borderRadius: 4, padding: 6 }}>
              <MiniCandles c={(live?.candles ?? []).slice(-60).map((x) => ({ o: x.open, h: x.high, l: x.low, c: x.close }))} w={300} h={120} />
            </div>
            <div className="row between" style={{ marginTop: 10 }}>
              <span className="dim small mono">M5 · zadnjih 5 h</span>
              <Link className="btn" to={`/chart?s=${sym}&tf=M5`}>Otvori chart</Link>
            </div>
          </Panel>
      </div>
      <FirstSteps />
      <Panel title="Rezultati" sub="od ideje do papirnatog trgovanja" bodyClass="">
        <div className="kpis">
          <div className="kpi"><div className="l">Aktivni signali</div><div className="v">{signalsToday}</div><div className="s">danas</div></div>
          <div className="kpi">
            <div className="l">Dnevni rizik</div>
            <div className="v">{g ? pct(g.used_today, 1) : "—"}<small> / 2 %</small></div>
            <div className={`bar ${g && g.used_today >= 0.015 ? "amber" : ""}`}><i style={{ width: `${Math.min(100, ((g?.used_today ?? 0) / 0.02) * 100)}%` }} /></div>
            <div className="s">{g?.reason ?? ""}</div>
          </div>
          <div className="kpi">
            <div className="l">Papirnato</div>
            <div className="v">{f?.paper_trades ?? 0}<small> tradeova</small></div>
            <div className="bar"><i style={{ width: `${((f?.paper_day ?? 0) / 30) * 100}%` }} /></div>
            <div className="s">dan {f?.paper_day ?? 0} od 30</div>
          </div>
          <div className="kpi"><div className="l">Status strategije</div><div className="v" style={{ fontSize: 15, marginTop: 12 }}><StatusBadge status={f?.passed_test ? "prošao backtest" : "live test"} /></div><div className="s">forward test na novim podacima</div></div>
          <div className="kpi"><div className="l">Ideje</div><div className="v">{int(f?.ideas)}</div><div className="s">zapisano unaprijed</div></div>
          <div className="kpi"><div className="l">Testirano</div><div className="v">{int(f?.tested)}</div><div className="s">s troškovima</div></div>
          <div className="kpi"><div className="l" style={{ color: "var(--green)" }}>Prošlo test</div><div className="v">{f?.passed_test ?? 0}</div><div className="s">kripto dnevni trend</div></div>
          <div className="kpi">
            <div className="l">Prosjek R</div>
            <div className="v" style={{ color: f?.mean_r == null ? "var(--dim)" : undefined }}>{f?.mean_r == null ? "—" : f.mean_r.toFixed(2)}</div>
            <div className="s">{f?.mean_r == null ? <span className="pending">čeka 30 tradeova ({f?.paper_n ?? 0})</span> : "papirnato"}</div>
          </div>
        </div>
      </Panel>


      <div className="grid m1" style={{ gridTemplateColumns: "minmax(0, 1fr) minmax(0, 2.2fr)", marginTop: 16 }}>
        <CurrentStrategy />
        <SignalHistory />
      </div>
      <div className="grid m1" style={{ gridTemplateColumns: "minmax(0, 1fr) minmax(0, 1fr) minmax(0, 1.4fr)", marginTop: 16 }}>
        <ThisWeek />
        <UpcomingEvents />
        <DisciplinePanel />
      </div>

      <div className="grid m1" style={{ gridTemplateColumns: "minmax(0, 1fr)", marginTop: 16 }}>
        <Panel title="Kontekst tržišta" sub="smjer prema najbližoj likvidnosti po timeframeu + fundamentalni rezultat">
          <table className="t">
            <thead>
              <tr><th>Instrument</th><th className="n">Cijena</th><th className="n">1 d</th><th className="n">W</th><th className="n">D</th><th className="n">H4</th><th className="n">H1</th><th className="n">Fundamenti</th><th /></tr>
            </thead>
            <tbody>
              {(ov?.contexts ?? []).map((c) => (
                <tr key={c.symbol}>
                  <td><Link to={`/trzista/${c.symbol}`} style={{ color: "var(--text)" }}>{c.name}</Link> <span className="dim mono small">{c.symbol}</span></td>
                  <td className="n">{fmtPrice(c.price)}</td>
                  <td className={`n ${(c.change_1d ?? 0) >= 0 ? "up" : "down"}`}>{fmtPct(c.change_1d)}</td>
                  {(["W", "D", "H4", "H1"] as const).map((tf) => <td className="n" key={tf}><Arrow d={c.bias[tf]} /></td>)}
                  <td className="n">{c.fund === null ? <span className="dim">nema podataka</span> : <span className={c.fund > 0 ? "up" : c.fund < 0 ? "down" : ""}>{c.fund > 0 ? "+" : ""}{c.fund}</span>}</td>
                  <td className="n"><DemoTag show={c.is_demo} /></td>
                </tr>
              ))}
            </tbody>
          </table>
          {!ov ? <div className="nodata">Učitavanje…</div> : null}
        </Panel>
      </div>

      <div className="grid m1" style={{ gridTemplateColumns: "minmax(0, 1fr)", marginTop: 16 }}>
        <Presjek />
      </div>
    </>
  );
}
