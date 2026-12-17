import { useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { api } from "../lib/api";
import { fmtPrice } from "../lib/format";
import { Panel } from "./Shell";

export interface BriefCard {
  symbol: string; name: string; asset_class: string; bias: "BUY" | "SELL" | "NEUTRAL"; bias_hr: string; rec: string;
  score: number | null; confidence: string; components: string; headline: string; why: string[];
  price: number | null; as_of: string | null; week_chg: number | null;
  levels: { support: number; resistance: number; week_lo: number; week_hi: number } | null;
  plan: string | null; risk: string[]; events: CalEv[]; price_source: string | null;
  rank_score?: number; rank_why?: string;
}
interface CalEv { time: string; day: string; date: string; hhmm: string; ccy: string; title: string; central_bank: boolean; is_demo: boolean }
export interface Brief {
  generated_at: string; week: { from: string; to: string }; horizon: string; horizon_hr: string; horizons: Record<string, string>;
  selected: BriefCard | null; focus: BriefCard[]; last_week: string[]; calendar: CalEv[]; warning: string | null;
  n_elements: number; n_with_prices: number; note: string;
}

const BIAS_TAG: Record<string, string> = { BUY: "green", SELL: "red", NEUTRAL: "" };
const pct = (v: number | null | undefined) => (v == null ? "" : `${v >= 0 ? "+" : ""}${(v * 100).toFixed(2).replace(".", ",")} %`);
const ddmm = (iso: string) => { const [, m, d] = iso.split("-"); return `${d}.${m}.`; };

export function BiasTag({ bias, label, big }: { bias: string; label?: string; big?: boolean }) {
  return <span className={`tag ${BIAS_TAG[bias] ?? ""}`} style={big ? { fontSize: 15, padding: "6px 12px", fontWeight: 700 } : { fontWeight: 700 }}>{label ?? (bias === "NEUTRAL" ? "NEUTRALNO" : bias)}</span>;
}

/** One element written like a weekly note: "EURUSD — bias SELL | 1.0783 (−0.4 %)", why, levels, plan, risk. */
export function ElementNote({ c, onPick, testId, inBanner }: { c: BriefCard; onPick?: (s: string) => void; testId?: string; inBanner?: boolean }) {
  return (
    <div data-testid={testId} style={{ padding: inBanner ? "10px 0 0" : "12px 0", borderBottom: inBanner ? undefined : "1px solid var(--border)" }}>
      <div className="row wrap" style={{ gap: 8, alignItems: "baseline" }}>
        {onPick ? <button className="linkish" onClick={() => onPick(c.symbol)} style={{ background: "none", border: "none", padding: 0, color: "var(--text)", fontWeight: 700, fontSize: 15, cursor: "pointer" }}>{c.symbol}</button> : <b style={{ fontSize: 15 }}>{c.symbol}</b>}
        {inBanner ? null : <><span className="dim">—</span><BiasTag bias={c.bias} label={c.bias_hr} /></>}
        <span className="mono">{c.price == null ? "nema podataka" : fmtPrice(c.price)}</span>
        {c.week_chg != null ? <span className={`mono small ${c.week_chg >= 0 ? "up" : "down"}`}>({pct(c.week_chg)} tjedno)</span> : null}
        {c.rank_why ? <span className="dim small">· {c.rank_why}</span> : null}
      </div>
      <div className="small" style={{ marginTop: 6, lineHeight: 1.55, color: "var(--text-2)" }}>
        {c.headline} {c.why.length ? <>Razlozi: {c.why.join("; ")}.</> : null}
      </div>
      {c.plan ? <div className="small" style={{ marginTop: 4, lineHeight: 1.55 }}>{c.plan}</div> : null}
      {c.risk.length ? <div className="small" style={{ marginTop: 4, color: "var(--amber)" }}>⚠ {c.risk.join(" ")}</div> : null}
      <div className="dim small mono" style={{ marginTop: 4 }}>ocjena {c.score == null ? "—" : c.score.toFixed(1).replace(".", ",")} ({c.components}) · pouzdanost {c.confidence}{c.price_source ? ` · cijena: ${c.price_source}${c.as_of ? ` ${c.as_of}` : ""}` : ""}</div>
    </div>
  );
}

/** Big BUY / SELL / NEUTRALNO banner for the chosen element (fundamentals + news, not technicals). */
export function DirectionBanner({ symbol }: { symbol: string }) {
  const { data, isLoading } = useQuery({ queryKey: ["weekly-brief", "sel", symbol], queryFn: () => api<Brief>(`/api/news-desk/brief?horizon=swing&symbol=${symbol}`), refetchInterval: 300_000 });
  const c = data?.selected;
  return (
    <section className="panel" style={{ padding: 12, marginBottom: 12 }} data-testid="direction-banner">
      <div className="row wrap" style={{ gap: 10, alignItems: "center" }}>
        <span className="eyebrow">SMJER ZA {symbol}</span>
        {c ? <BiasTag bias={c.bias} label={c.bias_hr} big /> : <span className="dim small">{isLoading ? "računam…" : "nema podataka"}</span>}
        {c ? <span className="dim small">prema fundamentima i vijestima · pouzdanost {c.confidence}</span> : null}
      </div>
      {c ? <ElementNote c={c} inBanner /> : null}
    </section>
  );
}

/** Tjedni presjek tržišta in the style of an analyst's weekly note, with the best elements per horizon. */
export function WeeklyBrief({ onPick }: { onPick: (s: string) => void }) {
  const [h, setH] = useState("swing");
  const { data: d, isLoading, error } = useQuery({ queryKey: ["weekly-brief", h], queryFn: () => api<Brief>(`/api/news-desk/brief?horizon=${h}`), refetchInterval: 300_000 });
  const days: [string, CalEv[]][] = [];
  for (const e of d?.calendar ?? []) {
    const last = days[days.length - 1];
    if (last && last[0] === e.date) last[1].push(e); else days.push([e.date, [e]]);
  }
  return (
    <Panel title={d ? `Tjedni presjek tržišta · ${ddmm(d.week.from)}–${ddmm(d.week.to)}` : "Tjedni presjek tržišta"} sub="prošli tjedan · elementi u fokusu · kalendar" style={{ marginTop: 16 }}
      right={<div className="seg" role="tablist" aria-label="Horizont">{Object.entries(d?.horizons ?? { intraday: "Intraday", swing: "Swing", invest: "Ulaganje" }).map(([k, l]) => <button key={k} role="tab" aria-selected={h === k} className={h === k ? "on" : ""} onClick={() => setH(k)}>{l.split(" (")[0]}</button>)}</div>}>
      <div data-testid="weekly-brief">
        {error ? <div className="nodata">nema podataka: {(error as Error).message}</div> : null}
        {isLoading ? <div className="nodata">Učitavam tjedni presjek…</div> : null}
        {d ? (
          <>
            <div className="eyebrow">PROŠLI TJEDAN</div>
            {d.last_week.length ? <ul className="small" style={{ margin: "6px 0 0 16px", padding: 0, lineHeight: 1.6 }}>{d.last_week.map((l) => <li key={l}>{l}</li>)}</ul> : <div className="dim small">nema podataka (nema stvarnih dnevnih cijena ni FRED podataka)</div>}
            <div className="eyebrow" style={{ marginTop: 14 }}>NAJBOLJI ELEMENTI · {d.horizon_hr.toUpperCase()}</div>
            {d.focus.length ? d.focus.map((c) => <ElementNote key={c.symbol} c={c} onPick={onPick} testId="brief-focus" />) : (
              <div className="nodata">Nema elemenata s jasnim BUY / SELL smjerom za ovaj horizont ({d.n_with_prices} od {d.n_elements} elemenata ima stvarne cijene). Bolje ne trgovati nego trgovati bez razloga.</div>
            )}
            <div className="eyebrow" style={{ marginTop: 14 }}>KALENDAR (CET) · VAŽNE OBJAVE</div>
            {days.length ? (
              <div className="small mono" style={{ marginTop: 6, lineHeight: 1.7 }}>
                {days.map(([date, evs]) => (
                  <div key={date}><b>{evs[0].day} {ddmm(date)}</b> — {evs.map((e, i) => <span key={i} style={e.central_bank ? { color: "var(--amber)" } : undefined}>{i ? " | " : ""}{e.hhmm} {e.ccy} {e.title}{e.is_demo ? " (DEMO)" : ""}</span>)}</div>
                ))}
              </div>
            ) : <div className="dim small">nema podataka (kalendar nije pročitan ili nema važnih objava)</div>}
            {d.warning ? <div className="summary info" style={{ marginTop: 12, padding: "8px 12px" }}>⚠ {d.warning}</div> : null}
            <div className="dim small" style={{ marginTop: 10 }}>{d.note}</div>
          </>
        ) : null}
      </div>
    </Panel>
  );
}
