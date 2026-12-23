import { useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { Panel } from "./Shell";
import { api } from "../lib/api";

interface Pair { symbol: string; head: string; lines: string[]; dir: number }
export interface PresjekDoc {
  key: string; title: string; from: string; to: string; generated_at: string;
  usd: { text: string; tone: number };
  week: { head: string; holidays: string[]; events: string[] };
  focus: Pair[];
  avoid: { symbol: string; flag: string; why: string }[];
  oil: string | null; rule: string; note: string; weeks: string[];
}

function weekLabel(key: string, cur: string) {
  const [y, w] = key.split("-W");
  return key === cur ? `ovaj tjedan (${w}.)` : `${Number(w)}. tjedan ${y}.`;
}

/** Weekly market note at the bottom of Pregled; every earlier week stays readable. */
export function Presjek() {
  const [week, setWeek] = useState<string | null>(null);
  const { data: cur, error: curErr } = useQuery({ queryKey: ["presjek", "cur"], queryFn: () => api<PresjekDoc>("/api/news-desk/presjek"), refetchInterval: 900_000 });
  const { data: old, error } = useQuery({
    queryKey: ["presjek", week], enabled: !!week && week !== cur?.key,
    queryFn: () => api<PresjekDoc>(`/api/news-desk/presjek?week=${week}`),
  });
  const d = week && week !== cur?.key ? old : cur;
  return (
    <Panel
      title="Presjek tržišta"
      sub="tjedno · iz podataka aplikacije"
      right={cur?.weeks?.length ? (
        <select aria-label="Tjedan" value={week ?? cur.key} onChange={(e) => setWeek(e.target.value)}>
          {cur.weeks.map((k) => <option key={k} value={k}>{weekLabel(k, cur.key)}</option>)}
        </select>
      ) : null}
    >
      {!d ? <div className="nodata">{error || curErr ? "Za taj tjedan nema presjeka (nema podataka)." : "Učitavanje…"}</div> : (
        <div className="presjek" data-testid="presjek">
          <h3 style={{ margin: "0 0 10px" }}>📊 {d.title}</h3>
          <p>💵 {d.usd.text}</p>
          <p>📅 {d.week.head}</p>
          {d.week.holidays.length || d.week.events.length ? (
            <ul style={{ margin: "0 0 12px 18px" }}>
              {d.week.holidays.map((h) => <li key={h}>🎄 {h}</li>)}
              {d.week.events.map((e) => <li key={e}>{e}</li>)}
            </ul>
          ) : null}
          <h4 style={{ margin: "14px 0 6px" }}>🔎 PAROVI U FOKUSU</h4>
          {d.focus.length ? d.focus.map((p) => (
            <div key={p.symbol} data-testid={`presjek-${p.symbol}`} style={{ marginBottom: 10 }}>
              <b className={p.dir < 0 ? "down" : "up"}>{p.head}</b>
              {p.lines.map((l) => <div key={l} className="muted">{l}</div>)}
            </div>
          )) : <div className="nodata">Nijedan par nema jasan smjer na stvarnim cijenama – ovaj tjedan bez ideja.</div>}
          {d.avoid.length ? (
            <div style={{ marginTop: 8 }}>
              {d.avoid.map((a) => <div key={a.symbol}>⚠️ {a.flag} {a.symbol} – izbjegavati: {a.why}</div>)}
            </div>
          ) : null}
          {d.oil ? <p style={{ marginTop: 8 }}>{d.oil}</p> : null}
          <p style={{ marginTop: 12 }}>📌 {d.rule}</p>
          <div className="dim small">{d.note}</div>
        </div>
      )}
    </Panel>
  );
}
