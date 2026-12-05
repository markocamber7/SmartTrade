import { describe, expect, it } from "vitest";
import { fmtPct, fmtPrice } from "./format";

describe("format", () => {
  it("formats missing values as dash", () => {
    expect(fmtPrice(null)).toBe("—");
    expect(fmtPct(undefined)).toBe("—");
  });
  it("adds sign to positive percentages", () => {
    expect(fmtPct(0.0123).startsWith("+")).toBe(true);
  });
});
