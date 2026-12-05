import { describe, expect, it } from "vitest";
import { positionOutcome } from "../lib/drawing";

const c = (time: number, low: number, high: number) => ({ time, open: (low + high) / 2, high, low, close: (low + high) / 2 });

describe("positionOutcome", () => {
  const long = { type: "long" as const, p1: { time: 1, price: 100 }, p2: { time: 1, price: 98 }, p3: { time: 9, price: 104 } };
  it("long hits target", () => expect(positionOutcome(long, [c(1, 90, 110), c(2, 99, 101), c(3, 100, 105)]).kind).toBe("cilj"));
  it("long hits stop; entry candle is ignored", () => expect(positionOutcome(long, [c(1, 90, 110), c(2, 97, 101)]).kind).toBe("stop"));
  it("stop wins when both are inside one candle", () => expect(positionOutcome(long, [c(2, 97, 105)]).kind).toBe("stop"));
  it("short and open", () => {
    const short = { type: "short" as const, p1: { time: 1, price: 100 }, p2: { time: 1, price: 102 }, p3: { time: 9, price: 95 } };
    expect(positionOutcome(short, [c(2, 94, 101)]).kind).toBe("cilj");
    expect(positionOutcome(short, [c(2, 99, 101)]).kind).toBe("otvoreno");
  });
});
