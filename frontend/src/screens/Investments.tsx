import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useMemo, useState } from "react";
import { TrendPanel } from "../components/TrendPanel";
import { CryptoTrendPanel } from "../components/CryptoTrendPanel";
import { useNavigate, useSearchParams } from "react-router-dom";
import { DemoTag, Disclaimer, Panel, Spark } from "../components/Shell";
import { api, post } from "../lib/api";
import { useWatchlist } from "../lib/desk";
import { OpportunitiesPanel, TopOpportunities } from "../components/Opportunities";
import { HoldingEstimate } from "./Quant";

interface Item {
  symbol: string; name: string; asset_class: string; verdict: string;
  fundamental: { score: number | null; why: string[] }; technical: { score: number | null; why: string[] };
  agreement: string; summary: string; summary_source: string; sources: { title?: string; url?: string }[] | string[];
  is_demo: boolean; scanned_at: string;
}
interface Resp { items: Item[]; any_demo: boolean; big_news: null | { title: string; url?: string } }

const TABS = [{ k: "sve", l: "Sve" }, { k: "stock", l: "Dionice" }, { k: "etf", l: "ETF" }, { k: "index", l: "Indeksi" }, { k: "metal", l: "Sirovine" }, { k: "crypto", l: "Kripto" }];

function word(s: number | null, kind: "f" | "t") {
  if (s === null) return <span className="dim">nema podataka</span>;
  if (kind === "f") return s >= 60 ? <span className="up">Jaki</span> : s >= 40 ? <span className="warn">Mješoviti</span> : <span className="down">Slabi</span>;
  return s >= 60 ? <span className="up">▲ Rast</span> : s >= 40 ? <span className="warn">► Bočno</span> : <span className="down">▼ Pad</span>;
}
function score(i: Item): number | null {
  const v = [i.fundamental.score, i.technical.score].filter((x): x is number => x !== null);
  return v.length ? v.reduce((a, b) => a + b, 0) / v.length / 10 : null;
}

