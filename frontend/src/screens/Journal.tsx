import { useQuery } from "@tanstack/react-query";
import { PageHead, Panel, Unverified } from "../components/Shell";
import { api } from "../lib/api";
import { pct, type Guard } from "../lib/desk";
import { fmtPrice } from "../lib/format";
import Portfolio from "./Portfolio";

interface Journal {
  guard: Guard; account: number; account_currency: string;
  signals: { id: number; symbol: string; direction: string; phase: string; entry: number | null; stop: number | null; target: number | null; rr: number | null; result_r: number | null; is_demo: boolean; validated: boolean; created_at: string }[];
  closed_n: number; closed_sum_r: number;
  paper: { meta: { forward_start?: string; updated_at?: string; data?: Record<string, string> }; summary: Record<string, { n?: number; mean_r?: number | null; win?: number | null; label?: string }>; trades: { strategy?: string; symbol?: string; r?: number; entry_time?: string; exit_time?: string; direction?: number }[] };
  limits: { per_trade: number; reduced: number; daily: number; weekly: number; pause_after_losses: number };
}

export default function JournalScreen() {
  const { data: j } = useQuery({ queryKey: ["desk", "journal"], queryFn: () => api<Journal>("/api/desk/journal"), refetchInterval: 60_000 });
  const g = j?.guard;
  const ccy = j?.account_currency === "EUR" ? "€" : "$";
  const paperRows = Object.entries(j?.paper.summary ?? {});
  return (
    <>
      <PageHead eyebrow="NOVAC · RIZIK · DNEVNIK" title="Portfelj i dnevnik" lead="Limiti rizika računaju se kodom (ne modelom). Aplikacija ne otvara pozicije: dnevnik bilježi signale i papirnato trgovanje." />
      <section className="panel">
        <div className="kpis">
          <div className="kpi"><div className="l">Račun</div><div className="v">{j ? j.account.toLocaleString("hr-HR") : "—"}<small> {ccy}</small></div><div className="s">mijenja se u Postavkama</div></div>
          <div className="kpi"><div className="l">Rizik po tradeu</div><div className="v">1 %</div><div className="s">0,5 % protiv višeg TF-a / fundamenta</div></div>
          <div className="kpi"><div className="l">Dnevni limit</div><div className="v">{g ? pct(g.used_today, 1) : "—"}<small> / 2 %</small></div><div className="bar"><i style={{ width: `${((g?.used_today ?? 0) / 0.02) * 100}%` }} /></div></div>
          <div className="kpi"><div className="l">Tjedni limit</div><div className="v">{g ? pct(g.used_week, 1) : "—"}<small> / 5 %</small></div><div className="bar"><i style={{ width: `${((g?.used_week ?? 0) / 0.05) * 100}%` }} /></div></div>
          <div className="kpi"><div className="l">Gubitaka zaredom</div><div className={`v ${(g?.consecutive_losses ?? 0) >= 3 ? "down" : ""}`}>{g?.consecutive_losses ?? 0}<small> / 3</small></div><div className="s">pauza nakon 3</div></div>
          <div className="kpi"><div className="l">Novi trade</div><div className={`v ${g?.allowed ? "up" : "down"}`} style={{ fontSize: 18, marginTop: 10 }}>{g ? (g.allowed ? "DOZVOLJEN" : "PAUZA") : "—"}</div><div className="s">{g?.reason}</div></div>
        </div>
      </section>
      <div className="grid g2" style={{ marginTop: 16 }}>
        <Panel title="Dnevnik signala" sub={`${j?.signals.length ?? 0} zadnjih · zatvoreno ${j?.closed_n ?? 0} (Σ ${j?.closed_sum_r.toFixed(2) ?? "0"} R)`} right={<Unverified />}>
          {j?.signals.length ? (
            <table className="t">
              <thead><tr><th>Vrijeme</th><th>Instrument</th><th>Smjer</th><th>Faza</th><th className="n">Ulaz</th><th className="n">Stop</th><th className="n">R</th></tr></thead>
              <tbody>
                {j.signals.slice(0, 30).map((s) => (
                  <tr key={s.id}>
                    <td className="mono small">{new Date(s.created_at).toLocaleString("hr-HR")}</td>
                    <td>{s.symbol} {s.is_demo ? <span className="tag demo">demo</span> : null}</td>
                    <td className={s.direction === "long" ? "up" : "down"}>{s.direction.toUpperCase()}</td>
                    <td className="small">{s.phase}</td>
                    <td className="n">{fmtPrice(s.entry)}</td><td className="n">{fmtPrice(s.stop)}</td>
                    <td className={`n ${(s.result_r ?? 0) >= 0 ? "up" : "down"}`}>{s.result_r === null ? "—" : s.result_r.toFixed(2)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          ) : <div className="nodata">nema signala u dnevniku</div>}
        </Panel>
        <Panel title="Papirnato trgovanje" sub={`forward test od ${j?.paper.meta.forward_start?.slice(0, 10) ?? "—"}`} right={j?.paper.meta.updated_at ? `ažurirano ${new Date(j.paper.meta.updated_at).toLocaleString("hr-HR")}` : ""}>
          {Object.entries(j?.paper.meta.data ?? {}).map(([k, v]) => <div key={k} className={`reason ${String(v).startsWith("ok") ? "good" : "warn"}`}>{k}: {v}</div>)}
          <table className="t" style={{ marginTop: 8 }}>
            <thead><tr><th>Strategija</th><th className="n">Tradeova</th><th className="n">Win</th><th className="n">Ø R</th></tr></thead>
            <tbody>
              {paperRows.slice(0, 12).map(([k, s]) => (
                <tr key={k}><td className="small">{k}</td><td className="n">{s.n ?? 0}</td><td className="n">{s.win == null ? "—" : `${Math.round(s.win * 100)} %`}</td><td className="n">{s.mean_r == null ? "—" : s.mean_r.toFixed(2)}</td></tr>
              ))}
            </tbody>
          </table>
          <div className="dim small" style={{ marginTop: 8 }}>Prosjek se prikazuje kad strategija ima barem 30 tradeova.</div>
        </Panel>
      </div>
      <div className="legacy" style={{ marginTop: 16, maxWidth: "none" }}>
        <Portfolio />
      </div>
    </>
  );
}
