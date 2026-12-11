import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect, useRef, useState } from "react";
import { api } from "../lib/api";
import { Panel } from "./Shell";

export interface Decision { decision: "usao" | "preskocio" | "propustio"; reason: string | null; tags: string[]; result_r: number | null }
const LABEL: Record<Decision["decision"], string> = { usao: "ušao", preskocio: "preskočio", propustio: "propustio" };
const TAGS = ["strah", "nisam bio tu", "vijesti", "ne slažem se", "premalo R:R", "već u tradeu", "kasno vidio"];

/** Journal on a signal row: took it, skipped it or missed it, and why. A record only. */
export function DecisionCell({ id, d }: { id: number; d: Decision | null | undefined }) {
  const qc = useQueryClient();
  const [open, setOpen] = useState<{ top: number; left: number } | null>(null);
  const [reason, setReason] = useState(d?.reason ?? "");
  const [tags, setTags] = useState<string[]>(d?.tags ?? []);
  const [own, setOwn] = useState(d?.result_r != null ? String(d.result_r) : "");
  const box = useRef<HTMLDivElement>(null);
  useEffect(() => {
    if (!open) return;
    const close = (e: Event) => { if (box.current && e.target instanceof Node && box.current.contains(e.target)) return; setOpen(null); };
    const y0 = window.scrollY;
    const onScroll = () => { if (Math.abs(window.scrollY - y0) > 60) setOpen(null); };
    document.addEventListener("mousedown", close);
    window.addEventListener("scroll", onScroll);
    return () => { document.removeEventListener("mousedown", close); window.removeEventListener("scroll", onScroll); };
  }, [open]);
  const save = useMutation({
    mutationFn: (decision: Decision["decision"]) => api(`/api/trading/signals/${id}/decision`, {
      method: "PUT", body: JSON.stringify({ decision, reason: reason || null, tags, result_r: own.trim() ? Number(own.replace(",", ".")) : null }),
    }),
    onSuccess: () => { setOpen(null); qc.invalidateQueries({ queryKey: ["trading-signals"] }); qc.invalidateQueries({ queryKey: ["discipline"] }); qc.invalidateQueries({ queryKey: ["council"] }); },
  });
  return (
    <div ref={box} onClick={(e) => e.stopPropagation()} style={{ position: "relative" }}>
      <button className={`btn ${d ? (d.decision === "usao" ? "go" : "") : ""}`} style={{ minHeight: 24, fontSize: 11 }} onClick={(e) => {
        const r = e.currentTarget.getBoundingClientRect();
        setOpen(open ? null : { top: Math.min(r.bottom + 4, window.innerHeight - 250), left: Math.max(8, Math.min(r.right - 280, window.innerWidth - 288)) });
      }} data-testid={`decide-${id}`}>
        {d ? LABEL[d.decision] : "zabilježi"}
      </button>
      {open ? (
        <div role="dialog" aria-label="Moja odluka" style={{ position: "fixed", top: open.top, left: open.left, zIndex: 60, width: 280, background: "var(--panel-solid)", border: "1px solid var(--border-2)", borderRadius: 4, padding: 10, boxShadow: "0 8px 24px rgba(0,0,0,.4)", textAlign: "left" }}>
          <div className="small dim">Zašto? (neobavezno)</div>
          <div className="row wrap" style={{ gap: 4, margin: "6px 0" }}>
            {TAGS.map((t) => (
              <button key={t} className={`btn ${tags.includes(t) ? "on" : ""}`} style={{ minHeight: 22, fontSize: 10 }}
                onClick={() => setTags(tags.includes(t) ? tags.filter((x) => x !== t) : [...tags, t])}>{t}</button>
            ))}
          </div>
          <input value={reason} onChange={(e) => setReason(e.target.value)} placeholder="bilješka" aria-label="Razlog" style={{ width: "100%", minHeight: 30 }} />
          <input value={own} onChange={(e) => setOwn(e.target.value)} placeholder="moj rezultat u R (ako se razlikuje)" aria-label="Moj rezultat u R" style={{ width: "100%", minHeight: 30, marginTop: 6 }} />
          <div className="row" style={{ gap: 4, marginTop: 8 }}>
            {(Object.keys(LABEL) as Decision["decision"][]).map((k) => (
              <button key={k} className={`btn ${k === "usao" ? "go" : ""}`} style={{ flex: 1 }} disabled={save.isPending} onClick={() => save.mutate(k)}>{LABEL[k]}</button>
            ))}
          </div>
        </div>
      ) : null}
    </div>
  );
}

interface Disc {
  signals: number; decided: number; undecided: number; counts: Record<string, number>; follow_rate: number | null; closed: number;
  mean_r_all: number | null; mean_r_taken: number | null; mean_r_skipped: number | null; n_taken: number; n_skipped: number;
  top_reasons: { tag: string; n: number }[]; verdict: string; note: string;
}
const r2 = (v: number | null) => (v == null ? "—" : `${v >= 0 ? "+" : ""}${v.toFixed(2)} R`);

/** Did following the signals or your own choices do better? */
export function DisciplinePanel() {
  const { data: d } = useQuery({ queryKey: ["discipline"], queryFn: () => api<Disc>("/api/trading/discipline") });
  return (
    <Panel title="Disciplina" sub="tvoje odluke uz signale">
      {!d ? <div className="nodata">Učitavanje…</div> : (
        <div data-testid="discipline">
          <div className="kpis" style={{ border: "1px solid var(--border)", borderRadius: 4 }}>
            <div className="kpi"><div className="l">Zabilježeno</div><div className="v">{d.decided}<small>/{d.signals}</small></div><div className="s">ušao {d.counts.usao ?? 0} · preskočio {d.counts.preskocio ?? 0} · propustio {d.counts.propustio ?? 0}</div></div>
            <div className="kpi"><div className="l">Svi signali</div><div className="v">{r2(d.mean_r_all)}</div><div className="s">Ø po signalu ({d.closed})</div></div>
            <div className="kpi"><div className="l">Moji tradeovi</div><div className={`v ${(d.mean_r_taken ?? 0) >= 0 ? "up" : "down"}`}>{r2(d.mean_r_taken)}</div><div className="s">Ø ({d.n_taken})</div></div>
            <div className="kpi"><div className="l">Preskočeni</div><div className="v">{r2(d.mean_r_skipped)}</div><div className="s">Ø ({d.n_skipped})</div></div>
          </div>
          <div className="summary info" style={{ marginTop: 10, display: "block" }}>{d.verdict}</div>
          {d.top_reasons.length ? <div className="small muted" style={{ marginTop: 8 }}>Najčešći razlozi preskakanja: {d.top_reasons.map((r) => `${r.tag} (${r.n})`).join(", ")}</div> : null}
          <div className="dim small" style={{ marginTop: 6 }}>{d.note}</div>
        </div>
      )}
    </Panel>
  );
}
