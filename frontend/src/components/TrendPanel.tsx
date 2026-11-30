import { useQuery } from "@tanstack/react-query";
import { api } from "../lib/api";
import { fmtNum } from "../lib/format";
import { Card, Disclaimer, Loading, NoData, UnverifiedBadge } from "./ui";

interface Sig { market: string; name: string; asset_class: string; direction: string; weight: number; past_12m: number; decided_at: string }
interface St { sharpe: number; sharpe_ci: number[]; p: number; win_months: number; cagr_at_10vol: number; max_dd_at_target: number; growth_of_10000: number; start: string; end: string }
interface Resp {
  status: string; signals?: Sig[]; rule: string; validated: boolean;
  live_stats?: { in_sample: St; oos: St }; oos_curve?: { month: string; value: number }[];
  sources: { title: string; url: string }[];
}

function Curve({ pts }: { pts: { month: string; value: number }[] }) {
  if (pts.length < 2) return null;
  const w = 340, h = 110;
  const vals = pts.map((p) => p.value);
  const min = Math.min(...vals), max = Math.max(...vals), span = max - min || 1;
  const d = pts.map((p, i) => `${((i / (pts.length - 1)) * w).toFixed(1)},${(h - ((p.value - min) / span) * (h - 6) - 3).toFixed(1)}`).join(" ");
  return (
    <svg width="100%" viewBox={`0 0 ${w} ${h}`} role="img" aria-label="Krivulja kapitala 2012–danas">
      <polyline fill="none" stroke="#5B8DEF" strokeWidth="2" points={d} />
    </svg>
  );
}

function StatRow({ label, s }: { label: string; s?: St }) {
  if (!s) return null;
  return (
    <tr style={{ borderTop: "1px solid var(--border)", textAlign: "right" }}>
      <td style={{ textAlign: "left", padding: "4px 0" }}>{label}<div className="muted">{s.start}–{s.end}</div></td>
      <td>{fmtNum(s.sharpe, 2)}<div className="muted">[{fmtNum(s.sharpe_ci[0], 2)}; {fmtNum(s.sharpe_ci[1], 2)}]</div></td>
      <td>{fmtNum(s.p, 3)}</td>
      <td>{fmtNum(s.cagr_at_10vol * 100, 1)} %</td>
      <td>{fmtNum(s.max_dd_at_target * 100, 0)} %</td>
    </tr>
  );
}

export function TrendPanel() {
  const q = useQuery({ queryKey: ["trend"], queryFn: () => api<Resp>("/api/trading/trend") });
  if (q.isLoading) return <Loading />;
  const d = q.data;
  if (!d || d.status !== "ok") return <Card><NoData text="Nema podataka za trend modul (pokreni preuzimanje)." /></Card>;
  return (
    <>
      <Card>
        <div className="row between">
          <h3 style={{ margin: 0 }}>Trend-following (time-series momentum)</h3>
          <UnverifiedBadge show={!d.validated} />
        </div>
        <div className="small muted" style={{ margin: "6px 0" }}>{d.rule}</div>
        <div className="banner">
          Na povijesti do 2011. strategija je jako značajna (kao u objavljenom radu), ali <b>od 2012.</b> prinos je mali i
          nije statistički dokazan (p ≈ 0,17). Zato je oznaka NEPOTVRĐENO.
        </div>
        <div style={{ overflowX: "auto" }}>
          <table className="small mono" style={{ width: "100%", borderCollapse: "collapse" }}>
            <thead><tr className="muted" style={{ textAlign: "right" }}><th style={{ textAlign: "left" }}>Razdoblje</th><th>Sharpe (CI)</th><th>p</th><th>God. (10 % vol)</th><th>Max pad</th></tr></thead>
            <tbody>
              <StatRow label="Do 2011. (rad)" s={d.live_stats?.in_sample} />
              <StatRow label="2012–danas" s={d.live_stats?.oos} />
            </tbody>
          </table>
        </div>
        <div className="small muted" style={{ marginTop: 8 }}>10.000 € od 2012. (10 % volatilnosti, s troškovima): {fmtNum(d.live_stats?.oos.growth_of_10000, 0)} €</div>
        <Curve pts={d.oos_curve ?? []} />
      </Card>
      <Card>
        <h3>Trenutni signali</h3>
        <div className="small muted">Odluka na kraju mjeseca; udio = nominalna pozicija kao % kapitala za portfelj ciljane volatilnosti 10 %.</div>
        {(d.signals ?? []).map((s) => (
          <div key={s.market} className="listitem">
            <div className="grow">
              <b>{s.name}</b>
              <div className="small muted">12 mj.: {s.past_12m > 0 ? "+" : ""}{fmtNum(s.past_12m * 100, 1)} % · odluka {s.decided_at}</div>
            </div>
            <span className={`badge ${s.direction === "long" ? "buy" : "sell"}`}>{s.direction === "long" ? "LONG" : "SHORT"}</span>
            <span className="mono small" style={{ minWidth: 56, textAlign: "right" }}>{fmtNum(Math.abs(s.weight) * 100, 1)} %</span>
          </div>
        ))}
        <div className="sources" style={{ marginTop: 6 }}>
          <span className="small muted">Izvori: </span>
          {d.sources.map((s) => <a key={s.url} href={s.url} target="_blank" rel="noreferrer">{s.title}</a>)}
        </div>
      </Card>
      <Disclaimer />
    </>
  );
}
