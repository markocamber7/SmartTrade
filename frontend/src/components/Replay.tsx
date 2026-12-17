import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { localTimeOptions } from "../lib/chartTime";
import { createChart, LineStyle, type IChartApi, type IPriceLine, type ISeriesApi, type SeriesMarker, type Time, type UTCTimestamp } from "lightweight-charts";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { DrawLayer } from "./DrawLayer";
import { api, post } from "../lib/api";
import type { ChartData } from "../lib/desk";
import { fmtPrice } from "../lib/format";
import { isInverse, limitStep, SMT_PEERS, smtMarks } from "../lib/replay";
import { Panel } from "./Shell";

/** kind "limit": entry is the limit price; until `filled` the order rests and idx/time are when it was placed */
interface Active { dir: 1 | -1; idx: number; time: number; entry: number; sl: number | null; tp: number | null; kind: "market" | "limit"; filled: boolean }
const TAGS = ["HTF FVG zona", "Sweep likvidnosti", "CISD", "SMT", "Narativ / struktura", "PDH/PDL", "PWH/PWL", "London sesija", "NY sesija"];

export interface MarketInfo { symbol: string; label: string; kind: "fx" | "crypto" | "stock"; source: string; intraday: boolean; tfs: string[]; start: string; end: string; available: boolean; why?: string | null }
const KIND: Record<string, string> = { fx: "Forex", crypto: "Kripto i zlato", stock: "Dionice / ETF / ostalo (dnevno)" };

function randomDay(m?: MarketInfo): number {
  const start = m ? Date.parse(`${m.start}T00:00:00Z`) + 14 * 86400e3 : Date.UTC(2022, 0, 10);
  const end = m ? Date.parse(`${m.end}T00:00:00Z`) - (m.intraday ? 3 : 60) * 86400e3 : Date.UTC(2025, 11, 12);
  for (;;) {
    const t = start + Math.random() * (end - start);
    const d = new Date(t);
    if (d.getUTCDay() >= 1 && d.getUTCDay() <= 5) return Math.floor(Date.UTC(d.getUTCFullYear(), d.getUTCMonth(), d.getUTCDate(), 6) / 1000);
  }
}

/** Dry-run backtesting: the chart is revealed candle by candle (the future is hidden); the user enters, sets stop and
 *  target on the chart, and the trade is closed by the next candles (stop first) or by hand. Every trade is saved. */
export interface Challenge { id: string; title: string; symbol: string; tf: string; around: number }
/** time of day only (Zagreb): in a blind challenge the date stays hidden, sessions stay visible */
const hhmm = (t: number) => new Date(t * 1000).toLocaleTimeString("hr-HR", { timeZone: "Europe/Zagreb", hour: "2-digit", minute: "2-digit" });

