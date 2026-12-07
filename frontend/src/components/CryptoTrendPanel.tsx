import { useQuery } from "@tanstack/react-query";
import { api } from "../lib/api";
import { fmtNum, fmtPrice } from "../lib/format";
import { Card, DemoBadge, Disclaimer, Loading, NoData, UnverifiedBadge } from "./ui";

interface Cell { n: number; win: number | null; mean_r: number | null; ci: (number | null)[] }
interface Coin {
  symbol: string; status: string; message?: string; is_demo: boolean; price?: number;
  position?: { direction: string; since: string; entry: number; initial_stop: number; size?: { risk_usd: number; units: number; notional: number } } | null;
  recent?: { direction: string; entry_date: string; exit_date: string; r: number }[];
}
interface Paper { since: string | null; n: number; mean_r: number | null; win: number | null; total_r?: number; open: number; backtest_mean_r?: number;
  trades: { symbol: string; direction: string; entry_date: string; exit_date: string; r: number }[] }
interface Resp { paper?: Paper; name: string; rule: string; note: string; validated: boolean; stats: { cells: Record<string, Cell>; pooled_all: Cell }; coins: Coin[] }

const PER: Record<string, string> = { train: "2020–23", val: "2024", test: "2025–26 (test)" };

export function CryptoTrendPanel() {
  const q = useQuery({ queryKey: ["crypto-trend"], queryFn: () => api<Resp>("/api/trading/crypto-trend"), refetchInterval: 300_000 });
  if (q.isLoading) return <Loading />;
  const d = q.data;
  if (!d) return <Card><NoData /></Card>;
  const all = d.stats.pooled_all;
  return (
    <>
      <Card>
        <div className="row between"><h3 style={{ margin: 0 }}>{d.name}</h3><UnverifiedBadge show={!d.validated} /></div>
        <div className="small muted" style={{ margin: "6px 0" }}>{d.rule}</div>
        <div className="banner">{d.note}</div>
        {all?.n ? (
          <div className="small">Backtest 2020–2026 (s troškovima): <b>{all.n}</b> tradeova · win <b>{Math.round((all.win ?? 0) * 100)} %</b> · Ø <b>{fmtNum(all.mean_r, 2)} R</b> · 95 % CI {fmtNum(all.ci[0], 2)}…{fmtNum(all.ci[1], 2)}</div>
        ) : null}
        <table className="small mono" style={{ width: "100%", marginTop: 8, borderCollapse: "collapse" }}>
          <thead><tr className="muted" style={{ textAlign: "right" }}><th style={{ textAlign: "left" }}>Ćelija</th><th>n</th><th>Win</th><th>Ø R</th></tr></thead>
          <tbody>
            {Object.entries(d.stats.cells).map(([k, c]) => {
              const [s, p] = k.split("/");
              return (
                <tr key={k} style={{ textAlign: "right", borderTop: "1px solid var(--border)" }}>
                  <td style={{ textAlign: "left", padding: "3px 0" }}>{s.replace("USDT", "")} · {PER[p] ?? p}</td>
                  <td>{c.n}</td><td>{c.win === null ? "—" : `${Math.round(c.win * 100)} %`}</td>
                  <td className={(c.mean_r ?? 0) >= 0 ? "up" : "down"}>{fmtNum(c.mean_r, 2)}</td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </Card>
      <Card>
        <div className="row between"><h3 style={{ margin: 0 }}>Papirnato praćenje</h3><UnverifiedBadge show /></div>
        {!d.paper?.since ? <div className="small muted" style={{ marginTop: 6 }}>Počinje sa sljedećim dnevnim pokretanjem (00:11 UTC).</div> : (
          <div data-testid="ctrend-paper">
            <div className="small" style={{ margin: "6px 0" }}>Od <b>{d.paper.since}</b>: zatvoreno <b>{d.paper.n}</b> · Ø <b>{fmtNum(d.paper.mean_r, 2)} R</b>
              {" "}· win {d.paper.win == null ? "—" : `${Math.round(d.paper.win * 100)} %`} · ukupno {fmtNum(d.paper.total_r ?? 0, 1)} R · otvoreno {d.paper.open}
              {" "}· backtest očekuje ~+{fmtNum(d.paper.backtest_mean_r ?? 0.12, 2)} R po tradeu (rizik 0,25 %, račun 10 000 USD)</div>
            {d.paper.trades.slice(0, 12).map((t) => (
              <div key={`${t.symbol}-${t.entry_date}`} className="row between small mono" style={{ padding: "2px 0" }}>
                <span>{t.symbol.replace("USDT", "")} {t.direction === "long" ? "▲" : "▼"} {t.entry_date} → {t.exit_date}</span>
                <span className={t.r >= 0 ? "up" : "down"}>{t.r > 0 ? "+" : ""}{fmtNum(t.r, 2)} R</span>
              </div>
            ))}
          </div>
        )}
      </Card>
      {d.coins.map((c) => (
        <Card key={c.symbol}>
          <div className="row between">
            <h3 style={{ margin: 0 }}>{c.symbol.replace("USDT", "")}</h3>
            <div className="row" style={{ gap: 6 }}>{c.is_demo ? <DemoBadge /> : null}<span className="mono">{fmtPrice(c.price)}</span></div>
          </div>
          {c.status !== "ok" ? <NoData text={`Nema podataka. ${c.message ?? ""}`} /> : (
            <>
              {c.position ? (
                <div style={{ margin: "8px 0" }}>
                  <span className={`badge ${c.position.direction === "long" ? "buy" : "sell"}`}>{c.position.direction === "long" ? "LONG" : "SHORT"}</span>
                  <span className="small"> od {c.position.since} · ulaz ~{fmtPrice(c.position.entry)} · početni SL {fmtPrice(c.position.initial_stop)} (zatim trailing)
                    {c.position.size ? ` · uz 0,25 % rizika: ${fmtNum(c.position.size.units, 4)} jed. (~${fmtNum(c.position.size.notional, 0)} USD)` : ""}</span>
                </div>
              ) : <div className="small muted" style={{ margin: "8px 0" }}>Trenutno nema otvorene pozicije — čeka se novi signal.</div>}
              <div className="small muted">Zadnji tradeovi:</div>
              {(c.recent ?? []).map((t, i) => (
                <div key={i} className="row between small mono" style={{ padding: "3px 0" }}>
                  <span>{t.direction === "long" ? "▲" : "▼"} {t.entry_date} → {t.exit_date}</span>
                  <span className={t.r >= 0 ? "up" : "down"}>{t.r > 0 ? "+" : ""}{fmtNum(t.r, 2)} R</span>
                </div>
              ))}
            </>
          )}
        </Card>
      ))}
      <Disclaimer />
    </>
  );
}
