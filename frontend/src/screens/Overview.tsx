import { useQuery } from "@tanstack/react-query";
import { Link } from "react-router-dom";
import { Orb } from "../components/Orb";
import { DemoTag, MiniCandles, PageHead, Panel, Unverified } from "../components/Shell";
import { api } from "../lib/api";
import { hhmm, int, pct, type Overview as OV } from "../lib/desk";
import { fmtPrice, fmtPct } from "../lib/format";

interface Live { status: string; is_demo: boolean; candles: { time: number; open: number; high: number; low: number; close: number }[]; phase?: string }

const PHASE: Record<string, string> = { zone_touched: "zona dodirnuta", trigger: "sweep / okidač", order_ready: "nalog spreman", filled: "u tradeu" };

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
  return (
    <>
      <PageHead
        eyebrow="FOREX · ZLATO · INDEKSI · KRIPTO · DIONICE · MJERENO NA TVOJIM PODACIMA"
        title="Pregled"
        lead="Čita izvore, prati tržišta i testira strategije na povijesnim podacima. Aplikacija šalje samo signale i push obavijesti, pozicije otvaraš ti."
        now={`strategija u primjeni: Markova v2 · M5 · ${ov?.strategy_status ?? "NEPOTVRĐENO"}`}
      />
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
          <div className="kpi"><div className="l" style={{ color: "var(--amber)" }}>Status strategije</div><div className="v" style={{ fontSize: 15, marginTop: 12 }}><Unverified /></div><div className="s">dok backtest ne prođe protokol</div></div>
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
        <Panel title="Aktivni signal" sub={sym} right={<DemoTag show={!!live?.is_demo} />}>
          {sig ? (
            <>
              <div className="row between">
                <span style={{ fontSize: 18 }}>{sig.symbol} <span className={sig.direction === "long" ? "up" : "down"}>{sig.direction.toUpperCase()}</span></span>
                <Unverified />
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
        <Panel title="Jezgra" sub="izvori ulaze, signali i obavijesti izlaze" right={<span style={{ color: "var(--green)" }}>● RADI</span>} bodyClass="">
          <div style={{ padding: "4px 8px 8px" }}>
            <Orb left={left} right={right} label="Izvori podataka teku u jezgru, a iz nje izlaze signali, obavijesti i fundamentalni rezultati" />
          </div>
          <div className="dim small" style={{ padding: "0 16px 12px" }}>
            Točkice teku samo po linijama koje danas imaju stvarne događaje. Brojke su iz baze; izvori bez ključa pišu „nema ključa“.
          </div>
        </Panel>
      </div>

      <Panel title="Kontekst tržišta" sub="smjer prema najbližoj likvidnosti po timeframeu + fundamentalni rezultat" style={{ marginTop: 16 }}>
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
    </>
  );
}
