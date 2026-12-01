import { useQuery } from "@tanstack/react-query";
import { useMemo, useState } from "react";
import { CandleChart, type Marker, type PriceLevel, type Zone } from "../components/CandleChart";
import { Card, DemoBadge, Disclaimer, Loading, NoData, TopBar, UnverifiedBadge } from "../components/ui";
import { api } from "../lib/api";
import { TrendPanel } from "../components/TrendPanel";
import { CryptoTrendPanel } from "../components/CryptoTrendPanel";
import { ForwardPanel } from "../components/ForwardPanel";
import { fmtNum, fmtTime } from "../lib/format";
import type { CandlePoint } from "../lib/types";

interface Cell { n: number; win: number | null; mean_r: number | null; max_dd_r: number; ci: (number | null)[] }
interface Strategy {
  name: string; id: string; family: string; description: string; validated: boolean; note: string;
  params: Record<string, unknown>; history_count: number; test_is_clean?: boolean;
  stats: { cells?: Record<string, Cell>; pooled_all?: Cell; pooled_test?: Cell };
}
interface LiveView {
  symbol: string; status: string; message?: string; is_demo: boolean; source?: string; candles: CandlePoint[];
  zones?: { from: number; to: number; top: number; bottom: number; direction: number }[];
  markers?: { time: number; direction: number; status: string; r: number | null }[];
  levels?: { price: number; title: string }[]; phase?: string; last_bar?: number;
}
interface HistTrade {
  idx: number; symbol: string; period: string; direction: number; signal_time: number; fill_time: number;
  exit_time: number; entry: number; stop: number; target: number | null; r: number; exit_reason: string;
}

const PHASES = [
  ["zone_touched", "Zona dodirnuta"],
  ["trigger", "Sweep / okidač"],
  ["order_ready", "Nalog spreman"],
  ["filled", "U tradeu"],
] as const;

const PERIOD: Record<string, string> = { train: "Train 2022–23", val: "Validacija 2024", test: "Test 2025" };

function StatsTable({ s, testClean = true }: { s: Strategy["stats"]; testClean?: boolean }) {
  if (!s.cells) return <NoData text="Backtest statistika nije dostupna." />;
  const rows = Object.entries(s.cells);
  return (
    <div style={{ overflowX: "auto" }}>
      <table className="small mono" style={{ width: "100%", borderCollapse: "collapse" }}>
        <thead>
          <tr className="muted" style={{ textAlign: "right" }}>
            <th style={{ textAlign: "left" }}>Razdoblje</th><th>n</th><th>Win</th><th>Ø R</th><th>95 % CI</th><th>Max DD</th>
          </tr>
        </thead>
        <tbody>
          {rows.map(([k, c]) => {
            const [sym, per] = k.split("/");
            return (
              <tr key={k} style={{ textAlign: "right", borderTop: "1px solid var(--border)" }}>
                <td style={{ textAlign: "left", padding: "4px 0" }}>{sym} · {per === "test" && !testClean ? "2025 (već viđena)" : PERIOD[per] ?? per}</td>
                <td>{c.n}</td>
                <td>{c.win === null ? "—" : `${Math.round(c.win * 100)} %`}</td>
                <td className={(c.mean_r ?? 0) >= 0 ? "up" : "down"}>{fmtNum(c.mean_r, 2)}</td>
                <td>{c.ci[0] === null ? "—" : `${fmtNum(c.ci[0], 2)}…${fmtNum(c.ci[1], 2)}`}</td>
                <td>{fmtNum(c.max_dd_r, 1)} R</td>
              </tr>
            );
          })}
        </tbody>
      </table>
    </div>
  );
}

function StatLine({ s }: { s?: Cell }) {
  if (!s || !s.n) return <span className="small muted">backtest: nema podataka</span>;
  return (
    <span className="small muted">
      Backtest (sve): n={s.n} · win {Math.round((s.win ?? 0) * 100)} % · Ø {fmtNum(s.mean_r, 2)} R · CI {fmtNum(s.ci[0], 2)}…{fmtNum(s.ci[1], 2)}
    </span>
  );
}

