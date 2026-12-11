import { useEffect, useRef } from "react";
import { demoWatermark, localTimeOptions } from "../lib/chartTime";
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
  demo = false,
}: {
  candles: CandlePoint[];
  levels?: PriceLevel[];
  zones?: Zone[];
  markers?: Marker[];
  height?: number;
  demo?: boolean;
}) {
  const ref = useRef<HTMLDivElement>(null);
  useEffect(() => {
    if (!ref.current) return;
    const chart: IChartApi = createChart(ref.current, {
      height,
      layout: { background: { color: "#080B10" }, textColor: "#8A93A1", fontFamily: "JetBrains Mono, monospace", fontSize: 10 },
      grid: { vertLines: { color: "rgba(255,255,255,0.035)" }, horzLines: { color: "rgba(255,255,255,0.035)" } },
      localization: localTimeOptions.localization,
      timeScale: { ...localTimeOptions.timeScale, timeVisible: true, borderColor: "#1A1F26" },
      rightPriceScale: { borderColor: "#1A1F26" },
      autoSize: true,
      watermark: demoWatermark(demo),
    });
    const series = chart.addCandlestickSeries({
      upColor: "#6EE7A0",
      downColor: "#FB7185",
      borderVisible: false,
      wickUpColor: "#6EE7A0",
      wickDownColor: "#FB7185",
    });
    const ref0 = Math.abs(candles[candles.length - 1]?.close ?? levels[0]?.price ?? 1);
    const precision = ref0 >= 1000 ? 1 : ref0 >= 100 ? 2 : ref0 >= 10 ? 3 : 5;
    series.applyOptions({ priceFormat: { type: "price", precision, minMove: 1 / 10 ** precision } });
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
  }, [candles, levels, zones, markers, height, demo]);
  return <div ref={ref} className="chart" style={{ height }} />;
}
