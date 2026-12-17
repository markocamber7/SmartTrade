import { useQuery } from "@tanstack/react-query";
import { Term } from "./Term";
import { useMemo, useState } from "react";
import { Link } from "react-router-dom";
import { DemoTag, Panel } from "./Shell";
import { TradeChart } from "./TradeChart";
import { api } from "../lib/api";
import { fmtPrice } from "../lib/format";
import type { FeedItem } from "../lib/hub";
import { BiasNarrativeEntry, SmtCheck, TakeBox } from "./SignalParts";

interface FeedRes { items: FeedItem[]; enabled: Record<string, boolean>; disclaimer: string }

const STATE: Record<string, [string, string]> = {
  signal: ["signal", "blue"], otvoren: ["u trejdu", "amber"], zatvoren: ["zatvoren", ""], isteklo: ["isteklo", ""],
};
const when = (t: number | null) => (t ? new Date(t * 1000).toLocaleString("hr-HR", { dateStyle: "short", timeStyle: "short" }) : "—");
const res = (x: FeedItem) => (x.result == null ? null : `${x.result > 0 ? "+" : ""}${x.result.toFixed(2)}${x.unit === "%" ? " %" : "R"}`);

/** Signali → feed: every strategy's signals in one list; pick one to see the chart, the levels and why it fired. */
export function SignalFeed() {
  const [days, setDays] = useState(7);
  const { data, isLoading, error } = useQuery({ queryKey: ["signal-feed", days], queryFn: () => api<FeedRes>(`/api/signals/feed?days=${days}`), refetchInterval: 60_000 });
  // "only enabled strategies" unless none of them fired: a new user would otherwise see an empty list
  const [onlyPick, setOnly] = useState<boolean | null>(null);
  const [src, setSrc] = useState("sve");
  const [state, setState] = useState("sve");
  const [pick, setPick] = useState<string | null>(null);
  const all = useMemo(() => data?.items ?? [], [data]);
  const sources = useMemo(() => {
    const m = new Map<string, string>();
    for (const x of all) if (!m.has(x.source)) m.set(x.source, x.source_name);
    return [...m.entries()];
  }, [all]);
  const only = onlyPick ?? all.some((x) => x.enabled);
  const rows = all.filter((x) => (!only || x.enabled) && (src === "sve" || x.source === src) && (state === "sve" || x.state === state));
  const sel = rows.find((x) => x.id === pick) ?? rows[0];
  const hidden = all.filter((x) => !x.enabled).length;
  return (
    <Panel title="Signali svih strategija" sub={data ? `${rows.length} prikazano · ${all.length} u zadnjih ${days} dana` : "…"} style={{ marginBottom: 16 }}
      right={<Link to="/signali?v=izvori" className="btn sm">Odaberi strategije</Link>}>
      <div className="row wrap" style={{ gap: 8, marginBottom: 12 }}>
        <div className="seg">
          <button className={only ? "on" : ""} onClick={() => setOnly(true)}>Samo uključene</button>
          <button className={!only ? "on" : ""} onClick={() => setOnly(false)}>Sve{hidden ? ` (+${hidden})` : ""}</button>
        </div>
        <select style={{ width: "auto" }} value={src} onChange={(e) => setSrc(e.target.value)} aria-label="Strategija">
          <option value="sve">Sve strategije</option>
          {sources.map(([k, n]) => <option key={k} value={k}>{n}</option>)}
        </select>
        <select style={{ width: "auto" }} value={state} onChange={(e) => setState(e.target.value)} aria-label="Stanje">
          <option value="sve">Sva stanja</option>
          {Object.entries(STATE).map(([k, [l]]) => <option key={k} value={k}>{l}</option>)}
        </select>
        <select style={{ width: "auto" }} value={days} onChange={(e) => setDays(Number(e.target.value))} aria-label="Razdoblje">
          {[1, 3, 7, 14, 30].map((d) => <option key={d} value={d}>{d} d</option>)}
        </select>
      </div>
      {error ? <div className="nodata">nema podataka: {(error as Error).message}</div> : null}
      {isLoading ? <div className="nodata">Učitavanje…</div> : null}
      {data && !rows.length ? (
        <div className="nodata">
          Nema signala za odabrani filtar.{only && hidden ? " Neki signali dolaze od isključenih strategija; prikaži „Sve”." : ""} Signali nastaju samo na stvarnim podacima (DEMO se ne broji).
        </div>
      ) : null}
      {sel ? (
        <div className="split" data-testid="signal-feed">
          <div className="feedlist" role="listbox" aria-label="Signali">
            {rows.slice(0, 300).map((x) => {
              const [sl, st] = STATE[x.state] ?? [x.state, ""];
              return (
                <button key={x.id} role="option" aria-selected={x.id === sel.id} className={`fitem ${x.id === sel.id ? "sel" : ""} ${x.enabled ? "" : "off"}`} onClick={() => setPick(x.id)}>
                  <span className="nm"><span className={x.side === "long" ? "up" : "down"}>{x.side === "long" ? "▲" : "▼"}</span> {x.symbol} · {x.source_name}</span>
                  <span className="mt">{when(x.time)} · {x.tf}{x.taken === true ? " · ✓ uzeo" : x.taken === false ? " · nisam uzeo" : ""}</span>
                  <span className="vl">{res(x) ? <span className={(x.result ?? 0) >= 0 ? "up" : "down"}>{res(x)}</span> : <span className={`tag ${st}`}>{sl}</span>}</span>
                </button>
              );
            })}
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
