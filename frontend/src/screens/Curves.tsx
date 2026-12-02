import { useQuery } from "@tanstack/react-query";
import { useEffect, useMemo, useRef, useState } from "react";
import { api } from "../lib/api";
import { int, type Curve, type CurvesView } from "../lib/desk";

const OUTCOME_COLOR: Record<Curve["outcome"], string> = {
  pala_oos: "#8A93A1",
  ispod_praga: "#E9A94A",
  prosla_filter: "#E9A94A",
  odobrena: "#6EE7A0",
  test_tece: "#FFFFFF",
};
const OUTCOME_LABEL: Record<Curve["outcome"], string> = {
  pala_oos: "pala u OOS", ispod_praga: "ispod praga", prosla_filter: "prošla filter", odobrena: "odobrena", test_tece: "test teče",
};
const KIND_COLOR: Record<string, string> = { ict: "#E9A94A", orderflow: "#4F8FD6", proboj: "#FB7185", trend: "#6EE7A0", ostalo: "#B4BCC8" };
const KIND_LABEL: Record<string, string> = { ict: "ICT / Quarterly", orderflow: "orderflow", proboj: "proboj / ORB", trend: "trend", ostalo: "ostalo" };

export default function Curves() {
  const { data } = useQuery({ queryKey: ["desk", "curves"], queryFn: () => api<CurvesView>("/api/desk/curves") });
  const [mode, setMode] = useState<"outcome" | "kind">("outcome");
  const [market, setMarket] = useState("sve");
  const [hover, setHover] = useState<{ c: Curve; x: number; y: number } | null>(null);
  const wrap = useRef<HTMLDivElement>(null);
  const cv = useRef<HTMLCanvasElement>(null);
  const curves = useMemo(() => (data?.curves ?? []).filter((c) => market === "sve" || c.market === market), [data, market]);
  const geom = useRef<{ w: number; h: number; split: number; y: (v: number) => number } | null>(null);

  useEffect(() => {
    const el = cv.current;
    const box = wrap.current;
    if (!el || !box || !curves.length) return;
    const draw = () => {
      const w = box.clientWidth;
      const h = box.clientHeight;
      const dpr = window.devicePixelRatio || 1;
      el.width = w * dpr;
      el.height = h * dpr;
      el.style.width = `${w}px`;
      el.style.height = `${h}px`;
      const ctx = el.getContext("2d")!;
      ctx.scale(dpr, dpr);
      ctx.clearRect(0, 0, w, h);
      const split = w * 0.62;
      const vals = curves.flatMap((c) => [...c.is, ...(c.oos ?? [])]);
      const lo = Math.min(...vals);
      const hi = Math.max(...vals, 1);
      const pad = 34;
      const y = (v: number) => pad + (1 - (v - lo) / (hi - lo || 1)) * (h - pad * 2);
      geom.current = { w, h, split, y };
      ctx.strokeStyle = "#1A1F26";
      ctx.setLineDash([3, 4]);
      ctx.beginPath(); ctx.moveTo(split, 0); ctx.lineTo(split, h); ctx.stroke();
      ctx.beginPath(); ctx.moveTo(0, y(0)); ctx.lineTo(w, y(0)); ctx.stroke();
      ctx.setLineDash([]);
      const order = [...curves].sort((a, b) => (a.outcome === "ispod_praga" ? -1 : 0) - (b.outcome === "ispod_praga" ? -1 : 0));
      for (const c of order) {
        const col = mode === "outcome" ? OUTCOME_COLOR[c.outcome] : KIND_COLOR[c.kind] ?? "#B4BCC8";
        const strong = c.outcome !== "ispod_praga";
        ctx.strokeStyle = col;
        ctx.globalAlpha = strong ? 0.95 : 0.16;
        ctx.lineWidth = strong ? 1.6 : 0.8;
        ctx.beginPath();
        c.is.forEach((v, i) => {
          const x = (i / (c.is.length - 1)) * split;
          if (i) ctx.lineTo(x, y(v)); else ctx.moveTo(x, y(v));
        });
        if (c.oos) {
          c.oos.forEach((v, i) => ctx.lineTo(split + (i / (c.oos!.length - 1)) * (w - split - 8), y(v)));
        }
        ctx.stroke();
      }
      ctx.globalAlpha = 1;
    };
    draw();
    const ro = new ResizeObserver(draw);
    ro.observe(box);
    return () => ro.disconnect();
  }, [curves, mode]);

  const onMove = (e: React.MouseEvent) => {
    const g = geom.current;
    if (!g || !curves.length) return;
    const r = (e.target as HTMLElement).getBoundingClientRect();
    const mx = e.clientX - r.left;
    const my = e.clientY - r.top;
    let best: Curve | null = null;
    let bd = 1e9;
    for (const c of curves) {
      let v: number | undefined;
      if (mx <= g.split) v = c.is[Math.round((mx / g.split) * (c.is.length - 1))];
      else if (c.oos) v = c.oos[Math.round(((mx - g.split) / (g.w - g.split - 8)) * (c.oos.length - 1))];
      if (v === undefined) continue;
      const d = Math.abs(g.y(v) - my);
      if (d < bd) { bd = d; best = c; }
    }
    setHover(best && bd < 12 ? { c: best, x: mx, y: my } : null);
  };

  const s = data?.stats;
  return (
    <>
      <div className="page-head">
        <div>
          <div className="eyebrow">LABORATORIJ · KRIVULJE KAPITALA</div>
          <h1 style={{ whiteSpace: "nowrap" }}>Što je preživjelo neviđene podatke</h1>
        </div>
      </div>
      <div className="row wrap" style={{ justifyContent: "flex-end", marginTop: -8, marginBottom: 12 }}>
          <div className="seg">
            {["sve", "fx", "crypto", "gold"].map((m) => <button key={m} className={market === m ? "on" : ""} onClick={() => setMarket(m)}>{m === "sve" ? "SVE" : m === "fx" ? "FX" : m === "crypto" ? "KRIPTO" : "ZLATO"}</button>)}
          </div>
          <button className={`btn mono ${mode === "outcome" ? "on" : ""}`} onClick={() => setMode("outcome")}>Boja po ishodu</button>
          <button className={`btn mono ${mode === "kind" ? "on" : ""}`} onClick={() => setMode("kind")}>Boja po vrsti ideje</button>
          <button className="btn mono on" title="Svi spremljeni rezultati uključuju spread i slippage">S troškovima</button>
          <button className="btn mono" disabled title="Rezultati bez troškova nisu spremljeni (nema podataka)">Bez troškova</button>
      </div>
      <div className="summary info" style={{ marginBottom: 12, display: "block" }}>
        <b>Kako čitati:</b> svaka linija je jedna testirana strategija, u R (1 R = iznos rizika po tradeu). Lijevo je razdoblje na
        kojem je strategija razvijana (IS), desno neviđeno razdoblje (OOS). Sve linije se sastaju u nuli na granici. Linija koja
        lijevo raste, a desno pada, bila je samo prilagođena prošlosti. Dobra strategija raste i desno. Ovdje gotovo sve padaju već
        lijevo, i to je pošten rezultat.
      </div>
      <section className="panel">
        <div className="ph">
          <span><span className="sq">▪</span>Krivulje kapitala <span className="sub">· {int(curves.length)} konfiguracija s ≥ 30 tradeova</span></span>
          <span className="r">svaka linija u R jedinicama · sve linije u 0 na granici IS/OOS</span>
        </div>
        <div className="row between mono" style={{ padding: "6px 16px 0", fontSize: 10, letterSpacing: ".12em", color: "var(--dim)" }}>
          <span>IN-SAMPLE (IS) · VIĐENO (TRAIN + VALIDACIJA)</span><span>OUT-OF-SAMPLE (OOS) · NIKAD VIĐENO</span>
        </div>
        <div ref={wrap} style={{ position: "relative", height: 460, margin: "0 8px" }} onMouseMove={onMove} onMouseLeave={() => setHover(null)}>
          <canvas ref={cv} aria-label="Krivulje kapitala svih testiranih konfiguracija" />
          {hover ? (
            <div style={{ position: "absolute", left: Math.min(hover.x + 14, (wrap.current?.clientWidth ?? 600) - 260), top: hover.y + 10, width: 240,
              background: "#10141A", border: "1px solid var(--border-2)", borderRadius: 4, padding: "8px 10px", pointerEvents: "none" }} className="mono small">
              <div style={{ color: "var(--text)" }}>{hover.c.id} · {hover.c.market.toUpperCase()}</div>
              <div className="muted">krug {hover.c.round} · {KIND_LABEL[hover.c.kind]} · n {hover.c.n_is}</div>
              <div className="muted">Ø R IS {hover.c.mean_r_is.toFixed(3)}{hover.c.mean_r_oos !== null ? ` · OOS ${hover.c.mean_r_oos.toFixed(3)}` : ""}</div>
              <div style={{ color: OUTCOME_COLOR[hover.c.outcome] === "#FFFFFF" ? "var(--text)" : OUTCOME_COLOR[hover.c.outcome] }}>{OUTCOME_LABEL[hover.c.outcome].toUpperCase()}</div>
            </div>
          ) : null}
          {!data ? <div className="nodata">Učitavanje…</div> : null}
        </div>
        <div className="row wrap between mono" style={{ padding: "8px 16px 12px", fontSize: 10, color: "var(--muted)", gap: 16 }}>
          <span className="row wrap" style={{ gap: 16 }}>
            {mode === "outcome"
              ? (Object.keys(OUTCOME_LABEL) as Curve["outcome"][]).filter((k) => k !== "prosla_filter").map((k) => (
                  <span key={k}><span style={{ color: OUTCOME_COLOR[k] }}>━</span> {OUTCOME_LABEL[k]}</span>
                ))
              : Object.keys(KIND_LABEL).map((k) => <span key={k}><span style={{ color: KIND_COLOR[k] }}>━</span> {KIND_LABEL[k]}</span>)}
          </span>
          <span>OOS se otvara jednom</span>
        </div>
        <div className="dim small" style={{ padding: "0 16px 12px" }}>{data?.note}</div>
      </section>
      <section className="panel" style={{ marginTop: 16 }}>
        <div className="kpis">
          <div className="kpi"><div className="l">Testirano</div><div className="v">{int(s?.tested)}</div></div>
          <div className="kpi"><div className="l">Prošlo IS filter</div><div className="v">{s?.passed_filter ?? "—"}</div></div>
          <div className="kpi"><div className="l">Ø R IS</div><div className={`v ${(s?.mean_r_is ?? 0) < 0 ? "down" : ""}`}>{s?.mean_r_is?.toFixed(3) ?? "—"}</div></div>
          <div className="kpi"><div className="l">Ø R OOS</div><div className={`v ${(s?.mean_r_oos ?? 0) < 0 ? "down" : ""}`}>{s?.mean_r_oos?.toFixed(3) ?? "—"}</div><div className="s">{s?.oos_n ?? 0} otvorenih testova</div></div>
          <div className="kpi"><div className="l">Udio koji se održava</div><div className="v warn">{s?.held_share == null ? "—" : `${Math.round(s.held_share * 100)} %`}</div></div>
        </div>
      </section>
    </>
  );
}
