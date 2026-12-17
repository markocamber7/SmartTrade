import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useMemo, useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { DemoTag, Disclaimer, Panel } from "../components/Shell";
import { api, del, post } from "../lib/api";
import { ASSET_TABS, hhmm, pct, useWatchlist, type Analysis } from "../lib/desk";
import { RecPanel, type Assess } from "./NewsDesk";
import { ToolsPanel } from "../components/Tools";
import { fmtPct, fmtPrice } from "../lib/format";
import { Meaning } from "../components/Meaning";

const LEVEL_POS: Record<string, number> = { Nizak: 16, Srednji: 50, Visok: 84 };
const TF_LABEL: Record<string, string> = { W: "Tjedni (W)", D: "Dnevni (D)", H4: "H4", H1: "H1" };
const FUND_FIELDS: Record<string, string> = {
  fx: "kamatne stope, inflacija i rast, COT, kalendar",
  etf: "TER, vrednovanje, trošak",
  index: "vrednovanje, makro",
  stock: "izvještaji, marža, dug, rast",
  metal: "realne kamate, dolar, potražnja",
  crypto: "nema klasičnih fundamenata; vijesti i tokovi",
};

function ago(iso: string | null): string {
  if (!iso) return "nema podataka";
  const m = Math.round((Date.now() - new Date(iso).getTime()) / 60000);
  if (m < 60) return `ažurirano prije ${m} min`;
  if (m < 48 * 60) return `ažurirano prije ${Math.round(m / 60)} h`;
  return `zadnja svijeća ${new Date(iso).toLocaleDateString("hr-HR")}`;
}

