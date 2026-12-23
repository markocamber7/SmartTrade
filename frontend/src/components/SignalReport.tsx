import { useQuery } from "@tanstack/react-query";
import { Term } from "./Term";
import { useState } from "react";
import { Panel } from "./Shell";
import { api } from "../lib/api";
import { num, unitFmt } from "../lib/hub";

interface Row { key: string; name: string; unit: string; signals: number; open: number; n: number; win_pct: number | null; rr: number | null; total: number | null; worst: number | null; best: number | null; state: string; enabled: boolean }
interface Rep { period: string; since: string; until: string; rows: Row[]; total_r: { n: number; win_pct: number | null; rr: number | null; total: number | null; worst: number | null }; signals: number; open: number; note: string; disclaimer: string }

const P = [["dan", "Dnevno"], ["tjedan", "Tjedno"], ["mjesec", "Mjesečno"], ["godina", "Godišnje"]] as const;

/** Signali → Izvješće: every strategy's signals, win rate, R:R and result for the day, week, month or year. */
export function SignalReport() {
  const [p, setP] = useState<string>("dan");
  const { data, isLoading, error } = useQuery({ queryKey: ["signal-report", p], queryFn: () => api<Rep>(`/api/signals/report?period=${p}`), refetchInterval: 120_000 });
  const t = data?.total_r;
  return (
    <Panel title="Izvješće signala" sub={data ? `${new Date(data.since).toLocaleDateString("hr-HR")} – ${new Date(data.until).toLocaleDateString("hr-HR")}` : "…"} style={{ marginBottom: 16 }}>
      <div className="seg" style={{ marginBottom: 12 }}>
        {P.map(([k, l]) => <button key={k} className={p === k ? "on" : ""} onClick={() => setP(k)}>{l}</button>)}
      </div>
      {error ? <div className="nodata">nema podataka: {(error as Error).message}</div> : null}
      {isLoading ? <div className="nodata">Učitavanje…</div> : null}
      {data ? (
        <div data-testid="signal-report">
          <div className="stats5">
            <div><div className="l">Signala</div><div className="v">{data.signals}</div><div className="s">{data.open} aktivnih</div></div>
            <div><div className="l">Zatvoreno (R)</div><div className="v">{t?.n ?? 0}</div><div className="s">strategije u R</div></div>
            <div><div className="l"><Term k="winrate">Winrate</Term></div><div className="v">{t?.win_pct == null ? "—" : `${num(t.win_pct)} %`}</div></div>
            <div><div className="l"><Term k="rr">Prosj. R:R</Term></div><div className="v">{t?.rr == null ? "—" : `1:${num(t.rr, 2)}`}</div></div>
            <div><div className="l">Rezultat</div><div className={`v ${(t?.total ?? 0) >= 0 ? "up" : "down"}`}>{unitFmt(t?.total, "R", 1)}</div><div className="s">najgori {unitFmt(t?.worst, "R", 1)}</div></div>
          </div>
          {data.rows.length ? (
            <div className="qf-scroll" style={{ marginTop: 14 }}>
              <table className="t">
                <thead><tr><th>Strategija</th><th className="n">Signala</th><th className="n">Aktivno</th><th className="n">Zatvoreno</th><th className="n">Winrate</th><th className="n">R:R</th><th className="n">Rezultat</th><th className="n">Najgori</th><th>Stanje</th></tr></thead>
                <tbody>{data.rows.map((r) => (
                  <tr key={r.key} style={{ opacity: r.enabled ? 1 : 0.6 }}>
                    <td>{r.name}{r.enabled ? "" : <span className="dim small"> · push isključen</span>}</td>
                    <td className="n">{r.signals}</td><td className="n">{r.open}</td><td className="n">{r.n}</td>
                    <td className="n">{r.win_pct == null ? "—" : `${num(r.win_pct)} %`}</td>
                    <td className="n">{r.rr == null ? "—" : `1:${num(r.rr, 2)}`}</td>
                    <td className={`n ${(r.total ?? 0) >= 0 ? "up" : "down"}`}>{unitFmt(r.total, r.unit, 2)}</td>
                    <td className="n down">{unitFmt(r.worst, r.unit, 2)}</td>
                    <td><span className={`tag ${r.state === "u plusu" ? "green" : r.state === "u minusu" ? "red" : ""}`}>{r.state}</span></td>
                  </tr>
                ))}</tbody>
              </table>
            </div>
          ) : <div className="nodata" style={{ marginTop: 12 }}>U ovom razdoblju nema signala na stvarnim podacima.</div>}
          <div className="dim small" style={{ marginTop: 10 }}>{data.note} {data.disclaimer}</div>
        </div>
      ) : null}
    </Panel>
  );
}
