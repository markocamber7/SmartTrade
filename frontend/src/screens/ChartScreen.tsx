import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { CHART_TZ, demoWatermark, localTimeOptions } from "../lib/chartTime";
import {
  createChart, CrosshairMode, LineStyle,
  type IChartApi, type IPriceLine, type ISeriesApi, type SeriesMarker, type Time, type UTCTimestamp,
} from "lightweight-charts";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { useSearchParams } from "react-router-dom";
import { DemoTag, Panel } from "../components/Shell";
import { ErrorBoundary } from "../components/ErrorBoundary";
import { SymbolSearch } from "../components/SymbolSearch";
import { api, post } from "../lib/api";
import { type Analysis, type ChartData } from "../lib/desk";
import { fmtPrice } from "../lib/format";
import { ALARMABLE, hitDrawing, paintDrawing, STEP, TOOLS, type DrawView, type Drawing, type Pt, type Tool } from "../lib/drawing";
import { ema, hasVolume, rsi, vwap } from "../lib/indicators";

const TFS = ["M1", "M5", "M15", "M30", "H1", "H2", "H4", "D", "W", "MN"] as const;
type Layer = "fvg" | "liq" | "sweep" | "sessions" | "signals";
const LAYERS: { key: Layer; label: string }[] = [
  { key: "fvg", label: "FVG zone" }, { key: "liq", label: "Likvidnost" }, { key: "sweep", label: "Sweep i CISD" },
  { key: "sessions", label: "Sesije" }, { key: "signals", label: "Signali" },
];
type Ind = "ema20" | "ema50" | "ema200" | "vwap" | "rsi" | "vol";
const INDS: { key: Ind; label: string; color: string }[] = [
  { key: "ema20", label: "EMA 20", color: "#4F8FD6" }, { key: "ema50", label: "EMA 50", color: "#B48CF0" }, { key: "ema200", label: "EMA 200", color: "#E9ECEF" },
  { key: "vwap", label: "VWAP", color: "#E9A94A" }, { key: "rsi", label: "RSI 14", color: "#6EE7A0" }, { key: "vol", label: "Volumen", color: "#8A93A1" },
];
const EXPLAIN: Record<string, (m: { price: number; dir?: number }) => string> = {
  S: (m) => `Sweep: svijeća je fitiljem probila ${m.dir && m.dir > 0 ? "low" : "high"} prethodne svijeće (${fmtPrice(m.price)}), a tijelo je ostalo unutra — uzeta likvidnost.`,
  C: (m) => `CISD: kasnije zatvaranje tijelom iza suprotne strane svijeće prije sweepa (${fmtPrice(m.price)}) — promjena smjera isporuke.`,
  C1: (m) => `C1: prva svijeća koja ulazi u zadnju otvorenu FVG zonu (${fmtPrice(m.price)}). Odavde se traži sweep + CISD na nižem TF-u.`,
};