function Detail({ symbol }: { symbol: string }) {
  const qc = useQueryClient();
  const { data: a, isLoading, error } = useQuery({ queryKey: ["desk", "analysis", symbol], queryFn: () => api<Analysis>(`/api/desk/analysis/${symbol}`), refetchInterval: 120_000 });
  const { data: wl } = useWatchlist();
  const fav = wl?.items.find((i) => i.symbol === symbol)?.is_favorite ?? false;
  const toggle = useMutation({
    mutationFn: () => (fav ? del(`/api/favorites/${symbol}`) : post(`/api/favorites/${symbol}`)),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["watchlist"] }),
  });
  const nav = useNavigate();
  const { data: nd } = useQuery({
    queryKey: ["news-desk", "detail", symbol],
    queryFn: () => api<Assess & { history: Parameters<typeof RecPanel>[0]["history"] }>(`/api/news-desk/${symbol}`),
  });
  if (isLoading) return <div className="nodata">Učitavanje…</div>;
  if (error || !a) return <div className="nodata">nema podataka</div>;
  const r = a.risk;
  const p = r.position;
  const ccy = r.account_currency === "EUR" ? "€" : "$";
  return (
    <div style={{ minWidth: 0 }}>
      <div className="row between wrap" style={{ marginBottom: 12, gap: 12 }}>
        <div>
          <div className="row" style={{ gap: 12, alignItems: "baseline" }}>
            <span style={{ fontSize: 24, fontWeight: 500 }}>{a.name}</span>
            <span className="mono" style={{ fontSize: 22, color: "var(--text-2)" }}>{fmtPrice(a.price)}</span>
            <span className={`mono ${(a.change_1d ?? 0) >= 0 ? "up" : "down"}`}>{fmtPct(a.change_1d)}</span>
            <DemoTag show={a.is_demo} />
          </div>
          <div className="muted small">{a.symbol} · {a.source === "demo" ? "demo izvor" : a.source} · {ago(a.as_of)}</div>
        </div>
        <div className="row">
          <button className="btn" onClick={() => nav(`/chart?s=${a.symbol}&tf=${a.entry_tf}`)}>Otvori chart</button>
          <button className={`btn ${fav ? "on" : "go"}`} onClick={() => toggle.mutate()} disabled={toggle.isPending}>
            {fav ? "Obavještavam te ✓" : "Obavijesti me"}
          </button>
        </div>
      </div>

      <div className={`summary ${a.summary.tone}`}>
        <span className={a.summary.tone === "good" ? "up" : a.summary.tone === "bad" ? "down" : "warn"}>●</span>
        <span><b>Sažetak:</b> {a.summary.text}</span>
      </div>

      <div className="grid g2" style={{ marginTop: 16 }}>
        <Panel title="Rizik" sub={`trend W/D: ${r.short_term?.trend ?? "—"}`}>
          {r.short_term ? (
            <>
              <div className="eyebrow">Kratkoročno · trading (sati – dani)</div>
              <div className="grid" style={{ marginTop: 6, gap: 10, gridTemplateColumns: "repeat(auto-fit, minmax(190px, 1fr))" }}>
                {([["KUPNJA (long)", r.short_term.long], ["PRODAJA (short)", r.short_term.short]] as const).map(([name, sr]) => (
                  <div key={name} style={{ border: "1px solid var(--border)", borderRadius: 4, padding: 10, minWidth: 0 }}>
                    <div className="row between" style={{ flexWrap: "wrap", gap: 6 }}><b className="small">{name}</b><span className={`tag ${sr.level === "Nizak" ? "green" : sr.level === "Srednji" ? "amber" : "red"}`}>{sr.level} rizik</span></div>
                    <div className="scale" style={{ margin: "8px 0 8px" }}><i style={{ left: `${LEVEL_POS[sr.level] ?? 50}%` }} /></div>
                    {sr.reasons.map((x, i) => <div key={i} className={`reason ${x.tone} small`}>{x.text}</div>)}
                  </div>
                ))}
              </div>
              <div className="eyebrow" style={{ marginTop: 14 }}>Dugoročno · ulaganje (mjeseci – godine)</div>
              <div style={{ border: "1px solid var(--border)", borderRadius: 4, padding: 10, marginTop: 6 }}>
                <div className="row between"><b className="small">KUPI I DRŽI</b>{r.long_term?.applicable ? <span className={`tag ${r.long_term.level === "Nizak" ? "green" : r.long_term.level === "Srednji" ? "amber" : "red"}`}>{r.long_term.level} rizik</span> : <span className="tag">nije primjenjivo</span>}</div>
                {(r.long_term?.reasons ?? []).map((x, i) => <div key={i} className={`reason ${x.tone} small`}>{x.text}</div>)}
              </div>
            </>
          ) : <div className="nodata">nema podataka</div>}
          <div style={{ marginTop: 10 }}><span className="dim small">procjena iz pravila, nije potvrđena backtestom</span></div>
        </Panel>
        <Panel title="Veličina pozicije" sub={r.setup ? `za ${r.setup.dir > 0 ? "KUPNJU (long)" : "PRODAJU (short)"} u smjeru trenda` : ""}>
          {p ? (
            <div className="kv">
              <span className="k">Rizik po poziciji{r.risk_fraction < 0.01 ? " (smanjen)" : ""}</span>
              <span className="v">{pct(r.risk_fraction, 1)} · {p.risk_amount.toLocaleString("hr-HR")} {ccy}</span>
              <span className="k">Ulaz / stop</span>
              <span className="v">{fmtPrice(r.setup?.entry)} / {fmtPrice(r.setup?.stop)}</span>
              <span className="k">Stop</span>
              <span className="v">{p.stop_pips !== null ? `${p.stop_pips.toLocaleString("hr-HR")} pipsa` : fmtPrice(p.stop_distance)}</span>
              <span className="k">Veličina pozicije</span>
              <span className="v">{p.size === null ? p.message : `${p.size.toLocaleString("hr-HR")} ${p.size_unit}`}</span>
              <span className="k">Cilj i omjer</span>
              <span className="v">{r.setup?.target ? `${fmtPrice(r.setup.target)} · 1 : ${p.rr?.toLocaleString("hr-HR") ?? "—"}` : "nema cilja ≥ 1R"}</span>
              <span className="k">Tvoj dnevni limit</span>
              <span className="v">{pct(r.guard.used_today, 1)} od 2 % · {r.guard.allowed ? "u redu" : r.guard.reason}</span>
            </div>
          ) : <div className="nodata">nema podataka za izračun</div>}
          <div className="dim small" style={{ marginTop: 10 }}>
            Račun {r.account.toLocaleString("hr-HR")} {ccy}.{" "}
            {r.setup?.source === "orientation" ? "Nema signala: orijentacijski stop = 1,5 × ATR(H1), cilj = prva likvidnost ≥ 1R." : "Prema aktivnom signalu."}
            {" "}Dnevni limit broji samo tradeove koje upišeš u Portfelj i dnevnik.
          </div>
        </Panel>
        <Panel title="Bias i tehnika" sub="smjer prema najbližoj likvidnosti">
          <div className="kv">
            {(["W", "D", "H4", "H1"] as const).map((tf) => {
              const b = a.bias[tf];
              return (
                <div key={tf} style={{ display: "contents" }}>
                  <span className="k">{TF_LABEL[tf]}</span>
                  <span className="v">{b ? <><span className={b.dir > 0 ? "up" : "down"}>{b.dir > 0 ? "▲" : "▼"}</span> prema {fmtPrice(b.target)}</> : "nema podataka"}</span>
                </div>
              );
            })}
            <span className="k">PDH / PDL</span><span className="v">{fmtPrice(a.levels.PDH)} / {fmtPrice(a.levels.PDL)}</span>
            <span className="k">PWH / PWL</span><span className="v">{fmtPrice(a.levels.PWH)} / {fmtPrice(a.levels.PWL)}</span>
            <span className="k">FVG H4</span>
            <span className="v">{a.fvg_h4 ? <><span className={a.fvg_h4.dir > 0 ? "up" : "down"}>{a.fvg_h4.dir > 0 ? "▲" : "▼"}</span> {fmtPrice(a.fvg_h4.bottom)}–{fmtPrice(a.fvg_h4.top)}</> : "nema otvorenog"}</span>
            <span className="k">Ulaz</span><span className="v">{a.entry_tf} (narativ na {a.narrative_tf})</span>
          </div>
        </Panel>
        <Panel title="Fundamenti" sub="mikro i makro" right={a.fundamentals.score !== null ? <span className={`mono ${a.fundamentals.score > 0 ? "up" : a.fundamentals.score < 0 ? "down" : ""}`} style={{ fontSize: 16 }}>{a.fundamentals.score > 0 ? "+" : ""}{a.fundamentals.score}</span> : undefined}>
          {a.against_fundamentals ? <div className="summary bad" style={{ marginBottom: 10, padding: "8px 12px" }}>⚠ PROTIV FUNDAMENTALA: tehnika i fundamenti se ne slažu (samo upozorenje).</div> : null}
          {a.fundamentals.status === "ok" ? (
            <>
              {a.fundamentals.items.map((it, i) => <div key={i} className="reason info">{it.label}</div>)}
              <div className="row" style={{ marginTop: 8, gap: 6 }}>{a.fundamentals.sources.map((s) => <span key={s} className="tag">{s}</span>)}<DemoTag show={a.fundamentals.is_demo} /></div>
            </>
          ) : (
            <div className="muted">nema podataka — {a.fundamentals.message}</div>
          )}
          <div className="dim small" style={{ marginTop: 8 }}>Za ovu vrstu imovine prate se: {FUND_FIELDS[a.asset_class] ?? "—"}.</div>
          {a.event ? <div className="reason warn" style={{ marginTop: 6 }}>Kalendar: {a.event.title} · {hhmm(a.event.time)}</div> : null}
        </Panel>
      </div>

      <ToolsPanel symbol={a.symbol} assetClass={a.asset_class} />

      <div style={{ marginTop: 16 }}>{nd ? <RecPanel a={nd} history={nd.history} /> : null}</div>

      <Panel title={`Najnovije vijesti za ${a.symbol}`} right="izvor · vrijeme · utjecaj" style={{ marginTop: 16 }}>
        {a.news.length ? (
          <table className="t">
            <tbody>
              {a.news.map((n, i) => (
                <tr key={i}>
                  <td className="mono dim" style={{ width: 60 }}>{hhmm(n.time)}</td>
                  <td style={{ whiteSpace: "normal" }}>{n.url ? <a href={n.url} target="_blank" rel="noreferrer noopener" style={{ color: "var(--text)" }}>{n.title}</a> : n.title}<Meaning text={n.meaning} /></td>
                  <td className="n"><span className="tag">{n.source}</span></td>
                  <td className="n"><span className={`tag ${n.impact === "high" ? "red" : n.impact === "medium" ? "amber" : ""}`}>{n.impact === "high" ? "visok" : n.impact === "medium" ? "srednji" : "nizak"}</span></td>
                  <td className="n"><span className="tag">{n.stance}</span></td>
                </tr>
              ))}
            </tbody>
          </table>
        ) : (
          <div className="nodata">nema podataka — izvori vijesti nisu vratili stavke za ovaj instrument</div>
        )}
      </Panel>
      <Disclaimer />
    </div>
  );
}

