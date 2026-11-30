import { useEffect, useRef } from "react";
import { createChart, LineStyle, type IChartApi, type UTCTimestamp } from "lightweight-charts";
import type { CandlePoint } from "../lib/types";

export interface PriceLevel {
  price: number;
  color: string;
  title: string;
  dashed?: boolean;
}

export interface Zone {
  from: number; // unix seconds
  to: number;
  top: number;
  bottom: number;
  color: string;
}

export interface Marker {
  time: number;
  position: "aboveBar" | "belowBar";
  color: string;
  shape: "arrowUp" | "arrowDown" | "circle";
  text: string;
}

export function CandleChart({
  candles,
  levels = [],
  zones = [],
  markers = [],
  height = 300,
}: {
  candles: CandlePoint[];
  levels?: PriceLevel[];
  zones?: Zone[];
  markers?: Marker[];
  height?: number;
}) {
  const ref = useRef<HTMLDivElement>(null);
  useEffect(() => {
    if (!ref.current) return;
    const chart: IChartApi = createChart(ref.current, {
      height,
      layout: { background: { color: "#171B22" }, textColor: "#9AA3B2", fontFamily: "Inter, sans-serif" },
      grid: { vertLines: { color: "#1f252e" }, horzLines: { color: "#1f252e" } },
      timeScale: { timeVisible: true, borderColor: "#262c36" },
      rightPriceScale: { borderColor: "#262c36" },
      autoSize: true,
    });
    const series = chart.addCandlestickSeries({
      upColor: "#34D399",
      downColor: "#FB7185",
      borderVisible: false,
      wickUpColor: "#34D399",
      wickDownColor: "#FB7185",
    });
    series.setData(candles.map((c) => ({ ...c, time: c.time as UTCTimestamp })));
    // Zones drawn as two-line bands (top/bottom) limited to their time span.
    for (const z of zones) {
      const pts = candles.filter((c) => c.time >= z.from && c.time <= z.to);
      if (pts.length === 0) continue;
      for (const price of [z.top, z.bottom]) {
        const s = chart.addLineSeries({ color: z.color, lineWidth: 2, priceLineVisible: false, lastValueVisible: false });
        s.setData(pts.map((p) => ({ time: p.time as UTCTimestamp, value: price })));
      }
    }
    for (const l of levels) {
      series.createPriceLine({
        price: l.price,
        color: l.color,
        lineWidth: 1,
        lineStyle: l.dashed ? LineStyle.Dashed : LineStyle.Solid,
        axisLabelVisible: true,
        title: l.title,
      });
    }
    if (markers.length) {
      series.setMarkers(
        [...markers].sort((a, b) => a.time - b.time).map((m) => ({ ...m, time: m.time as UTCTimestamp })),
      );
    }
    chart.timeScale().fitContent();
    return () => chart.remove();
  }, [candles, levels, zones, markers, height]);
  return <div ref={ref} className="chart" style={{ height }} />;
}
