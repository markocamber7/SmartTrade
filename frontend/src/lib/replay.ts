/** Pure helpers for the Backtesting replay: limit-order fills and the SMT divergence indicator (no look-ahead). */

export interface Bar { time: number; open: number; high: number; low: number; close: number }

/** Correlated markets used for SMT; the first one is the default. DXY is the synthetic dollar index (ICE formula). */
export const SMT_PEERS: Record<string, string[]> = {
  EURUSD: ["GBPUSD", "DXY"], GBPUSD: ["EURUSD", "DXY"], US500: ["US100"], US100: ["US500"],
  BTCUSDT: ["ETHUSDT"], ETHUSDT: ["BTCUSDT"],
};

/** Pairs that move opposite to each other (EURUSD up = dollar down = DXY down). */
export function isInverse(a: string, b: string): boolean {
  return (b === "DXY") !== (a === "DXY");
}

export interface LimitOrder { dir: 1 | -1; entry: number; sl: number; tp: number }
export type LimitResult = { kind: "fill"; price: number; stopped: boolean } | { kind: "cancel" } | { kind: "wait" };

/** One new candle for a resting limit order.
 *  Buy limit fills when low <= limit (at the open if the bar gapped through it); sell limit mirrored.
 *  If the target is reached while the limit is NOT touched, the order is cancelled (the move happened without you).
 *  On the fill bar only the stop is checked (conservative: the order of the moves inside the bar is unknown). */
export function limitStep(o: LimitOrder, c: Bar): LimitResult {
  const touched = o.dir > 0 ? c.low <= o.entry : c.high >= o.entry;
  if (!touched) {
    const tpHit = o.dir > 0 ? c.high >= o.tp : c.low <= o.tp;
    return tpHit ? { kind: "cancel" } : { kind: "wait" };
  }
  const price = o.dir > 0 ? Math.min(o.entry, c.open) : Math.max(o.entry, c.open);
  const stopped = o.dir > 0 ? c.low <= o.sl : c.high >= o.sl;
  return { kind: "fill", price, stopped };
}

export interface SmtMark { time: number; side: "bear" | "bull"; broke: "a" | "b" }

/** SMT divergence on bars aligned by time: at bar j, compare each market with ITS OWN extreme of the previous
 *  `lookback` aligned bars. Exactly one of the two makes a new high -> bearish SMT; exactly one makes a new low ->
 *  bullish SMT. With `inverse` (EURUSD vs DXY) B's extremes are mirrored: A's new high is confirmed by B's new LOW.
 *  `side` always refers to market A. Uses bars up to j only. Consecutive marks of the same side are collapsed. */
export function smtMarks(a: Bar[], b: Bar[], lookback = 20, inverse = false): SmtMark[] {
  const bm = new Map(b.map((x) => [x.time, x]));
  const A: Bar[] = [];
  const B: Bar[] = [];
  for (const x of a) {
    const y = bm.get(x.time);
    if (y) { A.push(x); B.push(y); }
  }
  const out: SmtMark[] = [];
  let prev: { bear: boolean; bull: boolean } = { bear: false, bull: false };
  for (let j = lookback; j < A.length; j++) {
    let ha = -Infinity, hb = -Infinity, la = Infinity, lb = Infinity;
    for (let k = j - lookback; k < j; k++) {
      ha = Math.max(ha, A[k].high); hb = Math.max(hb, B[k].high);
      la = Math.min(la, A[k].low); lb = Math.min(lb, B[k].low);
    }
    const upA = A[j].high > ha, dnA = A[j].low < la;
    const hiB = B[j].high > hb, loB = B[j].low < lb;
    const upB = inverse ? loB : hiB, dnB = inverse ? hiB : loB;
    const bear = upA !== upB;
    const bull = dnA !== dnB;
    if (bear && !prev.bear) out.push({ time: A[j].time, side: "bear", broke: upA ? "a" : "b" });
    if (bull && !prev.bull) out.push({ time: A[j].time, side: "bull", broke: dnA ? "a" : "b" });
    prev = { bear, bull };
  }
  return out;
}
