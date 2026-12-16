import { useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { MacroScreen } from "./Data";
import { NotifyChannels } from "../components/NotifyChannels";
import { PageHead } from "../components/Shell";
import { Card, DemoBadge, Disclaimer, Loading, NoData } from "../components/ui";
import { api } from "../lib/api";
import { fmtTime } from "../lib/format";

interface News {
  id: number;
  kind: string;
  title: string;
  summary: string | null;
  url: string | null;
  source: string;
  symbols: string[];
  impact: string;
  published_at: string;
  is_demo: boolean;
  relevant: boolean;
}

const KINDS: Record<string, string> = { BIG_NEWS: "VELIKA VIJEST", CALENDAR: "KALENDAR", NEWS: "VIJEST", MARKET: "TRŽIŠTE" };

export default function Notifications() {
  const [sp, setSp] = useSearchParams();
  if (sp.get("tab") === "makro") {
    return (
      <>
        <NewsMacroTabs makro onPick={(m) => setSp(m ? { tab: "makro" } : {})} />
        <MacroScreen embedded />
      </>
    );
  }
  return (
    <>
      <NewsMacroTabs makro={false} onPick={(m) => setSp(m ? { tab: "makro" } : {})} />
      <div className="legacy"><NotifyChannels /><NewsList /></div>
    </>
  );
}

function NewsMacroTabs({ makro, onPick }: { makro: boolean; onPick: (makro: boolean) => void }) {
  return (
    <>
      <PageHead eyebrow="TRŽIŠTE · VIJESTI · KALENDAR · MAKRO" title="Vijesti i makro"
        lead="Vijesti i makro događaji koji pokreću tržište na jednom mjestu. Klikni vijest za čitanje." />
      <div className="seg" style={{ marginBottom: 12 }}>
        <button className={!makro ? "on" : ""} onClick={() => onPick(false)}>Vijesti i obavijesti</button>
        <button className={makro ? "on" : ""} onClick={() => onPick(true)}>Makro pokazatelji</button>
      </div>
    </>
  );
}

function NewsList() {
  const [open, setOpen] = useState<number | null>(null);
  const [kind, setKind] = useState<string>("");
  const [showLog, setShowLog] = useState(false);
  const q = useQuery({
    queryKey: ["news", kind],
    queryFn: () => api<{ items: News[] }>(`/api/news${kind ? `?kind=${kind}` : ""}`),
    refetchInterval: 120_000,
  });
  const log = useQuery({
    queryKey: ["notiflog"],
    queryFn: () => api<{ items: { title: string; status: string; reason: string | null; created_at: string }[] }>("/api/notifications/log"),
    enabled: showLog,
  });
  return (
    <>
      <div className="row between"><span /><Link className="iconbtn" to="/postavke" aria-label="Postavke obavijesti">⚙︎</Link></div>
      <div className="tabs">
        <button className={`tab ${kind === "" ? "active" : ""}`} onClick={() => setKind("")}>Sve</button>
        {Object.entries(KINDS).map(([k, v]) => (
          <button key={k} className={`tab ${kind === k ? "active" : ""}`} onClick={() => setKind(k)}>{v}</button>
        ))}
      </div>
      {q.isLoading ? <Loading /> : null}
      {q.isError ? <NoData /> : null}
      {q.data && q.data.items.length === 0 ? <Card><NoData text="Nema vijesti (izvori možda nisu dostupni)." /></Card> : null}
      {q.data?.items.map((n) => (
        <Card key={n.id}>
          <div className="row between">
            <span className={`badge ${n.kind === "BIG_NEWS" ? "high" : n.kind === "CALENDAR" ? "accent" : ""}`}>{KINDS[n.kind]}</span>
            <div className="row" style={{ gap: 6 }}>
              {n.relevant ? <span className="badge low" title="Šalje se kao push">🔔 push</span> : null}
              {n.is_demo ? <DemoBadge /> : null}
            </div>
          </div>
          <div style={{ fontWeight: 600, margin: "8px 0 4px", cursor: n.summary ? "pointer" : "default" }} onClick={() => setOpen(open === n.id ? null : n.id)}>{n.title}</div>
          {n.summary ? (
            open === n.id
              ? <div className="small" style={{ whiteSpace: "pre-wrap", lineHeight: 1.5 }}>{n.summary}</div>
              : <div className="small muted">{n.summary.slice(0, 220)}{n.summary.length > 220 ? <> … <button className="btn ghost" style={{ minHeight: 0, padding: "0 4px" }} onClick={() => setOpen(n.id)}>Čitaj</button></> : null}</div>
          ) : null}
          <div className="row between small muted" style={{ marginTop: 6 }}>
            <span>
              {n.source} · {fmtTime(n.published_at)} {n.kind === "CALENDAR" ? `· utjecaj: ${n.impact === "high" ? "visok" : "srednji"}` : ""}
            </span>
            {n.url ? <a href={n.url} target="_blank" rel="noreferrer">Izvor</a> : null}
          </div>
          {n.symbols.length ? <div className="small muted">{n.symbols.join(" · ")}</div> : null}
        </Card>
      ))}
      <Card>
        <button className="btn ghost" onClick={() => setShowLog(!showLog)}>{showLog ? "Sakrij" : "Prikaži"} dnevnik push obavijesti</button>
        {showLog && log.data ? (
          <div className="reasons">
            {log.data.items.length === 0 ? <NoData text="Još nema obavijesti." /> : null}
            {log.data.items.map((l, i) => (
              <div key={i}>
                <div className="row between"><b className="small">{l.title}</b><span className={`badge ${l.status === "sent" ? "low" : "mid"}`}>{l.status === "sent" ? "poslano" : "nije poslano"}</span></div>
                <div className="small muted">{fmtTime(l.created_at)} {l.reason ? `· ${l.reason}` : ""}</div>
              </div>
            ))}
          </div>
        ) : null}
      </Card>
      <Disclaimer />
    </>
  );
}