export function Replay({ onGenerate, challenge }: { onGenerate: () => void; challenge?: Challenge | null }) {
  const qc = useQueryClient();
  const [symbol, setSymbol] = useState(challenge?.symbol ?? "EURUSD");
  const [tf, setTf] = useState(challenge?.tf ?? "M15");
  const [anchor, setAnchor] = useState<number>(() => challenge?.around ?? randomDay());
  const blind = !!challenge;
  const { data: mk } = useQuery({ queryKey: ["markets"], queryFn: () => api<{ markets: MarketInfo[]; note: string }>("/api/strategies/markets"), staleTime: 600_000 });
  const market = mk?.markets.find((m) => m.symbol === symbol);
  const tfs = (market?.tfs ?? ["M5", "M15", "H1"]).filter((t) => ["M5", "M15", "H1", "H4", "D"].includes(t));
  const [cursor, setCursor] = useState<number | null>(null);
  const [active, setActive] = useState<Active | null>(null);
  const [tags, setTags] = useState<string[]>([]);
  const [note, setNote] = useState("");
  const [msg, setMsg] = useState("");
  const [auto, setAuto] = useState(false);
  const [limitDraft, setLimitDraft] = useState<1 | -1 | null>(null); // waiting for the limit-price click
  const [smt, setSmt] = useState(false);
  const [smtLb, setSmtLb] = useState(20);
  const peers = SMT_PEERS[symbol] ?? [];
  const [peerPick, setPeerPick] = useState<string | null>(null);
  const peer = peerPick && peers.includes(peerPick) ? peerPick : peers[0];
  const inv = !!peer && isInverse(symbol, peer);
  const { data } = useQuery({
    queryKey: ["replay", symbol, tf, anchor],
    queryFn: () => api<{ status: string; source: string; candles: ChartData["candles"] }>(`/api/strategies/chart/${symbol}?tf=${tf}&around=${anchor}`),
    enabled: tfs.includes(tf),
  });
  const { data: peerData } = useQuery({
    queryKey: ["replay", peer, tf, anchor],
    queryFn: () => api<{ status: string; source: string; candles: ChartData["candles"] }>(`/api/strategies/chart/${peer}?tf=${tf}&around=${anchor}`),
    enabled: smt && !!peer && tfs.includes(tf),
  });
  const { data: saved } = useQuery({ queryKey: ["bt-manual"], queryFn: () => api<{ items: { id: number; symbol: string; time: number; exit_time: number | null; direction: string; outcome: { r?: number | null; status?: string } }[]; n: number; sum_r: number; win: number | null }>("/api/backtest/manual") });
  const save = useMutation({
    mutationFn: (b: Record<string, unknown>) => post("/api/backtest/manual", b),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["bt-manual"] }),
  });
  // only clean candles reach the chart: finite OHLC, ascending unique times (a bad bar must not kill the replay)
  const all = useMemo(() => {
    const out: ChartData["candles"] = [];
    for (const c of data?.candles ?? []) {
      if (![c.time, c.open, c.high, c.low, c.close].every(Number.isFinite)) continue;
      if (out.length && c.time <= out[out.length - 1].time) continue;
      out.push({ ...c, high: Math.max(c.high, c.open, c.close, c.low), low: Math.min(c.low, c.open, c.close, c.high) });
    }
    return out;
  }, [data]);

  // SMT vs the correlated market: computed on all loaded bars, but each mark uses only bars up to its own candle
  const smtAll = useMemo(() => {
    if (!smt || !peerData?.candles?.length || !all.length) return [];
    const b = peerData.candles.filter((c) => [c.time, c.open, c.high, c.low, c.close].every(Number.isFinite));
    return smtMarks(all, b, smtLb, inv);
  }, [smt, peerData, all, smtLb, inv]);

  // start position, computed once per (market, timeframe, day): the anchor candle, or after a timeframe switch the
  // moment you were looking at. One effect owns the cursor: cached candles arrive in the same render as the switch,
  // and a separate "reset" effect used to wipe the freshly set position → empty black chart.
  const pos = useRef<{ key: string; time: number | null }>({ key: "", time: null });
  useEffect(() => {
    if (!all.length) return;
    const key = `${symbol}|${tf}|${anchor}`;
    if (pos.current.key === key) {
      setCursor((cur) => (cur !== null && cur < all.length ? cur : Math.max(30, all.length - 100)));
      return;
    }
    const keep = pos.current.time;
    pos.current = { key, time: null };
    setActive(null);
    setLimitDraft(null);
    let k: number;
    if (keep !== null) {
      k = 0;
      while (k + 1 < all.length && all[k + 1].time <= keep) k++;
    } else {
      k = all.findIndex((c) => c.time >= anchor);
      if (k < 0) k = all.length - 100;
    }
    setCursor(Math.min(all.length - 1, Math.max(30, k)));
  }, [all, anchor, symbol, tf]);
  const pickTf = (t: string) => {
    if (t === tf) return;
    pos.current.time = last?.time ?? null; // same moment on the new timeframe, the future stays hidden
    setTf(t);
  };
  // a market without intraday data (stocks/ETF daily) → switch to D; a new market → a random day inside its range
  useEffect(() => { if (market && !tfs.includes(tf)) setTf(tfs.includes("H1") ? "H1" : tfs[0]); }, [market, tfs, tf]);
  const pickMarket = (sym: string) => {
    const m = mk?.markets.find((x) => x.symbol === sym);
    setSymbol(sym);
    setAnchor(randomDay(m));
    setCursor(null);
    setActive(null);
  };

  const box = useRef<HTMLDivElement>(null);
  const chartRef = useRef<IChartApi | null>(null);
  const seriesRef = useRef<ISeriesApi<"Candlestick"> | null>(null);
  const lines = useRef<IPriceLine[]>([]);
  const clickRef = useRef<(price: number) => void>(() => undefined);

  useEffect(() => {
    if (!box.current) return;
    const chart = createChart(box.current, {
      autoSize: true,
      layout: { background: { color: "#0D1014" }, textColor: "#8A93A1", fontFamily: "JetBrains Mono, monospace", fontSize: 10, attributionLogo: true },
      grid: { vertLines: { color: "#12161B" }, horzLines: { color: "#12161B" } },
      localization: localTimeOptions.localization,
      timeScale: { ...localTimeOptions.timeScale, timeVisible: true, borderColor: "#1A1F26", rightOffset: 12, ...(blind ? { tickMarkFormatter: (t: Time) => hhmm(t as number) } : {}) },
      rightPriceScale: { borderColor: "#1A1F26" },
      ...(blind ? { localization: { timeFormatter: (t: Time) => hhmm(t as number) } } : {}),
    });
    const s = chart.addCandlestickSeries({ upColor: "#6EE7A0", downColor: "#FB7185", borderVisible: false, wickUpColor: "#6EE7A0", wickDownColor: "#FB7185", priceFormat: { type: "price", precision: 5, minMove: 0.00001 } });
    chart.subscribeClick((p) => {
      if (!p.point) return;
      const price = s.coordinateToPrice(p.point.y);
      if (price !== null) clickRef.current(price);
    });
    chartRef.current = chart;
    seriesRef.current = s;
    return () => { chart.remove(); chartRef.current = null; seriesRef.current = null; };
  }, [blind]);

  const visible = useMemo(() => (cursor === null ? [] : all.slice(0, cursor + 1)), [all, cursor]);
  // price precision by market (FX 5 decimals, gold/BTC 2)
  useEffect(() => {
    const px = all[all.length - 1]?.close ?? 1;
    const prec = px >= 1000 ? 2 : px >= 20 ? 3 : px >= 1 ? 5 : 6;
    seriesRef.current?.applyOptions({ priceFormat: { type: "price", precision: prec, minMove: 10 ** -prec } });
  }, [all]);
  const last = visible[visible.length - 1];

  // draw candles, the active trade's lines and markers of saved trades
  useEffect(() => {
    const s = seriesRef.current;
    if (!s) return;
    try {
      s.setData(visible.map((c) => ({ ...c, time: c.time as UTCTimestamp })));
    } catch (e) {
      setMsg(`Chart se nije mogao nacrtati: ${(e as Error).message}`);
      return;
    }
    lines.current.forEach((l) => s.removePriceLine(l));
    lines.current = [];
    if (active) {
      const resting = active.kind === "limit" && !active.filled;
      lines.current.push(s.createPriceLine({ price: active.entry, color: resting ? "#E9A94A" : "#E9ECEF", lineWidth: 1, lineStyle: resting ? LineStyle.Dashed : LineStyle.Solid, axisLabelVisible: true, title: `${resting ? "LIMIT" : "ULAZ"} (${active.dir > 0 ? "kupnja" : "prodaja"})` }));
      if (active.sl !== null) lines.current.push(s.createPriceLine({ price: active.sl, color: "#FB7185", lineWidth: 1, lineStyle: LineStyle.Dashed, axisLabelVisible: true, title: "STOP" }));
      if (active.tp !== null) lines.current.push(s.createPriceLine({ price: active.tp, color: "#6EE7A0", lineWidth: 1, lineStyle: LineStyle.Dashed, axisLabelVisible: true, title: "CILJ" }));
    }
    const lastT = last?.time ?? 0;
    const marks: SeriesMarker<Time>[] = [];
    for (const t of saved?.items ?? []) {
      if (t.symbol !== symbol || t.time > lastT || t.time < (visible[0]?.time ?? 0)) continue;
      marks.push({ time: t.time as UTCTimestamp, position: t.direction === "long" ? "belowBar" : "aboveBar", color: "#E9A94A", shape: t.direction === "long" ? "arrowUp" : "arrowDown", text: `${t.outcome.r != null ? `${t.outcome.r > 0 ? "+" : ""}${t.outcome.r}R` : ""}` });
    }
    if (active && active.filled) marks.push({ time: active.time as UTCTimestamp, position: active.dir > 0 ? "belowBar" : "aboveBar", color: "#E9ECEF", shape: active.dir > 0 ? "arrowUp" : "arrowDown", text: active.kind === "limit" ? "limit ispunjen" : "otvoren" });
    for (const m of smtAll) {
      if (m.time > lastT || m.time < (visible[0]?.time ?? 0)) continue;
      marks.push({ time: m.time as UTCTimestamp, position: m.side === "bear" ? "aboveBar" : "belowBar", color: "#A78BFA", shape: "circle", text: m.side === "bear" ? "SMT↓" : "SMT↑" });
    }
    marks.sort((a, b) => (a.time as number) - (b.time as number));
    try { s.setMarkers(marks); } catch { /* a marker outside the loaded window is not worth a crash */ }
  }, [visible, active, saved, symbol, last, smtAll]);

  useEffect(() => {
    if (cursor !== null && chartRef.current && visible.length) {
      const range = chartRef.current.timeScale().getVisibleLogicalRange();
      if (!range || range.to < visible.length - 3) chartRef.current.timeScale().setVisibleLogicalRange({ from: visible.length - 90, to: visible.length + 10 });
    }
  }, [cursor, visible.length]);

  const finish = useCallback((a: Active, exitIdx: number, exitPrice: number, reason: string) => {
    const c = all[exitIdx];
    save.mutate({
      symbol, timeframe: tf, direction: a.dir > 0 ? "long" : "short", time: a.time, entry: a.entry, stop: a.sl, target: a.tp,
      exit_time: c?.time ?? null, exit_price: exitPrice, exit_reason: reason, tags: [...tags, ...(a.kind === "limit" ? ["limit"] : []), ...(challenge ? [`izazov:${challenge.id}`] : [])], note: note || null,
    });
    if (challenge) qc.invalidateQueries({ queryKey: ["challenge", challenge.id] });
    const r = ((exitPrice - a.entry) * a.dir) / Math.abs(a.entry - (a.sl ?? a.entry));
    setMsg(`Trade zatvoren (${reason}): ${r >= 0 ? "+" : ""}${r.toFixed(2)} R. Spremljeno.`);
    setActive(null);
    setTags([]);
    setNote("");
  }, [all, save, symbol, tf, tags, note, challenge, qc]);

  const step = useCallback((n: number) => {
    if (cursor === null) return;
    if (active && (active.sl === null || active.tp === null)) { setMsg("Prvo postavi STOP i CILJ klikom na chart."); setAuto(false); return; }
    let cur = cursor;
    for (let k = 0; k < n; k++) {
      if (cur + 1 >= all.length) {
        // move the window forward around the current candle
        setAnchor(all[cur].time);
        setCursor(null);
        setAuto(false);
        return;
      }
      cur += 1;
      const c = all[cur];
      if (active && !active.filled && active.sl !== null && active.tp !== null) {
        const r = limitStep({ dir: active.dir, entry: active.entry, sl: active.sl, tp: active.tp }, c);
        if (r.kind === "cancel") { setCursor(cur); setActive(null); setMsg("Cijena je došla do CILJA prije limita: nalog otkazan (ništa se ne sprema)."); setAuto(false); return; }
        if (r.kind === "fill") {
          const filled: Active = { ...active, filled: true, entry: r.price, idx: cur, time: c.time };
          if (r.stopped) { setCursor(cur); finish(filled, cur, active.sl, "stop"); setAuto(false); return; }
          setActive(filled);
          setCursor(cur);
          setMsg(`Limit ispunjen na ${fmtPrice(r.price)}. Trade je otvoren.`);
          setAuto(false);
          return;
        }
        continue;
      }
      if (active && active.sl !== null && active.tp !== null) {
        const hitS = active.dir > 0 ? c.low <= active.sl : c.high >= active.sl;
        const hitT = active.dir > 0 ? c.high >= active.tp : c.low <= active.tp;
        if (hitS) { setCursor(cur); finish(active, cur, active.sl, "stop"); setAuto(false); return; }
        if (hitT) { setCursor(cur); finish(active, cur, active.tp, "cilj"); setAuto(false); return; }
      }
    }
    setCursor(cur);
  }, [cursor, all, active, finish]);

  useEffect(() => {
    if (!auto) return;
    const id = setInterval(() => step(1), 450);
    return () => clearInterval(id);
  }, [auto, step]);

  clickRef.current = (price: number) => {
    if (limitDraft !== null && !active) {
      if (!last || cursor === null) return;
      if ((price - last.close) * limitDraft >= 0) { setMsg(limitDraft > 0 ? "LIMIT KUPI mora biti ISPOD trenutne cijene (za iznad koristi KUPI)." : "LIMIT PRODAJ mora biti IZNAD trenutne cijene (za ispod koristi PRODAJ)."); return; }
      setActive({ dir: limitDraft, idx: cursor, time: last.time, entry: price, sl: null, tp: null, kind: "limit", filled: false });
      setLimitDraft(null);
      setMsg(`Limit ${limitDraft > 0 ? "KUPI" : "PRODAJ"} na ${fmtPrice(price)}. Sad klikni STOP.`);
      return;
    }
    if (!active) return;
    if (active.sl === null) {
      if ((price - active.entry) * active.dir >= 0) { setMsg("STOP mora biti ispod ulaza za kupnju / iznad za prodaju."); return; }
      setActive({ ...active, sl: price });
      setMsg("Sad klikni CILJ (take profit).");
    } else if (active.tp === null) {
      if ((price - active.entry) * active.dir <= 0) { setMsg("CILJ mora biti iznad ulaza za kupnju / ispod za prodaju."); return; }
      setActive({ ...active, tp: price });
      setMsg(active.filled ? "Trade je otvoren. Pomiči svijeće naprijed; zatvara se sam na stopu ili cilju, ili ga zatvori ručno." : "Limit čeka. Pomiči svijeće: puni se kad cijena dotakne limit; ako prije dođe do cilja, otkazuje se.");
    }
  };

  const enter = (dir: 1 | -1) => {
    if (!last || cursor === null) return;
    setLimitDraft(null);
    setActive({ dir, idx: cursor, time: last.time, entry: last.close, sl: null, tp: null, kind: "market", filled: true });
    setMsg(`Ulaz ${dir > 0 ? "KUPNJA" : "PRODAJA"} na ${fmtPrice(last.close)}. Sad klikni na chart gdje je STOP.`);
  };

  const enterLimit = (dir: 1 | -1) => {
    if (!last || cursor === null) return;
    setLimitDraft(dir);
    setMsg(`Klikni na chart cijenu limita (${dir > 0 ? "ispod" : "iznad"} trenutne ${fmtPrice(last.close)}).`);
  };
  const awaitingClick = limitDraft !== null || (!!active && (active.sl === null || active.tp === null));
  const lastSmt = [...smtAll].reverse().find((m) => last && m.time <= last.time);

  const n = saved?.n ?? 0;
  const rr = active && active.sl !== null && active.tp !== null ? Math.abs(active.tp - active.entry) / Math.abs(active.entry - active.sl) : null;
  return (
    <div className="grid m1" style={{ gridTemplateColumns: "minmax(0, 1fr) 320px", alignItems: "start" }}>
      <div className="panel" style={{ display: "flex", flexDirection: "column", height: "calc(100vh - 230px)", minHeight: 520 }}>
        <div className="row wrap" style={{ gap: 8, padding: 10, borderBottom: "1px solid var(--border)" }}>
          {blind ? <span className="tag amber" data-testid="challenge-mode">Slijepi izazov: {challenge!.title} · {symbol} · {tf} · datum skriven</span> : <>
          <select value={symbol} onChange={(e) => pickMarket(e.target.value)} style={{ width: "auto", maxWidth: 220, minHeight: 32 }} aria-label="Tržište">
            {mk ? (["fx", "crypto", "stock"] as const).map((k) => (
              <optgroup key={k} label={KIND[k]}>
                {mk.markets.filter((m) => m.kind === k).map((m) => (
                  <option key={m.symbol} value={m.symbol} disabled={!m.available}>{m.symbol}{m.label !== m.symbol ? ` · ${m.label}` : ""}{m.available ? "" : " (nema podataka)"}</option>
                ))}
              </optgroup>
            )) : <option>{symbol}</option>}
          </select>
          <div className="seg">{tfs.map((t) => <button key={t} className={t === tf ? "on" : ""} onClick={() => pickTf(t)}>{t}</button>)}</div>
          <input type="date" min={market?.start ?? "2022-01-10"} max={market?.end ?? "2025-12-12"} aria-label="Početni dan" style={{ width: 150, minHeight: 32 }}
            value={new Date(anchor * 1000).toISOString().slice(0, 10)}
            onChange={(e) => { if (e.target.value) { setAnchor(Math.floor(new Date(`${e.target.value}T06:00:00Z`).getTime() / 1000)); setCursor(null); setActive(null); } }} />
          <button className="btn" onClick={() => { setAnchor(randomDay(market)); setCursor(null); setActive(null); }} title="Nasumičan dan: ne znaš što slijedi">🎲 Nasumičan dan</button>
          </>}
          <span className="grow" />
          <span className="mono small dim" data-testid="replay-now">{last ? (blind ? `${hhmm(last.time)} (Zagreb)` : new Date(last.time * 1000).toLocaleString("hr-HR", { timeZone: "Europe/Zagreb" })) : "…"} · {last ? fmtPrice(last.close) : ""}</span>
        </div>
        {data && data.status !== "ok" ? <div className="nodata">nema podataka · {data.source}</div> : null}
        <div style={{ position: "relative", flex: 1, minHeight: 0 }}>
          <div ref={box} style={{ position: "absolute", inset: 0, cursor: awaitingClick ? "crosshair" : "default" }} />
          <DrawLayer chartRef={chartRef} seriesRef={seriesRef} candles={visible} storeKey={`BT-${challenge?.id ?? symbol}`} passThrough={awaitingClick} />
        </div>
        <div className="small dim" style={{ padding: "4px 10px" }}>Izvor: {data?.source ?? "…"} · stvarne povijesne svijeće, budućnost skrivena</div>
        {smt && peer ? (
          <div className="small" style={{ padding: "0 10px 4px" }} data-testid="smt-legend">
            <span style={{ color: "#A78BFA" }}>● SMT</span> s {peer}: {inv
              ? <>obrnuta korelacija — {symbol} novi high bez novog low-a na {peer} (SMT↓) ili {symbol} novi low bez novog high-a na {peer} (SMT↑), zadnjih {smtLb} svijeća.</>
              : <>samo jedno od dvoje probije svoj high (SMT↓) ili low (SMT↑) zadnjih {smtLb} svijeća.</>}
            {peerData && peerData.status !== "ok" ? <span className="dim" data-testid="smt-nodata"> {peer}: {peerData.source?.startsWith("nema podataka") ? peerData.source : "nema podataka."}</span> : lastSmt ? <span className="dim"> Zadnji: {lastSmt.side === "bear" ? "SMT↓" : "SMT↑"} {blind ? hhmm(lastSmt.time) : new Date(lastSmt.time * 1000).toLocaleString("hr-HR", { timeZone: "Europe/Zagreb" })} ({lastSmt.broke === "a" ? `${symbol} probio, ${peer} nije potvrdio` : `${peer} probio, ${symbol} ne`}).</span> : <span className="dim"> Još nema u vidljivom dijelu.</span>}
          </div>
        ) : null}
        <div className="row wrap" style={{ gap: 8, padding: 10, borderTop: "1px solid var(--border)" }}>
          <button className="btn" onClick={() => step(1)}>▶ 1 svijeća</button>
          <button className="btn" onClick={() => step(10)}>▶▶ 10</button>
          <button className={`btn ${auto ? "on" : ""}`} onClick={() => setAuto(!auto)}>{auto ? "⏸ Pauza" : "⏵ Auto"}</button>
          <button className={`btn ${smt ? "on" : ""}`} disabled={!peer} data-testid="smt-toggle" onClick={() => setSmt(!smt)} title={peer ? `SMT divergencija s ${peer}` : "Za ovo tržište nema koreliranog para"}>SMT{peer ? ` · ${peer}` : " (nema para)"}</button>
          {smt && peers.length > 1 ? (
            <select value={peer} onChange={(e) => setPeerPick(e.target.value)} aria-label="SMT par" data-testid="smt-peer" style={{ width: "auto", minHeight: 32 }}>
              {peers.map((p) => <option key={p} value={p}>{p === "DXY" ? "DXY (sintetički)" : p}</option>)}
            </select>
          ) : null}
          {smt && peer ? (
            <select value={smtLb} onChange={(e) => setSmtLb(Number(e.target.value))} aria-label="SMT svijeća unatrag" style={{ width: "auto", minHeight: 32 }}>
              {[10, 20, 50].map((k) => <option key={k} value={k}>{k} svijeća</option>)}
            </select>
          ) : null}
          <span className="grow" />
          {!active ? (
            <>
              <button className="btn go" style={{ minWidth: 120 }} onClick={() => enter(1)}>KUPI (long)</button>
              <button className="btn" style={{ minWidth: 120, color: "var(--red)", borderColor: "rgba(251,113,133,.5)" }} onClick={() => enter(-1)}>PRODAJ (short)</button>
              <button className={`btn ${limitDraft === 1 ? "on" : ""}`} onClick={() => enterLimit(1)} title="Limit nalog za kupnju ispod cijene">LIMIT KUPI</button>
              <button className={`btn ${limitDraft === -1 ? "on" : ""}`} onClick={() => enterLimit(-1)} title="Limit nalog za prodaju iznad cijene">LIMIT PRODAJ</button>
            </>
          ) : (
            <>
              {active.filled && active.sl !== null && active.tp !== null && last ? <button className="btn primary" onClick={() => finish(active, cursor ?? active.idx, last.close, "ručno")}>Zatvori ručno ({fmtPrice(last.close)})</button> : null}
              <button className="btn" onClick={() => { setActive(null); setMsg(active.filled ? "Ulaz otkazan." : "Limit otkazan."); }}>{active.filled ? "Odustani" : "Otkaži limit"}</button>
            </>
          )}
        </div>
      </div>

      <div style={{ display: "flex", flexDirection: "column", gap: 12 }}>
        <Panel title="Kako radi" sub="backtest na suho">
          <div className="small muted">
            1. Izaberi tržište (forex, kripto, zlato PAXG, dionice) i dan (ili 🎲). Budućnost je skrivena.<br />
            2. Pomiči svijeće ▶ i analiziraj kao uživo.<br />
            3. <b>KUPI/PRODAJ</b> = ulaz na zatvaranju zadnje svijeće, zatim klikni na chart <b>STOP</b> pa <b>CILJ</b>.<br />
            4. Označi zašto si ušao (dolje) i nastavi ▶: trade se zatvara sam na stopu/cilju, ili ručno.<br />            <b>LIMIT KUPI/PRODAJ</b>: klikni cijenu limita, pa STOP i CILJ. Puni se kad svijeća dotakne limit; ako cijena prije dođe do cilja, nalog se otkazuje. Na svijeći punjenja provjerava se samo stop.<br />
            <b>SMT</b>: uključi gumb dolje; ljubičasta točka = samo jedan od para (npr. EURUSD/GBPUSD) probio svoj high/low. Za EURUSD/GBPUSD možeš izabrati i DXY (obrnuta korelacija).<br />
            5. Nakon ~10 tradeova: <b>Generiraj strategiju i kod</b>.
          </div>
          {msg ? <div className="summary info" style={{ marginTop: 8, padding: "6px 10px" }}>{msg}</div> : null}
        </Panel>
        <Panel title="Zašto ulaziš" sub="snima se uz trade">
          <div className="row wrap" style={{ gap: 6 }}>
            {TAGS.map((t) => (
              <button key={t} className={`btn ${tags.includes(t) ? "on" : ""}`} style={{ minHeight: 28, fontSize: 11 }} onClick={() => setTags(tags.includes(t) ? tags.filter((x) => x !== t) : [...tags, t])}>{t}</button>
            ))}
          </div>
          <textarea rows={2} placeholder="bilješka (npr. D FVG, sweep azijskog lowa, CISD M5)" value={note} onChange={(e) => setNote(e.target.value)} style={{ marginTop: 8 }} />
          {active ? (
            <div className="kv small" style={{ marginTop: 8 }}>
              <span className="k">{active.kind === "limit" && !active.filled ? "Limit (čeka)" : "Ulaz"}</span><span className="v">{fmtPrice(active.entry)}</span>
              <span className="k">Stop</span><span className="v">{active.sl === null ? "klikni na chart" : fmtPrice(active.sl)}</span>
              <span className="k">Cilj</span><span className="v">{active.tp === null ? "klikni na chart" : fmtPrice(active.tp)}</span>
              <span className="k">R:R</span><span className="v">{rr ? `1 : ${rr.toFixed(2)}` : "—"}</span>
            </div>
          ) : null}
        </Panel>
        <Panel title="Napredak" right={`${n}/10`}>
          <div className="bar"><i style={{ width: `${Math.min(100, n * 10)}%` }} /></div>
          <div className="kv small" style={{ marginTop: 8 }}>
            <span className="k">Tradeova</span><span className="v">{n}</span>
            <span className="k">Win</span><span className="v">{saved?.win == null ? "—" : `${Math.round(saved.win * 100)} %`}</span>
            <span className="k">Ukupno</span><span className={`v ${(saved?.sum_r ?? 0) >= 0 ? "up" : "down"}`}>{saved?.sum_r ?? 0} R</span>
          </div>
          <button className="btn primary" style={{ width: "100%", marginTop: 10, minHeight: 38 }} disabled={n < 5} onClick={onGenerate}>
            {n < 5 ? `Još ${5 - n} do generiranja (preporuka 10)` : "Generiraj strategiju i kod →"}
          </button>
        </Panel>
      </div>
    </div>
  );
}
