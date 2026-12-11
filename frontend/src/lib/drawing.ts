import { fmtPrice } from "./format";

/** Drawing tools shared by the analysis chart and the backtesting replay: types, painting, hit-testing. */
export type Tool = "pointer" | "line" | "ray" | "hline" | "rect" | "fib" | "long" | "short" | "measure" | "note" | "trade" | "alarm" | "erase";
export const TOOLS: { key: Tool; label: string; icon: string; key2?: string }[] = [
  { key: "pointer", label: "Pokazivač (Esc)", icon: "M5 3l14 8-6 2-2 6z" },
  { key: "line", label: "Trend linija (T)", icon: "M4 20L20 4", key2: "t" },
  { key: "ray", label: "Zraka: linija produžena udesno (Z)", icon: "M4 18L14 8M14 8l6-6M4 18h0", key2: "z" },
  { key: "hline", label: "Horizontalna linija (H)", icon: "M3 12h18", key2: "h" },
  { key: "rect", label: "Pravokutnik / zona (R)", icon: "M4 7h16v10H4z", key2: "r" },
  { key: "fib", label: "Fibonacci povlačenje (F)", icon: "M3 5h18M3 9h18M3 13h18M3 19h18", key2: "f" },
  { key: "long", label: "Long pozicija: ulaz → stop → cilj (L)", icon: "M4 14h16M4 14V5h16v9M4 14v5h16v-5", key2: "l" },
  { key: "short", label: "Short pozicija: ulaz → stop → cilj (S)", icon: "M4 10h16M4 10V5h16v5M4 10v9h16v-9", key2: "s" },
  { key: "measure", label: "Mjerenje (M)", icon: "M4 20L20 4M8 20H4v-4M16 4h4v4", key2: "m" },
  { key: "note", label: "Bilješka (N)", icon: "M5 5h14M12 5v14", key2: "n" },
  { key: "trade", label: "Spremi trade u ručni backtest (ulaz → stop → cilj)", icon: "M4 12h16M4 6h16M4 18h16M12 3v18" },
  { key: "alarm", label: "Alarm: klikni liniju ili zonu, dobiješ push kad je cijena probije (A)", icon: "M6 17h12l-2-3v-4a4 4 0 00-8 0v4zM10 20h4", key2: "a" },
  { key: "erase", label: "Gumica: klikni crtež da ga obrišeš (E)", icon: "M7 20h10M5 14l7-9 7 7-6 8H8z", key2: "e" },
];
export const STEP: Partial<Record<Tool, string[]>> = {
  line: ["početak", "kraj"], ray: ["početak", "smjer"], rect: ["prvi kut", "suprotni kut"], fib: ["početak poteza (1)", "kraj poteza (0)"],
  measure: ["početak", "kraj"], long: ["ULAZ", "STOP (ispod)", "CILJ (iznad, desni rub)"], short: ["ULAZ", "STOP (iznad)", "CILJ (ispod, desni rub)"],
  trade: ["ULAZ", "STOP", "CILJ"], hline: ["cijenu"], note: ["mjesto bilješke"],
};
export const FIB = [0, 0.236, 0.382, 0.5, 0.618, 0.786, 1];
export interface Pt { time: number; price: number }
export interface Drawing { id?: string; type: "line" | "ray" | "hline" | "rect" | "fib" | "long" | "short" | "note"; p1: Pt; p2?: Pt; p3?: Pt; text?: string; alert?: boolean; alerted_at?: string; alerted_price?: number; rearm?: boolean }
export const ALARMABLE = new Set(["hline", "line", "ray", "rect"]);
export type Candle = { time: number; open: number; high: number; low: number; close: number };

/** Did price reach the target or the stop first after the entry candle? Stop wins when both are inside one candle. */
export function positionOutcome(d: Drawing, candles: Candle[]): { kind: "cilj" | "stop" | "otvoreno"; time?: number } {
  if (!d.p2 || !d.p3) return { kind: "otvoreno" };
  const dir = d.type === "long" ? 1 : -1;
  for (const c of candles) {
    if (c.time <= d.p1.time) continue;
    const hitS = dir > 0 ? c.low <= d.p2.price : c.high >= d.p2.price;
    const hitT = dir > 0 ? c.high >= d.p3.price : c.low <= d.p3.price;
    if (hitS) return { kind: "stop", time: c.time };
    if (hitT) return { kind: "cilj", time: c.time };
  }
  return { kind: "otvoreno" };
}


