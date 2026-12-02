import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Fragment, useState } from "react";
import { useNavigate } from "react-router-dom";
import { api, post } from "../lib/api";
import { fmtPrice } from "../lib/format";
import { DemoTag, Panel, Unverified } from "./Shell";

interface Opp {
  symbol: string; name: string; asset_class: string; kind: string; price: number; score: number; tech: number | null; fund: number | null;
  news_total: number | null; why: string[]; risks: string[]; is_demo: boolean; followed: boolean;
  allocation: { max_fraction: number; max_amount: number; rule: string };
}
interface Resp { at: string | null; items: Opp[]; n_real: number; n_demo: number; rules: string; notify: boolean; note: string }
const CLS: Record<string, string> = { stock: "dionica", etf: "ETF", index: "indeks", crypto: "kripto" };

/** "Trenutne prilike za ulaganje": the best current opportunities as cards (real prices first, then DEMO). */
export function TopOpportunities() {
  const nav = useNavigate();
  const qc = useQueryClient();
  const { data } = useQuery({ queryKey: ["opportunities"], queryFn: () => api<Resp>("/api/opportunities"), refetchInterval: 300_000 });
  const follow = useMutation({ mutationFn: (s: string) => post(`/api/favorites/${s}`), onSuccess: () => qc.invalidateQueries({ queryKey: ["opportunities"] }) });
  const best = (data?.items ?? []).slice(0, 6);
  return (
    <section style={{ marginBottom: 16 }}>
      <div className="row between" style={{ marginBottom: 10 }}>
        <div>
          <div className="eyebrow">NAJBOLJE PO PRAVILIMA · DIONICE · ETF · INDEKSI · KRIPTO</div>
          <h2 style={{ margin: "4px 0 0", fontSize: 20, fontWeight: 500 }}>Trenutne prilike za ulaganje</h2>
        </div>
        <span className="row" style={{ gap: 6 }}><Unverified /><span className="dim small mono">{data?.at ? new Date(data.at).toLocaleString("hr-HR") : "još nije provjereno"}</span></span>
      </div>
      {best.length ? (
        <div className="m2" style={{ display: "grid", gridTemplateColumns: "repeat(3, minmax(0, 1fr))", gap: 12 }}>
          {best.map((o, i) => (
            <div key={o.symbol} className="panel" style={{ padding: 14, cursor: "pointer", borderColor: i === 0 ? "var(--amber)" : undefined, boxShadow: i === 0 ? "0 0 18px rgba(233,169,74,.12)" : undefined }}
              onClick={() => nav(`/trzista/${o.symbol}`)} role="button">
              <div className="row between">
                <span><span className="mono dim small">#{i + 1}</span> <b style={{ fontSize: 15 }}>{o.symbol}</b></span>
                <span className="mono up" style={{ fontSize: 22 }}>{o.score.toFixed(0)}</span>
              </div>
              <div className="dim small" style={{ whiteSpace: "nowrap", overflow: "hidden", textOverflow: "ellipsis" }}>{o.name} · {CLS[o.asset_class] ?? o.asset_class}</div>
              <div className="mono" style={{ fontSize: 16, marginTop: 6 }}>{fmtPrice(o.price)}</div>
              {o.why.slice(0, 2).map((w, k) => <div key={k} className="reason good small">{w}</div>)}
              <div className="row between" style={{ marginTop: 8 }}>
                <span className="row" style={{ gap: 4 }}>{o.followed ? <span className="tag amber">pratiš</span> : <span className="tag">ne pratiš</span>}<DemoTag show={o.is_demo} /></span>
                {!o.followed ? <button className="btn go" onClick={(e) => { e.stopPropagation(); follow.mutate(o.symbol); }}>Prati</button> : <span className="dim small">max {(o.allocation.max_fraction * 100).toFixed(0)} % računa</span>}
              </div>
            </div>
          ))}
        </div>
      ) : <div className="panel nodata">{data?.at ? "trenutačno nema prilika po pravilima" : "prilike se računaju dvaput dnevno; klikni „Traži sada“ ispod"}</div>}
      {best.some((o) => o.is_demo) ? <div className="dim small" style={{ marginTop: 6 }}>Oznaka DEMO: cijene nisu stvarne (dodaj TWELVEDATA_API_KEY / OANDA_API_KEY). DEMO prilike se nikad ne šalju kao push.</div> : null}
    </section>
  );
}

