import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState, type ReactNode } from "react";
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
  const groups: [string, (k: string) => boolean][] = [
    ["Moja strategija", (k) => k === "TRADING"],
    ["ICT modeli", (k) => k.startsWith("ICT_")],
    ["Botovi i ostale strategije", (k) => k !== "TRADING" && !k.startsWith("ICT_")],
  ];
  const row = (key: string | number, name: string, tag: ReactNode, desc: ReactNode, checked: boolean, disabled: boolean, onChange: (v: boolean) => void) => (
    <label key={key} className="srow">
      <span style={{ minWidth: 0 }}>
        <span style={{ fontWeight: 600 }}>{name}</span> {tag}
        <div className="dim small">{desc}</div>
      </span>
      <input type="checkbox" className="toggle" checked={checked} disabled={disabled} aria-label={name} onChange={(e) => onChange(e.target.checked)} />
    </label>
  );
  return (
    <Panel title="Odaberi strategije koje ti šalju signale" sub={`uključeno: ${active} · samo push, bez naloga`} style={{ marginBottom: 16 }}>
      <div data-testid="signal-sources">
        {sh ? groups.map(([g, f]) => {
          const items = sh.items.filter((x) => f(x.key));
          if (!items.length) return null;
          const on = items.filter((x) => x.enabled).length;
          return (
            <div key={g} style={{ marginBottom: 14 }}>
              <div className="row between" style={{ marginBottom: 4 }}>
                <span className="eyebrow">{g} <span className="dim">· {on}/{items.length}</span></span>
                {items.length > 2 ? (
                  <span className="row" style={{ gap: 6 }}>
                    <button className="btn sm" disabled={setShared.isPending} onClick={() => setShared.mutate(Object.fromEntries(items.map((x) => [x.key, true])))}>Sve uključi</button>
                    <button className="btn sm" disabled={setShared.isPending} onClick={() => setShared.mutate(Object.fromEntries(items.map((x) => [x.key, false])))}>Sve isključi</button>
                  </span>
                ) : null}
              </div>
              {items.map((s) => row(s.key, s.name, <span className={`tag ${s.status.startsWith("prošao") ? "green" : "amber"}`}>{s.status}</span>, s.desc, s.enabled, setShared.isPending, (v) => setShared.mutate({ [s.key]: v })))}
            </div>
          );
        }) : <div className="nodata">Učitavanje…</div>}
        <div className="eyebrow" style={{ margin: "4px 0 4px" }}>Moje strategije {own ? <span className="dim">(najviše {own.max_active} aktivnih)</span> : null}</div>
        {own && own.items.length ? own.items.map((s) => row(s.id, s.name,
          <span className={`tag ${s.validated ? "green" : "amber"}`}>{s.validated ? "forward prošao" : "NEPOTVRĐENO"}</span>,
          <>{s.symbols.length ? s.symbols.join(", ") : "bez tržišta"} · {s.tf} · backtest {s.oos_pass == null ? (BT[s.backtest_status] ?? s.backtest_status) : s.oos_pass ? "prošao 70/30" : "nije prošao 70/30"}</>,
          s.status === "active", setOwn.isPending, (v) => setOwn.mutate({ id: s.id, status: v ? "active" : "paused" }),
        )) : own ? <div className="dim small">Još nemaš svojih strategija. <Link to="/backtesting">Napravi je iz svojih tradeova →</Link></div> : null}
        {err ? <div className="small" style={{ color: "var(--red)", marginTop: 8 }}>{err}</div> : null}
        <div className="dim small" style={{ marginTop: 10 }}>ICT modeli i Markova strategija nisu prošli test pa su isključeni dok ih sam ne uključiš. Isključena strategija i dalje se računa i prikazuje u feedu, samo ti ne šalje push. Detalji: <Link to="/moje-strategije">Moje strategije</Link> · <Link to="/tocnost">Točnost</Link>.</div>
      </div>
    </Panel>
  );
}
