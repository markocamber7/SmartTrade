import { describe, expect, it } from "vitest";
import { ema, rsi, vwap } from "./indicators";

const bars = (closes: number[], vol = 1) => closes.map((c, i) => ({ time: i * 3600, open: c, high: c, low: c, close: c, volume: vol }));

describe("indicators", () => {
  it("ema seeds with the simple average", () => {
    const e = ema(bars([1, 2, 3, 4]), 3);
    expect(e.slice(0, 2)).toEqual([null, null]);
    expect(e[2]).toBe(2);
    expect(e[3]).toBe(3); // 4*0.5 + 2*0.5
  });
  it("rsi is 100 when price only rises and ~50 when it alternates", () => {
    expect(rsi(bars(Array.from({ length: 20 }, (_, i) => i)), 14)[19]).toBe(100);
    const alt = rsi(bars(Array.from({ length: 60 }, (_, i) => (i % 2 ? 11 : 10))), 14)[59]!;
    expect(alt).toBeGreaterThan(40);
    expect(alt).toBeLessThan(60);
  });
  it("vwap restarts each day and needs volume", () => {
    const b = [...bars([10, 20]), { time: 86400, open: 30, high: 30, low: 30, close: 30, volume: 1 }];
    expect(vwap(b)).toEqual([10, 15, 30]);
    expect(vwap(bars([1, 2], 0))).toEqual([null, null]);
  });
});