export function OpportunitiesPanel() {
  const qc = useQueryClient();
  const nav = useNavigate();
  const { data } = useQuery({ queryKey: ["opportunities"], queryFn: () => api<Resp>("/api/opportunities"), refetchInterval: 300_000 });
  const run = useMutation({ mutationFn: () => post("/api/opportunities/run"), onSuccess: () => qc.invalidateQueries({ queryKey: ["opportunities"] }) });
  const toggle = useMutation({
    mutationFn: (v: boolean) => api("/api/opportunities/settings", { method: "PUT", body: JSON.stringify({ notify: v }) }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["opportunities"] }),
  });
  const follow = useMutation({ mutationFn: (s: string) => post(`/api/favorites/${s}`), onSuccess: () => { qc.invalidateQueries({ queryKey: ["watchlist"] }); run.mutate(); } });
  const [cls, setCls] = useState("sve");
  const [open, setOpen] = useState<string | null>(null);
  const items = (data?.items ?? []).filter((i) => cls === "sve" || i.asset_class === cls);
  return (
    <Panel title="Sve prilike" sub="i za instrumente koje ne pratiš · dionice, ETF, indeksi, kripto" style={{ marginBottom: 16 }}
      right={
        <span className="row" style={{ gap: 8 }}>
          <label className="row" style={{ margin: 0, gap: 6, cursor: "pointer" }}>
            <input type="checkbox" checked={!!data?.notify} onChange={(e) => toggle.mutate(e.target.checked)} style={{ width: 16, minHeight: 16 }} />
            <span className="mono small">push za prilike</span>
          </label>
          <button className="btn" onClick={() => run.mutate()} disabled={run.isPending}>{run.isPending ? "Tražim…" : "Traži sada"}</button>
        </span>
      }>
      <div className="row between wrap" style={{ marginBottom: 8, gap: 8 }}>
        <div className="seg">{[["sve", "Sve"], ["stock", "Dionice"], ["etf", "ETF"], ["index", "Indeksi"], ["crypto", "Kripto"]].map(([k, l]) => <button key={k} className={cls === k ? "on" : ""} onClick={() => setCls(k)}>{l}</button>)}</div>
        <span className="dim small mono">{data?.at ? `zadnja provjera ${new Date(data.at).toLocaleString("hr-HR")}` : "još nije pokrenuto"} · stvarnih {data?.n_real ?? 0} · demo {data?.n_demo ?? 0}</span>
      </div>
      {items.length ? (
        <table className="t">
          <thead><tr><th>Instrument</th><th>Vrsta</th><th>Zašto</th><th className="n">Cijena</th><th className="n">Ocjena</th><th /></tr></thead>
          <tbody>
            {items.slice(0, 25).map((o) => (
              <Fragment key={o.symbol}>
                <tr className="click" onClick={() => setOpen(open === o.symbol ? null : o.symbol)}>
                  <td><b>{o.symbol}</b> <span className="dim small">{o.name}</span> {o.followed ? <span className="tag amber">pratiš</span> : <span className="tag">ne pratiš</span>} <DemoTag show={o.is_demo} /></td>
                  <td className="small">{CLS[o.asset_class] ?? o.asset_class} · {o.kind}</td>
                  <td className="small muted" style={{ whiteSpace: "normal", maxWidth: 360 }}>{o.why[0]}</td>
                  <td className="n">{fmtPrice(o.price)}</td>
                  <td className="n up" style={{ fontSize: 15 }}>{o.score.toFixed(0)}</td>
                  <td className="n">
                    <span className="row" style={{ gap: 4, justifyContent: "flex-end" }}>
                      {!o.followed ? <button className="btn go" onClick={(e) => { e.stopPropagation(); follow.mutate(o.symbol); }}>Prati</button> : null}
                      <button className="btn" onClick={(e) => { e.stopPropagation(); nav(`/trzista/${o.symbol}`); }}>Detalj</button>
                    </span>
                  </td>
                </tr>
                {open === o.symbol ? (
                  <tr>
                    <td colSpan={6} style={{ whiteSpace: "normal", height: "auto", padding: "8px 8px 12px" }}>
                      <div className="grid g2">
                        <div>{o.why.map((w, i) => <div key={i} className="reason good">{w}</div>)}</div>
                        <div>
                          {o.risks.map((w, i) => <div key={i} className="reason warn">{w}</div>)}
                          <div className="reason info">Najviše {(o.allocation.max_fraction * 100).toFixed(0)} % računa ({o.allocation.max_amount.toLocaleString("hr-HR")}). {o.allocation.rule}</div>
                        </div>
                      </div>
                    </td>
                  </tr>
                ) : null}
              </Fragment>
            ))}
          </tbody>
        </table>
      ) : <div className="nodata">{data?.at ? "trenutačno nema prilika po pravilima" : "klikni „Traži sada“ ili pričekaj noćnu provjeru"}</div>}
      <div className="row" style={{ gap: 6, marginTop: 8 }}><Unverified /><span className="dim small">{data?.rules}</span></div>
      {data && data.n_demo > 0 ? <div className="dim small" style={{ marginTop: 4 }}>DEMO redovi se ne šalju kao push. Za stvarne cijene dionica i ETF-ova dodaj u .env TWELVEDATA_API_KEY (besplatno na twelvedata.com).</div> : null}
    </Panel>
  );
}
