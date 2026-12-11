import { useQuery } from "@tanstack/react-query";
import { CandleChart, type Marker, type PriceLevel } from "./CandleChart";
import { DemoTag } from "./Shell";
import { CHART_TZ } from "../lib/chartTime";
import { api } from "../lib/api";
import type { CandlePoint } from "../lib/types";

export interface TradeLike {
  symbol: string;
  side: "long" | "short" | string;
  time?: number | null;
  entry?: number | null;
  sl?: number | null;
  tp?: number | null;
  exit?: number | null;
  exit_time?: number | null;
}

interface CandleRes { candles: CandlePoint[]; is_demo: boolean; status: string; message?: string | null; source?: string | null }

const TF_SEC: Record<string, number> = { "5m": 300, "15m": 900, "1h": 3600, "4h": 14400, "1d": 86400 };

/** Candles around one trade or signal with entry / SL / TP / exit drawn on it. Read-only. */
export function TradeChart({ t, tf, height = 320 }: { t: TradeLike; tf: string; height?: number }) {
  const tfx = TF_SEC[tf] ? tf : "1h";
  const { data, isLoading, error } = useQuery({
    queryKey: ["candles", t.symbol, tfx],
    queryFn: () => api<CandleRes>(`/api/candles/${t.symbol}?tf=${tfx}&limit=${tfx === "1d" ? 400 : 1500}`),
    staleTime: 60_000,
  });
  if (error) return <div className="nodata" style={{ height }}>nema podataka: {(error as Error).message}</div>;
  if (isLoading || !data) return <div className="nodata" style={{ height }}>Učitavanje…</div>;
  if (!data.candles.length) return <div className="nodata" style={{ height }}>nema podataka{data.message ? ` · ${data.message}` : ""}</div>;
  const step = TF_SEC[tfx];
  let candles = data.candles;
  if (t.time) {
    // show a window around the trade: 120 bars before, 80 after (or to the latest bar)
    const from = t.time - step * 120;
    const to = (t.exit_time ?? t.time) + step * 80;
    const w = candles.filter((c) => c.time >= from && c.time <= to);
    if (w.length > 10) candles = w;
  }
  const inRange = !!t.time && t.time >= data.candles[0].time;
  const levels: PriceLevel[] = [];
  if (t.entry != null) levels.push({ price: t.entry, color: "#cfd6e0", title: "Ulaz" });
  if (t.sl != null) levels.push({ price: t.sl, color: "#fb7185", title: "SL", dashed: true });
  if (t.tp != null) levels.push({ price: t.tp, color: "#6ee7a0", title: "TP", dashed: true });
  if (t.exit != null) levels.push({ price: t.exit, color: "#e9a94a", title: "Izlaz", dashed: true });
  const long = t.side === "long";
  const markers: Marker[] = [];
  const snap = (ts: number) => {
    let best = candles[0].time;
    for (const c of candles) if (c.time <= ts) best = c.time;
    return best;
  };
  if (t.time && inRange) {
    markers.push({ time: snap(t.time), position: long ? "belowBar" : "aboveBar", color: long ? "#6ee7a0" : "#fb7185", shape: long ? "arrowUp" : "arrowDown", text: long ? "KUPNJA" : "PRODAJA" });
  }
  if (t.exit_time && inRange) markers.push({ time: snap(t.exit_time), position: long ? "aboveBar" : "belowBar", color: "#e9a94a", shape: "circle", text: "izlaz" });
  return (
    <div>
      <CandleChart demo={data.is_demo} candles={candles} levels={levels} markers={markers.sort((a, b) => a.time - b.time)} height={height} />
      <div className="row wrap dim small" style={{ gap: 10, marginTop: 6 }}>
        <span className="mono">{t.symbol} · {tfx} · vrijeme: {CHART_TZ}</span>
        {data.source ? <span>izvor: {data.source}</span> : null}
        <DemoTag show={data.is_demo} />
        {t.time && !inRange ? <span className="warn">trejd je stariji od dostupnih svijeća; prikazane su samo razine</span> : null}
      </div>
    </div>
  );
}
