import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { PageHead, Panel } from "../components/Shell";
import { api, post } from "../lib/api";

interface Job {
  job: string; label: string; status: string; expect_s: number; last_run: number | null; last_ok: number | null;
  duration: number | null; runs: number; fails: number; streak_fail: number; last_error: string | null;
}
interface Sys {
  jobs: Job[]; summary: Record<string, number>; worker_started: number | null;
  signals_per_day: { day: string; shared: number; users: number }[];
  users: number; active_strategies: number; backups: { file: string; bytes: number; at: string }[];
  note: string; is_admin: boolean;
}

interface Mt5Row {
  symbol: string; status: string; broker_symbol?: string; server?: string; bars?: number; first?: string; last?: string;
  received_at?: string; spread_median_30d?: number | null; spread_p90_30d?: number | null; model_spread?: number; ratio_to_model?: number | null;
}
interface Mt5 { symbols: Mt5Row[]; note: string; disclaimer: string }

const num = (x: number | null | undefined) => (x === null || x === undefined ? "—" : x < 0.01 ? x.toPrecision(2) : x.toFixed(2));

function Mt5Panel() {
  const { data: m } = useQuery({ queryKey: ["mt5"], queryFn: () => api<Mt5>("/api/mt5/status"), refetchInterval: 120_000 });
  if (!m) return null;
  const any = m.symbols.some((r) => r.status === "ok");
  return (
    <Panel title="MT5 demo podaci" sub="samo čitanje · bez naloga" right="spread brokera vs. backtest">
      <div data-testid="mt5">
        {any ? (
          <div style={{ overflowX: "auto" }}>
            <table className="t">
              <thead><tr><th>Simbol</th><th>Kod brokera</th><th className="n">Svijeća M1</th><th>Zadnja svijeća (UTC)</th><th className="n">Spread medijan 30 d</th><th className="n">p90</th><th className="n">Backtest</th><th className="n">Omjer</th></tr></thead>
              <tbody>
                {m.symbols.map((r) => r.status === "ok" ? (
                  <tr key={r.symbol}>
                    <td>{r.symbol}</td><td className="mono small">{r.broker_symbol}</td><td className="n">{r.bars}</td>
                    <td className="small">{r.last?.slice(0, 16)}</td><td className="n">{num(r.spread_median_30d)}</td><td className="n">{num(r.spread_p90_30d)}</td>
                    <td className="n">{num(r.model_spread)}</td>
                    <td className={`n ${r.ratio_to_model && r.ratio_to_model > 1 ? "down" : ""}`}>{r.ratio_to_model ? `${r.ratio_to_model.toFixed(2)}×` : "—"}</td>
                  </tr>
                ) : (
                  <tr key={r.symbol}><td>{r.symbol}</td><td colSpan={7} className="dim small">nema podataka</td></tr>
                ))}
              </tbody>
            </table>
          </div>
        ) : <div className="nodata">Nema podataka. Pokreni MT5 most na Windows računalu (upute u docs/MT5_BRIDGE.md).</div>}
        <div className="dim small" style={{ marginTop: 8 }}>{m.note} Omjer &gt; 1 znači da je stvarni spread veći od onoga koji koriste backtestovi. {m.disclaimer}</div>
      </div>
    </Panel>
  );
}

const TAG: Record<string, string> = { radi: "green", kasni: "amber", "greška": "red", "čeka prvo pokretanje": "" };

function ago(ts: number | null): string {
  if (!ts) return "nikad";
  const s = Math.max(0, Math.round(Date.now() / 1000 - ts));
  if (s < 90) return `prije ${s} s`;
  if (s < 5400) return `prije ${Math.round(s / 60)} min`;
  if (s < 172800) return `prije ${Math.round(s / 3600)} h`;
  return `prije ${Math.round(s / 86400)} dana`;
}
const every = (s: number) => (s < 3600 ? `${Math.round(s / 60)} min` : s < 172800 ? `${Math.round(s / 3600)} h` : `${Math.round(s / 86400)} d`);

