import { useQuery } from "@tanstack/react-query";
import { Term } from "./Term";
import { useMemo, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { DemoTag, Panel } from "./Shell";
import { TradeChart } from "./TradeChart";
import { api } from "../lib/api";
import { fmtPrice } from "../lib/format";
import type { FeedItem } from "../lib/hub";
import { BiasNarrativeEntry, SmtCheck, TakeBox } from "./SignalParts";

interface FeedRes {
  items: FeedItem[]; total?: number; enabled: Record<string, boolean>; disclaimer: string;
  strategies?: { key: string; name: string; group: string }[]; first_signal?: string | null;
}

/** Period choices in days; 0 = everything the app has stored. */
const PERIODS: [number, string][] = [[1, "1 dan"], [3, "3 dana"], [7, "7 dana"], [14, "14 dana"], [30, "30 dana"], [90, "3 mj."], [180, "6 mj."], [365, "1 god."], [0, "sve"]];
const PAGE = 200;
const day = (iso: string) => new Date(iso).toLocaleDateString("hr-HR", { dateStyle: "medium" });

const STATE: Record<string, [string, string]> = {
  signal: ["signal", "blue"], otvoren: ["u trejdu", "amber"], zatvoren: ["zatvoren", ""], isteklo: ["isteklo", ""],
};
const when = (t: number | null) => (t ? new Date(t * 1000).toLocaleString("hr-HR", { dateStyle: "short", timeStyle: "short" }) : "—");
const res = (x: FeedItem) => (x.result == null ? null : `${x.result > 0 ? "+" : ""}${x.result.toFixed(2)}${x.unit === "%" ? " %" : "R"}`);

/** Signali → feed: every strategy's signals in one list; pick one to see the chart, the levels and why it fired. */
export function SignalFeed() {
  const [sp, setSp] = useSearchParams();
  // strategy and period live in the URL so "Svi trejdovi" from a strategy's card opens this list already filtered
  const src = sp.get("strategija") ?? "sve";
  const dParam = Number(sp.get("dana") ?? (src === "sve" ? 30 : 0));
  const days = PERIODS.some(([d]) => d === dParam) ? dParam : 30;
  const setParam = (k: string, v: string | null) => { const n = new URLSearchParams(sp); if (v == null) n.delete(k); else n.set(k, v); setSp(n, { replace: true }); };
  const [shown, setShown] = useState(PAGE);
  const q = `/api/signals/feed?days=${days}${src !== "sve" ? `&strategy=${encodeURIComponent(src)}` : ""}`;
  const { data, isLoading, error } = useQuery({ queryKey: ["signal-feed", days, src], queryFn: () => api<FeedRes>(q), refetchInterval: 60_000 });
  // "only enabled strategies" unless none of them fired: a new user would otherwise see an empty list
  const [onlyPick, setOnly] = useState<boolean | null>(null);
  const [state, setState] = useState("sve");
  const [pick, setPick] = useState<string | null>(null);
  const all = useMemo(() => data?.items ?? [], [data]);
  // every strategy in the catalogue, not only those that fired in the loaded period
  const sources = useMemo(() => {
    const m = new Map<string, string>();
    for (const x of data?.strategies ?? []) m.set(x.key, x.name);
    for (const x of all) if (!m.has(x.strategy)) m.set(x.strategy, x.source_name);
    if (src !== "sve" && !m.has(src)) m.set(src, src);
    return [...m.entries()];
  }, [all, data, src]);
  const one = src !== "sve";  // one strategy picked: show its trades even if its push is off
  const only = !one && (onlyPick ?? all.some((x) => x.enabled));
  const rows = all.filter((x) => (!only || x.enabled) && (!one || x.strategy === src) && (state === "sve" || x.state === state));
  const total = data?.total ?? all.length;
  const period = days === 0 ? "cijeloj povijesti" : `zadnjih ${PERIODS.find(([d]) => d === days)?.[1] ?? `${days} dana`}`;
  const sel = rows.find((x) => x.id === pick) ?? rows[0];
  const hidden = all.filter((x) => !x.enabled).length;
  return (
    <Panel title="Signali svih strategija" sub={data ? `${rows.length} prikazano · ${total} u ${period}` : "…"} style={{ marginBottom: 16 }}
      right={<Link to="/signali?v=izvori" className="btn sm">Odaberi strategije</Link>}>
      <div className="row wrap" style={{ gap: 8, marginBottom: 12 }}>
        <div className="seg">
          <button className={only ? "on" : ""} disabled={one} onClick={() => setOnly(true)}>Samo uključene</button>
          <button className={!only ? "on" : ""} onClick={() => setOnly(false)}>Sve{hidden && !one ? ` (+${hidden})` : ""}</button>
        </div>
        <select style={{ width: "auto", maxWidth: "100%" }} value={src} onChange={(e) => { setShown(PAGE); setParam("strategija", e.target.value === "sve" ? null : e.target.value); }} aria-label="Strategija">
          <option value="sve">Sve strategije</option>
          {sources.map(([k, n]) => <option key={k} value={k}>{n}</option>)}
        </select>
        <select style={{ width: "auto" }} value={state} onChange={(e) => setState(e.target.value)} aria-label="Stanje">
          <option value="sve">Sva stanja</option>
          {Object.entries(STATE).map(([k, [l]]) => <option key={k} value={k}>{l}</option>)}
        </select>
        <select style={{ width: "auto" }} value={days} onChange={(e) => { setShown(PAGE); setParam("dana", e.target.value); }} aria-label="Razdoblje">
          {PERIODS.map(([d, l]) => <option key={d} value={d}>{l}</option>)}
        </select>
      </div>
      {error ? <div className="nodata">nema podataka: {(error as Error).message}</div> : null}
      {isLoading ? <div className="nodata">Učitavanje…</div> : null}
      {data ? (
        <div className="dim small" style={{ marginBottom: 10 }} data-testid="feed-history">
          {data.first_signal
            ? `Signali uživo bilježe se od ${day(data.first_signal)} (otkad radi radnik) — starije od toga aplikacija nema.`
            : "Ova strategija još nema nijedan signal uživo."}
          {one ? <> Kako bi prošla u prošlosti: <Link to="/backtesting">Backtesting →</Link></> : null}
          {total > all.length ? ` Učitano najnovijih ${all.length} od ${total}; za starije odaberi jednu strategiju ili kraće razdoblje.` : ""}
        </div>
      ) : null}
      {data && !rows.length ? (
        <div className="nodata">
          Nema signala za odabrani filtar.{only && hidden ? " Neki signali dolaze od isključenih strategija; prikaži „Sve”." : ""} Signali nastaju samo na stvarnim podacima (DEMO se ne broji).
        </div>
      ) : null}
      {sel ? (
        <div className="split" data-testid="signal-feed">
          <div className="feedlist" role="listbox" aria-label="Signali">
            {rows.slice(0, shown).map((x) => {
              const [sl, st] = STATE[x.state] ?? [x.state, ""];
              return (
                <button key={x.id} role="option" aria-selected={x.id === sel.id} className={`fitem ${x.id === sel.id ? "sel" : ""} ${x.enabled ? "" : "off"}`} onClick={() => setPick(x.id)}>
                  <span className="nm"><span className={x.side === "long" ? "up" : "down"}>{x.side === "long" ? "▲" : "▼"}</span> {x.symbol} · {x.source_name}</span>
                  <span className="mt">{when(x.time)} · {x.tf}{x.taken === true ? " · ✓ uzeo" : x.taken === false ? " · nisam uzeo" : ""}</span>
                  <span className="vl">{res(x) ? <span className={(x.result ?? 0) >= 0 ? "up" : "down"}>{res(x)}</span> : <span className={`tag ${st}`}>{sl}</span>}</span>
                </button>
              );
            })}
            {rows.length > shown ? (
              <button className="btn sm" style={{ margin: 8 }} onClick={() => setShown(shown + PAGE)}>Prikaži još ({rows.length - shown})</button>
            ) : null}
          </div>
          <div style={{ minWidth: 0 }}>
            <div className="row between wrap" style={{ gap: 8, marginBottom: 10 }}>
              <div>
                <div className="eyebrow">{sel.source_name} · {sel.tf}</div>
                <div style={{ fontSize: 22, fontWeight: 600, marginTop: 2 }}>
                  {sel.symbol} <span className={sel.side === "long" ? "up" : "down"}>{sel.side === "long" ? "▲ KUPNJA" : "▼ PRODAJA"}</span>
                </div>
              </div>
              <div className="pillrow">
                <span className={`tag ${(STATE[sel.state] ?? ["", ""])[1]}`}>{(STATE[sel.state] ?? [sel.state])[0]}</span>
                <span className={`tag ${sel.status.startsWith("prošao") ? "green" : "amber"}`}>{sel.status}</span>
                {!sel.enabled ? <span className="tag">push isključen</span> : null}
                <DemoTag show={sel.is_demo} />
              </div>
            </div>
            <div className="stats5" style={{ marginBottom: 12 }}>
              <div><div className="l">Ulaz</div><div className="v" style={{ fontSize: 18 }}>{fmtPrice(sel.entry)}</div></div>
              <div><div className="l"><Term k="sl">Stop loss</Term></div><div className="v down" style={{ fontSize: 18 }}>{fmtPrice(sel.sl)}</div></div>
              <div><div className="l"><Term k="tp">Take profit</Term></div><div className="v up" style={{ fontSize: 18 }}>{fmtPrice(sel.tp)}</div></div>
              <div><div className="l"><Term k="rr">R:R</Term></div><div className="v" style={{ fontSize: 18 }}>{sel.rr != null ? `1:${sel.rr.toFixed(1)}` : "—"}</div></div>
              <div><div className="l">Rezultat</div><div className={`v ${(sel.result ?? 0) >= 0 ? "up" : "down"}`} style={{ fontSize: 18 }}>{res(sel) ?? "—"}</div></div>
            </div>
            <BiasNarrativeEntry key={`bne:${sel.id}`} x={sel} />
            {sel.smt ? <SmtCheck key={`smt:${sel.id}`} x={sel} /> : null}
            <TakeBox key={`take:${sel.id}`} x={sel} />
            <TradeChart key={sel.id} t={{ symbol: sel.symbol, side: sel.side, time: sel.time, entry: sel.entry, sl: sel.sl, tp: sel.tp, exit: sel.exit ?? null }} tf={sel.tf} />

            {sel.bot ? <div className="dim small" style={{ marginTop: 8 }}>Pravila i backtest: <Link to={`/bot?b=${sel.bot}`}>Trading Bot →</Link></div> : null}
          </div>
        </div>
      ) : null}
      <div className="dim small" style={{ marginTop: 12 }}>{data?.disclaimer ?? "Informativno, nije financijski savjet."}</div>
    </Panel>
  );
}
