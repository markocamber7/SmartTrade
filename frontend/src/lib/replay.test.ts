import { describe, expect, it } from "vitest";
import { isInverse, limitStep, smtMarks, type Bar } from "./replay";

const bar = (time: number, open: number, high: number, low: number, close: number): Bar => ({ time, open, high, low, close });

describe("limitStep", () => {
  const buy = { dir: 1 as const, entry: 99, sl: 98, tp: 103 };
  it("waits while the limit is not touched", () => {
    expect(limitStep(buy, bar(1, 100, 101, 99.5, 100.5))).toEqual({ kind: "wait" });
  });
  it("fills at the limit, or at the open after a gap through it", () => {
    expect(limitStep(buy, bar(1, 100, 100.2, 98.8, 99.2))).toEqual({ kind: "fill", price: 99, stopped: false });
    expect(limitStep(buy, bar(1, 98.6, 99.5, 98.4, 99.1))).toEqual({ kind: "fill", price: 98.6, stopped: false });
  });
  it("checks only the stop on the fill bar", () => {
    expect(limitStep(buy, bar(1, 100, 104, 97.5, 99))).toEqual({ kind: "fill", price: 99, stopped: true });
  });
  it("cancels when the target comes first", () => {
    expect(limitStep(buy, bar(1, 100, 103.5, 99.5, 103))).toEqual({ kind: "cancel" });
  });
  it("mirrors for a sell limit", () => {
    const sell = { dir: -1 as const, entry: 101, sl: 102, tp: 97 };
    expect(limitStep(sell, bar(1, 100, 101.2, 99.8, 100.5))).toEqual({ kind: "fill", price: 101, stopped: false });
    expect(limitStep(sell, bar(1, 101.5, 101.8, 100.9, 101))).toEqual({ kind: "fill", price: 101.5, stopped: false });
    expect(limitStep(sell, bar(1, 100, 100.5, 96.5, 97))).toEqual({ kind: "cancel" });
  });
});

describe("smtMarks", () => {
  const flat = (n: number, px: number, t0 = 0) => Array.from({ length: n }, (_, i) => bar(t0 + i, px, px + 1, px - 1, px));
  it("bearish SMT when only one market makes a new high", () => {
    const a = [...flat(5, 100), bar(5, 100, 102, 99.5, 101.5)]; // A breaks its 5-bar high
    const b = [...flat(5, 50), bar(5, 50, 50.5, 49.5, 50)]; // B does not
    expect(smtMarks(a, b, 5)).toEqual([{ time: 5, side: "bear", broke: "a" }]);
  });
  it("no SMT when both break, bullish when only the peer makes a new low", () => {
    const a = [...flat(5, 100), bar(5, 100, 102, 99.5, 101.5)];
    const b = [...flat(5, 50), bar(5, 50, 52, 49.5, 51)];
    expect(smtMarks(a, b, 5)).toEqual([]);
    const a2 = [...flat(5, 100), bar(5, 100, 100.5, 99.5, 100)];
    const b2 = [...flat(5, 50), bar(5, 50, 50.5, 48, 48.5)];
    expect(smtMarks(a2, b2, 5)).toEqual([{ time: 5, side: "bull", broke: "b" }]);
  });
  it("aligns by time, ignores bars missing in the peer and has no look-ahead", () => {
    const a = [...flat(6, 100), bar(6, 100, 102, 99.5, 101.5), bar(7, 101, 103, 100, 102)];
    const b = flat(8, 50).filter((x) => x.time !== 3);
    const full = smtMarks(a, b, 5);
    const part = smtMarks(a.slice(0, 7), b, 5);
    expect(full[0]).toEqual(part[0]);
    expect(full.length).toBe(1); // the run of bearish bars is collapsed to its first bar
  });
  it("inverse pair (EURUSD vs DXY): A's new high confirmed by B's new low, divergence otherwise", () => {
    const a = [...flat(5, 100), bar(5, 100, 102, 99.5, 101.5)]; // EURUSD new high
    const confirmed = [...flat(5, 50), bar(5, 50, 50.5, 48, 48.5)]; // DXY new low = same move
    expect(smtMarks(a, confirmed, 5, true)).toEqual([]);
    const diverged = [...flat(5, 50), bar(5, 50, 50.5, 49.5, 50)]; // DXY no new low -> bearish SMT on EURUSD
    expect(smtMarks(a, diverged, 5, true)).toEqual([{ time: 5, side: "bear", broke: "a" }]);
    const a2 = [...flat(5, 100), bar(5, 100, 100.5, 99.5, 100)];
    const dxyHigh = [...flat(5, 50), bar(5, 50, 52, 49.5, 51)]; // DXY new high, EURUSD no new low -> bullish
    expect(smtMarks(a2, dxyHigh, 5, true)).toEqual([{ time: 5, side: "bull", broke: "b" }]);
  });
  it("isInverse only for DXY against a non-DXY market", () => {
    expect(isInverse("EURUSD", "DXY")).toBe(true);
    expect(isInverse("EURUSD", "GBPUSD")).toBe(false);
  });
});