export default function Markets() {
  const { symbol } = useParams();
  const nav = useNavigate();
  const { data } = useWatchlist();
  const [q, setQ] = useState("");
  const items = useMemo(() => data?.items ?? [], [data]);
  const current = symbol?.toUpperCase() ?? "EURUSD";
  const curClass = items.find((i) => i.symbol === current)?.asset_class;
  const [tab, setTab] = useState<string | null>(null);
  const activeTab = tab ?? ASSET_TABS.find((t) => curClass && t.classes.includes(curClass))?.key ?? "fx";
  const list = useMemo(() => {
    const t = ASSET_TABS.find((x) => x.key === activeTab)!;
    const qq = q.trim().toLowerCase();
    return items.filter((i) => (qq ? `${i.symbol} ${i.name}`.toLowerCase().includes(qq) : t.classes.includes(i.asset_class)));
  }, [items, activeTab, q]);
  return (
    <div className="grid m1" style={{ gridTemplateColumns: "300px minmax(0, 1fr)", alignItems: "start" }}>
      <div className="panel" style={{ position: "sticky", top: 0 }}>
        <div style={{ padding: 12 }}>
          <input placeholder="Traži par, ETF, dionicu…" value={q} onChange={(e) => setQ(e.target.value)} aria-label="Pretraga instrumenata" />
          <div className="seg" style={{ marginTop: 10, display: "flex" }}>
            {ASSET_TABS.map((t) => (
              <button key={t.key} className={activeTab === t.key && !q ? "on" : ""} style={{ flex: 1 }} onClick={() => { setTab(t.key); setQ(""); }}>{t.label}</button>
            ))}
          </div>
        </div>
        <div style={{ maxHeight: "calc(100vh - 220px)", overflowY: "auto" }}>
          {list.map((i) => {
            const on = i.symbol === current;
            return (
              <Link key={i.symbol} to={`/trzista/${i.symbol}`} className="row between"
                style={{ height: 44, padding: "0 12px", borderLeft: `2px solid ${on ? "var(--amber)" : "transparent"}`, background: on ? "var(--hover)" : "transparent", color: "var(--text)", textDecoration: "none", borderTop: "1px solid var(--border)" }}>
                <span className="grow" style={{ overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }}>
                  <span style={{ fontWeight: 500 }}>{i.symbol}</span> <span className="dim small">{i.name}</span>
                </span>
                {i.is_favorite ? <span className="tag amber" style={{ marginRight: 6 }}>prati</span> : null}
                {i.is_demo ? <span className="tag demo" style={{ marginRight: 6 }}>demo</span> : null}
                <span className={`mono ${(i.change_1d ?? 0) >= 0 ? "up" : "down"}`}>{fmtPrice(i.price)}</span>
              </Link>
            );
          })}
          {!list.length ? <div className="nodata">nema instrumenata</div> : null}
        </div>
        <div className="dim small" style={{ padding: 12, borderTop: "1px solid var(--border)" }}>
          Klik na instrument otvara detalj. <button className="btn ghost" style={{ minHeight: 24, padding: "0 6px" }} onClick={() => nav("/postavke")}>Spoji izvore</button>
        </div>
      </div>
      <Detail symbol={current} key={current} />
    </div>
  );
}
