import { useQuery } from "@tanstack/react-query";
import { Term } from "./Term";
import { Panel } from "./Shell";
import { api } from "../lib/api";

type Dir = -1 | 0 | 1;
interface Level { name: string; price: number; src: string; dist_pct?: number; side?: string; touch_5d?: number | null; touch_21d?: number | null }
interface Profile { poc: number; vah: number; val: number; kind: string; bars: number }
interface Factor { name: string; dir: Dir; text: string }
interface Plan { target: number; invalidation: number; p_target_first: number | null; days: number }
interface Side { dir: Dir; word: string; horizon: string; factors: Factor[]; plan: Plan | null }
interface Range { label: string; days: number; s1_lo: number; s1_hi: number; s2_lo: number; s2_hi: number; move_pct: number }
interface React1 { n: number; up?: number; mean_pct?: number; p?: number; significant?: boolean }
interface Options {
  available: boolean; ok?: boolean; why?: string | string[]; dir: Dir | null; source?: string; pcr?: number | null; max_pain?: number | null;
  call_wall?: number | null; put_wall?: number | null; main_expiry?: string | null; top_strikes?: { strike: number; call: number; put: number }[];
}
export interface Deep {
  symbol: string; name: string; asset_class: string; price: number | null; is_demo: boolean; note: string;
  pillars: {
    macro: { dir: Dir | null; score: number | null; why: string[]; how: string[]; cot: string[]; news_score: number | null; calendar: { time: string; title: string; ccy: string[]; is_demo: boolean }[]; status: string };
    options: Options;
    orderflow: { dir: Dir | null; text: string; profile_5d: Profile | null; profile_60d: Profile | null; text_60d: string; dir_60d: Dir | null; footprint: boolean };
  };
  agreement: { all: boolean; dir: Dir; n?: number; text: string };
  stats: {
    source: string; demo: boolean; n: number; sigma_d_pct: number | null; sigma_y_pct: number | null; atr_d: number | null; ranges: Range[];
    drift_20: { ret_pct: number; t: number } | null; drift_250: { ret_pct: number; t: number } | null;
    reaction: { ok: boolean; why?: string; base_up?: number; fwd?: number; window?: number; low?: React1; high?: React1 };
    updown: { up: Level; down: Level; p_up_first: number | null } | null;
  };
  levels: Level[];
  synthesis: { short: Side; long: Side };
}

const WORD: Record<string, string> = { "1": "GORE", "-1": "DOLJE", "0": "NEUTRALNO" };
const cls = (d: number | null | undefined) => (d === 1 ? "up" : d === -1 ? "down" : "");
const pct = (v: number | null | undefined, dp = 0) => (v == null ? "—" : `${(v * 100).toFixed(dp)} %`);
const fp = (v: number | null | undefined) => {
  if (v == null) return "—";
  const a = Math.abs(v);
  return v.toLocaleString("hr-HR", { maximumFractionDigits: a >= 1000 ? 0 : a >= 10 ? 2 : a >= 1 ? 4 : 5 });
};

function DirTag({ d }: { d: number | null | undefined }) {
  if (d == null) return <span className="dim small" title="nema podataka" style={{ whiteSpace: "nowrap" }}>—</span>;
  return <span className={`tag ${d === 1 ? "green" : d === -1 ? "red" : "blue"}`}>{WORD[String(d)]}</span>;
}

function Pillar({ title, role, d, children, testid }: { title: React.ReactNode; role: string; d: number | null | undefined; children: React.ReactNode; testid: string }) {
  return (
    <div data-testid={testid} style={{ border: "1px solid var(--border)", borderRadius: 4, padding: 12, background: "var(--panel-2)", minWidth: 0 }}>
      <div className="row between" style={{ gap: 8 }}>
        <div><div className="eyebrow">{role}</div><div style={{ fontWeight: 600 }}>{title}</div></div>
        <DirTag d={d} />
      </div>
      <div className="small" style={{ marginTop: 8, color: "var(--text-2)", lineHeight: 1.5 }}>{children}</div>
    </div>
  );
}

