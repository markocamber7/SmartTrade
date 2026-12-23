import { useQuery } from "@tanstack/react-query";
import { PageHead, Panel } from "../components/Shell";
import { api } from "../lib/api";

interface Coin {
  on: boolean; apy7?: number | null; apy3?: number | null; index?: number; mark?: number; checked?: string;
  opened?: string; funding?: number; pnl?: number;
}
interface Closed { coin: string; opened: string; closed: string; days: number; pnl: number; funding: number }
interface Bt {
  annual_pct: number; mean_month_pct: number; p: number; worst_month_pct: number; years_positive: string;
  years_pct: Record<string, number>; pass: boolean; time_in_market_pct?: number;
}
export interface CarryRes {
  state: { since: string | null; updated_at?: string; coins: Record<string, Coin>; closed: Closed[] };
  paper: { n: number; sum_pct: number | null };
  backtest: Record<string, Bt> | null;
  rules: string; source: string; disclaimer: string;
}

const pct = (v?: number | null, d = 1) => (v == null ? "—" : `${(v * 100).toFixed(d)} %`);
const cls = (v?: number | null) => (v == null ? "" : v > 0 ? "green" : "red");
const day = (s?: string | null) => (s ? s.slice(0, 10) : "—");
const LABEL: Record<string, string> = {
  "B/pooled": "Pravilo B · BTC + ETH", "B/BTC-PERPETUAL": "Pravilo B · BTC", "B/ETH-PERPETUAL": "Pravilo B · ETH", "A/pooled": "Uvijek uključeno · BTC + ETH",
};

/** Round 59 (passed backtest): delta-neutral funding carry on Deribit. Signals + paper only, never orders. */
export function CarryScreen() {
  const { data, isLoading, error } = useQuery({ queryKey: ["carry"], queryFn: () => api<CarryRes>("/api/carry"), refetchInterval: 300_000 });
  return (
    <div className="qf-scroll">
      <PageHead eyebrow="STRATEGIJE · KRUG 59 · PROŠLO BACKTEST" title="Funding carry (BTC, ETH)"
        lead="Zarada nije smjer cijene nego funding koji long trgovci plaćaju shortovima. Drži coin i short perpetual iste vrijednosti → cijena se poništi, ostaje funding." />
      {isLoading ? <div className="nodata">učitavam…</div> : error || !data ? <div className="nodata">nema podataka</div> : (
        <>
          <Panel title="Pravila" sub={data.source}><div className="small">{data.rules}</div></Panel>
          <Panel title="Sada" sub={data.state.updated_at ? `provjereno ${data.state.updated_at.slice(0, 16).replace("T", " ")} UTC` : "još nije pokrenuto"}>
            <div data-testid="carry-live">
              {Object.keys(data.state.coins).length === 0 ? <div className="nodata">nema podataka</div> : (
                <table className="tbl"><thead><tr><th>Coin</th><th>Stanje</th><th>Funding 7 d (god.)</th><th>Funding 3 d (god.)</th><th>Otvoreno</th><th>Primljeni funding</th><th>Papirnato</th></tr></thead>
                  <tbody>{Object.entries(data.state.coins).map(([k, c]) => (
                    <tr key={k}><td>{k}</td><td className={c.on ? "green" : "dim"}>{c.on ? "CARRY OTVOREN" : "van tržišta"}</td>
                      <td className={cls(c.apy7)}>{pct(c.apy7)}</td><td className={cls(c.apy3)}>{pct(c.apy3)}</td>
                      <td>{c.on ? day(c.opened) : "—"}</td><td>{c.on ? pct(c.funding, 2) : "—"}</td><td className={cls(c.pnl)}>{c.on ? pct(c.pnl, 2) : "—"}</td></tr>
                  ))}</tbody></table>
              )}
              <div className="small dim">Papirnato od {day(data.state.since)} · zatvoreno {data.paper.n}{data.paper.sum_pct == null ? "" : ` · zbroj ${data.paper.sum_pct.toFixed(2)} %`}</div>
            </div>
          </Panel>
          <Panel title="Backtest (krug 59)" sub="Deribit 2019–2026, s troškovima">
            {!data.backtest ? <div className="nodata">nema podataka</div> : (
              <table className="tbl"><thead><tr><th /><th>Godišnje</th><th>Ø mjesec</th><th>p</th><th>Najgori mjesec</th><th>Godine +</th><th>U tržištu</th><th>Prolaz</th></tr></thead>
                <tbody>{Object.entries(data.backtest).map(([k, b]) => (
                  <tr key={k}><td>{LABEL[k] ?? k}</td><td className={cls(b.annual_pct)}>{b.annual_pct.toFixed(1)} %</td><td>{b.mean_month_pct.toFixed(2)} %</td>
                    <td>{b.p < 0.0001 ? "< 0,0001" : b.p.toPrecision(2)}</td><td>{b.worst_month_pct.toFixed(1)} %</td><td>{b.years_positive}</td>
                    <td>{b.time_in_market_pct == null ? "—" : `${b.time_in_market_pct} %`}</td><td className={b.pass ? "green" : "red"}>{b.pass ? "DA" : "NE"}</td></tr>
                ))}</tbody></table>
            )}
            {data.backtest?.["B/pooled"] && (
              <div className="small">Po godinama (B, BTC + ETH): {Object.entries(data.backtest["B/pooled"].years_pct).map(([y, v]) => `${y} ${v >= 0 ? "+" : ""}${v.toFixed(1)} %`).join(" · ")}</div>
            )}
          </Panel>
          <div className="small dim">{data.disclaimer}</div>
        </>
      )}
    </div>
  );
}
