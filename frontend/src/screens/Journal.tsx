import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { DisciplinePanel } from "../components/Discipline";
import { DemoTag, PageHead, Panel } from "../components/Shell";
import { api, del, post } from "../lib/api";
import { pct, useWatchlist, type Guard } from "../lib/desk";
import { fmtPrice } from "../lib/format";
import Portfolio from "./Portfolio";

interface Taken {
  id: number; symbol: string; direction: string; opened_at: string; entry: number; stop: number; target: number | null; size: number | null;
  risk_pct: number; closed_at: string | null; exit_price: number | null; r: number | null; pnl_pct: number | null; note: string | null; status: string;
}
interface TakenResp { items: Taken[]; stats: { n: number; closed: number; open: number; win: number | null; sum_r: number; avg_r: number | null; pnl_pct: number }; guard: Guard }
interface Journal {
  signals: { id: number; symbol: string; direction: string; phase: string; entry: number | null; stop: number | null; result_r: number | null; is_demo: boolean; created_at: string }[];
  paper: { meta: { forward_start?: string; updated_at?: string; data?: Record<string, string> }; summary: Record<string, { name?: string; status?: string; closed?: { n?: number; win?: number | null; mean_r?: number | null } }> };
}

function TradeForm({ onDone }: { onDone: () => void }) {
  const { data: wl } = useWatchlist();
  const [f, setF] = useState({ symbol: "EURUSD", direction: "long", entry: "", stop: "", target: "", size: "", risk_pct: "1", note: "", opened_at: "" });
  const [err, setErr] = useState("");
  const add = useMutation({
    mutationFn: () => post("/api/desk/trades", {
      symbol: f.symbol, direction: f.direction, entry: Number(f.entry), stop: Number(f.stop), target: f.target ? Number(f.target) : null,
      size: f.size ? Number(f.size) : null, risk_pct: Number(f.risk_pct || 1), note: f.note || null, opened_at: f.opened_at ? new Date(f.opened_at).toISOString() : null,
    }),
    onSuccess: () => { setF({ ...f, entry: "", stop: "", target: "", size: "", note: "" }); setErr(""); onDone(); },
    onError: (e) => setErr((e as Error).message),
  });
  const ok = Number(f.entry) > 0 && Number(f.stop) > 0;
  return (
    <div>
      <div className="grid" style={{ gridTemplateColumns: "repeat(5, minmax(0, 1fr))", gap: 8 }}>
        <div><label>Instrument</label><select value={f.symbol} onChange={(e) => setF({ ...f, symbol: e.target.value })}>{(wl?.items ?? [{ symbol: "EURUSD" }]).map((i) => <option key={i.symbol}>{i.symbol}</option>)}</select></div>
        <div><label>Smjer</label><select value={f.direction} onChange={(e) => setF({ ...f, direction: e.target.value })}><option value="long">Kupnja (long)</option><option value="short">Prodaja (short)</option></select></div>
        <div><label>Ulaz</label><input value={f.entry} onChange={(e) => setF({ ...f, entry: e.target.value })} inputMode="decimal" /></div>
        <div><label>Stop loss</label><input value={f.stop} onChange={(e) => setF({ ...f, stop: e.target.value })} inputMode="decimal" /></div>
        <div><label>Cilj (TP)</label><input value={f.target} onChange={(e) => setF({ ...f, target: e.target.value })} inputMode="decimal" /></div>
        <div><label>Veličina (lot / kom)</label><input value={f.size} onChange={(e) => setF({ ...f, size: e.target.value })} inputMode="decimal" /></div>
        <div><label>Rizik % računa</label><input value={f.risk_pct} onChange={(e) => setF({ ...f, risk_pct: e.target.value })} inputMode="decimal" /></div>
        <div><label>Vrijeme ulaza</label><input type="datetime-local" value={f.opened_at} onChange={(e) => setF({ ...f, opened_at: e.target.value })} /></div>
        <div style={{ gridColumn: "span 2" }}><label>Bilješka (zašto si ušao)</label><input value={f.note} onChange={(e) => setF({ ...f, note: e.target.value })} placeholder="npr. D FVG, sweep PDL, CISD M5" /></div>
      </div>
      <div className="row" style={{ marginTop: 10 }}>
        <button className="btn primary" onClick={() => add.mutate()} disabled={!ok || add.isPending}>Spremi trade</button>
        <span className="dim small">Aplikacija ne otvara pozicije: ovdje upisuješ trade koji si sam otvorio kod brokera. Prazno vrijeme = sada.</span>
      </div>
      {err ? <div className="summary bad" style={{ marginTop: 8 }}>{err}</div> : null}
    </div>
  );
}