function ChartScreen() {
  const [sp, setSp] = useSearchParams();
  const symbol = (sp.get("s") ?? "EURUSD").toUpperCase();
  const tf = (sp.get("tf") ?? "M15").toUpperCase() as (typeof TFS)[number];
  const source = sp.get("src") === "histdata" ? "histdata" : "live";
  const set = (k: string, v: string) => { const n = new URLSearchParams(sp); n.set(k, v); setSp(n, { replace: true }); };
  const { data, isLoading, error, refetch, isFetching } = useQuery({
    queryKey: ["desk", "chart", symbol, tf, source, source === "histdata" ? sp.get("t") : null],
    retry: 2,
    refetchInterval: source === "histdata" ? false : 30_000,  // live: follow the forming candle
    queryFn: () => api<ChartData>(`/api/desk/chart/${symbol}?tf=${tf}&source=${source}${source === "histdata" && sp.get("t") ? `&around=${sp.get("t")}` : ""}`),
  });
  const { data: an } = useQuery({ queryKey: ["desk", "analysis", symbol], queryFn: () => api<Analysis>(`/api/desk/analysis/${symbol}`) });
  const qc = useQueryClient();
  const { data: dr } = useQuery({ queryKey: ["desk", "drawings", symbol], queryFn: () => api<{ data: Drawing[] }>(`/api/desk/drawings/${symbol}`), refetchInterval: 60_000 });
  const saveDr = useMutation({
    mutationFn: (d: Drawing[]) => api(`/api/desk/drawings/${symbol}`, { method: "PUT", body: JSON.stringify({ data: d }) }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["desk", "drawings", symbol] }),
  });
  const [ind, setInd] = useState<Record<Ind, boolean>>(() => {
    try { return { ema20: false, ema50: false, ema200: false, vwap: false, rsi: false, vol: false, ...JSON.parse(localStorage.getItem("st_chart_ind") ?? "{}") }; }
    catch { return { ema20: false, ema50: false, ema200: false, vwap: false, rsi: false, vol: false }; }
  });
  const toggleInd = (k: Ind) => { const n = { ...ind, [k]: !ind[k] }; setInd(n); try { localStorage.setItem("st_chart_ind", JSON.stringify(n)); } catch { /* private mode */ } };
  const indRef = useRef<Partial<Record<Ind, ISeriesApi<"Line"> | ISeriesApi<"Histogram">>>>({});
  const [layers, setLayers] = useState<Record<Layer, boolean>>({ fvg: true, liq: true, sweep: true, sessions: false, signals: true });
  const [tool, setTool] = useState<Tool>(sp.get("tool") === "trade" ? "trade" : "pointer");
  const [tradePts, setTradePts] = useState<Pt[]>([]);
  const { data: manual } = useQuery({
    queryKey: ["bt-manual"],
    queryFn: () => api<{ items: { id: number; symbol: string; direction: string; time: number; entry: number; stop: number; target: number | null; outcome: { status?: string; r?: number | null; exit_time?: number | null } }[] }>("/api/backtest/manual"),
  });
  const saveTrade = useMutation({
    mutationFn: (b: { direction: string; time: number; entry: number; stop: number; target: number; note: string | null }) =>
      post("/api/backtest/manual", { symbol, timeframe: tf, ...b }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["bt-manual"] }),
  });
  const [drawings, setDrawings] = useState<Drawing[]>([]);
  const [pend, setPend] = useState<Pt[]>([]);
  const [magnet, setMagnet] = useState(true);
  const [msg, setMsg] = useState<string | null>(null);
  const hoverRef = useRef<Pt | null>(null);
  const [measure, setMeasure] = useState<{ a: Pt; b: Pt } | null>(null);
  const [replay, setReplay] = useState<number | null>(null);
  const [ohlc, setOhlc] = useState<{ o: number; h: number; l: number; c: number } | null>(null);
  const [paintErr, setPaintErr] = useState<string | null>(null);
  // the chart library paints in requestAnimationFrame: an error there is not seen by React and leaves a black canvas
  useEffect(() => {
    const on = (ev: ErrorEvent) => { if (/lightweight|Value is null|series|price scale/i.test(`${ev.message} ${ev.filename}`)) setPaintErr(ev.message); };
    window.addEventListener("error", on);
    return () => window.removeEventListener("error", on);
  }, []);
  useEffect(() => setDrawings(dr?.data ?? []), [dr]);
  useEffect(() => { setReplay(null); setPend([]); setMeasure(null); }, [symbol, tf, source]);

  // sorted, unique times: the chart library throws on anything else, which used to take the whole screen down
  const all = useMemo(() => {
    const m = new Map<number, NonNullable<typeof data>["candles"][number]>();
    const ok = (v: unknown): v is number => typeof v === "number" && Number.isFinite(v);
    for (const c of data?.candles ?? []) {
      if (!ok(c.time) || !ok(c.open) || !ok(c.high) || !ok(c.low) || !ok(c.close)) continue; // a null price stops the library from painting (black chart)
      m.set(c.time, { ...c, high: Math.max(c.high, c.open, c.close), low: Math.min(c.low, c.open, c.close), volume: ok(c.volume) ? c.volume : 0 });
    }
    return [...m.values()].sort((a, b) => a.time - b.time);
  }, [data]);
  const candles = useMemo(() => (replay === null ? all : all.slice(0, replay + 1)), [all, replay]);
  const lastT = candles.length ? candles[candles.length - 1].time : 0;

  const box = useRef<HTMLDivElement>(null);
  const overlay = useRef<HTMLCanvasElement>(null);
  const chartRef = useRef<IChartApi | null>(null);
  const seriesRef = useRef<ISeriesApi<"Candlestick"> | null>(null);
  const linesRef = useRef<IPriceLine[]>([]);

  // create chart once
  useEffect(() => {
    if (!box.current) return;
    const chart = createChart(box.current, {
      autoSize: true,
      layout: { background: { color: "#0D1014" }, textColor: "#8A93A1", fontFamily: "JetBrains Mono, monospace", fontSize: 10, attributionLogo: true },
      grid: { vertLines: { color: "#12161B" }, horzLines: { color: "#12161B" } },
      crosshair: { mode: CrosshairMode.Normal },
      localization: localTimeOptions.localization,
      timeScale: { ...localTimeOptions.timeScale, timeVisible: true, borderColor: "#1A1F26" },
      rightPriceScale: { borderColor: "#1A1F26" },
    });
    const s = chart.addCandlestickSeries({ upColor: "#6EE7A0", downColor: "#FB7185", borderVisible: false, wickUpColor: "#6EE7A0", wickDownColor: "#FB7185" });
    chartRef.current = chart;
    seriesRef.current = s;
    chart.subscribeCrosshairMove((p) => {
      const d = p.seriesData.get(s) as { open: number; high: number; low: number; close: number } | undefined;
      setOhlc(d ? { o: d.open, h: d.high, l: d.low, c: d.close } : null);
    });
    return () => { chart.remove(); chartRef.current = null; seriesRef.current = null; };
  }, []);

  useEffect(() => { chartRef.current?.applyOptions({ watermark: demoWatermark(!!data?.is_demo) }); }, [data?.is_demo]);

  // data, price lines, markers
  useEffect(() => {
    const s = seriesRef.current;
    const chart = chartRef.current;
    if (!s || !chart) return;
    const ref = candles.length ? candles[candles.length - 1].close : 1;
    const precision = ref < 20 ? 5 : ref < 1000 ? 2 : 1;
    s.applyOptions({ priceFormat: { type: "price", precision, minMove: 1 / 10 ** precision } });
    try {
      s.setData(candles.map((c) => ({ ...c, time: c.time as UTCTimestamp })));
      setPaintErr(null);
    } catch (e) {
      setPaintErr(e instanceof Error ? e.message : String(e));
      return;
    }
    linesRef.current.forEach((l) => s.removePriceLine(l));
    linesRef.current = [];
    if (data && layers.liq) {
      for (const [k, v] of Object.entries(data.levels ?? {})) {
        if (typeof v !== "number" || !Number.isFinite(v)) continue;
        linesRef.current.push(s.createPriceLine({ price: v, color: "#E9A94A", lineWidth: 1, lineStyle: LineStyle.Dashed, axisLabelVisible: true, title: k }));
      }
    }
    if (data && layers.signals) {
      for (const l of data.lines ?? []) {
        if (!Number.isFinite(l.price)) continue;
        const col = l.label === "Stop" ? "#FB7185" : l.label === "Cilj" ? "#6EE7A0" : "#E9ECEF";
        linesRef.current.push(s.createPriceLine({ price: l.price, color: col, lineWidth: 1, lineStyle: LineStyle.Solid, axisLabelVisible: true, title: l.label }));
      }
    }
    const marks: SeriesMarker<Time>[] = [];
    if (data && layers.sweep) {
      for (const m of data.marks ?? []) {
        if (!Number.isFinite(m.time) || m.time > lastT) continue;
        const up = (m.dir ?? 1) > 0;
        marks.push({
          time: m.time as UTCTimestamp,
          position: m.kind === "S" ? (up ? "belowBar" : "aboveBar") : up ? "aboveBar" : "belowBar",
          color: m.kind === "S" ? "#E9A94A" : m.kind === "C" ? "#6EE7A0" : "#B4BCC8",
          shape: "circle",
          text: m.kind,
        });
      }
    }
    marks.sort((a, b) => (a.time as number) - (b.time as number));
    s.setMarkers(marks);
  }, [candles, data, layers, lastT]);

  // indicators: lines on the price scale, RSI and volume in their own strips at the bottom
  useEffect(() => {
    const chart = chartRef.current, main = seriesRef.current;
    if (!chart || !main) return;
    const bottom = (ind.rsi ? 0.2 : 0) + (ind.vol ? 0.12 : 0);
    main.priceScale().applyOptions({ scaleMargins: { top: 0.08, bottom: 0.04 + bottom } });
    const calc: Record<Ind, () => (number | null)[]> = {
      ema20: () => ema(candles, 20), ema50: () => ema(candles, 50), ema200: () => ema(candles, 200), vwap: () => vwap(candles), rsi: () => rsi(candles, 14), vol: () => candles.map((c) => c.volume ?? 0),
    };
    for (const it of INDS) {
      const cur = indRef.current[it.key];
      if (!ind[it.key] || (it.key === "vol" && !hasVolume(candles))) {
        if (cur) { chart.removeSeries(cur); delete indRef.current[it.key]; }
        continue;
      }
      let ser = cur;
      if (!ser) {
        if (it.key === "vol") {
          ser = chart.addHistogramSeries({ priceScaleId: "vol", priceFormat: { type: "volume" }, lastValueVisible: false, priceLineVisible: false });
        } else {
          ser = chart.addLineSeries({ color: it.color, lineWidth: it.key === "rsi" ? 1 : 2, priceScaleId: it.key === "rsi" ? "rsi" : "right", lastValueVisible: it.key === "rsi", priceLineVisible: false, crosshairMarkerVisible: false, title: it.label });
          if (it.key === "rsi") {
            ser.createPriceLine({ price: 70, color: "#566070", lineWidth: 1, lineStyle: LineStyle.Dashed, axisLabelVisible: false, title: "" });
            ser.createPriceLine({ price: 30, color: "#566070", lineWidth: 1, lineStyle: LineStyle.Dashed, axisLabelVisible: false, title: "" });
          }
        }
        indRef.current[it.key] = ser;
      }
      try {
        const vals = calc[it.key]();
        if (it.key === "vol") {
          (ser as ISeriesApi<"Histogram">).setData(candles.map((c) => ({ time: c.time as UTCTimestamp, value: c.volume ?? 0, color: c.close >= c.open ? "rgba(110,231,160,.35)" : "rgba(251,113,133,.35)" })));
        } else {
          (ser as ISeriesApi<"Line">).setData(candles.flatMap((c, i) => (vals[i] == null || !Number.isFinite(vals[i] as number) ? [] : [{ time: c.time as UTCTimestamp, value: vals[i] as number }])));
        }
        // the series' own scale always exists (chart.priceScale("rsi") throws until the chart has registered the id)
        if (it.key === "rsi") ser.priceScale().applyOptions({ scaleMargins: { top: 1 - bottom + 0.02, bottom: ind.vol ? 0.12 : 0 } });
        if (it.key === "vol") ser.priceScale().applyOptions({ scaleMargins: { top: 0.88, bottom: 0 } });
      } catch {
        // an indicator must never take the chart down: drop it for this data and keep the candles
        try { chart.removeSeries(ser); } catch { /* already gone */ }
        delete indRef.current[it.key];
      }
    }
  }, [candles, ind]);

  const focusT = Number(sp.get("t") || 0);
  useEffect(() => {
    const c = data?.candles ?? [];
    if (!c.length) return;
    const idx = focusT ? c.findIndex((x) => x.time >= focusT) : -1;
    if (idx >= 0) chartRef.current?.timeScale().setVisibleLogicalRange({ from: idx - 80, to: idx + 40 });
    else chartRef.current?.timeScale().fitContent();
  }, [data, focusT]);

  // coordinate helpers
  const barSec = candles.length > 1 ? candles[candles.length - 1].time - candles[candles.length - 2].time : 60;
  const xOf = useCallback((t: number): number | null => {
    const chart = chartRef.current;
    if (!chart || !candles.length) return null;
    const n = candles.length;
    if (t > candles[n - 1].time) return chart.timeScale().logicalToCoordinate((n - 1 + (t - candles[n - 1].time) / barSec) as never);
    let lo = 0, hi = n - 1;
    while (lo < hi) { const mid = (lo + hi + 1) >> 1; if (candles[mid].time <= t) lo = mid; else hi = mid - 1; }
    return chart.timeScale().logicalToCoordinate(lo as never);
  }, [candles, barSec]);
  const yOf = useCallback((p: number) => seriesRef.current?.priceToCoordinate(p) ?? null, []);
  const ptAt = (x: number, y: number, snap = magnet): Pt | null => {
    const chart = chartRef.current;
    const s = seriesRef.current;
    if (!chart || !s || !candles.length) return null;
    const lg = chart.timeScale().coordinateToLogical(x);
    let price: number | null = s.coordinateToPrice(y);
    if (lg === null || price === null) return null;
    const n = candles.length;
    const idx = Math.max(0, Math.round(lg));
    if (idx > n - 1) return { time: candles[n - 1].time + (idx - (n - 1)) * barSec, price };
    const c = candles[idx];
    if (snap) {
      // magnet: stick to the nearest open/high/low/close when the cursor is within 14 px of it
      let best: number | null = null, bd = 14;
      for (const v of [c.open, c.high, c.low, c.close]) {
        const yy = s.priceToCoordinate(v);
        if (yy !== null && Math.abs(yy - y) < bd) { bd = Math.abs(yy - y); best = v; }
      }
      if (best !== null) price = best;
    }
    return { time: c.time, price };
  };

  // overlay drawing loop (zones, sessions, user drawings)
  useEffect(() => {
    let raf = 0;
    const draw = () => {
      raf = requestAnimationFrame(draw);
      try { paintAll(); } catch (e) { if (import.meta.env.DEV) console.warn("overlay", e); }
    };
    const paintAll = () => {
      const cv = overlay.current;
      const b = box.current;
      if (cv && b) {
        const w = b.clientWidth, h = b.clientHeight, dpr = window.devicePixelRatio || 1;
        if (cv.width !== w * dpr || cv.height !== h * dpr) { cv.width = w * dpr; cv.height = h * dpr; cv.style.width = `${w}px`; cv.style.height = `${h}px`; }
        const ctx = cv.getContext("2d")!;
        ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
        ctx.clearRect(0, 0, w, h);
        const right = w - 60;
        ctx.save();
        ctx.beginPath(); ctx.rect(0, 0, right, h - 26); ctx.clip();
        if (data && layers.sessions) {
          for (const s of data.sessions ?? []) {
            if (s.from > lastT) continue;
            const x0 = xOf(s.from), x1 = xOf(Math.min(s.to, lastT));
            if (x0 === null || x1 === null) continue;
            ctx.fillStyle = s.name === "London" ? "rgba(79,143,214,.06)" : s.name === "New York" ? "rgba(233,169,74,.05)" : "rgba(180,188,200,.035)";
            ctx.fillRect(x0, 0, Math.max(1, x1 - x0), h);
            ctx.fillStyle = "#566070"; ctx.font = "9px JetBrains Mono"; ctx.fillText(s.name, x0 + 4, 12);
          }
        }
        if (data && layers.fvg) {
          for (const z of data.fvgs ?? []) {
            if (z.from > lastT) continue;
            const x0 = xOf(z.from), y0 = yOf(z.top), y1 = yOf(z.bottom);
            if (x0 === null || y0 === null || y1 === null) continue;
            ctx.fillStyle = z.dir > 0 ? "rgba(110,231,160,.12)" : "rgba(251,113,133,.12)";
            ctx.fillRect(x0, y0, right - x0, y1 - y0);
            ctx.fillStyle = z.dir > 0 ? "#6EE7A0" : "#FB7185"; ctx.font = "9px JetBrains Mono"; ctx.fillText(`FVG ${tf}`, x0 + 4, y0 + 10);
          }
        }
        const hov = hoverRef.current;
        const view: DrawView = { xOf, yOf, right, candles, hov };
        const paint = (d: Drawing, ghost: boolean) => paintDrawing(ctx, d, ghost, view);
        for (const d of drawings) paint(d, false);
        // live preview of the drawing being placed
        if (pend.length && hov && tool !== "measure" && tool !== "trade" && tool !== "erase") {
          const t = tool as Drawing["type"];
          if (t === "long" || t === "short") paint(pend.length === 1 ? { type: t, p1: pend[0], p2: hov } : { type: t, p1: pend[0], p2: pend[1] }, true);
          else paint({ type: t, p1: pend[0], p2: hov }, true);
        }
        for (const m of manual?.items ?? []) {
          if (m.symbol !== symbol || m.time > lastT) continue;
          const x0 = xOf(m.time), ye = yOf(m.entry), ys = yOf(m.stop), yt = m.target != null ? yOf(m.target) : null;
          if (x0 === null || ye === null || ys === null) continue;
          const x1 = m.outcome.exit_time ? xOf(Math.min(m.outcome.exit_time, lastT)) ?? x0 + 60 : x0 + 60;
          const wdt = Math.max(30, x1 - x0);
          ctx.fillStyle = "rgba(251,113,133,.30)"; ctx.fillRect(x0, Math.min(ye, ys), wdt, Math.abs(ys - ye));
          ctx.strokeStyle = "#FB7185"; ctx.strokeRect(x0, Math.min(ye, ys), wdt, Math.abs(ys - ye));
          if (yt !== null) {
            ctx.fillStyle = "rgba(110,231,160,.26)"; ctx.fillRect(x0, Math.min(ye, yt), wdt, Math.abs(yt - ye));
            ctx.strokeStyle = "#6EE7A0"; ctx.strokeRect(x0, Math.min(ye, yt), wdt, Math.abs(yt - ye));
          }
          ctx.strokeStyle = "#E9ECEF"; ctx.lineWidth = 1.5; ctx.beginPath(); ctx.moveTo(x0, ye); ctx.lineTo(x0 + wdt, ye); ctx.stroke(); ctx.lineWidth = 1.2;
          ctx.fillStyle = "#E9ECEF"; ctx.font = "11px JetBrains Mono";
          ctx.fillText(`${m.direction === "long" ? "▲" : "▼"} moj trade ${m.outcome.r != null ? `${m.outcome.r > 0 ? "+" : ""}${m.outcome.r}R` : ""}`, x0 + 2, ye - 4);
        }
        for (const tp of tradePts) {
          const x = xOf(tp.time), y = yOf(tp.price);
          if (x !== null && y !== null) { ctx.fillStyle = "#E9ECEF"; ctx.beginPath(); ctx.arc(x, y, 4, 0, 7); ctx.fill(); }
        }
        for (const pp of pend) {
          const x = xOf(pp.time), y = yOf(pp.price);
          if (x !== null && y !== null) { ctx.fillStyle = "#E9A94A"; ctx.beginPath(); ctx.arc(x, y, 3, 0, 7); ctx.fill(); }
        }
        const ms = tool === "measure" && pend.length === 1 && hov ? { a: pend[0], b: hov } : measure;
        if (ms) {
          const measure = ms;
          const x1 = xOf(measure.a.time), y1 = yOf(measure.a.price), x2 = xOf(measure.b.time), y2 = yOf(measure.b.price);
          if (x1 !== null && y1 !== null && x2 !== null && y2 !== null) {
            const up = measure.b.price >= measure.a.price;
            ctx.fillStyle = up ? "rgba(110,231,160,.12)" : "rgba(251,113,133,.12)";
            ctx.fillRect(x1, y1, x2 - x1, y2 - y1);
            const dp = measure.b.price - measure.a.price;
            const bars = candles.filter((c) => c.time > Math.min(measure.a.time, measure.b.time) && c.time <= Math.max(measure.a.time, measure.b.time)).length;
            ctx.fillStyle = "#E9ECEF"; ctx.font = "10px JetBrains Mono";
            ctx.fillText(`${dp >= 0 ? "+" : ""}${fmtPrice(dp)} (${((dp / measure.a.price) * 100).toFixed(2)} %) · ${bars} svijeća`, Math.min(x1, x2) + 4, Math.min(y1, y2) - 4);
          }
        }
        ctx.restore();
      }
    };
    raf = requestAnimationFrame(draw);
    return () => cancelAnimationFrame(raf);
  }, [data, layers, drawings, pend, measure, xOf, yOf, lastT, candles, tf, manual, symbol, tradePts, tool]);

  const commit = (d: Drawing) => { const next = [...drawings, { ...d, id: d.id ?? Math.random().toString(36).slice(2, 10) }]; setDrawings(next); saveDr.mutate(next); };
  const hitTest = (d: Drawing, x: number, y: number) => hitDrawing(d, x, y, { xOf, yOf, right: (box.current?.clientWidth ?? 0) - 60, candles, hov: null });

  const onMove = (e: React.MouseEvent) => {
    if (tool === "pointer") return;
    const r = box.current!.getBoundingClientRect();
    hoverRef.current = ptAt(e.clientX - r.left, e.clientY - r.top);
  };

  const onClick = (e: React.MouseEvent) => {
    if (tool === "pointer") return;
    const r = box.current!.getBoundingClientRect();
    const x = e.clientX - r.left, y = e.clientY - r.top;
    if (tool === "alarm") {
      for (let i = drawings.length - 1; i >= 0; i--) {
        const d = drawings[i];
        if (!ALARMABLE.has(d.type) || !hitTest(d, x, y)) continue;
        const on = !d.alert;
        const nd: Drawing = on ? { ...d, id: d.id ?? Math.random().toString(36).slice(2, 10), alert: true, rearm: !!d.alerted_at } : { ...d, alert: false };
        const next = drawings.map((z, j) => (j === i ? nd : z));
        setDrawings(next); saveDr.mutate(next);
        setMsg(on ? "Alarm uključen: push kad cijena probije ovaj crtež (provjera svakih 5 min, jednom)." : "Alarm isključen.");
        return;
      }
      setMsg("Klikni horizontalnu liniju, trend liniju, zraku ili zonu.");
      return;
    }
    if (tool === "erase") {
      for (let i = drawings.length - 1; i >= 0; i--) {
        if (hitTest(drawings[i], x, y)) { const next = drawings.filter((_, j) => j !== i); setDrawings(next); saveDr.mutate(next); setMsg("Crtež obrisan (Ctrl+Z ga vraća samo dok ne osvježiš stranicu)."); undoRef.current = drawings; return; }
      }
      setMsg("Ovdje nema crteža.");
      return;
    }
    const p = ptAt(x, y);
    if (!p) return;
    setMsg(null);
    if (tool === "trade") {
      const pts = [...tradePts, p];
      if (pts.length < 3) { setTradePts(pts); return; }
      const [en, st, tg] = pts;
      const dir = tg.price > en.price ? "long" : "short";
      if ((dir === "long" && st.price >= en.price) || (dir === "short" && st.price <= en.price)) {
        setMsg("Stop mora biti s druge strane ulaza od cilja. Pokušaj ponovno: ulaz → stop → cilj.");
        setTradePts([]);
        return;
      }
      const note = window.prompt(`Spremi ${dir.toUpperCase()} trade? Bilješka (npr. D FVG, sweep PDL, CISD M5):`, "");
      setTradePts([]);
      if (note === null) return;
      saveTrade.mutate({ direction: dir, time: en.time, entry: en.price, stop: st.price, target: tg.price, note: note || null });
      return;
    }
    if (tool === "hline") { commit({ type: "hline", p1: p }); return; }
    if (tool === "note") { const text = window.prompt("Bilješka:"); if (text) commit({ type: "note", p1: p, text: text.slice(0, 200) }); return; }
    const pts = [...pend, p];
    if (tool === "long" || tool === "short") {
      const dir = tool === "long" ? 1 : -1;
      if (pts.length === 2 && (pts[1].price - pts[0].price) * dir >= 0) { setMsg(`Stop za ${tool.toUpperCase()} mora biti ${dir > 0 ? "ispod" : "iznad"} ulaza.`); return; }
      if (pts.length === 3 && (pts[2].price - pts[0].price) * dir <= 0) { setMsg(`Cilj za ${tool.toUpperCase()} mora biti ${dir > 0 ? "iznad" : "ispod"} ulaza.`); return; }
      if (pts.length < 3) { setPend(pts); return; }
      commit({ type: tool, p1: pts[0], p2: { time: pts[0].time, price: pts[1].price }, p3: { time: Math.max(pts[2].time, pts[0].time), price: pts[2].price } });
      setPend([]);
      return;
    }
    if (pts.length < 2) { setPend(pts); if (tool === "measure") setMeasure(null); return; }
    if (tool === "measure") setMeasure({ a: pts[0], b: pts[1] });
    else commit({ type: tool as "line" | "ray" | "rect" | "fib", p1: pts[0], p2: pts[1] });
    setPend([]);
  };

  // keyboard: Esc cancels, Ctrl+Z undoes, letters pick tools (not while typing)
  const undoRef = useRef<Drawing[] | null>(null);
  const pickTool = (t: Tool) => { setTool(t); setPend([]); setTradePts([]); setMsg(null); hoverRef.current = null; };
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      const el = e.target as HTMLElement;
      if (el && (el.tagName === "INPUT" || el.tagName === "TEXTAREA" || el.tagName === "SELECT")) return;
      if (e.key === "Escape") { pickTool("pointer"); setMeasure(null); return; }
      if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "z") {
        e.preventDefault();
        const prev = undoRef.current;
        if (prev) { setDrawings(prev); saveDr.mutate(prev); undoRef.current = null; }
        else if (drawings.length) { const next = drawings.slice(0, -1); undoRef.current = null; setDrawings(next); saveDr.mutate(next); }
        return;
      }
      if (e.ctrlKey || e.metaKey || e.altKey) return;
      const t = TOOLS.find((x) => x.key2 === e.key.toLowerCase());
      if (t) pickTool(t.key);
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  });

  // "Provjeri setup"
  const elements = useMemo(() => (data?.marks ?? []).filter((m) => m.time <= lastT), [data, lastT]);
  const [ei, setEiRaw] = useState(0);
  const [navEl, setNavEl] = useState(false);
  const setEi = (v: number | ((i: number) => number)) => { setNavEl(true); setEiRaw(v); };
  const el = elements[Math.min(ei, elements.length - 1)];
  const [note, setNote] = useState("");
  const review = useMutation({
    mutationFn: (verdict: "klopi" | "ne_klopi") => post("/api/desk/reviews", { symbol, timeframe: tf, element: el?.kind ?? "signal", element_time: el?.time ?? null, verdict, note: note || null }),
    onSuccess: () => { setNote(""); qc.invalidateQueries({ queryKey: ["desk", "reviews", symbol] }); setEi((i) => Math.min(i + 1, elements.length - 1)); },
  });
  const { data: revs } = useQuery({ queryKey: ["desk", "reviews", symbol], queryFn: () => api<{ items: unknown[]; agreement: number | null }>(`/api/desk/reviews?symbol=${symbol}`) });
  useEffect(() => {
    if (!navEl || !el || !chartRef.current) return;
    const idx = candles.findIndex((c) => c.time === el.time);
    if (idx >= 0) chartRef.current.timeScale().setVisibleLogicalRange({ from: idx - 60, to: idx + 30 });
  }, [el, candles, navEl]);

  const tvSym = symbol.endsWith("USDT") ? `BINANCE:${symbol}` : ["EURUSD", "GBPUSD", "USDJPY", "XAUUSD"].includes(symbol) ? `OANDA:${symbol}` : symbol;
  const last = candles[candles.length - 1];
  const o = ohlc ?? (last ? { o: last.open, h: last.high, l: last.low, c: last.close } : null);

  return (
    <div className="m1" style={{ display: "grid", gridTemplateColumns: "minmax(0, 1fr) 300px", gap: 16, height: "calc(100vh - 62px - 40px)", minHeight: 560 }}>
      <div style={{ display: "flex", flexDirection: "column", minWidth: 0, gap: 12 }}>
        <div className="row wrap" style={{ gap: 8 }}>
          <div style={{ width: 300, maxWidth: "100%" }}><SymbolSearch value={symbol} onPick={(v) => set("s", v)} placeholder="Element: SP500, zlato, EURUSD…" /></div>
          <div className="seg">{TFS.map((t) => <button key={t} className={t === tf ? "on" : ""} onClick={() => set("tf", t)}>{t}</button>)}</div>
          <div className="row" style={{ gap: 4 }}>
            {LAYERS.map((l) => (
              <button key={l.key} className={`btn ${layers[l.key] ? "go" : ""}`} onClick={() => setLayers({ ...layers, [l.key]: !layers[l.key] })}>{l.label}</button>
            ))}
          </div>
          <div className="row" style={{ gap: 4 }} data-testid="indicators">
            {INDS.map((it) => (
              <button key={it.key} className={`btn ${ind[it.key] ? "on" : ""}`} aria-pressed={ind[it.key]} onClick={() => toggleInd(it.key)}
                title={it.key === "vol" || it.key === "vwap" ? "Treba volumen (kripto, dionice); forex izvori ga nemaju" : undefined}
                style={ind[it.key] ? { borderColor: it.color, color: it.color } : undefined}>{it.label}</button>
            ))}
          </div>
          <span className="grow" />
          {data?.histdata_available ? (
            <div className="seg" title="HistData = isti povijesni izvor kao backtest">
              <button className={source === "live" ? "on" : ""} onClick={() => set("src", "live")}>UŽIVO</button>
              <button className={source === "histdata" ? "on" : ""} onClick={() => set("src", "histdata")}>HISTDATA</button>
            </div>
          ) : null}
          {source === "histdata" ? (
            <input type="date" min="2022-01-03" max="2025-12-31" aria-label="Idi na datum" title="Idi na datum (HistData 2022–2025)" style={{ width: 150, minHeight: 32 }}
              value={sp.get("t") ? new Date(Number(sp.get("t")) * 1000).toISOString().slice(0, 10) : ""}
              onChange={(e) => { if (e.target.value) set("t", String(Math.floor(new Date(`${e.target.value}T12:00:00Z`).getTime() / 1000))); }} />
          ) : null}
          <button className={`btn ${replay !== null ? "on" : ""}`} onClick={() => setReplay(replay === null ? Math.max(0, all.length - 80) : null)}>Replay</button>
          <a className="btn" style={{ display: "inline-flex", alignItems: "center" }} href={`https://www.tradingview.com/chart/?symbol=${encodeURIComponent(tvSym)}`} target="_blank" rel="noreferrer noopener">Otvori u TradingViewu ↗</a>
        </div>
        <div className="panel" style={{ flex: 1, display: "flex", minHeight: 0 }}>
          <div style={{ width: 44, borderRight: "1px solid var(--border)", display: "flex", flexDirection: "column", alignItems: "center", gap: 4, padding: "8px 0", overflowY: "auto" }}>
            {TOOLS.map((t) => (
              <button key={t.key} title={t.label} aria-label={t.label} aria-pressed={tool === t.key} onClick={() => pickTool(t.key)}
                className="iconbtn" style={{ borderColor: tool === t.key ? "var(--amber)" : "transparent", color: tool === t.key ? "var(--amber)" : "var(--muted)" }}>
                <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.6"><path d={t.icon} /></svg>
              </button>
            ))}
            <button title={`Magnet: lijepi točku na O/H/L/C svijeće (${magnet ? "uključen" : "isključen"})`} aria-label="Magnet" aria-pressed={magnet} className="iconbtn"
              style={{ marginTop: 6, borderColor: magnet ? "var(--amber)" : "transparent", color: magnet ? "var(--amber)" : "var(--muted)" }} onClick={() => setMagnet(!magnet)}>
              <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.6"><path d="M6 4v8a6 6 0 0012 0V4M6 8h4M14 8h4" /></svg>
            </button>
            <button title="Poništi zadnji crtež (Ctrl+Z)" aria-label="Poništi" className="iconbtn" style={{ borderColor: "transparent", color: "var(--muted)" }}
              onClick={() => { if (drawings.length) { const next = drawings.slice(0, -1); setDrawings(next); saveDr.mutate(next); } }}>↶</button>
            <button title="Obriši sve crteže" aria-label="Obriši crteže" className="iconbtn" style={{ marginTop: "auto", borderColor: "transparent", color: "var(--muted)" }}
              onClick={() => { if (window.confirm("Obrisati sve crteže za ovaj instrument?")) { undoRef.current = drawings; setDrawings([]); saveDr.mutate([]); setMeasure(null); } }}>✕</button>
          </div>
          <div style={{ flex: 1, display: "flex", flexDirection: "column", minWidth: 0 }}>
            <div className="row mono small" style={{ padding: "8px 12px", gap: 12, color: "var(--muted)" }}>
              <span>{symbol} · {tf}</span>
              {o ? <><span>O <b style={{ color: "var(--text)" }}>{fmtPrice(o.o)}</b></span><span>H <b style={{ color: "var(--text)" }}>{fmtPrice(o.h)}</b></span><span>L <b style={{ color: "var(--text)" }}>{fmtPrice(o.l)}</b></span><span>C <b className={o.c >= o.o ? "up" : "down"}>{fmtPrice(o.c)}</b></span></> : null}
              <span className="grow" />
              <DemoTag show={!!data?.is_demo} />
              <span className="dim">{data?.source}{data && !data.is_demo ? ` · vrijeme: ${CHART_TZ}` : ""}</span>
            </div>
            {data?.is_demo ? (
              <div className="small" data-testid="chart-demo" style={{ padding: "6px 12px", color: "var(--amber)", borderTop: "1px solid var(--border)" }}>
                DEMO cijene: nema ključa izvora podataka pa su svijeće izmišljene i neće se poklapati s TradingViewom. Za forex i zlato upiši TWELVEDATA_API_KEY u .env; za indekse pokreni MT5 most s demo računa (docs/MT5_BRIDGE.md).
              </div>
            ) : null}
            <div style={{ position: "relative", flex: 1, minHeight: 0, cursor: tool === "pointer" ? "default" : tool === "erase" ? "not-allowed" : "crosshair" }}>
              <div ref={box} style={{ position: "absolute", inset: 0 }} />
              <canvas ref={overlay} onClick={onClick} onMouseMove={onMove} onMouseLeave={() => { hoverRef.current = null; }} data-testid="chart-overlay" style={{ position: "absolute", inset: 0, zIndex: 5, pointerEvents: tool === "pointer" ? "none" : "auto" }} />
              {isLoading ? <div className="nodata" style={{ position: "absolute", inset: 0, zIndex: 5, pointerEvents: "none", display: "flex", alignItems: "center", justifyContent: "center", textAlign: "center", padding: 16 }}>Učitavanje…</div> : null}
              {data && data.status !== "ok" ? <div className="nodata" style={{ position: "absolute", inset: 0, zIndex: 5, pointerEvents: "none", display: "flex", alignItems: "center", justifyContent: "center", textAlign: "center", padding: 16 }}>nema podataka{data.message ? ` — ${data.message}` : ""}</div> : null}
              {data && data.status === "ok" && !all.length ? <div className="nodata" style={{ position: "absolute", inset: 0, zIndex: 5, pointerEvents: "none", display: "flex", alignItems: "center", justifyContent: "center", textAlign: "center", padding: 16 }}>nema podataka za {symbol} {tf}</div> : null}
              {(!isLoading && error) || paintErr ? (
                <div className="nodata" data-testid="chart-error" style={{ position: "absolute", inset: 0, zIndex: 6, display: "flex", flexDirection: "column", alignItems: "center", justifyContent: "center", gap: 10, background: "rgba(13,16,20,.85)" }}>
                  <div>{paintErr ? "Chart se nije mogao nacrtati." : `Podaci nisu stigli: ${(error as Error).message}`}</div>
                  <button className="btn" disabled={isFetching} onClick={() => { setPaintErr(null); if (paintErr) window.location.reload(); else void refetch(); }}>{isFetching ? "Učitavam…" : "Pokušaj ponovno"}</button>
                </div>
              ) : null}
            </div>
            <div className="row mono small" style={{ padding: "6px 12px", gap: 12, color: "var(--dim)", borderTop: "1px solid var(--border)" }}>
              <span>S sweep · C CISD · C1 prva svijeća u zoni</span>
              <span className="grow" />
              {replay !== null ? (
                <>
                  <button className="btn" onClick={() => setReplay(Math.max(1, replay - 1))}>◀</button>
                  <input type="range" min={1} max={all.length - 1} value={replay} onChange={(e) => setReplay(Number(e.target.value))} style={{ width: 200, minHeight: 0 }} aria-label="Replay" />
                  <button className="btn" onClick={() => setReplay(Math.min(all.length - 1, replay + 1))}>▶</button>
                  <span>{replay + 1}/{all.length}</span>
                </>
              ) : <span data-testid="tool-status" className={msg ? "warn" : ""}>{msg ?? (tool === "trade" ? `ručni trade: klikni ${STEP.trade![tradePts.length]}${source !== "histdata" ? " (preporuka: izvor HISTDATA za ishod)" : ""}`
                : tool === "erase" ? "gumica: klikni crtež koji želiš obrisati"
                : tool === "alarm" ? "alarm: klikni liniju ili zonu (ponovni klik isključuje)"
                : tool !== "pointer" ? `${TOOLS.find((t) => t.key === tool)?.label.replace(/ \(.\)$/, "")}: klikni ${STEP[tool]?.[pend.length] ?? ""} · Esc odustani`
                : "alati lijevo (tipke T Z H R F L S M N A E) · crteži se spremaju po elementu · Ctrl+Z poništi")}</span>}
              <a href="https://www.tradingview.com/lightweight-charts/" target="_blank" rel="noreferrer noopener" className="dim">Charts: TradingView Lightweight Charts™</a>
            </div>
          </div>
        </div>
      </div>

      <div style={{ display: "flex", flexDirection: "column", gap: 12, overflowY: "auto", minWidth: 0 }}>
        <Panel title="Bias">
          <div className="kv">
            {(["W", "D", "H4", "H1"] as const).map((t) => {
              const b = an?.bias[t];
              return (
                <div key={t} style={{ display: "contents" }}>
                  <span className="k">{t}</span>
                  <span className="v">{b ? <><span className={b.dir > 0 ? "up" : "down"}>{b.dir > 0 ? "▲" : "▼"}</span> prema {fmtPrice(b.target)}</> : "—"}</span>
                </div>
              );
            })}
          </div>
          {an && an.risk.risk_fraction < 0.01 ? <div className="warn small" style={{ marginTop: 8 }}>Ide protiv višeg TF-a ili fundamenta: rizik smanjen na 0,5 %.</div> : null}
        </Panel>
        <Panel title="Fundamentalno" right={an?.fundamentals.score != null ? <span className={`mono ${an.fundamentals.score > 0 ? "up" : an.fundamentals.score < 0 ? "down" : ""}`} style={{ fontSize: 15 }}>{an.fundamentals.score > 0 ? "+" : ""}{an.fundamentals.score}</span> : undefined}>
          {an?.fundamentals.status === "ok" ? an.fundamentals.items.slice(0, 4).map((x, i) => <div key={i} className="reason info">{x.label}</div>) : <div className="muted small">nema podataka — {an?.fundamentals.message}</div>}
        </Panel>
        <Panel title="Provjeri oznaku" sub={el ? el.kind : "—"} style={{ flex: 1 }}>
          <div className="dim small" style={{ marginBottom: 8 }}>Algoritam je na chartu označio sweep (S), CISD (C) i prvu svijeću u zoni (C1). Pogledaj oznaku i reci je li dobro prepoznata. Tvoje ocjene se spremaju i pokazuju koliko se algoritam slaže s tobom.</div>
          {el ? (
            <>
              <div className="row between mono small dim">
                <button className="btn" onClick={() => setEi(Math.max(0, ei - 1))} disabled={ei <= 0}>‹ prethodni</button>
                <span>{Math.min(ei, elements.length - 1) + 1}/{elements.length}</span>
                <button className="btn" onClick={() => setEi(Math.min(elements.length - 1, ei + 1))} disabled={ei >= elements.length - 1}>sljedeći ›</button>
              </div>
              <div style={{ margin: "12px 0", color: "var(--text-2)" }}>{(EXPLAIN[el.kind] ?? (() => el.kind))(el)}</div>
              <div className="dim small mono">{new Date(el.time * 1000).toLocaleString("hr-HR")} · {tf}</div>
              <textarea rows={3} placeholder="Ako nije točno: zašto? (npr. to nije pravi sweep, računaj samo u NY sesiji)" value={note} onChange={(e) => setNote(e.target.value)} style={{ marginTop: 10 }} />
              <div className="row" style={{ marginTop: 10 }}>
                <button className="btn go" style={{ flex: 1, minHeight: 38 }} onClick={() => review.mutate("klopi")} disabled={review.isPending}>✓ Točno označeno</button>
                <button className="btn" style={{ flex: 1, minHeight: 38 }} onClick={() => review.mutate("ne_klopi")} disabled={review.isPending}>✗ Nije točno</button>
              </div>
              <div className="dim small" style={{ marginTop: 8 }}>
                Ocijenjeno {revs?.items.length ?? 0} · točno označeno {revs?.agreement == null ? "—" : `${Math.round(revs.agreement * 100)} %`}. Pravila se ne mijenjaju automatski.
              </div>
            </>
          ) : <div className="muted small">Uključi sloj „Sweep i CISD“ — na prikazanim svijećama nema označenih elemenata.</div>}
        </Panel>
      </div>
    </div>
  );
}

/** The chart restarts itself after a crash instead of going dark. */
export default function ChartPage() {
  const [sp] = useSearchParams();
  return <ErrorBoundary key={`${sp.get("s")}-${sp.get("tf")}`} name="chart" autoRetry><ChartScreen /></ErrorBoundary>;
}