/** How a drawing maps to pixels on this chart; `hov` is the cursor point while placing a drawing. */
export interface DrawView { xOf: (t: number) => number | null; yOf: (p: number) => number | null; right: number; candles: Candle[]; hov: Pt | null }

export function paintDrawing(ctx: CanvasRenderingContext2D, d: Drawing, ghost: boolean, view: DrawView): void {
  const { xOf, yOf, right, candles, hov } = view;
  const x1 = xOf(d.p1.time), y1 = yOf(d.p1.price);
  if (x1 === null || y1 === null) return;
  ctx.globalAlpha = ghost ? 0.6 : 1;
  ctx.strokeStyle = "#E9A94A"; ctx.fillStyle = "#E9A94A"; ctx.lineWidth = 1.2; ctx.font = "10px JetBrains Mono";
  if (d.type === "hline") { ctx.beginPath(); ctx.moveTo(0, y1); ctx.lineTo(right, y1); ctx.stroke(); ctx.fillText(fmtPrice(d.p1.price), 4, y1 - 3); }
  if (d.type === "note") { ctx.font = "11px Inter"; ctx.fillText(`✎ ${d.text ?? ""}`, x1 + 4, y1); }
  const x2 = d.p2 ? xOf(d.p2.time) : null, y2 = d.p2 ? yOf(d.p2.price) : null;
  if (d.p2 && x2 !== null && y2 !== null) {
    if (d.type === "line" || d.type === "ray") {
      let ex: number = x2, ey: number = y2;
      if (d.type === "ray" && x2 !== x1) { ex = x2 > x1 ? right : 0; ey = y1 + ((y2 - y1) * (ex - x1)) / (x2 - x1); }
      ctx.beginPath(); ctx.moveTo(x1, y1); ctx.lineTo(ex, ey); ctx.stroke();
      const dp = d.p2.price - d.p1.price;
      ctx.fillText(`${dp >= 0 ? "+" : ""}${((dp / d.p1.price) * 100).toFixed(2)} %`, x2 + 4, y2 - 4);
    } else if (d.type === "rect") {
      ctx.fillStyle = "rgba(233,169,74,.08)"; ctx.fillRect(x1, y1, x2 - x1, y2 - y1); ctx.strokeRect(x1, y1, x2 - x1, y2 - y1);
      ctx.fillStyle = "#E9A94A"; ctx.fillText(`${fmtPrice(Math.max(d.p1.price, d.p2.price))} – ${fmtPrice(Math.min(d.p1.price, d.p2.price))}`, Math.min(x1, x2) + 4, Math.min(y1, y2) + 11);
    } else if (d.type === "fib") {
      const xa = Math.min(x1, x2), xb = Math.max(x1, x2, xa + 40);
      for (const lv of FIB) {
        const pr = d.p2.price - (d.p2.price - d.p1.price) * lv;
        const yy = yOf(pr);
        if (yy === null) continue;
        ctx.strokeStyle = lv === 0.5 || lv === 0.618 ? "#E9A94A" : "rgba(180,188,200,.55)";
        ctx.beginPath(); ctx.moveTo(xa, yy); ctx.lineTo(xb, yy); ctx.stroke();
        ctx.fillStyle = ctx.strokeStyle; ctx.fillText(`${lv} · ${fmtPrice(pr)}`, xb + 4, yy + 3);
      }
      ctx.setLineDash([4, 4]); ctx.strokeStyle = "rgba(180,188,200,.4)"; ctx.beginPath(); ctx.moveTo(x1, y1); ctx.lineTo(x2, y2); ctx.stroke(); ctx.setLineDash([]);
    } else if ((d.type === "long" || d.type === "short")) {
      const p3 = d.p3 ?? (hov ? { time: Math.max(hov.time, d.p1.time), price: hov.price } : null);
      const xr = p3 ? xOf(p3.time) : null;
      const x3 = Math.max(xr ?? x1 + 80, x1 + 40);
      const risk = Math.abs(d.p1.price - d.p2.price);
      ctx.fillStyle = "rgba(251,113,133,.22)"; ctx.fillRect(x1, Math.min(y1, y2), x3 - x1, Math.abs(y2 - y1));
      ctx.fillStyle = "#FB7185"; ctx.fillText(`Stop ${fmtPrice(d.p2.price)} · ${((risk / d.p1.price) * 100).toFixed(2)} %`, x1 + 4, d.type === "long" ? y2 - 4 : y2 + 12);
      if (p3) {
        const y3 = yOf(p3.price);
        if (y3 !== null) {
          const rew = (p3.price - d.p1.price) * (d.type === "long" ? 1 : -1);
          ctx.fillStyle = "rgba(110,231,160,.18)"; ctx.fillRect(x1, Math.min(y1, y3), x3 - x1, Math.abs(y3 - y1));
          ctx.fillStyle = "#6EE7A0";
          ctx.fillText(`Cilj ${fmtPrice(p3.price)} · ${((rew / d.p1.price) * 100).toFixed(2)} % · R:R 1:${risk > 0 ? (rew / risk).toFixed(2) : "—"}`, x1 + 4, d.type === "long" ? y3 + 12 : y3 - 4);
        }
      }
      ctx.strokeStyle = "#E9ECEF"; ctx.lineWidth = 1.5; ctx.beginPath(); ctx.moveTo(x1, y1); ctx.lineTo(x3, y1); ctx.stroke(); ctx.lineWidth = 1.2;
      const out = d.p3 ? positionOutcome(d, candles) : null;
      ctx.fillStyle = "#E9ECEF";
      ctx.fillText(`${d.type === "long" ? "▲ LONG" : "▼ SHORT"} ${fmtPrice(d.p1.price)}${out ? ` · ${out.kind === "cilj" ? "pogodio cilj" : out.kind === "stop" ? "pogodio stop" : "još otvoreno"}` : ""}`, x1 + 4, d.type === "long" ? y1 - 4 : y1 + 12);
    }
  }
  if (d.alert || d.alerted_at) {
    ctx.font = "11px Inter"; ctx.fillStyle = d.alert ? "#E9A94A" : "#566070";
    ctx.fillText(d.alert ? "🔔 alarm" : `🔕 okinuo ${d.alerted_at ? new Date(d.alerted_at).toLocaleString("hr-HR", { day: "2-digit", month: "2-digit", hour: "2-digit", minute: "2-digit" }) : ""}`, Math.max(4, Math.min(x1 + 6, right - 120)), y1 - 14);
  }
  ctx.globalAlpha = 1;
}

