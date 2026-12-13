import { useEffect, useState, type ReactNode } from "react";
import { NavLink, useLocation } from "react-router-dom";
import { hhmm, useStatus, useTicker } from "../lib/desk";

const NAV: { grp: string; fold?: boolean; items: { to: string; label: string; badge?: "decisions" }[] }[] = [
  {
    grp: "",
    items: [
      { to: "/", label: "Pregled" },
      { to: "/signali", label: "Signali", badge: "decisions" },
      { to: "/bot", label: "Trading Bot" },
      { to: "/chart", label: "Chart" },
      { to: "/trzista", label: "Tržišta" },
      { to: "/portfelj", label: "Portfelj i dnevnik" },
      { to: "/rjecnik", label: "Rječnik pojmova" },
    ],
  },
  {
    grp: "Analiza",
    fold: true,
    items: [
      { to: "/obavijesti", label: "Vijesti i makro" },
      { to: "/ulaganja", label: "Ulaganja" },
      { to: "/fundamentalna", label: "Fundamentalna analiza" },
      { to: "/agenti", label: "Agentski stol" },
      { to: "/qt", label: "Quarterly Theory bot" },
      { to: "/znanje", label: "Učenje iz videa" },
    ],
  },
  { grp: "Laboratorij", fold: true, items: [{ to: "/laboratorij", label: "Moj laboratorij" }, { to: "/backtesting", label: "Backtesting" }] },
  { grp: "Sustav", fold: true, items: [{ to: "/sustav", label: "Zdravlje sustava" }, { to: "/pouzdanost", label: "Pouzdanost podataka" }, { to: "/postavke", label: "Postavke" }] },
];

const SECTION: Record<string, string> = {
  "": "PREGLED", trzista: "TRŽIŠTE", chart: "CHART", signali: "STRATEGIJE", bot: "STRATEGIJE", ulaganja: "ULAGANJA", obavijesti: "VIJESTI I MAKRO",
  fundamentalna: "ANALIZA", agenti: "ANALIZA", znanje: "ANALIZA",
  laboratorij: "STRATEGIJE", backtesting: "STRATEGIJE", "moje-strategije": "STRATEGIJE", tocnost: "STRATEGIJE", carry: "STRATEGIJE",
  portfelj: "NOVAC", rjecnik: "RJEČNIK", pouzdanost: "SUSTAV", sustav: "SUSTAV", postavke: "SUSTAV",
};

function Clock() {
  const [now, setNow] = useState(() => new Date());
  useEffect(() => {
    const t = setInterval(() => setNow(new Date()), 1000);
    return () => clearInterval(t);
  }, []);
  const s = now.toLocaleTimeString("hr-HR", { timeZone: "Europe/Zagreb", hour: "2-digit", minute: "2-digit", second: "2-digit" });
  return (
    <span className="clock">
      {s} <span style={{ fontSize: 9, color: "var(--dim)" }}>CET</span>
    </span>
  );
}

export function TopBar() {
  const { data: st } = useStatus();
  const loc = useLocation();
  const sec = SECTION[loc.pathname.split("/")[1] ?? ""] ?? "MARKET";
  const srcTone = !st ? "" : st.sources_running === st.sources_total ? "ok" : st.sources_running > 0 ? "warn" : "bad";
  return (
    <header className="topbar">
      <span className="logo">
        <span className="mark" aria-hidden="true">S</span>
        <span>
          <span className="brand">Smart<b>Trade</b></span>
          <span className="tagline">{sec}</span>
        </span>
      </span>
      <span className="right">
        {st?.any_demo ? <span className="tag demo hide-m" title="Dio cijena je demo (nema ključa izvora)">DEMO PODACI</span> : null}
        <span className="status-dot" title={st ? `Izvori podataka: ${st.sources_running}/${st.sources_total} rade` : "Učitavanje…"}>
          <span className={`dot ${srcTone}`}>●</span>
          <span className="hide-m">izvori {st ? `${st.sources_running}/${st.sources_total}` : "…"}</span>
        </span>
        <Clock />
      </span>
    </header>
  );
}

