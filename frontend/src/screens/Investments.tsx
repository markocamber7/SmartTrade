import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { Link } from "react-router-dom";
import { Card, DemoBadge, Disclaimer, Loading, NoData, TopBar } from "../components/ui";
import { api, post } from "../lib/api";
import { fmtNum, fmtTime } from "../lib/format";

interface Row { score: number | null; why: string[] }
interface Item {
  symbol: string; name: string; asset_class: string; verdict: "BUY" | "HOLD" | "SELL";
  fundamental: Row; technical: Row; agreement: string; summary: string; summary_source: string;
  sources: { title: string; url: string }[]; is_demo: boolean; scanned_at?: string;
}
interface Resp {
  big_news: { title: string; source: string; url: string | null; published_at: string; is_demo: boolean } | null;
  items: Item[]; any_demo: boolean;
}

const V = { BUY: ["KUPNJA", "buy"], HOLD: ["DRŽI", ""], SELL: ["PRODAJA", "sell"] } as const;

function ScoreRow({ label, row }: { label: string; row: Row }) {
  return (
    <div>
      <div className="row between">
        <b className="small">{label}</b>
        <span className="mono small">{row.score === null ? "nema podataka" : `${fmtNum(row.score, 0)} / 100`}</span>
      </div>
      <div className="small muted">{row.why.join(" · ")}</div>
    </div>
  );
}

export default function Investments() {
  const qc = useQueryClient();
  const [filter, setFilter] = useState<"" | "BUY" | "HOLD" | "SELL">("");
  const q = useQuery({ queryKey: ["investments"], queryFn: () => api<Resp>("/api/investments") });
  const scan = useMutation({ mutationFn: () => post("/api/investments/scan"), onSuccess: () => qc.invalidateQueries({ queryKey: ["investments"] }) });
  const items = (q.data?.items ?? []).filter((i) => !filter || i.verdict === filter);
  return (
    <>
      <TopBar title="Ulaganja" sub="Skener tržišta · fundamentalno + tehnički"
        right={<button className="btn" onClick={() => scan.mutate()} disabled={scan.isPending}>{scan.isPending ? "Skeniram…" : "Skeniraj"}</button>} />
      {q.data?.big_news ? (
        <Card>
          <div className="row between">
            <span className="badge high">VELIKA VIJEST</span>
            {q.data.big_news.is_demo ? <DemoBadge /> : null}
          </div>
          <div style={{ fontWeight: 600, margin: "6px 0" }}>{q.data.big_news.title}</div>
          <div className="small muted row between">
            <span>{q.data.big_news.source} · {fmtTime(q.data.big_news.published_at)}</span>
            {q.data.big_news.url ? <a href={q.data.big_news.url} target="_blank" rel="noreferrer">Izvor</a> : <Link to="/obavijesti">Obavijesti</Link>}
          </div>
        </Card>
      ) : null}
      {q.data?.any_demo ? <div className="banner">Dio rezultata koristi <b>DEMO PODATKE</b> — preporuke nisu stvarne.</div> : null}
      <div className="tabs">
        {(["", "BUY", "HOLD", "SELL"] as const).map((f) => (
          <button key={f} className={`tab ${filter === f ? "active" : ""}`} onClick={() => setFilter(f)}>{f ? V[f][0] : "Sve"}</button>
        ))}
      </div>
      {q.isLoading ? <Loading /> : null}
      {q.isError ? <NoData /> : null}
      {items.map((it) => (
        <Card key={it.symbol}>
          <div className="row between">
            <div>
              <b>{it.symbol}</b> <span className="small muted">{it.name}</span>
            </div>
            <div className="row" style={{ gap: 6 }}>
              {it.is_demo ? <DemoBadge /> : null}
              <span className={`badge ${V[it.verdict][1]}`}>{V[it.verdict][0]}</span>
            </div>
          </div>
          <div className="reasons" style={{ marginTop: 8 }}>
            <div><ScoreRow label="Fundamentalno" row={it.fundamental} /></div>
            <div><ScoreRow label="Tehnički" row={it.technical} /></div>
            <div className="row between"><b className="small">Poklapanje</b><span className="small">{it.agreement}</span></div>
          </div>
          <div className="small" style={{ whiteSpace: "pre-line", marginTop: 8 }}>
            <span className="muted">Zašto ({it.summary_source === "fallback" ? "bez AI-a" : "Claude"}): </span>{it.summary}
          </div>
          <div className="sources" style={{ marginTop: 6 }}>
            <span className="small muted">Izvori: </span>
            {it.sources.length ? it.sources.map((s, i) => <a key={i} href={s.url} target="_blank" rel="noreferrer">{s.title}</a>) : <span className="small muted">{it.is_demo ? "demo generator" : "cijene i vijesti iz aplikacije"}</span>}
          </div>
          <div className="disclaimer">Informativno, nije financijski savjet.</div>
        </Card>
      ))}
      <Disclaimer />
    </>
  );
}