function SideView({ title, s }: { title: string; s: Side }) {
  return (
    <div style={{ border: "1px solid var(--border)", borderRadius: 4, padding: 12, minWidth: 0 }}>
      <div className="row between"><div><div className="eyebrow">{s.horizon}</div><div style={{ fontWeight: 600 }}>{title}</div></div><DirTag d={s.dir} /></div>
      <table className="t" style={{ marginTop: 8 }}><tbody>
        {s.factors.map((f) => <tr key={f.name}><td className="small">{f.name}</td><td className={`small ${cls(f.dir)}`}>{WORD[String(f.dir)]}</td><td className="small dim">{f.text}</td></tr>)}
      </tbody></table>
      {s.plan ? (
        <div className="small" style={{ marginTop: 8, lineHeight: 1.6 }}>
          Gdje: cilj <b className="mono">{fp(s.plan.target)}</b> · poništenje <b className="mono">{fp(s.plan.invalidation)}</b>
          {s.plan.p_target_first != null ? <> · vjerojatnost da cilj dođe prije poništenja (slučajni hod): <b>{pct(s.plan.p_target_first)}</b></> : null}
        </div>
      ) : <div className="small dim" style={{ marginTop: 8 }}>Neutralno — bez ciljne razine.</div>}
    </div>
  );
}