export default function Investments() {
  const qc = useQueryClient();
  const nav = useNavigate();
  const { data, isLoading } = useQuery({ queryKey: ["investments"], queryFn: () => api<Resp>("/api/investments") });
  const { data: wl } = useWatchlist();
  const [sp, setSp] = useSearchParams();
  const view = sp.get("tab") === "trend" ? "trend" : "kandidati";
  const [trendKind, setTrendKind] = useState<"trend" | "crypto">("trend");
  const [tab, setTab] = useState("sve");
  const [sel, setSel] = useState<string | null>(null);
  const scan = useMutation({ mutationFn: () => post("/api/investments/scan"), onSuccess: () => qc.invalidateQueries({ queryKey: ["investments"] }) });
  const fav = useMutation({ mutationFn: (s: string) => post(`/api/favorites/${s}`), onSuccess: () => qc.invalidateQueries({ queryKey: ["watchlist"] }) });
  const [showDemo, setShowDemo] = useState(false);
  const inTab = useMemo(() => (data?.items ?? []).filter((i) => tab === "sve" || i.asset_class === tab), [data, tab]);
  const nDemo = inTab.filter((i) => i.is_demo).length;
  const rows = useMemo(() => inTab.filter((i) => showDemo || !i.is_demo)
    .sort((a, b) => (score(b) ?? -1) - (score(a) ?? -1)), [inTab, showDemo]);
  const cur = rows.find((r) => r.symbol === sel) ?? rows[0];
  const spark = wl?.items.find((w) => w.symbol === cur?.symbol)?.sparkline ?? [];
  const isFav = wl?.items.find((w) => w.symbol === cur?.symbol)?.is_favorite;
  return (
    <>
      <div className="page-head">
        <div>
          <div className="eyebrow">ULAGANJA · DUGOROČNO · SKENER FUNDAMENATA I TRENDA</div>
          <h1>Ulaganja</h1>
          <div className="muted small">Kandidati za dugoročno ulaganje. Nije financijski savjet.</div>
        </div>
        <div className="row wrap" style={{ gap: 8 }}>
          <div className="seg">
            <button className={view === "kandidati" ? "on" : ""} onClick={() => setSp({})}>Kandidati</button>
            <button className={view === "trend" ? "on" : ""} onClick={() => setSp({ tab: "trend" })}>Trend strategije</button>
          </div>
          {view === "kandidati" ? <><div className="seg">{TABS.map((t) => <button key={t.k} className={tab === t.k ? "on" : ""} onClick={() => setTab(t.k)}>{t.l}</button>)}</div>
          <button className="btn" onClick={() => scan.mutate()} disabled={scan.isPending}>{scan.isPending ? "Skeniram…" : "Pokreni skener"}</button></> : null}
        </div>
      </div>
      {view === "trend" ? (
        <div className="legacy" data-testid="trend-strategies">
          <div className="small muted" style={{ marginBottom: 10 }}>Sporije strategije praćenja trenda (mjesečno i dnevno). Signali idu kao push; aplikacija ne izvršava naloge.</div>
          <div className="tabs">
            <button className={`tab ${trendKind === "trend" ? "active" : ""}`} onClick={() => setTrendKind("trend")}>Trend (mjesečno)</button>
            <button className={`tab ${trendKind === "crypto" ? "active" : ""}`} onClick={() => setTrendKind("crypto")}>Kripto trend (dnevno)</button>
          </div>
          {trendKind === "trend" ? <TrendPanel /> : <CryptoTrendPanel />}
        </div>
      ) : <>
      <TopOpportunities cls={tab} />
      <OpportunitiesPanel cls={tab} />
      {data?.big_news ? <div className="summary warn" style={{ marginBottom: 16 }}>● Velika vijest: {data.big_news.title}</div> : null}
      <div className="grid m1" style={{ gridTemplateColumns: "minmax(0, 1.5fr) minmax(0, 1fr)", alignItems: "start" }}>
        <Panel title="Kandidati" sub={`${rows.length} instrumenata`}
          right={nDemo ? <button className="btn sm" onClick={() => setShowDemo(!showDemo)} data-testid="toggle-demo">{showDemo ? "Sakrij DEMO" : `Prikaži DEMO (${nDemo})`}</button> : null}>
          <table className="t">
            <thead><tr><th>Instrument</th><th>Fundamenti</th><th>Trend</th><th>Poklapanje</th><th>Preporuka modela</th><th className="n">Ocjena</th></tr></thead>
            <tbody>
              {rows.map((r) => {
                const s = score(r);
                return (
                  <tr key={r.symbol} className={`click ${cur?.symbol === r.symbol ? "sel" : ""}`} onClick={() => setSel(r.symbol)}
                    style={cur?.symbol === r.symbol ? { boxShadow: "inset 2px 0 0 var(--amber)" } : undefined}>
                    <td><b>{r.symbol}</b> <span className="dim small">{r.name}</span></td>
                    <td>{word(r.fundamental.score, "f")}</td>
                    <td>{word(r.technical.score, "t")}</td>
                    <td className="small muted">{r.agreement}</td>
                    <td><span className={`tag ${r.verdict === "BUY" ? "green" : r.verdict === "SELL" ? "red" : ""}`}>{r.verdict === "BUY" ? "kupnja" : r.verdict === "SELL" ? "prodaja" : "drži"}</span></td>
                    <td className="n" style={{ fontSize: 15 }}>{s === null ? "—" : s.toLocaleString("hr-HR", { maximumFractionDigits: 1, minimumFractionDigits: 1 })}</td>
                  </tr>
                );
              })}
            </tbody>
          </table>
          {isLoading ? <div className="nodata">Učitavanje…</div> : !rows.length ? <div className="nodata">{nDemo ? "Kandidati imaju samo DEMO cijene (izvor nije spojen)." : "nema podataka — pokreni skener"}</div> : null}
        </Panel>
        {cur ? (
          <Panel title={cur.name} sub={`${cur.symbol} · ${cur.asset_class}`} right={<span className="mono up" style={{ fontSize: 22 }}>{score(cur)?.toLocaleString("hr-HR", { maximumFractionDigits: 1, minimumFractionDigits: 1 }) ?? "—"}</span>}>
            <Spark values={spark} w={420} h={90} color="var(--green)" />
            <div style={{ marginTop: 12 }}>
              <div className="eyebrow" style={{ color: "var(--green)" }}>Zašto je visoko</div>
              {[...cur.fundamental.why.filter((w) => !w.includes("nije primjenjivo")), ...cur.technical.why.filter((w) => !w.startsWith("-"))].slice(0, 6).map((w, i) => <div key={i} className="reason good">{w}</div>)}
              <div className="eyebrow" style={{ color: "var(--amber)", marginTop: 10 }}>Na što paziti</div>
              {cur.technical.why.filter((w) => w.startsWith("-") || w.includes("ispod")).map((w, i) => <div key={i} className="reason warn">{w}</div>)}
              <div className="reason warn">Poklapanje fundamenata i trenda: {cur.agreement}.</div>
              <div className="eyebrow" style={{ marginTop: 10 }}>Makro kontekst i sažetak</div>
              <div className="muted small" style={{ whiteSpace: "pre-line" }}>{cur.summary}</div>
              <div style={{ marginTop: 10 }}><HoldingEstimate symbol={cur.symbol} /></div>
              <div className="row wrap" style={{ marginTop: 8, gap: 6 }}>
                <span className="tag">{cur.summary_source === "fallback" ? "sažetak bez AI-a" : "Claude sažetak"}</span>
                <DemoTag show={cur.is_demo} />
                <span className="dim small mono">skenirano {new Date(cur.scanned_at).toLocaleString("hr-HR")}</span>
              </div>
            </div>
            <div className="row" style={{ marginTop: 16 }}>
              <button className="btn go" style={{ flex: 1, minHeight: 38 }} disabled={!!isFav || fav.isPending} onClick={() => fav.mutate(cur.symbol)}>{isFav ? "Na popisu praćenja ✓" : "Dodaj na popis praćenja"}</button>
              <button className="btn" style={{ minHeight: 38 }} onClick={() => nav(`/chart?s=${cur.symbol}&tf=D`)}>Chart</button>
              <button className="btn" style={{ minHeight: 38 }} onClick={() => nav(`/trzista/${cur.symbol}`)}>Detalj</button>
            </div>
          </Panel>
        ) : null}
      </div>
      </>}
      <Disclaimer />
    </>
  );
}