function LivePanel({ symbol, strategy }: { symbol: string; strategy: Strategy }) {
  const q = useQuery({ queryKey: ["live", symbol], queryFn: () => api<LiveView>(`/api/trading/live/${symbol}`), refetchInterval: 60_000 });
  const d = q.data;
  const zones: Zone[] = useMemo(
    () => (d?.zones ?? []).map((z) => ({ from: z.from, to: z.to, top: z.top, bottom: z.bottom, color: z.direction > 0 ? "rgba(52,211,153,.8)" : "rgba(251,113,133,.8)" })),
    [d],
  );
  const levels: PriceLevel[] = useMemo(
    () => (d?.levels ?? []).map((l) => ({ price: l.price, title: l.title, color: l.title === "SL" ? "#FB7185" : l.title === "TP" ? "#34D399" : "#5B8DEF", dashed: l.title !== "Ulaz" })),
    [d],
  );
  const markers: Marker[] = useMemo(
    () => (d?.markers ?? []).map((m) => ({ time: m.time, position: m.direction > 0 ? "belowBar" : "aboveBar", color: m.direction > 0 ? "#34D399" : "#FB7185", shape: m.direction > 0 ? "arrowUp" : "arrowDown", text: m.r === null ? m.status : `${m.r > 0 ? "+" : ""}${m.r.toFixed(1)}R` })),
    [d],
  );
  const idx = PHASES.findIndex(([k]) => k === d?.phase);
  return (
    <Card>
      <div className="row between">
        <h3>{symbol} · M5</h3>
        <div className="row" style={{ gap: 6 }}>
          {d?.is_demo ? <DemoBadge /> : d?.source ? <span className="badge">{d.source}</span> : null}
          <UnverifiedBadge show={!strategy.validated} />
        </div>
      </div>
      {q.isLoading ? <Loading /> : null}
      {d && d.status !== "ok" ? <NoData text={`Nema podataka. ${d.message ?? ""}`} /> : null}
      {d && d.status === "ok" ? (
        <>
          <div className="phase" aria-label="Faza setupa">
            {PHASES.map(([k, label], i) => (
              <span key={k} className={i <= idx ? "done" : ""}>{label}</span>
            ))}
          </div>
          <CandleChart candles={d.candles} zones={zones} levels={levels} markers={markers} height={280} />
          <div className="row between" style={{ marginTop: 6 }}>
            <StatLine s={strategy.stats.pooled_all} />
          </div>
          {d.last_bar ? <div className="small muted">Zadnja svijeća: {fmtTime(new Date(d.last_bar * 1000).toISOString())}</div> : null}
        </>
      ) : null}
    </Card>
  );
}

function HistoryChart({ idx }: { idx: number }) {
  const q = useQuery({ queryKey: ["hist", idx], queryFn: () => api<{ status: string; trade: HistTrade; candles: CandlePoint[]; message?: string }>(`/api/trading/history/${idx}/chart`) });
  const d = q.data;
  const levels = useMemo<PriceLevel[]>(() => {
    if (!d?.trade) return [];
    const t = d.trade;
    const l: PriceLevel[] = [
      { price: t.entry, title: "Ulaz", color: "#5B8DEF" },
      { price: t.stop, title: "SL", color: "#FB7185", dashed: true },
    ];
    if (t.target !== null) l.push({ price: t.target, title: "TP", color: "#34D399", dashed: true });
    return l;
  }, [d]);
  const markers = useMemo<Marker[]>(() => {
    if (!d?.trade) return [];
    const t = d.trade;
    const up = t.direction > 0;
    return [
      { time: t.signal_time, position: up ? "belowBar" : "aboveBar", color: up ? "#34D399" : "#FB7185", shape: up ? "arrowUp" : "arrowDown", text: "signal" },
      { time: t.exit_time, position: "aboveBar", color: "#9AA3B2", shape: "circle", text: `${t.r > 0 ? "+" : ""}${t.r.toFixed(2)}R` },
    ];
  }, [d]);
  if (q.isLoading) return <Loading />;
  if (!d || d.status !== "ok") return <NoData text={`Nema podataka ${d?.message ?? ""}`} />;
  return <CandleChart candles={d.candles} levels={levels} markers={markers} height={260} />;
}

export default function Trading() {
  const [mode, setMode] = useState<"day" | "trend" | "crypto" | "forward">("day");
  return (
    <>
      <TopBar title="Trading" sub="Signali · bez automatskog izvršavanja" />
      <div className="tabs">
        <button className={`tab ${mode === "day" ? "active" : ""}`} onClick={() => setMode("day")}>Day trading (M5)</button>
        <button className={`tab ${mode === "crypto" ? "active" : ""}`} onClick={() => setMode("crypto")}>Kripto trend (D)</button>
        <button className={`tab ${mode === "trend" ? "active" : ""}`} onClick={() => setMode("trend")}>Trend (mjesečno)</button>
        <button className={`tab ${mode === "forward" ? "active" : ""}`} onClick={() => setMode("forward")}>Forward test</button>
      </div>
      {mode === "day" ? <DayTrading /> : mode === "crypto" ? <CryptoTrendPanel /> : mode === "forward" ? <ForwardPanel /> : <TrendPanel />}
    </>
  );
}

