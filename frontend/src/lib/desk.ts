import { useQuery } from "@tanstack/react-query";
import { api } from "./api";

export interface Guard {
  allowed: boolean; used_today: number; remaining_today: number; used_week: number; consecutive_losses: number; reason: string;
}
export interface DeskStatus {
  time: string; sources_running: number; sources_total: number; paper_day: number; paper_days: number; paper_trades: number;
  risk_used_today: number; risk_limit: number; guard: Guard; decisions_pending: number; ai_tokens_today: number;
  ai_token_budget: number; ai_enabled: boolean; lab_configs: number; any_demo: boolean; account: number; account_currency: string;
}
export interface TickerEvent { time: string | null; kind: string; text: string }
export interface SourceRow { key: string; label: string; status: string; today: number | null; spark: number[]; detail: string }
export interface OutputRow { key: string; label: string; today: number; spark: number[]; sub: string }
export interface Overview {
  funnel: { ideas: number; tested: number; passed_filter: number; passed_test: number; paper_trades: number; paper_day: number; mean_r: number | null; paper_n: number };
  active_signal: null | { symbol: string; direction: string; phase: string; entry: number | null; stop: number | null; target: number | null; rr: number | null; is_demo: boolean; created_at: string };
  sources: SourceRow[]; outputs: OutputRow[];
  contexts: { symbol: string; name: string; bias: Record<string, number | null>; fund: number | null; is_demo: boolean; price: number | null; change_1d: number | null }[];
  strategy_status: string; guard: Guard;
}
export interface Bias { dir: number; target: number; close: number }
export interface SideRisk { level: string; points: number; reasons: { tone: string; text: string }[] }
export interface Position {
  risk_fraction: number; risk_amount: number; stop_distance: number; stop_pips: number | null; size: number | null; size_unit: string;
  rr: number | null; actual_risk_amount: number | null; message: string;
}
export interface NewsRow { time: string; title: string; source: string; url: string | null; kind: string; impact: string; stance: string; meaning?: string | null }
export interface Analysis {
  symbol: string; name: string; asset_class: string; currency: string; price: number | null; change_1d: number | null; as_of: string | null;
  is_demo: boolean; source: string; status: string; summary: { tone: string; text: string };
  risk: {
    level: string; base_level: string | null; risk_fraction: number;
    setup: null | { source: string; dir: number; entry: number; stop: number; target: number | null };
    position: Position | null; guard: Guard; account: number; account_currency: string; atr_h1: number | null;
    short_term?: { long: SideRisk; short: SideRisk; trend: string };
    long_term?: { level: string; reasons: { tone: string; text: string }[]; applicable: boolean };
  };
  reasons: { tone: string; text: string }[];
  bias: Record<string, Bias | null>; htf_dir: number; levels: Record<string, number>;
  fvg_h4: null | { dir: number; bottom: number; top: number; time: number };
  narrative_tf: string; entry_tf: string;
  fundamentals: { score: number | null; raw?: number; items: { label: string; value: string }[]; sources: string[]; is_demo: boolean; status: string; message?: string };
  against_fundamentals: boolean; news: NewsRow[]; event: null | { title: string; time: string }; strategy_validated: boolean;
}
export interface WatchItem {
  symbol: string; name: string; asset_class: string; is_demo: boolean; price: number | null; change_1d: number | null; sparkline: number[];
  status: string; is_favorite: boolean;
}
export interface DeskCard {
  symbol: string; name: string; asset_class: string; price: number | null; change_1d: number | null; is_demo: boolean;
  candles: { t: number; o: number; h: number; l: number; c: number }[]; tag: string | null; rr?: number | null;
}
export interface SignalDesk {
  symbol: string; analysis: Analysis; cards: DeskCard[];
  modules: { key: string; label: string; value: string; state: string }[];
  decision: string; tag?: string; ladder: { label: string; price: number; current?: boolean; range?: number[] }[];
  radar: { axis: string; v: number | null }[]; log: TickerEvent[];
}
export interface LabView {
  status: string; generated_at: string;
  kpi: { tested: number; random_search: number; passed_filter: number; tests_opened: number; approved: number };
  stations: { key: string; no: string; name: string; state: string; value: string; sub: string; detail: Record<string, unknown> }[];
  rejection_reasons: [string, number][]; events: { round: string; kind: string; text: string }[];
  strategy_book: { round: number; name: string; n: number; mean_r: number; win: number; p: number; passes: boolean }[];
}
export interface Curve {
  id: string; market: string; round: number; kind: string; n_is: number; mean_r_is: number; mean_r_oos: number | null;
  outcome: "ispod_praga" | "prosla_filter" | "pala_oos" | "odobrena" | "test_tece"; is: number[]; oos: number[] | null;
}
export interface CurvesView {
  status: string; curves: Curve[]; note: string;
  stats: { tested: number; passed_filter: number; mean_r_is: number | null; mean_r_oos: number | null; oos_n: number; held_share: number | null };
}
export interface ChartData {
  symbol: string; tf: string; status: string; is_demo: boolean; source: string;
  candles: { time: number; open: number; high: number; low: number; close: number; volume?: number }[];
  levels: Record<string, number>; fvgs: { from: number; bottom: number; top: number; dir: number }[];
  sessions: { name: string; from: number; to: number }[];
  marks: { kind: string; time: number; price: number; dir?: number }[];
  lines: { label: string; price: number }[]; histdata_available: boolean; message?: string;
}

export const useStatus = () => useQuery({ queryKey: ["desk", "status"], queryFn: () => api<DeskStatus>("/api/desk/status"), refetchInterval: 30_000 });
export const useTicker = () =>
  useQuery({ queryKey: ["desk", "ticker"], queryFn: () => api<{ items: TickerEvent[] }>("/api/desk/ticker"), refetchInterval: 20_000 });
export const useWatchlist = () =>
  useQuery({ queryKey: ["watchlist"], queryFn: () => api<{ items: WatchItem[]; any_demo: boolean }>("/api/watchlist?all=true"), refetchInterval: 60_000 });

export const ASSET_TABS: { key: string; label: string; classes: string[] }[] = [
  { key: "fx", label: "Valute", classes: ["fx"] },
  { key: "index", label: "Indeksi", classes: ["index"] },
  { key: "etf", label: "ETF", classes: ["etf"] },
  { key: "stock", label: "Dionice", classes: ["stock"] },
  { key: "commodity", label: "Sirovine", classes: ["metal"] },
  { key: "crypto", label: "Kripto", classes: ["crypto"] },
];

export function hhmm(iso: string | null | undefined): string {
  if (!iso) return "--:--";
  return new Date(iso).toLocaleTimeString("hr-HR", { timeZone: "Europe/Zagreb", hour: "2-digit", minute: "2-digit" });
}

export function pct(v: number | null | undefined, digits = 1): string {
  if (v === null || v === undefined || Number.isNaN(v)) return "—";
  return `${(v * 100).toLocaleString("hr-HR", { minimumFractionDigits: digits, maximumFractionDigits: digits })} %`;
}

export function int(v: number | null | undefined): string {
  if (v === null || v === undefined) return "—";
  return Math.round(v).toLocaleString("hr-HR");
}