export function Ticker({ bare = false }: { bare?: boolean }) {
  const { data } = useTicker();
  const items = data?.items ?? [];
  const row = items.length ? items : [{ time: null, kind: "SUSTAV", text: "nema događaja (izvori još nisu pročitani)" }];
  return (
    <div className="ticker" aria-label={bare ? undefined : "Zadnji događaji"}>
      {bare ? null : (
        <span className="live">
          <span className="blink">●</span>&nbsp;LIVE
        </span>
      )}
      <div className="track">
        {[0, 1].map((k) =>
          row.map((e, i) => (
            <span className="ev" key={`${k}-${i}`} aria-hidden={k === 1}>
              {hhmm(e.time)}
              <b className={e.kind}>{e.kind}</b>
              {e.text}
            </span>
          )),
        )}
      </div>
    </div>
  );
}

function readFolds(): Record<string, boolean> {
  try {
    return JSON.parse(localStorage.getItem("st_nav_open") ?? "{}") as Record<string, boolean>;
  } catch {
    return {};
  }
}

export function SideNav() {
  const { data: st } = useStatus();
  const loc = useLocation();
  const [open, setOpen] = useState<Record<string, boolean>>(readFolds);
  const toggle = (g: string, cur: boolean) => {
    const next = { ...open, [g]: !cur };
    setOpen(next);
    try {
      localStorage.setItem("st_nav_open", JSON.stringify(next));
    } catch {
      /* private mode */
    }
  };
  const link = (it: (typeof NAV)[number]["items"][number]) => (
    <NavLink key={it.to} to={it.to} end={it.to === "/"} className={({ isActive }) => (isActive ? "active" : "")}>
      {it.label}
      {it.badge === "decisions" && st && st.decisions_pending > 0 ? <span className="badge-n">{st.decisions_pending}</span> : null}
    </NavLink>
  );
  return (
    <nav className="sidenav" aria-label="Glavna navigacija">
      {NAV.map((g) => {
        if (!g.fold) return <div key="main" style={{ display: "contents" }}>{g.items.map(link)}</div>;
        const here = g.items.some((it) => loc.pathname.startsWith(it.to));
        const isOpen = open[g.grp] ?? here;
        return (
          <div key={g.grp} style={{ display: "contents" }}>
            <button className="grp fold" aria-expanded={isOpen} onClick={() => toggle(g.grp, isOpen)}>
              <span>{g.grp}</span>
              <span className="chev" aria-hidden="true">{isOpen ? "–" : "+"}</span>
            </button>
            {isOpen ? g.items.map(link) : null}
          </div>
        );
      })}
      <div className="foot">
        <div className="dim small" style={{ padding: "0 4px" }}>Samo signali i obavijesti. Aplikacija ne izvršava naloge.</div>
      </div>
    </nav>
  );
}

const MOBILE = [
  { to: "/", label: "Pregled" },
  { to: "/signali", label: "Signali" },
  { to: "/trzista", label: "Tržišta" },
  { to: "/obavijesti", label: "Vijesti" },
  { to: "/portfelj", label: "Portfelj" },
];

export function MobileNav() {
  return (
    <nav className="mnav" aria-label="Navigacija">
      {MOBILE.map((m) => (
        <NavLink key={m.to} to={m.to} end={m.to === "/"} className={({ isActive }) => (isActive ? "active" : "")}>
          {m.label}
        </NavLink>
      ))}
    </nav>
  );
}

export function Panel({
  title, sub, right, children, className = "", style, bodyClass = "pb",
}: {
  title: string; sub?: ReactNode; right?: ReactNode; children: ReactNode; className?: string; style?: React.CSSProperties; bodyClass?: string;
}) {
  return (
    <section className={`panel ${className}`} style={style}>
      <div className="ph">
        <span>
          <span className="sq">▪</span>
          {title}
          {sub ? <span className="sub"> · {sub}</span> : null}
        </span>
        {right ? <span className="r">{right}</span> : null}
      </div>
      <div className={bodyClass}>{children}</div>
    </section>
  );
}

export function PageHead({ eyebrow, title, lead, now }: { eyebrow: string; title: string; lead?: ReactNode; now?: ReactNode }) {
  return (
    <div className="page-head">
      <div>
        <div className="eyebrow">{eyebrow}</div>
        <h1>{title}</h1>
      </div>
      {lead || now ? (
        <div className="lead">
          {lead}
          {now ? <div className="now">● {now}</div> : null}
        </div>
      ) : null}
    </div>
  );
}

