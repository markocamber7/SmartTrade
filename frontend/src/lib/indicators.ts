/** Chart indicators computed in the browser from the candles shown. Each returns one value per candle (null = warm-up). */
export interface Bar { time: number; open: number; high: number; low: number; close: number; volume?: number }

export function ema(bars: Bar[], n: number): (number | null)[] {
  const k = 2 / (n + 1);
  const out: (number | null)[] = [];
  let prev: number | null = null;
  let sum = 0;
  bars.forEach((b, i) => {
    if (i < n - 1) { sum += b.close; out.push(null); return; }
    if (prev === null) { prev = (sum + b.close) / n; out.push(prev); return; } // seed with the simple average
    prev = b.close * k + prev * (1 - k);
    out.push(prev);
  });
  return out;
}

/** Wilder's RSI. */
export function rsi(bars: Bar[], n = 14): (number | null)[] {
  const out: (number | null)[] = bars.map(() => null);
  if (bars.length <= n) return out;
  let gain = 0, loss = 0;
  for (let i = 1; i <= n; i++) {
    const d = bars[i].close - bars[i - 1].close;
    if (d >= 0) gain += d; else loss -= d;
  }
  gain /= n; loss /= n;
  const val = () => (loss === 0 ? 100 : 100 - 100 / (1 + gain / loss));
  out[n] = val();
  for (let i = n + 1; i < bars.length; i++) {
    const d = bars[i].close - bars[i - 1].close;
    gain = (gain * (n - 1) + Math.max(d, 0)) / n;
    loss = (loss * (n - 1) + Math.max(-d, 0)) / n;
    out[i] = val();
  }
  return out;
}

/** VWAP that restarts each UTC day; null for every bar when the source has no volume. */
export function vwap(bars: Bar[]): (number | null)[] {
  if (!bars.some((b) => (b.volume ?? 0) > 0)) return bars.map(() => null);
  let day = -1, pv = 0, v = 0;
  return bars.map((b) => {
    const d = Math.floor(b.time / 86400);
    if (d !== day) { day = d; pv = 0; v = 0; }
    const vol = b.volume ?? 0;
    pv += ((b.high + b.low + b.close) / 3) * vol;
    v += vol;
    return v > 0 ? pv / v : null;
  });
}

export const hasVolume = (bars: Bar[]) => bars.some((b) => (b.volume ?? 0) > 0);
