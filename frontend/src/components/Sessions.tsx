import { useEffect, useState } from "react";
import { Term } from "./Term";

/** Trading sessions in the viewer's time: open / closed and ICT killzones (New York time). Real clocks, no data. */
const SESSIONS = [
  { key: "SYD", name: "Sydney", tz: "Australia/Sydney", open: 7, close: 16 },
  { key: "TYO", name: "Tokio", tz: "Asia/Tokyo", open: 9, close: 18 },
  { key: "LON", name: "London", tz: "Europe/London", open: 8, close: 17 },
  { key: "NY", name: "New York", tz: "America/New_York", open: 8, close: 17 },
];
// ICT killzones in New York time [start, end) hours
const KILLZONES = [
  { name: "Azija", from: 20, to: 24 },
  { name: "London", from: 2, to: 5 },
  { name: "New York AM", from: 7, to: 10 },
  { name: "London close", from: 10, to: 12 },
];

function partsIn(tz: string, d: Date) {
  const f = new Intl.DateTimeFormat("en-GB", { timeZone: tz, hour: "2-digit", minute: "2-digit", weekday: "short", hourCycle: "h23" });
  const p = Object.fromEntries(f.formatToParts(d).map((x) => [x.type, x.value]));
  return { h: Number(p.hour), m: Number(p.minute), wd: p.weekday as string, hhmm: `${p.hour}:${p.minute}` };
}

/** Forex is closed from Friday 17:00 to Sunday 17:00 New York time. */
export function fxClosed(d: Date): boolean {
  const ny = partsIn("America/New_York", d);
  return ny.wd === "Sat" || (ny.wd === "Fri" && ny.h >= 17) || (ny.wd === "Sun" && ny.h < 17);
}

export function Sessions() {
  const [now, setNow] = useState(() => new Date());
  useEffect(() => {
    const t = setInterval(() => setNow(new Date()), 30_000);
    return () => clearInterval(t);
  }, []);
  const closed = fxClosed(now);
  const ny = partsIn("America/New_York", now);
  const kz = closed ? null : KILLZONES.find((k) => ny.h >= k.from && ny.h < k.to);
  return (
    <div data-testid="sessions">
      {SESSIONS.map((s) => {
        const p = partsIn(s.tz, now);
        const open = !closed && p.h >= s.open && p.h < s.close;
        return (
          <div key={s.key} className="sess">
            <span className={`dot ${open ? "ok" : ""}`}>●</span>
            <span className="sess-k mono">{s.key}</span>
            <span className="sess-n">{s.name}</span>
            <span className="sess-t mono">{p.hhmm}</span>
            <span className={`sess-s mono ${open ? "up" : "dim"}`}>{open ? "otvoreno" : "zatvoreno"}</span>
          </div>
        );
      })}
      <div className="sess-kz small">
        {closed ? <span className="dim">Forex je zatvoren za vikend (otvara se u nedjelju 17:00 po New Yorku).</span>
          : kz ? <><Term k="killzona">Killzona</Term> sada: <b>{kz.name}</b></> : <span className="dim">Trenutno nije <Term k="killzona">killzona</Term>.</span>}
      </div>
    </div>
  );
}