function DayTrading() {
  const ov = useQuery({ queryKey: ["trading-ov"], queryFn: () => api<{ strategy: Strategy; symbols: string[] }>("/api/trading/overview") });
  const sig = useQuery({ queryKey: ["trading-signals"], queryFn: () => api<{ items: { id: number; symbol: string; direction: string; phase: string; entry: number; stop: number; target: number | null; rr: number | null; result_r: number | null; is_demo: boolean; validated: boolean; created_at: string }[] }>("/api/trading/signals"), refetchInterval: 60_000 });
  const [period, setPeriod] = useState<string>("");
  const [open, setOpen] = useState<number | null>(null);
  const [limit, setLimit] = useState(15);
  const hist = useQuery({ queryKey: ["trading-hist", period, limit], queryFn: () => api<{ total: number; items: HistTrade[] }>(`/api/trading/history?limit=${limit}${period ? `&period=${period}` : ""}`) });
  const s = ov.data?.strategy;

  return (
    <>
      {ov.isLoading ? <Loading /> : null}
      {s ? (
        <Card>
          <div className="row between">
            <h3 style={{ margin: 0 }}>{s.name}</h3>
            {s.validated ? <span className="badge low">POTVRĐENO</span> : <UnverifiedBadge />}
          </div>
          <div className="small muted" style={{ margin: "6px 0" }}>{s.description}</div>
          {!s.validated ? (
            <div className="banner">
              Strategija <b>nije prošla</b> test na neviđenim podacima. Signali su samo informativni; backtest statistika je ispod.
            </div>
          ) : null}
          {s.note ? <div className="small" style={{ marginBottom: 6 }}>{s.note}</div> : null}
          <StatsTable s={s.stats} testClean={s.test_is_clean !== false} />
        </Card>
      ) : null}
      {s && ov.data?.symbols.map((sym) => <LivePanel key={sym} symbol={sym} strategy={s} />)}
      <Card>
        <h3>Povijest signala (live)</h3>
        {sig.data && sig.data.items.length === 0 ? <NoData text="Još nema live signala." /> : null}
        {sig.data?.items.map((x) => (
          <div key={x.id} className="listitem" style={{ alignItems: "flex-start" }}>
            <div className="grow">
              <div className="row" style={{ gap: 6, flexWrap: "wrap" }}>
                <b>{x.symbol}</b>
                <span className={`badge ${x.direction === "long" ? "buy" : "sell"}`}>{x.direction === "long" ? "KUPNJA" : "PRODAJA"}</span>
                <span className="badge">{x.phase}</span>
                {x.is_demo ? <DemoBadge /> : null}
                <UnverifiedBadge show={!x.validated} />
              </div>
              <div className="small mono">Ulaz {fmtNum(x.entry, 5)} · SL {fmtNum(x.stop, 5)} · TP {fmtNum(x.target, 5)} · RR {fmtNum(x.rr, 1)}</div>
              {s ? <StatLine s={s.stats.pooled_all} /> : null}
            </div>
            <div className="small mono" style={{ textAlign: "right" }}>
              {x.result_r !== null ? <div className={x.result_r >= 0 ? "up" : "down"}>{fmtNum(x.result_r, 2)} R</div> : null}
              <div className="muted">{fmtTime(x.created_at)}</div>
            </div>
          </div>
        ))}
      </Card>
      <Card>
        <div className="row between">
          <h3>Backtest tradeovi (stvarni HistData)</h3>
          <span className="small muted">{hist.data?.total ?? 0}</span>
        </div>
        <div className="tabs">
          {["", "train", "val", "test"].map((p) => (
            <button key={p} className={`tab ${period === p ? "active" : ""}`} onClick={() => { setPeriod(p); setLimit(15); }}>{p ? PERIOD[p] : "Sve"}</button>
          ))}
        </div>
        {hist.data && hist.data.items.length === 0 ? <NoData text="Nema backtest tradeova (pokreni lab)." /> : null}
        {hist.data?.items.map((t) => (
          <div key={t.idx}>
            <button className="listitem" style={{ width: "100%", background: "none", border: "none", textAlign: "left", cursor: "pointer" }} onClick={() => setOpen(open === t.idx ? null : t.idx)}>
              <div className="grow">
                <div className="row" style={{ gap: 6 }}>
                  <b>{t.symbol}</b>
                  <span className={`badge ${t.direction > 0 ? "buy" : "sell"}`}>{t.direction > 0 ? "KUPNJA" : "PRODAJA"}</span>
                  <span className="badge">{PERIOD[t.period] ?? t.period}</span>
                </div>
                <div className="small muted">{fmtTime(new Date(t.signal_time * 1000).toISOString())} · izlaz: {t.exit_reason}</div>
              </div>
              <div className={`mono ${t.r >= 0 ? "up" : "down"}`}>{t.r > 0 ? "+" : ""}{fmtNum(t.r, 2)} R</div>
            </button>
            {open === t.idx ? <HistoryChart idx={t.idx} /> : null}
          </div>
        ))}
        {hist.data && hist.data.items.length < hist.data.total ? (
          <button className="btn ghost" style={{ width: "100%" }} onClick={() => setLimit(limit + 30)}>Prikaži više</button>
        ) : null}
      </Card>
      <Disclaimer />
    </>
  );
}