export function Spark({ values, w = 160, h = 22, color = "var(--blue)" }: { values: number[]; w?: number; h?: number; color?: string }) {
  if (!values || values.length < 2) return <svg width={w} height={h} aria-hidden="true" />;
  const min = Math.min(...values);
  const max = Math.max(...values);
  const span = max - min || 1;
  const pts = values.map((v, i) => `${((i / (values.length - 1)) * w).toFixed(1)},${(h - 1 - ((v - min) / span) * (h - 3)).toFixed(1)}`).join(" ");
  return (
    <svg width={w} height={h} viewBox={`0 0 ${w} ${h}`} aria-hidden="true">
      <polyline fill="none" stroke={color} strokeWidth="1.2" points={pts} strokeLinejoin="round" />
    </svg>
  );
}

export function MiniCandles({ c, w = 200, h = 70 }: { c: { o: number; h: number; l: number; c: number }[]; w?: number; h?: number }) {
  if (!c.length) return <div className="nodata">nema podataka</div>;
  const lo = Math.min(...c.map((x) => x.l));
  const hi = Math.max(...c.map((x) => x.h));
  const span = hi - lo || 1;
  const y = (v: number) => h - 2 - ((v - lo) / span) * (h - 4);
  const step = w / c.length;
  return (
    <svg width="100%" viewBox={`0 0 ${w} ${h}`} preserveAspectRatio="none" style={{ height: h, display: "block" }} aria-hidden="true">
      {c.map((x, i) => {
        const up = x.c >= x.o;
        const col = up ? "#6EE7A0" : "#FB7185";
        const cx = i * step + step / 2;
        return (
          <g key={i}>
            <line x1={cx} x2={cx} y1={y(x.h)} y2={y(x.l)} stroke={col} strokeWidth="0.8" />
            <rect x={cx - step * 0.3} width={step * 0.6} y={Math.min(y(x.o), y(x.c))} height={Math.max(0.8, Math.abs(y(x.o) - y(x.c)))} fill={col} />
          </g>
        );
      })}
    </svg>
  );
}

export function DemoTag({ show }: { show: boolean }) {
  return show ? <span className="tag demo" title="Ovo nisu stvarni tržišni podaci">DEMO</span> : null;
}

/** One calm status per strategy: Backtest → Live test → Potvrđeno (failed ones stay labelled honestly). */
export function statusInfo(raw: string | null | undefined): { label: string; tone: string; hint: string } {
  const s = (raw ?? "").toLowerCase();
  if (!s) return { label: "—", tone: "", hint: "" };
  if (/ugašen/.test(s)) return { label: "Ugašeno", tone: "", hint: "Strategija je isključena." };
  if (/nije prošl|ne prolazi|negativ/.test(s)) return { label: "Backtest: negativan", tone: "muted", hint: "Na povijesnim podacima nije prošla unaprijed zapisane kriterije." };
  if (!/nepotvr/.test(s) && /potvrđen/.test(s)) return { label: "Potvrđeno", tone: "green", hint: "Prošla je i backtest i forward test na novim podacima." };
  if (/slab|krh/.test(s)) return { label: "Backtest: slab dokaz · live test", tone: "", hint: "Backtest je pozitivan, ali dokaz je slab; sad se prati na novim podacima." };
  if (/prošao|prošla|prolazi/.test(s)) return { label: "Backtest ✓ · live test", tone: "green", hint: "Prošla je backtest; sad se prati na novim podacima (forward test)." };
  return { label: "Live test", tone: "", hint: "Prati se na novim podacima (forward test) prije potvrde." };
}

export function StatusBadge({ status, day, testId }: { status: string | null | undefined; day?: number | null; testId?: string }) {
  const i = statusInfo(status);
  const d = day != null && /live test/i.test(i.label) ? ` · dan ${day}` : "";
  return <span className={`tag status ${i.tone}`} title={i.hint} data-testid={testId}>{i.label}{d}</span>;
}

export function Disclaimer() {
  return <div className="footnote">Informativno, nije financijski savjet. Prošli rezultati ne jamče buduće. Aplikacija ne izvršava naloge.</div>;
}