export function SystemScreen() {
  const qc = useQueryClient();
  const { data: d, isLoading, error } = useQuery({ queryKey: ["system"], queryFn: () => api<Sys>("/api/system"), refetchInterval: 60_000 });
  const bk = useMutation({ mutationFn: () => post<{ file: string; bytes: number }>("/api/system/backup"), onSuccess: () => qc.invalidateQueries({ queryKey: ["system"] }) });
  const max = Math.max(1, ...(d?.signals_per_day ?? []).map((x) => x.shared + x.users));
  return (
    <>
      <PageHead eyebrow="SUSTAV · ZDRAVLJE" title="Zdravlje sustava"
        lead="Forward test vrijedi samo ako je worker radio svaki dan. Ovdje se vidi kad je koji posao zadnji put uspio, koliko je grešaka bilo i postoji li backup baze." />
      {isLoading ? <div className="nodata">Učitavam…</div> : null}
      {error ? <div className="summary bad">Ne mogu pročitati stanje sustava: {String((error as Error).message)}</div> : null}
      {d ? (
        <>
          <section className="panel">
            <div className="kpis">
              <div className="kpi"><div className="l" style={{ color: "var(--green)" }}>Radi</div><div className="v">{d.summary["radi"] ?? 0}</div><div className="s">poslova u roku</div></div>
              <div className="kpi"><div className="l" style={{ color: "var(--amber)" }}>Kasni</div><div className="v">{d.summary["kasni"] ?? 0}</div><div className="s">duže od normalnog razmaka</div></div>
              <div className="kpi"><div className="l" style={{ color: "var(--red)" }}>Greška</div><div className="v">{d.summary["greška"] ?? 0}</div><div className="s">3+ neuspjeha zaredom</div></div>
              <div className="kpi"><div className="l">Worker pokrenut</div><div className="v small">{ago(d.worker_started)}</div><div className="s">korisnika {d.users} · aktivnih strategija {d.active_strategies}</div></div>
            </div>
          </section>
          <Panel title="Poslovi workera" sub="status po poslu" right={d.note}>
            <div style={{ overflowX: "auto" }}>
              <table className="t" data-testid="jobs">
                <thead><tr><th>Posao</th><th>Status</th><th>Zadnji uspjeh</th><th className="n">Normalno svakih</th><th className="n">Trajanje</th><th className="n">Pokretanja</th><th className="n">Greške</th><th>Zadnja greška</th></tr></thead>
                <tbody>
                  {d.jobs.map((j) => (
                    <tr key={j.job}>
                      <td>{j.label} <span className="dim mono small">{j.job}</span></td>
                      <td><span className={`tag ${TAG[j.status] ?? ""}`}>{j.status}</span></td>
                      <td className="small">{ago(j.last_ok)}</td>
                      <td className="n small">{every(j.expect_s)}</td>
                      <td className="n small">{j.duration === null ? "—" : `${j.duration} s`}</td>
                      <td className="n">{j.runs}</td>
                      <td className={`n ${j.fails ? "down" : ""}`}>{j.fails}</td>
                      <td className="small muted" style={{ whiteSpace: "normal", maxWidth: 320 }}>{j.last_error ?? "—"}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </Panel>
          <Panel title="Signali po danu" sub="zadnjih 15 dana" right="zajednički · korisnički">
            <div style={{ display: "flex", alignItems: "flex-end", gap: 4, height: 120 }}>
              {d.signals_per_day.map((x) => (
                <div key={x.day} title={`${x.day}: zajednički ${x.shared}, korisnički ${x.users}`} style={{ flex: 1, display: "flex", flexDirection: "column", justifyContent: "flex-end", height: "100%" }}>
                  <div style={{ height: `${(x.users / max) * 100}%`, background: "var(--accent, #6aa9ff)" }} />
                  <div style={{ height: `${(x.shared / max) * 100}%`, background: "var(--muted, #888)", opacity: 0.6 }} />
                </div>
              ))}
            </div>
            <div className="row dim small" style={{ justifyContent: "space-between", marginTop: 4 }}>
              <span>{d.signals_per_day[0]?.day}</span><span>{d.signals_per_day.at(-1)?.day}</span>
            </div>
            {d.signals_per_day.every((x) => x.shared + x.users === 0) ? <div className="dim small">nema signala u zadnjih 15 dana (nema podataka)</div> : null}
          </Panel>
          <Mt5Panel />
          {d.is_admin ? (
            <Panel title="Backup baze" sub="svaki dan u 02:19 UTC, čuva se 30 zadnjih" right={<button className="btn" disabled={bk.isPending} onClick={() => bk.mutate()}>{bk.isPending ? "Radim…" : "Napravi backup sada"}</button>}>
              {bk.isSuccess ? <div className="summary good" style={{ marginBottom: 8 }}>Spremljeno: {bk.data.file} ({Math.round(bk.data.bytes / 1024)} kB)</div> : null}
              {bk.isError ? <div className="summary bad" style={{ marginBottom: 8 }}>{String((bk.error as Error).message)}</div> : null}
              {d.backups.length ? (
                <table className="t"><thead><tr><th>Datoteka</th><th>Vrijeme</th><th className="n">Veličina</th></tr></thead>
                  <tbody>{d.backups.map((b) => <tr key={b.file}><td className="mono small">{b.file}</td><td className="small">{new Date(b.at).toLocaleString("hr-HR")}</td><td className="n small">{Math.round(b.bytes / 1024)} kB</td></tr>)}</tbody>
                </table>
              ) : <div className="nodata">Još nema backupa.</div>}
              <div className="dim small" style={{ marginTop: 8 }}>Vraćanje (samo u praznu bazu nakon <span className="mono">alembic upgrade head</span>): <span className="mono">python -m app.services.ops restore lab/output/backups/&lt;datoteka&gt;</span>. Tržišni podaci (svijeće, vijesti) se ne spremaju jer se ponovno dohvaćaju.</div>
            </Panel>
          ) : null}
        </>
      ) : null}
    </>
  );
}