export function hitDrawing(d: Drawing, x: number, y: number, view: DrawView): boolean {
  const { xOf, yOf } = view;
    const x1 = xOf(d.p1.time), y1 = yOf(d.p1.price);
    if (x1 === null || y1 === null) return false;
    if (d.type === "hline") return Math.abs(y - y1) < 6;
    if (d.type === "note") return Math.abs(y - y1) < 10 && x >= x1 - 6 && x <= x1 + 12 + 7 * (d.text?.length ?? 0);
    const x2 = d.p2 ? xOf(d.p2.time) : null, y2 = d.p2 ? yOf(d.p2.price) : null;
    if (x2 === null || y2 === null) return false;
    if (d.type === "line" || d.type === "ray") {
      const ex = d.type === "ray" ? (x2 >= x1 ? 1e5 : -1e5) : x2, ey = d.type === "ray" && x2 !== x1 ? y1 + ((y2 - y1) * (ex - x1)) / (x2 - x1) : y2;
      const dx = ex - x1, dy = ey - y1, L = dx * dx + dy * dy || 1;
      const k = Math.max(0, Math.min(1, ((x - x1) * dx + (y - y1) * dy) / L));
      return Math.hypot(x - (x1 + k * dx), y - (y1 + k * dy)) < 6;
    }
    let xb: number = x2, ys: number[] = [y1, y2];
    if ((d.type === "long" || d.type === "short") && d.p3) { const x3 = xOf(d.p3.time), y3 = yOf(d.p3.price); xb = Math.max(x3 ?? x1 + 40, x1 + 40); if (y3 !== null) ys = [...ys, y3]; }
    if (d.type === "fib") xb = Math.max(x1, x2, Math.min(x1, x2) + 40) + 90;
    return x >= Math.min(x1, xb) - 4 && x <= Math.max(x1, xb) + 4 && y >= Math.min(...ys) - 4 && y <= Math.max(...ys) + 4;
}
