import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api } from "./api";

export interface HubBacktest {
  period?: string | null; win_pct?: number | null; rr?: number | null; expectancy?: number | null; unit: string;
  trades?: number | null; total?: number | null; total_label?: string | null; max_dd?: number | null; max_dd_unit?: string; note?: string;
}
export interface FeedItem {
  id: string; strategy: string; source: string; push_key: string | null; source_name: string; status: string; symbol: string; side: string;
  state: string; phase: string; time: number | null; exit_time?: number | null; entry: number | null; sl: number | null; tp: number | null;
  exit?: number | null; rr: number | null; result: number | null; unit: string; reason: string; tf: string; is_demo: boolean;
  enabled: boolean; taken: boolean | null; smt: boolean; bot?: string; signal_id?: number;
}
export interface HubLive { n: number; win_pct: number | null; rr: number | null; total: number | null; worst: number | null; best: number | null; unit: string; open: number }
export interface HubItem {
  key: string; kind: "bot" | "simpleict" | "ict" | "source" | "user"; name: string; group: string; push_key: string | null;
  status: string; tone: string; tf: string; markets: string[]; rule: string; how: string; backtest: HubBacktest | null;
  mode: "paper" | "signal"; in_bot: boolean; push: boolean; smt: boolean; push_shared_with: string[]; live: HubLive; last: FeedItem[];
  user_strategy_id?: number;
}
export interface HubRes { items: HubItem[]; disclaimer: string; current?: string | null }

export const useHub = () => useQuery({ queryKey: ["strategy-hub"], queryFn: () => api<HubRes>("/api/strategy-hub"), refetchInterval: 120_000 });

export function useHubSet() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: ({ key, ...b }: { key: string; mode?: string; in_bot?: boolean; push?: boolean; smt?: boolean; current?: boolean }) =>
      api<HubItem>(`/api/strategy-hub/${encodeURIComponent(key)}`, { method: "PUT", body: JSON.stringify(b) }),
    onMutate: ({ key, ...b }) => {
      qc.setQueryData<HubRes>(["strategy-hub"], (old) => old && {
        ...old,
        current: b.current === undefined ? old.current : b.current ? key : old.current === key ? null : old.current,
        items: old.items.map((x) => (x.key === key ? { ...x, ...b } as HubItem : x)),
      });
    },
    onSettled: () => {
      qc.invalidateQueries({ queryKey: ["strategy-hub"] });
      qc.invalidateQueries({ queryKey: ["signal-feed"] });
      qc.invalidateQueries({ queryKey: ["signal-sources"] });
      qc.invalidateQueries({ queryKey: ["signals-sent"] });
    },
  });
}

const num = (v: number | null | undefined, d = 1) => (v == null ? "—" : v.toLocaleString("hr-HR", { maximumFractionDigits: d, minimumFractionDigits: d }));
export const unitFmt = (v: number | null | undefined, unit: string, d = 2) =>
  v == null ? "—" : `${v > 0 ? "+" : ""}${num(v, d)}${unit === "%" ? " %" : "R"}`;
export { num };

/** Numbers used for sorting: live results once there are 10 closed trades, otherwise the backtest. */
export function metrics(x: HubItem) {
  const live = x.live.n >= 10;
  const bt = x.backtest;
  return {
    win: live ? x.live.win_pct : bt?.win_pct ?? null,
    profit: bt?.total ?? (x.live.n ? x.live.total : null),
    profitUnit: bt?.total != null ? (bt.total_label ? "%" : bt.unit) : x.live.unit,
    loss: bt?.max_dd ?? (x.live.n ? x.live.worst : null),
    lossUnit: bt?.max_dd != null ? bt.max_dd_unit ?? bt.unit : x.live.unit,
    source: live ? "uživo" : bt ? "backtest" : "nema podataka",
  };
}