export function DeepAnalysis({ symbol }: { symbol: string }) {
  const { data: d, isLoading, error } = useQuery({ queryKey: ["fa-deep", symbol], queryFn: () => api<Deep>(`/api/fundamental/deep/${symbol}`), refetchInterval: 600_000 });
  if (isLoading) return <div className="nodata">Računam dubinsku analizu za {symbol}…</div>;
  if (error || !d) return <div className="nodata">nema podataka za {symbol}{error ? `: ${(error as Error).message}` : ""}</div>;
  const { macro, options: o, orderflow: of } = d.pillars;
  const st = d.stats;
  const rx = st.reaction;
  const owhy = Array.isArray(o.why) ? o.why : o.why ? [o.why] : [];
  return (
    <div data-testid="deep">
      <section className="panel" style={{ padding: 12 }}>
        <div className="row between wrap" style={{ gap: 8 }}>
          <div><div className="eyebrow">Dubinska analiza · {d.asset_class}</div><div style={{ fontSize: 20, fontWeight: 600 }}>{d.name} <span className="dim mono small">{d.symbol}</span> <span className="mono">{fp(d.price)}</span></div></div>
          <div className="row wrap" style={{ gap: 8 }}>
            {d.is_demo ? <span className="tag demo">DEMO</span> : null}
            <span className="tag status" title="Opis stanja po fiksnim pravilima; pravila nisu zasebno backtestirana">opisna analiza</span>
          </div>
        </div>
        <div className="small" style={{ marginTop: 8 }} data-testid="deep-agree">
          <div className="row wrap" style={{ gap: 10, alignItems: "center" }}>
            {([["Makro", macro.dir], ["Opcije", o.dir], ["Order flow", of.dir]] as [string, Dir | null][]).map(([n, v]) => (
              <span key={n} className="row" style={{ gap: 6, alignItems: "center" }}><span className="eyebrow">{n}</span>{v == null ? <span className="dim">—</span> : <span className={`mono ${cls(v)}`}>{WORD[String(v)]}</span>}</span>
            ))}
            <span className={`tag ${d.agreement.all ? (d.agreement.dir === 1 ? "green" : "red") : "blue"}`} style={{ marginLeft: "auto" }}>{d.agreement.text}</span>
          </div>
        </div>
      </section>

      <div className="grid" style={{ gridTemplateColumns: "repeat(auto-fit, minmax(260px, 1fr))", gap: 12, marginTop: 12 }}>
        <Pillar title={<Term k="makro">Makro</Term>} role="1 · zašto se cijena kreće" d={macro.dir} testid="deep-macro">
          {macro.how.map((t) => <p key={t} style={{ margin: "0 0 6px" }}>{t}</p>)}
          {macro.why.length ? <ul style={{ margin: "0 0 6px 16px", padding: 0 }}>{macro.why.map((t) => <li key={t}>{t}</li>)}</ul> : <div className="dim">FRED: nema podataka</div>}
          {macro.cot.length ? <div>COT: {macro.cot[0]}</div> : null}
          <div style={{ marginTop: 6 }}><b>Važne objave (7 dana):</b> {macro.calendar.length ? null : <span className="dim">nema podataka</span>}</div>
          {macro.calendar.length ? <ul style={{ margin: "4px 0 0 16px", padding: 0 }}>{macro.calendar.map((c) => <li key={c.time + c.title}>{new Date(c.time).toLocaleString("hr-HR", { weekday: "short", day: "2-digit", month: "2-digit", hour: "2-digit", minute: "2-digit" })} · {c.title} ({c.ccy.join(", ")}){c.is_demo ? " · DEMO" : ""}</li>)}</ul> : null}
        </Pillar>
        <Pillar title={<Term k="opcije">Opcije</Term>} role="2 · gdje je cijena privučena / odbijena" d={o.dir} testid="deep-options">
          {o.ok ? (
            <>
              <div className="mono">max pain {fp(o.max_pain)} ({o.main_expiry}) · call zid {fp(o.call_wall)} · put zid {fp(o.put_wall)} · P/C {o.pcr == null ? "—" : o.pcr.toFixed(2)}</div>
              <ul style={{ margin: "6px 0 0 16px", padding: 0 }}>{owhy.map((t) => <li key={t}>{t}</li>)}</ul>
              <div className="dim" style={{ marginTop: 6 }}>{o.source}</div>
            </>
          ) : <div>{owhy.join(" ") || "nema podataka"}</div>}
        </Pillar>
        <Pillar title={<Term k="orderflow">Order flow</Term>} role="3 · kada ući" d={of.dir} testid="deep-orderflow">
          {of.profile_5d ? (
            <>
              <div className="mono">5 dana: POC {fp(of.profile_5d.poc)} · VAH {fp(of.profile_5d.vah)} · VAL {fp(of.profile_5d.val)}</div>
              <p style={{ margin: "6px 0" }}>{of.text}</p>
            </>
          ) : <div>nema podataka</div>}
          {of.profile_60d ? <div className="mono">60 dana: POC {fp(of.profile_60d.poc)} · VAH {fp(of.profile_60d.vah)} · VAL {fp(of.profile_60d.val)}</div> : null}
          <div className="dim" style={{ marginTop: 6 }}>Profil: {of.profile_5d?.kind ?? "—"}. {of.footprint ? "Footprint/delta po tradeovima: Kvantitativne financije → Footprint." : "Footprint i DOM za ovo tržište nisu besplatno dostupni."}</div>
        </Pillar>
      </div>

      <Panel title="Sinteza: kratkoročno i dugoročno" sub="smjer = zbroj faktora (≥ 2 u istu stranu)" style={{ marginTop: 12 }}>
        <div className="grid" style={{ gridTemplateColumns: "repeat(auto-fit, minmax(300px, 1fr))", gap: 12 }} data-testid="deep-synth">
          <SideView title="Kratkoročno" s={d.synthesis.short} />
          <SideView title="Dugoročno" s={d.synthesis.long} />
        </div>
      </Panel>

      <Panel title="Matematika, vjerojatnost, statistika" sub={`${st.source}${st.demo ? " · DEMO" : ""} · ${st.n} dana`} style={{ marginTop: 12 }}>
        {st.sigma_d_pct == null ? <div className="nodata">nema podataka (premalo povijesti)</div> : (
          <div data-testid="deep-stats">
            <div className="row wrap" style={{ gap: 16 }}>
              <div className="kpi"><div className="l">Dnevna volatilnost (60 d)</div><div className="v">{st.sigma_d_pct.toFixed(2)} %</div></div>
              <div className="kpi"><div className="l"><Term k="volatilnost">Godišnja volatilnost</Term></div><div className="v">{st.sigma_y_pct == null ? "—" : `${st.sigma_y_pct.toFixed(1)} %`}</div></div>
              <div className="kpi"><div className="l"><Term k="atr">ATR (D, 14)</Term></div><div className="v">{fp(st.atr_d)}</div></div>
              <div className="kpi"><div className="l">Moment 20 d</div><div className="v">{st.drift_20 ? `${st.drift_20.ret_pct.toFixed(2)} % (t ${st.drift_20.t.toFixed(1)})` : "—"}</div></div>
            </div>
            {st.updown ? (
              <div className="small" style={{ marginTop: 10 }} data-testid="deep-updown">
                S trenutne cijene {fp(d.price)}: vjerojatnost da prvo dođe <b className="up">gore do {st.updown.up.name} {fp(st.updown.up.price)}</b> prije nego{" "}
                <b className="down">dolje do {st.updown.down.name} {fp(st.updown.down.price)}</b> je <b>{pct(st.updown.p_up_first)}</b> (dolje prvo {pct(st.updown.p_up_first == null ? null : 1 - st.updown.p_up_first)}).
              </div>
            ) : null}
            <table className="t" style={{ marginTop: 10 }}>
              <thead><tr><th>Horizont</th><th className="n">±1σ (≈68 %)</th><th className="n">±2σ (≈95 %)</th><th className="n">1σ pomak</th></tr></thead>
              <tbody>{st.ranges.map((r) => <tr key={r.label}><td>{r.label}</td><td className="n mono">{fp(r.s1_lo)} – {fp(r.s1_hi)}</td><td className="n mono">{fp(r.s2_lo)} – {fp(r.s2_hi)}</td><td className="n">±{r.move_pct.toFixed(2)} %</td></tr>)}</tbody>
            </table>
            {rx.ok && rx.low && rx.high ? (
              <div className="small" style={{ marginTop: 10, lineHeight: 1.6 }} data-testid="deep-reaction">
                <b>Povijesna reakcija ({rx.window}-dnevni ekstremi, {rx.fwd} dana poslije)</b> — osnovna stopa rasta {pct(rx.base_up)}:
                <div>• Zatvaranje na {rx.window}-dnevnom <b>minimumu</b>: gore u {pct(rx.low.up)} slučajeva, prosjek {rx.low.mean_pct?.toFixed(2)} %, n={rx.low.n}, p={rx.low.p?.toFixed(3)} → {rx.low.significant ? "značajno" : "nije značajno (ne oslanjaj se)"}</div>
                <div>• Zatvaranje na {rx.window}-dnevnom <b>maksimumu</b>: gore u {pct(rx.high.up)} slučajeva, prosjek {rx.high.mean_pct?.toFixed(2)} %, n={rx.high.n}, p={rx.high.p?.toFixed(3)} → {rx.high.significant ? "značajno" : "nije značajno (ne oslanjaj se)"}</div>
              </div>
            ) : null}
          </div>
        )}
      </Panel>

      <Panel title="Ključne razine" sub="vjerojatnost dodira = slučajni hod, volatilnost 60 d" style={{ marginTop: 12 }}>
        {d.levels.length ? (
          <div style={{ overflowX: "auto" }}>
            <table className="t" data-testid="deep-levels">
              <thead><tr><th>Razina</th><th className="n">Cijena</th><th className="n">Udaljenost</th><th className="n">Dodir 1 tj.</th><th className="n">Dodir 1 mj.</th><th>Izvor</th></tr></thead>
              <tbody>{d.levels.map((l) => (
                <tr key={l.name}><td>{l.name}</td><td className="n mono">{fp(l.price)}</td><td className={`n ${l.side === "iznad" ? "up" : "down"}`}>{l.dist_pct == null ? "—" : `${l.dist_pct > 0 ? "+" : ""}${l.dist_pct.toFixed(2)} %`}</td><td className="n">{pct(l.touch_5d)}</td><td className="n">{pct(l.touch_21d)}</td><td className="small dim">{l.src}</td></tr>
              ))}</tbody>
            </table>
          </div>
        ) : <div className="nodata">nema podataka</div>}
      </Panel>
      <div className="footnote">{d.note} </div>
    </div>
  );
}
