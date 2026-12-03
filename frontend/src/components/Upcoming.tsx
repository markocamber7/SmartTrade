import { useQuery } from "@tanstack/react-query";
import { useEffect, useState } from "react";
import { api } from "../lib/api";
import { DemoTag, Panel } from "./Shell";

interface Ev { title: string; summary: string | null; at: string; in_min: number; pushed: boolean; is_demo: boolean }

function left(at: string, now: number): string {
  const m = Math.max(0, Math.round((new Date(at).getTime() - now) / 60000));
  if (m < 1) return "sada";
  if (m < 60) return `za ${m} min`;
  const h = Math.floor(m / 60);
  return h < 24 ? `za ${h} h ${m % 60} min` : `za ${Math.floor(h / 24)} d ${h % 24} h`;
}

/** Countdown to the next high-impact releases; the push goes 60 and 15 minutes before. */
export function UpcomingEvents() {
  const { data } = useQuery({ queryKey: ["calendar-next"], queryFn: () => api<{ items: Ev[] }>("/api/trading/calendar/next"), refetchInterval: 300_000 });
  const [now, setNow] = useState(() => Date.now());
  useEffect(() => { const t = setInterval(() => setNow(Date.now()), 30_000); return () => clearInterval(t); }, []);
  const items = data?.items ?? [];
  return (
    <Panel title="Važne objave" sub="push 60 i 15 min prije">
      {!items.length ? <div className="nodata" style={{ textAlign: "left" }}>Nema objava visokog utjecaja u sljedeća 3 dana (ili kalendar još nije pročitan).</div> : (
        <div data-testid="upcoming">
          {items.map((e) => (
            <div key={e.at + e.title} className="row between" style={{ padding: "6px 0", borderBottom: "1px solid var(--border)", gap: 8 }}>
              <span style={{ minWidth: 0 }}>{e.title} <DemoTag show={e.is_demo} /></span>
              <span className="mono small" style={{ whiteSpace: "nowrap", color: e.in_min < 60 ? "var(--amber)" : "var(--muted)" }}>{left(e.at, now)}</span>
            </div>
          ))}
        </div>
      )}
    </Panel>
  );
}
