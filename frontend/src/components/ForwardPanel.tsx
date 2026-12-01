import { useQuery } from "@tanstack/react-query";
import { api } from "../lib/api";
import { fmtNum, fmtTime } from "../lib/format";
import { Card, Disclaimer, Loading, NoData } from "./ui";

interface Sum { name: string; status: string; closed?: { n: number; win?: number | null; mean_r?: number | null }; open?: number; pending?: number; sum_r?: number; backtest_mean_r?: number }
interface Tr { strategy: string; symbol: string; direction: string; signal_time: string; status: string; r?: number; entry: number; stop: number; target: number | null }
interface Resp { meta: { forward_start: string; updated_at: string; data: Record<string, string> } | null; summary: Record<string, Sum>; trades: Tr[] }

export function ForwardPanel() {
  const q = useQuery({ queryKey: ["forward"], queryFn: () => api<Resp>("/api/trading/forward"), refetchInterval: 600_000 });
  if (q.isLoading) return <Loading />;
  const d = q.data;
  if (!d?.meta) return <Card><NoData text="Forward test još nije pokrenut (worker ga pokreće svaku noć)." /></Card>;
  const names = Object.fromEntries(Object.entries(d.summary).map(([k, v]) => [k, v.name]));
  return (
    <>
      <Card>
        <h3>Forward test od {d.meta.forward_start.slice(0, 10)}</h3>
        <div className="small muted">Pravila su zaključana prije početka; isti kod kao backtest; ništa se ne trguje. Ažurirano {fmtTime(d.meta.updated_at)}.</div>
        <table className="small mono" style={{ width: "100%", marginTop: 8, borderCollapse: "collapse" }}>
          <thead><tr className="muted" style={{ textAlign: "right" }}><th style={{ textAlign: "left" }}>Strategija</th><th>Zatv.</th><th>Win</th><th>Ø R</th><th>Σ R</th><th>Backtest</th></tr></thead>
          <tbody>
            {Object.entries(d.summary).map(([k, s]) => (
              <tr key={k} style={{ textAlign: "right", borderTop: "1px solid var(--border)" }}>
                <td style={{ textAlign: "left", padding: "4px 0" }}>{s.name}{s.status !== "ok" ? <div className="muted">{s.status}</div> : s.open ? <div className="muted">otvoreno: {s.open}</div> : null}</td>
                <td>{s.closed?.n ?? "—"}</td>
                <td>{s.closed?.n ? `${Math.round((s.closed.win ?? 0) * 100)} %` : "—"}</td>
                <td>{s.closed?.n ? fmtNum(s.closed.mean_r, 2) : "—"}</td>
                <td className={(s.sum_r ?? 0) >= 0 ? "up" : "down"}>{s.status === "ok" ? fmtNum(s.sum_r, 2) : "—"}</td>
                <td>{fmtNum(s.backtest_mean_r, 2)}</td>
              </tr>
            ))}
          </tbody>
        </table>
        <div className="small muted" style={{ marginTop: 6 }}>Rezultat ima smisla tek nakon ~100 zatvorenih tradeova po strategiji.</div>
      </Card>
      <Card>
        <h3>Dnevnik</h3>
        {d.trades.length === 0 ? <NoData text="Još nema signala od početka forward testa." /> : null}
        {[...d.trades].sort((a, b) => b.signal_time.localeCompare(a.signal_time)).slice(0, 50).map((t, i) => (
          <div key={i} className="listitem">
            <div className="grow">
              <div className="row" style={{ gap: 6 }}><b>{t.symbol}</b><span className={`badge ${t.direction === "long" ? "buy" : "sell"}`}>{t.direction === "long" ? "LONG" : "SHORT"}</span><span className="badge">{t.status}</span></div>
              <div className="small muted">{names[t.strategy] ?? t.strategy} · {fmtTime(t.signal_time)}</div>
            </div>
            {t.r !== undefined ? <span className={`mono ${t.r >= 0 ? "up" : "down"}`}>{t.r > 0 ? "+" : ""}{fmtNum(t.r, 2)} R</span> : null}
          </div>
        ))}
      </Card>
      <Disclaimer />
    </>
  );
}
