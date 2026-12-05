/** Pure helpers for the Backtesting replay: limit-order fills and the SMT divergence indicator (no look-ahead). */

export interface Bar { time: number; open: number; high: number; low: number; close: number }

/** Correlated pairs used for SMT (same pairs as the strategy engine). */
export const SMT_PEER: Record<string, string> = {
  EURUSD: "GBPUSD", GBPUSD: "EURUSD", US500: "US100", US100: "US500", BTCUSDT: "ETHUSDT", ETHUSDT: "BTCUSDT",
};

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
 *  bullish SMT. Uses bars up to j only. Consecutive marks of the same side are collapsed to the first one. */
export function smtMarks(a: Bar[], b: Bar[], lookback = 20): SmtMark[] {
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
    const upA = A[j].high > ha, upB = B[j].high > hb, dnA = A[j].low < la, dnB = B[j].low < lb;
    const bear = upA !== upB;
    const bull = dnA !== dnB;
    if (bear && !prev.bear) out.push({ time: A[j].time, side: "bear", broke: upA ? "a" : "b" });
    if (bull && !prev.bull) out.push({ time: A[j].time, side: "bull", broke: dnA ? "a" : "b" });
    prev = { bear, bull };
  }
  return out;
}