export default function JournalScreen({ embedded = false }: { embedded?: boolean }) {
  const qc = useQueryClient();
  const { data: t } = useQuery({ queryKey: ["desk", "trades"], queryFn: () => api<TakenResp>("/api/desk/trades"), refetchInterval: 60_000 });
  const { data: j } = useQuery({ queryKey: ["desk", "journal"], queryFn: () => api<Journal>("/api/desk/journal") });
  const [closing, setClosing] = useState<Record<number, string>>({});
  const [showForm, setShowForm] = useState(false);
  const refresh = () => { qc.invalidateQueries({ queryKey: ["desk", "trades"] }); qc.invalidateQueries({ queryKey: ["desk", "status"] }); };
  const close = useMutation({ mutationFn: ({ id, price }: { id: number; price: number }) => api(`/api/desk/trades/${id}/close`, { method: "PUT", body: JSON.stringify({ exit_price: price }) }), onSuccess: refresh });
  const rm = useMutation({ mutationFn: (id: number) => del(`/api/desk/trades/${id}`), onSuccess: refresh });
  const g = t?.guard;
  const s = t?.stats;
  const paper = Object.entries(j?.paper?.summary ?? {});
  return (
    <>
      {embedded ? null : <PageHead eyebrow="RAČUN · TRADEOVI · ULAGANJA · RIZIK" title="Portfelj i dnevnik" lead="Tvoji tradeovi i tvoja ulaganja na jednom mjestu. Limiti rizika računaju se iz tradeova koje ovdje upišeš." />}
      <section className="panel">
        <div className="kpis">
          <div className="kpi"><div className="l">Tradeova</div><div className="v">{s?.n ?? 0}</div><div className="s">{s?.open ?? 0} otvoreno · {s?.closed ?? 0} zatvoreno</div></div>
          <div className="kpi"><div className="l">Win</div><div className="v">{s?.win == null ? "—" : `${Math.round(s.win * 100)} %`}</div></div>
          <div className="kpi"><div className="l">Ukupno R</div><div className={`v ${(s?.sum_r ?? 0) >= 0 ? "up" : "down"}`}>{s?.sum_r?.toFixed(2) ?? "0"}</div><div className="s">Ø {s?.avg_r?.toFixed(2) ?? "—"} R po tradeu</div></div>
          <div className="kpi"><div className="l">Rezultat</div><div className={`v ${(s?.pnl_pct ?? 0) >= 0 ? "up" : "down"}`}>{(s?.pnl_pct ?? 0).toFixed(2)} %</div><div className="s">računa (R × rizik %)</div></div>
          <div className="kpi"><div className="l">Danas rizik</div><div className="v">{g ? pct(g.used_today, 1) : "—"}<small> / 2 %</small></div><div className="bar"><i style={{ width: `${Math.min(100, ((g?.used_today ?? 0) / 0.02) * 100)}%` }} /></div></div>
          <div className="kpi"><div className="l">Ovaj tjedan</div><div className="v">{g ? pct(g.used_week, 1) : "—"}<small> / 5 %</small></div></div>
          <div className="kpi"><div className="l">Novi trade</div><div className={`v ${g?.allowed ? "up" : "down"}`} style={{ fontSize: 17, marginTop: 10 }}>{g ? (g.allowed ? "DOZVOLJEN" : "PAUZA") : "—"}</div><div className="s">{g?.reason} · gubitaka zaredom {g?.consecutive_losses ?? 0}/3</div></div>
        </div>
      </section>

      <div style={{ marginTop: 16 }}><DisciplinePanel /></div>
      <Panel title="Moji tradeovi" sub="koje sam stvarno uzeo" style={{ marginTop: 16 }} right={<button className="btn primary" onClick={() => setShowForm(!showForm)}>{showForm ? "Zatvori obrazac" : "+ Dodaj trade"}</button>}>
        {showForm ? <div style={{ marginBottom: 14 }}><TradeForm onDone={() => { refresh(); setShowForm(false); }} /></div> : null}
        {t?.items.length ? (
          <table className="t">
            <thead><tr><th>Otvoren</th><th>Instrument</th><th>Smjer</th><th className="n">Ulaz</th><th className="n">Stop</th><th className="n">Cilj</th><th className="n">Rizik</th><th>Izlaz</th><th className="n">R</th><th className="n">%</th><th>Bilješka</th><th /></tr></thead>
            <tbody>
              {t.items.map((x) => (
                <tr key={x.id}>
                  <td className="mono small">{new Date(x.opened_at).toLocaleString("hr-HR")}</td><td><b>{x.symbol}</b></td>
                  <td className={x.direction === "long" ? "up" : "down"}>{x.direction === "long" ? "KUPNJA" : "PRODAJA"}</td>
                  <td className="n">{fmtPrice(x.entry)}</td><td className="n">{fmtPrice(x.stop)}</td><td className="n">{fmtPrice(x.target)}</td><td className="n">{x.risk_pct} %</td>
                  <td>
                    {x.closed_at ? <span className="mono small">{fmtPrice(x.exit_price)}</span> : (
                      <span className="row" style={{ gap: 4 }}>
                        <input placeholder="cijena izlaza" value={closing[x.id] ?? ""} onChange={(e) => setClosing({ ...closing, [x.id]: e.target.value })} style={{ width: 110, minHeight: 28 }} aria-label="Cijena izlaza" />
                        <button className="btn" disabled={!Number(closing[x.id])} onClick={() => close.mutate({ id: x.id, price: Number(closing[x.id]) })}>Zatvori</button>
                        {x.target ? <button className="btn go" title="Zatvori na cilju" onClick={() => close.mutate({ id: x.id, price: x.target! })}>TP</button> : null}
                        <button className="btn" title="Zatvori na stopu" onClick={() => close.mutate({ id: x.id, price: x.stop })} style={{ color: "var(--red)" }}>SL</button>
                      </span>
                    )}
                  </td>
                  <td className={`n ${(x.r ?? 0) >= 0 ? "up" : "down"}`}>{x.r == null ? "otvoren" : `${x.r > 0 ? "+" : ""}${x.r}`}</td>
                  <td className={`n ${(x.pnl_pct ?? 0) >= 0 ? "up" : "down"}`}>{x.pnl_pct == null ? "—" : `${x.pnl_pct > 0 ? "+" : ""}${x.pnl_pct} %`}</td>
                  <td className="small muted" style={{ whiteSpace: "normal", maxWidth: 200 }}>{x.note}</td>
                  <td className="n"><button className="btn" onClick={() => { if (window.confirm("Obrisati trade?")) rm.mutate(x.id); }} aria-label="Obriši">✕</button></td>
                </tr>
              ))}
            </tbody>
          </table>
        ) : <div className="nodata">još nema upisanih tradeova — klikni „+ Dodaj trade“</div>}
      </Panel>

      <div className="legacy" style={{ marginTop: 16, maxWidth: "none" }}>
        <div className="eyebrow" style={{ marginBottom: 8 }}>Moja ulaganja (dionice, ETF, kripto, zlato)</div>
        <Portfolio />
      </div>

      <div className="grid g2" style={{ marginTop: 16 }}>
        <Panel title="Signali strategije" sub="automatski, nisu tvoji tradeovi">
          {j?.signals?.length ? (
            <table className="t">
              <tbody>
                {j.signals.slice(0, 12).map((x) => (
                  <tr key={x.id}><td className="mono small">{new Date(x.created_at).toLocaleString("hr-HR")}</td><td>{x.symbol} <DemoTag show={x.is_demo} /></td><td className={x.direction === "long" ? "up" : "down"}>{x.direction.toUpperCase()}</td><td className="small">{x.phase}</td><td className="n">{fmtPrice(x.entry)}</td></tr>
                ))}
              </tbody>
            </table>
          ) : <div className="nodata">nema signala</div>}
        </Panel>
        <Panel title="Papirnato trgovanje" sub={`forward test od ${j?.paper?.meta?.forward_start?.slice(0, 10) ?? "—"}`}>
          <table className="t">
            <thead><tr><th>Strategija</th><th className="n">Zatvoreno</th><th className="n">Win</th><th className="n">Ø R</th></tr></thead>
            <tbody>
              {paper.slice(0, 12).map(([k, v]) => (
                <tr key={k}><td className="small">{v.name ?? k}{v.status && v.status !== "ok" ? <div className="dim small">{v.status}</div> : null}</td><td className="n">{v.closed?.n ?? 0}</td><td className="n">{v.closed?.win == null ? "—" : `${Math.round(v.closed.win * 100)} %`}</td><td className="n">{v.closed?.mean_r == null ? "—" : v.closed.mean_r.toFixed(2)}</td></tr>
              ))}
            </tbody>
          </table>
        </Panel>
      </div>
    </>
  );
}
