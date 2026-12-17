export interface RiskFactor {
  key: string;
  label: string;
  value: number | null;
  display: string;
  points: number | null;
  why: string;
  what_would_change: string;
}

export interface RiskScore {
  level: string | null;
  score: number | null;
  factors: RiskFactor[];
  summary: string;
}

export interface CandlePoint {
  time: number;
  open: number;
  high: number;
  low: number;
  close: number;
}

export interface InstrumentView {
  symbol: string;
  name: string;
  asset_class: string;
  currency: string;
  is_favorite: boolean;
  is_demo: boolean;
  source: string;
  status: "ok" | "no_data";
  message: string;
  price: number | null;
  change_1d: number | null;
  sparkline: number[];
  as_of: string | null;
  risk: RiskScore | null;
  candles?: CandlePoint[];
}

export const ASSET_LABEL: Record<string, string> = {
  stock: "Dionice",
  etf: "ETF",
  crypto: "Kripto",
  metal: "Zlato",
  fx: "Valute",
  index: "Indeksi",
};
