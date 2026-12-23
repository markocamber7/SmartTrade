import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import type { IChartApi, ISeriesApi } from "lightweight-charts";
import { useCallback, useEffect, useRef, useState, type RefObject } from "react";
import { api } from "../lib/api";
import { hitDrawing, paintDrawing, STEP, TOOLS, type Candle, type DrawView, type Drawing, type Pt, type Tool } from "../lib/drawing";
import { fmtPrice } from "../lib/format";

const HERE: Tool[] = ["pointer", "line", "ray", "hline", "rect", "fib", "long", "short", "measure", "note", "erase"];
const uid = () => Math.random().toString(36).slice(2, 10);

/** The analysis chart's drawing tools on any lightweight chart (used by the backtesting replay).
 *  Drawings are saved per user under `storeKey`, separately from the live chart. */
export function DrawLayer({ chartRef, seriesRef, candles, storeKey, passThrough = false }: {
  chartRef: RefObject<IChartApi | null>; seriesRef: RefObject<ISeriesApi<"Candlestick"> | null>; candles: Candle[]; storeKey: string; passThrough?: boolean;
}) {
  const qc = useQueryClient();
  const key = encodeURIComponent(storeKey);
  const { data: dr } = useQuery({ queryKey: ["desk", "drawings", storeKey], queryFn: () => api<{ data: Drawing[] }>(`/api/desk/drawings/${key}`) });
  const save = useMutation({
    mutationFn: (d: Drawing[]) => api(`/api/desk/drawings/${key}`, { method: "PUT", body: JSON.stringify({ data: d }) }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["desk", "drawings", storeKey] }),
  });
  const [drawings, setDrawings] = useState<Drawing[]>([]);
  useEffect(() => setDrawings(dr?.data ?? []), [dr]);
  const [tool, setToolRaw] = useState<Tool>("pointer");
  const [pend, setPend] = useState<Pt[]>([]);
  const [measure, setMeasure] = useState<{ a: Pt; b: Pt } | null>(null);
  const [magnet, setMagnet] = useState(true);
  const [msg, setMsg] = useState<string | null>(null);
  const hoverRef = useRef<Pt | null>(null);
  const cv = useRef<HTMLCanvasElement>(null);
  const active = passThrough ? "pointer" : tool;
  const setTool = (t: Tool) => { setToolRaw(t); setPend([]); setMsg(null); hoverRef.current = null; };
  const store = (next: Drawing[]) => { setDrawings(next); save.mutate(next); };

  const barSec = candles.length > 1 ? candles[candles.length - 1].time - candles[candles.length - 2].time : 60;
  const xOf = useCallback((t: number): number | null => {
    const chart = chartRef.current;
    const n = candles.length;
    if (!chart || !n) return null;
    if (t > candles[n - 1].time) return chart.timeScale().logicalToCoordinate((n - 1 + (t - candles[n - 1].time) / barSec) as never);
    let lo = 0, hi = n - 1;
    while (lo < hi) { const mid = (lo + hi + 1) >> 1; if (candles[mid].time <= t) lo = mid; else hi = mid - 1; }
    return chart.timeScale().logicalToCoordinate(lo as never);
  }, [candles, barSec, chartRef]);
  const yOf = useCallback((p: number) => seriesRef.current?.priceToCoordinate(p) ?? null, [seriesRef]);
  const ptAt = (x: number, y: number): Pt | null => {
    const chart = chartRef.current, s = seriesRef.current, n = candles.length;
    if (!chart || !s || !n) return null;
    const lg = chart.timeScale().coordinateToLogical(x);
    let price: number | null = s.coordinateToPrice(y);
    if (lg === null || price === null) return null;
    const idx = Math.max(0, Math.round(lg));
    if (idx > n - 1) return { time: candles[n - 1].time + (idx - (n - 1)) * barSec, price };
    const c = candles[idx];
    if (magnet) {
      let best: number | null = null, bd = 14;
      for (const v of [c.open, c.high, c.low, c.close]) { const yy = s.priceToCoordinate(v); if (yy !== null && Math.abs(yy - y) < bd) { bd = Math.abs(yy - y); best = v; } }
      if (best !== null) price = best;
    }
    return { time: c.time, price };
  };

  useEffect(() => {
    let raf = 0;
    const paintAll = () => {
      const c = cv.current, parent = c?.parentElement;
      if (!c || !parent) return;
      const w = parent.clientWidth, h = parent.clientHeight, dpr = window.devicePixelRatio || 1;
      if (c.width !== w * dpr || c.height !== h * dpr) { c.width = w * dpr; c.height = h * dpr; c.style.width = `${w}px`; c.style.height = `${h}px`; }
      const ctx = c.getContext("2d")!;
      ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
      ctx.clearRect(0, 0, w, h);
      const right = w - 60;
      ctx.save();
      ctx.beginPath(); ctx.rect(0, 0, right, h - 26); ctx.clip();
      const hov = hoverRef.current;
      const view: DrawView = { xOf, yOf, right, candles, hov };
      for (const d of drawings) paintDrawing(ctx, d, false, view);
      if (pend.length && hov && active !== "measure" && active !== "erase" && active !== "pointer") {
        const t = active as Drawing["type"];
        paintDrawing(ctx, t === "long" || t === "short" ? (pend.length === 1 ? { type: t, p1: pend[0], p2: hov } : { type: t, p1: pend[0], p2: pend[1] }) : { type: t, p1: pend[0], p2: hov }, true, view);
      }
      for (const pp of pend) { const x = xOf(pp.time), y = yOf(pp.price); if (x !== null && y !== null) { ctx.fillStyle = "#E9A94A"; ctx.beginPath(); ctx.arc(x, y, 3, 0, 7); ctx.fill(); } }
      const ms = active === "measure" && pend.length === 1 && hov ? { a: pend[0], b: hov } : measure;
      if (ms) {
        const x1 = xOf(ms.a.time), y1 = yOf(ms.a.price), x2 = xOf(ms.b.time), y2 = yOf(ms.b.price);
        if (x1 !== null && y1 !== null && x2 !== null && y2 !== null) {
          const dp = ms.b.price - ms.a.price;
          ctx.fillStyle = dp >= 0 ? "rgba(110,231,160,.12)" : "rgba(251,113,133,.12)"; ctx.fillRect(x1, y1, x2 - x1, y2 - y1);
          const bars = candles.filter((k) => k.time > Math.min(ms.a.time, ms.b.time) && k.time <= Math.max(ms.a.time, ms.b.time)).length;
          ctx.fillStyle = "#E9ECEF"; ctx.font = "10px JetBrains Mono";
          ctx.fillText(`${dp >= 0 ? "+" : ""}${fmtPrice(dp)} (${((dp / ms.a.price) * 100).toFixed(2)} %) · ${bars} svijeća`, Math.min(x1, x2) + 4, Math.min(y1, y2) - 4);
        }
      }
      ctx.restore();
    };
    const loop = () => { raf = requestAnimationFrame(loop); try { paintAll(); } catch { /* keep drawing next frame */ } };
    raf = requestAnimationFrame(loop);
    return () => cancelAnimationFrame(raf);
  }, [drawings, pend, measure, xOf, yOf, candles, active]);

  const pos = (e: React.MouseEvent) => { const r = cv.current!.getBoundingClientRect(); return [e.clientX - r.left, e.clientY - r.top] as const; };
  const onClick = (e: React.MouseEvent) => {
    if (active === "pointer") return;
    const [x, y] = pos(e);
    if (active === "erase") {
      const view: DrawView = { xOf, yOf, right: (cv.current?.clientWidth ?? 0) - 60, candles, hov: null };
      for (let i = drawings.length - 1; i >= 0; i--) if (hitDrawing(drawings[i], x, y, view)) { store(drawings.filter((_, j) => j !== i)); setMsg("Crtež obrisan."); return; }
      setMsg("Ovdje nema crteža.");
      return;
    }
    const p = ptAt(x, y);
    if (!p) return;
    setMsg(null);
    const commit = (d: Drawing) => store([...drawings, { ...d, id: uid() }]);
    if (active === "hline") { commit({ type: "hline", p1: p }); return; }
    if (active === "note") { const text = window.prompt("Bilješka:"); if (text) commit({ type: "note", p1: p, text: text.slice(0, 200) }); return; }
    const pts = [...pend, p];
    if (active === "long" || active === "short") {
      const dir = active === "long" ? 1 : -1;
      if (pts.length === 2 && (pts[1].price - pts[0].price) * dir >= 0) { setMsg(`Stop za ${active.toUpperCase()} mora biti ${dir > 0 ? "ispod" : "iznad"} ulaza.`); return; }
      if (pts.length === 3 && (pts[2].price - pts[0].price) * dir <= 0) { setMsg(`Cilj za ${active.toUpperCase()} mora biti ${dir > 0 ? "iznad" : "ispod"} ulaza.`); return; }
      if (pts.length < 3) { setPend(pts); return; }
      commit({ type: active, p1: pts[0], p2: { time: pts[0].time, price: pts[1].price }, p3: { time: Math.max(pts[2].time, pts[0].time), price: pts[2].price } });
      setPend([]);
      return;
    }
    if (pts.length < 2) { setPend(pts); if (active === "measure") setMeasure(null); return; }
    if (active === "measure") setMeasure({ a: pts[0], b: pts[1] });
    else commit({ type: active as "line" | "ray" | "rect" | "fib", p1: pts[0], p2: pts[1] });
    setPend([]);
  };

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      const el = e.target as HTMLElement;
      if (el && (el.tagName === "INPUT" || el.tagName === "TEXTAREA" || el.tagName === "SELECT")) return;
      if (e.key === "Escape") { setTool("pointer"); setMeasure(null); return; }
      if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "z") { if (drawings.length) { e.preventDefault(); store(drawings.slice(0, -1)); } return; }
      if (e.ctrlKey || e.metaKey || e.altKey) return;
      const t = TOOLS.find((x) => x.key2 === e.key.toLowerCase() && HERE.includes(x.key));
      if (t) setTool(t.key);
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  });

  return (
    <>
      <canvas ref={cv} onClick={onClick} onMouseMove={(e) => { if (active !== "pointer") { const [x, y] = pos(e); hoverRef.current = ptAt(x, y); } }} onMouseLeave={() => { hoverRef.current = null; }}
        data-testid="replay-overlay" style={{ position: "absolute", inset: 0, zIndex: 5, pointerEvents: active === "pointer" ? "none" : "auto", cursor: active === "erase" ? "not-allowed" : "crosshair" }} />
      <div style={{ position: "absolute", left: 6, top: 6, zIndex: 6, display: "flex", flexDirection: "column", gap: 1, background: "rgba(13,16,20,.85)", border: "1px solid var(--border)", borderRadius: 4, padding: 3 }} data-testid="replay-tools">
        {TOOLS.filter((t) => HERE.includes(t.key)).map((t) => (
          <button key={t.key} title={t.label} aria-label={t.label} aria-pressed={tool === t.key} onClick={() => setTool(t.key)} className="iconbtn"
            style={{ width: 24, height: 24, borderColor: tool === t.key ? "var(--amber)" : "transparent", color: tool === t.key ? "var(--amber)" : "var(--muted)" }}>
            <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.6"><path d={t.icon} /></svg>
          </button>
        ))}
        <button title={`Magnet (${magnet ? "uključen" : "isključen"})`} aria-label="Magnet" aria-pressed={magnet} className="iconbtn" onClick={() => setMagnet(!magnet)}
          style={{ width: 24, height: 24, borderColor: magnet ? "var(--amber)" : "transparent", color: magnet ? "var(--amber)" : "var(--muted)" }}>
          <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.6"><path d="M6 4v8a6 6 0 0012 0V4M6 8h4M14 8h4" /></svg>
        </button>
        <button title="Poništi (Ctrl+Z)" aria-label="Poništi" className="iconbtn" style={{ width: 24, height: 24, borderColor: "transparent", color: "var(--muted)" }} onClick={() => drawings.length && store(drawings.slice(0, -1))}>↶</button>
        <button title="Obriši sve crteže" aria-label="Obriši crteže" className="iconbtn" style={{ width: 24, height: 24, borderColor: "transparent", color: "var(--muted)" }}
          onClick={() => { if (window.confirm("Obrisati sve crteže na ovom replayu?")) { store([]); setMeasure(null); } }}>✕</button>
      </div>
      {active !== "pointer" || msg ? (
        <div className={`mono small ${msg ? "warn" : "dim"}`} style={{ position: "absolute", left: 44, top: 8, zIndex: 6, background: "rgba(13,16,20,.85)", padding: "2px 6px", borderRadius: 3 }} data-testid="replay-tool-status">
          {msg ?? `${TOOLS.find((t) => t.key === active)?.label.replace(/ \(.\)$/, "")}: klikni ${STEP[active]?.[pend.length] ?? "crtež"} · Esc odustani`}
        </div>
      ) : null}
    </>
  );
}
