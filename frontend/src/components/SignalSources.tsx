import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { Link } from "react-router-dom";
import { api } from "../lib/api";
import { Panel } from "./Shell";

interface Shared { key: string; name: string; desc: string; status: string; enabled: boolean }
interface Own { id: number; name: string; status: "draft" | "active" | "paused"; symbols: string[]; tf: string; oos_pass: boolean | null; backtest_status: string; validated: boolean }

const BT: Record<string, string> = { none: "nije pokrenut", running: "u tijeku", error: "greška", ok: "gotov" };

/** Signali → Tehnika: the user picks which strategies send them signal pushes. Signals only, never orders. */
export function SignalSources() {
  const qc = useQueryClient();
  const [err, setErr] = useState<string | null>(null);
  const { data: sh } = useQuery({ queryKey: ["signal-sources"], queryFn: () => api<{ items: Shared[] }>("/api/trading/signal-sources") });
  const { data: own } = useQuery({ queryKey: ["my-strategies"], queryFn: () => api<{ items: Own[]; max_active: number }>("/api/strategies") });
  const setShared = useMutation({
    mutationFn: (b: Record<string, boolean>) => api<{ items: Shared[] }>("/api/trading/signal-sources", { method: "PUT", body: JSON.stringify({ sources: b }) }),
    onMutate: (b) => qc.setQueryData<{ items: Shared[] }>(["signal-sources"], (old) => old && { items: old.items.map((x) => (x.key in b ? { ...x, enabled: b[x.key] } : x)) }),
    onSuccess: (d) => { setErr(null); qc.setQueryData(["signal-sources"], d); },
    onError: (e) => { setErr((e as Error).message); qc.invalidateQueries({ queryKey: ["signal-sources"] }); },
  });
  const setOwn = useMutation({
    mutationFn: ({ id, status }: { id: number; status: string }) => api(`/api/strategies/${id}`, { method: "PATCH", body: JSON.stringify({ status }) }),
    onSuccess: () => { setErr(null); qc.invalidateQueries({ queryKey: ["my-strategies"] }); },
    onError: (e) => setErr((e as Error).message),
  });
  const active = (sh?.items.filter((x) => x.enabled).length ?? 0) + (own?.items.filter((x) => x.status === "active").length ?? 0);
  return (
    <Panel title="Strategije koje mi šalju signale" sub={`uključeno: ${active} · samo push, bez naloga`} style={{ marginBottom: 16 }}>
      <div data-testid="signal-sources">
        <div className="eyebrow" style={{ marginBottom: 6 }}>Zajedničke strategije</div>
        {sh ? sh.items.map((s) => (
          <label key={s.key} className="row" style={{ gap: 10, padding: "8px 0", borderBottom: "1px solid var(--border)", alignItems: "flex-start", cursor: "pointer" }}>
            <input type="checkbox" checked={s.enabled} disabled={setShared.isPending} aria-label={s.name}
              onChange={(e) => setShared.mutate({ [s.key]: e.target.checked })} style={{ marginTop: 3, width: 18, height: 18, minWidth: 18, flex: "0 0 18px", padding: 0, accentColor: "var(--green)" }} />
            <span style={{ minWidth: 0 }}>
              <span style={{ fontWeight: 600 }}>{s.name}</span> <span className={`tag ${s.status.startsWith("prošao") ? "green" : "amber"}`}>{s.status}</span>
              <div className="dim small">{s.desc}</div>
            </span>
          </label>
        )) : <div className="nodata">Učitavanje…</div>}
        <div className="eyebrow" style={{ margin: "14px 0 6px" }}>Moje strategije {own ? <span className="dim">(najviše {own.max_active} aktivnih)</span> : null}</div>
        {own && own.items.length ? own.items.map((s) => (
          <label key={s.id} className="row" style={{ gap: 10, padding: "8px 0", borderBottom: "1px solid var(--border)", alignItems: "flex-start", cursor: "pointer" }}>
            <input type="checkbox" checked={s.status === "active"} disabled={setOwn.isPending} aria-label={s.name}
              onChange={(e) => setOwn.mutate({ id: s.id, status: e.target.checked ? "active" : "paused" })} style={{ marginTop: 3, width: 18, height: 18, minWidth: 18, flex: "0 0 18px", padding: 0, accentColor: "var(--green)" }} />
            <span style={{ minWidth: 0 }}>
              <span style={{ fontWeight: 600 }}>{s.name}</span>{" "}
              <span className={`tag ${s.validated ? "green" : "amber"}`}>{s.validated ? "forward prošao" : "NEPOTVRĐENO"}</span>
              <div className="dim small">{s.symbols.length ? s.symbols.join(", ") : "bez tržišta"} · {s.tf} · backtest {s.oos_pass == null ? (BT[s.backtest_status] ?? s.backtest_status) : s.oos_pass ? "prošao 70/30" : "nije prošao 70/30"}</div>
            </span>
          </label>
        )) : own ? <div className="dim small">Još nemaš svojih strategija. <Link to="/backtesting">Napravi je iz svojih tradeova →</Link></div> : null}
        {err ? <div className="small" style={{ color: "var(--red)", marginTop: 8 }}>{err}</div> : null}
        <div className="dim small" style={{ marginTop: 10 }}>Isključena strategija i dalje se računa i papirnato mjeri, samo ti ne šalje push. Detalji: <Link to="/moje-strategije">Moje strategije</Link>.</div>
      </div>
    </Panel>
  );
}
